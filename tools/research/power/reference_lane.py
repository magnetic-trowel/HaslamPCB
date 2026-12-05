# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The reference lane of the power-stage search (haslam.stage.reference): one worker that, beside a search or over a
stored one, takes the newest design, judges it precisely, records it, and says when fast and precise diverge.

    reference_lane.py follow SEARCH_DIR TAG OUT_DIR [--n N] [--pitch MM]      # beside a running search.py
    reference_lane.py replay SEARCH_DIR TAG OUT_DIR [--n N] [--max-designs K] # over a stored search, on its own clock
    reference_lane.py report OUT_DIR [--md FILE]                              # the logs' agreement tables
    reference_lane.py plant OUT_DIR --objective L_loop --factor 1.5 --where n_vias<=4 [--lane judge] [--md FILE]
    reference_lane.py standin SEARCH_DIR OUT_DIR      # the quote lane against the search's own judge calls, no new run
    reference_lane.py precise OUT.jsonl BOARD FACTS.json [--n N] [--pitch MM] [--cell-pitch MM]   # one board

TAG is <board>.<cell id with ':' as '_'>, the stem of the search's <TAG>.trials.jsonl. The search never waits: the
lane reads its trial log, and what it writes (OUT_DIR/<TAG>.reference.jsonl, one line per referenced design, and
OUT_DIR/<TAG>.reference.json, the tracker's report with the present corrections) the search may read or not.

One turn: the search's visible trials by class (reference.classify); the turn's design (reference.next_pick: pick,
quote-rejected, dominated, quote-rejected); its board (a judged trial's stored board; a quote-rejected trial's from
the search's spool (search.py --reference-spool), else staged again from its knobs, which replay always does); the
precise evaluation (reference.precise: --n mesh positions, default 6 as judge_noise.py; the standard error is
recorded with every value); the tracker (reference.Tracker) with the fast values the search had at that time: the
judge's single call, and the quote through the search's own fit (_fit on the judged pairs visible then, per
objective, with its residual). Replay keeps the search's clock from the stored stage_s and judge_s (a round's trials
become visible when the round ends, `--batch` trials in parallel) and the lane's from its own measured seconds, so
"the newest design when the lane is free" is what a live lane would have seen. A design already in the log is not
judged again (a killed lane resumes).

`plant` replays a lane log with a planted divergence: the fast value of one objective scaled by a factor on the
designs with a knob property, from the lane's first design on (or --from K): how many designs until the lane flags
it, and the agreement before, with the plant, and after the refit (in sample and leaving each design out).

Memory: one evaluation at a time; the tracker holds vectors only. Cost is in every line (seconds, restage seconds).
"""
import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


# ----------------------------------------------------------------------------- the search's log
def load_trials(path):
    """The search's own trials (integer trial numbers) in log order; a torn last line is skipped."""
    out = []
    if not os.path.exists(path):
        return out
    for line in open(path):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if isinstance(r.get("trial"), int):
            out.append(r)
    return out


def search_clock(rows, batch, oversample):
    """Seconds since the search's first trial at which each row became visible: rounds of batch x oversample trials,
    staged then judged by `batch` parallel workers, written when the round ends."""
    out, t, n = [], 0.0, batch * oversample
    for i in range(0, len(rows), n):
        rnd = rows[i:i + n]
        t += (sum(r.get("stage_s") or 0.0 for r in rnd) + sum(r.get("judge_s") or 0.0 for r in rnd)) / batch
        out += [t] * len(rnd)
    return out


def quote_fits(rows):
    """{objective: dict(a, b, sd, n)}: the search's quote-to-judge fit on the judged pairs of `rows`, per objective
    the quote has (W.total as search.py's own `fit`; L_loop and R_loop the same way), with its residual."""
    from haslam.stage import reference as RF
    from search import _fit
    out = {}
    judged = [r for r in rows if r.get("fidelity") == "full" and r.get("cost_W")]
    for k in ("W.total", "L_loop", "R_loop"):
        pairs = [(RF.quote_vector(r).get(k), RF.judged_vector(r).get(k)) for r in judged]
        pairs = [(q, f) for q, f in pairs if q and f]
        ab = _fit(pairs)
        sd = RF.fit_residual(pairs, ab)
        if ab is not None and sd is not None:
            out[k] = dict(a=ab[0], b=ab[1], sd=sd, n=len(pairs))
    return out


def fast_of(rec, fits):
    """({lane: vector}, {lane: {objective: relative sd}}, {lane: {objective: its degrees of freedom}}) the search had of a trial: the judge's call where it was
    judged, and the quote through the fits of that time (objectives without a fit yet are left out)."""
    from haslam.stage import reference as RF
    fast, sd, dof = {}, {"quote": {}}, {"quote": {}}
    if rec.get("fidelity") == "full" and rec.get("cost_W") is not None:
        fast["judge"] = RF.judged_vector(rec)
    q = {}
    for k, x in RF.quote_vector(rec).items():
        if k in fits:
            q[k] = math.exp(fits[k]["a"] + fits[k]["b"] * math.log(x))
            sd["quote"][k] = fits[k]["sd"]
            dof["quote"][k] = fits[k]["n"] - 2
    if q:
        fast["quote"] = q
    return fast, sd, dof


# ----------------------------------------------------------------------------- boards
class Boards:
    """The board of a trial for the precise evaluation: a judged trial's stored board; a quote-rejected one from the
    search's spool, else staged again from its knobs on the stage alone (the search's own alone_board and
    trial_stage; the stage-alone board is made once)."""

    def __init__(self, board_id, cell_id, facts, work, set_values=()):
        self.board_id, self.cell_id, self.facts, self.work = board_id, cell_id, facts, Path(work)
        self.set_values, self.alone = list(set_values), None
        from p2_stage import set_project
        set_project(board_id)

    def _alone(self):
        if self.alone is None:
            import search as S
            from haslam.board import pcbnew_io
            from haslam.board.kicad_file import load
            from haslam.circuit.brief import build
            from p2_stage import with_project
            src = self.work / "board.kicad_pcb"
            pcbnew_io.resave(str(S.CORPUS / "boards" / self.board_id / "board.kicad_pcb"), str(src))
            if self.set_values:
                S.set_values(src, dict(kv.split("=", 1) for kv in self.set_values))
            with_project(src)
            b = load(src)
            cell = next(s for s in build(b, facts=False)["structures"] if s.get("id") == self.cell_id)
            self.alone = S.alone_board(src, b, cell, self.work / "alone", None)
        return self.alone

    def of(self, rec):
        """(board path, DRC report path, dict(source, seconds, quote as staged again)) or (None, None, why)."""
        from p2_stage import drc_counts
        t0 = time.time()
        d = self.work / f"t{rec['trial']}"
        d.mkdir(parents=True, exist_ok=True)
        for src, why in ((rec.get("board"), "stored"), (rec.get("spool"), "spool")):
            if src and os.path.exists(src):
                dst = d / "cand.kicad_pcb"
                shutil.copy2(src, dst)
                drc_counts(dst, d / "cand.drc.json")
                return dst, d / "cand.drc.json", dict(source=why, seconds=round(time.time() - t0, 1))
        import search as S
        src, _b2, c2, ref_drc, ref_path, _rec = self._alone()
        r = S.trial_stage((str(src), c2, rec["knobs"], str(d), ref_drc, None, str(ref_path), self.facts, True))
        info = dict(source="staged again", seconds=round(time.time() - t0, 1), quote=r.get("quote"),
                    quote_stored=rec.get("quote"), drc_excess=r.get("drc_excess"), error=r.get("error"))
        if r.get("board") and r.get("drc_excess") == 0:
            return Path(r["board"]), Path(r["drc_path"]), info
        return None, None, info


def project_files(board_id):
    from search import CORPUS
    return [str(p) for p in (CORPUS / "boards" / board_id).glob("board.kicad_[pd][rr][ou]")]


# ----------------------------------------------------------------------------- the lane
def lane(a, live):
    from haslam.stage import reference as RF
    from search import _fit
    sd, out = Path(a.search_dir), Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    board_id = a.tag.split(".cell_")[0]
    log_path, rep_path = out / f"{a.tag}.reference.jsonl", out / f"{a.tag}.reference.json"
    trials_path, pareto_path = sd / f"{a.tag}.trials.jsonl", sd / f"{a.tag}.pareto.json"
    # what the search judges with: its Pareto file once it has ended, else the file it writes when it starts
    # (search.py --reference-spool: <TAG>.judge.json)
    meta_path = pareto_path if pareto_path.exists() else sd / f"{a.tag}.judge.json"
    meta = json.loads(meta_path.read_text())
    cell_id, facts = meta["cell"], meta.get("facts")
    work = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp()) / f"ref.{a.tag}"
    work.mkdir(parents=True, exist_ok=True)
    boards = Boards(board_id, cell_id, facts, work, meta.get("set_values") or ())
    pf = project_files(board_id)
    tr = RF.Tracker(fit=_fit)
    cached = {}
    if log_path.exists():
        for line in open(log_path):
            try:
                d = json.loads(line)
            except ValueError:
                continue
            cached[d["trial"]] = d
    done, step, lane_t = set(), 0, 0.0
    fresh = open(log_path, "w")                 # rewritten in lane order from the cache and the new work
    while a.max_designs <= 0 or len(tr.designs) < a.max_designs:
        rows = load_trials(trials_path)
        ended = (not live) or pareto_path.exists()
        if live:
            visible = rows
        else:
            clock = search_clock(rows, a.batch, a.oversample)
            lane_t = max(lane_t, clock[0] if clock else 0.0)
            visible = [r for r, t in zip(rows, clock) if t <= lane_t]
        nxt = RF.next_pick(RF.classify(visible), done, step) if visible else None
        if nxt is None:
            if live and not ended:
                time.sleep(a.poll_s)
                continue
            if not live and len(visible) < len(rows):
                lane_t = clock[len(visible)]     # the lane idles until the search's next round
                continue
            break
        cls, trial = nxt
        rec = next(r for r in visible if r["trial"] == trial)
        done.add(trial)
        fits = quote_fits(visible)
        fast, sd_fast, dof_fast = fast_of(rec, fits)
        d = cached.get(trial)
        if d is None or not d.get("precise"):
            d = dict(trial=trial, knobs=rec.get("knobs"))
            t0 = time.time()
            try:
                bp, drc, info = boards.of(rec)
                d["board"] = info
                if bp is None:
                    raise RuntimeError(f"no board: {info}")
                d["precise"] = RF.precise(str(bp), facts, cell_id, work / f"p{trial}", a.n, pitch=a.pitch,
                                          cell_pitch=a.cell_pitch, drc=str(drc), project_files=pf,
                                          log=lambda m: print(f"{a.tag} t{trial}: {m}", flush=True))
            except Exception as e:  # noqa: BLE001 (recorded; the lane goes on with the next design)
                d["error"] = f"{type(e).__name__}: {e}"[:400]
            d["seconds"] = round(time.time() - t0, 1)
            shutil.rmtree(work / f"t{trial}", ignore_errors=True)
        d.update(cls=cls, step=step, lane_clock_s=round(lane_t, 1), visible_trials=len(visible),
                 fast=fast, sd_fast=sd_fast, dof_fast=dof_fast, quote_fit=fits, fidelity=rec.get("fidelity"))
        lane_t += d.get("seconds") or 0.0
        step += 1
        if d.get("precise"):
            sig = tr.add(d)
            d["signals"] = sig
            for s in sig:
                print(f"{a.tag}: DIVERGENCE at design {s['at'] + 1} (t{trial}) {s['lane']} {s['objective']}: "
                      f"{', '.join(s['why'])}; ratio {s['ratio']['geomean']:.3f} over the last {s['ratio']['last']} "
                      f"(p {s['ratio']['p']:.2g}); refit: {s.get('refit')}", flush=True)
        fresh.write(json.dumps(d, default=float) + "\n")
        fresh.flush()
        rep = tr.report()
        rep.update(tag=a.tag, n=a.n, pitch=a.pitch, cell_pitch=a.cell_pitch,
                   corrections={f"{l}:{k}": list(v) for (l, k), v in tr.corr.items()})
        rep_path.write_text(json.dumps(rep, indent=1, default=float))
    fresh.close()
    return 0


