"""Read agent source as `pac copilot clone` writes it to disk."""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import yaml

AGENT_FILE = "agent.mcs.yml"


class SourceError(Exception):
    """The source could not be read, so no verdict is possible."""


@dataclass
class Document:
    path: Path
    text: str
    data: dict

    def line_of(self, needle: str) -> int:
        """First line containing `needle`, or 1. Good enough to jump to."""
        for number, line in enumerate(self.text.splitlines(), 1):
            if needle in line:
                return number
        return 1


@dataclass
class Agent:
    folder: Path
    name: str
    schema_name: str
    definition: Document
    settings: Document
    connected: list[Document] = field(default_factory=list)
    tools: list[Document] = field(default_factory=list)
    flows: list["Flow"] = field(default_factory=list)


@dataclass
class Flow:
    document: Document
    id: str
    name: str

    @property
    def definition(self) -> dict:
        return self.document.data.get("properties", {}).get("definition", {})


@dataclass
class TestSet:
    path: Path
    header: list[str]
    rows: list[list[str]]


@dataclass
class Workspace:
    root: Path
    agents: list[Agent]
    test_sets: dict[str, TestSet]


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError) as error:
        raise SourceError(f"{path}: {error}") from error


_PLAIN_VALUE = re.compile(r"^(\s*(?:- )?[\w$.]+: )(?![\"'|>\[{&*!])(.*: .*)$")


def parse_yaml(path: Path) -> Document:
    """Parse one .mcs.yml file.

    Copilot Studio writes descriptions such as `modelDescription: Search by
    status. Accepted labels: New, Closed` without quotes. Strict YAML rejects
    the second colon, so those values are quoted before a second attempt.
    """
    text = read_text(path)
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError:
        quoted = "\n".join(
            _PLAIN_VALUE.sub(lambda m: m[1] + json.dumps(m[2], ensure_ascii=False), line)
            for line in text.splitlines()
        )
        try:
            data = yaml.safe_load(quoted)
        except yaml.YAMLError as error:
            raise SourceError(f"{path}: not readable as YAML: {error}") from error
    if not isinstance(data, dict):
        raise SourceError(f"{path}: expected a mapping at the top level")
    return Document(path, text, data)


def parse_json(path: Path) -> Document:
    text = read_text(path)
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise SourceError(f"{path}: not readable as JSON: {error}") from error
    if not isinstance(data, dict):
        raise SourceError(f"{path}: expected an object at the top level")
    return Document(path, text, data)


def load_flow(folder: Path) -> Flow:
    document = parse_json(folder / "workflow.json")
    metadata_path = folder / "metadata.yml"
    metadata = parse_yaml(metadata_path).data if metadata_path.exists() else {}
    return Flow(document, str(metadata.get("workflowId", "")), str(metadata.get("name", folder.name)))


def load_agent(folder: Path) -> Agent:
    settings_path = folder / "settings.mcs.yml"
    if not settings_path.exists():
        raise SourceError(f"{folder}: settings.mcs.yml is missing")
    settings = parse_yaml(settings_path)
    return Agent(
        folder=folder,
        name=str(settings.data.get("displayName") or folder.name),
        schema_name=str(settings.data.get("schemaName") or ""),
        definition=parse_yaml(folder / AGENT_FILE),
        settings=settings,
        connected=[parse_yaml(p) for p in sorted((folder / "agents").glob("*.mcs.yml"))],
        tools=[parse_yaml(p) for p in sorted((folder / "actions").glob("*.mcs.yml"))],
        flows=[load_flow(p.parent) for p in sorted((folder / "workflows").glob("*/workflow.json"))],
    )


def load_test_set(path: Path) -> TestSet:
    rows = list(csv.reader(read_text(path).splitlines()))
    return TestSet(path, rows[0] if rows else [], [row for row in rows[1:] if any(row)])


def load_workspace(root: Path) -> Workspace:
    root = Path(root)
    folders = sorted(p.parent for p in root.rglob(AGENT_FILE))
    if not folders:
        raise SourceError(f"{root}: no {AGENT_FILE} found below this folder")
    return Workspace(
        root=root,
        agents=[load_agent(folder) for folder in folders],
        test_sets={p.stem: load_test_set(p) for p in sorted((root / "evaluations").glob("*.csv"))},
    )
