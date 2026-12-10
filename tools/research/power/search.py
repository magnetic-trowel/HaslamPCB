# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PST15 search (docs/topics/architecture/power-stage-human-parity.md): constrained multi-objective search over a stage's
knobs (haslam.stage.cells member knobs + haslam.stage.copper settings), every trial judged by the full evaluator.

    search.py OUT_DIR BOARD [--context free|human] [--cells ID] [--trials 60] [--batch 4] [--human-from P0.jsonl]

Two contexts (--context; the Pareto file records which):

- free (default; the mode a new design's stage modules are built from): the stage synthesized alone
  (haslam.stage.alone): only the cell's members, the board's stackup and rules, on a blank outline no stage can reach
  (alone.reach), fitted around the posed members before each trial's copper is drawn (alone.fit_bounds). Nothing of
  the board's layout enters: no other part is an obstacle, no outside copper is in the watts, no board demand prices
  the area, and every limit is capped at 1 (no yardstick term). The evaluator is the same; its facts are the cell's
  (--facts) plus the output port (alone.port_facts). What a stage alone cannot be judged on is taken out and named
  (terms.alone_view: junction temperature and the parts' temperature loss need the board's copper as heat sink), and
  the heat knobs, whose effect only that would show, are not searched. `resources` is the area the stage takes,
  summed over the copper layers (taken_l of haslam.stage.resources, in the Pareto members per layer; named "area" in
  the Pareto file): the demand-weighted price of that area is applied later, by the placer on the real board. Every
  Pareto member lists the limits it exceeds and by how much; none is dropped for exceeding one. The file also keeps
  the best members of each port-direction class (where VIN enters and VOUT leaves, read from the synthesized stage),
  and says which classes the budget left empty.
- human (the parity study, PST15): the search runs on the board's human layout with only the stage replaced: the
  other parts are the obstacles, the board's outside copper is in the watts, its routing demand prices `resources`,
  and a limit the human stage already exceeds is capped at the human's value (max(1, yardstick u)).

--transplant-from FREE_DIR (human context, no search): the context-free search's chosen stage of each cell (its
lowest-watts feasible Pareto member, else its best_margin stage) put on the human board: its member poses, legalized
there (cells.legalize, as a library template's), its copper synthesized again from its knobs, judged by the full
evaluator on that board: OUT_DIR/<board>.<cell>.transplant.json. The yardstick comparison then stays on one board.

Per cell: an Optuna study (multi-objective TPE with a constraints function; NSGA-II with --sampler nsga2) over
KNOBS. A trial: knobs -> member poses (cells.poses) -> board written through pcbnew -> stage copper
(copper.synthesize) -> KiCad DRC -> resource account (haslam.stage.resources) -> full evaluator
(haslam.excite.evaluate). Objectives (all minimised; --objectives picks them, in this order):

- watts: layout watts (haslam.stage.terms.cost_W; thermal effects enter through it);
- emission: the worst emission-side u among cable CM and supply noise (radiated needs the wideband evaluator);
- resources: human context: mm^2 of other nets' routing the stage is expected to displace on all copper layers
  (pours, tracks, every via on every layer it passes, member pads, each grown by KiCad's clearance; weighted by the
  board's own routing demand there: haslam.stage.resources); free context: the same area unweighted, summed over
  the layers (there is no board demand to weigh it by); exact already at quote fidelity;
- limits: overshoot, pickup, the switch node's capacitive edge coupling into its neighbours (coupling.edge: every
  victim beside it, supply pins included, and its ground bounce) and junction temperature as one graded cost, not a gate: the evaluator's own price of a
  limit ratio (haslam.excite.harm: phi(u) = u to the bound, u + 4 (u - 1)^2 beyond; the mean of the worst fifth of the
  operating corners), haslam.stage.terms.graded. A stage at u = 1.05 is a little worse than one at 0.95, not
  infeasible; each record keeps every limit's u (typ, worst), its price and the share of corners above 1. No rate
  from this price to watts exists (haslam.intent prices u only where a board's intent gives a rate), so watts and
  limits stay two objectives. No yardstick enters it in either context.
- margin (optional, the parity study's reading; not a default objective): the binding limit, max of u / max(1,
  yardstick u), with the constraint that it stays <= 1 + tol. It folds three limits into the worst one and takes the
  human's value as a cap; kept only to reproduce the stored searches.

Constraints (legal when <= 0): geometry only: every member placed, DRC no worse than the board as given
(unconnected, error types; free context: the stage's own nets fully connected and no error). (With the optional
"margin" objective, also every limit not above max(1, yardstick).) The Pareto output flags members that dominate the
yardstick on every objective (PST10's parity reading); no knee or scalarisation is applied (the objectives are in
different physical units and no rate between them is measured).
The search starts at cells.DEFAULT and the copper defaults; never at the human poses. `batch` trials run in parallel
worker processes (each holds one board evaluation in memory: declare --mem accordingly).

Output: OUT_DIR/<board>.<cell>.trials.jsonl (one line per trial), OUT_DIR/<board>.<cell>.pareto.json, and the Pareto
members' boards. Optuna is imported from PYTHONPATH (installed apart from the evaluator's venv).

    search.py OUT_DIR BOARD --rerank-from DIR [--objectives ...]

re-ranks the judged trials a search stored in DIR (no new evaluation): their resource account on the stored boards,
the margin from their limit u, and the Pareto set under watts + emission against the one under --objectives
(OUT_DIR/<board>.<cell>.rerank.json).
"""
import argparse
import hashlib
import json
import math
import os
import re
import shutil
import sys
import tempfile
import signal
import time
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


class _Stopped(Exception):
    """SIGTERM during a search: stop asking for trials, write what is judged."""


STOPPED = [False]
SEARCHING = [False]       # inside a cell's trial rounds: a SIGTERM there ends the rounds (elsewhere it only marks)


def _on_term(signum, frame):
    STOPPED[0] = True
    if SEARCHING[0]:
        SEARCHING[0] = False
        raise _Stopped()

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))
COPPER_KNOBS = {"margin": (0.5, 2.0), "sw_scale": (1.0, 2.5), "n_vias": (2, 16), "bias": (-1.0, 1.0),
                # PST14 vendor rule as a knob (the search decides whether it pays): no ground pour under the inductor
                "rule_no_gnd_under_ind": (0, 1),
                # how far the other stage nets' pours keep from the switch node's corridor, in units of the dielectric
                # height under the stage layer (haslam.stage.copper.sw_gap_mm: [0, 1] spans the side coupling's whole
                # fall). The evaluator's cost decides it: a wider gap lowers C_sw (loss.swnode) and the edge coupled
                # into the pours' nets (coupling.edge), a narrower one keeps pour for the loop and feeds (loss.loop,
                # loss.copper). It replaced the vendor rule's band around the switch-node pads (rule_sw_band_mm, still
                # read from stored trials). Internal: no intent key, brief field or flag names it
                "sw_gap_h": (0.0, 1.0)}
EMISSION = ("cable_cm", "supply")
OTHER = ("overshoot", "pickup", "coupling", "temp.junction")
OBJECTIVES = ("watts", "emission", "resources", "limits")   # the study's default objectives
KNOWN_OBJECTIVES = OBJECTIVES + ("margin",)                # "margin": the binding limit against the yardstick (parity study)
UNKNOWN = 1e3           # an objective not known at a trial's fidelity: never preferred
FAILED = dict(watts=1e3, emission=1e6, resources=1e6, margin=1e6, limits=1e6)   # a trial with no legal stage


def margin_u(u, ref, keys=OTHER):
    """The binding limit: max over `keys` of u / max(1, yardstick u) (0 without any): <= 1 + tol is feasible (the
    constraint _limits_ok); lower is more margin."""
    return max([0.0] + [u[k] / max(1.0, ref.get(k, 0.0)) for k in keys if k in u and u[k] is not None])


def objective_values(rec, objectives, fit=None):
    """(values, constraints, fidelity) of a trial record for the study: full evaluation, quote only (watts from the
    space-mapping fit, resources exact, emission and margin unknown) or failed."""
    res = study_resources(rec)
    if rec.get("fidelity") == "full" and rec.get("cost_W") is not None:
        got = dict(watts=rec["cost_W"], emission=rec["emission_u"], margin=rec.get("margin_u", UNKNOWN),
                   limits=rec.get("limit_price", UNKNOWN), resources=FAILED["resources"] if res is None else res)
        # only geometric legality is a constraint. A limit is a graded objective ("limits"), never a gate; with the
        # "margin" objective (the parity study's) the yardstick cap stays a constraint as it was
        cons = [float(rec["drc_excess"]), float(rec.get("other_excess", 0.0)) if "margin" in objectives else 0.0]
        return [got[o] for o in objectives], cons, "full"
    if rec.get("quote_W") is not None:
        est = math.exp(fit[0] + fit[1] * math.log(rec["quote_W"])) if fit else rec["quote_W"]
        rec["cost_est_W"] = est
        got = dict(watts=est, emission=UNKNOWN, margin=UNKNOWN, limits=UNKNOWN,
                   resources=FAILED["resources"] if res is None else res)
        return [got[o] for o in objectives], [0.0, 0.0], "quote"
    return [FAILED[o] for o in objectives], [float(rec.get("drc_excess", 1.0) or 1.0), 1.0], "none"


FREE_OBJECTIVE = {"resources": "area"}     # the Pareto file's name for the resources objective of a context-free search


def study_resources(rec):
    """The study's `resources` value of a trial: displaced routing (objective_mm2) where the board gives a demand, else
    (a stage alone) the area taken on all copper layers (area_taken_mm2). Never stored back under the other's name."""
    r = rec.get("resources") or {}
    return r.get("objective_mm2") if r.get("objective_mm2") is not None else r.get("area_taken_mm2")


def nondominated(points):
    """Indices of the points (tuples, all minimised) no other point dominates."""
    out = []
    for i, p in enumerate(points):
        if not any(all(a <= b for a, b in zip(q, p)) and any(a < b for a, b in zip(q, p))
                   for j, q in enumerate(points) if j != i):
            out.append(i)
    return out


def dominates(vals, ref, objectives, tol=0.0):
    """True when `vals` is no worse than `ref` on every objective (emission and margin within the relative tol);
    None when the reference lacks one."""
    if any(ref.get(o) is None for o in objectives):
        return None
    return all(vals[o] <= ref[o] * (1 + (tol if o in ("emission", "margin") else 0.0)) for o in objectives)


def yardstick_values(ref, resources=None):
    """The human stage's objective values from its scoreboard row (and its resource account, if made)."""
    u = ref.get("limit_u") or {}
    from haslam.stage import terms as T
    return dict(watts=T.cost_W(ref) if ref else None,           # its stored terms under the current K_DEV
                emission=max([u[k] for k in EMISSION if u.get(k) is not None] + [0.0]) if u else None,
                margin=margin_u(u, u) if u else None,
                resources=None if resources is None else resources.get("objective_mm2"))


_INPUT = {}


def _input_board(src):
    """The board as given, loaded once per worker process (stage items are what a trial board adds to it)."""
    if src not in _INPUT:
        from haslam.board.kicad_file import load
        _INPUT[src] = load(src)
    return _INPUT[src]


def stage_resources(board_path, src, cell, fills=None):
    """haslam.stage.resources account of the stage on `board_path` (against the input board `src`): (summary, full)."""
    from haslam.board.kicad_file import load
    from haslam.stage import resources as RS
    acc = RS.of_trial(load(board_path), _input_board(src), cell, fills=fills)
    return RS.summary(acc), acc


def _limits_ok(u, ref, keys, tol):
    return max([0.0] + [u.get(k, 0.0) - max(1.0, ref.get(k, 0.0)) * (1 + tol) for k in keys if k in u])


_UUID_RE = re.compile(rb"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}")


def _file_digest(path):
    """The digest of a board file with its uuids left out: a uuid KiCad gave an item at random (one written without
    any) does not change the seed of what is written from it."""
    try:
        return hashlib.sha256(_UUID_RE.sub(b"", Path(path).read_bytes())).hexdigest()
    except (OSError, TypeError):
        return None


def trial_stage(args):
    """Phase 1 of a trial in a worker: knobs -> poses -> copper -> DRC -> cell quote (seconds, no full evaluation).
    The items it writes take uuids seeded by the trial's input (the board's bytes, the cell, the knobs, the fixed poses,
    the facts and the target board's bytes), so the same trial gives the same board whatever process runs it."""
    from haslam.route.critical_write import seeded_uuids, uuid_seed
    target = args[9] if len(args) > 9 else None
    seed = uuid_seed(_file_digest(args[0]), args[1], args[2], args[5] if len(args) > 5 else None,
                     args[7] if len(args) > 7 else None, bool(args[8]) if len(args) > 8 else False,
                     _file_digest(target) if target else None)
    with seeded_uuids(seed):
        return _trial_stage(args)


def _trial_stage(args):
    (src, cell, knobs, work, ref_drc) = args[:5]
    fixed_poses = args[5] if len(args) > 5 else None
    ref_drc_path = args[6] if len(args) > 6 else None
    facts = args[7] if len(args) > 7 else None      # --facts: the operating facts the evaluator is given, or None
    free = bool(args[8]) if len(args) > 8 else False   # --context free: `src` is the stage alone (haslam.stage.alone)
    target = args[9] if len(args) > 9 else None       # free: the board the stage is for (its outline, its locked parts)
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.excite.cellquote import quote_cells
    from haslam.stage import cells as C
    from haslam.stage import terms as T
    from haslam.stage.copper import _net_pads, region_of, stage_info, synthesize
    from p2_stage import drc_counts
    rec = dict(cell=cell["id"], knobs=knobs)
    t0 = time.time()
    try:
        b = load(src)
        info = stage_info(b, cell)
        fills = _fills(src)                     # other nets' pours by their KiCad fill, not their outline
        if fixed_poses is not None:              # a library stage: its poses, legalized by the stage's own scene
            poses, notes = legalize_poses(b, cell, info, fixed_poses, fills=fills, margin=knobs.get("margin"))
        else:
            poses, notes = C.poses(b, cell, info, {k: knobs[k] for k in C.KNOBS}, fills=fills,
                                   via_in_pad=knobs.get("_via_in_pad"), facts=facts, margin=knobs.get("margin"),
                                   bootstrap=bool(knobs.get("_escapes")),    # --escapes: the bootstrap cap by role
                                   driven=bool(knobs.get("_driven")))   # switches a controller drives: at its pins
        rec["unplaced"] = notes["unplaced"]
        if notes["unplaced"]:                    # a member without a legal pose: infeasible, decided before synthesis
            rec["drc_excess"] = 10 * len(notes["unplaced"])
            rec["stage_s"] = round(time.time() - t0, 1)
            return rec
        work = Path(work)
        work.mkdir(parents=True, exist_ok=True)
        pb = work / "poses.kicad_pcb"
        pcbnew_io.write_poses(src, str(pb), poses)
        from p2_stage import with_project
        with_project(pb)
        bp = load(pb)
        if free:      # the blank outline fitted around the posed members: no constraint on the copper drawn next
            from haslam.stage import alone as AL
            rec["outline"] = [round(v, 3) for v in AL.fit_bounds(bp, cell, knobs["margin"], knobs.get("spread_mm", 0.0))]
            cap = knobs.get("_outline_cap")
            if cap:
                # an adaptive retry (below): the outline capped to the target's free rectangle, in the orientation that
                # keeps most of it, never below the members' hull grown by what the synthesis needs at an edge (edge
                # clearance, one copper clearance, a via): the copper is drawn for the room the board has
                from haslam.stage.copper import _via_spec, net_clearance, region_of as _reg
                info_ = stage_info(bp, cell)
                hx0, hy0, hx1, hy1 = _reg(bp, info_, 0.0).bounds
                edge = float(getattr(bp.rules, "edge_clearance", 0.0) or 0.0) if bp.rules else 0.0
                need = edge + net_clearance(bp, info_["gnd"]) + _via_spec(bp, info_["gnd"])[0]
                ox0, oy0, ox1, oy1 = rec["outline"]
                W, H = ox1 - ox0, oy1 - oy0
                cw, ch = max(((min(W, a), min(H, b)) for a, b in (cap, cap[::-1])), key=lambda d: d[0] * d[1])
                cx, cy = (hx0 + hx1) / 2, (hy0 + hy1) / 2
                nx0, nx1 = min(hx0 - need, cx - cw / 2), max(hx1 + need, cx + cw / 2)
                ny0, ny1 = min(hy0 - need, cy - ch / 2), max(hy1 + need, cy + ch / 2)
                rec["outline_cap"] = dict(room_rect_mm=[round(v, 2) for v in cap], was=rec["outline"])
                rec["outline"] = [round(max(ox0, nx0), 3), round(max(oy0, ny0), 3),
                                  round(min(ox1, nx1), 3), round(min(oy1, ny1), 3)]
            AL.set_outline(pb, rec["outline"])
            bp = load(pb)
            if target:
                # the room the board the stage is for gives it (its outline less what it fixes): a stage whose parts
                # cannot sit in it at any pose is not drawn; how far it misses is the constraint, so the search is
                # steered towards stages that fit and not only told no afterwards (fits_target checks the drawn one)
                rec["room"] = room_excess(bp, target, h=0.1, bound=True)
                if rec["room"]["excess_mm2"] > 0.0:
                    rec["drc_excess"] = 1.0 + rec["room"]["excess_mm2"]
                    rec["stage_s"] = round(time.time() - t0, 1)
                    return rec
        infop = stage_info(bp, cell)
        sw_pads = _net_pads(bp, infop, infop["sw"], region_of(bp, infop, 2.0))
        sw0 = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads] or [1.0])
        dst = work / "cand.kicad_pcb"
        with_project(dst)                         # the repair loop's own DRCs judge with the board's rules
        w = {infop["gnd"]: knobs["bias"], infop["vin"]: -knobs["bias"]} if knobs["bias"] else {}
        rules = {}
        if int(knobs.get("rule_no_gnd_under_ind", 0)):
            rules["no_gnd_under_inductor"] = {}
        if float(knobs.get("rule_sw_band_mm", 0.0)) > 0.25:
            rules["no_gnd_around_sw"] = dict(width=float(knobs["rule_sw_band_mm"]))
        ko = None
        if rules:
            from haslam.stage.emission import rule_keepouts
            ko = rule_keepouts(bp, cell, rules)
        rec["rules"] = rules
        from haslam.stage.copper import sw_gap_mm
        rec["sw_gap_mm"] = sw_gap_mm(bp, infop, knobs.get("sw_gap_h"))
        rec["synth"] = synthesize(pb, dst, cell, margin=knobs["margin"], sw_width=sw0 * knobs["sw_scale"],
                                  n_vias=int(knobs["n_vias"]), weights=w, board=bp, keepouts=ko,
                                  sw_gap=rec["sw_gap_mm"],
                                  n_thermal_vias=int(knobs.get("n_thermal_vias", 0)),
                                  spread_mm=float(knobs.get("spread_mm", 0.0)),
                                  ep_connect=EP_CONNECT[int(knobs.get("ep_connect_i", 0))],
                                  repair=bool(ref_drc_path), reference_drc=ref_drc_path,
                                  via_in_pad=knobs.get("_via_in_pad"),
                                  escapes=knobs.get("_escapes"),      # --escapes: room kept for the signal pads
                                  allow_human_copper=False)  # a new design has no human copper to fall back on
        d = drc_counts(dst, work / "cand.drc.json")
        new_err = {t: v - ref_drc["errors"].get(t, 0) for t, v in d["errors"].items() if v > ref_drc["errors"].get(t, 0)}
        rec["drc"] = dict(unconnected=d["unconnected"], new_errors=new_err)
        rec["warnings"] = (rec["synth"] or {}).get("warnings") or []
        rec["drc_excess"] = max(0, d["unconnected"] - ref_drc["unconnected"]) + sum(new_err.values())
        if knobs.get("_escapes"):                # a signal pad that can no longer be connected: geometry, not a price
            rec["walled"] = (rec["synth"] or {}).get("walled") or []
            rec["escapes"] = (rec["synth"] or {}).get("escapes") or []
            soft_ = set((knobs.get("_escapes") or {}).get("soft") or ()) if isinstance(knobs.get("_escapes"), dict) else set()
            rec["drc_excess"] += sum(len(x["missing"]) for x in rec["walled"] if x["net"] not in soft_)
        if free and target and rec["drc_excess"] == 0:
            # a stage that has no legal pose on the board it is for cannot be held there: geometry, as DRC
            try:
                rec["fit"] = fits_target(dst, cell["id"], target, knobs, rec.get("synth"))
                if not rec["fit"]["fits"]:
                    # how far it misses, the drawn pours included: the search is steered by it
                    rec["room_drawn"] = room_excess(load(dst), target)
                    rec["drc_excess"] += 1 + rec["room_drawn"]["excess_mm2"]
                    # adaptive: only a drawn stage that misses its board is drawn once more, inside the target's free
                    # rectangle; it replaces this one if it fits or misses by less. A stage that fits is never redrawn
                    rect = target_rect(target, bp.footprints[0].side if bp.footprints else "F",
                                       "F.Cu" if not bp.footprints or bp.footprints[0].side == "F" else "B.Cu")
                    if rect and not knobs.get("_outline_cap") and rec["room_drawn"]["excess_mm2"] > 0:
                        rk = trial_stage((src, cell, dict(knobs, _outline_cap=list(rect)), str(Path(work) / "capped"),
                                          ref_drc) + tuple(args[5:]))
                        rec["capped_try"] = dict(fits=(rk.get("fit") or {}).get("fits"), drc_excess=rk.get("drc_excess"),
                                                 miss_mm2=(rk.get("room_drawn") or {}).get("excess_mm2"))
                        if rk.get("drc_excess") is not None and rk["drc_excess"] < rec["drc_excess"]:
                            rk["uncapped"] = dict(drc_excess=rec["drc_excess"], miss_mm2=rec["room_drawn"]["excess_mm2"])
                            return rk
            except Exception as e:  # noqa: BLE001 - reported; the trial is not judged on it
                rec["fit_error"] = f"{type(e).__name__}: {e}"[:300]
        rec["board"] = str(dst)
        rec["drc_path"] = str(work / "cand.drc.json")
        if rec["drc_excess"] == 0:
            try:                                 # where the stage takes its input and gives its output, as drawn
                from haslam.stage import alone as AL_
                rec["ports"] = AL_.port_geometry(load(dst), cell, knobs["margin"])
            except Exception as e:  # noqa: BLE001
                rec["ports_error"] = f"{type(e).__name__}: {e}"[:300]
        if rec["drc_excess"] == 0:
            try:                                 # geometry only: exact at every fidelity
                rec["resources"], acc = stage_resources(dst, src, cell, fills=fills)
                rec["resources"]["layers"] = acc["layers"]
                # two different quantities, never under one name: objective_mm2 is haslam.stage.resources' unit (mm^2 of
                # other nets' routing displaced, by the board's RUDY demand; what a placer multiplies its exchange rate
                # with); area_taken_mm2 is plain copper area. A stage alone has no board demand: objective_mm2 is None
                rec["resources"]["area_taken_mm2"] = round(sum(rec["resources"]["taken_mm2"].values()), 3)
                if free:
                    rec["resources"]["objective_mm2"] = rec["resources"]["routing_mm2"] = None
            except Exception as e:  # noqa: BLE001
                rec["resources_error"] = f"{type(e).__name__}: {e}"[:300]
            rows = quote_cells(str(dst), intent=facts, drc=rec["drc_path"], log=lambda *a: None, only=[cell["id"]])
            r = next((x for x in rows if T._is_cell(x.get("source"), cell["id"])), None) or {}
            rec["quote"] = {k: r.get(k) for k in ("state", "L_nH", "R_mohm")}
            ex = cell.get("excite") or {}
            I, f = ex.get("I") or 1.0, ex.get("f_sw_Hz") or 1e6
            if facts:                            # the quote prices the operating point the evaluator is given
                op = C._operating_point(bp, cell, facts)
                I, f = op["I"], op["f"]
            if r.get("state") == "ok" and r.get("L_nH") is not None:
                rec["quote_W"] = 0.5 * r["L_nH"] * 1e-9 * I * I * f + I * I * 0.25 * (r.get("R_mohm") or 0) * 1e-3
    except Exception as e:  # noqa: BLE001
        rec["error"] = f"{type(e).__name__}: {e}"[:300]
        rec["tb"] = traceback.format_exc()[-800:]
    rec["stage_s"] = round(time.time() - t0, 1)
    return rec


