# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rail physics in haslamres's reports: the results.csv columns and REPORT.md tables of rails_board.py's summaries.

Copper that is missing loses nothing and drops nothing. So two arms' losses and drops are compared only over the rails
closed in both boards of a pair, as are failed drops, and what sums over the whole board (return copper, the hottest track, junctions) only
when neither board has an open rail. A board whose DC solve was not computed reads as closed rails without current: it
is left out of every value, and counted. Open rails are compared by their number and the loads they cut. Only boards
measured by one evaluator are compared."""
import sys
from collections import defaultdict
from pathlib import Path

# results.csv column -> summary field; lower is better for every value. rail_fail: the rail limit checks that fail at the
# typical point (drops, the hottest track's rise, copper loss, each load an open rail cuts); limit_fail adds junctions; *_assumed: those
# resting on a prior the evaluator asks about
COLUMNS = dict(rail_W="rail_W", return_W="return_W", rail_copper_W="copper_W", rail_copper_ac_W="copper_ac_W",
               rail_drop_sum_V="drop_sum_V", rail_drop_max_V="drop_max_V", rail_drop_max_u="drop_max_u",
               rail_heat_K="heat_track_K", rail_heat_u="heat_track_u", rail_tj_max_C="tj_max_C", rail_fail="rail_fail",
               rail_junction_fail="junction_fail", rail_limit_fail="limit_fail", rail_fail_assumed="limit_fail_assumed",
               rail_fail_worst="limit_fail_worst", rail_unknown="limit_unknown", rail_checks="n_checks",
               rail_dc_band="dc_band", rail_mW_eq="mW_eq")


def newest(evals, current=None):
    """(evaluator id, summary) of a run's rail evaluation: the experiment's current evaluator's, else the newest; (None, {})."""
    have = {k: v for k, v in evals.items() if (v or {}).get("rails")}
    if not have:
        return None, {}
    k = current if current in have else max(have, key=lambda x: (have[x].get("at") or "", x))
    return k, have[k]["rails"]


def columns(rl):
    """The results.csv columns of a summary ({} or an error: every value None)."""
    ok = bool(rl) and not rl.get("error")
    return {c: rl.get(k) if ok else None for c, k in COLUMNS.items()} | dict(
        rail_open=len(rl.get("open_rails") or []) if ok else None, rail_error=(rl or {}).get("error"), rails_scored=ok)


def pair(a, b):
    """({metric: (A, B)}, why nothing was compared or None) of two summaries of one board, over what is closed in both."""
    if a.get("evaluator") != b.get("evaluator"):
        return {}, "measured by two evaluators"
    if "not_computed" in (a.get("dc_band"), b.get("dc_band")):
        return {}, "DC not computed"
    out = dict(open=(len(a.get("open_rails") or []), len(b.get("open_rails") or [])),
               open_loads=(a.get("open_loads") or 0, b.get("open_loads") or 0))
    opened = set(a.get("open_rails") or []) | set(b.get("open_rails") or [])
    la, lb = a.get("by_net_W") or {}, b.get("by_net_W") or {}
    rails = (set(a.get("rails") or []) & set(b.get("rails") or []) & set(la) & set(lb)) - opened
    if rails:
        out["rail_mW"] = tuple(1e3 * sum(x[r] for r in rails) for x in (la, lb))
    da, db = ({(d["rail"], d["load"]): d["V"] for d in x.get("drops") or [] if d.get("V") is not None and d["rail"] not in opened}
              for x in (a, b))
    loads = set(da) & set(db)
    if loads:
        out["drop_sum_mV"] = tuple(1e3 * sum(x[k] for k in loads) for x in (da, db))
        out["drop_max_mV"] = tuple(1e3 * max(x[k] for k in loads) for x in (da, db))
    # failed limits: the drops of the loads fed in both; the board-wide checks (hottest track, copper loss) with nothing open
    ca, cb = ({(c["kind"], c["subject"] if c["kind"] == "drop" else ""): c["ok"] is False for c in x.get("checks") or []
               if (c["kind"] == "drop" and c["subject"].rsplit("->", 1)[0] not in opened)
               or (c["kind"] in ("track_heat", "copper_loss") and not opened)} for x in (a, b))
    both = set(ca) & set(cb)
    out["fail"] = (sum(ca[k] for k in both), sum(cb[k] for k in both))
    if not opened:
        for k, f, sc in (("return_mW", "return_W", 1e3), ("heat_K", "heat_track_K", 1.0), ("tj_C", "tj_max_C", 1.0)):
            if a.get(f) is not None and b.get(f) is not None:
                out[k] = (sc * a[f], sc * b[f])
    return out, None


