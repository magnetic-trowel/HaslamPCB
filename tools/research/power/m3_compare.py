# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M3 A/B: stage watts and routing guards of treatment arms against a control, paired per board and seed.

    m3_compare.py --scores 'DIR/*.jsonl' --results EXP/results.csv --control 85993b60 --arm NAME=METHOD_PREFIX ...

--scores: stage_scoreboard.py lines (one evaluator, the stated-load facts) of the control's and the arms' runs;
--results: haslamres exp report's results.csv (routing: clean, unconnected, errors, errors_by_type, cpu_s).
Per arm against the control:
- watts, on three metrics (haslam.stage.terms.cost_split, the scoreboard rows' split_W), each per (board, seed, cell)
  closed in both as log(arm / control), geometric mean ratio with a 95 % bootstrap CI over boards (cells and seeds of
  a board resampled together):
    stage      the cell's own loss terms + its parts' temperature loss: what the stage's layout sets;
    stage+own  that plus the board's DC copper loss in copper of the cell's own nets (input, output, switch node):
               the stage and the paths that feed it and carry its output, which the router lays;
    total      cost_W: that plus the rest of the board's copper loss (ground, every other net).
  --gate names the metric the pre-registered gate is stated on (PLAN.md; default total, as registered 2026-12-03);
  the other two are reported beside it, never substituted. A row scored before the split existed has only total;
- held and not held, never averaged together: with --stage-report NAME=PATTERN (the run's report of each arm,
  {board} and {attempt} in the pattern; its stage.summary = {cells, held, not_held: {cell: {why, variants_tried}}}) an
  arm's cells are reported in two rows: the cells whose stage the run held, and the cells it dropped (on those the
  arm is the default flow), each with its own count; a run with no stage report counts its cells as "unknown";
- --loads says which loads the scores were judged at (stated-load facts, or the evaluator's class priors, which are
  one to two orders of magnitude lower on converter boards): printed above the table, required;
- cells open in the arm but closed in the control (and the reverse) counted apart; limit u worse than the control's
  (any limit, beyond 0) counted;
- routing: cp1 (clean share, seed 0), cpk (any seed clean), unconnected and DRC errors summed, errors by type,
  CPU-h of the methods' runs (results.csv cpu_s; the campaign's job CPU is in REPORT.md); paired differences per
  board and seed with a 95 % bootstrap CI over boards;
- no board: a run that delivered no board (no_output, not run, killed, ...) where the other side delivered one is
  counted apart (arm only / control only) and printed as a guard failure under the table; it is left out of the
  paired unconnected and error differences (it has no count, and read as 0 it looked like a clean board), and
  every cell the control's board has there counts as open in the arm.
- results.csv must hold every run: when it may lack some (results.state.json: written with jobs pending; runs of
  the experiment finished after it was written) the script stops (--allow-stale prints a warning instead).
Prints a markdown table; the gate is applied by the reader against PLAN.md (no thresholds here).
"""
import argparse
import csv
import glob
import json
import math
import random
import os
import sys
from collections import defaultdict
from pathlib import Path


def boot(per_board, n=2000, seed=0):
    """Mean of per-board values and its 95 % bootstrap CI (boards resampled)."""
    vals = [v for v in per_board.values() if v is not None]
    if not vals:
        return None, None, None
    rng = random.Random(seed)
    m = sum(vals) / len(vals)
    bs = sorted(sum(rng.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return m, bs[int(0.025 * n)], bs[int(0.975 * n) - 1]


METRICS = ("stage", "stage+own", "total")


def metric_W(cell, metric):
    """A scoreboard cell's watts on `metric` (METRICS); None when the cell is open or the row has no split."""
    if metric == "total":
        return cell.get("cost_W")
    sp = cell.get("split_W") or {}
    if sp.get("stage_W") is None:
        return None
    if metric == "stage":
        return sp["stage_W"]
    return None if sp.get("feed_W") is None else sp["stage_W"] + sp["feed_W"]


def held_cells(pattern, keys):
    """{(board, attempt): the cell ids the run did not hold} from each run's stage report (stage.summary.not_held;
    every other cell of that run was held). A run whose report is missing or has no stage summary is left out (its
    cells are 'unknown')."""
    import os
    out = {}
    for board, at in keys:
        p = pattern.format(board=board, attempt=at)
        if not os.path.exists(p):
            continue
        sm = ((json.load(open(p)).get("stage") or {}).get("summary")) or None
        if sm is not None:
            out[(board, at)] = set(sm.get("not_held") or {})
    return out


def subset(cells_by_run, not_held, want):
    """The cells of each run that were held (want True), not held (False), or whose run has no stage report (None)."""
    out = {}
    for key, cc in cells_by_run.items():
        nh = not_held.get(key)
        keep = {cid: v for cid, v in cc.items() if (None if nh is None else cid not in nh) is want}
        if keep:
            out[key] = keep
    return out