_FILLS = {}
_TARGETS = {}


_ROOMS = {}


def target_room(target, side):
    """The region of `target` a stage on `side` may take: the board inside its edge clearance less the courtyards of
    the parts it fixes (locked) on that side. Cached per worker."""
    key = (target, side)
    if key not in _ROOMS:
        from shapely.ops import unary_union
        from haslam.board import transform as T
        from haslam.board.kicad_file import load
        from haslam.stage.integrate import board_inside
        tb = load(target)
        ins = board_inside(tb)
        fixed = [c for f in tb.footprints if f.locked and f.side == side for c in (T.courtyard(f, which="extent") or [])]
        _ROOMS[key] = ins.difference(unary_union(fixed)) if ins is not None and fixed else ins
    return _ROOMS[key]


def target_copper_room(target, layer):
    """The region of `target` a stage's pours on `layer` may take: everywhere but its rule areas that keep pours or
    tracks out on that layer and the pads of its locked parts there (a held stage's pours are clipped to the board, module.plan: only a rule area refuses
    them, StagePose.legal). Cached per worker."""
    key = (target, "cu", layer)
    if key not in _ROOMS:
        from shapely.geometry import box
        from shapely.ops import unary_union
        from haslam.board.kicad_file import load
        from haslam.stage.integrate import board_inside
        tb = load(target)
        ins = board_inside(tb)
        if ins is None:
            _ROOMS[key] = None
            return None
        x0, y0, x1, y1 = ins.bounds
        every = box(x0 - 50.0, y0 - 50.0, x1 + 50.0, y1 + 50.0)      # beyond any stage's reach of the board
        ko = [k.outline for k in tb.keepouts if (k.copperpour or k.tracks) and k.outline is not None and
              (not k.layers or layer in k.layers or any("*" in x for x in k.layers))]
        # the pads of the parts the board fixes, on that layer (legal: no immovable part's pad under the stage's copper)
        from haslam.route.critical_recheck import pad_poly
        from haslam.stage.integrate import _poly_layers
        cu = list(tb.stackup.copper) if tb.stackup and tb.stackup.copper else ["F.Cu", "B.Cu"]
        ko += [pad_poly(f, q) for f in tb.footprints if f.locked for q in f.pads if layer in _poly_layers(q, cu)]
        _ROOMS[key] = every.difference(unary_union(ko)) if ko else every
    return _ROOMS[key]


