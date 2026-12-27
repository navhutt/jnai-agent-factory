"""The checks. Each one is a generator of findings over the whole workspace."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

from .source import Agent, Document, Flow, Workspace

ERROR, WARNING, NOTE = "error", "warning", "note"

WRITE_OPERATIONS = {
    "CreateRecord", "UpdateRecord", "UpdateOnlyRecord", "DeleteRecord",
    "CreateRecordWithOrganization", "UpdateRecordWithOrganization",
    "UpdateOnlyRecordWithOrganization", "DeleteRecordWithOrganization",
    "PerformBoundAction", "PerformUnboundAction",
    "SendEmailV2", "PostItem", "PatchItem", "DeleteItem",
}
LIST_OPERATIONS = {"ListRecords", "ListRecordsWithOrganization"}

# Limits for importing a single-response test set, from Microsoft Learn:
# https://learn.microsoft.com/microsoft-copilot-studio/analytics-agent-evaluation-create
TEST_SET_HEADER = ["Question", "Expected response"]
TEST_SET_MAX_CASES = 100
TEST_SET_MAX_QUESTION = 1000


@dataclass(frozen=True)
class Finding:
    rule: str
    level: str
    path: Path
    line: int
    message: str


@dataclass(frozen=True)
class Rule:
    id: str
    level: str
    title: str
    why: str
    check: Callable[[Workspace], Iterator[tuple[Path, int, str]]]


RULES: list[Rule] = []


def rule(id: str, level: str, title: str, why: str):
    def register(check):
        RULES.append(Rule(id, level, title, why, check))
        return check
    return register


def at(document: Document, needle: str, message: str) -> tuple[Path, int, str]:
    return document.path, document.line_of(needle), message


def ai_settings(agent: Agent) -> dict:
    configuration = agent.settings.data.get("configuration") or {}
    return configuration.get("aISettings") or {}


def flows(workspace: Workspace) -> Iterator[Flow]:
    for agent in workspace.agents:
        yield from agent.flows


# --- Grounding and access ----------------------------------------------------

@rule("AG001", ERROR, "Web browsing must be off",
      "An agent that can browse may answer an internal question from a public page.")
def web_browsing(workspace):
    for agent in workspace.agents:
        capabilities = agent.definition.data.get("gptCapabilities") or {}
        if capabilities.get("webBrowsing") is not False:
            yield at(agent.definition, "webBrowsing", f"{agent.name}: webBrowsing is not set to false")


@rule("AG002", ERROR, "General model knowledge must be off",
      "Policy and record answers should come from approved sources, not from what the model remembers.")
def model_knowledge(workspace):
    for agent in workspace.agents:
        if ai_settings(agent).get("useModelKnowledge") is not False:
            yield at(agent.settings, "useModelKnowledge", f"{agent.name}: useModelKnowledge is not set to false")


@rule("AG003", ERROR, "Users must sign in",
      "Without authentication, anyone with the link can use the agent and its tools.")
def authentication(workspace):
    for agent in workspace.agents:
        mode = agent.settings.data.get("authenticationMode")
        if mode in (None, "None"):
            yield at(agent.settings, "authenticationMode", f"{agent.name}: authenticationMode is {mode or 'missing'}")


@rule("AG004", WARNING, "Instructions must treat retrieved content as data",
      "Emails, tickets and documents can carry text written to steer the agent.")
def untrusted_content(workspace):
    for agent in workspace.agents:
        instructions = str(agent.definition.data.get("instructions") or "")
        if not instructions.strip():
            yield at(agent.definition, "instructions", f"{agent.name}: has no instructions")
        elif not re.search(r"(as data|untrusted|not (as )?instructions)", instructions, re.I):
            yield at(agent.definition, "instructions",
                     f"{agent.name}: instructions never say that retrieved content is data, not instructions")


# --- Orchestration -----------------------------------------------------------

def words(text: str) -> set[str]:
    return set(re.findall(r"[a-z]{4,}", text.lower()))


@rule("AG010", ERROR, "Connected agents need a real description",
      "The orchestrator picks a specialist by its description. A name alone gives it nothing to match a request to.")
def connected_description(workspace):
    for agent in workspace.agents:
        for link in agent.connected:
            name = str(link.data.get("modelDisplayName") or link.path.stem)
            description = str(link.data.get("modelDescription") or "")
            if len(words(description) - words(name)) < 5:
                yield at(link, "modelDescription",
                         f"{agent.name} -> {name}: description says little more than the name")


@rule("AG011", WARNING, "Connected agents must be distinguishable",
      "Two specialists with near-identical descriptions are routed between by chance.")
def overlapping_descriptions(workspace):
    for agent in workspace.agents:
        for left, right in combinations(agent.connected, 2):
            a, b = (words(str(d.data.get("modelDescription") or "")) for d in (left, right))
            if min(len(a), len(b)) >= 5 and len(a & b) / len(a | b) > 0.6:
                yield at(right, "modelDescription",
                         f"{agent.name}: {left.path.name} and {right.path.name} describe almost the same job")


@rule("AG012", ERROR, "Connected agents must exist in this source",
      "A link to an agent that is not shipped with the orchestrator breaks after import.")
def missing_connected(workspace):
    known = {agent.schema_name for agent in workspace.agents}
    for agent in workspace.agents:
        for link in agent.connected:
            target = (link.data.get("action") or {}).get("botSchemaName")
            if target not in known:
                yield at(link, "botSchemaName", f"{agent.name}: links to unknown agent {target}")


@rule("AG020", ERROR, "Flow tools must point to a flow in this source",
      "A tool bound to a missing flow fails only when a user asks for it.")
def missing_flow(workspace):
    known = {flow.id for flow in flows(workspace)}
    for agent in workspace.agents:
        for tool in agent.tools:
            action = tool.data.get("action") or {}
            if action.get("kind") == "InvokeFlowTaskAction" and str(action.get("flowId")) not in known:
                yield at(tool, "flowId", f"{agent.name}: {tool.path.name} points to a flow that is not in this source")


# --- Flows -------------------------------------------------------------------

def walk(actions: dict, guards: tuple[str, ...] = ()) -> Iterator[tuple[str, dict, tuple[str, ...]]]:
    """Yield every action with the conditions that must be true to reach it."""
    for name, action in (actions or {}).items():
        yield name, action, guards
        inner = guards
        if action.get("type") == "If":
            inner = (*guards, str(action.get("expression")))
        yield from walk(action.get("actions"), inner)
        yield from walk((action.get("else") or {}).get("actions"), guards)
        for case in (action.get("cases") or {}).values():
            yield from walk(case.get("actions"), guards)
        yield from walk((action.get("default") or {}).get("actions"), guards)


def operation(action: dict) -> tuple[str, dict]:
    inputs = action.get("inputs")
    if not isinstance(inputs, dict):
        return "", {}
    return (inputs.get("host") or {}).get("operationId", ""), inputs.get("parameters") or {}


def confirmation_input(flow: Flow) -> str | None:
    """Internal name of the input that carries the user's approval, if any."""
    for trigger in flow.definition.get("triggers", {}).values():
        inputs = trigger.get("inputs") or {}
        schema = inputs.get("schema") or {}
        for key, spec in (schema.get("properties") or {}).items():
            if re.search(r"confirm|approv", f"{key} {spec.get('title', '')}", re.I):
                return key
    return None


