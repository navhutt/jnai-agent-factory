from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path

from .report import FORMATS
from .rules import ERROR, RULES, run
from .source import SourceError, load_workspace
from .waivers import load_waivers


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="agentgate", description="Release checks for Copilot Studio agent source.")
    parser.add_argument("root", nargs="?", type=Path, help="folder that holds the cloned agents")
    parser.add_argument("--format", choices=FORMATS, default="text")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    parser.add_argument("--list-rules", action="store_true")
    args = parser.parse_args(argv)

    if args.list_rules:
        for r in RULES:
            print(f"{r.id}  {r.level:7}  {r.title}\n                {r.why}")
        return 0
    if args.root is None:
        parser.error("give the folder that holds the cloned agents")

    try:
        workspace = load_workspace(args.root)
        waivers = load_waivers(args.root)
    except SourceError as error:
        print(f"agentgate: {error}", file=sys.stderr)
        return 2

    findings, waived = [], 0
    for finding in run(workspace):
        if any(w.covers(finding, args.root, date.today()) for w in waivers):
            waived += 1
        else:
            findings.append(finding)

    print(FORMATS[args.format](args.root, len(workspace.agents), findings, waived))
    return int(bool(findings) if args.strict else any(f.level == ERROR for f in findings))