def watts_ratios(ctl_c, arm_c):
    """{metric: dict(geo, lo, hi, n)} of arm / control over cells closed in both, plus open and worse counts.
    ctl_c, arm_c: {(board, attempt): {cell id: scoreboard cell}}; only the arm's cells are compared."""
    out, open_a, open_c, worse = {}, 0, 0, 0
    for metric in METRICS:
        lr, n = defaultdict(list), 0
        for key, cc in ctl_c.items():
            ca = arm_c.get(key)
            if ca is None:
                continue
            for cid, v in cc.items():
                if cid not in ca:
                    continue
                w = ca[cid]
                wc, wa = metric_W(v, metric), metric_W(w, metric)
                if metric == "total":
                    if wc is None and wa is not None:
                        open_c += 1
                    elif wa is None and wc is not None:
                        open_a += 1
                    elif wa and wc:
                        lu, lc = w.get("limit_u") or {}, v.get("limit_u") or {}
                        worse += any(lu.get(k, 0) > lc.get(k, 0) for k in lc)
                if wa and wc:
                    lr[key[0]].append(math.log(wa / wc))
                    n += 1
        m, lo, hi = boot({b: sum(x) / len(x) for b, x in lr.items()})
        out[metric] = dict(geo=None if m is None else math.exp(m), lo=None if m is None else math.exp(lo),
                           hi=None if m is None else math.exp(hi), n=n)
    return dict(metrics=out, open_arm=open_a, open_control=open_c, limits_worse=worse)


def has_board(r):
    """A results.csv row whose run delivered a board the scorer counted (an unconnected count is there)."""
    return r.get("status") == "ok" and (r.get("unconnected") or "") != ""


def no_board(ctl_r, arm_r):
    """(keys where the control delivered a board and the arm did not, the reverse): (board, attempt) pairs of runs
    the experiment has a row for on both sides."""
    keys = set(ctl_r) & set(arm_r)
    return (sorted(k for k in keys if has_board(ctl_r[k]) and not has_board(arm_r[k])),
            sorted(k for k in keys if has_board(arm_r[k]) and not has_board(ctl_r[k])))


def stale_reasons(results):
    """Why results.csv may lack runs, [] when nothing says so (haslamres results_freshness, read here without its
    queue check): written while the campaign's jobs were pending, or runs of the experiment newer than it."""
    p = Path(results)
    out, t, name = [], p.stat().st_mtime, p.parent.name
    try:
        pend = ((json.loads((p.parent / "results.state.json").read_text()).get("campaign")) or {}).get("pending")
    except (OSError, ValueError, AttributeError):
        pend = None
    if pend:
        out.append(f"written while {pend} of the campaign's jobs were queued or running")
    try:
        boards = (p.parent / "boards.txt").read_text().split()
    except OSError:
        boards = []
    late = 0
    for b in boards:
        for rj in glob.glob(os.path.join(p.parent.parent.parent, "boards", b, "runs", "*", "run.json")):
            if os.path.getmtime(rj) > t:
                try:
                    late += json.loads(Path(rj).read_text()).get("experiment") == name
                except (OSError, ValueError):
                    pass
    if late:
        out.append(f"{late} runs of the experiment finished after it was written")
    return out


