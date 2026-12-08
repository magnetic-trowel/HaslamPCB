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

from haslam.budget import now as clock_now
import time

from .feedback import CongestionHistory, error_spots, physics_spots, plan_windows, unrouted_spots
from .scorecard import accept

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
    diagnose_s=30.0,       # the final board's "blocked" diagnosis: at most this (and 5 % of the budget)
    recycle=True,          # when every window is exhausted and time is left, sample them all again
    min_cycle_s=5.0,       # ... unless the last cycle took less than this (nothing could be routed)
    patience_cycles=2,     # stop after this many full cycles over the windows in a row accept nothing
    branches=1,            # concurrent lines of the run, its own counted (haslam.budget.Branches, the same setting there);
                           # 1: off, the run is exactly the plain one. More: with split "need", when the first route's
                           # rounds fall below the exchange rate its board goes on to the finishing tries and the route
                           # keeps searching beside them in a process of its own for the rest of its need; a strictly
                           # better route gets its own finishing branch. Within the job's CPUs and memory; every
                           # branch runs to its end; one judge (accept) picks the board
    branch_end="main",     # with branches > 1, the one end the speculative branches share (the main line keeps its own
                           # budgets whatever they do): "main", the main line's projected finish (its start plus its
                           # stage needs); "deadline", the run's deadline (HASLAM_DEADLINE; "main" without one);
                           # "none", each branch its full stage budget (runs that are not time-constrained)
    split="need",          # "need": each stage's budget from the board's size (haslam.budget.stage_need: the placer,
                           # the first route, each finishing try), never from what an earlier stage left; the run's
                           # total grows to their sum. "share": the old split of time_s (place_share, route_share,
                           # the finishing tries' shares of what is left)
)


def need_plan(input_path, finish=True, release=True, time_s=None, opts=None):
    """The stage budgets of split "need" for the board at input_path, and their sum: the placer, the first route, each
    finishing try. Each is the stage's fitted need (haslam.budget.stage_need; a finishing try is a full bridge over the
    board, so the route's need again), never less than the old split of time_s gave the stage (its floor: the placer
    place_share of it, the first route route_share of what the placer and the reserve leave, a finishing try 0.6 of what
    is left after that): the scheme adds time where a stage needs it and takes none away. The need fits are of the
    natural need's 95th percentile; on small boards fixed costs make it noisier (need / fit at the 95th percentile 5.3
    below 132 pads against 4.0 overall), and 10 of the 140 sprint boards (36-78 pads) would have got 0.25-0.55 of the
    old split's router time (hasanberkdasar: 8.3 s against 89 s, an open the old repair rounds closed). Where the floor
    binds, the router keeps the bridge's own share. floor_s: each stage's floor, the time its rate stop leaves alone."""
    from haslam import budget as B
    o = {**DEFAULTS, **(opts or {})}        # (this branch has no haslam.settings: flat loop options)
    size = B.board_size(input_path)
    router, repair = B.stage_need("router", size), B.stage_need("repair", size)
    T = float(time_s or 0.0)
    reserve = max(float(o["reserve"]), 0.04 * T) if T else 0.0
    place_old = max(20.0, float(o["place_share"]) * T) if T else 0.0
    route_old = max(30.0, float(o["route_share"]) * (T - reserve - place_old)) if T else 0.0
    finish_old = max(60.0, 0.6 * (T - reserve - place_old - route_old)) if T else 0.0
    route_need = router + repair
    plan = dict(size=size, place_s=max(B.stage_need("place", size), place_old), route_s=max(route_need, route_old),
                router_share=(router / route_need) if route_need >= route_old else None,
                finish_s=max(route_need, finish_old), floor_s=dict(route=route_old, finish=finish_old),
                finish_tries=(2 if release else 1) if finish else 0)
    plan["total_s"] = plan["place_s"] + plan["route_s"] + plan["finish_s"] * plan["finish_tries"]
    plan["rate_stop_per_h"] = dict(B.EXCHANGE)      # the rounds stop below what the next use of the time buys
    return plan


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


