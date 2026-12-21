# Skill audit

Generated from the demo skills in scripts/build_sample_report.py. Read-only: no skill files were changed.

| Skills loaded | Nested (likely not loaded) | Errors | Warnings | Suggestions | Overlap pairs |
|---|---|---|---|---|---|
| 8 | 0 | 1 | 5 | 2 | 2 |

**Scanned:**

- `~/.claude/skills` (user)

## Errors

### `missing_description` (1)

- **no-description**: No description; Claude cannot tell when to use this skill


## Warnings

### `invalid_name` (2)

- **Meeting Notes**: Name should use only lowercase letters, digits and single hyphens, and not start or end with a hyphen
- **slack_notify**: Name should use only lowercase letters, digits and single hyphens, and not start or end with a hyphen

### `missing_linked_file` (1)

- **csv-tidy**: Markdown link points to missing file: references/rules.md

### `near_duplicate_name` (1)

- **slack-notify**: Names differ only in punctuation or case: slack-notify, slack_notify
  - `…/skills/slack-notify/SKILL.md`
  - `…/skills/slack_notify/SKILL.md`

### `same_name_as_synced` (1)

- **pdf**: 'pdf' is both a synced (built-in) skill and a user skill; both appear in the skill list, so Claude may pick either one
  - `…/skills/pdf/SKILL.md`
  - `…/skills/synced/bucket/pdf/SKILL.md`


## Suggestions

### `description_too_short` (1)

- **Meeting Notes**: Description is only 20 characters; say what it does and when to use it

### `missing_referenced_file` (1)

- **Meeting Notes**: Mentions `scripts/summarize.py`, which is not in the skill folder (may be an output path or example)


## Potential overlap

> Similar names and descriptions are a reason to compare two skills, not proof that one is redundant.

### Most similar pairs

| Similarity | Skill A | Skill B | Shared terms |
|---|---|---|---|
| 0.89 (high) | slack-notify | slack_notify | slack, notify, channel, message |
| 0.62 (medium) | csv-cleaner | csv-tidy | csv, file, normalize, clean, date, encoding, header |

## Limits

- Overlap is TF-IDF cosine similarity of names and descriptions: a prompt for manual review, not proof of duplication.
- Wording shared by many skills (such as a common template) is down-weighted, so it alone does not create overlap.
- Instruction conflicts depend on the task and are not detected.