def target_fixed_room(target, net, layer):
    """The region a held pad of `net` on `layer` may take on `target`: everywhere but the board's fixed copper (its
    drawn net copper, locked tracks and vias: stage.integrate.fixed_copper) of other nets, grown by their clearance
    (StagePose.legal). The net's own fixed copper is no conflict: the hold lays the stage's copper over it. Cached."""
    key = (target, "fixed", net, layer)
    if key not in _ROOMS:
        from shapely.geometry import box
        from shapely.ops import unary_union
        from haslam.board.kicad_file import load
        from haslam.stage.integrate import board_inside, fixed_copper
        from haslam.stage.resources import clearance
        if (target, "fc") not in _ROOMS:
            tb = load(target)
            _ROOMS[(target, "fc")] = (tb, fixed_copper(tb))
        tb, fc = _ROOMS[(target, "fc")]
        ins = board_inside(tb)
        if ins is None:
            _ROOMS[key] = None
            return None
        x0, y0, x1, y1 = ins.bounds
        every = box(x0 - 50.0, y0 - 50.0, x1 + 50.0, y1 + 50.0)
        bad = [g.buffer(clearance(tb, n)) for n, l, g in fc if l == layer and n != net]
        _ROOMS[key] = every.difference(unary_union(bad)) if bad else None      # None: nothing to keep off
    return _ROOMS[key]


def room_excess(stage_board, target, h=0.25, bound=False):
    """How far a stage misses the target's room: dict(excess_mm2, tolerance_mm2, rot). Over every translation and
    quarter turn, the least of: the stage parts' courtyards (a part without one: its pads' hull) outside target_room
    plus the stage's own pours (haslam-pst zones, once drawn) outside target_copper_room on their layer, by one FFT
    correlation per mask and turn on an h-mm raster of cell centres. tolerance_mm2 is that raster's error bound (the
    outlines' perimeter x h), below which the miss is not counted."""
    import numpy as np
    from scipy.signal import fftconvolve
    from shapely import affinity, contains_xy
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from haslam.board import transform as T
    fps = list(stage_board.footprints)
    if not fps:
        return dict(excess_mm2=0.0, tolerance_mm2=0.0, rot=None)
    side = fps[0].side
    gs = []
    for f in fps:
        cy = [c for c in (T.courtyard(f, which="extent") or [])]
        if not cy:
            pads = []
            for q in f.pads:
                w, hh = q.size
                pts = [T.to_board(q.lx + u, q.ly + v, f.x, f.y, f.rot, f.side)
                       for u, v in ((-w / 2, -hh / 2), (w / 2, -hh / 2), (w / 2, hh / 2), (-w / 2, hh / 2))]
                pads.append(Polygon(pts))
            cy = [unary_union(pads).convex_hull] if pads else []
        gs += cy
    parts = [(unary_union(gs), target_room(target, side))]
    for layer in sorted({z.layers[0] for z in stage_board.zones if (z.name or "").startswith("haslam-pst:")}):
        Z = unary_union([z.outline for z in stage_board.zones
                         if (z.name or "").startswith("haslam-pst:") and z.layers[0] == layer and z.outline is not None])
        parts.append((Z, target_copper_room(target, layer)))
    # the stage's pads against the board's fixed copper of other nets, per net and layer (legal: a held pad keeps off
    # fixed copper of another net; its own net's is no conflict)
    from haslam.route.critical_recheck import pad_poly
    from haslam.stage.integrate import _poly_layers
    cu = list(stage_board.stackup.copper) if stage_board.stackup and stage_board.stackup.copper else ["F.Cu", "B.Cu"]
    by = {}
    for f in fps:
        for q in f.pads:
            if q.net:
                for l in _poly_layers(q, cu):
                    by.setdefault((q.net, l), []).append(pad_poly(f, q))
    for (net, l), gs in sorted(by.items()):
        room_ = target_fixed_room(target, net, l)
        if room_ is not None:
            parts.append((unary_union(gs), room_))
    parts = [(g, r) for g, r in parts if g is not None and not g.is_empty and r is not None]
    if not parts:
        return dict(excess_mm2=0.0, tolerance_mm2=0.0, rot=None)
    origin = unary_union([g for g, _r in parts]).centroid
    rx0 = min(r.bounds[0] for _g, r in parts); ry0 = min(r.bounds[1] for _g, r in parts)
    rx1 = max(r.bounds[2] for _g, r in parts); ry1 = max(r.bounds[3] for _g, r in parts)
    X, Y = np.meshgrid(rx0 + (np.arange(int((rx1 - rx0) / h) + 1) + 0.5) * h,
                       ry0 + (np.arange(int((ry1 - ry0) / h) + 1) + 0.5) * h)
    # bound=True: a rigorous lower bound of the miss at every continuous translation: the room grown by a cell's
    # diagonal (a sub-cell shift cannot move a stage cell into the room), the stage's cells wholly inside it (shrunk
    # by 0.75 h): then a positive minimum proves no pose fits, and a design that fits is never refused
    grow, shrink = (h * math.sqrt(2.0), 0.75 * h) if bound else (0.0, 0.0)
    rooms = [contains_xy(r.buffer(grow) if grow else r, X, Y).astype(float) for _g, r in parts]
    best = (math.inf, None)
    for rot in (0.0, 90.0, 180.0, 270.0):
        rg = [affinity.rotate(g, rot, origin=origin) for g, _r in parts]
        sx0 = min(g.bounds[0] for g in rg); sy0 = min(g.bounds[1] for g in rg)
        sx1 = max(g.bounds[2] for g in rg); sy1 = max(g.bounds[3] for g in rg)
        SX, SY = np.meshgrid(sx0 + (np.arange(int((sx1 - sx0) / h) + 1) + 0.5) * h,
                             sy0 + (np.arange(int((sy1 - sy0) / h) + 1) + 0.5) * h)
        tot, n = None, 0.0
        for g, F in zip(rg, rooms):
            M = contains_xy(g.buffer(-shrink) if shrink else g, SX, SY).astype(float)
            n += M.sum()
            pad = ((M.shape[0], M.shape[0]), (M.shape[1], M.shape[1]))
            C = fftconvolve(np.pad(F, pad), M[::-1, ::-1], mode="valid")   # every offset, the room's edges included
            tot = C if tot is None else tot + C
        if n == 0:
            continue
        out = (n - float(tot.max())) * h * h
        if out < best[0]:
            best = (max(out, 0.0), rot)
    tol = 0.0 if bound else sum(g.length for g, _r in parts) * h
    return dict(excess_mm2=round(float(best[0]), 3), tolerance_mm2=round(tol, 3), rot=best[1], bound=bound)