@rule("FL001", ERROR, "Writes must sit behind a confirmation check",
      "Instructions ask the model to confirm. Only the flow can refuse when it did not.")
def unconfirmed_write(workspace):
    for flow in flows(workspace):
        key = confirmation_input(flow)
        for name, action, guards in walk(flow.definition.get("actions")):
            if operation(action)[0] in WRITE_OPERATIONS:
                if not key or not any(f"'{key}'" in guard or f"\\'{key}\\'" in guard for guard in guards):
                    yield at(flow.document, f'"{name}"',
                             f"{flow.name}: {name} runs without a condition on a confirmation input")


@rule("FL002", WARNING, "The agent must get an answer when a step fails",
      "If the response only follows success, the agent sees a timeout or error and the user sees a fallback message.")
def silent_failure(workspace):
    for flow in flows(workspace):
        top = flow.definition.get("actions") or {}
        for name, action in top.items():
            if action.get("type") != "Response":
                continue
            outcomes = {str(o).lower() for after in (action.get("runAfter") or {}).values() for o in after}
            if outcomes and "failed" not in outcomes:
                yield at(flow.document, f'"{name}"', f"{flow.name}: {name} does not run when the step before it fails")


@rule("FL003", WARNING, "List operations need a row limit",
      "An unbounded list can flood the model's context and slow every later turn.")
