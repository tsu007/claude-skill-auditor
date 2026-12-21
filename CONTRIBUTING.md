# Contributing

Thanks for helping. Bug reports, false-positive reports, new checks and docs fixes are all welcome, and small pull requests are the easiest to review.

## Ground rules

These keep the tool safe to run on anyone's machine. Pull requests that break them won't be merged.

1. **Read-only.** The tool never writes, moves or deletes anything in a scanned folder. It writes only to `--out`.
2. **Standard library only.** No third-party packages, so people can run it with nothing but Python.
3. **Python 3.9+** on Linux, macOS and Windows. CI checks all three.
4. **Findings are evidence, not verdicts.** Wording says "potential" or "probably" when a check can be wrong, and each finding names the file it is about.

## Set up

```bash
git clone https://github.com/<you>/claude-skill-auditor.git
cd claude-skill-auditor
python3 -m unittest discover -s tests
```

There is nothing to install. Try it on your own skills with:

```bash
python3 audit.py --out /tmp/skill-audit
```

## Where things live

| Path | What it does |
|---|---|
| `audit.py` | Command-line entry point: options, the `--out` guard, `--fail-on` |
| `src/discover.py` | Finds `SKILL.md` files and parses frontmatter |
| `src/analyze.py` | All checks and overlap scoring |
| `src/report.py` | Renders `report.md` and `inventory.md` |
| `tests/test_auditor.py` | Tests (`unittest`) |
| `scripts/build_sample_report.py` | Demo skills and `docs/sample-report.md` |
| `SKILL.md` | Instructions Claude follows when the tool is used as a skill |

## Adding or changing a check

1. Add the check in `src/analyze.py`: per-skill checks go in `check_skill`, checks across skills in `check_names` or a new function called from `analyze`. Create findings with `_finding(type, severity, skill, detail)`.
2. Pick a severity:
   - `error`: Claude cannot use the skill properly (no description, unreadable file).
   - `warning`: likely to cause wrong or unpredictable behavior (name clashes, broken links).
   - `info`: style or advice, and anything with a meaningful false-positive rate.
3. Add a test in `tests/test_auditor.py` that fails without your change. Include a case that must **not** trigger the check if false positives are possible.
4. Add a row to the **Checks** table in `README.md`. If Claude should treat the finding specially, mention it in `SKILL.md`.
5. If the check shows up in the demo, add a demo skill to `DEMO` in `scripts/build_sample_report.py`, then run `python3 scripts/build_sample_report.py`.
6. Add a line under **Unreleased** in `CHANGELOG.md`.

### Reporting a false positive

False positives are bugs. Open an issue with the smallest `SKILL.md` that triggers the finding and say why it is wrong. A failing test case in a pull request is even better.

## Before you open a pull request

```bash
python3 -m unittest discover -s tests
python3 scripts/build_sample_report.py --check
```

- Keep pull requests focused: one check or fix per pull request.
- Match the existing style: type hints, short functions, plain-English finding messages that say what is wrong and why it matters.
- Commits don't need a special format. Describe what changed and why.

## Releases

Maintainers update `CHANGELOG.md`, tag `vX.Y.Z` and create a GitHub release with the changelog section as notes.

## Conduct

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md).