class JointLoop:
    def __init__(self, stages, opts=None, log=None):
        from haslam.budget import Spanned
        self.stages = Spanned(stages)     # each stage call is a span of the ledger (haslam.budget.span)
        self.opts = {**DEFAULTS, **(opts or {})}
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
            t = min(float(o["diagnose_s"]), 0.05 * time_s, to_deadline() - 10.0)
            if t < 5.0:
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

    # ------------------------------------------------------------------ handoff
    def _handoff(self, lay, plan, seed, t_route):
        """Split "need", handoff on: when the first route's rounds stopped below the exchange rate, start the route's
        continued search on its board beside the stages after it (a process of its own, the rest of the route's need,
        no rate stop); when it ends strictly better at the route stage's own rank (open connections, then DRC errors),
        a finishing branch starts from it at once. The caller's stages hold one CPU slot while they run."""
        st = self.stages
        r = (lay.info or {}).get("route") or {}
        if ((r.get("stops") or {}).get("repair") != "below exchange rate" or lay.crit or not hasattr(st, "route_branch")
                or r.get("unconnected") is None):
            return None, None
        rest = plan["route_s"] - t_route
        if rest <= 0:
            return None, None
        from haslam.budget import Branches
        branches = Branches(branches=int(self.opts.get("branches") or 1), log=self.log)
        if not branches.enabled:
            self.log("handoff: no room for a second line (the job's CPUs); the route stops as planned")
            return None, None
        rank0 = (r.get("unconnected"), r.get("errors") or 0)
        board0 = lay.board

        round_s = float(r.get("round_s") or 0.0)
        tally = dict(cut_short=0, skipped_time=0, end=self.opts.get("branch_end", "main"))

        def budget_for(full, what):
            """A branch's time: its full stage budget, or only what is left until the branches' shared end; None (the
            branch is skipped, logged) when that is less than one round of this stage as measured on this board."""
            end = self._branch_end()
            t = full if end is None else min(full, end - clock_now())
            if t < max(round_s, 1.0):
                tally["skipped_time"] += 1
                self.log(f"handoff: {what} skipped: {max(0.0, t):.0f}s left until the branches' end, less than one "
                         f"round of this stage on this board ({round_s:.0f}s)")
                return None
            if t < full:
                tally["cut_short"] += 1
            return t

        def search():
            t = budget_for(rest, "the route's continued search")
            if t is None:
                return []
            c = st.route_branch(board0, "route", derive_seed(seed, 0, 1), t, rate_per_h=0)
            out = [("route continued", c)]
            if c["rank"] is not None and tuple(x or 0 for x in c["rank"]) < rank0:
                t2 = budget_for(plan["finish_s"], "the finish of the continued route")
                if t2 is not None:
                    out.append(("finish of the continued route",
                                st.route_branch(c["board"], "finish", derive_seed(seed, 0, 2), t2,
                                                rate_per_h=plan["rate_stop_per_h"]["finish"])))
            return out
        self._tally = tally
        cont = branches.submit(search)
        branches.hold()
        self.log(f"handoff: the route's rounds fell below the exchange rate at {rank0[0]} open; its board goes on, "
                 f"the route keeps searching beside it ({rest:.0f}s, {branches.slots} slot(s))")
        return branches, cont

    def _branch_end(self):
        """The clock reading the speculative branches share as their end (loop.branch_end), None for no end."""
        mode = self.opts.get("branch_end", "main")
        if mode == "none":
            return None
        if mode == "deadline":
            import os
            import time as _t
            d = os.environ.get("HASLAM_DEADLINE")
            if d:
                try:
                    return clock_now() + (float(d) - _t.time())
                except ValueError:
                    pass
        return self._main_end

    def _judge_branches(self, branches, cont, best, best_card, best_fb, best_it, it, rows, output, rep):
        """Every branch ran to its end: each board is judged by the loop's one rule (accept), like any candidate."""
        branches.release()
        try:
            results = cont.result()
        except Exception as e:  # noqa: BLE001 - the main line's board stands
            results = []
            self.log(f"handoff: branch failed: {type(e).__name__}: {e}")
        branches.shutdown()
        hand = dict(branches=[], delivered="main", **branches.stats, **getattr(self, "_tally", {}))
        for name, res in results or []:
            entry = dict(name=name, rank=res.get("rank"))
            hand["branches"].append(entry)
            if not res.get("board"):
                continue
            it += 1
            import copy
            cand = copy.copy(best)            # the incumbent's layout with the branch's board (no critical copper)
            cand.board, cand.info = res["board"], dict(route=res.get("report") or {})
            try:
                card, fb = self.stages.evaluate(cand, it)
                keep, why = accept(best_card, card, eff_tiebreak=bool(self.opts["eff_tiebreak"]))
            except Exception as e:  # noqa: BLE001
                card, fb, keep, why = None, None, False, f"error: {type(e).__name__}: {e}"
            entry.update(kept=keep, why=why)
            rows.append(self._row(it, card, branch=name, accepted=keep, why=why, seconds=0.0) if card is not None
                        else dict(iter=it, branch=name, accepted=False, why=why))
            self.log(f"handoff: {name}: {getattr(card, 'unconnected', '?')} unconnected, "
                     f"{getattr(card, 'errors', '?')} errors -> {'kept' if keep else 'not better'} ({why})")
            if keep:
                best, best_card, best_fb, best_it = cand, card, fb, it
                hand["delivered"] = name
                self._save(self.stages, best, output, rep)
        rep["handoff"] = hand
        return best, best_card, best_fb, best_it, it

    # ------------------------------------------------------------------ run
    def run(self, output, time_s=900.0, seed=0, start=None):
        """start: an already placed board path (skip the placer), else the stages place."""
        o = self.opts
        t0 = clock_now()
        plan = None
        if o.get("split", "need") == "need" and start is None and getattr(self.stages, "input", None):
            plan = need_plan(self.stages.input, finish=bool(o["finish"]), release=bool(o.get("finish_release", True)),
                             time_s=time_s, opts=o)
            time_s = max(float(time_s), plan["total_s"])   # the run grows to its stages' needs; a longer time_s is kept
            self.stages.router_share = plan["router_share"]
            self.stages.rate_stop_per_h = plan["rate_stop_per_h"]
            self.stages.rate_free_s = plan["floor_s"]
        reserve = max(float(o["reserve"]), 0.04 * time_s)
        deadline = t0 + time_s
        self._main_end = deadline           # the main line's projected finish (split "need": its stages' needs)

        def left():
            return deadline - clock_now() - reserve

        fin_res = max(float(o["finish_min_s"]), float(o["finish_share"]) * time_s) if o["finish"] else 0.0

        def left_win():           # what the windows may use: the finishing stage keeps its reserve
            return left() - fin_res

        st = self.stages
        rows = []
        rep = dict(seed=seed, time_s=time_s, opts={k: v for k, v in o.items()}, iterations=rows,
                   **({"need_plan": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in plan.items()}} if plan else {}))
        self.rep = rep            # what the run got done so far, if a later stage raises (cli: "partial")
        # ---- iteration 0: the staged pipeline
        t = clock_now()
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
        if plan:
            route_s = plan["route_s"]
        t_r = clock_now()
        lay = st.route(lay, 0, seed=seed, time_s=route_s)
        t_route = clock_now() - t_r
        branches, cont = (self._handoff(lay, plan, seed, t_route) if plan and int(o.get("branches") or 1) > 1
                          else (None, None))
        card, fb = st.evaluate(lay, 0)
        t_iter0 = clock_now() - t
        rows.append(self._row(0, card, accepted=True, why="staged pipeline", seconds=round(t_iter0, 1),
                              place_s=round(t_place, 1), stages=dict(lay.info)))
        self.log(f"iter 0: {card.unconnected} unconnected, {card.errors} errors, {card.placement_errors} placement "
                 f"errors, physics {card.physics:.3f}, flagged {card.flagged} ({t_iter0:.0f}s)")
        self._geom = st.geometry(lay)
        hist = CongestionHistory(self._geom[1], bin_mm=1.0)
        self._history(hist, lay, fb)
        best, best_card, best_fb, best_it = lay, card, fb, 0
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
            if best_card.unconnected == 0 and best_card.errors == 0 and best_card.placement_errors == 0 \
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
            self.log(f"iter {it}: window {list(win.refs)} ({len(win.parts)} parts): {card.unconnected} unconnected, "
                     f"{card.errors} errors, physics {card.physics:.3f} -> {'kept' if keep else 'reverted'} ({why}, "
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
                sig = (card.unconnected, card.errors, round(card.physics, 4))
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
            if best_card.clean or (not plan and left() <= 60.0):
                break           # split "need": a finishing try has its own budget, whatever the stages before it took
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
                fin_s = plan["finish_s"] if plan else max(60.0, share * left())
                cand = st.route(base, it, seed=derive_seed(seed, it), time_s=fin_s, finish=True)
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
        # ---- the kept board always gets a last mile: when no finishing try could run (time
        # spent, e.g. an iteration 0 that overran), lastmile.close on its open nets for at least
        # last_mile_min_s, however late (it may use the write reserve; OUTPUT already holds the
        # incumbent). The first route skipped its last mile only because a finish follows.
        if cont is not None:
            best, best_card, best_fb, best_it, it = self._judge_branches(branches, cont, best, best_card, best_fb,
                                                                       best_it, it, rows, output, rep)
        nets = sorted({n for sp in unrouted_spots(best_fb.get("drc") or {}) for n in sp.nets})
        if (o["finish"] and not finished and not best_card.clean and nets and best_card.checked.get("drc", True)
                and hasattr(st, "close_open")):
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
        self.log(f"stop: {stop}; final {best_card.unconnected} unconnected, {best_card.errors} errors, physics "
                 f"{best_card.physics:.3f}; {rep['accepted']} of {len(rows) - 1} iterations kept ({rep['seconds']}s)")
        return rep