def target_rect(target, side, layer, h=0.1):
    """(w, h) mm of the largest axis-aligned rectangle wholly inside the target's room for a stage on `side` with
    pours on `layer` (target_room and target_copper_room together), from the cells wholly inside it (an under-estimate:
    a stage within it fits at some pose). The stage's outline is capped to it."""
    key = (target, "rect", side, layer, h)
    if key in _ROOMS:
        return _ROOMS[key]
    import numpy as np
    from shapely import contains_xy
    r1, r2 = target_room(target, side), target_copper_room(target, layer)
    R = r1.intersection(r2) if r1 is not None and r2 is not None else (r1 or r2)
    if R is None or R.is_empty:
        _ROOMS[key] = None
        return None
    x0, y0, x1, y1 = R.bounds
    X, Y = np.meshgrid(x0 + (np.arange(int((x1 - x0) / h) + 1) + 0.5) * h, y0 + (np.arange(int((y1 - y0) / h) + 1) + 0.5) * h)
    F = contains_xy(R.buffer(-0.75 * h), X, Y)
    best, hist = (0, 0, 0.0), np.zeros(F.shape[1], dtype=int)
    for row in F:                                   # the largest rectangle under a histogram, row by row
        hist = np.where(row, hist + 1, 0)
        st = []
        for i in range(len(hist) + 1):
            hh = hist[i] if i < len(hist) else 0
            start = i
            while st and st[-1][1] >= hh:
                j, hj = st.pop()
                area = hj * (i - j)
                if area > best[2]:
                    best = (i - j, hj, area)
                start = j
            st.append((start, hh))
    _ROOMS[key] = (best[0] * h, best[1] * h)
    return _ROOMS[key]


def fits_target(stage_path, cell_id, target, knobs, synth=None):
    """Whether a stage drawn alone has a legal pose on the board it is for: its module (haslam.stage.macro.export, as
    m3_modules exports it) posed on `target` by haslam.stage.integrate.StagePose with the target's locked parts as
    immovable (the hold also binds the parts its placement pins; those are not known before placement). The test is
    the hold's own legal(): courtyards inside the board less its edge clearance, off the immovable parts, no fixed
    copper. Cheap first: when no quarter turn of the stage's extent fits the board's usable extent, no pose can.
    dict(fits, poses tried, refused by check)."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import integrate as SI
    from haslam.stage.macro import export
    if target not in _TARGETS:
        tb = load(target)
        _TARGETS[target] = (tb, {f.uuid for f in tb.footprints if f.locked})
    tb, imm = _TARGETS[target]
    b = load(str(stage_path))
    st = next((s for s in build(b, facts=False).get("structures") or [] if s.get("id") == cell_id), None)
    if st is None:
        return dict(fits=True, why="cell not found on the stage board: not checked")
    esc = knobs.get("_escapes")
    m = export(str(stage_path), st, bootstrap=bool(esc), synth=synth if esc else None,
               driven=knobs.get("_driven", False))
    sp = SI.StagePose(tb, m, imm)
    if sp.why:
        return dict(fits=True, why=f"not checked: {sp.why}")
    if sp.inside is not None and not sp.cy_all.is_empty:
        x0, y0, x1, y1 = sp.inside.bounds
        a0, b0, a1, b1 = sp.cy_all.bounds
        w, h = a1 - a0, b1 - b0
        if not ((w <= x1 - x0 and h <= y1 - y0) or (h <= x1 - x0 and w <= y1 - y0)):
            return dict(fits=False, poses=0, refused={"wider than the board": 1},
                        stage_mm=[round(w, 2), round(h, 2)], board_mm=[round(x1 - x0, 2), round(y1 - y0, 2)])
    n = 0
    for q in sp.poses():
        n += 1
        if sp.legal(q[:3]):
            return dict(fits=True, poses=n)
    return dict(fits=False, poses=n, refused=sp.fail_counts())


def _fills(src):
    """KiCad's fills of the input board, once per worker process."""
    if src not in _FILLS:
        from haslam.route.critical_recheck import fills_of
        _FILLS[src] = fills_of(str(src))
    return _FILLS[src]


def legalize_poses(b, cell, info, poses, fills=None, margin=None):
    """Member poses from elsewhere (a library template) made legal by haslam.stage.cells.legalize: each member to the
    legal pose nearest the template's, in loop order with poses()' retry; a member put on the other side is unplaced."""
    from haslam.stage import cells as C
    return C.legalize(b, cell, info, poses, fills=fills, margin=margin)


def library_seeds(board_id, b, cell, k=3, library_dir=None, origins=("human",)):
    """Up to k compatible library templates for this cell (library.retrieve: compatibility order spread over the
    operating points and stackups the templates stand for; k is a compute bound: the caller quotes every one on this
    board and judges the best), leave-project-out over each template's lineage (the board, its project and its
    near-duplicates are excluded, also as the source of a synthesized template's seed). `origins`: "human" and/or
    "synthesized" templates. [(template id, poses, copper params, match info)]; a synthesized template's copper
    params carry the search's copper knob names (COPPER_KNOBS)."""
    from haslam.stage import library as LB
    import library_build as LBB
    lib = library_dir or os.environ.get("HASLAM_STAGE_LIBRARY", os.path.join("/var/tmp", os.environ.get("USER", ""), "pst-library", "lib"))
    proj = None
    man = CORPUS / "manifest.jsonl"
    if man.exists():
        for line in open(man):
            if f'"{board_id}"' in line:
                row = json.loads(line)
                if row.get("id") == board_id or row.get("board_id") == board_id:
                    proj = LBB.project_key(row)
                    break
    try:
        ts = LB.retrieve(b, cell, lib, exclude_projects=[proj] if proj else (), exclude_boards=[board_id], limit=k,
                         origins=tuple(origins))
    except Exception:  # noqa: BLE001
        return []
    out = []
    for t in ts[:k]:
        ap = LB.apply(t, b, cell, legalize=False)
        s = t["source"]
        tid = "{}:{}".format(s.get("board_id"), s.get("cell_id"))
        if LB.origin(t) == "synthesized":          # one board yields a synthesized template per operating point
            tid = "synth:{}:{}".format(tid, LB.layout_key(t))
        out.append((tid, dict(ap), ap.copper,
                    dict(t.get("_match") or {}, stackup=t.get("stackup"), excite=t.get("excite"),
                         context=t.get("context"), judged_on_source=t.get("judged"),
                         won_at=[dict(point=w.get("point"), operating=w.get("operating"))
                                 for w in (t.get("variant") or {}).get("won_at") or []] or None)))
    return out


LOG_KNOBS = ("sw_scale", "n_vias")      # spans of a decade or more under --physical-ranges: sampled on a log scale


def _suggest(t, n, lo, hi, physical):
    """One knob from an Optuna trial. Under --physical-ranges the wide copper knobs are sampled on a log scale (equal
    weight to each factor of two); n_vias, which may be 0, through log(1 + n)."""
    if n == "n_thermal_vias" or (physical and n == "n_vias"):   # counts from 0 over decades: log(1 + n)
        return int(round(math.expm1(t.suggest_float(f"{n}_log1p", 0.0, math.log1p(hi)))))
    if physical and n in LOG_KNOBS:
        return t.suggest_float(n, float(lo), float(hi), log=True)
    if isinstance(lo, int) and isinstance(hi, int):
        return t.suggest_int(n, lo, hi)
    return t.suggest_float(n, float(lo), float(hi))


def _enq(k, physical):
    """An enqueued start in the study's own parameter names."""
    k = dict(k)
    if physical and "n_vias" in k:
        k["n_vias_log1p"] = math.log1p(k.pop("n_vias"))
    if "n_thermal_vias" in k:
        k["n_thermal_vias_log1p"] = math.log1p(k.pop("n_thermal_vias"))
    return k


def _clamp(space, name, v):
    lo, hi = space[name]
    v = min(max(v, lo), hi)
    return int(round(v)) if isinstance(lo, int) and isinstance(hi, int) else float(v)


def evaluator_facts(board_path, b, cells, base=None):
    """The facts the evaluator is given: `base` (--facts) or else the board's own intent file, plus each cell's datasheet
    thermal facts (haslam.stage.ledger.thermal_facts: junction-to-pads resistance, R_on temperature coefficient) for
    parts whose facts do not state those keys already. The same function serves the search and the yardstick
    (stage_scoreboard.py --thermal-facts), so both are judged on the same inputs. None when there is nothing."""
    import copy
    from haslam.intent.facts import facts_of, for_board
    from haslam.stage.ledger import thermal_facts
    if base:
        f = copy.deepcopy(base)
    else:
        doc, _p = for_board(board_path)
        f = copy.deepcopy(facts_of(doc)) if doc else {}
    parts = f.setdefault("parts", {})
    for c in cells:
        try:
            tf = thermal_facts(b, c)
        except Exception:  # noqa: BLE001 (no datasheet record: the heat band keeps its flagged prior)
            continue
        for ref, d in tf.items():
            cur = parts.setdefault(ref, {})
            for k, v in d.items():
                cur.setdefault(k, v)
    if not parts:
        f.pop("parts", None)
    return f or None


