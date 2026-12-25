# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The elastic loop: seed, then plan <-> relax in small steps until the plan fits, then draw <-> relax.

Seed phase (global): connectivity placement and a full relax; then one fresh plan.

Plan phase (local, many small rounds). Each round relaxes the bodies by at most `trust` mm under only the forces
the current plan justifies: its bands' tension as routed, the standing gaps, overlap and containment (no global
re-optimisation, no discrete moves), then re-plans warm (`plan(prev=...)`), which keeps every band whose route
still threads. The trust radius follows the planner's own report: when more than CHURN_HI of the bands had to be
searched again the step was too long for the plan to follow and trust shrinks; when almost none were, it grows. A band
that had no route before the step and has none after it is searched every round and says nothing about the step.

Pressure has a memory that rides with the bodies (`relax.Gaps`): every loaded gap of every plan becomes a standing
minimum separation between the two features around it (need = span - usable width + load), so a gap that had to
open stays open and tension cannot squeeze it shut again. Pushes (crossings, drawer failures) join the same store.

Draw phase: once overflow is under DRAW_FLOOR and crossings at most DRAW_CROSSINGS (or the plan phase's share of
the budget is spent, or it stalls), the drawer runs each round; its failures come back as pushes and the same
small-step rule moves the bodies before the next warm plan and drawing.

Legality: the relaxation can end with bodies wedged into each other. After the seed, before the draw phase and after
it, `settle` hands such poses to the placer's own legaliser (haslam.elastic.settle), and the plan follows warm.

Ground: `ground` is a SPEC of haslam.elastic.grounds ('none': no scheme, 'auto': chosen per board), applied to the
design before the seed; its hooks act inside the planner, relax, drawer and writer, and `ground_finish` runs once on
the final drawing. The report carries `ground` (what was chosen and why, each scheme's read-out).

Budget: `budget` seconds on the run's clock (haslam.budget: counted work under HASLAM_BUDGET=work, so the same budget
buys the same work on any host; default SECONDS_PER_PART per part). Of what is left after the seed: the plan phase
ends at PLAN_SHARE, the draw phase at 1 - FINISH_SHARE, and the finish (negotiate) has everything left until the
budget's end, so a phase that stops early leaves its time to the next. `deadline` (same clock) caps the end: the
caller's share of a larger budget (__main__ keeps the bridge's). Early exit when solved. The best state seen is
always returned.
"""
from __future__ import annotations

import math
import os
import time

from haslam import budget as clock

from . import plan as planner
from . import realise as drawer
from . import relax

SECONDS_PER_PART = 3.0   # default budget: 5 minutes per 100 parts
PLAN_SHARE = 0.6         # of the budget left after the seed: the plan phase's end
FINISH_SHARE = 0.25      # of the budget left after the seed kept for the finish at least (the draw phase ends there)
TRUST0 = 0.25            # mm per round: a warm plan keeps ~90 % of bands at this step (obd-solar)
TRUST_MIN, TRUST_MAX = 0.03, 2.0
CHURN_HI = 0.10          # share of bands searched again above which the step was too long
CHURN_LO = 0.03          # below which it could be longer
DRAW_FLOOR = 0.5         # mm of overflow under which the drawer gets its turn
DRAW_CROSSINGS = 2
PATIENCE = 10            # small rounds without a new best before the plan phase gives up
DRAW_PATIENCE = 4


def poses(design):
    return [(b.x, b.y, b.theta, b.side) for b in design.bodies]


def restore(design, snap):
    for b, (x, y, t, s) in zip(design.bodies, snap):
        b.x, b.y, b.theta, b.side = x, y, t, s


def illegal(design):
    """Placement violations that a move could fix: those involving at least one movable body. A fixed part that
    overhangs the edge (a connector, a mounting hole on the outline) is the design's choice, not ours. What
    `relax.legal` suspects is confirmed by the placer's exact check, which knows what KiCad allows (a courtyard past
    the edge, courtyards on opposite sides); copper of modules and via slots, unknown to it, stands as suspected."""
    B = design.bodies
    out = [it for it in relax.legal(design) if not B[it[1]].fixed or (it[2] >= 0 and not B[it[2]].fixed)]
    if out and _on_file(design) and not any(k == "copper" and (B[a].copper or (b >= 0 and B[b].copper))
                                            for k, a, b, _ in out):
        from . import settle
        if not settle.findings(design):
            return []
    return out


def _on_file(design):
    """The design came from a board file (io.load), which the placer's check needs."""
    return bool(design.source and design.uuids and os.path.exists(design.source))


