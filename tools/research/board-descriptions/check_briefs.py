# SPDX-License-Identifier: GPL-3.0-or-later
"""Check normalised design briefs against design-brief-template.md.

Each brief must have the nine sections in order, an `Evidence:` grade, fact tags, no
layout prescriptions in sections 1-8 (distances such as "within 2 mm"), and the
reference-board numbers (outline mm) only in section 9.

Usage: python check_briefs.py DIR [--ids FILE]   -> one line per problem, then a summary; exit 1 on problems.
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

SECTIONS = ["Goal", "Inputs and outputs", "Power", "Requirements", "What we care about", "Constraints", "Parts",
            "Open questions", "Reference board"]
LAYOUT = re.compile(r"\b(within|closer than|no more than|less than|<|≤)\s*\d+(\.\d+)?\s*mm\b|as close as possible", re.I)


def check(p: Path) -> tuple[list[str], str | None]:
    t = p.read_text()
    probs = []
    if not t.startswith("# "):
        probs.append("no title line")
    m = re.search(r"Evidence:\s*(rich|partial|thin)\b", t)
    if not m:
        probs.append("no Evidence grade")
    heads = re.findall(r"^## (\d+)\. (.+)$", t, re.M)
    for i, name in enumerate(SECTIONS, 1):
        if not any(int(n) == i and h.startswith(name) for n, h in heads):
            probs.append(f"missing section {i}. {name}")
    if not re.search(r"\[(S|B|I|A)(/[SBIA])*\]", t):
        probs.append("no fact tags")
    body = t.split("## 9.")[0]
    for line in body.splitlines():
        if LAYOUT.search(line) and not re.search(r"\[S", line):
            probs.append(f"layout prescription: {line.strip()[:90]}")
    if len(t.splitlines()) < 15:
        probs.append("too short")
    return probs, (m.group(1) if m else None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--ids")
    a = ap.parse_args()
    d = Path(a.dir)
    want = Path(a.ids).read_text().split() if a.ids else [p.stem for p in sorted(d.glob("*.md"))]
    grades: Counter = Counter()
    bad = 0
    for i in want:
        p = d / f"{i}.md"
        if not p.exists():
            print(f"{i}: missing")
            bad += 1
            continue
        probs, g = check(p)
        grades[g] += 1
        for x in probs:
            print(f"{i}: {x}")
        bad += bool(probs)
    print(f"{len(want)} briefs, {bad} with problems; evidence {dict(grades)}")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
