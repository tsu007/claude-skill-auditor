"""Tests for the skill auditor. Run: python3 -m unittest discover -s tests"""
from __future__ import annotations

import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import audit  # noqa: E402
from src.analyze import analyze  # noqa: E402
from src.discover import discover, parse_frontmatter  # noqa: E402


def write_skill(root: Path, folder: str, frontmatter: str, body: str = "Do the thing.\n") -> Path:
    d = root / folder
    d.mkdir(parents=True, exist_ok=True)
    (d / "SKILL.md").write_text(f"---\n{frontmatter}\n---\n{body}", encoding="utf-8")
    return d


def types(result: dict) -> set[str]:
    return {f["type"] for f in result["findings"]}


class FrontmatterTests(unittest.TestCase):
    def test_simple_and_quoted(self):
        meta, warnings, start = parse_frontmatter('---\nname: x\ndescription: "Use when: things happen"\n---\nbody')
        self.assertEqual(meta, {"name": "x", "description": "Use when: things happen"})
        self.assertEqual(warnings, [])
        self.assertEqual(start, 4)

    def test_block_scalars(self):
        meta, warnings, _ = parse_frontmatter("---\ndescription: >\n  one\n  two\n\n  three\nnotes: |\n  a\n  b\n---\n")
        self.assertEqual(meta["description"], "one two\nthree")
        self.assertEqual(meta["notes"], "a\nb")
        self.assertEqual(warnings, [])

    def test_lists_and_plain_continuation(self):
        text = "---\ntags:\n  - rube\n  - 'mcp'\nallowed-tools: [Bash, Read]\ndescription: first line\n  second line\n---\n"
        meta, warnings, _ = parse_frontmatter(text)
        self.assertEqual(meta["tags"], ["rube", "mcp"])
        self.assertEqual(meta["allowed-tools"], ["Bash", "Read"])
        self.assertEqual(meta["description"], "first line second line")
        self.assertEqual(warnings, [])

    def test_bom_crlf_and_errors(self):
        meta, warnings, _ = parse_frontmatter("\ufeff---\r\nname: x\r\n---\r\nbody")
        self.assertEqual(meta, {"name": "x"})
        self.assertEqual(warnings, [])
        self.assertIn("Missing", parse_frontmatter("# no frontmatter")[1][0])
        self.assertIn("Unclosed", parse_frontmatter("---\nname: x\n")[1][0])
        self.assertIn("Duplicate", parse_frontmatter("---\nname: a\nname: b\n---\n")[1][0])


class AnalysisTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "skills"
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_audit(self, **kw):
        return analyze(discover([(self.root, "user")], **kw))

    def test_clean_skill_has_no_findings(self):
        write_skill(self.root, "good-skill", "name: good-skill\ndescription: Formats CSV files neatly. Use when the user asks to tidy a CSV.")
        self.assertEqual(self.run_audit()["findings"], [])

    def test_metadata_checks(self):
        write_skill(self.root, "Bad_Name", "name: Bad_Name\ndescription: short")
        write_skill(self.root, "nodesc", "name: other-name")
        write_skill(self.root, "empty", "name: empty\ndescription: Tidies CSV files. Use when the user asks.", body="")
        (self.root / "nofm").mkdir()
        (self.root / "nofm" / "SKILL.md").write_text("# just markdown\n")
        t = types(self.run_audit())
        for expected in ("invalid_name", "description_too_short", "missing_description",
                         "name_folder_mismatch", "empty_body", "frontmatter_issue", "missing_name"):
            self.assertIn(expected, t)

    def test_links_ignore_code_and_urls(self):
        body = (
            "See [ref](references/real.md), [gone](references/gone.md \"title\"), [web](https://x.y), [a](#anchor).\n"
            "```\n[in code](nothere.md)\n```\n"
            "Run `scripts/missing.py` and `scripts/run.py`.\n"
        )
        d = write_skill(self.root, "linky", "name: linky\ndescription: Checks links in documents. Use when the user asks.", body)
        (d / "references").mkdir()
        (d / "references" / "real.md").write_text("x")
        (d / "scripts").mkdir()
        (d / "scripts" / "run.py").write_text("x")
        targets = {f.get("target") for f in self.run_audit()["findings"]}
        self.assertEqual(targets, {"references/gone.md", "scripts/missing.py"})

    def test_duplicates_and_near_duplicates(self):
        desc = "description: Sends invoices from Zoho. Use when the user asks about invoices."
        write_skill(self.root, "zoho-invoice", "name: zoho-invoice\n" + desc)
        write_skill(self.root, "zoho_invoice", "name: zoho_invoice\n" + desc)
        write_skill(self.root, "copy-a", "name: same\ndescription: Counts words in text. Use when asked.")
        write_skill(self.root, "copy-b", "name: same\ndescription: Counts words in text. Use when asked.")
        result = self.run_audit()
        t = types(result)
        self.assertIn("duplicate_name", t)
        self.assertIn("near_duplicate_name", t)
        self.assertIn("identical_copies", t)
        self.assertTrue(result["overlaps"])

    def test_shared_template_is_not_overlap(self):
        template = "description: Automate {} tasks via Rube MCP (Composio). Always search tools first for current schemas."
        for app in ["stripe", "github", "notion", "asana", "trello", "jira", "slack", "gmail", "hubspot", "airtable"]:
            write_skill(self.root, f"{app}-automation", f"name: {app}-automation\n" + template.format(app.title()))
        result = self.run_audit()
        self.assertEqual(result["overlaps"], [])

    def test_nested_and_synced(self):
        outer = write_skill(self.root, "outer", "name: outer\ndescription: Outer skill. Use when asked.")
        write_skill(outer / "templates", "inner", "name: inner\ndescription: Template copy. Use when asked.")
        write_skill(self.root / "synced" / "bucket", "outer", "name: outer\ndescription: Built-in version. Use when asked.")
        index = discover([(self.root, "user")])
        by_name = {(s["name"], s["scope"]): s for s in index["skills"]}
        self.assertTrue(by_name[("inner", "user")]["nested"])
        self.assertFalse(by_name[("outer", "synced")]["nested"])
        t = types(analyze(index))
        self.assertIn("same_name_as_synced", t)
        self.assertNotIn("duplicate_name", t)
        self.assertNotIn("deep_skill", t)

    def test_overlapping_roots_do_not_hide_skills(self):
        write_skill(self.root / "group", "a-skill", "name: a-skill\ndescription: Does A. Use when asked.")
        index = discover([(self.root, "extra"), (self.root / "group", "extra")])
        (skill,) = index["skills"]
        self.assertEqual(skill["depth"], 1)
        self.assertEqual(skill["scan_root"], str((self.root / "group").resolve()))


class CliTests(unittest.TestCase):
    def test_end_to_end_and_out_guard(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skills"
            write_skill(root, "one", "name: one\ndescription: Does one thing. Use when asked.")
            out = Path(tmp) / "out"
            with redirect_stdout(io.StringIO()):
                self.assertEqual(audit.main(["--no-defaults", "--root", str(root), "--out", str(out)]), 0)
            for name in ("report.md", "inventory.md", "skill-index.json", "analysis.json"):
                self.assertTrue((out / name).is_file(), name)
            self.assertEqual(json.loads((out / "skill-index.json").read_text())["skill_count"], 1)
            before = sorted(p.name for p in root.rglob("*"))
            with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                audit.main(["--no-defaults", "--root", str(root), "--out", str(root / "audit")])
            self.assertEqual(sorted(p.name for p in root.rglob("*")), before)


    def test_fail_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "skills"
            write_skill(root, "Bad_Name", "name: Bad_Name\ndescription: Formats CSV files neatly. Use when asked to tidy a CSV.")
            base = ["--no-defaults", "--root", str(root), "--out", str(Path(tmp) / "out")]
            with redirect_stdout(io.StringIO()):
                self.assertEqual(audit.main(base), 0)
                self.assertEqual(audit.main(base + ["--fail-on", "error"]), 0)
                self.assertEqual(audit.main(base + ["--fail-on", "warning"]), 1)
                self.assertEqual(audit.main(base + ["--fail-on", "info"]), 1)


class SampleReportTests(unittest.TestCase):
    def test_sample_report_is_current(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
        import build_sample_report

        current = build_sample_report.TARGET.read_text(encoding="utf-8").replace("\r\n", "\n")
        self.assertEqual(current, build_sample_report.build(),
                         "docs/sample-report.md is out of date; run python3 scripts/build_sample_report.py")


if __name__ == "__main__":
    unittest.main()
