"""Accepted findings. Each needs a reason and an end date, so none lasts forever."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from fnmatch import fnmatch
from pathlib import Path

import yaml

from .rules import RULES, Finding
from .source import SourceError, read_text


@dataclass(frozen=True)
class Waiver:
    rule: str
    path: str
    reason: str
    until: date

    def covers(self, finding: Finding, root: Path, today: date) -> bool:
        relative = finding.path.relative_to(root).as_posix()
        return self.rule == finding.rule and today <= self.until and fnmatch(relative, self.path)


def load_waivers(root: Path) -> list[Waiver]:
    path = Path(root) / "agentgate.yml"
    if not path.exists():
        return []
    try:
        entries = (yaml.safe_load(read_text(path)) or {}).get("waivers") or []
        waivers = [Waiver(e["rule"], e["path"], str(e["reason"]).strip(), e["until"]) for e in entries]
    except (yaml.YAMLError, KeyError, TypeError, AttributeError) as error:
        raise SourceError(f"{path}: each waiver needs rule, path, reason and until ({error!r})") from error
    known = {r.id for r in RULES}
    for waiver in waivers:
        if waiver.rule not in known:
            raise SourceError(f"{path}: unknown rule {waiver.rule}")
        if not waiver.reason or type(waiver.until) is not date:
            raise SourceError(f"{path}: waiver for {waiver.rule} needs a reason and a date such as 2027-03-31")
    return waivers