def _settle(design, seconds, rep, where, seed, log):
    """Legalise the poses with the placer's repair when its check finds something. True when bodies moved."""
    if not _on_file(design):
        return False
    from . import settle
    with clock.span("elastic.settle"):
        r = settle.settle(design, seconds, seed=seed, log=log)
    if r["before"]:
        rep.setdefault("settle", []).append(dict(where=where, **r))
    return bool(r["moved"])


def redraw(design, plan, seed=0):
    """Plan warm from `plan` at the design's present poses and draw it: (plan, drawn)."""
    with clock.span("elastic.plan"):
        plan = planner.plan(design, prev=plan, seed=seed)
    with clock.span("elastic.draw"):
        return plan, drawer.realise(design, plan)


def _pitch(design):
    """Room one same-layer crossing costs to undo: a via and its clearance (mean over nets)."""
    nets = list(design.nets.values())
    return sum(n.via_size + n.clearance for n in nets) / len(nets) if nets else 1.0


def _plan_key(s, legal, pitch):
    """Lower is better: illegal, unrouted bands, driven overflow (gaps a move should open, `relax.portal_kinds`)
    plus crossings priced as via pitches (mm), then length, then the return cost (_return_cost) as a tie-break only:
    the ground field already prices the bands, so adding it to length would count it twice."""
    bad = s.get("driven", 0.0) + pitch * s.get("crossings", 0)
    return (not legal, s.get("unrouted", 0), round(bad, 3), round(s.get("length", 0.0), 1),
            round(s.get("return_cost_mm", 0.), 1))


class CandidateCost:
    """Compare the soft costs under the same scales and feedback at every pose in a phase."""

    def __init__(self, pitch):
        self.pitch = pitch
        self.feedback = relax.Gaps()
        self.congested = set()
        self.scales = {}

    def note(self, design, pushes, congested=()):
        # These gaps travel with their bodies. The relaxer's working gaps decay and include unrelated plan pressure.
        self.feedback.from_pushes(design, pushes)
        self.congested.update(congested)

    def score(self, design, phase, routing_mm, plan=None):
        phys = getattr(design, "physics", None)
        if phys is not None:
            clock.charge("el_phys_delta", 1)
        physics = phys.drive_total(design) if phys is not None else 0.0
        gaps, short_mm = self.feedback.short(design)
        congested_mm = 0.0
        if self.congested and plan is not None:
            affected = [b for b in plan.bands if b.net in self.congested]
            portals = {i for b in affected if b.routed for _, leg in b.legs for i in leg}
            # Charge each contested portal once, even when the probe implicated several bands through it.
            congested_mm = sum(plan.portals[i].over for i in sorted(portals))
            congested_mm += self.pitch * sum(not b.routed for b in affected)
        costs = dict(routing=routing_mm, physics=physics, fanout=short_mm + congested_mm)
        floors = dict(routing=self.pitch, physics=1.0, fanout=self.pitch)
        scales = self.scales.setdefault(phase, {k: max(floors[k], v) for k, v in costs.items()})
        # Bound each term to one vote. A poor congestion estimate cannot drown out geometry seen by the probe.
        cost = sum(v / (v + scales[k]) for k, v in costs.items())
        return round(cost, 6), dict(routing_mm=round(routing_mm, 4), physics=round(physics, 4),
                                     fanout_mm=round(short_mm, 4), fanout_gaps=gaps,
                                     fanout_congestion_mm=round(congested_mm, 4), cost=round(cost, 6))


def _fits(s, legal):
    return legal and s.get("driven", 0.0) <= 1e-6 and not s.get("crossings", 0) and not s.get("unrouted", 0)


def _churn(s):
    """Share of bands the planner had to search again (a re-pulled band kept its topology: not churn). `rerouted` holds
    the dirty bands already; a band without a route before and after (`hopeless`) is no churn either."""
    n = s.get("bands", 0) - s.get("hopeless", 0)
    return max(0, s.get("rerouted", 0) - s.get("hopeless", 0)) / max(1, n)


