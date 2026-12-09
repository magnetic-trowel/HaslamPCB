# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tabulate haslam.elastic runs with and without stage modules (--stages), one row per (board, arm, seed).

    python tools/research/elastic/stage_table.py RUNS_DIR [--md]

RUNS_DIR/<arm>/<board>-s<seed>/report.json as written by `python -m haslam.elastic ... --metrics --report`.
Columns: KiCad signal / ground unconnected, starved, clearance, other errors, vias, track mm, failed bands, plan
overflow, body fill, run seconds (engine) and synthesis seconds (the cached stage run's own time), and the hot-loop
inductance of every commutation cell (grounds/metrics.py, nH; with loops_stage.json beside the report, written by
stage_loops.py, the stage checkout's coupled-network cell_value instead, the engine's in `loops_eng`). Also the physics
score (report physics.total), the finish (bridge skipped / kept engine / kept bridge) and per stage the fallbacks
(escaped pins, nets without an exposed edge, cells the synthesis dropped or failed). A summary per (board, arm) gives
the median over seeds.
"""
import argparse
import glob
import json
import os
import re
import statistics
from collections import defaultdict

COLS = [("sig", "sig_unc"), ("gnd", "gnd_unc"), ("starv", "starved"), ("clr", "clearance"), ("oth", "other"),
        ("vias", "vias"), ("trk", "track_mm")]


def rows(runs):
    out = []
    for f in sorted(glob.glob(os.path.join(runs, "*", "*-s*", "report.json"))):
        arm = f.split(os.sep)[-3]
        m = re.match(r"(.*)-s(\d+)$", f.split(os.sep)[-2])
        rep = json.load(open(f))
        met = rep.get("metrics") or {}
        r = dict(arm=arm, board=m.group(1), seed=int(m.group(2)))
        for k, key in COLS:
            r[k] = met.get(key)
        r["failed"] = (rep.get("final") or {}).get("failed")
        r["ovf"] = (rep.get("final") or {}).get("overflow")
        r["fill"] = rep.get("fill")
        r["run_s"] = rep.get("run_s")
        st = rep.get("stages") or {}
        r["synth_s"] = st.get("synth_seconds")
        r["stages"] = [s["name"] for s in st.get("placed") or []]
        r["loops_eng"] = met.get("hot_loop_nH") or {}
        r["loops"] = r["loops_eng"]
        ls = os.path.join(os.path.dirname(f), "loops_stage.json")
        if os.path.exists(ls):
            v = json.load(open(ls))
            if "_error" not in v:
                r["loops"] = {k: x for k, x in v.items() if x is not None}
        r["phys"] = (rep.get("physics") or {}).get("total")
        br = rep.get("bridge") or {}
        r["finish"] = "neg" if br.get("skipped") else ("bridge" if br.get("kept") == "bridge" else
                                                       "neg*" if br.get("kept") == "engine" else "-")
        j = rep.get("judge") or {}
        r["eng_unc"] = j.get("unconnected")
        fb = []
        for sp in st.get("placed") or []:
            f = sp.get("fallback") or {}
            if f.get("escaped") or f.get("no_edge") or f.get("failed"):
                fb.append(f"{sp['name']}:esc={len(f.get('escaped') or [])},noedge={'+'.join(f.get('no_edge') or [])}"
                          f",fail={len(f.get('failed') or [])}")
        for fl in st.get("failed") or []:
            fb.append("free:" + "+".join(c.split(":", 1)[1] for c in fl.get("cells") or []))
        for pa in st.get("partial") or []:
            fb.append("free:" + str(pa.get("dropped", "")).split(":", 1)[-1])
        r["fallback"] = fb
        out.append(r)
    return out


def fmt(v):
    if v is None:
        return "-"
    if isinstance(v, float):
        return f"{v:.0f}" if abs(v) >= 100 else f"{v:.1f}" if abs(v) >= 1 else f"{v:.2f}"
    return str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("runs")
    a = ap.parse_args()
    rs = rows(a.runs)
    cells = sorted({c for r in rs for c in r["loops"]})
    head = ["board", "arm", "s"] + [k for k, _ in COLS] + ["failed", "phys", "eng_unc", "finish", "run_s", "synth_s"]
    print(" ".join(f"{h:>8}" for h in head) + "  loops nH")
    for r in sorted(rs, key=lambda r: (r["board"], r["arm"], r["seed"])):
        print(" ".join(f"{fmt(r.get(h) if h not in ('s',) else r['seed']):>8}" for h in head)
              + "  " + " ".join(f"{c.split(':')[-2] + ':' + c.split(':')[-1]}={fmt(v)}" for c, v in sorted(r["loops"].items()))
              + ("  fb " + " ".join(r["fallback"]) if r["fallback"] else ""))
    print("\nmedian over seeds")
    groups = defaultdict(list)
    for r in rs:
        groups[(r["board"], r["arm"])].append(r)
    for (b, arm), g in sorted(groups.items()):
        med = {}
        for k in [k for k, _ in COLS] + ["failed", "phys", "run_s"]:
            vals = [r[k] for r in g if r[k] is not None]
            med[k] = statistics.median(vals) if vals else None
        lp = defaultdict(list)
        for r in g:
            for c, v in r["loops"].items():
                if v is not None:
                    lp[c].append(v)
        sums = {k: sum(r[k] or 0 for r in g) for k in ("sig", "gnd", "clr", "starv", "oth")}
        print(f"{b:>14} {arm:>6} n={len(g)} " + " ".join(f"{k}={fmt(v)}" for k, v in med.items())
              + " | sum " + " ".join(f"{k}={v}" for k, v in sums.items())
              + " | loops " + " ".join(f"{c.split(':', 1)[1]}={fmt(statistics.median(v))}[{fmt(min(v))}-{fmt(max(v))}]"
                                       for c, v in sorted(lp.items())))


if __name__ == "__main__":
    main()
