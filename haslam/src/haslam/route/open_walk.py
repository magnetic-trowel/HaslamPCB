# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Close the last few open connections of a routed board by a walk over boards that may be worse on the way.

The last mile (lastmile.close) keeps a rip-up only when it lowers the number of missing connections, so a hole that can only
be moved, not filled, ends it. Here the hole may wander, as in repair-based multi-agent path finding (MAPF-LNS2, which
replaces a set of plans whenever the conflicts do not increase): one step joins one missing connection through the cheapest
copper of other nets, takes out what the new copper breaks a rule against, and joins the displaced nets around everything
if they still fit; those that do not are the new missing connections. A step is kept when the board has at most SLACK more
missing connections than the best one seen. A net's copper gets dearer each time it is ripped (lastmile's history price, without
its cap), so the walk does not circle. After PATIENCE steps without a new best it starts again from the best board.

The copper is legal at every step (each piece is checked exactly); only connections are missing. KiCad's DRC judges the board of
every new best, and OUTPUT is the last one it finds with fewer opens and no more errors of any type.

    run(input_board, board, output, time_s, seed=0) -> report
"""
from __future__ import annotations

import random
import shutil
import tempfile
import time
from pathlib import Path

from shapely.geometry import box

from haslam import budget
from haslam.budget import now as clock_now

from . import critical_write as W
from . import lastmile as LM

SLACK = 1               # missing connections a kept step may be above the best board's
PATIENCE = 40           # steps without a new best before the walk restarts from the best board
MARGINS = (1.0, 3.0, 8.0, LM.WIDE)      # mm: windows a join may rip in, smallest first


def _log(msg):
    print(f"[haslam.walk {time.strftime('%H:%M:%S')}] {msg}", flush=True)


class Walk:
    """The board in memory: what is missing per net, and steps that can be undone."""

    def __init__(self, board, info, plan, fills, sev, nets, fixed=(), seed=0):
        from haslam.board.kicad_file import load
        from .critical_space import Space
        self.sp = Space(load(board), info, plan=plan, sev=sev)
        self.gr = LM._SoftRouter(self.sp)
        self.fp = LM._fill_polys(fills)
        self.fixed = set(fixed)
        self.rng = random.Random(seed)
        self.hist = {}
        self.joins = 0
        known = sorted({it.net for it in self.sp.pads if it.net and it.kind == "pad"})
        self.open = {}
        for n in LM.board_nets(nets, known):
            LM.prune(self.sp, self.fp, n, self.fixed)
            self._count(n)
        self.dead = set()       # nets with a part no path leaves even with every movable track gone

    def _count(self, net):
        v = LM._open_count(self.sp, self.fp, net)
        if v:
            self.open[net] = v
        else:
            self.open.pop(net, None)
        return v

    @property
    def total(self):
        return sum(self.open.values())

    # ---- copper as a set, so any earlier board can come back
    def snapshot(self):
        return dict(items=[it for it in self.sp.existing + self.sp.routed if it.kind in ("track", "via")], open=dict(self.open))

    def restore(self, snap):
        want = {id(it) for it in snap["items"]}
        now = [it for it in self.sp.existing + self.sp.routed if it.kind in ("track", "via")]
        have = {id(it) for it in now}
        self.sp.remove([it for it in now if id(it) not in want])
        LM._restore(self.sp, [it for it in snap["items"] if id(it) not in have])
        self.open = dict(snap["open"])

    # ---- joins
    def _parts(self, net):
        return [p for p in LM.parts(self.sp, self.fp, net) if LM._relevant(p)]

    def _own(self, new):
        self.joins += 1
        for it in new:
            it.owner = ("lastmile", self.joins)

    def free(self, net):
        """Join `net`'s parts around everything; the number still missing."""
        widths = LM.widths_of(self.sp, net)
        stuck = set()
        while True:
            ps = self._parts(net)
            cand = [p for p in ps[1:] if not stuck & {id(n.item) for n in p}]
            if not cand:
                return self._count(net)
            src = LM._anchors(cand[-1], max(widths) / 2 + 0.02)
            got = LM._join(self.gr, self.sp, net, src, [p for p in ps if p is not cand[-1]], widths, self.fixed, rip=False) \
                if src else None
            if got is None:
                stuck |= {id(n.item) for n in cand[-1]}
            else:
                self._own(got[1])

    def through(self, net):
        """Join one part of `net` through other nets' copper. The nets displaced, or None when no path exists."""
        sp, gr = self.sp, self.gr
        widths = LM.widths_of(sp, net)
        ps = self._parts(net)
        if len(ps) < 2:
            return []
        small = self.rng.choice(ps[1:])
        rest = [p for p in ps if p is not small]
        src = LM._anchors(small, max(widths) / 2 + 0.02)
        if not src:
            return None
        for m in MARGINS:
            win = LM._window(src, rest, m)
            cand = list({id(it): it for l in sp.cu for it in sp.query(l, win.bounds)
                         if it.kind in ("track", "via") and it.net != net and it.uuid not in self.fixed
                         and (LM._own(it) or it.owner == "existing" and not it.locked) and it.geom.intersects(win)}.values())
            sp.remove(cand)
            gr.soft = [(it, LM.RIP_COST * (1.0 + LM.HIST_WEIGHT * self.hist.get(it.net, 0))) for it in cand]
            try:
                got = LM._try(gr, sp, net, src, rest, win, widths)
            finally:
                gr.soft = []
            if got is None:
                LM._restore(sp, cand)
                continue
            new = got[1]
            self._own(new)
            gone = [it for it in cand if LM._conflicts(sp, it, set(new))]
            ids = {id(it) for it in gone}
            LM._restore(sp, [it for it in cand if id(it) not in ids])
            return sorted({it.net for it in gone})
        return None

    def step(self, net):
        """One step from an open `net`. True when a path was found (kept or not is the caller's)."""
        hit = self.through(net)
        if hit is None:
            return False
        for n in hit:
            self.hist[n] = self.hist.get(n, 0) + 1
            LM.prune(self.sp, self.fp, n, self.fixed)
        self._count(net)
        self.rng.shuffle(hit)
        for n in hit:
            self.free(n)
        return True

    def write(self, src, dst, before):
        """`src` (whose items are `before`) with this walk's copper."""
        now = {id(it) for it in self.sp.existing}
        gone = [it.uuid for it in before if id(it) not in now]
        for it in self.sp.routed:
            it.uuid = it.uuid or W.new_uuid()
        LM._write(self.sp, src, dst, remove=gone, locked=False)


