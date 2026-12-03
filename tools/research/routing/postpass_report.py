# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarise postpass_job.py results: per arm vs its own control output, paired per board and seed.

    postpass_report.py DIR [--subset power] > REPORT.md

Width (width_human pooled shares, mean of seeds per board), cost (cp1 = clean on seed 0, cpk = clean on either seed,
completion, DRC errors by type, invalid results, fallbacks) and, for zone arms, tombstone warnings minus the control's.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from collections import Counter, defaultdict
from pathlib import Path


def boot(xs, n=4000, seed=0):
    if len(xs) < 2:
        return float("nan"), float("nan")
    rnd = random.Random(seed)
    ms = sorted(sum(rnd.choice(xs) for _ in xs) / len(xs) for _ in range(n))
    return ms[int(0.025 * n)], ms[int(0.975 * n) - 1]


def f(x, d=3):
    return "-" if x is None or x != x else f"{x:.{d}f}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--subset", default="power")
    a = ap.parse_args(argv)
    per = defaultdict(lambda: defaultdict(dict))      # arm -> board -> attempt -> arm info
    arms = []
    guarded = Counter()
    for p in sorted(Path(a.dir).glob("*.json")):
        r = json.loads(p.read_text())
        arms = arms or r["arms"]
        for run, rr in r["runs"].items():
            ctl = (rr.get("arms") or {}).get("control")
            for arm, info in (rr.get("arms") or {}).items():
                zp = ((info or {}).get("score") or {}).get("zone_problems") or []
                if ctl and zp and all("board has no outline" in (z.get("reasons") or []) for z in zp):
                    # power_copper 5b06c39 writes no zones on a board without a closed outline: its output is the
                    # untouched routed board, i.e. this run's control (applied here instead of re-running)
                    info = dict(ctl, guarded="no outline", tombstone=ctl.get("tombstone"))
                    guarded[arm] += 1
                per[arm][r["board"]][rr["attempt"]] = info
    out = [f"# post-pass arms vs their own control output ({len(per.get('control', {}))} boards, subset `{a.subset}`)", "",
           "## Width (mean of seeds per board; arm - control with 95 % board bootstrap)", "",
           "| arm | boards | deficit | Δ deficit [CI] | share_x | Δ share_x [CI] | share_neck | Δ share_neck [CI] |",
           "|---|---|---|---|---|---|---|---|"]

    def wv(info, k):
        w = ((info or {}).get("width") or {}).get(a.subset) or {}
        return w.get(k)

    def bmean(arm, b, k):
        xs = [wv(i, k) for i in per[arm][b].values() if wv(i, k) is not None]
        return sum(xs) / len(xs) if xs else None
    for arm in arms:
        row = [arm]
        bs = [b for b in per[arm] if b in per["control"]]
        cells = []
        for k in ("deficit", "share_x", "share_neck"):
            pairs = [(bmean(arm, b, k), bmean("control", b, k)) for b in bs]
            pairs = [(x, y) for x, y in pairs if x is not None and y is not None]
            d = [x - y for x, y in pairs]
            lo, hi = boot(d)
            m = sum(x for x, _ in pairs) / len(pairs) if pairs else None
            md = sum(d) / len(d) if d else None
            cells += [f(m), "-" if arm == "control" else f"{f(md)} [{f(lo)}, {f(hi)}]"]
        out.append(f"| {arm} | {len(bs)} | " + " | ".join(cells) + " |")
    out += ["", "## Cost", "",
            "| arm | boards | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | "
            "fallbacks | zones added / run | tombstone warnings (arm - control) |", "|---|---|---|---|---|---|---|---|---|---|---|"]
    types = defaultdict(Counter)
    for arm in arms:
        bs = [b for b in per[arm] if b in per["control"]]
        cp1 = [bool((per[arm][b].get(0, {}).get("score") or {}).get("clean")) for b in bs if 0 in per[arm][b]]
        cpk = [any((i.get("score") or {}).get("clean") for i in per[arm][b].values()) for b in bs]
        plus = minus = 0
        comp, errs, inval, fb, zones, tomb = [], [], 0, 0, [], 0
        for b in bs:
            for at, i in per[arm][b].items():
                s = i.get("score") or {}
                c = (per["control"][b].get(at, {}).get("score") or {})
                if s.get("clean") and not c.get("clean"):
                    plus += 1
                if c.get("clean") and not s.get("clean"):
                    minus += 1
                if s.get("completion") is not None:
                    comp.append(s["completion"])
                errs.append(s.get("errors") or 0)
                inval += s.get("valid") is False
                fb += bool(i.get("fallback"))
                zones.append(s.get("zones_added") or 0)
                types[arm].update(s.get("errors_by_type") or {})
                t, tc = (i.get("tombstone") or {}), (per["control"][b].get(at, {}).get("tombstone") or {})
                if t.get("warnings") is not None and tc.get("warnings") is not None:
                    tomb += t["warnings"] - tc["warnings"]
        n = len(errs) or 1
        out.append(f"| {arm} | {len(bs)} | {f(sum(cp1) / len(cp1) if cp1 else None)} | {f(sum(cpk) / len(cpk) if cpk else None)} | "
                   f"+{plus} / -{minus} | {f(sum(comp) / len(comp) if comp else None)} | {f(sum(errs) / n, 2)} | {inval} | {fb} | "
                   f"{f(sum(zones) / n, 1)} | {tomb if arm != 'control' else '-'} |")
    if guarded:
        out += ["", f"No-outline guard (power_copper 5b06c39) applied after the fact, runs: {dict(guarded)}"]
    out += ["", "## DRC errors by type (all runs)", "", "| type | " + " | ".join(arms) + " |",
            "|---|" + "---|" * len(arms)]
    for t in sorted(set().union(*[set(c) for c in types.values()]), key=lambda t: -types["control"][t]):
        out.append(f"| {t} | " + " | ".join(str(types[x][t]) for x in arms) + " |")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