# ----------------------------------------------------------------------------- report and planted divergence
def load_log(path):
    return [d for d in (json.loads(x) for x in open(path)) if d.get("precise")]


def track(designs, refit=True, fit=None):
    from haslam.stage import reference as RF
    if fit is None:
        from search import _fit as fit
    tr = RF.Tracker(fit=fit)
    first = {}
    for d in designs:
        for s in tr.add(d, refit=refit):
            first.setdefault((s["lane"], s["objective"]), s)
    return tr, first


def _fmt(x, f="{:.3f}"):
    return "-" if x is None else f.format(x)


def report(a):
    from haslam.stage import reference as RF
    out = Path(a.out_dir)
    lines = []
    pooled = {}
    cost = []
    for lp in sorted(out.glob("*.reference.jsonl")):
        tag = lp.name[:-len(".reference.jsonl")]
        ds = load_log(lp)
        if not ds:
            continue
        tr, first = track(ds, refit=False)
        rep = tr.report()
        cls = {}
        for d in ds:
            cls[d["cls"]] = cls.get(d["cls"], 0) + 1
        sec = [d["seconds"] for d in ds]
        cost.append((tag, len(ds), sum(sec), sum((d.get("board") or {}).get("seconds") or 0 for d in ds), cls))
        lines.append(f"\n### {tag}: {len(ds)} designs ({', '.join(f'{k} {v}' for k, v in sorted(cls.items()))})\n")
        lines.append("| lane | objective | n | fast/precise | z | p | concordance | pairs | noise allows | p | signal |")
        lines.append("|---|---|---|---|---|---|---|---|---|---|---|")
        for ln in RF.LANES:
            for k, st in rep["lanes"][ln].items():
                if st is None:
                    continue
                c = st.get("concordance") or {}
                s = first.get((ln, k))
                lines.append(f"| {ln} | {k} | {st['n']} | {st['ratio']['geomean']:.3f} | {st['ratio']['z']:+.1f} | "
                             f"{st['ratio']['p']:.2g} | {_fmt(c.get('value'))} | {c.get('pairs', '-')} | "
                             f"{_fmt(c.get('expected'))} | {_fmt(c.get('p'), '{:.2g}')} | "
                             f"{'-' if s is None else '+'.join(s['why']) + ' at design ' + str(s['at'] + 1)} |")
                pooled.setdefault((ln, k), []).append((st, s))
        nz = rep["noise"]
        lines.append("\nnoise (relative sd of one judge call; prior pooled with this cell's shifts): " +
                     ", ".join(f"{k} {100 * v['rel_sd']:.1f} % ({v['dof']} dof)" for k, v in nz.items()))
    head = ["# Reference lane: fast against precise\n", "## Over all cells\n",
            "| lane | objective | cells | designs | fast/precise (geomean of cells) | range over cells | concordance "
            "(pair-weighted) | noise allows | cells with a signal |", "|---|---|---|---|---|---|---|---|---|"]
    for (ln, k), xs in pooled.items():
        g = [x[0]["ratio"]["geomean"] for x in xs]
        cs = [x[0]["concordance"] for x in xs if x[0].get("concordance")]
        np_ = sum(c["pairs"] for c in cs)
        head.append(f"| {ln} | {k} | {len(xs)} | {sum(x[0]['n'] for x in xs)} | "
                    f"{math.exp(sum(math.log(v) for v in g) / len(g)):.3f} | {min(g):.3f}-{max(g):.3f} | "
                    f"{_fmt(sum(c['value'] * c['pairs'] for c in cs) / np_ if np_ else None)} ({np_} pairs) | "
                    f"{_fmt(sum(c['expected'] * c['pairs'] for c in cs) / np_ if np_ else None)} | "
                    f"{sum(1 for x in xs if x[1])} |")
    head.append("\n## Cost\n\n| cell | designs | lane seconds | of which boards (restage, DRC) | s per design |\n|---|---|---|---|---|")
    for tag, n, s, b, _c in cost:
        head.append(f"| {tag} | {n} | {s:.0f} | {b:.0f} | {s / n:.0f} |")
    text = "\n".join(head + ["\n## Per cell"] + lines) + "\n"
    if a.md:
        Path(a.md).write_text(text)
    print(text)
    return 0


