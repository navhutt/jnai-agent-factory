"""Turn findings into text, Markdown, or SARIF for GitHub code scanning."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

from . import __version__
from .rules import ERROR, NOTE, RULES, WARNING, Finding

ORDER = {ERROR: 0, WARNING: 1, NOTE: 2}


def ordered(findings: list[Finding]) -> list[Finding]:
    return sorted(findings, key=lambda f: (ORDER[f.level], f.rule, str(f.path), f.line))


def summary(agents: int, findings: list[Finding], waived: int) -> str:
    counts = Counter(f.level for f in findings)
    text = f"{agents} agents, {len(RULES)} rules: {counts[ERROR]} errors, {counts[WARNING]} warnings"
    return text + (f", {waived} waived" if waived else "")


def as_text(root: Path, agents: int, findings: list[Finding], waived: int) -> str:
    lines = [
        f"{f.level.upper():7} {f.rule}  {f.path.relative_to(root).as_posix()}:{f.line}\n        {f.message}"
        for f in ordered(findings)
    ]
    return "\n".join([*lines, summary(agents, findings, waived)])


def as_markdown(root: Path, agents: int, findings: list[Finding], waived: int) -> str:
    lines = [f"### agentgate: {summary(agents, findings, waived)}", ""]
    if findings:
        lines += ["| Level | Rule | Where | Finding |", "| --- | --- | --- | --- |"]
        for f in ordered(findings):
            message = f.message.replace("|", "\\|")
            lines.append(f"| {f.level} | {f.rule} | `{f.path.relative_to(root).as_posix()}:{f.line}` | {message} |")
    return "\n".join(lines)


def as_sarif(root: Path, agents: int, findings: list[Finding], waived: int) -> str:
    return json.dumps({
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {"driver": {
                "name": "agentgate",
                "version": __version__,
                "rules": [{
                    "id": r.id,
                    "shortDescription": {"text": r.title},
                    "fullDescription": {"text": r.why},
                    "defaultConfiguration": {"level": r.level},
                } for r in RULES],
            }},
            "results": [{
                "ruleId": f.rule,
                "level": f.level,
                "message": {"text": f.message},
                "locations": [{"physicalLocation": {
                    "artifactLocation": {"uri": (root / f.path.relative_to(root)).as_posix()},
                    "region": {"startLine": f.line},
                }}],
            } for f in ordered(findings)],
        }],
    }, indent=2)


FORMATS = {"text": as_text, "markdown": as_markdown, "sarif": as_sarif}