def heat_ranges(b, cell):
    """Ranges of the heat knobs from this board's physics (haslam.stage.copper synthesize n_thermal_vias, spread_mm):
    `n_thermal_vias` from 0 to how many vias of the board's own rule (size + clearance pitch) fit inside the stage's
    thermal pads (exposed pads/tabs of the controller and switches); `spread_mm` from 0 to the thermal spreading
    length of the stage layer's copper, sqrt(k_cu t / (2 h)) (both faces cooling at h, haslam.materials): beyond a
    few of it a copper sheet adds little more cooling. A knob whose stage has no thermal pad is left out (0)."""
    from haslam import materials as MAT
    from haslam.stage.copper import _via_spec, stage_info, thermal_pads
    info = stage_info(b, cell)
    tp = thermal_pads(b, cell, info)
    out = {}
    if not tp:
        return out
    size, _drill, clr = _via_spec(b, info["gnd"])
    pitch = size + clr
    fit = sum(int(max(0.0, g.buffer(-size / 2).area) / pitch ** 2) for _fp, _p, g in tp)
    if fit >= 1:
        out["n_thermal_vias"] = (0, fit)
    st = b.stackup
    t_mm = MAT.CU_1OZ_MM
    if st is not None and st.copper and st.cu_thickness and info["layer"] in st.copper:
        t_mm = st.cu_thickness[list(st.copper).index(info["layer"])] or t_mm
    lam_mm = math.sqrt(MAT.K_CU * t_mm * 1e-3 / (2 * MAT.H_AIR)) * 1e3
    if any(fp.uuid == cell.get("controller") for fp, _p, _g in tp):
        out["spread_mm"] = (0.0, float(lam_mm))
    out["ep_connect_i"] = (0, len(EP_CONNECT) - 1)   # the thermal pads' zone connection (EP_CONNECT)
    return out


EP_CONNECT = (None, "solid", "relief")      # ep_connect_i: keep the footprint's own, solid, thermal relief


def physical_ranges(b, cell):
    """Copper knob ranges from this board's own parts (no fixed numbers): `sw_scale` (SW copper width over the
    narrowest SW pad, as trial_stage applies it) up to the longest side of any SW pad in the stage (the inductor's
    pad, which grows with its current rating); `n_vias` from 0 (the loop closed on the stage layer) to the number of
    ground vias of the board's own via rule (size + clearance pitch) that fit in the members' courtyard hull."""
    from haslam.stage.copper import _net_pads, _via_spec, region_of, stage_info
    info = stage_info(b, cell)
    sw = _net_pads(b, info, info["sw"], region_of(b, info, 2.0))
    dims = [(min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]),
             max(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1])) for _f, _p, pp in sw]
    out = {}
    if dims:
        sw0, longest = min(d[0] for d in dims), max(d[1] for d in dims)
        out["sw_scale"] = (1.0, max(1.0 + 1e-6, longest / max(sw0, 1e-3)))
    size, _drill, clr = _via_spec(b, info["gnd"])
    area = region_of(b, info, 0.0).area
    out["n_vias"] = (0, max(1, int(area / (size + clr) ** 2)))
    return out


def _sexpr_end(text, i):
    """Index just past the s-expression that opens at text[i] ('('), quoted strings skipped."""
    depth, q, n = 0, False, len(text)
    while i < n:
        c = text[i]
        if q:
            if c == "\\":
                i += 1
            elif c == '"':
                q = False
        elif c == '"':
            q = True
        elif c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise ValueError("unbalanced s-expression")


def set_values(path, values):
    """Rewrite the value of the footprints whose reference is in `values` ({ref: value}) in a .kicad_pcb (KiCad 8+
    properties or KiCad 6/7 fp_text). Every named reference must be found exactly once. The new value is written
    quoted."""
    import re
    text = Path(path).read_text()
    found, out, pos = {}, [], 0
    for m in re.finditer(r"\(footprint\s", text):
        if m.start() < pos:
            continue
        end = _sexpr_end(text, m.start())
        blk = text[m.start():end]
        # KiCad 8+: (property "Reference" "L1"); KiCad 6/7: (fp_text reference "L1") / (fp_text value 4.7u)
        r = re.search(r'\((?:property\s+"Reference"|fp_text\s+reference)\s+"?((?:[^"\\\s()]|\\.)*)"?', blk)
        if r and r.group(1) in values:
            v = (re.search(r'(\(property\s+"Value"\s+")((?:[^"\\]|\\.)*)(")', blk)
                 or re.search(r'(\(fp_text\s+value\s+")((?:[^"\\]|\\.)*)(")', blk)
                 or re.search(r'(\(fp_text\s+value\s+)([^"\s()]+)()', blk))
            if v is None:
                raise ValueError(f"{r.group(1)}: no Value property")
            found[r.group(1)] = found.get(r.group(1), 0) + 1
            new = values[r.group(1)].replace('"', '\\"')
            blk = blk[:v.start(2)] + (new if v.group(3) else f'"{new}"') + blk[v.end(2):]
        out.append(text[pos:m.start()])
        out.append(blk)
        pos = end
    out.append(text[pos:])
    bad = {k: found.get(k, 0) for k in values if found.get(k, 0) != 1}
    if bad:
        raise ValueError(f"--set-value: references not found exactly once: {bad}")
    Path(path).write_text("".join(out))


def trial_judge(args):
    """Phase 2: the full evaluator on a staged candidate."""
    (rec, cell, ref_u, tol) = args[:4]
    facts = args[4] if len(args) > 4 else None
    free = bool(args[5]) if len(args) > 5 else False
    from haslam.excite.evaluate import evaluate
    from haslam.stage import terms as T
    t0 = time.time()
    try:
        ev = evaluate(rec["board"], drc=rec["drc_path"], log=lambda *a: None,
                      **({"intent": facts} if facts else {}))   # without --facts: the board's own (sidecar) facts
        v = T.full_view(ev, cell["id"])
        if free:
            v = T.alone_view(v)
            rec["not_evaluated"] = sorted(v["not_evaluated"])
        rec["cost_W"] = T.cost_W(v)
        rec["k_dev"], rec["cost_W_range"] = T.K_DEV, T.cost_range(v)
        rec["limit_u"] = {k: float(x) for k, x in T.limit_u(v).items()}
        rec["exceeded"] = T.exceeded(v)                  # every limit above 1, reported; not a gate
        g = T.graded(v, OTHER)
        rec["limit_price"] = g.pop("_total")["price"]    # the "limits" objective: graded, CVaR 20 % of phi(u)
        rec["limits_graded"] = dict(g, **{k: x for k, x in T.graded(v, EMISSION).items() if k != "_total"})
        rec["limit_us"] = {k: [n["us"] for n in ns] for k, ns in v["limits"].items()}    # u at every corner, per observation
        rec["cell_row"] = v["cell_row"]
        rec["terms"] = T.term_sums(v)                    # W per cost term
        rec["split_W"] = T.cost_split(v)
        rec["bus_V"] = v.get("bus_V")                    # the switched voltage it was judged at (terms.same_bus_volts)
        rec["emission_u"] = max([rec["limit_u"].get(k, 0.0) for k in EMISSION] + [0.0])
        rec["other_excess"] = _limits_ok(rec["limit_u"], ref_u, OTHER, tol)
        rec["margin_u"] = margin_u(rec["limit_u"], ref_u)
        rec["fidelity"] = "full"
    except Exception as e:  # noqa: BLE001
        rec["judge_error"] = f"{type(e).__name__}: {e}"[:300]
    rec["judge_s"] = round(time.time() - t0, 1)
    return rec


def _fit(pairs):
    """log(full) = a + b log(quote) by least squares over judged pairs; (a, b) or None with < 3 pairs."""
    import numpy as np
    pairs = [(q, f) for q, f in pairs if q and f and q > 0 and f > 0]
    if len(pairs) < 3:
        return None
    x = np.log([q for q, _ in pairs])
    y = np.log([f for _, f in pairs])
    b, a = np.polyfit(x, y, 1)
    return float(a), float(b)


def rerank(a, objectives):
    """--rerank-from: the judged, feasible trials of a stored search, ranked under watts + emission and under
    `objectives` (resource account on each stored board, margin from its limit u against the stored yardstick)."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import resources as RS
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    src = str(CORPUS / "boards" / a.board / "board.kicad_pcb")
    b = load(src)
    fills = None
    try:
        fills = _fills(src)
    except Exception as e:  # noqa: BLE001 (no KiCad: other nets' zones by outline, an upper bound)
        print(f"no KiCad fills ({type(e).__name__}: {e}); zones by outline", file=sys.stderr)
    cells = [c for c in build(b, facts=False).get("structures") or [] if c.get("kind") == "commutation_cell"]
    if a.cells:
        cells = [c for c in cells if c["id"] in set(a.cells.split(","))]
    for cell in cells:
        tag = f"{a.board}.{cell['id'].replace(':', '_')}"
        tp = Path(a.rerank_from) / f"{tag}.trials.jsonl"
        if not tp.exists():
            continue
        pj = Path(a.rerank_from) / f"{tag}.pareto.json"
        ref = (json.loads(pj.read_text()).get("yardstick") or {}) if pj.exists() else {}
        ref_u = ref.get("limit_u") or {}
        demand = RS.demand_of(b, cell)
        human = RS.summary(RS.of_human(b, cell, margin=1.0, fills=fills, demand=demand))
        yard = yardstick_values(ref, human)
        rows = []
        for line in open(tp):
            r = json.loads(line)
            if r.get("fidelity") != "full" or r.get("cost_W") is None or not r.get("board") \
                    or not os.path.exists(r["board"]):
                continue
            feasible = r.get("drc_excess", 1) == 0 and (r.get("other_excess") or 0.0) <= 0
            bt = load(r["board"])
            acc = RS.of_trial(bt, b, cell, fills=fills, demand=RS.demand_of(bt, cell))
            v = dict(watts=r["cost_W"], emission=r["emission_u"], margin=margin_u(r["limit_u"], ref_u),
                     resources=acc["objective_mm2"])
            rows.append(dict(trial=r.get("trial"), library_template=r.get("library_template"), feasible=feasible,
                             objectives=v, resources=RS.summary(acc), n_vias_knob=(r.get("knobs") or {}).get("n_vias"),
                             board=r["board"]))
        feas = [x for x in rows if x["feasible"]]
        two = nondominated([(x["objectives"]["watts"], x["objectives"]["emission"]) for x in feas])
        full = nondominated([tuple(x["objectives"][o] for o in objectives) for x in feas])
        for i, x in enumerate(feas):
            x["pareto_watts_emission"] = i in two
            x["pareto_objectives"] = i in full
            x["dominates_yardstick"] = dominates(x["objectives"], yard, objectives, a.tol)
        json.dump(dict(board=a.board, cell=cell["id"], objectives=objectives, yardstick=dict(objectives=yard,
                       resources=human), judged=len(rows), feasible=len(feas),
                       pareto_watts_emission=[feas[i]["trial"] for i in two],
                       pareto_objectives=[feas[i]["trial"] for i in full], trials=rows),
                  open(out / f"{tag}.rerank.json", "w"), indent=1, default=str)
    return 0


def member_terms(r):
    """The judged terms a menu needs of a trial record: every limit graded (u typ and worst, price, share of corners
    above 1), u at every corner, the limits above 1, the limits' price, and the port geometry."""
    return dict(limit_price=r.get("limit_price"), limits_graded=r.get("limits_graded"), limit_us=r.get("limit_us"),
                exceeded=r.get("exceeded"), ports=r.get("ports"))