def _where(spec):
    import re
    m = re.fullmatch(r"(\w+)(<=|>=|==|<|>)([-\d.]+)", spec)
    if not m:
        raise SystemExit(f"--where {spec!r}: KNOB<=VALUE (also >=, ==, <, >)")
    k, op, v = m.group(1), m.group(2), float(m.group(3))
    f = {"<=": lambda x: x <= v, ">=": lambda x: x >= v, "==": lambda x: x == v, "<": lambda x: x < v,
         ">": lambda x: x > v}[op]
    return lambda d: (d.get("knobs") or {}).get(k) is not None and f(float(d["knobs"][k]))


def plant_one(ds, lane_, objective, factor, has, start=0):
    """One planted replay of a lane log: (designs until the signal counted from the first planted one or None, the
    signal, agreement dict(before, planted, refit in sample, refit leaving one out))."""
    import copy
    from haslam.stage import reference as RF
    from search import _fit
    planted, idx = [], []
    for i, d in enumerate(ds):
        d = copy.deepcopy(d)
        d.pop("signals", None)
        if i >= start and has(d) and objective in (d["fast"].get(lane_) or {}):
            d["fast"][lane_][objective] *= factor
            idx.append(i)
        planted.append(d)
    tr, first = track(planted, refit=True)
    s = first.get((lane_, objective))
    delay = None if s is None or not idx else sum(1 for i in idx if i <= s["at"])
    after = None if s is None or not idx else s["at"] - idx[0] + 1

    def conc(designs, corr=None):
        xs = [(d["fast"][lane_][objective], d["precise"]["mean"][objective]) for d in designs
              if objective in (d["fast"].get(lane_) or {}) and objective in d["precise"]["mean"]]
        if corr is not None:
            xs = [(c, y) for c, (_x, y) in zip(corr, xs)]
        c, n = RF.concordance([x for x, _ in xs], [y for _, y in xs])
        return c, n, (math.exp(sum(math.log(x / y) for x, y in xs) / len(xs)) if xs else None), xs

    c0, n0, g0, _ = conc(ds)
    c1, n1, g1, xs = conc(planted)
    ab = _fit(xs)
    res = dict(before=dict(concordance=c0, pairs=n0, ratio=g0), planted=dict(concordance=c1, pairs=n1, ratio=g1))
    if ab is not None:
        ins = [math.exp(ab[0] + ab[1] * math.log(x)) for x, _ in xs]
        loo = []
        for i in range(len(xs)):
            f = _fit(xs[:i] + xs[i + 1:])
            loo.append(math.exp(f[0] + f[1] * math.log(xs[i][0])) if f else xs[i][0])
        for name, corr in (("refit", ins), ("refit_loo", loo)):
            c, n = RF.concordance(corr, [y for _, y in xs])
            res[name] = dict(concordance=c, pairs=n,
                             ratio=math.exp(sum(math.log(x / y) for x, (_q, y) in zip(corr, xs)) / len(xs)),
                             resid_sd=math.sqrt(sum(math.log(x / y) ** 2 for x, (_q, y) in zip(corr, xs)) / len(xs)))
        # the planted property known to the fit: a second coarse input (space_mapping.SpaceMap's ridge fit, slope
        # prior 1 on the fast value and 0 on the property)
        import numpy as np
        from space_mapping import SpaceMap
        flags = [float(has(d)) for d in planted if objective in (d["fast"].get(lane_) or {})
                 and objective in d["precise"]["mean"]]
        if 0 < sum(flags) < len(flags):
            C = np.array([[math.log(x), f] for (x, _), f in zip(xs, flags)])
            y = [math.log(v) for _, v in xs]
            loo2 = []
            for i in range(len(xs)):
                sm = SpaceMap(C, np.zeros((len(xs), 1)), prior=(1.0, 0.0))
                for j in range(len(xs)):
                    if j != i:
                        sm.judged[j] = y[j]
                sm.fit()
                loo2.append(math.exp(float(sm.predict()[i])))
            c, n = RF.concordance(loo2, [v for _, v in xs])
            res["refit_property_loo"] = dict(concordance=c, pairs=n, ratio=math.exp(
                sum(math.log(x / v) for x, (_q, v) in zip(loo2, xs)) / len(xs)), resid_sd=math.sqrt(
                sum(math.log(x / v) ** 2 for x, (_q, v) in zip(loo2, xs)) / len(xs)))
    return dict(planted_designs=len(idx), designs=len(ds), flagged_after_planted=delay, flagged_after_designs=after,
                signal=None if s is None else dict(why=s["why"], at=s["at"] + 1, ratio=s["ratio"],
                                                   concordance=s["concordance"], refit=s.get("refit")), agreement=res)


