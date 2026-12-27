# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-route repair of the module links whose copper fell furthest short of their placement.

The general router joins a capacitor to its pin or a converter cell's parts by whatever path was free when their turn
came. On a routed board this pass takes one link at a time, worst first, and gives it the path its physics wants:

1. gap: a module's routed utilization (critical_recheck.board_physics) less what its placement allows (the place terms
   at the same poses). Decoupling links first, then commutation cells, each by gap.
2. lay: the critical router (critical_modules.route_module) lays the link in the board's space with every unlocked track
   and via of other nets taken out, so the path is the link's own best; then all copper goes back but the pieces the new
   copper breaks a rule against. TIERS: the best path outright, then one that pays for each piece it crosses.
3. reroute: the last mile (lastmile.close) joins the displaced nets again with the link fixed.
4. judge (`better`): KiCad's DRC with refilled zones finds no more opens and no more errors of any type, no module that was
   closed is open, and the routed physics summed over the modules closed on both boards is lower. Else the board stays.

It runs on a finished board, so the first route never meets this copper: the module stage's locked copper cost
completion there (docs/research/dead-ends-2611d.md sections 1 and 2). It moves no part and starts no router, unlike the
joint loop's windows (dead-ends-2611.md section 13).

    run(input_board, board, output, time_s=None) -> report      # OUTPUT is BOARD or a board judged better