def port_classes(records):
    """The judged, legal trials by port-direction class (haslam.stage.alone.port_geometry: on which side of the anchor
    VIN enters and VOUT leaves, read from the stage as drawn), so a menu can span the classes:
    dict(judged={class: n}, staged_not_judged={class: n}, best={class: {lowest_watts: member, lowest_limits: member}},
    empty=[classes of the 16 with no judged trial], note). Only judged members are listed: a class the budget did
    not reach is said to be empty, not filled with a quoted trial."""
    from haslam.stage.alone import SIDES
    judged, staged, best = {}, {}, {}
    for r in records:
        c = (r.get("ports") or {}).get("port_class")
        if c is None or r.get("drc_excess", 1) != 0:
            continue
        if r.get("fidelity") != "full" or r.get("cost_W") is None:
            staged[c] = staged.get(c, 0) + 1
            continue
        judged[c] = judged.get(c, 0) + 1
        m = dict(trial=r.get("trial"), watts=r["cost_W"], watts_range=r.get("cost_W_range"), split_W=r.get("split_W"),
                 limit_u=r.get("limit_u"), area_mm2=(r.get("resources") or {}).get("taken_mm2"),
                 shape=r["ports"].get("shape"), board=r.get("board"), **member_terms(r))
        b = best.setdefault(c, {})
        if "lowest_watts" not in b or m["watts"] < b["lowest_watts"]["watts"]:
            b["lowest_watts"] = m
        if m["limit_price"] is not None and ("lowest_limits" not in b or m["limit_price"] < b["lowest_limits"]["limit_price"]):
            b["lowest_limits"] = m
    every = [f"vin{a}/vout{b}" for a in SIDES for b in SIDES]
    n = sum(judged.values())
    top = max(judged.values()) if judged else 0
    return dict(judged=judged, staged_not_judged=staged, best=best, empty=[c for c in every if c not in judged],
                note=(f"{top} of {n} judged trials are in one class" if n and top > 0.5 * n else None))


def stage_reference_drc(rep, cell):
    """The DRC report a stage alone is held to, from the blank board's own report: the stage's nets fully connected
    (their unconnected items removed from the reference), every other net as open as the blank board has it (their
    routing is the board's), no error."""
    from haslam.stage.legal import _net_of
    stage = {n for n in (cell.get("vin") or cell.get("rail"), cell.get("sw"), cell.get("gnd"), cell.get("vout")) if n}
    keep = []
    for u in rep.get("unconnected_items") or []:
        nets = {_net_of(it.get("description") or "") for it in u.get("items") or []} - {None}
        if not nets & stage:
            keep.append(u)
    return dict(rep, unconnected_items=keep, violations=[v for v in rep.get("violations") or []
                                                         if v.get("severity") != "error"])


def internal_nets(b, cell, members="slots", driven=False, cells=(), facts=None, physics=True):
    """haslam.stage.copper.synthesize's `escapes` for the cell's stage on board `b` (the whole board):
    dict(held=[uuid], internal=[net], currents={net: A}, victims=[net]).
    held: the parts a module of this stage holds in place. members="slots": its anchor and slots
    (haslam.stage.poses.movable, the bootstrap capacitor and, with `driven`, the switches the controller drives, with
    them; haslam.stage.macro's module): any other member is placed again by the board's placer. members="all": every
    member of the cell and of `cells` (the other cells of the same converter): a module that holds the whole stage
    rigid (haslam.elastic). Only the held parts' signal pads get a channel. soft: the other cells' stage nets among
    them (their own synthesis draws their copper; a lane is reserved where one fits, but one that does not fit does
    not make this cell's trial illegal).
    internal: the nets every pad of which is on a held part: joined inside the stage, no way out needed.
    currents (physics=True): each signal net's current into its copper at the DC plan's typical point
    (haslam.physics.feeds.pad_currents under `facts`), the lane is sized for it; victims: the signal nets the circuit
    brief names sensitive (haslam.route.power_copper.classify), whose lanes keep away from the switch node and the
    inductor."""
    from haslam.stage.copper import stage_info
    from haslam.stage.escape import signal_pads
    from haslam.stage.poses import movable
    info = stage_info(b, cell)
    anchor = cell.get("controller") or (cell.get("switches") or {}).get("high")
    soft = set()
    if members == "all":
        held = {fp.uuid for fp in info["fps"]}
        for c2 in cells or ():
            i2 = stage_info(b, c2)
            held |= {fp.uuid for fp in i2["fps"]}
            soft |= set(i2["nets"]) - set(info["nets"])
        info = dict(info, fps=[fp for fp in b.footprints if fp.uuid in held])
    else:
        held = {fp.uuid for fp in movable(b, cell, info, bootstrap=True, driven=driven)} | {anchor}
    held.discard(None)
    sig = signal_pads(b, info, held)
    count = {}
    for fp in b.footprints:
        for p in fp.pads:
            if p.net in sig:
                count[p.net] = count.get(p.net, 0) + 1
    out = dict(held=sorted(held),
               internal=sorted(n for n, pads in sig.items() if count.get(n, 0) == len(pads) and len(pads) > 1),
               currents={}, victims=[], soft=sorted(n for n in soft if n in sig))
    if not physics or not sig:
        return out
    try:
        from haslam.physics.feeds import pad_currents
        inj = pad_currents(b, facts)
        for n, pads in sig.items():
            a = max([abs(inj.get(f"{fp.ref}.{p.number}") or 0.0) for fp, p in pads] or [0.0])
            if a > 0:
                out["currents"][n] = round(a, 6)
    except Exception as e:  # noqa: BLE001 - no DC plan: lanes at their class width
        out["currents_error"] = f"{type(e).__name__}: {e}"[:200]
    try:
        from haslam.circuit.brief import build
        from haslam.route.power_copper import classify
        _p, _g, _s, vic = classify(build(b, facts=False), b.nets)
        out["victims"] = sorted(n for n in sig if n in vic)
    except Exception as e:  # noqa: BLE001 - no brief: no net is treated as sensitive
        out["victims_error"] = f"{type(e).__name__}: {e}"[:200]
    return out