def _return_cost(design, plan):
    """Midpoint integration on the planned paths, one vectorized field query per layer.
    Used only to break ties after legality, connectivity and congestion.
    """
    field = getattr(design, "ground_field", None)
    if field is None:
        return 0.
    import numpy as np
    ground = getattr(design, "ground_nets", None) or set()
    rows = {}
    for band in plan.bands:
        if not band.routed or band.net in ground:
            continue
        for layer, pts in band.path:
            for (x, y), (u, v) in zip(pts, pts[1:]):
                rows.setdefault(layer, []).append(((x + u) / 2, (y + v) / 2, math.hypot(u - x, v - y)))
    cost = 0.
    for layer, values in rows.items():
        x, y, length = np.asarray(values).T
        rate = field(layer, x, y)
        if rate is not None:
            cost += float(length @ np.maximum(0., np.nan_to_num(rate)))
    return cost


def _summarise(design, plan):
    """planner.summary plus the overflow split by gap kind; `driven` is what the loop drives on."""
    s = planner.summary(plan)
    s["return_cost_mm"] = _return_cost(design, plan)
    kinds = relax.portal_kinds(plan)
    split = {}
    for i, k in kinds.items():
        split[k] = split.get(k, 0.0) + plan.portals[i].over
    s["split"] = {k: round(v, 2) for k, v in sorted(split.items())}
    # Charge only the additional shortage in movable channels, never a pad exit.
    s["widening_shortfall_mm"] = sum(
        max(0., plan.portals[i].reserve_mm - max(0., plan.portals[i].length - plan.portals[i].load))
        for i, kind in kinds.items() if kind in relax.DRIVEN)
    s["driven"] = relax.driven_overflow(plan, kinds) + s["widening_shortfall_mm"]
    return s


def _crossing_pushes(design, plan):
    """planner.pressure without the pushes for overfull portals (`Gaps.from_plan` reads those with their kind)."""
    ends = {(tuple(map(float, p.a)), tuple(map(float, p.b))) for p in plan.portals if p.over > 1e-9}
    return [q for q in planner.pressure(design, plan)
            if (tuple(map(float, q.pa)), tuple(map(float, q.pb))) not in ends]


def _adapt(trust, churn):
    if churn > CHURN_HI:
        return max(TRUST_MIN, trust * 0.6)
    if churn < CHURN_LO:
        return min(TRUST_MAX, trust * 1.3)
    return trust


def _name(design, i):
    if i == -2:
        return "via"
    if i == -3:
        return "open"          # mesh.OPEN: a grid vertex in open space, part of a longer gap
    if i < 0:
        return "edge/keep-out"
    b = design.bodies[i]
    return b.name + ("(fixed)" if b.fixed else "")


def floor_report(design, plan, n=8):
    """The largest overfull gaps a move should open (kinds in `relax.DRIVEN`), one row per pair of owners and layer:
    [(over mm, layer, kind, owners, (x, y), portals)]. A fixed owner on both sides means no move can open it."""
    rows = {}
    for i, k in relax.portal_kinds(plan).items():
        if k not in relax.DRIVEN:
            continue
        p = plan.portals[i]
        a, b = int(p.owner_a), int(p.owner_b)
        key = (p.layer, min(a, b), max(a, b))
        r = rows.get(key)
        if r is None:
            rows[key] = [float(p.over), p, 1, k]
        else:
            r[2] += 1
            if p.over > r[0]:
                r[0], r[1] = float(p.over), p
    out = []
    for (layer, a, b), (over, p, cnt, k) in sorted(rows.items(), key=lambda kv: -kv[1][0])[:n]:
        fa = a == -1 or (a >= 0 and design.bodies[a].fixed)
        fb = b == -1 or (b >= 0 and design.bodies[b].fixed)
        mid = ((p.a[0] + p.b[0]) / 2, (p.a[1] + p.b[1]) / 2)
        out.append((round(over, 2), layer, k + (" (both ends fixed)" if fa and fb else ""),
                    f"{_name(design, a)}|{_name(design, b)}", (round(mid[0], 1), round(mid[1], 1)), cnt))
    return out


