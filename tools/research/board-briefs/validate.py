#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""validate.py [slug ...]: mechanical checks on briefs/ and meta/ (all when no slug)."""
import json, re, sys, pathlib
R = pathlib.Path(__file__).resolve().parent
TAGS = set(re.search(r"Challenge tags:(.*?)\n\n", (R/"GUIDE.md").read_text(), re.S).group(1).split())
KEYS = "slug title domain summary audience sources challenges distinct_because size_class est_parts est_layers voltages max_current_A named_parts good_design_must traps arithmetic".split()
def check(s):
    e = []
    b, m = R/f"briefs/{s}.md", R/f"meta/{s}.json"
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", s): e.append("bad slug")
    if not b.exists(): return e + ["no brief"]
    t = b.read_text(); n = len(t.split())
    if not t.startswith("# "): e.append("no title line")
    
    if re.search(r"https?://", t): e.append("URL in brief")
    if re.search(r"haslam|benchmark|this brief|test case", t, re.I): e.append("mentions the test/tool")
    if re.search(r"\bstar ground|hot loop|via stitch|ground pour|trace width|keep .{0,30}traces? short|solid ground plane|as close as possible", t, re.I): e.append("layout prescription")
    if not m.exists(): return e + ["no meta"]
    try: d = json.loads(m.read_text())
    except Exception as x: return e + [f"meta: {x}"]
    miss = [k for k in KEYS if k not in d]
    if miss: return e + [f"meta missing {miss}"]
    lo, hi = {'terse':(120,255),'short':(225,400),'medium':(360,610),'long':(550,960)}.get(d.get('length_band','long'),(0,0))
    if not lo <= n <= hi: e.append(f"{n} words for band {d.get('length_band')}")
    if d["slug"] != s: e.append("slug mismatch")
    if set(d["challenges"]) - TAGS: e.append(f"unknown tags {sorted(set(d['challenges'])-TAGS)}")
    if not 2 <= len(d["challenges"]) <= 6: e.append("need 2-6 tags")
    if not d["sources"] or not all(str(x.get("url","")).startswith("http") for x in d["sources"]): e.append("sources")
    if d["size_class"] not in ("S","M","L","XL"): e.append("size_class")
    if not isinstance(d["est_parts"], int) or not isinstance(d["est_layers"], int): e.append("est_* not int")
    if len(d["good_design_must"]) < 4: e.append("good_design_must < 4")
    return e
if __name__ == "__main__":
    S = sys.argv[1:] or sorted({p.stem for p in (R/"briefs").glob("*.md")} | {p.stem for p in (R/"meta").glob("*.json")})
    bad = 0
    for s in S:
        e = check(s)
        if e: bad += 1; print(s, "::", "; ".join(e))
    print(f"{len(S)-bad} ok, {bad} with problems"); sys.exit(bool(bad))