def plant(a):
    out = Path(a.out_dir)
    has = _where(a.where)
    factors = [float(x) for x in a.factor.split(",")]
    rows, text = [], [f"# Planted divergence: {a.lane} {a.objective} x factor where {a.where}\n",
                      "| cell | factor | designs | planted | flagged after (planted designs) | (designs) | by | "
                      "concordance before | planted | refit a,b (LOO) | refit with the property (LOO) |",
                      "|---|---|---|---|---|---|---|---|---|---|---|"]
    for lp in sorted(out.glob("*.reference.jsonl")):
        tag = lp.name[:-len(".reference.jsonl")]
        ds = load_log(lp)
        if len(ds) < 3:
            continue
        for f in factors:
            r = plant_one(ds, a.lane, a.objective, f, has, a.start)
            r.update(tag=tag, factor=f)
            rows.append(r)
            g = r["agreement"]
            c = lambda k: _fmt((g.get(k) or {}).get("concordance"))     # noqa: E731
            text.append(f"| {tag[:44]} | {f:g} | {r['designs']} | {r['planted_designs']} | "
                        f"{r['flagged_after_planted'] or 'not flagged'} | {r['flagged_after_designs'] or '-'} | "
                        f"{'+'.join(r['signal']['why']) if r['signal'] else '-'} | {c('before')} | {c('planted')} | "
                        f"{c('refit_loo')} | {c('refit_property_loo')} |")
    # a cell the lane flags on this objective with nothing planted (factor 1) has a divergence of its own: it is
    # counted apart, the detection figures are over the cells quiet without a plant
    own = {r["tag"] for r in rows if r["factor"] == 1 and r["signal"]}
    text.append(f"\n## By factor ({len(own)} cells flag this objective with nothing planted; left out below)\n\n"
                "| factor | quiet cells with a planted design | flagged | planted designs to the flag: median (range) | "
                "concordance before | planted | refit a,b (LOO) | refit with the property (LOO) |\n|---|---|---|---|---|---|---|---|")
    for f in factors:
        rs = [r for r in rows if r["factor"] == f and r["planted_designs"] and r["tag"] not in own]
        fl = sorted(r["flagged_after_planted"] for r in rs if r["flagged_after_planted"])

        def mean(k):
            v = [(r["agreement"].get(k) or {}).get("concordance") for r in rs]
            v = [x for x in v if x is not None]
            return _fmt(sum(v) / len(v) if v else None)
        med = (fl[(len(fl) - 1) // 2] + fl[len(fl) // 2]) / 2 if fl else None
        text.append(f"| {f:g} | {len(rs)} | {len(fl)} | {'-' if med is None else f'{med:g} ({fl[0]}-{fl[-1]})'} | "
                    f"{mean('before')} | {mean('planted')} | {mean('refit_loo')} | {mean('refit_property_loo')} |")
    s = "\n".join(text) + "\n"
    if a.md:
        Path(a.md).write_text(s)
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1, default=float))
    print(s)
    return 0