def search(w, deadline, log=_log, slack=SLACK, patience=PATIENCE):
    """Walk until nothing is open that a path could close, or `deadline` (clock_now()). Leaves `w` at the best board and
    returns a report."""
    best, start = w.snapshot(), w.total
    n_best, since, steps, kept = w.total, 0, 0, 0
    turn = {}
    for n in list(w.open):          # what fits as it is
        w.free(n)
    trace = []
    while clock_now() < deadline:
        if w.total < n_best:
            best, n_best, since = w.snapshot(), w.total, 0
            trace.append((steps, n_best, round(time.process_time(), 1)))
            log(f"walk: {n_best} open after {steps} steps")
        live = [n for n in w.open if n not in w.dead]
        if not live:
            if since == 0 or not [n for n in best["open"] if n not in w.dead]:
                break
            w.restore(best)
            continue
        if since >= patience:
            w.restore(best)
            since = 0
            live = [n for n in w.open if n not in w.dead]
            if not live:
                break
        net = min(live, key=lambda n: (turn.get(n, -1), n))     # the open net longest without a turn
        steps += 1
        since += 1
        turn[net] = steps
        snap = w.snapshot()
        if not w.step(net):
            w.dead.add(net)
        elif w.total > n_best + slack:
            w.restore(snap)
        else:
            kept += 1
    w.restore(best)
    return dict(start=start, end=n_best, steps=steps, kept=kept, dead=sorted(w.dead), trace=trace)


def run(input_path, board, output, time_s, seed=0, workdir=None, log=_log, slack=SLACK, patience=PATIENCE):
    """The walk on `board`, each new best judged by KiCad's DRC with INPUT's rules; rounds go on from the board KiCad
    kept while they gain and time is left. Returns a report."""
    from haslam.board import pcbnew_io
    from . import constraints as CN
    from . import drc as D
    from .bridge import severities
    t0 = clock_now()
    own = workdir is None
    wd = Path(tempfile.mkdtemp(prefix="haslam-walk-", dir=Path(output).resolve().parent)) if own else Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    rep = dict(board=str(board), rounds=[])
    try:
        with budget.span("open_walk"):
            cur = Path(D.stage_board(board, input_path, wd / "b0"))
            sev = severities(cur)
            info = pcbnew_io.export_dsn(cur, wd / "board.dsn")
            plan = CN.plan(info, cur, dict(severities=sev))
            drc = D.run(cur, cur.with_name("drc.json"), timeout=max(D.need_s(cur), 900))
            s0 = rep["start"] = D.summary(drc)
            deadline = t0 + time_s
            k = 0
            while s0["unconnected"] and clock_now() < deadline:
                k += 1
                w = Walk(cur, info, plan, pcbnew_io.zone_fills(cur)["zones"], sev, LM.open_nets(drc), seed=seed * 1000 + k)
                before = list(w.sp.existing)
                r = search(w, deadline, log, slack, patience)
                rep["rounds"].append(r)
                if r["end"] >= r["start"]:
                    break
                cand = Path(D.stage_board(cur, input_path, wd / f"b{k}"))
                w.write(cur, cand, before)
                drc1 = D.run(cand, cand.with_name("drc.json"), timeout=max(D.need_s(cand), 900))
                s1 = D.summary(drc1)
                r["drc"] = s1
                worse = [t for t, n in (s1.get("by_type") or {}).items() if n > (s0.get("by_type") or {}).get(t, 0)]
                r["kept"] = s1["unconnected"] < s0["unconnected"] and not worse
                log(f"walk round {k}: {s0['unconnected']} -> {s1['unconnected']} unconnected, errors {s1['by_type']}: "
                    f"{'kept' if r['kept'] else 'not kept'}")
                if not r["kept"]:
                    break
                cur, drc, s0 = cand, drc1, s1
            shutil.copy2(cur, output)
            rep["final"] = s0
            rep["seconds"] = round(clock_now() - t0, 1)
        return rep
    finally:
        if own:
            shutil.rmtree(wd, ignore_errors=True)