METRICS = (("open", "open rails"), ("open_loads", "loads cut by open rails"), ("fail", "failed limits, closed in both"), ("rail_mW", "rail copper mW, rails closed in both"),
           ("drop_sum_mV", "drop sum mV, loads closed in both"), ("drop_max_mV", "drop max mV, loads closed in both"),
           ("return_mW", "return copper mW, no open rail"), ("heat_K", "hottest track K, no open rail"),
           ("tj_C", "T_j max C, no open rail"))


def _f(x, nd=3):
    return "—" if x is None else f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def report(rows, names, summaries, base=None):
    """REPORT.md's rail sections (attempt 0; report-only), [] when nothing was measured. summaries: {(method, board,
    attempt): summary}."""
    ok = {k: s for k, s in summaries.items() if k[2] == 0 and not s.get("error")}
    if not ok:
        return []
    out = ["### Rail physics (haslam.excite.evaluate)", "",
           "Attempt 0, runs measured by `rephysics submit --rails`. Failures: limit checks over their limit at the typical point "
           "(drops, track rise, copper loss, and each load an open rail cuts); assumed: resting on a prior the evaluator asks about; unknown: not "
           "computed or invalid. No loss or drop is shown per method: the rails a method left open would make it look better.", "",
           "| method | boards measured | boards with open rails | open rails | boards failing | failures (assumed) | junction failures | unknown |",
           "|---|---|---|---|---|---|---|---|"]
    for n in names:
        ss = [s for (m, _, _), s in ok.items() if m == n]
        tot = lambda k: sum(s.get(k) or 0 for s in ss)
        n_open = [len(s.get("open_rails") or []) for s in ss]
        out.append(f"| {n} | {len(ss)} | {sum(1 for x in n_open if x)} | {sum(n_open)} | {sum(1 for s in ss if s.get('rail_fail'))} | "
                   f"{tot('rail_fail')} ({tot('limit_fail_assumed')}) | {tot('junction_fail')} | {tot('limit_unknown')} |")
    out.append("")
    arms = [n for n in names if n != base and any(k[0] == n for k in ok)]
    if base is None or not arms or not any(k[0] == base for k in ok):
        return out
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "bench" / "src"))
    from haslambench import stats
    repo = {r["board"]: r.get("repo") or r["board"] for r in rows}
    out += [f"### Rail physics against {base}", "",
            "Boards measured in both arms. Lower is better. CI: 95 % bootstrap over repositories; p: sign-flip on B − A.", "",
            "| B | metric | boards | A → B (mean) | B − A, 95 % CI | p | boards worse / better |", "|---|---|---|---|---|---|---|"]
    for n in arms:
        va, vb, skipped = defaultdict(dict), defaultdict(dict), defaultdict(list)
        for b in sorted({k[1] for k in ok}):
            if (base, b, 0) not in ok or (n, b, 0) not in ok:
                continue
            got, why = pair(ok[base, b, 0], ok[n, b, 0])
            if why:
                skipped[why].append(b)
            for k, (x, y) in got.items():
                if x is not None and y is not None:
                    va[k][b], vb[k][b] = float(x), float(y)
        for k, lab in METRICS:
            if not va[k]:
                continue
            t = stats.paired(va[k], vb[k], clusters={b: repo.get(b, b) for b in va[k]})
            out.append(f"| {n} | {lab} | {len(va[k])} | {_f(t['mean_a'])} → {_f(t['mean_b'])} | {_f(t['diff'])} "
                       f"[{_f(t['ci'][0])}, {_f(t['ci'][1])}] | {_f(t['p'], 4)} | {sum(1 for b in va[k] if vb[k][b] > va[k][b])} / "
                       f"{sum(1 for b in va[k] if vb[k][b] < va[k][b])} |")
        out += [f"| {n} | left out: {why} | {len(bs)} | — | — | — | {', '.join(bs)} |" for why, bs in skipped.items()]
    return out + [""]