def standin(a):
    """Lane logs with the search's own judge call standing in for the precise evaluation (no new evaluation): every
    judged trial of each stored search in log order, its quote through the fits of the rounds before its own (so no
    design is in its own fit). Only the quote lane can be read from these: OUT_DIR/<tag>.reference.jsonl with
    reference "single judge call" and n = 1."""
    from haslam.stage import reference as RF
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    n = a.batch * a.oversample
    for tp in sorted(Path(a.search_dir).glob("*.trials.jsonl")):
        rows = load_trials(tp)
        with open(out / (tp.name[:-len(".trials.jsonl")] + ".reference.jsonl"), "w") as fh:
            for i, r in enumerate(rows):
                if r.get("fidelity") != "full" or r.get("cost_W") is None or r.get("drc_excess", 1) != 0:
                    continue
                before = rows[:(i // n) * n]
                fits = quote_fits(before)
                fast, sd_fast, dof_fast = fast_of(dict(r, fidelity="quote"), fits)
                if not fast:
                    continue
                v = RF.judged_vector(r)
                fh.write(json.dumps(dict(trial=r["trial"], knobs=r.get("knobs"), cls="judged", fast=fast,
                                         sd_fast=sd_fast, dof_fast=dof_fast, quote_fit=fits, seconds=0.0,
                                         visible_trials=len(before), reference="single judge call",
                                         precise=dict(mean=v, sd={}, se={}, n=1)), default=float) + "\n")
    return 0


def precise_one(a):
    """One board judged precisely (and once as the search judges it, unshifted, for the cost and the comparison)."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.intent.facts import facts_of
    from haslam.stage import alone as AL
    from haslam.stage import reference as RF
    from p2_stage import drc_counts, set_project
    board_id = Path(a.board).name.split(".cell_")[0]
    set_project(board_id)
    b = load(a.board)
    cell = next(s for s in build(b, facts=False)["structures"] if s.get("kind") == "commutation_cell")
    facts, _ports = AL.port_facts(b, cell, facts_of(json.loads(Path(a.facts).read_text())))
    work = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp()) / "precise"
    work.mkdir(parents=True, exist_ok=True)
    src = work / "cand.kicad_pcb"
    shutil.copy2(a.board, src)
    drc_counts(src, work / "cand.drc.json")
    import resource
    res = RF.precise(str(src), facts, cell["id"], work / "p", a.n, pitch=a.pitch, cell_pitch=a.cell_pitch,
                     drc=str(work / "cand.drc.json"), project_files=project_files(board_id),
                     log=lambda m: print(m, flush=True))
    res.update(board=a.board, peak_rss_GB=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6, 2))
    with open(a.out, "a") as fh:
        fh.write(json.dumps(res, default=float) + "\n")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("follow", "replay"):
        s = sp.add_parser(name)
        s.add_argument("search_dir")
        s.add_argument("tag")
        s.add_argument("out_dir")
        s.add_argument("--n", type=int, default=6, help="mesh positions per precise evaluation")
        s.add_argument("--pitch", type=float, default=0.25, help="the evaluator's board pitch (mm) of the precise lane")
        s.add_argument("--cell-pitch", type=float, default=None, help="its window pitch (default the evaluator's)")
        s.add_argument("--max-designs", type=int, default=0, help="stop after this many designs (0: until none is left)")
        s.add_argument("--batch", type=int, default=2, help="replay: the stored search's --batch (its clock)")
        s.add_argument("--oversample", type=int, default=3, help="replay: the stored search's --oversample")
        s.add_argument("--poll-s", type=float, default=30.0, help="follow: seconds between looks when nothing is new")
    s = sp.add_parser("standin")
    s.add_argument("search_dir")
    s.add_argument("out_dir")
    s.add_argument("--batch", type=int, default=2)
    s.add_argument("--oversample", type=int, default=3)
    s = sp.add_parser("report")
    s.add_argument("out_dir")
    s.add_argument("--md", default="")
    s = sp.add_parser("plant")
    s.add_argument("out_dir")
    s.add_argument("--lane", default="judge", choices=("judge", "quote"))
    s.add_argument("--objective", default="L_loop")
    s.add_argument("--factor", default="1,1.1,1.2,1.5,2")
    s.add_argument("--where", required=True, help="the property of the planted designs: KNOB<=VALUE")
    s.add_argument("--start", type=int, default=0, help="plant from this design of the lane on")
    s.add_argument("--md", default="")
    s.add_argument("--json", default="")
    s = sp.add_parser("precise")
    s.add_argument("out")
    s.add_argument("board")
    s.add_argument("facts")
    s.add_argument("--n", type=int, default=6)
    s.add_argument("--pitch", type=float, default=0.25)
    s.add_argument("--cell-pitch", type=float, default=None)
    a = ap.parse_args(argv)
    if a.cmd in ("follow", "replay"):
        return lane(a, live=a.cmd == "follow")
    return dict(report=report, plant=plant, precise=precise_one, standin=standin)[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
