---
name: skill-auditor
description: Audits installed Claude Code skills read-only. It lists every skill, flags broken frontmatter, invalid or duplicate names, missing referenced files and skills whose descriptions overlap, then reports findings without changing anything. Use when the user asks to audit, inventory, review, clean up or check their installed skills, or asks which skills are duplicates, conflict or are broken.
---

# Skill auditor

Run this only when the user asks about their installed skills. Do not run it as part of other tasks.

## 1. Run the audit

The script is `audit.py` in the same folder as this SKILL.md (usually `~/.claude/skills/skill-auditor/audit.py`). It needs Python 3.9+ and nothing else.

Run it from the user's project folder, so the project's `.claude/skills` and `skills/` are included. Write the output to a scratch or temporary folder, never into a skills folder (the script refuses that):

```bash
python3 ~/.claude/skills/skill-auditor/audit.py --project . --out <scratch-dir>/skill-audit
```

By default it scans `~/.claude/skills` (including `synced/` built-in skills), `<project>/.claude/skills` and `<project>/skills`. Useful options:

- `--include-plugins`: also scan `skills/` folders under `~/.claude/plugins`. Add it when the user has plugins or asks about all skills.
- `--root DIR`: scan another folder that holds skill folders (repeatable). Pass the parent of the skill folders, not a skill folder.
- `--no-defaults`: scan only `--root` folders, e.g. to audit a downloaded repo before installing it.
- `--threshold 0.35`: report weaker overlaps (default 0.45, range 0 to 1). Raise it if the list is noisy.

It writes `report.md` (summary, findings, overlap), `inventory.md` (every skill), and `skill-index.json` / `analysis.json` (full data).

## 2. Read the report and summarize

Read `report.md`. Open `analysis.json` only for details the report cuts off. Tell the user:

1. What was scanned and how many skills were found. Mention any folders they might expect that are missing.
2. **Errors and warnings** first, grouped by type, with the skill names and paths as evidence. The ones that matter most:
   - `duplicate_name`, `same_name_as_synced`, `near_duplicate_name`, `identical_copies`: more than one skill under one name. Claude sees both, so which one gets used is unpredictable.
   - `missing_description`, `frontmatter_issue`: Claude cannot tell when to use the skill.
   - `missing_linked_file`: instructions point at a file that is not there.
3. **Potential overlap**: the strongest pairs and groups. Say these are *potential*. The score compares names and descriptions only, so read both SKILL.md files before saying one does the other's job.
4. **Suggestions** (`info`) briefly, as a count by type with a few examples, unless the user wants all of them.

Keep the summary short. Link to the report path for the rest.

## 3. Recommend, do not change

Do not edit, rename, move, merge, disable or delete any skill as part of the audit. Recommend specific changes, such as "remove `~/.claude/skills/pdf`, which duplicates the built-in `pdf`", and make them only after the user explicitly approves each one.

## Limits

- Overlap is a word-similarity heuristic. It misses skills that do the same job in different words and can pair skills that only share vocabulary.
- `missing_referenced_file` comes from backticked paths under folders such as scripts/ or references/. It is often an example or an output path, not a bug.
- The frontmatter parser covers common YAML (scalars, quoted values, `|`/`>` blocks, lists), not all of YAML.
- Instruction conflicts between skills are not detected.
