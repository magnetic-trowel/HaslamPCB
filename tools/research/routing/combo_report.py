# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Report of a postpass_job.py --measure-all campaign: every arm against its own untouched output (`control`).

    combo_report.py DIR [--subset power] > REPORT.md

Sections: width (width_human), cost (cp1, cpk, completion, DRC by type, validity, fallbacks), tombstones (ratio and
physics model), land balance (pad_balance's judge per arm; the fix step's copper and hazards), and the width gate's two
verdicts (width_check: ipc vs physics per net, with the nets where they disagree).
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


def ci(d, d_=3):
    if not d:
        return "-"
    lo, hi = boot(d)
    return f"{sum(d) / len(d):+.{d_}f} [{lo:+.{d_}f}, {hi:+.{d_}f}]"


def _n(h):
    """A count stored as a number or as the list itself (earlier job output)."""
    return len(h) if isinstance(h, list) else (h or 0)


def load(dirp):
    runs, arms = [], []
    for p in sorted(Path(dirp).glob("*.json")):
        r = json.loads(p.read_text())
        arms = arms or r["arms"]
        for name, rr in r["runs"].items():
            a = dict(rr.get("arms") or {})
            ctl = a.get("control")
            for arm, info in list(a.items()):
                zp = ((info or {}).get("score") or {}).get("zone_problems") or []
                if ctl and zp and all("board has no outline" in (z.get("reasons") or []) for z in zp):
                    a[arm] = dict(ctl, guarded="no outline")     # power_copper writes no zones there (5b06c39)
            runs.append(dict(board=r["board"], attempt=rr.get("attempt"), arms=a, netlist=rr.get("netlist")))
    return runs, arms


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("dir")
    ap.add_argument("--subset", default="power")
    ap.add_argument("--sample", type=int, default=8)
    a = ap.parse_args(argv)
    runs, arms = load(a.dir)
    boards = sorted({r["board"] for r in runs})
    out = [f"# corpus-combo: {len(boards)} boards, {len(runs)} runs (seeds), arms vs their own untouched output", ""]

    def per_board(arm, get):
        """{board: mean over seeds of get(info)} for runs where both arm and control have a value; with control."""
        acc = defaultdict(list)
        for r in runs:
            x, c = get(r["arms"].get(arm) or {}), get(r["arms"].get("control") or {})
            if x is not None and c is not None:
                acc[r["board"]].append((x, c))
        return {b: (sum(x for x, _ in v) / len(v), sum(c for _, c in v) / len(v)) for b, v in acc.items()}

    # ---- width
    out += ["## Width (width_human, subset `%s`; mean of seeds per board; arm - control, 95 %% board bootstrap)" % a.subset,
            "", "| arm | boards | share_x | Δ share_x | share_neck | Δ share_neck | deficit | Δ deficit |",
            "|---|---|---|---|---|---|---|---|"]
    for arm in arms:
        cells = []
        for k in ("share_x", "share_neck", "deficit"):
            pb = per_board(arm, lambda i, k=k: (((i.get("width") or {}).get(a.subset) or {}).get(k)))
            m = sum(x for x, _ in pb.values()) / len(pb) if pb else None
            cells += [f(m), "-" if arm == "control" else ci([x - c for x, c in pb.values()])]
        out.append(f"| {arm} | {len(per_board(arm, lambda i: 0 if i.get('score') else None))} | " + " | ".join(cells) + " |")

    # ---- cost
    out += ["", "## Cost (scored by the control's own scorer)", "",
            "| arm | cp1 | cpk | clean +/- vs control (runs) | completion | DRC errors / run | invalid | fallbacks | zones / run |",
            "|---|---|---|---|---|---|---|---|---|"]
    types = defaultdict(Counter)
    for arm in arms:
        by_b = defaultdict(dict)
        plus = minus = inval = fb = 0
        comp, errs, zones = [], [], []
        for r in runs:
            i = r["arms"].get(arm) or {}
            s, c = i.get("score") or {}, ((r["arms"].get("control") or {}).get("score") or {})
            by_b[r["board"]][r["attempt"]] = bool(s.get("clean"))
            plus += bool(s.get("clean") and not c.get("clean"))
            minus += bool(c.get("clean") and not s.get("clean"))
            inval += s.get("valid") is False
            fb += bool(i.get("fallback"))
            if s.get("completion") is not None:
                comp.append(s["completion"])
            errs.append(s.get("errors") or 0)
            zones.append(s.get("zones_added") or 0)
            types[arm].update(s.get("errors_by_type") or {})
        cp1 = [v.get(0, False) for v in by_b.values()]
        cpk = [any(v.values()) for v in by_b.values()]
        n = len(errs) or 1
        out.append(f"| {arm} | {f(sum(cp1) / len(cp1) if cp1 else None)} | {f(sum(cpk) / len(cpk) if cpk else None)} | "
                   f"+{plus} / -{minus} | {f(sum(comp) / len(comp) if comp else None)} | {f(sum(errs) / n, 2)} | {inval} | "
                   f"{fb} | {f(sum(zones) / n, 1)} |")
    out += ["", "DRC errors by type (all runs):", "", "| type | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for t in sorted(set().union(*[set(c) for c in types.values()]), key=lambda t: -types["control"][t]):
        out.append(f"| {t} | " + " | ".join(str(types[x][t]) for x in arms) + " |")

    # ---- tombstones
    out += ["", "## Tombstones (tombstone_check on the refilled board; warnings summed over runs, Δ per board vs control)", "",
            "| arm | ratio warnings | Δ ratio per board | physics warnings | Δ physics per board | boards worse (physics) |",
            "|---|---|---|---|---|---|"]
    for arm in arms:
        rat = per_board(arm, lambda i: (i.get("tombstone") or {}).get("warnings"))
        phy = per_board(arm, lambda i: (i.get("tombstone_physics") or {}).get("warnings"))
        tr = sum((i.get("tombstone") or {}).get("warnings") or 0 for r in runs for i in [r["arms"].get(arm) or {}])
        tp = sum((i.get("tombstone_physics") or {}).get("warnings") or 0 for r in runs for i in [r["arms"].get(arm) or {}])
        out.append(f"| {arm} | {tr} | {'-' if arm == 'control' else ci([x - c for x, c in rat.values()], 2)} | {tp} | "
                   f"{'-' if arm == 'control' else ci([x - c for x, c in phy.values()], 2)} | "
                   f"{sum(1 for x, c in phy.values() if x > c)} |")

    # ---- land balance
    out += ["", "## Land balance (pad_balance's judge, report only, every arm; summed over runs)", "",
            "| arm | parts | ratio warn | physics warn | would neck | widen | patch | combo | hazard |", "|---|---|---|---|---|---|---|---|---|"]
    causes = defaultdict(Counter)
    for arm in arms:
        s = Counter()
        for r in runs:
            pb = (r["arms"].get(arm) or {}).get("pad_balance_check") or {}
            s.update({k: v for k, v in (pb.get("summary") or {}).items() if isinstance(v, (int, float))})
            causes[arm].update(pb.get("hazards_by_cause") or {})
        out.append(f"| {arm} | {s['parts']} | {s['ratio_warnings']} | {s['physics_warnings']} | {s['neck']} | {s['widen']} | "
                   f"{s['patch']} | {s['combo']} | {s['hazard']} |")
    out += ["", "Hazards by cause (control, report-only corpus answer):", ""]
    for c, n in causes["control"].most_common(8):
        out.append(f"- {n}: {c}")
    fix = [p for r in runs for p in ((r["arms"].get("zones_selective_bal") or {}).get("passes") or []) if p.get("module")]
    if fix:
        rep = [p.get("report") or {} for p in fix]
        before = Counter(); after = Counter()
        for x in rep:
            before.update({k: v for k, v in (x.get("before") or {}).items() if isinstance(v, (int, float))})
            # nothing kept: the board is the step's input, so "after" is "before"
            after.update({k: v for k, v in (x.get("after") or x.get("before") or {}).items() if isinstance(v, (int, float))})
        out += ["", "pad_balance fix step (zones_selective_bal): "
                f"{len(fix)} runs, rc != 0 on {sum(1 for p in fix if p.get('rc'))}; remedies planned "
                f"{sum(x.get('planned') or 0 for x in rep)}, kept {sum(x.get('kept') or 0 for x in rep)}; copper removed "
                f"{sum(x.get('removed_mm2') or 0 for x in rep):.1f} mm2, added {sum(x.get('added_mm2') or 0 for x in rep):.1f} mm2; "
                f"hazards left {sum(_n(x.get('hazards')) for x in rep)}; physics warnings before {before['physics_warnings']} "
                f"-> after {after['physics_warnings']}; gate dropped it on "
                f"{sum(1 for x in rep if (x.get('gate') or {}).get('dropped'))} runs."]

    # ---- width gate verdicts
    out += ["", "## Width gate (width_check, corpus_netlist: DC-plan currents x 3; both verdicts per net)", "",
            "| arm | runs with judged nets | nets judged | fail ipc | fail physics | ipc-only fails | physics-only fails | runs failing ipc | runs failing physics |",
            "|---|---|---|---|---|---|---|---|---|"]
    dis = defaultdict(list)
    for arm in arms:
        nj = fi = fp = io = po = ri = rp = rj = 0
        for r in runs:
            w = (r["arms"].get(arm) or {}).get("width_check")
            if not w or not w.get("judged"):
                continue
            rj += 1
            nj += w["judged"]
            si, sp = set(w.get("fail_ipc") or []), set(w.get("fail_physics") or [])
            fi += len(si); fp += len(sp); io += len(si - sp); po += len(sp - si)
            ri += bool(si); rp += bool(sp)
            for n in si ^ sp:
                dis[arm].append((r["board"], r["attempt"], n, "ipc only" if n in si else "physics only",
                                 (w.get("nets") or {}).get(n) or {}))
        out.append(f"| {arm} | {rj} | {nj} | {fi} | {fp} | {io} | {po} | {ri} | {rp} |")
    for arm in ("control",):
        out += ["", f"Disagreements on `{arm}` (first {a.sample} of each kind):", "",
                "| board | seed | net | which | i_max A | min mm | short mm (ipc) | hot rise / limit C | drop / allow mV | J / limit A/mm2 |",
                "|---|---|---|---|---|---|---|---|---|---|"]
        for kind in ("ipc only", "physics only"):
            for b, s, n, k, x in [d for d in dis[arm] if d[3] == kind][:a.sample]:
                out.append(f"| {b} | {s} | {n} | {k} | {x.get('i_max')} | {x.get('min_mm')} | {x.get('short_mm')} | "
                           f"{x.get('hot_rise_c')} / {x.get('rise_limit_c')} | {x.get('drop_mv')} / {x.get('drop_allow_mv')} | "
                           f"{x.get('j_a_mm2')} / {x.get('j_limit_a_mm2')} |")
    nls = [r["netlist"] for r in runs if r.get("netlist")]
    out += ["", f"Netlists: {len(nls)} runs; power nets {sum(n.get('power_nets') or 0 for n in nls)}, judged (plan current) "
            f"{sum(n.get('judged') or 0 for n in nls)}; plan errors {sum(1 for n in nls if n.get('plan_error'))}."]
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