def alone_board(src, b, cell, work, a):
    """The stage of `cell` alone (haslam.stage.alone) from the resaved board `src`: (path, board, the cell on it, DRC
    reference counts, DRC reference path, record)."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import alone as AL
    from haslam.route import drc
    from p2_stage import with_project
    work = Path(work)
    work.mkdir(parents=True, exist_ok=True)
    dst = work / "alone.kicad_pcb"
    # the largest copper margin the search can ask (heat spread is not searched in this context)
    rec = AL.alone(src, dst, cell, margin_max=COPPER_KNOBS["margin"][1], board=b)
    with_project(dst)
    b2 = load(dst)
    c2 = next((s for s in build(b2, facts=False).get("structures") or [] if s.get("id") == cell["id"]), None)
    if c2 is None:
        raise ValueError(f"{cell['id']} is not recognised on the stage-alone board (members {rec['members']})")
    same = all(c2.get(k) == cell.get(k) for k in ("loop", "inductor", "controller", "caps", "input_caps",
                                                   "output_caps", "switches", "vin", "vout", "sw", "gnd", "class"))
    rec["same_structure"] = same
    rep = stage_reference_drc(drc.run(str(dst), str(work / "blank.drc.json")), c2)
    (work / "ref.drc.json").write_text(json.dumps(rep))
    ref = dict(unconnected=len(rep["unconnected_items"]), errors={})
    return dst, b2, c2, ref, work / "ref.drc.json", rec


def transplant(a, src, b, cells, human, ref_drc, ref_path, facts, vip_mode, tmp, out):
    """--transplant-from: each cell's chosen context-free stage put on the human board and judged there."""
    from haslam.board.kicad_file import load
    for cell in cells:
        tag = f"{a.board}.{cell['id'].replace(':', '_')}"
        pj = Path(a.transplant_from) / f"{tag}.pareto.json"
        if not pj.exists():
            continue
        d = json.loads(pj.read_text())
        par = [p for p in d.get("pareto") or [] if p.get("board")]
        pick = min(par, key=lambda p: p["objectives"]["watts"]) if par else d.get("best_margin")
        res = dict(board=a.board, cell=cell["id"], source=str(pj), context="free stage on the human board",
                   picked=None if pick is None else dict(trial=pick["trial"], feasible_alone=bool(par),
                                                         watts_alone=pick.get("watts"), limit_u_alone=pick.get("limit_u"),
                                                         area_mm2_alone=pick.get("area_mm2"),
                                                         exceeded_alone=pick.get("exceeded")))
        if pick is None or not pick.get("board") or not os.path.exists(pick["board"]):
            res["error"] = "no stage to transplant"
        else:
            rows = [json.loads(l) for l in open(Path(a.transplant_from) / f"{tag}.trials.jsonl")]
            knobs = next(r["knobs"] for r in rows if r.get("trial") == pick["trial"])
            bt = load(pick["board"])
            by_t = {fp.uuid: fp for fp in bt.footprints}
            by_h = {fp.uuid: fp for fp in b.footprints}
            members = [u for u in by_t if u in by_h]
            poses = {u: (by_t[u].x, by_t[u].y, by_t[u].rot, by_t[u].side) for u in members
                     if (by_t[u].x, by_t[u].y, by_t[u].rot, by_t[u].side) != (by_h[u].x, by_h[u].y, by_h[u].rot, by_h[u].side)}
            rec = trial_stage((str(src), cell, dict(knobs, _via_in_pad=vip_mode), str(tmp / f"{tag}.tp"), ref_drc, poses,
                               str(ref_path), facts, False))
            if rec.get("board") and rec.get("drc_excess") == 0:
                ref_u = (human.get(cell["id"]) or {}).get("limit_u") or {}
                rec = trial_judge((rec, cell, ref_u, a.tol, facts, False))
                keep = out / f"{tag}.transplant.kicad_pcb"
                shutil.copy2(rec["board"], keep)
                bl = load(keep)
                by_l = {fp.uuid: fp for fp in bl.footprints}
                rec["legalize_shift_mm"] = {by_l[u].ref: round(math.hypot(by_l[u].x - by_t[u].x, by_l[u].y - by_t[u].y), 3)
                                            for u in members if u in by_l}
                rec["board"] = str(keep)
            res["on_human_board"] = rec
            res["yardstick"] = human.get(cell["id"])
        json.dump(res, open(out / f"{tag}.transplant.json", "w"), indent=1, default=str)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out_dir")
    ap.add_argument("board")
    ap.add_argument("--cells", default="")
    ap.add_argument("--trials", type=int, default=60)
    ap.add_argument("--batch", type=int, default=4, help="trials judged by the full evaluator per round")
    ap.add_argument("--oversample", type=int, default=3, help="trials staged and quoted per judged trial")
    ap.add_argument("--workers", type=int, default=0,
                    help="worker processes (default --batch); more stage a round's quotes at once (up to batch x "
                         "oversample) without changing which trials are asked or judged")
    ap.add_argument("--sampler", default="tpe", choices=("tpe", "nsga2"))
    ap.add_argument("--context", default="free", choices=("free", "human"),
                    help="free: the stage synthesized alone, limits capped at 1 (a new design; the default). human: on "
                         "the board's human layout with only the stage replaced, limits capped at max(1, human) (the "
                         "parity study)")
    ap.add_argument("--transplant-from", default="",
                    help="no search: put the chosen stage of each cell of this context-free search on the human board "
                         "and judge it there (OUT_DIR/<board>.<cell>.transplant.json)")
    ap.add_argument("--human-from", default="", help="scoreboard JSONL with the human stage's views (yardstick only)")
    ap.add_argument("--tol", type=float, default=0.02, help="relative tolerance on limits against the yardstick")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--deadline", type=float, default=None,
                    help="epoch seconds: no new trial round starts after it (the whole search's: a cell is not cut to a share of it)")
    ap.add_argument("--library", type=int, default=3, help="library templates judged first (PST10 reference); 0: none")
    ap.add_argument("--library-pool", type=int, default=16,
                    help="compatible templates quoted on this board, the best --library of them judged (compute bound)")
    ap.add_argument("--library-origins", default="human",
                    help="which library templates to retrieve: human, synthesized or human,synthesized "
                         "(haslam.stage.library origins; synthesized ones are LIB/synthesized/*.jsonl)")
    ap.add_argument("--library-seed", action="store_true",
                    help="templates become a layout choice of the search (knob 'layout'), their copper searched here")
    ap.add_argument("--library-seed-k", type=int, default=0,
                    help="with --library-seed: enqueue only the best k templates by quote (0: every DRC-clean one)")
    ap.add_argument("--physical-ranges", action="store_true",
                    help="copper knob ranges from this board's parts: SW width up to the longest SW pad side, ground "
                         "vias from 0 (a loop closed on the stage layer) to as many as fit in the stage region")
    ap.add_argument("--via-in-pad", default="", choices=("", "warn", "allow", "forbid"),
                    help="override the design's knobs.stage.via_in_pad (haslam.stage.options)")
    ap.add_argument("--escapes", action="store_true",
                    help="reserve an escape channel for every signal pad of the stage's members before its pours are "
                         "drawn (haslam.stage.escape); a trial with a pad still walled in is not legal")
    ap.add_argument("--target", default="",
                    help="free context: the board the stage will be held on (its outline and the parts it fixes, e.g. "
                         "a task input's locked connectors), for the fit check; default the corpus board")
    ap.add_argument("--thermal-facts", action="store_true",
                    help="add each cell's datasheet thermal facts (ledger.thermal_facts) to the evaluator's facts; the "
                         "yardstick must be judged the same way (stage_scoreboard.py --thermal-facts)")
    ap.add_argument("--facts", default="",
                    help="operating facts JSON (haslam.intent facts: cells.<id>.I_out_A, V_in_V, V_out_V, V_V, f_sw_Hz, "
                         "nets...) given to the evaluator, the cell quote and the pose targets alike (default: none, "
                         "the evaluator reads the board's own facts as before)")
    ap.add_argument("--objectives", default=",".join(OBJECTIVES),
                    help="comma list of the study's objectives, in order, from " + ",".join(KNOWN_OBJECTIVES) +
                         " (watts,emission: the search as before)")
    ap.add_argument("--rerank-from", default="",
                    help="no search: re-rank the judged trials stored in this directory (resource account on the "
                         "stored boards, margin from their limit u) and write OUT_DIR/<board>.<cell>.rerank.json")
    ap.add_argument("--set-value", action="append", default=[], metavar="REF=VALUE",
                    help="a part's value on the searched copy of the board (e.g. the inductor a ripple requirement "
                         "sizes, L1=2.2uH); the evaluator and the pose targets read part values from the board")
    a = ap.parse_args(argv)
    objectives = [o for o in a.objectives.split(",") if o]
    bad = [o for o in objectives if o not in KNOWN_OBJECTIVES] + (["watts"] if "watts" not in objectives else [])
    if bad or len(set(objectives)) != len(objectives):
        ap.error(f"--objectives: {a.objectives!r} (names from {KNOWN_OBJECTIVES}, watts required, each once)")
    if a.rerank_from:
        return rerank(a, objectives)
    free = a.context == "free" and not a.transplant_from
    import optuna
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import cells as C
    from p2_stage import drc_counts, set_project, with_project
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    src = tmp / "board.kicad_pcb"
    pcbnew_io.resave(str(CORPUS / "boards" / a.board / "board.kicad_pcb"), str(src))
    facts = None
    if a.facts:
        from haslam.intent.facts import facts_of
        facts = facts_of(json.loads(Path(a.facts).read_text()))
    if a.set_value:
        set_values(src, dict(kv.split("=", 1) for kv in a.set_value))
    set_project(a.board)                      # forked workers inherit it: every written board gets the project rules
    with_project(src)
    ref_drc = drc_counts(src, tmp / "ref.drc.json")
    from haslam.stage.options import via_in_pad as _vip
    vip_mode = a.via_in_pad or _vip(CORPUS / "boards" / a.board / "board.kicad_pcb")
    b = load(src)
    cells = [s for s in build(b, facts=False).get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.cells:
        cells = [c for c in cells if c["id"] in set(a.cells.split(","))]
    if a.thermal_facts:
        facts = evaluator_facts(CORPUS / "boards" / a.board / "board.kicad_pcb", b, cells, base=facts)
    human = {}
    if a.human_from and os.path.exists(a.human_from):
        for line in open(a.human_from):
            r = json.loads(line)
            if r.get("arm") == "human" and "error" not in r:
                human = r.get("cells") or {}
    board_src, board_b, board_ref_drc, board_ref_path, board_facts = src, b, ref_drc, tmp / "ref.drc.json", facts
    if a.transplant_from:
        return transplant(a, board_src, board_b, cells, human, board_ref_drc, board_ref_path, facts, vip_mode, tmp, out)
    signal.signal(signal.SIGTERM, _on_term)
    for ci, cell in enumerate(cells):
        if STOPPED[0]:
            break
        # --deadline: the whole search's (the need it was given is fitted on whole searches); a cell is not cut to an
        # equal share of it: a cell that cannot be synthesized alone or ends early leaves its time to the next one
        cell_end = a.deadline
        ref = human.get(cell["id"]) or {}
        ref_u = {} if free else (ref.get("limit_u") or {})     # free: every limit capped at 1, no yardstick term
        tag = f"{a.board}.{cell['id'].replace(':', '_')}"
        log_path = out / f"{tag}.trials.jsonl"
        src, b, ref_drc, ref_path, facts, alone_rec, ports = board_src, board_b, board_ref_drc, board_ref_path, \
            board_facts, None, []
        esc = {"_escapes": internal_nets(board_b if free else b, cell, driven=free, facts=facts)} if a.escapes else {}
        if free:
            esc["_driven"] = True       # the module's slots then include the switches the controller drives
        if free:
            try:
                src, b, cell, ref_drc, ref_path, alone_rec = alone_board(board_src, board_b, cell, tmp / tag, a)
            except Exception as e:  # noqa: BLE001 (said in the output; the other cells go on)
                json.dump(dict(board=a.board, cell=cell["id"], context="free", error=f"{type(e).__name__}: {e}"[:300],
                               pareto=[]), open(out / f"{tag}.pareto.json", "w"), indent=1)
                print(f"{tag}: no stage alone: {type(e).__name__}: {e}", file=sys.stderr)
                continue
            from haslam.stage import alone as AL
            facts, ports = AL.port_facts(b, cell, board_facts)

        def constraints(t):
            return t.user_attrs.get("constraints", [1.0, 1.0])

        sampler = (optuna.samplers.NSGAIISampler(seed=a.seed, constraints_func=constraints) if a.sampler == "nsga2"
                   else optuna.samplers.TPESampler(seed=a.seed, constraints_func=constraints, multivariate=True))
        study = optuna.create_study(directions=["minimize"] * len(objectives), sampler=sampler)
        space = dict({**C.KNOBS, **COPPER_KNOBS})
        if a.physical_ranges:
            space.update(physical_ranges(b, cell))
        if not free:      # heat knobs, bounded by the board's physics. Not in the free context: what they buy shows
            space.update(heat_ranges(b, cell))    # only in junction temperatures, which need the board's copper
        heat0 = {} if free else dict(n_thermal_vias=0, spread_mm=0.0, ep_connect_i=0)
        for d in range(8):                        # one start per inductor direction: the defaults are not a layout
            study.enqueue_trial(_enq(dict(C.DEFAULT, ind_dir=d, rect_dir=d, out_dir=d, margin=1.0, sw_scale=1.0, n_vias=12,
                                     **heat0,
                                     bias=0.0, rule_no_gnd_under_ind=d % 2, sw_gap_h=0.0 if d < 4 else 1.0,
                                     **({"layout": "knobs"} if a.library_seed else {})), a.physical_ranges))
        try:                                       # the yardstick's resources: the human stage's copper, measured
            from haslam.stage import resources as RS
            human_res = RS.summary(RS.of_human(board_b, cell, margin=1.0, fills=_fills(str(board_src))))
        except Exception as e:  # noqa: BLE001
            human_res = dict(error=f"{type(e).__name__}: {e}"[:300])
        yard = yardstick_values(ref, human_res if "error" not in human_res else None)

        def write_cell():
            """This cell's Pareto file from the trials judged so far (after every round, so a search stopped or killed
            at any point leaves the menu of what it judged; written to a temporary name and renamed, never half)."""
            tmp_p = out / f"{tag}.pareto.json.part"
            by_trial = {}
            for line in (open(log_path) if log_path.exists() else []):
                r = json.loads(line)
                if isinstance(r.get("trial"), int):
                    by_trial[r["trial"]] = r
            names = [FREE_OBJECTIVE.get(o, o) for o in objectives] if free else list(objectives)
            pareto = [dict(trial=t.number, values=t.values, objectives=dict(zip(names, t.values)), knobs=t.params,
                           resources=(by_trial.get(t.number) or {}).get("resources"),
                           watts=(by_trial.get(t.number) or {}).get("cost_W"),
                           watts_range=(by_trial.get(t.number) or {}).get("cost_W_range"),
                           split_W=(by_trial.get(t.number) or {}).get("split_W"),
                           bus_V=(by_trial.get(t.number) or {}).get("bus_V"),
                           area_mm2=((by_trial.get(t.number) or {}).get("resources") or {}).get("taken_mm2"),
                           limit_u=(by_trial.get(t.number) or {}).get("limit_u"),
                           **member_terms(by_trial.get(t.number) or {}),
                           board=(by_trial.get(t.number) or {}).get("board"))
                      for t in study.best_trials
                      if all(c <= 0 for c in t.user_attrs.get("constraints", [1])) and t.user_attrs.get("fidelity") == "full"]
            libs = [r for r in lib_recs if r.get("cost_W") is not None and r.get("other_excess", 1) <= 0]
            lib_ref = min(libs, key=lambda r: r["cost_W"]) if libs else None
            for p_ in pareto:                          # PST10: does the search stage dominate the library stage?
                p_["dominates_library"] = None if lib_ref is None else bool(
                    p_["objectives"]["watts"] <= lib_ref["cost_W"]
                    and p_["objectives"].get("emission", lib_ref["emission_u"]) <= lib_ref["emission_u"] * (1 + a.tol))
                # a stage alone and the human stage on its board are not judged on the same terms: no dominance is read
                p_["dominates_yardstick"] = None if free else dominates(p_["objectives"], yard, objectives, a.tol)
            classes = port_classes(by_trial.values())
            # the full-vector archive of every judged legal trial, whatever steered the sampler (front.py): each limit its
            # own objective, pruned by dominance only; the reference-point pick and the knee beside it
            from haslam.stage import front as FR
            legal = [(f"t{r['trial']}", r) for r in sorted(by_trial.values(), key=lambda r: r["trial"])
                     if r.get("fidelity") == "full" and r.get("cost_W") is not None and r.get("drc_excess", 1) == 0]
            full_front = FR.summarize(legal, yard=None if free or not ref else ref, batch=a.batch)
            from haslam.stage.library import context as _ctx
            json.dump(dict(board=a.board, cell=cell["id"], objectives=names, context=a.context,
                           k_dev=dict(typ=__import__("haslam.stage.terms", fromlist=["x"]).K_DEV,
                                      range=list(__import__("haslam.stage.terms", fromlist=["x"]).K_DEV_RANGE)),
                           limits=dict(reading="graded, not a gate: the 'limits' objective is haslam.stage.terms.graded "
                                               "(the evaluator's phi(u), CVaR 20 % over the corners) of " + ", ".join(OTHER) +
                                               "; every member lists the limits above 1 (exceeded)",
                                       graded=list(OTHER), emission_objective=list(EMISSION),
                                       not_evaluated=dict(
                                           __import__("haslam.stage.terms", fromlist=["x"]).ALONE_NOT_EVALUATED,
                                           **({} if ports else {"loss.copper (the stage's DC conduction loss)":
                                                                "no output port: the facts state no output current for "
                                                                "the cell, or it has no output capacitor"}))
                                       if free else {}),
                           resources_objective=dict(
                               name="area" if free else "resources",
                               unit="mm^2 of copper area the stage takes, summed over the copper layers (per layer in each "
                                    "member's area_mm2). NOT haslam.stage.resources' displaced routing: a stage alone has no "
                                    "board demand, so objective_mm2 is null and no exchange rate in that unit follows from "
                                    "this file; the placer prices each member's per-layer area with the real board's demand"
                               if free else
                               "mm^2 of other nets' routing displaced (haslam.stage.resources objective_mm2: area x the "
                               "board's RUDY demand); area_mm2 per layer beside it"),
                           alone=alone_rec, ports=ports,
                           legal=sum(1 for r in by_trial.values() if r.get("fidelity") == "full"
                                     and all(c <= 0 for c in r.get("constraints") or [1])),
                           within_every_limit=sum(1 for r in by_trial.values() if r.get("fidelity") == "full"
                                                  and not [e for e in r.get("exceeded") or [] if e["limit"] in OTHER]),
                           port_classes=classes, front=full_front,
                           judged=sum(1 for r in by_trial.values() if r.get("fidelity") == "full"),
                           yardstick=dict(cost_W=yard.get("watts"), limit_u=ref.get("limit_u") or {}, resources=human_res,
                                          objectives=yard, role="feasibility cap and reference" if not free else
                                          "reference only (not an input, not a cap)"),
                           target_context=_ctx(board_b, cell), options=dict(library_seed=a.library_seed,
                                                                      library_origins=a.library_origins,
                                                                      physical_ranges=a.physical_ranges,
                                                                      library_pool=a.library_pool),
                           facts=facts, set_values=a.set_value,
                           operating_point=C._operating_point(b, cell, facts) if facts else None,
                           library_reference=None if lib_ref is None else dict(
                               template=lib_ref.get("library_template"), cost_W=lib_ref["cost_W"],
                               emission_u=lib_ref["emission_u"], board=lib_ref.get("board")),
                           library_tried=[dict(template=r.get("library_template"), cost_W=r.get("cost_W"),
                                               drc_excess=r.get("drc_excess"), unplaced=r.get("unplaced"))
                                          for r in lib_recs],
                           pareto=pareto), open(tmp_p, "w"), indent=1, default=str)
            os.replace(tmp_p, out / f"{tag}.pareto.json")

        done, pairs = 0, []
        lib_recs = []
        with ProcessPoolExecutor(max_workers=max(a.batch, a.workers or a.batch)) as pool:
            seeds = library_seeds(a.board, b, cell, k=max(a.library, a.library_pool),
                                  origins=[o for o in a.library_origins.split(",") if o]) if a.library else []
            layouts = {}
            if seeds:
                base = dict(C.DEFAULT, margin=1.0, sw_scale=1.0, n_vias=12, bias=0.0, rule_no_gnd_under_ind=0,
                            sw_gap_h=0.0)
                jobs = []
                for i, (tid, poses, cp, _m) in enumerate(seeds):
                    kn = dict(base, **{kk: cp[kk] for kk in COPPER_KNOBS if cp.get(kk) is not None})
                    jobs.append((str(src), cell, dict(kn, _via_in_pad=vip_mode, **esc), str(tmp / f"{tag}.lib{i}"), ref_drc,
                                 poses, str(ref_path), facts, free, (a.target or str(board_src)) if free else None))
                staged = list(pool.map(trial_stage, jobs))
                # the target decides: every template quoted on this board, the best `--library` judged
                quoted = sorted([i for i, r in enumerate(staged) if r.get("quote_W") is not None],
                                key=lambda i: staged[i]["quote_W"])
                pick = quoted[:a.library]
                judged = list(pool.map(trial_judge, [(staged[i], cell, ref_u, a.tol, facts, free) for i in pick]))
                for i, r in zip(pick, judged):
                    staged[i] = r
                for i, ((tid, poses, cp, m), rr) in enumerate(zip(seeds, staged)):
                    rr["library_template"] = tid
                    rr["library_match"] = m
                    rr["trial"] = "library" if i in pick else "library-quote"
                    if rr.get("cost_W") is not None and rr.get("board"):
                        keep = out / f"{tag}.lib-{len(lib_recs)}.kicad_pcb"
                        shutil.copy2(rr["board"], keep)
                        rr["board"] = str(keep)
                    if i in pick:
                        lib_recs.append(rr)
                    with open(log_path, "a") as fh:
                        fh.write(json.dumps(rr, default=str) + "\n")
                if a.library_seed:
                    # DRC-clean templates, best quote first; --library-seed-k > 0 enqueues only that many (light
                    # seeding: the search's own starts keep most of the budget)
                    for i in (quoted[:a.library_seed_k] if a.library_seed_k > 0 else quoted):
                        tid, poses, cp, _m = seeds[i]
                        layouts[tid] = poses
                        study.enqueue_trial(_enq(dict(base, layout=tid, **{kk: _clamp(space, kk, cp[kk])
                                                                           for kk in COPPER_KNOBS
                                                                           if cp.get(kk) is not None}), a.physical_ranges))
            SEARCHING[0] = True
            try:
                while done < a.trials and not STOPPED[0] and (cell_end is None or time.time() < cell_end):
                    n_ask = min(a.batch * a.oversample, a.trials - done)
                    trials, jobs = [], []
                    for i in range(n_ask):
                        t = study.ask()
                        k = {}
                        for n, (lo, hi) in space.items():
                            k[n] = _suggest(t, n, lo, hi, a.physical_ranges)
                        if a.library_seed and layouts:
                            k["layout"] = t.suggest_categorical("layout", ["knobs"] + sorted(layouts))
                        trials.append(t)
                        jobs.append((str(src), cell, dict(k, _via_in_pad=vip_mode, **esc), str(tmp / f"{tag}.w{done + i}"), ref_drc,
                                     layouts.get(k.get("layout")), str(ref_path), facts, free,
                                     (a.target or str(board_src)) if free else None))
                    staged = list(pool.map(trial_stage, jobs))
                    # the full evaluator for the `batch` best by quote (space mapping: the quote orders, the judge decides)
                    order = sorted([i for i, r in enumerate(staged) if r.get("quote_W") is not None],
                                   key=lambda i: staged[i]["quote_W"])
                    pick = order[:a.batch]
                    judged = list(pool.map(trial_judge, [(staged[i], cell, ref_u, a.tol, facts, free) for i in pick]))
                    for i, r in zip(pick, judged):
                        staged[i] = r
                        if r.get("cost_W"):
                            pairs.append((r["quote_W"], r["cost_W"]))
                    fit = _fit(pairs)
                    for t, rec in zip(trials, staged):
                        vals, cons, fid = objective_values(rec, objectives, fit)
                        full = fid == "full"
                        if fid == "quote":
                            rec["fidelity"] = "quote"
                        t.set_user_attr("constraints", cons)
                        t.set_user_attr("fidelity", rec.get("fidelity", "none"))
                        study.tell(t, vals)
                        rec["trial"], rec["constraints"] = t.number, cons
                        if full and rec.get("board"):
                            keep = out / f"{tag}.t{t.number}.kicad_pcb"
                            shutil.copy2(rec["board"], keep)
                            rec["board"] = str(keep)
                        with open(log_path, "a") as fh:
                            fh.write(json.dumps(rec, default=str) + "\n")
                    done += len(trials)
                    write_cell()
            except _Stopped:
                # SIGTERM (the job stopped): the round in flight is dropped, the trials judged
                # so far make this cell's Pareto set, and no later cell is searched
                for proc in list(getattr(pool, "_processes", {}).values()):
                    proc.terminate()
                pool.shutdown(wait=False, cancel_futures=True)
            SEARCHING[0] = False
        if done < a.trials and not STOPPED[0]:
            # haslam.stage.menu reads this line (its report's "stopped")
            print(f"{tag}: search stopped at its budget ({done} of {a.trials} trials asked)", flush=True)
        write_cell()
    return 0


if __name__ == "__main__":
    sys.exit(main())