"""
from __future__ import annotations

import math
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

from haslam import budget
from haslam.budget import now as clock_now
from haslam.joint.scorecard import U_CAP

from . import critical_write as W

KINDS = ("decap", "cell")            # links repaired, in this order
TIERS = (0.0, None)                  # what crossing another net's copper costs per cell: nothing, then the last mile's price
PHYS_TOL = 0.005                     # share of the physics sum a repair must gain (scorecard.accept's float-noise bound)
MAX_JOINS = 24                       # joins for the nets one link displaces (lastmile.TXN_JOINS)


# What the pass needs as a stage budget of its own, a row of finish.NEED's form (coef, feature, exponent, q): seconds =
# coef * pads ** exponent, q the 95th percentile of measured / fit. Fitted 2026-12-24 on 42 finished boards (36-532 pads),
# measured = the larger of counted and wall seconds. The pass ends by itself when each link has had its turn.
NEED = (0.1425, "pads", 1.103, 3.19)


def need(board_path):
    """Seconds of budget run() needs on `board_path` to give each link its turn (NEED)."""
    from .finish import size_of
    coef, feature, exp_, q = NEED
    return coef * max(1.0, float(size_of(board_path)[feature])) ** exp_ * q


def _log(msg):
    print(f"[haslam.link {time.strftime('%H:%M:%S')}] {msg}", flush=True)


# ----------------------------------------------------------------------------- what a board is judged by
@dataclass
class State:
    """One board on disk and what KiCad and the routed physics say about it."""
    board: Path
    drc: dict = None                 # KiCad's report
    summary: dict = None             # drc.summary
    phys: dict = None                # board_physics
    fills: dict = None               # pcbnew_io.zone_fills
    fixed: set = field(default_factory=set)      # uuids of the links already repaired


def closed(phys):
    """{module id: u} of the modules whose copper is complete (no open hop, a value)."""
    return {k: v["u"] for k, v in phys.items() if not k.startswith("_") and isinstance(v, dict)
            and v.get("u") is not None and not v.get("open_hops")}


def physics_sum(phys, ids):
    u = closed(phys)
    return sum(min(U_CAP, max(0.0, u[i])) for i in ids)


def better(old, new, phys_tol=PHYS_TOL):
    """(keep, why) of State `new` against `old` (module docstring, step 4)."""
    a, b = old.summary, new.summary
    if b["unconnected"] > a["unconnected"]:
        return False, f"opens {a['unconnected']} -> {b['unconnected']}"
    worse = [t for t, n in (b.get("by_type") or {}).items() if n > (a.get("by_type") or {}).get(t, 0)]
    if worse:
        return False, f"errors {', '.join(sorted(worse))}"
    ok, why, p0, p1 = physics_better(old.phys, new.phys, phys_tol)
    return ok, why


def physics_better(a, b, phys_tol=PHYS_TOL):
    ca, cb = closed(a), closed(b)
    lost = sorted(set(ca) - set(cb))
    both = sorted(set(ca) & set(cb))
    p0, p1 = physics_sum(a, both), physics_sum(b, both)
    if lost:
        return False, f"module opened: {lost[0]}", p0, p1
    if p1 < p0 - phys_tol * max(1.0, p0):
        return True, f"physics {p0:.3f} -> {p1:.3f}", p0, p1
    return False, f"physics no better ({p0:.3f} -> {p1:.3f})", p0, p1


# ----------------------------------------------------------------------------- links
@dataclass
class Link:
    module: str                      # the module's id in board_physics
    kind: str
    spec: dict                       # the critical router's module spec, for this link alone
    parts: list
    gap: float                       # routed u less the placement's u
    value: float | None = None       # routed value (nH) of this link

    @property
    def id(self):
        c = (self.spec.get("caps") or [""])[0] if self.kind == "decap" else ""
        return f"{self.module}|{(self.spec.get('power_pins') or [''])[0]}:{c[:8]}" if c else self.module


def placed_u(terms, board):
    """{module id: u} the placement allows: the place terms' utilization at the board's poses, a decap module's at its worst
    pin cluster (as critical_modules.decap_spend prices the routed one)."""
    poses = {f.uuid: (f.x, f.y, f.rot, f.side) for f in board.footprints if f.uuid}
    out = {}
    for r in terms.breakdown(poses):
        k = r["id"].split("#")[0]
        out[k] = max(out.get(k, 0.0), r["util"])
    return out


def _setting(rb, row, pairs):
    """Of a decap module's (pin, cap, loop) pairs, those of the pin cluster that sets its value (critical_modules.decap_spend
    prices a module at its worst cluster: no other link can lower it)."""
    rows = row.get("clusters") or []
    if not rows:
        return pairs
    worst = max(rows, key=lambda c: c["u"])
    ref = worst["id"].rsplit("#", 1)[-1] if "#" in worst["id"] else ""
    own = [p for p in pairs if rb.fp[p[1]].ref == ref]
    return own or [p for p in pairs if str(p[0]) in worst["pins"]] or pairs


def links(board, brief, terms, phys, fills, kinds=KINDS):
    """The board's links worst first: [Link], by kind in the order of `kinds`, then by the module's gap, then a module's own
    capacitors by their routed loop. A module whose whole gap is less than a repair must gain is left out."""
    from .critical_modules import modules_from_brief
    from .critical_recheck import RoutedBoard, decap_pairs
    from .lastmile import _fill_polys
    rb = RoutedBoard(board, fills=_fill_polys(fills), brief=brief)
    at = placed_u(terms, board)
    mods = {m.id: m for m in modules_from_brief(brief, kinds)}
    near = {st.id: st for st in getattr(terms, "structs", None) or () if (st.info or {}).get("nearest")}
    least = PHYS_TOL * max(1.0, physics_sum(phys, closed(phys)))
    out = []
    for mid, r in phys.items():
        if mid.startswith("_") or not isinstance(r, dict) or r.get("kind") not in kinds or r.get("u") is None or mid not in at:
            continue
        gap = min(U_CAP, r["u"]) - at[mid]
        if gap <= least:
            continue
        if mid in near:
            got = _nearest_link(rb, near[mid])
            if got is not None:
                out.append(Link(mid, "decap", got[0], got[1], gap, r["value"]))
        elif r["kind"] == "decap" and mid in mods:
            s = mods[mid].spec
            pairs, _ = decap_pairs(rb, s)
            for pin, cap, v in _setting(rb, r, pairs):
                spec = dict(s, caps=[cap], hf_caps=[cap], caps_p={}, power_pins=[pin], pin_caps={pin: [cap]})
                out.append(Link(mid, "decap", spec, [s.get("ic"), cap], gap, v))
        elif mid in mods:
            out.append(Link(mid, r["kind"], dict(mods[mid].spec), list(mods[mid].parts), gap, r["value"]))
    order = {k: i for i, k in enumerate(kinds)}
    return sorted(out, key=lambda ln: (order[ln.kind], -ln.gap, -(ln.value or 0.0), ln.id))


def _nearest_link(rb, st):
    """(spec, parts) of a nearest-load capacitor (critical_recheck.nearest_value picks its load the same way)."""
    info = st.info or {}
    cap = info.get("cap")
    tr = rb.terminal(cap, [(info.get("cap_pads") or [None])[0]]) if cap in rb.fp else None
    if tr is None:
        return None
    best = None
    for ld in info.get("loads") or []:
        for p in ld["pins"]:
            tp = rb.terminal(ld["ic"], [p])
            if tp is not None:
                d = math.dist((tp["x"], tp["y"]), (tr["x"], tr["y"]))
                if best is None or d < best[0]:
                    best = (d, ld, str(p))
    if best is None:
        return None
    _, ld, pin = best
    spec = dict(kind="decap", id=st.id, ic=ld["ic"], rail=info.get("rail"), ground=ld.get("ground"),
                ground_pins=ld.get("ground_pins") or [], power_pins=[pin], caps=[cap], hf_caps=[cap], pin_caps={pin: [cap]})
    return spec, [ld["ic"], cap]


# ----------------------------------------------------------------------------- one link
def lay(sess, link, price, fixed=()):
    """Lay `link` in the session's space (step 2). Returns (new items, ripped items, Module) and leaves the space as it was;
    None when the critical router finds no path or the link would displace more than the last mile's MAX_RIP pieces."""
    from . import lastmile as LM
    from .critical_modules import Module, route_module
    sp, gr = sess.space, sess.router
    if link.kind == "decap":
        own = {link.spec.get("rail"), link.spec.get("ground")}
    else:
        own = {t.net for t in (sess.ctx.term(m) for m in link.spec.get("loop") or []) if t is not None}
    cand = [it for it in sp.existing if it.kind in ("track", "via") and it.net not in own and not it.locked
            and it.uuid not in fixed]
    sp.remove(cand)
    gr.soft = [(it, LM.RIP_COST if price is None else price) for it in cand] if price != 0.0 else []
    m = Module(id=link.module, kind=link.kind, spec=dict(link.spec), parts=list(link.parts))
    new = []
    try:
        route_module(sess.ctx, m)
        new = list(sp.routed)
        ripped = [it for it in cand if LM._conflicts(sp, it, set(new))] if new else []
    finally:
        gr.soft = []
        sp.remove(list(sp.routed))
        LM._restore(sp, cand)
    if m.status not in ("routed", "partial") or not new or len(ripped) > LM.MAX_RIP:
        return None
    for it in new:
        it.uuid = it.uuid or W.new_uuid()
    return new, ripped, m


