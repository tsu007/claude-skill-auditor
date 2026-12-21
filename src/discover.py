"""Discover Claude Code skills and write a JSON inventory (read-only)."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path

SCHEMA_VERSION = 2
MAX_FRONTMATTER_LINES = 200
_BLOCK_SCALAR = re.compile(r"^[|>][+-]?\d*$")
_KEY_LINE = re.compile(r"^([A-Za-z0-9_][A-Za-z0-9_.-]*)\s*:(.*)$")


# --------------------------------------------------------------------------
# Frontmatter
# --------------------------------------------------------------------------

def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        inner = value[1:-1]
        return inner.replace("''", "'") if value[0] == "'" else inner.replace('\\"', '"')
    return value


def _inline_list(value: str) -> list[str] | None:
    if value.startswith("[") and value.endswith("]"):
        inner = value[1:-1].strip()
        return [_unquote(x) for x in inner.split(",") if x.strip()] if inner else []
    return None


def parse_frontmatter(text: str) -> tuple[dict, list[str], int]:
    """Parse simple YAML frontmatter without third-party dependencies.

    Handles `key: value`, quoted values, block scalars (`|`, `>`), indented
    continuation lines, `- item` lists and `[a, b]` inline lists. Nested
    mappings are kept as raw text. Returns (data, warnings, body_start_line).
    """
    text = text.lstrip("\ufeff")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return {}, ["Missing YAML frontmatter (file must start with '---')"], 0
    end = next((i for i in range(1, min(len(lines), MAX_FRONTMATTER_LINES))
                if lines[i].strip() in ("---", "...")), None)
    if end is None:
        return {}, ["Unclosed YAML frontmatter (no closing '---')"], 0

    data: dict = {}
    warnings: list[str] = []
    i = 1
    while i < end:
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        if line[:1] in (" ", "\t"):
            warnings.append(f"Unexpected indented frontmatter line {i + 1}: {line.strip()[:80]}")
            i += 1
            continue
        m = _KEY_LINE.match(line)
        if not m:
            warnings.append(f"Unparsed frontmatter line {i + 1}: {line.strip()[:80]}")
            i += 1
            continue
        key, value = m.group(1), m.group(2).strip()
        if key in data:
            warnings.append(f"Duplicate frontmatter key '{key}' (line {i + 1})")
        # Collect indented continuation lines.
        j = i + 1
        block: list[str] = []
        while j < end and (not lines[j].strip() or lines[j][:1] in (" ", "\t")):
            block.append(lines[j])
            j += 1
        while block and not block[-1].strip():
            block.pop()
        stripped = [b.strip() for b in block]

        if _BLOCK_SCALAR.match(value):
            if value.startswith("|"):
                data[key] = "\n".join(stripped).strip()
            else:  # folded: blank lines become newlines, others join with spaces
                paras, cur = [], []
                for s in stripped:
                    if s:
                        cur.append(s)
                    elif cur:
                        paras.append(" ".join(cur))
                        cur = []
                if cur:
                    paras.append(" ".join(cur))
                data[key] = "\n".join(paras)
        elif value == "" and stripped and all(s.startswith("- ") or s == "-" for s in stripped if s):
            data[key] = [_unquote(s[1:].strip()) for s in stripped if s]
        elif value == "" and stripped:
            data[key] = "\n".join(stripped)  # nested mapping: keep raw
        else:
            listed = _inline_list(value)
            if listed is not None:
                data[key] = listed
            else:
                # Plain multi-line scalars fold into one line.
                full = " ".join([value] + [s for s in stripped if s])
                data[key] = _unquote(full)
        i = j
    return data, warnings, end + 1


# --------------------------------------------------------------------------
# Discovery
# --------------------------------------------------------------------------

def default_roots(project: Path, home: Path | None = None) -> list[tuple[Path, str]]:
    home = home or Path.home()
    return [
        (home / ".claude" / "skills", "user"),
        (project / ".claude" / "skills", "project"),
        (project / "skills", "project"),
    ]


def plugin_roots(home: Path | None = None) -> list[tuple[Path, str]]:
    """Skill folders inside installed plugins (`<plugin>/skills`)."""
    base = (home or Path.home()) / ".claude" / "plugins"
    if not base.is_dir():
        return []
    found = []
    for skills_dir in sorted(base.glob("**/skills")):
        # Stay shallow: plugin caches can hold many versions and node_modules.
        if skills_dir.is_dir() and "node_modules" not in skills_dir.parts and len(skills_dir.relative_to(base).parts) <= 6:
            found.append((skills_dir, "plugin"))
    return found


def _stable_id(path: Path) -> str:
    return "skill-" + hashlib.sha1(str(path).encode("utf-8")).hexdigest()[:10]


def _read_skill(skill_md: Path, root: Path, scope: str, nested: bool) -> dict:
    raw = skill_md.read_text(encoding="utf-8", errors="replace")
    meta, warnings, body_start = parse_frontmatter(raw)
    body_lines = raw.lstrip("\ufeff").splitlines()[body_start:]
    stat = skill_md.stat()
    name = meta.get("name")
    description = meta.get("description", "")
    return {
        "id": _stable_id(skill_md),
        "name": name if isinstance(name, str) and name else skill_md.parent.name,
        "name_declared": isinstance(name, str) and bool(name),
        "dir_name": skill_md.parent.name,
        "description": description if isinstance(description, str) else " ".join(map(str, description)),
        "metadata": meta,
        "scope": scope,
        "nested": nested,
        "skill_md": str(skill_md),
        "skill_dir": str(skill_md.parent),
        "scan_root": str(root),
        "last_modified": dt.datetime.fromtimestamp(stat.st_mtime, dt.timezone.utc).isoformat(timespec="seconds"),
        "size_bytes": stat.st_size,
        "body_lines": len(body_lines),
        "body_empty": not any(line.strip() for line in body_lines),
        "warnings": warnings,
    }


def discover(roots: list[tuple[Path, str]], recursive: bool = False) -> dict:
    """Index skills in each root.

    Claude Code loads `<root>/<skill>/SKILL.md`. Deeper SKILL.md files are
    indexed too (grouping folders such as `synced/<bucket>/<skill>` are real
    skills), except one inside another skill's folder, which is marked
    `nested` and left out of name and overlap checks unless recursive=True.
    """
    seen: set[Path] = set()
    skills, errors, scanned = [], [], []
    resolved_roots = []
    for root, scope in roots:
        root = root.expanduser()
        try:
            root = root.resolve()
        except OSError:
            pass
        if root.is_dir() and all(root != r for r, _ in resolved_roots):
            resolved_roots.append((root, scope))
            scanned.append({"path": str(root), "scope": scope})

    # Pass 1: <root>/<skill>/SKILL.md from every root, so a root that contains
    # another root cannot claim the inner root's skills. Pass 2: deeper files.
    candidates = []
    for root, scope in resolved_roots:
        candidates += [(p, root, scope) for p in sorted(root.glob("*/SKILL.md"))]
    for root, scope in resolved_roots:
        if (root / "SKILL.md").is_file():
            candidates.append((root / "SKILL.md", root, scope))
        candidates += [(p, root, scope) for p in sorted(root.rglob("SKILL.md")) if len(p.relative_to(root).parts) > 2]

    skill_dirs = {p.parent.resolve() for p, _, _ in candidates}
    for path, root, scope in candidates:
        try:
            resolved = path.resolve()
            if resolved in seen or not resolved.is_file():
                continue
            seen.add(resolved)
            rel = path.relative_to(root)
            # Inside another skill's folder (templates, examples, vendored copies):
            # Claude Code does not load these as skills.
            inside_skill = any(a in skill_dirs for a in resolved.parent.parents) and resolved.parent != root.resolve()
            entry_scope = "synced" if rel.parts[0] == "synced" else scope
            entry = _read_skill(resolved, root, entry_scope, inside_skill and not recursive)
            entry["depth"] = len(rel.parts) - 1
            if path.parent == root:
                entry["warnings"].append("This scanned folder is itself a skill; pass its parent folder instead")
            skills.append(entry)
        except OSError as exc:
            errors.append({"skill_md": str(path), "error": f"{type(exc).__name__}: {exc}"})

    skills.sort(key=lambda s: (s["name"].lower(), s["skill_md"]))
    return {
        "schema_version": SCHEMA_VERSION,
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "scan_roots": scanned,
        "skill_count": sum(1 for s in skills if not s["nested"]),
        "nested_count": sum(1 for s in skills if s["nested"]),
        "skills": skills,
        "errors": errors,
    }


def build_roots(project: str | Path, extra: list[str], include_plugins: bool,
                no_defaults: bool = False) -> list[tuple[Path, str]]:
    project = Path(project).expanduser().resolve()
    roots = [] if no_defaults else default_roots(project)
    if include_plugins:
        roots += plugin_roots()
    roots += [(Path(x), "extra") for x in extra]
    return roots


def add_discover_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--project", default=".", help="Project whose .claude/skills and skills/ are scanned (default: current directory)")
    p.add_argument("--root", action="append", default=[], help="Additional skill directory (parent of skill folders); repeatable")
    p.add_argument("--include-plugins", action="store_true", help="Also scan skills/ folders under ~/.claude/plugins")
    p.add_argument("--no-defaults", action="store_true", help="Scan only --root directories")
    p.add_argument("--recursive", action="store_true", help="Treat SKILL.md files at any depth as skills")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    add_discover_args(p)
    p.add_argument("--out", default="skill-audit/skill-index.json")
    args = p.parse_args()
    result = discover(build_roots(args.project, args.root, args.include_plugins, args.no_defaults), args.recursive)
    out = Path(args.out).expanduser()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Indexed {result['skill_count']} skill(s) -> {out.resolve()}")


if __name__ == "__main__":
    main()
