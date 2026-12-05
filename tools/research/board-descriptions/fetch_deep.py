# SPDX-License-Identifier: GPL-3.0-or-later
"""Second look at GitHub boards whose README gave little or nothing (grade none/brief).

Fetches the repo tree at the pinned commit (one shallow blobless git fetch) and then, from
raw, up to MAX_DOCS other documents that may describe the board: Markdown/AsciiDoc/RST/text
files in the board's folder and its parents, and in a top-level docs/ folder. Licence,
changelog, BOM and contribution files are skipped.

Usage: python fetch_deep.py WORKDIR DESC.jsonl   (DESC from build.py)
Writes WORKDIR/deep/<owner>/<repo>@<commit12>.json: {"docs": {pcb_path: [paths]}, "files": {...}}.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from urllib.parse import quote, urlparse

sys.path.insert(0, str(Path(__file__).parent))
from fetch import Fetcher, dir_chain, is_readme  # noqa: E402

MAX_DOCS = 3
DOC = re.compile(r"\.(md|markdown|rst|adoc|asciidoc|txt|org)$", re.I)
SKIP = re.compile(r"(^|/)(licen[cs]e|copying|changelog|changes|history|contributing|code_of_conduct|authors|"
                  r"bom|requirements|cmakelists|fp-lib-table|sym-lib-table|notice|security|todo)[^/]*$|"
                  r"(^|/)(\.github|node_modules|lib|libs|library|libraries|vendor|third_party|firmware|software|src)/|"
                  r"\.(pretty|3dshapes)/|gerber|cam_job", re.I)
DOCS_DIR = re.compile(r"^(docs?|documentation|hardware|hw|wiki)/[^/]+$", re.I)


def pick(paths: list[str], pcb: str) -> list[str]:
    chain = dir_chain(pcb)
    near = []
    for depth, d in enumerate(chain):
        for p in paths:
            pd = p.rsplit("/", 1)[0] if "/" in p else ""
            if pd == d and DOC.search(p) and not SKIP.search(p) and not is_readme(p):
                near.append((depth, p))
    docs = [p for _, p in sorted(near)]
    docs += sorted(p for p in paths if DOCS_DIR.match(p) and DOC.search(p) and not SKIP.search(p))
    # READMEs in sibling folders named like the board (e.g. boards/<stem>/README.md beside the board dir)
    stem = Path(pcb).stem.lower()
    docs += [p for p in paths if is_readme(p) and stem and len(stem) >= 4 and stem in p.lower()]
    out = []
    for p in docs:
        if p not in out:
            out.append(p)
    return out[:MAX_DOCS]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("work")
    ap.add_argument("desc")
    a = ap.parse_args()
    work = Path(a.work)
    f = Fetcher(work)
    groups: dict[tuple, set[str]] = {}
    for line in open(a.desc):
        r = json.loads(line)
        if r["grade"] not in ("none", "brief") or "github.com" not in r["repo"]:
            continue
        o, n = urlparse(r["repo"]).path.strip("/").split("/")[:2]
        groups.setdefault((o, n.removesuffix(".git"), r["commit"]), set()).add(r["pcb_path"])
    print(len(groups), "repos", flush=True)
    done = 0
    for (o, n, c), pcbs in sorted(groups.items()):
        outp = work / "deep" / o / f"{n}@{(c or 'HEAD')[:12]}.json"
        if outp.exists():
            continue
        st, paths = f.git_tree(o, n, c)
        res = {"owner": o, "repo": n, "commit": c, "tree_status": st, "docs": {}, "files": {}}
        for pcb in sorted(pcbs):
            res["docs"][pcb] = pick(paths, pcb)
            for p in res["docs"][pcb]:
                if p in res["files"]:
                    continue
                url = f"https://raw.githubusercontent.com/{o}/{n}/{c or 'HEAD'}/{quote(p)}"
                s2, _ = f.cached_get(f.raw, url)
                res["files"][p] = {"status": s2, "url": url,
                                   "cache": str(f.file_path(url).relative_to(work)) if s2 == 200 else None}
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps(res))
        done += 1
        if done % 100 == 0:
            print(done, "repos", flush=True)
    print("done", done)


if __name__ == "__main__":
    main()