def _write(src, dst, new, ripped):
    tr = [(it.net, next(iter(it.layers)), it.width, tuple(it.geom.coords[0]), tuple(it.geom.coords[-1]), it.uuid, False)
          for it in new if it.kind == "track"]
    vi = [(it.net, it.geom.x, it.geom.y, it.width, it.drill, it.uuid, False) for it in new if it.kind == "via"]
    W.edit(src, dst, remove=[it.uuid for it in ripped])
    W.append_items(dst, dst, tracks=tr, vias=vi)


class Repairer:
    """What every link of one board shares: the rules, the circuit, the terms and the board kept so far."""

    def __init__(self, input_path, board, wd, log=_log, brief=None, terms=None):
        from haslam.board import pcbnew_io
        from haslam.board.kicad_file import load
        from haslam.circuit.brief import build
        from . import constraints as CN
        from .bridge import severities
        from .critical_modules import place_terms
        self.input, self.wd, self.log = Path(input_path).resolve(), Path(wd), log
        self.n = 0
        start = self._stage(board)
        b = load(start)
        self.brief = brief if brief is not None else build(b)
        self.terms = terms if terms is not None else place_terms(b, self.brief, log=log)
        self.info = pcbnew_io.export_dsn(start, self.wd / "board.dsn")
        self.sev = severities(start)
        self.plan = CN.plan(self.info, start, dict(severities=self.sev))
        self.state = self.judge(start)
        self._sess = None

    def _stage(self, board):
        from . import drc as D
        self.n += 1
        return Path(D.stage_board(board, self.input, self.wd / f"b{self.n:03d}"))

    def judge(self, board, fixed=()):
        """The State of a staged board: KiCad's DRC, its fills and the routed physics."""
        from haslam.board import pcbnew_io
        from . import drc as D
        from .critical_recheck import board_physics
        from .lastmile import _fill_polys
        rep = D.run(board, Path(board).with_name("drc.json"), timeout=max(D.need_s(board), 900))
        fills = pcbnew_io.zone_fills(board)["zones"]
        phys = board_physics(board, brief=self.brief, terms=self.terms, fills=_fill_polys(fills))
        return State(Path(board), rep, D.summary(rep), phys, fills, set(fixed))

    def session(self):
        """The critical router's session on the board kept so far."""
        if self._sess is None:
            from .critical import Session
            from .lastmile import _SoftRouter
            s = Session(self.state.board, brief=self.brief, info=self.info, terms=self.terms, log=lambda m: None,
                        opts=dict(rails="none", decap_max_mm=math.inf))      # the pairs are the ones the physics prices
            s.router.__class__ = _SoftRouter           # the same router, able to price copper it may cross
            s.router.soft, s.router.soft_grow = [], 0.0
            try:
                from .critical_rails import rail_currents
                s.ctx.rail_I = rail_currents(s.ctx)
            except Exception as e:  # noqa: BLE001 - currents only refine widths (as critical.Session.route)
                self.log(f"rail currents: {type(e).__name__}: {e}")
                s.ctx.rail_I = {}
            self._sess = s
        return self._sess

    def attempt(self, link, price, deadline=None, skip=None):
        """One link at one tier; `skip`: the (quote, ripped, displaced) of the tier before, not judged twice. Returns its record; a kept board replaces self.state."""
        from haslam.board.kicad_file import load
        from . import lastmile as LM
        from .critical_recheck import board_physics
        rec = dict(link=link.id, kind=link.kind, gap=round(link.gap, 4), price=price, kept=False)
        st = self.state
        got = lay(self.session(), link, price, st.fixed)
        if got is None:
            return dict(rec, why="no path")
        new, ripped, m = got
        rec.update(quote=m.physics.get("value"), routed=link.value, items=len(new), ripped=len(ripped),
                   displaced=sorted({it.net for it in ripped}))
        if skip is not None and skip == (rec["quote"], rec["ripped"], rec["displaced"]):
            return dict(rec, why="same path")
        cand = self._stage(st.board)
        _write(st.board, cand, new, ripped)
        fixed = st.fixed | {it.uuid for it in new}
        if ripped:
            out = cand.with_name("rerouted.kicad_pcb")
            r = LM.close(cand, self.info, self.plan, st.fills, out, nets=rec["displaced"], sev=self.sev, fixed=fixed,
                         log=lambda s: None, max_joins=MAX_JOINS, deadline=deadline)
            rec["joined"], rec["left_open"] = r["joined"], sum(r["open"].values())
            was = {n: 0 for n in r["open"]}
            for n in LM.open_nets(st.drc):
                was[n] = was.get(n, 0) + 1
            if any(v > was.get(n, 0) for n, v in r["open"].items()):
                return dict(rec, why="displaced net left open")
            W.edit(out, cand, unlock=r["added"])
        # the physics on the old fills first: a link that gains nothing needs no KiCad
        quick = board_physics(load(cand), brief=self.brief, terms=self.terms, fills=LM._fill_polys(st.fills), rails=False)
        ok, why, _, _ = physics_better(st.phys, quick)
        if not ok:
            return dict(rec, why=f"before DRC: {why}")
        new_state = self.judge(cand, fixed)
        ok, why = better(st, new_state)
        rec.update(kept=ok, why=why)
        if ok:
            self.state, self._sess = new_state, None
        return rec


