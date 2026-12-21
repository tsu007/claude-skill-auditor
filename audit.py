#!/usr/bin/env python3
"""Audit installed Claude Code skills in one step: discover, analyze, report.

Read-only for skills: writes only skill-index.json, analysis.json, report.md
and inventory.md into --out, and refuses an --out inside a scanned folder.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from src.analyze import SEVERITY_ORDER, add_analyze_args, analyze  # noqa: E402
from src.discover import add_discover_args, build_roots, discover  # noqa: E402
from src.report import render  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    add_discover_args(p)
    add_analyze_args(p)
    p.add_argument("--out", default="skill-audit", help="Folder for the results (default: ./skill-audit)")
    p.add_argument("--json", action="store_true", help="Print the summary as JSON")
    p.add_argument("--fail-on", choices=["error", "warning", "info", "never"], default="never",
                   help="Exit with status 1 if any finding is at least this severe (for CI). Default: never")
    args = p.parse_args(argv)

    roots = build_roots(args.project, args.root, args.include_plugins, args.no_defaults)
    out = Path(args.out).expanduser().resolve()
    for root, _ in roots:
        r = root.expanduser().resolve()
        if r.is_dir() and (out == r or r in out.parents):
            p.error(f"--out {out} is inside scanned folder {r}; choose a folder outside your skills")

    index = discover(roots, args.recursive)
    analysis = analyze(index, args.threshold, args.max_pairs)
    out.mkdir(parents=True, exist_ok=True)
    (out / "skill-index.json").write_text(json.dumps(index, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "analysis.json").write_text(json.dumps(analysis, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, content in render(index, analysis).items():
        (out / name).write_text(content, encoding="utf-8")

    s = analysis["summary"]
    if args.json:
        print(json.dumps({"out": str(out), "scan_roots": index["scan_roots"], **s}, indent=2))
    else:
        f = s["findings"]
        print(f"Scanned {len(index['scan_roots'])} folder(s): {s['skills']} skill(s), {s['nested']} nested")
        for r in index["scan_roots"]:
            print(f"  - {r['path']} ({r['scope']})")
        print(f"Findings: {f.get('error', 0)} error(s), {f.get('warning', 0)} warning(s), {f.get('info', 0)} suggestion(s)")
        print(f"Potential overlap: {s['overlap_pairs']} pair(s), {s['overlap_clusters']} group(s) of 3+")
        print(f"Report: {out / 'report.md'}")
    return exit_code(analysis, args.fail_on)


def exit_code(analysis: dict, fail_on: str) -> int:
    """1 if any finding is at least as severe as fail_on, else 0."""
    if fail_on == "never":
        return 0
    limit = SEVERITY_ORDER[fail_on]
    return int(any(SEVERITY_ORDER[f["severity"]] <= limit for f in analysis["findings"]))


if __name__ == "__main__":
    sys.exit(main())