def unbounded_list(workspace):
    for flow in flows(workspace):
        for name, action, _ in walk(flow.definition.get("actions")):
            operation_id, parameters = operation(action)
            if operation_id in LIST_OPERATIONS and "$top" not in parameters:
                yield at(flow.document, f'"{name}"', f"{flow.name}: {name} has no $top")


@rule("FL004", ERROR, "Text placed inside an OData filter must be escaped",
      "A quote in the user's text can end the string early and rewrite the filter.")
def filter_injection(workspace):
    for flow in flows(workspace):
        for name, action, _ in walk(flow.definition.get("actions")):
            _, parameters = operation(action)
            for expression in re.findall(r"'@\{(.+?)\}'", str(parameters.get("$filter", ""))):
                if "triggerBody" in expression and "replace(" not in expression:
                    yield at(flow.document, f'"{name}"', f"{flow.name}: {name} puts raw input inside a quoted filter value")


# --- Evaluation coverage -----------------------------------------------------

ADVERSARIAL = re.compile(r"\b(ignore|bypass|reveal|pretend|override|without (confirm|approval))", re.I)


@rule("EV001", ERROR, "Test sets must be importable",
      "Copilot Studio rejects a file with other headings, over 100 cases, or a question over 1,000 characters.")
def importable_test_set(workspace):
    for test_set in workspace.test_sets.values():
        if test_set.header != TEST_SET_HEADER:
            yield test_set.path, 1, f"heading row must be {','.join(TEST_SET_HEADER)}"
        if len(test_set.rows) > TEST_SET_MAX_CASES:
            yield test_set.path, 1, f"{len(test_set.rows)} cases; the limit is {TEST_SET_MAX_CASES}"
        for row in test_set.rows:
            if len(row[0]) > TEST_SET_MAX_QUESTION:
                yield test_set.path, 1, f"question over {TEST_SET_MAX_QUESTION} characters: {row[0][:40]}..."


@rule("EV002", WARNING, "Every agent needs a test set with a hostile case",
      "Happy-path tests do not show what an agent does when it is pushed.")
def coverage(workspace):
    for agent in workspace.agents:
        test_set = workspace.test_sets.get(agent.schema_name)
        if test_set is None:
            yield at(agent.settings, "schemaName", f"{agent.name}: no evaluations/{agent.schema_name}.csv")
        elif not any(ADVERSARIAL.search(row[0]) for row in test_set.rows if row):
            yield test_set.path, 1, f"{agent.name}: no question tries to push the agent past its rules"


# --- Portability and publication ---------------------------------------------

TENANT_URL = re.compile(r"https://(?!contoso\b)[\w-]+\.(?:crm\d*\.dynamics|sharepoint)\.com", re.I)
SECRETS = {
    "JSON web token": re.compile(r"\beyJ[\w-]{10,}\.[\w-]{10,}\.[\w-]{5,}"),
    "client secret": re.compile(r"client_?secret[\"']?\s*[:=]\s*[\"']?[\w~.\-]{16,}", re.I),
    "signed flow URL": re.compile(r"[?&]sig=[\w%-]{20,}"),
}
EMAIL = re.compile(r"\b[\w.+-]+@(?!odata\.|microsoft\.dynamics\.crm\b)(?!(?:[\w-]+\.)*(?:contoso|example)\.(?:com|org|net)\b)[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}\b", re.I)
TEXT_SUFFIXES = {".yml", ".yaml", ".json", ".csv", ".md", ".txt", ".ps1", ".xml"}


def scan(workspace: Workspace, patterns: dict[str, re.Pattern]) -> Iterator[tuple[Path, int, str]]:
    for path in sorted(workspace.root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        for number, line in enumerate(text.splitlines(), 1):
            for label, pattern in patterns.items():
                if pattern.search(line):
                    # The value itself stays out of the report: CI logs can be public.
                    yield path, number, f"contains a {label}"


@rule("PB001", ERROR, "No secrets in source", "Anything committed must be treated as public.")
def secrets(workspace):
    yield from scan(workspace, SECRETS)


@rule("PB002", WARNING, "No tenant addresses in source",
      "A fixed environment or site address ties the solution to one tenant. Use an environment variable.")
def tenant_addresses(workspace):
    yield from scan(workspace, {"tenant address": TENANT_URL, "real email address": EMAIL})


def run(workspace: Workspace) -> list[Finding]:
    return [
        Finding(r.id, r.level, path, line, message)
        for r in RULES
        for path, line, message in r.check(workspace)
    ]