def run(input_path, board, output, time_s=None, workdir=None, log=_log, kinds=KINDS, brief=None, terms=None):
    """Repair `board`'s links until each has had its turn, or `time_s` counted seconds are spent; a kept repair re-ranks
    the rest. OUTPUT = `board` or the last board judged better. Returns a report."""
    from haslam.board.kicad_file import load
    t0 = clock_now()
    own = workdir is None
    wd = Path(tempfile.mkdtemp(prefix="haslam-link-", dir=Path(output).resolve().parent)) if own else Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    rep = dict(board=str(board), tries=[])
    try:
        with budget.span("link_repair"):
            rp = Repairer(input_path, board, wd, log=log, brief=brief, terms=terms)
            first = rp.state
            rep["start"] = _brief_state(first)
            deadline = None if time_s is None else t0 + time_s
            done = set()
            while deadline is None or clock_now() < deadline:
                b = load(rp.state.board)
                todo = [ln for ln in links(b, rp.brief, rp.terms, rp.state.phys, rp.state.fills, kinds) if ln.id not in done]
                if not todo:
                    break
                ln = todo[0]
                done.add(ln.id)
                last = None
                for price in TIERS:
                    t1 = clock_now()
                    r = rp.attempt(ln, price, deadline, skip=last)
                    r["seconds"] = round(clock_now() - t1, 2)
                    rep["tries"].append(r)
                    log(f"{r['link']}: {'kept' if r['kept'] else 'not kept'}, {r['why']} (gap {r['gap']:.2f}, "
                        f"ripped {r.get('ripped', 0)}, {r['seconds']:.1f} s)")
                    if r["kept"] or not r.get("ripped"):
                        break               # a path that crossed nothing is the same at any price
                    last = r["quote"], r["ripped"], r["displaced"]
            shutil.copy2(rp.state.board, output)
            rep["final"] = _brief_state(rp.state)
            rep["kept"] = sum(r["kept"] for r in rep["tries"])
            rep["seconds"] = round(clock_now() - t0, 1)
        return rep
    finally:
        if own:
            shutil.rmtree(wd, ignore_errors=True)


def _brief_state(s):
    from haslam.board.kicad_file import load
    from haslam.joint.scorecard import copper_totals
    mm, vias = copper_totals(load(s.board))
    u = closed(s.phys)
    return dict(unconnected=s.summary["unconnected"], errors=s.summary["errors"], errors_by_type=s.summary["by_type"],
                physics=round(physics_sum(s.phys, u), 4), modules=u,
                open_modules=sorted(k for k in s.phys if not k.startswith("_") and k not in u),
                rails=s.phys.get("_rails"), track_mm=round(mm, 1), vias=vias)
