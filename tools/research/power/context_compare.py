# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Context-free against human-context stages, on one board and one evaluator (arithmetic on stored records).

    context_compare.py --free FREE_DIR --transplant TP_DIR --human-context REJUDGED_DIR[,DIR2] --stored STORED_DIR
                       --yardstick HUMAN_DIR[,DIR2] [--k-dev K] [--tol 0.02]

Per cell, four stages:
- yardstick: the board's human stage (stage_scoreboard.py --arm human rows);
- human-context: the lowest-watts feasible trial of the search run on the human board, as re-judged (rejudge.py judge
  outputs; a later directory wins per cell), feasibility against max(1, yardstick u);
- free, alone: the context-free search's chosen stage (its lowest-watts feasible Pareto member, else its best-margin
  stage) as judged alone, limits capped at 1: watts are the stage's own (no board), listed for reference only;
- free, on the board: that stage transplanted onto the human board (search.py --transplant-from) and judged there.

Compared on the board: watts (total and its split into stage / own-net copper / rest, terms.cost_split), the limit u's,
and the area taken per copper layer with the routing it displaces (haslam.stage.resources). Watts are priced under
--k-dev (default haslam.stage.terms.K_DEV) from each record's stored terms. Markdown on stdout, JSON with --json.
"""
import argparse
import glob
import json
import math
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def _yard(dirs, board, cell):
    for d in reversed(dirs):
        p = Path(d) / f"{board}.human.jsonl"
        if p.exists():
            for line in open(p):
                r = json.loads(line)
                if r.get("arm") == "human" and "error" not in r and cell in (r.get("cells") or {}):
                    return r["cells"][cell]
    return None


def _split(split_W, terms, k):
    """stage / own-net copper / rest / total under K_DEV k: the stage part from the stored terms (loss.loop x k), the
    copper parts as the evaluator split them (they do not depend on k)."""
    from haslam.stage import terms as T
    sp = split_W or {}
    stage = T.cost_from_terms({t: v for t, v in (terms or {}).items() if t != "loss.copper"}, k) if terms else None
    return dict(stage=stage, own=sp.get("feed_W"), rest=sp.get("rest_W"), total=T.cost_from_terms(terms, k) if terms else None)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--free", required=True)
    ap.add_argument("--transplant", required=True)
    ap.add_argument("--human-context", required=True, help="re-judged search directories, comma separated (later wins)")
    ap.add_argument("--stored", required=True, help="the stored human-context search (its Pareto files: objectives)")
    ap.add_argument("--yardstick", required=True, help="yardstick directories, comma separated (later wins)")
    ap.add_argument("--k-dev", type=float, default=None)
    ap.add_argument("--tol", type=float, default=0.02)
    ap.add_argument("--json", default="")
    ap.add_argument("--loads", required=True, help="which loads every record was judged at (printed with the table)")
    a = ap.parse_args(argv)
    import rejudge as RJ
    import search as S
    from haslam.stage import terms as T
    k = T.K_DEV if a.k_dev is None else a.k_dev
    ydirs = a.yardstick.split(",")
    out = []
    for pj in sorted(glob.glob(os.path.join(a.free, "*.pareto.json"))):
        d = json.load(open(pj))
        board, cell = d["board"], d["cell"]
        tag = os.path.basename(pj)[:-len(".pareto.json")]
        row = dict(board=board, cell=cell)
        y = _yard(ydirs, board, cell)
        if y:
            row["yardstick"] = dict(W=T.cost_W(y, k), split=_split(y.get("split_W"), T.compact_terms(y), k),
                                    limit_u=y.get("limit_u"), bus_V=y.get("bus_V"))
        # the context-free choice, alone
        par = d.get("pareto") or []
        trials = {}
        tp = pj[:-len(".pareto.json")] + ".trials.jsonl"
        if os.path.exists(tp):
            trials = {r["trial"]: r for r in map(json.loads, open(tp)) if isinstance(r.get("trial"), int)}
        feas = [trials[m["trial"]] for m in par if m["trial"] in trials]
        if feas:
            pick = min(feas, key=lambda r: T.cost_from_terms(r["terms"], k))
        else:
            pick = trials.get((d.get("best_margin") or {}).get("trial"))
        if d.get("error"):
            row["free_alone"] = dict(error=d["error"])
        elif pick:
            row["free_alone"] = dict(trial=pick["trial"], feasible=bool(feas), W=T.cost_from_terms(pick["terms"], k),
                                     limit_u=pick.get("limit_u"), exceeded=[e for e in pick.get("exceeded") or []
                                                                           if e["limit"] in S.OTHER],
                                     area=(pick.get("resources") or {}).get("taken_mm2"), judged=d.get("judged"),
                                     n_feasible=d.get("feasible"), ports=d.get("ports"), bus_V=pick.get("bus_V"))
        # the same stage on the human board
        tj = Path(a.transplant) / f"{tag}.transplant.json"
        if tj.exists():
            t = json.load(open(tj))
            r = t.get("on_human_board") or {}
            if r.get("cost_W") is not None:
                w = T.cost_from_terms(r["terms"], k)
                ref_u = (y or {}).get("limit_u") or {}
                row["free_on_board"] = dict(
                    trial=(t.get("picked") or {}).get("trial"), W=w, split=_split(r.get("split_W"), r.get("terms"), k),
                    limit_u=r.get("limit_u"), area=(r.get("resources") or {}).get("taken_mm2"),
                    displaced=(r.get("resources") or {}).get("objective_mm2"),
                    shift_mm=max((r.get("legalize_shift_mm") or {"": 0.0}).values()),
                    feasible_vs_human=S._limits_ok(r.get("limit_u") or {}, ref_u, S.OTHER, a.tol) <= 0,
                    feasible_at_1=S._limits_ok(r.get("limit_u") or {}, {}, S.OTHER, a.tol) <= 0,
                    same_bus_V=T.same_bus_volts(r, y))
            else:
                row["free_on_board"] = dict(error=t.get("error") or r.get("error") or r.get("judge_error") or
                                            f"not legal on the human board: unplaced {r.get('unplaced')}, DRC {r.get('drc')}")
        # the human-context choice (re-judged)
        rows = None
        for hd in a.human_context.split(","):
            p = Path(hd) / f"{tag}.trials.jsonl"
            if p.exists():
                rows = [r for r in map(json.loads, open(p)) if r.get("cost_W") is not None]
        if rows and y:
            sp = Path(a.stored) / f"{tag}.pareto.json"
            objectives = (json.load(open(sp)).get("objectives") if sp.exists() else None) or list(S.OBJECTIVES)
            tb = RJ.cell_table(rows, y, objectives, a.tol, k_dev=k)
            best = min(tb["feasible_rows"], key=lambda r: r["_watts"]) if tb["feasible_rows"] else None
            if best:
                row["human_context"] = dict(trial=best["trial"], W=best["_watts"],
                                            split=_split(best.get("split_W"), best.get("terms"), k), limit_u=best.get("limit_u"),
                                            area=(best.get("resources") or {}).get("taken_mm2"),
                                            displaced=(best.get("resources") or {}).get("objective_mm2"),
                                            n_feasible=tb["feasible"], judged=tb["judged"])
            else:
                row["human_context"] = dict(error="no feasible trial", judged=tb["judged"])
        out.append(row)
    if a.json:
        Path(a.json).write_text(json.dumps(out, indent=1, default=str))
    f = lambda x, n=3: "—" if x is None else f"{x:.{n}g}"                                      # noqa: E731
    fu = lambda u: "—" if not u else " ".join(f"{k_[:2]}{v:.2g}" for k_, v in sorted(u.items()))   # noqa: E731
    ar = lambda x: "—" if not x else "/".join(f"{v:.0f}" for v in x.values())                  # noqa: E731
    print(f"Loads: {a.loads}\n")
    print(f"K_DEV {k:g}. W in mW; u: ov overshoot, pi pickup, te temp.junction, su supply, ca cable_cm; area mm2 per "
          f"copper layer (top/.../bottom).\n")
    print("| cell | yardstick W (stage/own/rest) | human-context W (stage/own/rest) | free on board W (stage/own/rest) | "
          "free/yard (P free truly lower) | free/human-ctx (P) | u yardstick | u human-context | u free on board | free alone: ok, W, u | "
          "area human-ctx | area free on board | area free alone | max shift mm |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    mw = lambda s: "—" if not s or s.get("total") is None else (  # noqa: E731
        f"{s['total'] * 1e3:.3g} ({f(s['stage'] and s['stage'] * 1e3)}/{f(s['own'] is not None and s['own'] * 1e3 or None)}"
        f"/{f(s['rest'] is not None and s['rest'] * 1e3 or None)})")
    from haslam.stage import front as FR
    P = lambda x, o: "" if not (x.get("W") and o and o.get("W")) else (  # noqa: E731
        f" (P {FR.confidence({'W.total': x['W']}, {'W.total': o['W']})['W.total']:.2f})")
    lg = dict(fy=[], fh=[], fy_stage=[], fh_stage=[])
    for r in out:
        y, h, fb, fa = r.get("yardstick"), r.get("human_context") or {}, r.get("free_on_board") or {}, r.get("free_alone") or {}
        ry = fb["W"] / y["W"] if fb.get("W") and y and y.get("W") else None
        rh = fb["W"] / h["W"] if fb.get("W") and h.get("W") else None
        if ry:
            lg["fy"].append(math.log(ry))
        if rh:
            lg["fh"].append(math.log(rh))
        for key, o in (("fy_stage", y), ("fh_stage", h)):
            if fb.get("W") and o and (o.get("split") or {}).get("stage") and fb["split"].get("stage"):
                lg[key].append(math.log(fb["split"]["stage"] / o["split"]["stage"]))
        print(f"| {r['board'][:22]}.{r['cell'].split(':')[-1]} | {mw((y or {}).get('split'))} | "
              f"{mw(h.get('split')) if h.get('W') else h.get('error', '—')} | "
              f"{mw(fb.get('split')) if fb.get('W') else (fb.get('error') or '—')[:60]} | {f(ry)}{P(fb, y)} | "
              f"{f(rh)}{P(fb, h)} | "
              f"{fu((y or {}).get('limit_u'))} | {fu(h.get('limit_u'))} | {fu(fb.get('limit_u'))} | "
              f"{'yes' if fa.get('feasible') else 'no: ' + ', '.join(e['limit'] + ' ' + format(e['u'], '.2g') for e in fa.get('exceeded') or []) if fa else '—'}"
              f", {f(fa.get('W') and fa['W'] * 1e3)}, {fu(fa.get('limit_u'))} | {ar(h.get('area'))} | {ar(fb.get('area'))} | "
              f"{ar(fa.get('area'))} | {f(fb.get('shift_mm'))} |")
    g = lambda xs: "—" if not xs else f"{math.exp(sum(xs) / len(xs)):.3f} (n={len(xs)})"         # noqa: E731
    print(f"\nGeometric means on the human board: free / yardstick total {g(lg['fy'])}, stage {g(lg['fy_stage'])}; "
          f"free / human-context total {g(lg['fh'])}, stage {g(lg['fh_stage'])}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
