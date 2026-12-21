# Changelog

All notable changes are listed here. The project uses [semantic versioning](https://semver.org/).

## Unreleased

## 2.0.0

### Added
- `audit.py`: runs discovery, analysis and the report in one command.
- `--project`, `--include-plugins`, `--no-defaults`, `--recursive`, `--threshold`, `--max-pairs`, `--json`.
- `--fail-on {error,warning,info}` exits with status 1 when findings reach that severity, for CI.
- Checks: `duplicate_name`, `near_duplicate_name`, `same_name_as_synced`, `identical_copies`, `invalid_name`, `name_too_long`, `name_folder_mismatch`, `missing_name`, `description_too_long`, `description_too_short`, `description_no_trigger`, `description_has_tags`, `empty_body`, `large_body`, `nested_skill`, `deep_skill`, `missing_referenced_file`.
- Groups of three or more similar skills in the overlap section.
- `report.md` with a summary table; `inventory.md` with scope per skill.
- Tests, CI on Linux, macOS and Windows, and a generated sample report.

### Changed
- Overlap uses TF-IDF cosine similarity of name and description, so shared template wording no longer creates overlap. A 864-skill repo went from 295,315 reported pairs to 76.
- The frontmatter parser handles lists, `|` and `>` blocks, continuation lines, BOM and CRLF.
- Project folders are resolved from `--project` (default: current folder), not from the tool's own folder.
- Output goes to `--out` (default `./skill-audit`) and is refused inside a scanned folder.
- Link checks skip code blocks, URLs, anchors and link titles.
- Skill IDs are a hash of the path, so they are stable between runs; output is sorted.

## 1.0.0

- First version: discovery, Jaccard description overlap, frontmatter and link checks, three Markdown reports.
