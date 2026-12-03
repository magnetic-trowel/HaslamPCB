# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tables of the power-width harness runs (run_arm.py's metrics.json files).

    python report.py [--results DIR] [--base baseline] [--markdown] [--seeds 1,2,3|all] [--arms a,b]

Per arm and board, over its seeds: completion (unrouted connections, summed; runs with any open), DRC errors by type
(summed), too-narrow mm per power net beyond 1 mm of its pads (`neck_mm`, mean), pooled share_neck and deficit
(mean), width_check failing nets (mean count) and wall seconds (mean). Then each arm against `--base` paired by board
and seed: mean difference of neck_mm total, share_neck, unrouted and DRC errors, and how many pairs got better /
worse in neck_mm (a 0.5 mm dead band). Placement arms add a table of their placement cost (outline kept, courtyard
overlaps, displacement, parts moved, the largest hot-loop length ratio to the input). Runs with a tombstone check or a
zones post-pass add a table of the power copper: tombstone warnings (summed) of parts checked, the copper width at
small two-terminal lands (run_arm.land_entry, mean), the vector copper
power_copper planned (mm2, mean), selective necks (parts necked of parts decided, summed) and post-passes kept.
Plain Python, no haslam imports.
"""
from __future__ import annotations

import argparse
import json
import statistics as st
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent


def load(results):
    runs = {}
    for p in sorted(Path(results).glob("*/*/s*/metrics.json")):
        m = json.loads(p.read_text())
        if m.get("status") == "ok":
            runs[(m["arm"], m["board"], int(m["seed"]))] = m
    return runs


def mean(xs):
    xs = [x for x in xs if x is not None]
    return st.mean(xs) if xs else None


def f(x, nd=2):
    return "-" if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def table(runs, md=False):
    by = defaultdict(list)
    for (arm, board, _s), m in runs.items():
        by[(arm, board)].append(m)
    head = ["arm", "board", "seeds", "unrouted", "DRC errors", "too narrow mm per power net (mean)", "neck mm",
            "share_neck", "deficit", "wc fails", "wall s"]
    rows = []
    for (arm, board), ms in sorted(by.items(), key=lambda kv: (kv[0][0] != "baseline", kv[0])):
        errs = Counter()
        for m in ms:
            errs.update(m.get("errors") or {})
        nets = sorted({n for m in ms for n in m.get("nets", {})})
        per = ", ".join(f"{n} {mean([m['nets'][n]['neck_mm'] for m in ms if n in m['nets']]):.1f}" for n in nets)
        rows.append([arm, board, len(ms), sum(m.get("unrouted") or 0 for m in ms),
                     ", ".join(f"{k} {v}" for k, v in sorted(errs.items())) or "0", per,
                     f(mean([m.get("neck_mm_total") for m in ms]), 1),
                     f(mean([m["pooled"]["share_neck"] for m in ms])),
                     f(mean([m["pooled"]["deficit"] for m in ms])),
                     f(mean([len((m.get("width_check") or {}).get("fail") or []) for m in ms]), 1),
                     f(mean([m["wall_s"] for m in ms]), 0)])
    return render(head, rows, md)


def paired(runs, base="baseline", md=False, band=0.5):
    arms = sorted({a for a, _b, _s in runs} - {base})
    head = ["arm vs " + base, "board", "pairs", "d neck mm", "d share_neck", "d unrouted", "d DRC errors",
            "neck better/worse"]
    rows = []
    for arm in arms:
        boards = sorted({b for a, b, _s in runs if a == arm})
        for board in boards + ["(all)"]:
            pairs = [(runs[(base, b, s)], m) for (a, b, s), m in runs.items()
                     if a == arm and (board == "(all)" or b == board) and (base, b, s) in runs]
            if not pairs:
                continue
            dn = [m["neck_mm_total"] - b0["neck_mm_total"] for b0, m in pairs]
            ds = [(m["pooled"]["share_neck"] or 0) - (b0["pooled"]["share_neck"] or 0) for b0, m in pairs]
            du = [(m.get("unrouted") or 0) - (b0.get("unrouted") or 0) for b0, m in pairs]
            de = [(m.get("n_errors") or 0) - (b0.get("n_errors") or 0) for b0, m in pairs]
            rows.append([arm, board, len(pairs), f"{st.mean(dn):+.1f}", f"{st.mean(ds):+.3f}", f"{st.mean(du):+.2f}",
                         f"{st.mean(de):+.2f}", f"{sum(d < -band for d in dn)}/{sum(d > band for d in dn)}"])
    return render(head, rows, md)


def placement(runs, md=False):
    """Placement arms (metrics 'placement', from placement.json): per arm and board, over its seeds."""
    by = defaultdict(list)
    for (arm, board, _s), m in runs.items():
        if m.get("placement"):
            by[(arm, board)].append(m["placement"])
    head = ["arm", "board", "seeds", "outline kept", "courtyard overlaps", "displacement mm (mean)", "parts moved",
            "hot loop ratio max", "kept round"]
    rows = []
    for (arm, board), ps in sorted(by.items()):
        moved = sorted({r for p in ps for r in (p.get("displaced") or {})})
        lr = [v for p in ps for v in (p.get("loop_ratio") or {}).values()]
        rows.append([arm, board, len(ps), "yes" if all(p.get("outline_unchanged", True) for p in ps) else "NO",
                     sum(len(p.get("overlaps_after") or []) for p in ps),
                     f(mean([p.get("displacement_mm") for p in ps]), 1), " ".join(moved) or "-",
                     f(max(lr), 3) if lr else "-",
                     ",".join(str(p.get("kept_round")) for p in ps) if any("kept_round" in p for p in ps) else "-"])
    return render(head, rows, md) if rows else ""


def copper(runs, md=False):
    """Power copper post-pass and tombstone risk, per arm and board over its seeds (metrics 'tombstone',
    'zones_post')."""
    by = defaultdict(list)
    for (arm, board, _s), m in runs.items():
        if m.get("tombstone") or m.get("zones_post"):
            by[(arm, board)].append(m)
    head = ["arm", "board", "seeds", "tombstone warnings", "parts checked", "land entry mm (mean)", "copper mm2 (mean)",
            "necked parts",
            "zones kept"]
    rows = []
    for (arm, board), ms in sorted(by.items()):
        tw = [(m.get("tombstone") or {}).get("warnings") for m in ms]
        pcs = [((m.get("zones_post") or {}).get("power_copper") or {}) for m in ms]
        sel = [p.get("neck_selective") for p in pcs if p.get("neck_selective")]
        rows.append([arm, board, len(ms), sum(x for x in tw if x is not None),
                     sum((m.get("tombstone") or {}).get("checked") or 0 for m in ms),
                     f(mean([(m.get("land_entry") or {}).get("entry_mm") for m in ms]), 1),
                     f(mean([p.get("vector_mm2") for p in pcs]), 1),
                     (f"{sum(x.get('necked', 0) for x in sel)}/{sum(x.get('parts', 0) for x in sel)}" if sel else "-"),
                     f"{sum(1 for m in ms if (m.get('zones_post') or {}).get('kept'))}/{len(ms)}"])
    return render(head, rows, md) if rows else ""


def render(head, rows, md):
    rows = [[str(c) for c in r] for r in rows]
    if md:
        out = ["| " + " | ".join(head) + " |", "|" + "|".join("---" for _ in head) + "|"]
        out += ["| " + " | ".join(r) + " |" for r in rows]
        return "\n".join(out)
    w = [max(len(h), *(len(r[i]) for r in rows)) if rows else len(h) for i, h in enumerate(head)]
    out = ["  ".join(h.ljust(w[i]) for i, h in enumerate(head))]
    out += ["  ".join(c.ljust(w[i]) for i, c in enumerate(r)) for r in rows]
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--results", default=str(HERE / "results"))
    ap.add_argument("--base", default="baseline")
    ap.add_argument("--markdown", action="store_true")
    ap.add_argument("--seeds", default="1,2,3", help="comma-separated seeds to include ('all': every seed run)")
    ap.add_argument("--arms", default="", help="comma-separated arms to include (default all)")
    a = ap.parse_args(argv)
    runs = load(a.results)
    if a.seeds != "all":
        keep = {int(x) for x in a.seeds.split(",")}
        runs = {k: v for k, v in runs.items() if k[2] in keep}
    if a.arms:
        keep_arms = set(a.arms.split(",")) | {a.base}
        runs = {k: v for k, v in runs.items() if k[0] in keep_arms}
    if not runs:
        print("no finished runs under", a.results)
        return 1
    print(table(runs, a.markdown))
    print()
    print(paired(runs, a.base, a.markdown))
    cu = copper(runs, a.markdown)
    if cu:
        print()
        print(cu)
    pl = placement(runs, a.markdown)
    if pl:
        print()
        print(pl)
    return 0


if __name__ == "__main__":
    sys.exit(main())
