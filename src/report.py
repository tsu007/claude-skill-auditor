"""Render the audit as Markdown: report.md (findings and overlap) and inventory.md."""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

SEVERITY_LABEL = {"error": "Errors", "warning": "Warnings", "info": "Suggestions"}


def _cell(text: str, limit: int = 160) -> str:
    text = " ".join((text or "").split())
    if len(text) > limit:
        text = text[: limit - 1].rstrip() + "…"
    return text.replace("|", "\\|") or "—"


def _short(path: str, roots: list[str]) -> str:
    """Show a path relative to the scanned folder that holds it (works with any separator)."""
    p = Path(path)
    for r in sorted(roots, key=len, reverse=True):
        try:
            rel = p.relative_to(r)
        except ValueError:
            continue
        return "…/" + "/".join((Path(r).name,) + rel.parts)
    return path


def render_report(index: dict, analysis: dict, max_per_type: int = 25) -> str:
    roots = [r["path"] for r in index.get("scan_roots", [])]
    s = analysis["summary"]
    f = s["findings"]
    lines = [
        "# Skill audit",
        "",
        f"Generated {index.get('generated_at', 'unknown')}. Read-only: no skill files were changed.",
        "",
        "| Skills loaded | Nested (likely not loaded) | Errors | Warnings | Suggestions | Overlap pairs |",
        "|---|---|---|---|---|---|",
        f"| {s['skills']} | {s['nested']} | {f.get('error', 0)} | {f.get('warning', 0)} | {f.get('info', 0)} | {s['overlap_pairs']} |",
        "",
        "**Scanned:**",
        "",
    ]
    lines += [f"- `{r['path']}` ({r['scope']})" for r in index.get("scan_roots", [])] or ["- No skill folders found."]

    by_sev: dict[str, dict[str, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for item in analysis["findings"]:
        by_sev[item["severity"]][item["type"]].append(item)
    for sev in ("error", "warning", "info"):
        if sev not in by_sev:
            continue
        lines += ["", f"## {SEVERITY_LABEL[sev]}", ""]
        for kind, items in sorted(by_sev[sev].items(), key=lambda kv: -len(kv[1])):
            lines += [f"### `{kind}` ({len(items)})", ""]
            for item in items[:max_per_type]:
                who = f"**{item['skill']}**: " if item.get("skill") else ""
                lines.append(f"- {who}{item['detail']}")
                for p in item.get("paths", [])[:6]:
                    lines.append(f"  - `{_short(p, roots)}`")
                if len(item.get("paths", [])) > 6:
                    lines.append(f"  - … and {len(item['paths']) - 6} more")
            if len(items) > max_per_type:
                lines.append(f"- … and {len(items) - max_per_type} more (see analysis.json)")
            lines.append("")
    if not analysis["findings"]:
        lines += ["", "No hygiene findings."]

    lines += ["", "## Potential overlap", "",
              "> Similar names and descriptions are a reason to compare two skills, not proof that one is redundant.", ""]
    clusters = analysis.get("overlap_clusters", [])
    if clusters:
        lines += ["### Groups of three or more similar skills", ""]
        for c in clusters[:20]:
            shown = ", ".join(c["skills"][:12]) + (f", … ({c['size'] - 12} more)" if c["size"] > 12 else "")
            lines.append(f"- **{c['size']} skills:** {shown}")
        lines.append("")
    overlaps = analysis.get("overlaps", [])
    if overlaps:
        lines += ["### Most similar pairs", "", "| Similarity | Skill A | Skill B | Shared terms |", "|---|---|---|---|"]
        for o in overlaps[:50]:
            a, b = o["skills"]
            lines.append(f"| {o['similarity']:.2f} ({o['confidence']}) | {a['name']} | {b['name']} | {_cell(', '.join(o['shared_terms']), 80)} |")
        if s["overlap_pairs"] > 50:
            lines += ["", f"{s['overlap_pairs'] - 50} more pair(s) above the threshold; "
                          f"{min(s['overlap_pairs'], analysis['settings']['max_pairs'])} are listed in analysis.json."]
    else:
        lines.append(f"No pairs reached the similarity threshold ({analysis['settings']['similarity_threshold']}).")

    lines += ["", "## Limits", ""] + [f"- {n}" for n in analysis.get("notes", [])]
    return "\n".join(lines) + "\n"


def render_inventory(index: dict) -> str:
    roots = [r["path"] for r in index.get("scan_roots", [])]
    skills = index.get("skills", [])
    lines = ["# Skill inventory", "", f"Generated {index.get('generated_at', 'unknown')}. {index.get('skill_count', 0)} skill(s).", "",
             "| Skill | Scope | Description | Modified | Location |", "|---|---|---|---|---|"]
    for s in skills:
        name = s["name"] + (" *(nested)*" if s.get("nested") else "")
        lines.append(f"| {name} | {s['scope']} | {_cell(s.get('description', ''))} | {s.get('last_modified', '—')[:10]} | `{_short(s['skill_dir'], roots)}` |")
    if not skills:
        lines.append("| — | — | No skills found. Add skill folders with `--root`. | — | — |")
    return "\n".join(lines) + "\n"


def render(index: dict, analysis: dict) -> dict[str, str]:
    return {"report.md": render_report(index, analysis), "inventory.md": render_inventory(index)}


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", default="skill-audit/skill-index.json")
    p.add_argument("--analysis", default="skill-audit/analysis.json")
    p.add_argument("--out", default="skill-audit")
    a = p.parse_args()
    index = json.loads(Path(a.index).read_text(encoding="utf-8"))
    analysis = json.loads(Path(a.analysis).read_text(encoding="utf-8"))
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for name, content in render(index, analysis).items():
        (out / name).write_text(content, encoding="utf-8")
        print(f"Wrote {out / name}")


if __name__ == "__main__":
    main()
