# SPDX-License-Identifier: GPL-3.0-or-later
"""Render build.py records (plus parts.py summaries, when given) as design briefs.

A brief is what a person would hand a designer: what the board is and does in the
upstream authors' words, the parts the board carries, and its size and layer count. Facts
measured from the board are labelled as such, so a test can withhold them (description-only)
or give them (description + constraints).

Usage: python brief.py DESC.jsonl OUT_DIR [--parts PARTS.jsonl] [--grade rich,moderate] [--ids FILE]
Writes OUT_DIR/<id>.md and OUT_DIR/index.jsonl.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def render(r: dict, parts: dict | None) -> str:
    title = r.get("title") or r.get("sourcing_name") or Path(r["pcb_path"]).stem
    f = r["facts"]
    out = [f"# {title}", ""]
    out.append(f"Board `{r['id']}` from {r['repo']} at `{(r.get('commit') or 'download')[:12]}`, file `{r['pcb_path']}`. "
               f"Licence {r['license']} ({r['license_tier']}). Text below is the upstream authors' own, quoted from "
               + ", ".join(r.get("sources") or ["the manifest"]) + ".")
    out.append("")
    out.append("## Description (upstream)")
    out.append("")
    if r.get("summary"):
        out += [r["summary"], ""]
    if r.get("board_text"):
        out += [r["board_text"], ""]
    if r.get("product_page"):
        out += [f"Product page ({r['product_page']['url']}):", "", r["product_page"]["text"], ""]
    if r.get("oshwa"):
        out += [f"OSHWA certification ({r['oshwa']['url']}):", "", r["oshwa"]["text"], ""]
    if r.get("other_docs_text"):
        out += ["Other documents in the repository:", "", r["other_docs_text"], ""]
    if r.get("repo_text") and r.get("repo_text") != r.get("board_text"):
        out += ["Project context (repository README):", "", r["repo_text"], ""]
    if not any(r.get(k) for k in ("summary", "board_text", "product_page", "repo_text", "other_docs_text", "oshwa")):
        out += [r.get("manifest_note") or "(no upstream description found)", ""]
    out.append("## Measured from the board (withhold for a description-only test)")
    out.append("")
    mm = f["board_mm"] or [None, None]
    out.append(f"- {f['layers']} copper layers; outline {mm[0]} × {mm[1]} mm; {f['footprints']} footprints, {f['nets']} nets.")
    if f.get("tags"):
        out.append(f"- Corpus tags: {', '.join(f['tags'])}.")
    if parts:
        if parts.get("parts_sentence"):
            out.append(f"- Parts: {parts['parts_sentence']}.")
        tb = parts.get("title_block") or {}
        if tb:
            out.append("- Title block: " + "; ".join(f"{k}: {v}" for k, v in tb.items()) + ".")
        if parts.get("nets"):
            out.append(f"- Named nets ({len(parts['nets'])} shown): " + ", ".join(parts["nets"][:200]) + ".")
        if parts.get("board_text"):
            out.append("- Text on the board: " + " / ".join(parts["board_text"][:10]) + ".")
    out.append("")
    return "\n".join(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("desc")
    ap.add_argument("out")
    ap.add_argument("--parts")
    ap.add_argument("--grade", default="rich,moderate,brief,none")
    ap.add_argument("--ids")
    a = ap.parse_args()
    grades = set(a.grade.split(","))
    want = set(Path(a.ids).read_text().split()) if a.ids else None
    parts = {}
    if a.parts:
        for line in open(a.parts):
            p = json.loads(line)
            parts[p["id"]] = p
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    n = 0
    with open(out / "index.jsonl", "w") as idx:
        for line in open(a.desc):
            r = json.loads(line)
            if r["grade"] not in grades or (want is not None and r["id"] not in want):
                continue
            (out / f"{r['id']}.md").write_text(render(r, parts.get(r["id"])))
            idx.write(json.dumps({"id": r["id"], "grade": r["grade"], "words": r["words"],
                                  "board_specific": r["board_specific"], "title": r.get("title")}) + "\n")
            n += 1
    print(n, "briefs")


if __name__ == "__main__":
    main()
