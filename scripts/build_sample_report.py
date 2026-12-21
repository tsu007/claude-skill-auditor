#!/usr/bin/env python3
"""Build docs/sample-report.md from a small set of demo skills.

The demo skills are created in a temporary folder (not committed as SKILL.md
files, so they never show up in a real audit). Run after changing checks or
report layout:

    python3 scripts/build_sample_report.py          # rewrite docs/sample-report.md
    python3 scripts/build_sample_report.py --check  # exit 1 if it is out of date (CI)
"""
from __future__ import annotations

import argparse
import re
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from src.analyze import analyze  # noqa: E402
from src.discover import discover  # noqa: E402
from src.report import render_report  # noqa: E402

TARGET = REPO / "docs" / "sample-report.md"

# folder -> SKILL.md text. Each one shows at least one check.
DEMO = {
    "csv-tidy": "---\nname: csv-tidy\ndescription: Cleans and normalizes CSV files (headers, dates, encodings). Use when the user asks to tidy, fix or normalize a CSV file.\n---\nSee [the rules](references/rules.md).\n",
    "csv-cleaner": "---\nname: csv-cleaner\ndescription: Cleans CSV files, normalizes headers and dates, and fixes encodings. Use when the user wants a CSV file tidied or normalized.\n---\nClean the file.\n",
    "pdf": "---\nname: pdf\ndescription: Fills, merges and splits PDF files. Use when the user works with PDF files.\n---\nUse pypdf.\n",
    "synced/bucket/pdf": "---\nname: pdf\ndescription: Built-in PDF skill for reading, creating and editing PDF documents. Use whenever a PDF is involved.\n---\nBuilt-in.\n",
    "slack-notify": "---\nname: slack-notify\ndescription: Posts a message to Slack. Use when the user asks to notify a channel.\n---\nPost it.\n",
    "slack_notify": "---\nname: slack_notify\ndescription: Sends Slack messages to a channel. Use when asked to notify Slack.\n---\nSend it.\n",
    "Meeting Notes": "---\nname: Meeting Notes\ndescription: Summarizes meetings.\n---\nRun `scripts/summarize.py` on the transcript.\n",
    "no-description": "---\nname: no-description\n---\nDoes something.\n",
}


def build() -> str:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "skills"
        for folder, text in DEMO.items():
            d = root / folder
            d.mkdir(parents=True)
            (d / "SKILL.md").write_text(text, encoding="utf-8")
        (root / "csv-tidy" / "references").mkdir()
        index = discover([(root, "user")])
        report = render_report(index, analyze(index))
        real_root = str(root.resolve())
    report = report.replace(real_root, "~/.claude/skills")
    report = re.sub(r"Generated \S+\.", "Generated from the demo skills in scripts/build_sample_report.py.", report)
    return report


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--check", action="store_true", help="Fail if docs/sample-report.md is out of date")
    args = p.parse_args()
    report = build()
    if args.check:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current.replace("\r\n", "\n") != report:
            print("docs/sample-report.md is out of date. Run: python3 scripts/build_sample_report.py")
            return 1
        print("docs/sample-report.md is up to date.")
        return 0
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(report, encoding="utf-8", newline="\n")
    print(f"Wrote {TARGET.relative_to(REPO)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