def run(design, seed=0, budget=None, log=print, deadline=None, step_iters=150, plan_rounds=400, draw_rounds=40,
        decay=0.95, ground=None, finish=None, needs=None, checkpoint=None, score_candidates=False, **_ignored):
    """Place and route `design` in place. Returns (plan, drawn, report). `ground`: a grounds SPEC (None = 'none').
    `finish`: 'negotiate' or 'negotiate+bridge' run negotiate.finish on the final drawing (None / 'none' / 'bridge':
    not here; the bridge is __main__'s, on the written board). A checkpoint can return a report and additional
    placement pushes at the first plan while both poses and routing can still change."""
    t0 = time.time()
    c0 = clock.now()                    # the run's clock: counted work under HASLAM_BUDGET=work, else wall seconds
    if ground is not None:
        from . import grounds
        grounds.apply(design, ground, log=log)
    parts = sum(len(b.refs) for b in design.bodies) or len(design.bodies)
    if budget is None:
        budget = SECONDS_PER_PART * max(parts, 10)
    end = c0 + budget
    if deadline:
        end = min(end, deadline)
    rep = dict(rounds=[], draws=[], budget=budget)
    with clock.span("elastic.seed"):
        relax.seed(design, seed=seed)
        relax.relax(design, seed=seed, final=True)
    if getattr(design, "power_policy", None):
        from . import power
        rep["power_plan"] = power.prepare(design)
    spare = needs["plan"] if needs else max(0.0, end - clock.now())
    _settle(design, spare, rep, "seed", seed, log)
    rep["stage_s"], rep["stops"] = {}, {}
    rep["stage_s"]["seed"] = clock.now() - c0
    left = max(0.0, end - clock.now())
    if needs:
        # split "need" (haslam.budget.stage_need): each phase its own budget from the board's size, set when it starts;
        # none gets what another left, an overrun extends the run (the caller's `budget` is their sum)
        rep["needs"] = {k: round(v, 1) for k, v in needs.items()}
        plan_end = clock.now() + needs["plan"]
        draw_end = None
    else:
        plan_end = clock.now() + PLAN_SHARE * left
        # the finish's share: what the plan and draw phases leave of FINISH_SHARE of the budget after the seed at least
        draw_end = end - FINISH_SHARE * left if finish in ("negotiate", "negotiate+bridge") else end
    c_plan = clock.now()
    log(f"seed: legal {not illegal(design)}, {time.time() - t0:.1f}s, budget {budget:.0f}s "
        + (f"(needs {rep['needs']})" if needs else
           f"(clock: plan until {plan_end - c0:.0f}, draw until {draw_end - c0:.0f}, end {end - c0:.0f})"))
    pitch = _pitch(design)
    scoring = CandidateCost(pitch) if score_candidates else None
    gaps = relax.Gaps(decay=decay)
    trust = TRUST0
    best = None            # (key, poses, plan, summary)
    stall = 0
    plan = None
    t_rel = 0.0
    for it in range(plan_rounds):
        tp = time.time()
        with clock.span("elastic.plan"):
            plan = planner.plan(design, prev=plan, seed=seed)
        s = _summarise(design, plan)
        tp = time.time() - tp
        s["legal"] = not illegal(design)
        churn = _churn(s) if it else 0.0
        if it:
            trust = _adapt(trust, churn)
        gaps.begin()
        gaps.from_plan(design, plan)
        gaps.from_pushes(design, _crossing_pushes(design, plan))
        probe_pushes = []
        if checkpoint is not None and it == 0:
            if plan_rounds <= 1:
                rep["fanout_checkpoint"] = dict(status="skipped", reason="no subsequent plan round")
            else:
                probe_report, probe_pushes = checkpoint(design, plan, max(0.0, plan_end - clock.now()), log)
                rep["fanout_checkpoint"] = probe_report
                gaps.from_pushes(design, probe_pushes)
                if scoring is not None:
                    scoring.note(design, probe_pushes, probe_report.get("congested_nets", ()))
        gaps.end()
        key = _plan_key(s, s["legal"], pitch)
        if scoring is not None:
            cost, s["selection"] = scoring.score(design, "plan", key[2], plan)
            key = (*key[:2], cost, *key[2:])
        better = best is None or key < best[0]
        if better:
            best = (key, poses(design), plan, s)
            stall = 0
        else:
            stall += 1
        s.update(best=better, trust=trust, gaps=len(gaps), plan_s=tp, relax_s=t_rel, t=time.time() - t0)
        rep["rounds"].append({k: v for k, v in s.items() if k not in ("per_layer", "dirty_why")})
        log(f"plan {it}: driven overflow {s['driven']:.2f} mm (all {s.get('overflow', 0):.1f}: "
            + " ".join(f"{k} {v:.1f}" for k, v in s["split"].items()) + f"), crossings "
            f"{s.get('crossings', 0)}, unrouted {s.get('unrouted', 0)}, kept/repulled/rerouted/dirty "
            f"{s.get('kept', '-')}/{s.get('repulled', '-')}/{s.get('rerouted', '-')}/{s.get('dirty', '-')} of "
            f"{s.get('bands', 0)}, length {s.get('length', 0):.0f}"
            f" mm, legal {s['legal']}{', best' if better else ''}, trust {trust:.2f} mm, gaps {len(gaps)}, "
            f"plan {tp:.1f}s relax {t_rel:.1f}s, t {time.time() - t0:.0f}s")
        bs = best[3]
        settled = not bs.get("selection", {}).get("fanout_gaps")
        stop = ("fits" if settled and _fits(bs, not best[0][0]) else
                "drawable" if (settled and not best[0][0] and bs["driven"] <= DRAW_FLOOR and bs.get("crossings", 0) <= DRAW_CROSSINGS
                               and not bs.get("unrouted", 0)) else
                "patience" if stall >= PATIENCE else "clock" if clock.now() > plan_end else
                "rounds" if it == plan_rounds - 1 else None)
        if stop and not (probe_pushes and clock.now() < plan_end):
            rep["stops"]["plan"] = stop
            break
        before_feedback = poses(design) if probe_pushes else None
        tr = time.time()
        short0 = gaps.short(design)
        with clock.span("elastic.relax"):
            relax.relax(design, plan=plan, gaps=gaps, trust=trust, seed=seed + it + 1, iters=step_iters, final=True)
        t_rel = time.time() - tr
        if before_feedback is not None:
            rep["fanout_checkpoint"]["relaxed"] = True
            rep["fanout_checkpoint"]["moved_bodies"] = sum(a != b for a, b in zip(before_feedback, poses(design)))
        short1 = gaps.short(design)
        log(f"  relax: gaps short {short0[0]} ({short0[1]:.1f} mm) -> {short1[0]} ({short1[1]:.1f} mm)")
    bs = best[3]
    if scoring is not None:
        rep["selected_plan_round"] = max(i for i, row in enumerate(rep["rounds"]) if row["best"])
    log(f"plan phase: best driven overflow {bs['driven']:.2f} mm (all {bs.get('overflow', 0):.1f}), crossings "
        f"{bs.get('crossings', 0)}, "
        f"unrouted {bs.get('unrouted', 0)}, {len(rep['rounds'])} rounds, {time.time() - t0:.0f}s")
    if bs["driven"] > 1e-6:
        for row in floor_report(design, best[2]):
            log(f"  overfull {row[0]:.2f} mm {row[1]} {row[2]} {row[3]} at {row[4]} ({row[5]} portals)")
    rep["floor"] = floor_report(design, best[2])
    rep["stage_s"]["plan"] = clock.now() - c_plan
    c_draw = clock.now()
    if needs:
        draw_end = c_draw + needs["draw"]
    # the draw phase continues from the best plan, at its poses
    restore(design, best[1])
    plan = best[2]
    if _settle(design, needs["draw"] if needs else max(0.0, draw_end - clock.now()), rep, "draw", seed, log):
        with clock.span("elastic.plan"):
            plan = planner.plan(design, prev=plan, seed=seed)
    bestd = None
    stall = 0
    t_rel = 0.0
    for it in range(draw_rounds):
        td = time.time()
        with clock.span("elastic.draw"):
            drawn = drawer.realise(design, plan)
        st = drawer.stats(drawn, plan)
        bad = drawer.check(design, drawn)
        td = time.time() - td
        st["violations"] = len(bad)
        legal = not illegal(design)
        key = (not legal, len(drawn.failed), len(bad), round(plan.overflow(), 3))
        if scoring is not None:
            cost, st["selection"] = scoring.score(design, "draw", key[-1], plan)
            key = (*key[:3], cost, key[-1])
        better = bestd is None or key < bestd[0]
        if better:
            bestd = (key, poses(design), plan, drawn, st)
            stall = 0
        else:
            stall += 1
        st.update(best=better, trust=trust, overflow=plan.overflow(), draw_s=td, relax_s=t_rel,
                  t=time.time() - t0)
        rep["draws"].append(st)
        log(f"draw {it}: drawn {st.get('drawn')}, failed {st.get('failed')}, own-check violations {len(bad)}, "
            f"plan overflow {plan.overflow():.2f} mm, legal {legal}{', best' if better else ''}, trust {trust:.2f} mm,"
            f" draw {td:.1f}s, t {time.time() - t0:.0f}s")
        settled = not bestd[4].get("selection", {}).get("fanout_gaps")
        stop = ("drawn" if settled and not bestd[3].failed else "patience" if stall >= DRAW_PATIENCE else
                "clock" if clock.now() > draw_end else "rounds" if it == draw_rounds - 1 else None)
        if stop:
            rep["stops"]["draw"] = stop
            break
        gaps.begin()
        gaps.from_plan(design, plan)
        gaps.from_pushes(design, list(drawn.pushes) + _crossing_pushes(design, plan))
        gaps.end()
        tr = time.time()
        with clock.span("elastic.relax"):
            relax.relax(design, plan=plan, gaps=gaps, trust=trust, seed=seed + 1000 + it, iters=step_iters,
                        final=True)
        t_rel = time.time() - tr
        with clock.span("elastic.plan"):
            plan = planner.plan(design, prev=plan, seed=seed)
        trust = _adapt(trust, _churn(planner.summary(plan)))
    restore(design, bestd[1])
    if scoring is not None:
        rep["selected_draw_round"] = max(i for i, row in enumerate(rep["draws"]) if row["best"])
    plan, drawn = bestd[2], bestd[3]
    if _settle(design, needs["draw"] if needs else max(0.0, end - clock.now()), rep, "drawn", seed, log):
        plan, drawn = redraw(design, plan, seed)
        log(f"redrawn at the settled poses: failed {len(drawn.failed)}")
    # ---- finish hook (negotiate.py): negotiated rip-up and reroute of what the drawer left open --------------
    if finish in ("negotiate", "negotiate+bridge"):           # 'bridge' runs on the written board (__main__)
        from . import negotiate
        rep["stage_s"]["draw"] = clock.now() - c_draw
        # split "need": the finish's own budget; else what is left of the budget (at least the finish's share)
        fb = needs["finish"] if needs else end - clock.now()
        c_fin = clock.now()
        with clock.span("elastic.finish"):
            drawn = negotiate.finish(design, plan, drawn, fb, log=log)
        rep["finish"] = getattr(drawn, "finish", None)
        rep["stage_s"]["finish"] = clock.now() - c_fin
        fr = rep["finish"] or {}
        rep["stops"]["finish"] = ("closed" if not fr.get("open_after") else
                                  "clock" if rep["stage_s"]["finish"] >= 0.98 * fb else "settled")
    # ---- end finish hook
    fin = getattr(design, "ground_finish", None)        # ground hook: once, on the final drawing
    if fin is not None:
        rep["ground_finish"] = fin(design, drawn)
    if getattr(design, "ground_schemes", None) is not None:
        from . import grounds
        rep["ground"] = grounds.report(design)
        rep["ground"]["drawn"] = getattr(drawn, "ground", None)
    rep["seconds"] = time.time() - t0
    rep["final"] = dict(failed=len(drawn.failed), bands=len(plan.bands), overflow=plan.overflow())
    log(f"done: failed {len(drawn.failed)} of {len(plan.bands)} bands, plan overflow {plan.overflow():.2f} mm, "
        f"{rep['seconds']:.0f}s")
    return plan, drawn, rep