def load_scores(pattern):
    out = {}
    for f in glob.glob(pattern):
        for line in open(f):
            r = json.loads(line)
            if r.get("error"):
                continue
            out[(r["board"], str(r["arm"]), str(r["attempt"]))] = r.get("cells") or {}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--control", required=True, help="method id prefix of the control")
    ap.add_argument("--arm", action="append", required=True, help="NAME=METHOD_PREFIX")
    ap.add_argument("--stage-report", action="append", default=[], metavar="NAME=PATTERN",
                    help="an arm's run reports, {board} and {attempt} in the path: held and dropped cells apart")
    ap.add_argument("--loads", required=True, help="the loads the scores were judged at (printed with the table)")
    ap.add_argument("--allow-stale", action="store_true",
                    help="use a results.csv that may lack runs (stale_reasons), with a warning above the table")
    ap.add_argument("--gate", default="total", choices=METRICS,
                    help="the watts metric the pre-registered gate is stated on (PLAN.md); marked in the table")
    a = ap.parse_args(argv)
    sc = load_scores(a.scores)
    stale = stale_reasons(a.results)
    if stale and not a.allow_stale:
        sys.exit(f"{a.results} may lack runs: {'; '.join(stale)}. Run `haslamres exp report` again "
                 "(or --allow-stale)")
    rows = list(csv.DictReader(open(a.results)))

    def runs(prefix):
        return {(r["board"], r["attempt"]): r for r in rows if r["method_id"].startswith(prefix)}

    def cells(prefix):
        return {(b, at): c for (b, arm, at), c in sc.items() if arm.split(":")[0].startswith(prefix)}

    ctl_r, ctl_c = runs(a.control), cells(a.control)
    for w in stale:
        print(f"**WARNING: results.csv may lack runs: {w}.**\n")
    print(f"Loads: {a.loads}\n")
    print(f"Watts ratios arm / control, geometric mean [95 % CI] (cells). The gate is stated on: {a.gate}.\n")
    reports = dict(x.split("=", 1) for x in a.stage_report)
    print("| arm | " + " | ".join(f"{m}{' (GATE)' if m == a.gate else ''}" for m in METRICS) +
          " | open: arm only / control only | limits worse | no board: arm only / control only | "
          "cp1 | cpk | unconnected | DRC errors | d unconnected / run (CI) | d errors / run (CI) | CPU-h (methods) |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    fails = []
    for spec in [("control", a.control)] + [tuple(x.split("=", 1)) for x in a.arm]:
        name, pre = spec
        ar, ac = runs(pre), cells(pre)
        groups = [("", ac)]
        if name in reports:               # held cells and dropped cells are two populations: one row each
            held = held_cells(reports[name], list(ac))
            groups = [(f" held ({sum(len(v) for v in g.values())} cells)", g) for g in [subset(ac, held, True)]] + \
                     [(f" not held = default flow ({sum(len(v) for v in g.values())} cells)", g)
                      for g in [subset(ac, held, False)]] + \
                     [(f" held unknown ({sum(len(v) for v in g.values())} cells)", g)
                      for g in [subset(ac, held, None)] if g]
        for label, g in groups[:-1]:
            wr = watts_ratios(ctl_c, g)
            geo = " | ".join("—" if r["geo"] is None else f"{r['geo']:.3f} [{r['lo']:.3f}, {r['hi']:.3f}] ({r['n']})"
                             for r in (wr["metrics"][m] for m in METRICS))
            print(f"| {name}{label} | {geo} | {wr['open_arm']} / {wr['open_control']} | {wr['limits_worse']} "
                  f"| | | | | | | | |")
        label, g = groups[-1]
        name_ = name + label
        wr = watts_ratios(ctl_c, g)
        geo = " | ".join("—" if r["geo"] is None else f"{r['geo']:.3f} [{r['lo']:.3f}, {r['hi']:.3f}] ({r['n']})"
                         for r in (wr["metrics"][m] for m in METRICS))
        open_a, open_c, worse = wr["open_arm"], wr["open_control"], wr["limits_worse"]
        nb_a, nb_c = no_board(ctl_r, ar) if name != "control" else ([], [])
        open_a += sum(len(ctl_c.get(k) or {}) for k in nb_a)   # the control's cells there: open in the arm
        if nb_a:
            fails.append(f"- **{name}: no board on {len(nb_a)} runs where the control delivered one** "
                         f"({', '.join(f'{b} a{at}' for b, at in nb_a)}): a guard failure.")
        du, de = defaultdict(list), defaultdict(list)
        for key, r in ar.items():
            c = ctl_r.get(key)
            if c and has_board(c) and has_board(r):
                du[key[0]].append(float(r["unconnected"] or 0) - float(c["unconnected"] or 0))
                de[key[0]].append(float(r["errors"] or 0) - float(c["errors"] or 0))
        fu = boot({b: sum(x) / len(x) for b, x in du.items()})
        fe = boot({b: sum(x) / len(x) for b, x in de.items()})
        clean0 = [r["clean"] == "True" for (b, at), r in ar.items() if at == "0"]
        anyc = defaultdict(bool)
        for (b, at), r in ar.items():
            anyc[b] |= r["clean"] == "True"
        fmt = lambda t: f"{t[0]:+.2f} [{t[1]:+.2f}, {t[2]:+.2f}]" if t[0] is not None else "—"
        print(f"| {name_} | {geo} | {open_a} / {open_c} | {worse} | {len(nb_a)} / {len(nb_c)} | "
              f"{sum(clean0) / max(1, len(clean0)):.3f} | {sum(anyc.values()) / max(1, len(anyc)):.3f} | "
              f"{sum(float(r['unconnected'] or 0) for r in ar.values()):.0f} | "
              f"{sum(float(r['errors'] or 0) for r in ar.values()):.0f} | {fmt(fu)} | {fmt(fe)} | "
              f"{sum(float(r['cpu_s'] or 0) for r in ar.values()) / 3600:.1f} |")
    if fails:
        print("\nRuns without a board:")
        print("\n".join(fails))
    print("\nDRC errors by type (summed over runs):")
    for spec in [("control", a.control)] + [tuple(x.split("=", 1)) for x in a.arm]:
        tot = defaultdict(int)
        for r in runs(spec[1]).values():
            for k, v in (json.loads(r["errors_by_type"]) if r.get("errors_by_type", "").startswith("{") else {}).items():
                tot[k] += int(v)
        print(f"- {spec[0]}: " + ", ".join(f"{k} {v}" for k, v in sorted(tot.items())) if tot else f"- {spec[0]}: none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
