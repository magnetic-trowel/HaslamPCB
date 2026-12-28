# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The joint loop: place, route, read what routing says, repair locally, keep what is better.

    loop = JointLoop(stages, opts)
    report = loop.run(output, time_s=900, seed=0)

Iteration 0 is the staged pipeline: place, module stage, bridge, evaluate (KiCad DRC and the
routed-physics recheck). Every later iteration:

1. **Feedback.** Unrouted connections, error-level DRC violations and modules the recheck
   flags become spots (feedback); unrouted corridors also add to the congestion history,
   which persists across iterations whatever their outcome (PathFinder's history cost).
2. **Window.** Spots are clustered into windows (feedback.plan_windows); the first window
   that is not exhausted is repaired. A window that was tried and rejected is retried up to
   `max_attempts` times (by default more with a longer budget), larger (margin x1.5, twice
   at most) and with the congestion weight x1.5; an accepted window resets the count, since
   the board changed (annealed coupling). When every window is exhausted, a new cycle samples
   them again under new seeds, until `patience_cycles` cycles in a row accept nothing
   (stop "no improvement (cycle k)").
3. **Repair.** stages.repair: re-place the window's parts, rip up the nets touching it, redo
   its modules, re-route with everything else locked.
4. **Judge.** scorecard.accept against the incumbent: legality, completion and DRC must not
   get worse, routed physics must not get worse, and something must get better. Otherwise
   the incumbent stays (revert).

Stops when the board is clean with nothing flagged, no window is left, `max_iters` (if set)
is reached, or the time left (minus a reserve for the final write and DRC) is below what an
iteration has been taking. Seeds of every stage derive from the run's seed and the
iteration number, and windows are ordered deterministically, so the same seed gives the
same result whenever no time budget binds (a time-bound stage stops at the clock).
"""
from __future__ import annotations
from haslam import settings as _settings

from haslam import budget as _budget
from haslam.budget import now as clock_now
import time
from pathlib import Path

from .feedback import CongestionHistory, error_spots, physics_spots, plan_windows, unrouted_spots
from .scorecard import accept, no_worse
from .timing import FinalCopper, initial_checks

DEFAULTS = dict(
    max_iters=None,        # repair iterations at most (None: as many as the time allows)
    max_attempts=None,     # tries of one window (each larger, with a higher congestion weight);
                           # None: 2 + one per 30 min of budget (900 s: 2, 3600 s: 4, 9000 s: 7)
    margin=2.0,            # mm around a spot's parts (window_for_spot)
    max_parts=6,           # movable parts per window
    max_part_share=0.35,   # ... and at most this share of the board's movable parts (at least 3)
    max_pins=12,           # first attempt: parts with more connected pads stay fixed (None: any part)
    history_amount=1.0,    # history added per failed connection's corridor bin (utilization units)
    place_share=0.30,      # share of the budget for the placer
    route_share=0.6,       # share of what is left after placing and the module stage, for the first route
    module_clock=True,     # the module stage keeps its clock (stages.module_clock) and the first route gets
                           # route_share of what was left before the module stage (the time it would get
                           # without modules; module-casestudy: the overrun starved it)
    reserve=25.0,          # seconds kept for the final write and DRC (at least 4 % of the budget)
    physics_spots=True,    # flagged modules make windows too
    min_iter_s=60.0,       # an iteration is not started with less than this left
    iter_share=0.25,       # one window's repair gets at most this share of the budget (at least min_iter_s)
    eff_tiebreak=False,    # equal on everything else: keep a board with dominating copper (length, vias); A/B arm
    exhaust_repeats=True,  # a re-route-only window whose try repeats its last result exactly is exhausted for the cycle
    rudy_scale=0.5,        # RUDY overflow near failures added to the history (0: off)
    finish=True,           # a finishing stage: the full bridge over the whole board, critical copper locked
    finish_share=0.20,     # time reserved for it up front: max(finish_min_s, finish_share x budget)
    finish_min_s=120.0,
    finish_release=True,   # a second finishing try releases the module copper on open corridors
    last_mile_min_s=60.0,  # with finish: when no finishing try could run (<= 60 s left), the kept
                           # board's open nets still get lastmile.close for at least this long
    recycle=True,          # when every window is exhausted and time is left, sample them all again
    min_cycle_s=5.0,       # ... unless the last cycle took less than this (nothing could be routed)
    patience_cycles=2,     # stop after this many full cycles over the windows in a row accept nothing
    starts=2,              # independent starts of the whole run, the best finished board delivered (haslam.joint.starts,
                           # read by the command line, not by the loop). Given alone: exactly so many; 1 is the test switch
    starts_max=8,          # ... further ones, two at a time, while no finished board is clean
    second_router="trouting",  # a kept board that still has open connections is routed once more, whole, with another
                           # router first (bridge first_router; haslam.route.external) and the same stages after it, in
                           # the first route's budget again, after the loop's own; judged like a window, so the better
                           # board stays. Reported as not run where that router is not installed. "": off (test switch)
    final_power_copper=True,  # the kept board's power copper (haslam.route.power_copper through finish's "power" part:
                           # rails and grounds grown into free room by watts saved per mm2 under the evaluator's DC
                           # plan, stranded pours bridged, ground vias, stitching), DRC-gated and judged like a
                           # window (never worse on legality, completion or DRC), in a budget of its own
                           # (stages.power_copper_need), after the loop's. 0: off (test switch)
    final_heavy_first=True,  # then, while the kept board still has tracks that burn at their planned current: those nets
                           # laid first, wide, and the light wiring routed around them (haslam.route.heavy_first), with
                           # power copper on top; judged like a window. In the first route's budget again, for each of
                           # its two tries. 0: off (test switch)
    final_link_repair=True,  # then the module links whose copper fell furthest short of their placement, laid again
                           # one at a time (haslam.route.link_repair), judged the same way, in a budget of its own
                           # (stages.link_repair_need). 0: off (test switch)
)


def share_cap(parts, o):
    """The part-share cap: at most max_part_share of the board's movable parts (at least 3)."""
    n_mov = sum(1 for g in parts.values() if not g.locked)
    return max(3, int(round(o["max_part_share"] * n_mov)))


def escalate(win, attempt, parts, bounds, o):
    """Window `win` for its attempt number: the same spots with the margin x1.5, two more
    parts per earlier attempt (never beyond the part-share cap: on a 15-part board 5 -> 7 -> 9
    parts was 60 % of the board, a global re-place), and parts with many pins allowed; the
    highest-priority window they form. Spots are not merged beyond the cap either."""
    if attempt <= 0:
        return win
    k = min(attempt, 2)          # windows stop growing after two escalations; seeds still differ
    cap = min(o["max_parts"] + 2 * k, share_cap(parts, o))
    ws = plan_windows(win.spots, parts, bounds, margin=o["margin"] * (1.5 ** k),
                      max_parts=cap, max_pins=None, merge_factor=1.0)
    return ws[0] if ws else win


def derive_seed(seed, it, k=0):
    """The seed of iteration `it` (and sub-stage k): fixed by the run's seed."""
    return (int(seed) * 1000003 + it * 7919 + k * 104729) % 2_147_483_647


def _route_info(row):
    """The route report of an iteration row (iteration 0: stages; a window: repair; a finish)."""
    return (row.get("route") or (row.get("stages") or {}).get("route")
            or (row.get("repair") or {}).get("route")) or {}


def _packages(rows):
    """(packages, iteration) of the latest BGA escape certificate (balls no routing can escape
    under the board's rules) any bridge run reported, else None."""
    for r in reversed(rows):
        p = (_route_info(r).get("blocked") or {}).get("packages")
        if p:
            return p, r.get("iter")
    return None


def _check_line(card, delivered=None):
    """Never print the internal failed-check cost as a physical count."""
    unc, errors, physics, flagged = card.reported()
    if delivered and delivered.get("unconnected") is not None and delivered.get("errors") is not None:
        drc = f"delivered {delivered['unconnected']} unconnected, {delivered['errors']} errors"
    elif unc is None:
        drc = "DRC unavailable"
    else:
        drc = f"{unc} unconnected, {errors} errors, {card.placement_errors} placement errors"
    field = "physics unavailable" if physics is None else f"physics {physics:.3f}, flagged {flagged}"
    return f"{drc}, {field}"


class JointLoop:
    def __init__(self, stages, opts=None, log=None):
        from haslam.budget import Spanned
        self.stages = Spanned(stages)     # each stage call is a span of the ledger (haslam.budget.span)
        self.opts = _settings.merge("loop", DEFAULTS, opts)
        self.log = log or (lambda *a: None)

    # ------------------------------------------------------------------ helpers
    def _spots(self, fb, lay):
        sp = unrouted_spots(fb.get("drc") or {}) + error_spots(fb.get("drc") or {})
        if self.opts["physics_spots"]:
            _, _, centres, refs = self._geom
            mp = getattr(self.stages, "module_parts", {}) or {}
            sp += physics_spots(fb.get("recheck") or {}, mp, centres, refs)
        return sp

    def _history(self, hist, lay, fb):
        """Failed connections into the congestion history, then the placer's RUDY overflow
        around them (stages.rudy, when the stages have it)."""
        spots = unrouted_spots(fb.get("drc") or {})
        for s in spots:
            hist.add_spot(s, amount=self.opts["history_amount"])
        if spots and self.opts["rudy_scale"] > 0 and hasattr(self.stages, "rudy"):
            try:
                x0, y0, b, util = self.stages.rudy(lay)
                hist.add_overflow(x0, y0, b, util, scale=self.opts["rudy_scale"])
            except Exception as e:  # noqa: BLE001 - the history still has the failures
                self.log(f"rudy map failed: {type(e).__name__}: {e}")

    def _save(self, st, lay, output, rep):
        """Write the incumbent to OUTPUT now: a run killed later (an external timeout, a
        stage overrunning its budget) still leaves its best board."""
        try:
            st.finish(lay, output)
        except Exception as e:  # noqa: BLE001 - the final write tries again
            self.log(f"interim write failed: {type(e).__name__}: {e}")
            rep.setdefault("interim_write_errors", []).append(f"{type(e).__name__}: {e}")

    def _row(self, it, card, **kw):
        # a check that did not run reads null, and the stage's note says why (never 0 or 10**6)
        unc, err, phys, flagged = card.reported()
        drc = card.checked.get("drc", True)
        row = dict(iter=it, unconnected=unc, errors=err, placement_errors=card.placement_errors if drc else None,
                   physics=phys, place_terms=None if card.place_terms is None else round(card.place_terms, 4),
                   track_length_mm=None if card.track_length_mm is None else round(card.track_length_mm, 2),
                   vias=card.vias, flagged=flagged, checked=dict(card.checked), note=card.note or None)
        row.update(kw)
        return row

    def _final_blocked(self, st, best, card, fb, best_it, rows, it, to_deadline, time_s):
        """{blocked, blocked_note}: the diagnosis of the final board's open connections, or
        null with the reason it is missing."""
        o = self.opts
        pk = _packages(rows)
        if not card.checked.get("drc", True):
            return dict(blocked=None, blocked_note="not diagnosed: the final board's DRC did not run")
        if card.unconnected == 0:
            return dict(blocked=None, blocked_note="nothing open")
        own = ((getattr(best, "info", None) or {}).get("route") or {}).get("blocked")
        if isinstance(own, dict) and ("undiagnosed" in own or "error" in own):
            blk, note = dict(own), f"the bridge's diagnosis of iteration {best_it}"
        elif not hasattr(st, "diagnose"):
            blk, note = None, "not diagnosed: these stages have no diagnosis"
        else:
            # its own budget (haslam.route.blocked.need_s from the board's pads and open connections), not what the
            # loop left; skipped only when the run's wall room cannot hold any of it
            from haslam import budget as _budget
            from haslam.route import blocked as _blocked
            from haslam.route.finish import size_of
            src = getattr(st, "input", None)
            pads = size_of(src)["pads"] if src else 0
            t = min(max(_blocked.need_s(pads, card.unconnected), to_deadline()), _budget.room())
            if t <= 0:
                blk, note = None, f"not diagnosed: no time left ({max(0.0, to_deadline()):.0f}s)"
            else:
                try:
                    blk = st.diagnose(best, fb.get("drc") or {}, it + 1, t)
                    note = f"diagnosed on the final board (iteration {best_it}) in at most {t:.0f}s"
                except Exception as e:  # noqa: BLE001 - a diagnosis never costs the board
                    blk, note = None, f"not diagnosed: {type(e).__name__}: {e}"
        if pk is not None and (blk is None or not blk.get("packages")):
            blk = dict(blk or {})
            blk["packages"], blk["packages_iter"] = pk
        return dict(blocked=blk, blocked_note=note)

    # ------------------------------------------------------------------ run
    def run(self, output, time_s=900.0, seed=0, start=None):
        """start: an already placed board path (skip the placer), else the stages place."""
        import contextlib
        self._keep = contextlib.ExitStack()
        with self._keep:
            return self._run(output, time_s, seed, start)

    def _run(self, output, time_s, seed, start):
        o = self.opts
        st = self.stages
        board = getattr(st, "input", None)
        if o.get("final_power_copper") and hasattr(st, "power_copper") and hasattr(st, "power_copper_need") \
                and board is not None and Path(board).exists():
            # the kept board's power copper has a budget of its own (stages.power_copper_need, counted seconds) after
            # the loop's; the run's wall limits are wall seconds, so the loop keeps that need in wall seconds at the
            # wall per counted second measured as it goes (haslam.route.bridge.finish_wall_need), unless the room
            # cannot hold even the need (then the loop comes first)
            from haslam.route.bridge import finish_wall_need
            pc_need = float(st.power_copper_need())
            if o.get("final_link_repair") and hasattr(st, "link_repair_need"):
                pc_need += float(st.link_repair_need())
            if _budget.room() >= pc_need:
                need = FinalCopper(finish_wall_need(board, pc_need, _budget.mark()))
                self._keep.enter_context(_budget.keep_wall(need))
        run_mark = _budget.mark()
        t0 = clock_now()
        reserve = max(float(o["reserve"]), 0.04 * time_s)
        deadline = t0 + time_s

        def left():
            return deadline - clock_now() - reserve

        fin_res = max(float(o["finish_min_s"]), float(o["finish_share"]) * time_s) if o["finish"] else 0.0

        def left_win():           # what the windows may use: the finishing stage keeps its reserve
            return left() - fin_res

        st = self.stages
        rows = []
        rep = dict(seed=seed, time_s=time_s, opts={k: v for k, v in o.items()}, iterations=rows)
        self.rep = rep            # what the run got done so far, if a later stage raises (cli: "partial")
        # ---- iteration 0: the staged pipeline
        initial = _budget.Deadline(time_s, t0=clock_now())
        t = initial.t0
        if start is None:
            lay = st.place(derive_seed(seed, 0), time_s=max(20.0, o["place_share"] * time_s))
        else:
            lay = st.layout_from(start)
        t_place = clock_now() - t
        left0 = left()
        if o.get("modules", True):
            lay = st.modules(lay, 0)
        route_s = max(30.0, o["route_share"] * left())
        if o.get("module_clock"):
            # what it would get without the module stage, but never more than 90 % of what is left
            route_s = max(30.0, min(o["route_share"] * left0, 0.9 * left()))
        lay = st.route(lay, 0, seed=seed, time_s=route_s)
        routed = getattr(lay, "board", None) or board
        with initial_checks(routed, "evaluate", 1):
            card, fb = st.evaluate(lay, 0)
            t_iter0 = initial.elapsed()
        rows.append(self._row(0, card, accepted=True, why="staged pipeline", seconds=round(t_iter0, 1),
                              place_s=round(t_place, 1), stages=dict(lay.info)))
        self.log(f"iter 0: {_check_line(card)} ({t_iter0:.0f}s)")
        self._geom = st.geometry(lay)
        hist = CongestionHistory(self._geom[1], bin_mm=1.0)
        self._history(hist, lay, fb)
        best, best_card, best_fb, best_it = lay, card, fb, 0
        with initial_checks(routed, "checkpoint", 1):
            self._save(st, best, output, rep)
        tries = {}
        last_sig = {}          # window key -> (unconnected, errors, physics) of its last reverted try
        max_att = int(o["max_attempts"]) if o["max_attempts"] is not None else 2 + int(time_s // 1800)
        rep["max_attempts"] = max_att
        cycles, cycle_t0, cycle_kept, idle = 0, clock_now(), 0, 0
        # a window costs far less than iteration 0 (local re-place, local rip-up, incremental
        # route): start from the minimum and learn from the windows themselves
        est = float(o["min_iter_s"])
        stop = None
        it = 0
        while True:
            if best_card.clean \
                    and not best_card.flagged:
                stop = "clean, nothing flagged" if best_card.checked.get("physics", True) else \
                    "clean, physics not checked"
                break
            if o["max_iters"] is not None and it >= o["max_iters"]:
                stop = "iteration cap"
                break
            if left_win() < est:
                stop = f"time ({left_win():.0f}s left for windows, an iteration takes ~{est:.0f}s)"
                break
            spots = self._spots(best_fb, best)
            parts, bounds, _, _ = self._geom
            cap = min(o["max_parts"], share_cap(parts, o))
            o_win = dict(o, max_parts=cap)
            base = [w for w in plan_windows(spots, parts, bounds, margin=o["margin"], max_parts=cap,
                                            max_pins=o["max_pins"], merge_factor=1.0)
                    if tries.get(w.key, 0) < max_att]
            if not base:
                # every window tried max_att times: with time left, a new cycle samples them
                # again under new seeds and the history so far (a long budget keeps searching);
                # a cycle that took no time (nothing could be routed) ends it
                idle = idle + 1 if not cycle_kept else 0
                if idle >= int(o["patience_cycles"]):
                    stop = f"no improvement (cycle {cycles})"
                    break
                if o["recycle"] and spots and clock_now() - cycle_t0 >= o["min_cycle_s"]:
                    tries = {}
                    last_sig = {}
                    cycles += 1
                    cycle_t0, cycle_kept = clock_now(), 0
                    self.log(f"cycle {cycles}: all windows tried; again with new seeds")
                    continue
                stop = "no window left to try"
                break
            # the least-tried window first, then by priority (plan_windows' order)
            base0 = min(base, key=lambda w: tries.get(w.key, 0))
            attempt = tries.get(base0.key, 0)
            win = escalate(base0, attempt, parts, bounds, o_win)
            it += 1
            t = clock_now()
            bump = sorted({r for s in win.spots if s.kind == "unrouted" for r in s.refs})
            legal = {}
            for s in win.spots:
                if s.kind == "placement":
                    for r in s.refs:
                        legal[r] = max(legal.get(r, 0.0), s.short_mm)
            budget = min(left_win(), max(o["min_iter_s"], o["iter_share"] * time_s))
            try:
                cand, rrep = st.repair(best, win, hist, it, derive_seed(seed, it), time_s=budget, bump_refs=bump,
                                       attempt=attempt, legal_refs=legal, drc=best_fb.get("drc"))
            except Exception as e:  # noqa: BLE001 - one failed window must not lose the incumbent
                import traceback
                self.log(f"repair failed: {type(e).__name__}: {e}\n{traceback.format_exc(limit=6)}")
                cand, rrep = None, dict(outcome=f"error: {type(e).__name__}: {e}")
            tries[base0.key] = attempt + 1
            if cand is None:
                rows.append(dict(iter=it, window=win.to_dict(), accepted=False, why=rrep.get("outcome"),
                                 seconds=round(clock_now() - t, 1), repair=rrep))
                self.log(f"iter {it}: window {list(win.refs)}: {rrep.get('outcome')}")
                continue
            try:
                card, fb = st.evaluate(cand, it)
            except Exception as e:  # noqa: BLE001
                self.log(f"evaluate failed: {type(e).__name__}: {e}")
                rows.append(dict(iter=it, window=win.to_dict(), accepted=False, why=f"evaluate error: {e}",
                                 seconds=round(clock_now() - t, 1), repair=rrep))
                continue
            self._history(hist, cand, fb)
            keep, why = accept(best_card, card, eff_tiebreak=bool(o["eff_tiebreak"]))
            dt = clock_now() - t
            est = max(float(o["min_iter_s"]), 0.5 * est + 0.5 * dt)
            rows.append(self._row(it, card, window=win.to_dict(), accepted=keep, why=why, seconds=round(dt, 1),
                                  repair=rrep, history=hist.summary()))
            self.log(f"iter {it}: window {list(win.refs)} ({len(win.parts)} parts): {_check_line(card)} "
                     f"-> {'kept' if keep else 'reverted'} ({why}, "
                     f"{dt:.0f}s)")
            if keep:
                best, best_card, best_fb, best_it = cand, card, fb, it
                self._save(st, best, output, rep)
                self._geom = st.geometry(best)
                tries = {}               # the board changed: earlier failures may now succeed
                last_sig = {}
                cycle_kept += 1
            elif o["exhaust_repeats"] and not win.parts:
                # a re-route-only window (no part may move) that gives back exactly what its last try gave cannot do
                # better by trying again: exhaust it for this cycle (olimex-esp32-c5-evb: 7 identical 35 s tries)
                sig = (card.unconnected, len(card.burnt), card.errors, round(card.physics, 4))
                if last_sig.get(base0.key) == sig:
                    tries[base0.key] = max_att
                last_sig[base0.key] = sig
        rep["stop"] = stop
        rep["cycles"] = cycles + 1
        # ---- finishing: the full bridge (repair rounds) over the whole board with the
        # critical copper locked, in the time reserved for it; judged by the same rule. If
        # connections stay open, a second try releases the critical copper of the modules on
        # their corridors (the acceptance rule prices the physics that costs)
        # (a restart portfolio as the finishing stage has its own restarts: one try)
        release = o.get("finish_release", True) and not getattr(st, "finish_restarts", False)
        tries_fin = [None, "release"] if release else [None]
        finished = False          # a finishing try ran on the kept board (it ends in the last mile)
        for mode in tries_fin if o["finish"] else []:
            if best_card.clean or left() <= 60.0:
                break
            base, released = best, []
            if mode == "release":
                try:
                    spots = unrouted_spots(best_fb.get("drc") or {})
                    released = st.release_near(best, spots) if spots and hasattr(st, "release_near") else []
                    base = st.release(best, released) if released else best
                except Exception as e:  # noqa: BLE001
                    self.log(f"release failed: {type(e).__name__}: {e}")
                    released = []
                if not released:
                    break
            it += 1
            t = clock_now()
            try:
                # the first try leaves time for the second one
                share = 0.6 if (mode is None and len(tries_fin) > 1) else 0.85
                cand = st.route(base, it, seed=derive_seed(seed, it), time_s=max(60.0, share * left()), finish=True)
                card, fb = st.evaluate(cand, it)
                keep, why = accept(best_card, card, eff_tiebreak=bool(o["eff_tiebreak"]))
            except Exception as e:  # noqa: BLE001 - the incumbent stands
                cand, card, fb, keep, why = None, None, None, False, f"error: {type(e).__name__}: {e}"
            dt = clock_now() - t
            row = dict(iter=it, finish=mode or True, released=released, accepted=keep, why=why, seconds=round(dt, 1))
            if card is not None:
                row = self._row(it, card, finish=mode or True, released=released, accepted=keep, why=why,
                                seconds=round(dt, 1), route=(cand.info or {}).get("route"))
            finished = finished or card is not None
            rows.append(row)
            self.log(f"finish{' (release ' + ', '.join(released) + ')' if released else ''}: "
                     f"{getattr(card, 'unconnected', '?')} unconnected, {getattr(card, 'errors', '?')} errors, "
                     f"physics {getattr(card, 'physics', float('nan')):.3f} -> {'kept' if keep else 'reverted'} "
                     f"({why}, {dt:.0f}s)")
            if keep:
                best, best_card, best_fb, best_it = cand, card, fb, it
                self._save(st, best, output, rep)
        # ---- give the kept board a last mile: when no finishing try could run (time
        # spent, e.g. an iteration 0 that overran), lastmile.close on its open nets for at least
        # last_mile_min_s, however late (it may use the write reserve; OUTPUT already holds the
        # incumbent). The first route skipped its last mile only because a finish follows.
        nets = sorted({n for sp in unrouted_spots(best_fb.get("drc") or {}) for n in sp.nets})
        close_needed = (o["finish"] and not finished and not best_card.clean and nets
                        and best_card.checked.get("drc", True) and hasattr(st, "close_open"))
        if close_needed and min(_budget.room(), _budget.kept_room()) <= 0:
            rep["last_mile_skipped"] = "no unreserved wall time after checking the incumbent"
            self.log(f"last mile skipped: {rep['last_mile_skipped']}")
        elif close_needed:
            it += 1
            t = clock_now()
            budget = max(float(o["last_mile_min_s"]), left())
            try:
                cand = st.close_open(best, it, nets, time_s=budget)
                card, fb = st.evaluate(cand, it)
                keep, why = accept(best_card, card, eff_tiebreak=bool(o["eff_tiebreak"]))
            except Exception as e:  # noqa: BLE001 - the incumbent stands
                cand, card, fb, keep, why = None, None, None, False, f"error: {type(e).__name__}: {e}"
            dt = clock_now() - t
            row = dict(iter=it, finish="last mile", accepted=keep, why=why, seconds=round(dt, 1), budget_s=round(budget, 1))
            if card is not None:
                row = self._row(it, card, finish="last mile", accepted=keep, why=why, seconds=round(dt, 1),
                                budget_s=round(budget, 1), route=(cand.info or {}).get("route"))
            rows.append(row)
            self.log(f"last mile on the kept board ({len(nets)} nets, {budget:.0f}s): "
                     f"{'kept' if keep else 'reverted'} ({why}, {dt:.0f}s)")
            if keep:
                best, best_card, best_fb, best_it = cand, card, fb, it
                self._save(st, best, output, rep)
        # ---- the second router: what one router leaves open is often no property of the board but of its search, and a
        # router built on another search closes more of it than the same one started again
        # (docs/research/second-router-2612.md). After every try of our own, so it costs nothing on a board they close,
        # and only in wall time they left: held back for it, that time cost a large board 36 -> 180 open connections
        name = o.get("second_router")
        if name and hasattr(st, "second_route") and best_card.unconnected and best_card.checked.get("drc", True):
            why_not = st.second_router_missing(name)
            room = min(_budget.room(), _budget.kept_room())
            if not why_not and routed is not None and Path(routed).exists():
                from haslam.route.bridge import finish_wall_need
                wall = finish_wall_need(routed, route_s, run_mark)()
                if room < wall:
                    why_not = f"{room:.0f} s of wall time left, about {wall:.0f} s needed"
            if why_not:
                rep["second_router"] = dict(router=name, skipped=why_not)
                self.log(f"second router not run: {why_not}")
            else:
                it += 1
                t = clock_now()
                try:
                    cand = st.second_route(best, it, derive_seed(seed, it), route_s, name)
                    card, fb = st.evaluate(cand, it)
                    keep, why = accept(best_card, card, eff_tiebreak=bool(o["eff_tiebreak"]))
                except Exception as e:  # noqa: BLE001 - the incumbent stands
                    cand, card, fb, keep, why = None, None, None, False, f"error: {type(e).__name__}: {e}"
                dt = clock_now() - t
                row = dict(iter=it, finish="second router", accepted=keep, why=why, seconds=round(dt, 1),
                           budget_s=round(route_s, 1))
                if card is not None:
                    row = self._row(it, card, finish="second router", accepted=keep, why=why, seconds=round(dt, 1),
                                    budget_s=round(route_s, 1), route=(cand.info or {}).get("route"))
                rows.append(row)
                rep["second_router"] = dict(router=name, before=[best_card.unconnected, best_card.errors],
                                            after=None if card is None else [card.unconnected, card.errors], kept=keep,
                                            cpu_s=(row.get("route") or {}).get("router_cpu_s"))
                self.log(f"second router ({name}, {route_s:.0f}s budget): {getattr(card, 'unconnected', '?')} unconnected, "
                         f"{getattr(card, 'errors', '?')} errors -> {'kept' if keep else 'reverted'} ({why}, {dt:.0f}s)")
                if keep:
                    best, best_card, best_fb, best_it = cand, card, fb, it
                    self._save(st, best, output, rep)
        thin, thin_it = best, best_it      # the kept board before its power copper: what heavy copper first starts from
        # ---- power copper on the kept board: after completion, never before it (widening before or while routing
        # cost 27-43 % more open connections: docs/research/dead-ends-2611d.md §16-18), in its own budget (a stage
        # need, not what the loop left), DRC-gated inside and judged here like any other candidate: a board that is
        # worse on legality, completion or DRC, or on routed physics, is not kept
        self._keep.close()            # the loop is done: the power copper's kept wall is its own
        if o.get("final_power_copper") and hasattr(st, "power_copper") and best_card.checked.get("drc", True):
            it += 1
            t = clock_now()
            budget = float(st.power_copper_need())
            try:
                cand = st.power_copper(best, it, time_s=budget, drc=best_fb.get("drc"))
                if cand is None:
                    card = fb = None
                    keep, why = False, "nothing kept by the power-copper gate"
                else:
                    card, fb = st.evaluate(cand, it)
                    keep, why = no_worse(best_card, card)
            except Exception as e:  # noqa: BLE001 - the incumbent stands
                cand, card, fb, keep, why = None, None, None, False, f"error: {type(e).__name__}: {e}"
            dt = clock_now() - t
            pcr = (cand.info or {}).get("power_copper") if cand is not None else None
            row = dict(iter=it, finish="power copper", accepted=keep, why=why, seconds=round(dt, 1),
                       budget_s=round(budget, 1), power_copper=pcr)
            if card is not None:
                row = self._row(it, card, finish="power copper", accepted=keep, why=why, seconds=round(dt, 1),
                                budget_s=round(budget, 1), power_copper=pcr)
            rows.append(row)
            self.log(f"power copper on the kept board ({budget:.0f}s budget): {'kept' if keep else 'reverted'} "
                     f"({why}, {dt:.0f}s)")
            if keep:
                best, best_card, best_fb, best_it = cand, card, fb, it
                self._save(st, best, output, rep)
            elif card is not None and best_card.checked.get("drc", True):
                # the copper parts are judged as one candidate; when it is worse, the power part alone is a candidate
                # of its own (the reference planes' return paths are not in the routed physics this judges, and their
                # copper must not cost the rails theirs), with its own budget
                it += 1
                t = clock_now()
                budget = float(st.power_copper_need(parts=["power"]))
                try:
                    cand = st.power_copper(best, it, time_s=budget, drc=best_fb.get("drc"), parts=["power"])
                    if cand is None:
                        card = fb = None
                        keep, why = False, "nothing kept by the power-copper gate"
                    else:
                        card, fb = st.evaluate(cand, it)
                        keep, why = no_worse(best_card, card)
                except Exception as e:  # noqa: BLE001 - the incumbent stands
                    cand, card, fb, keep, why = None, None, None, False, f"error: {type(e).__name__}: {e}"
                dt = clock_now() - t
                pcr = (cand.info or {}).get("power_copper") if cand is not None else None
                row = dict(iter=it, finish="power copper (power alone)", accepted=keep, why=why, seconds=round(dt, 1),
                           budget_s=round(budget, 1), power_copper=pcr)
                if card is not None:
                    row = self._row(it, card, finish="power copper (power alone)", accepted=keep, why=why,
                                    seconds=round(dt, 1), budget_s=round(budget, 1), power_copper=pcr)
                rows.append(row)
                self.log(f"power copper alone on the kept board ({budget:.0f}s budget): "
                         f"{'kept' if keep else 'reverted'} ({why}, {dt:.0f}s)")
                if keep:
                    best, best_card, best_fb, best_it = cand, card, fb, it
                    self._save(st, best, output, rep)
        # ---- heavy copper first: only for what power copper could not widen, since most narrow tracks need no more
        if o.get("final_heavy_first") and hasattr(st, "heavy_first") and best_card.burnt \
                and best_card.checked.get("drc", True):
            for protect in (True, False):
                if not best_card.burnt:
                    break
                it += 1
                t = clock_now()
                nets = sorted({b["net"] for b in best_card.burnt})
                info = None
                try:
                    cand, info = st.heavy_first(thin, it, nets, derive_seed(seed, it), route_s, protect)
                    if cand is None:
                        card = fb = None
                        keep, why = False, info.get("why") or "nothing laid"
                    else:
                        if o.get("final_power_copper") and hasattr(st, "power_copper"):
                            cand = st.power_copper(cand, it, time_s=float(st.power_copper_need())) or cand
                        card, fb = st.evaluate(cand, it)
                        keep, why = accept(best_card, card, eff_tiebreak=bool(o["eff_tiebreak"]))
                except Exception as e:  # noqa: BLE001 - the incumbent stands
                    cand, card, fb, keep, why = None, None, None, False, f"error: {type(e).__name__}: {e}"
                dt = clock_now() - t
                name = f"heavy copper first ({'protected' if protect else 'free'})"
                row = dict(iter=it, finish=name, accepted=keep, why=why, seconds=round(dt, 1),
                           budget_s=round(route_s, 1), started_from=thin_it, heavy_first=info)
                if card is not None:
                    row = self._row(it, card, finish=name, accepted=keep, why=why, seconds=round(dt, 1),
                                    budget_s=round(route_s, 1), started_from=thin_it, heavy_first=info)
                rows.append(row)
                self.log(f"{name}, {', '.join(nets)}: {getattr(card, 'unconnected', '?')} unconnected, "
                         f"{len(card.burnt) if card is not None else '?'} burnt, {getattr(card, 'errors', '?')} errors "
                         f"-> {'kept' if keep else 'reverted'} ({why}, {dt:.0f}s)")
                if keep:
                    best, best_card, best_fb, best_it = cand, card, fb, it
                    self._save(st, best, output, rep)
        # ---- link repair on the finished board: last, so neither routing nor power copper ever meets its copper early
        # (locked before the first route, module copper cost completion: docs/research/dead-ends-2611d.md sections 1, 2)
        if o.get("final_link_repair") and hasattr(st, "link_repair") and best_card.checked.get("drc", True):
            it += 1
            t = clock_now()
            budget = float(st.link_repair_need())
            try:
                cand = st.link_repair(best, it, time_s=budget)
                if cand is None:
                    card = fb = None
                    keep, why = False, "no link repaired"
                else:
                    card, fb = st.evaluate(cand, it)
                    keep, why = no_worse(best_card, card)
            except Exception as e:  # noqa: BLE001 - the incumbent stands
                cand, card, fb, keep, why = None, None, None, False, f"error: {type(e).__name__}: {e}"
            dt = clock_now() - t
            lr = (cand.info or {}).get("link_repair") if cand is not None else None
            row = dict(iter=it, finish="link repair", accepted=keep, why=why, seconds=round(dt, 1),
                       budget_s=round(budget, 1), link_repair=lr)
            if card is not None:
                row = self._row(it, card, finish="link repair", accepted=keep, why=why, seconds=round(dt, 1),
                                budget_s=round(budget, 1), link_repair=lr)
            rows.append(row)
            self.log(f"link repair on the kept board ({budget:.0f}s budget): {'kept' if keep else 'reverted'} "
                     f"({why}, {dt:.0f}s)")
            if keep:
                best, best_card, best_fb, best_it = cand, card, fb, it
                self._save(st, best, output, rep)
        rep["final"] = best_card.to_dict()
        rep["final"]["iter"] = best_it
        rep["initial"] = rows[0] if rows else None
        rep["accepted"] = sum(1 for r in rows[1:] if r.get("accepted"))
        rep["finish"] = st.finish(best, output)
        # ---- what keeps the final board's open connections open (haslam.route.blocked): the
        # finishing bridge's own diagnosis when it made this board, else one run now (OUTPUT is
        # written); the BGA escape certificates (balls no routing can escape) ride along
        rep["final"].update(self._final_blocked(st, best, best_card, best_fb, best_it, rows, it,
                                                lambda: deadline - clock_now(), time_s))
        rep["seconds"] = round(clock_now() - t0, 1)
        delivered = (rep.get("finish") or {}).get("stage_check")
        self.log(f"stop: {stop}; final {_check_line(best_card, delivered)}; "
                 f"{rep['accepted']} of {len(rows) - 1} iterations kept ({rep['seconds']}s)")
        return rep
