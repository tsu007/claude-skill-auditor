"""Analyze a skill inventory for hygiene problems, name clashes and likely overlap."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote

SCHEMA_VERSION = 2
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
MAX_NAME = 64
MAX_DESCRIPTION = 1024
MIN_DESCRIPTION = 40
LARGE_BODY_LINES = 500
DEFAULT_THRESHOLD = 0.45
CLUSTER_THRESHOLD = 0.6  # groups use only strong pairs, so weak links do not chain
SEVERITY_ORDER = {"error": 0, "warning": 1, "info": 2}

STOP = set("""
a about after all also an and any are as at be been before but by can could do does for from has have how
if in into is it its may more most must not of on one only or other our out over same should so some such
than that the their them then there these they this those through to up upon use used uses using via
was we were what when where whether which while who will with within without would you your yours
claude skill skills tool tools user users ask asks asked want wants need needs help helps etc
io co com net org www app apps hq inc ltd
""".split())

FENCE_RE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)
INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
LINK_RE = re.compile(r"!?\[[^\]\n]*\]\(\s*(<[^>]+>|[^)\s]+)(?:\s+[\"'(][^)]*)?\)")
SCHEME_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*:")
CODE_PATH_RE = re.compile(r"^(?:\./)?(?:scripts|references|reference|assets|templates|examples|resources|lib|src)/[\w./-]+\.\w{1,6}$")


# --------------------------------------------------------------------------
# Text similarity (TF-IDF cosine, so shared boilerplate counts for little)
# --------------------------------------------------------------------------

def tokens(text: str) -> list[str]:
    out = []
    for t in re.findall(r"[a-z0-9][a-z0-9+#]*", (text or "").lower()):
        if t in STOP or len(t) < 2 or t.isdigit():
            continue
        if len(t) > 4 and t.endswith("s") and not t.endswith("ss"):
            t = t[:-1]  # crude plural folding
        out.append(t)
    return out


def _doc_text(skill: dict) -> str:
    name_words = re.sub(r"[-_]+", " ", skill.get("name", ""))
    return f"{name_words} {name_words} {skill.get('description', '')}"


def tfidf_vectors(docs: list[list[str]]) -> tuple[list[dict[str, float]], dict[str, int]]:
    n = len(docs)
    df: dict[str, int] = defaultdict(int)
    for d in docs:
        for t in sorted(set(d)):
            df[t] += 1
    vectors = []
    for d in docs:
        tf: dict[str, int] = defaultdict(int)
        for t in d:
            tf[t] += 1
        vec = {t: (1 + math.log(c)) * (math.log((1 + n) / (1 + df[t])) + 1) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors.append({t: v / norm for t, v in vec.items()})
    return vectors, df


def similar_pairs(skills: list[dict], threshold: float) -> tuple[list[tuple[int, int, float]], list[dict[str, float]]]:
    docs = [tokens(_doc_text(s)) for s in skills]
    vectors, df = tfidf_vectors(docs)
    n = len(vectors)
    # Inverted index. Terms found in most skills add little to cosine and
    # make the pair count quadratic, so they are skipped when accumulating.
    cap = max(25, n // 2)
    postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for i, vec in enumerate(vectors):
        for t, w in vec.items():
            if df[t] <= cap:
                postings[t].append((i, w))
    scores: dict[tuple[int, int], float] = defaultdict(float)
    for plist in postings.values():
        for x in range(len(plist)):
            i, wi = plist[x]
            for y in range(x + 1, len(plist)):
                j, wj = plist[y]
                scores[(i, j)] += wi * wj
    pairs = sorted(((i, j, s) for (i, j), s in scores.items() if s >= threshold), key=lambda p: (-p[2], p[0], p[1]))
    return pairs, vectors


def clusters_from_pairs(n: int, pairs: list[tuple[int, int, float]]) -> list[list[int]]:
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j, _ in pairs:
        parent[find(i)] = find(j)
    groups: dict[int, list[int]] = defaultdict(list)
    for i in {k for p in pairs for k in p[:2]}:
        groups[find(i)].append(i)
    return sorted((sorted(g) for g in groups.values()), key=lambda g: -len(g))


# --------------------------------------------------------------------------
# Hygiene checks
# --------------------------------------------------------------------------

def _finding(kind: str, severity: str, subject: dict | None, detail: str, **extra) -> dict:
    f = {"type": kind, "severity": severity, "detail": detail}
    if subject is not None:
        f.update(skill=subject["name"], path=subject["skill_md"])
    f.update(extra)
    return f


def _strip_code(body: str) -> tuple[str, list[str]]:
    code_refs = INLINE_CODE_RE.findall(FENCE_RE.sub("", body))
    prose = INLINE_CODE_RE.sub("", FENCE_RE.sub("", body))
    return prose, code_refs


def check_references(skill: dict, body: str) -> list[dict]:
    out, skill_dir = [], Path(skill["skill_dir"])
    prose, code_refs = _strip_code(body)
    checked: set[str] = set()
    for raw in LINK_RE.findall(prose):
        target = unquote(raw.strip("<>").split("#", 1)[0].split("?", 1)[0]).strip()
        if (not target or target in checked or SCHEME_RE.match(target)
                or target.startswith(("/", "\\", "~", "{", "$")) or Path(target).is_absolute()):
            continue
        checked.add(target)
        if not (skill_dir / target).exists():
            out.append(_finding("missing_linked_file", "warning", skill, f"Markdown link points to missing file: {target}", target=target))
    for ref in code_refs:
        ref = ref.strip()
        if ref in checked or not CODE_PATH_RE.match(ref) or any(c in ref for c in "*<>{}$"):
            continue
        checked.add(ref)
        if not (skill_dir / ref).exists():
            out.append(_finding("missing_referenced_file", "info", skill, f"Mentions `{ref}`, which is not in the skill folder (may be an output path or example)", target=ref))
    return out


def check_skill(skill: dict) -> list[dict]:
    out = []
    name, desc = skill["name"], (skill.get("description") or "").strip()
    for w in skill.get("warnings", []):
        sev = "error" if w.startswith(("Missing YAML", "Unclosed YAML")) else "warning"
        out.append(_finding("frontmatter_issue", sev, skill, w))
    if skill.get("nested"):
        out.append(_finding("nested_skill", "info", skill,
                            "SKILL.md sits inside another skill's folder, so it is probably not loaded as a skill"))
    elif skill.get("depth", 1) > 1 and skill.get("scope") != "synced":
        out.append(_finding("deep_skill", "info", skill,
                            f"SKILL.md is {skill['depth']} folders below the scanned folder; Claude Code loads only <folder>/<skill>/SKILL.md"))
    if not skill.get("name_declared"):
        out.append(_finding("missing_name", "warning", skill, f"No `name` in frontmatter; folder name '{skill['dir_name']}' is used"))
    if not NAME_RE.match(name):
        out.append(_finding("invalid_name", "warning", skill, "Name should use only lowercase letters, digits and single hyphens, and not start or end with a hyphen"))
    if len(name) > MAX_NAME:
        out.append(_finding("name_too_long", "warning", skill, f"Name is {len(name)} characters; the limit is {MAX_NAME}"))
    if skill.get("name_declared") and name != skill["dir_name"] and not skill.get("nested"):
        out.append(_finding("name_folder_mismatch", "info", skill, f"Frontmatter name '{name}' differs from folder name '{skill['dir_name']}'"))
    if not desc:
        out.append(_finding("missing_description", "error", skill, "No description; Claude cannot tell when to use this skill"))
    else:
        if len(desc) > MAX_DESCRIPTION:
            out.append(_finding("description_too_long", "warning", skill, f"Description is {len(desc)} characters; the limit is {MAX_DESCRIPTION}"))
        if len(desc) < MIN_DESCRIPTION:
            out.append(_finding("description_too_short", "info", skill, f"Description is only {len(desc)} characters; say what it does and when to use it"))
        elif not re.search(r"\b(use|used|when|whenever|trigger|for)\b", desc, re.I):
            out.append(_finding("description_no_trigger", "info", skill, "Description does not say when to use the skill (e.g. 'Use when ...')"))
        if re.search(r"<[a-zA-Z/][^>]*>", desc):
            out.append(_finding("description_has_tags", "info", skill, "Description contains XML/HTML-like tags"))
    if skill.get("body_empty"):
        out.append(_finding("empty_body", "warning", skill, "SKILL.md has no instructions after the frontmatter"))
    elif skill.get("body_lines", 0) > LARGE_BODY_LINES:
        out.append(_finding("large_body", "info", skill, f"SKILL.md body is {skill['body_lines']} lines; consider moving detail into referenced files"))
    try:
        body = Path(skill["skill_md"]).read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        out.append(_finding("unreadable", "error", skill, f"Could not re-read SKILL.md: {exc}"))
    else:
        out += check_references(skill, body)
    return out


def check_names(skills: list[dict]) -> list[dict]:
    out = []
    by_name: dict[str, list[dict]] = defaultdict(list)
    by_norm: dict[str, list[dict]] = defaultdict(list)
    for s in skills:
        ns = "synced:" if s.get("scope") == "synced" else ""  # synced skills get a prefix, so they do not clash
        by_name[ns + s["name"]].append(s)
        by_norm[ns + re.sub(r"[^a-z0-9]", "", s["name"].lower())].append(s)
    for name, group in sorted(by_name.items()):
        if len(group) > 1:
            scopes = sorted({s["scope"] for s in group})
            name = group[0]["name"]
            out.append(_finding("duplicate_name", "warning", None,
                                f"{len(group)} skills are named '{name}' ({', '.join(scopes)}); only one can win, and which one is not obvious",
                                skill=name, paths=[s["skill_md"] for s in group]))
    plain: dict[str, list[dict]] = defaultdict(list)
    for sk in skills:
        plain[sk["name"]].append(sk)
    for name, group in sorted(plain.items()):
        synced = [g for g in group if g.get("scope") == "synced"]
        others = [g for g in group if g.get("scope") != "synced"]
        if synced and others:
            out.append(_finding("same_name_as_synced", "warning", None,
                                f"'{name}' is both a synced (built-in) skill and a {', '.join(sorted({o['scope'] for o in others}))} skill; "
                                "both appear in the skill list, so Claude may pick either one",
                                skill=name, paths=[g["skill_md"] for g in group]))
    for norm, group in sorted(by_norm.items()):
        names = sorted({s["name"] for s in group})
        if len(names) > 1:
            out.append(_finding("near_duplicate_name", "warning", None,
                                f"Names differ only in punctuation or case: {', '.join(names)}",
                                skill=names[0], paths=[s["skill_md"] for s in group]))
    return out


def check_identical(skills: list[dict]) -> list[dict]:
    by_hash: dict[str, list[dict]] = defaultdict(list)
    for s in skills:
        try:
            h = hashlib.sha256(Path(s["skill_md"]).read_bytes()).hexdigest()
        except OSError:
            continue
        by_hash[h].append(s)
    return [_finding("identical_copies", "warning", None,
                     f"{len(g)} SKILL.md files are byte-for-byte identical",
                     skill=g[0]["name"], paths=[s["skill_md"] for s in g])
            for g in by_hash.values() if len(g) > 1]


# --------------------------------------------------------------------------

def analyze(index: dict, threshold: float = DEFAULT_THRESHOLD, max_pairs: int = 200) -> dict:
    all_skills = index.get("skills", [])
    loaded = [s for s in all_skills if not s.get("nested")]
    findings = [_finding("scan_error", "error", None, e["error"], path=e["skill_md"]) for e in index.get("errors", [])]
    for s in all_skills:
        findings += check_skill(s)
    findings += check_names(loaded)
    findings += check_identical(loaded)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["type"], f.get("skill", ""), f.get("path", "")))

    pairs, vectors = similar_pairs(loaded, threshold) if len(loaded) > 1 else ([], [])
    overlaps = []
    for i, j, score in pairs[:max_pairs]:
        a, b = loaded[i], loaded[j]
        va, vb = vectors[i], vectors[j]
        overlaps.append({
            "type": "potential_overlap",
            "confidence": "high" if score >= 0.75 else "medium" if score >= 0.6 else "low",
            "similarity": round(score, 3),
            "skills": [{"name": a["name"], "path": a["skill_md"], "scope": a["scope"]},
                       {"name": b["name"], "path": b["skill_md"], "scope": b["scope"]}],
            "shared_terms": sorted(set(va) & set(vb), key=lambda t: (-round(va[t] * vb[t], 9), t))[:15],
            "descriptions": [a.get("description", ""), b.get("description", "")],
        })
    clusters = [{"size": len(g), "skills": [loaded[k]["name"] for k in g]}
                for g in clusters_from_pairs(len(loaded), [p for p in pairs if p[2] >= max(threshold, CLUSTER_THRESHOLD)])
                if len(g) > 2]

    counts = defaultdict(int)
    for f in findings:
        counts[f["severity"]] += 1
    return {
        "schema_version": SCHEMA_VERSION,
        "settings": {"similarity_threshold": threshold, "max_pairs": max_pairs},
        "summary": {"skills": len(loaded), "nested": len(all_skills) - len(loaded),
                    "findings": dict(counts), "overlap_pairs": len(pairs),
                    "overlap_pairs_listed": len(overlaps), "overlap_clusters": len(clusters)},
        "findings": findings,
        "overlaps": overlaps,
        "overlap_clusters": clusters,
        "notes": [
            "Overlap is TF-IDF cosine similarity of names and descriptions: a prompt for manual review, not proof of duplication.",
            "Wording shared by many skills (such as a common template) is down-weighted, so it alone does not create overlap.",
            "Instruction conflicts depend on the task and are not detected.",
        ],
    }


def add_analyze_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD, help=f"Similarity needed to report an overlap, 0-1 (default {DEFAULT_THRESHOLD})")
    p.add_argument("--max-pairs", type=int, default=200, help="Most overlap pairs to list (default 200)")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--index", default="skill-audit/skill-index.json")
    p.add_argument("--out", default="skill-audit/analysis.json")
    add_analyze_args(p)
    args = p.parse_args()
    index = json.loads(Path(args.index).read_text(encoding="utf-8"))
    result = analyze(index, args.threshold, args.max_pairs)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    s = result["summary"]
    print(f"{sum(s['findings'].values())} finding(s), {s['overlap_pairs']} potential overlap pair(s) -> {out.resolve()}")


if __name__ == "__main__":
    main()
