# Claude Skill Auditor

[![CI](https://github.com/tsu007/claude-skill-auditor/actions/workflows/ci.yml/badge.svg)](https://github.com/tsu007/claude-skill-auditor/actions/workflows/ci.yml)

Find duplicate, clashing and broken [Claude Code skills](https://code.claude.com/docs/en/skills) before they confuse Claude.

Installing skill packs in bulk is easy. Afterwards it's hard to see that two skills share a name, that one shadows a built-in skill, or that half of them describe the same job. This tool lists every skill and reports those problems. It never changes your files.

- **Name clashes:** duplicate names, names that differ only by `-`/`_`, skills that share a name with a built-in one, identical copies.
- **Overlap:** skills whose names and descriptions are similar, ranked and grouped. Shared template wording is ignored.
- **Hygiene:** broken frontmatter, missing or weak descriptions, invalid names, links to missing files.
- **Safe:** read-only, Python 3.9+, standard library only, works on Linux, macOS and Windows.

See a [sample report](docs/sample-report.md).

## Install

As a Claude Code skill (then ask Claude to "audit my skills"):

```bash
git clone https://github.com/tsu007/claude-skill-auditor.git ~/.claude/skills/skill-auditor
```

Clone it into a folder named `skill-auditor`, which matches the skill's `name`.

Or run it directly without installing:

```bash
git clone https://github.com/tsu007/claude-skill-auditor.git
python3 claude-skill-auditor/audit.py --out /tmp/skill-audit
```

## Usage

```bash
python3 audit.py --project /path/to/project --out /tmp/skill-audit
```

This writes four files to `--out`:

| File | Contents |
|---|---|
| `report.md` | Summary table, findings by severity, overlap groups and pairs |
| `inventory.md` | Every skill with scope, description, date and location |
| `skill-index.json` | Raw inventory (frontmatter, sizes, paths) |
| `analysis.json` | All findings and overlap pairs |

Audit a skill pack before installing it:

```bash
python3 audit.py --no-defaults --root ./some-skill-pack --out /tmp/pack-audit
```

### What is scanned

| Folder | Scope |
|---|---|
| `~/.claude/skills` | `user` (`synced/…` inside it: `synced`) |
| `<project>/.claude/skills`, `<project>/skills` | `project` |
| `skills/` folders under `~/.claude/plugins` (with `--include-plugins`) | `plugin` |
| each `--root DIR` | `extra` |

### Options

| Option | Default | Meaning |
|---|---|---|
| `--project DIR` | `.` | Project whose skill folders are scanned |
| `--root DIR` | — | Extra folder that holds skill folders; repeatable |
| `--include-plugins` | off | Also scan plugin skill folders |
| `--no-defaults` | off | Scan only `--root` folders |
| `--recursive` | off | Treat SKILL.md files inside other skills as skills too |
| `--threshold N` | `0.45` | Similarity (0–1) needed to report an overlap |
| `--max-pairs N` | `200` | Most overlap pairs kept in `analysis.json` |
| `--out DIR` | `./skill-audit` | Output folder; must be outside every scanned folder |
| `--json` | off | Print the summary as JSON |
| `--fail-on LEVEL` | `never` | Exit with status 1 if any finding is `error`, `warning` or `info` or worse |

The three steps still run separately if you need them: `python3 -m src.discover`, `python3 -m src.analyze` and `python3 -m src.report`, run from this folder.


### In CI

Check a repository of skills on every pull request:

```yaml
- uses: actions/checkout@v4
- uses: actions/setup-python@v5
  with:
    python-version: "3.12"
- run: git clone --depth 1 https://github.com/tsu007/claude-skill-auditor.git "$RUNNER_TEMP/auditor"
- run: python "$RUNNER_TEMP/auditor/audit.py" --no-defaults --root skills --out "$RUNNER_TEMP/audit" --fail-on warning
```

## Checks

| Finding | Severity | What it means |
|---|---|---|
| `frontmatter_issue` | error / warning | Missing or unclosed frontmatter, duplicate keys, unparsable lines |
| `missing_description` | error | No description, so Claude cannot decide when to use the skill |
| `scan_error`, `unreadable` | error | A SKILL.md could not be read |
| `duplicate_name` | warning | Two loaded skills share a name |
| `same_name_as_synced` | warning | A user or project skill has the same name as a synced built-in |
| `near_duplicate_name` | warning | Names differ only by `-`/`_`, spaces or case |
| `identical_copies` | warning | Byte-identical SKILL.md files |
| `invalid_name`, `name_too_long` | warning | Name is not lowercase letters, digits and hyphens, or exceeds 64 characters |
| `description_too_long` | warning | Over 1024 characters |
| `missing_linked_file` | warning | A relative Markdown link points to a missing file |
| `empty_body` | warning | No instructions after the frontmatter |
| `missing_name`, `name_folder_mismatch` | warning / info | No `name`, or it differs from the folder name |
| `description_too_short`, `description_no_trigger`, `description_has_tags` | info | The description may not trigger reliably |
| `missing_referenced_file` | info | A backticked `scripts/…`, `references/…` or `assets/…` path is missing (often an example) |
| `large_body` | info | SKILL.md body over 500 lines |
| `nested_skill`, `deep_skill` | info | SKILL.md inside another skill, or deeper than `<folder>/<skill>/SKILL.md` |

### Overlap

Each skill's name and description become a TF-IDF vector, and every pair is compared by cosine similarity. Words that many skills share, such as a common template ("Automate X tasks via …"), get little weight, so a shared template alone does not count as overlap. Pairs at or above `--threshold` are listed. Groups of three or more are built only from pairs scoring 0.6 or higher, so weak links do not chain unrelated skills together.

Overlap is a reason to compare two skills by hand, not proof that one is redundant.

## Safety

- Skill folders are only read. The tool writes only to `--out` and refuses an `--out` inside a scanned folder.
- It never edits, moves, renames or deletes skills.

## Contributing

Bug reports, false-positive reports and new checks are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains the layout, how to add a check, and the few rules every change keeps (read-only, standard library only, Python 3.9+). Run the tests with:

```bash
python3 -m unittest discover -s tests
```

See [CHANGELOG.md](CHANGELOG.md) for what changed between versions.

## License

[MIT](LICENSE)
