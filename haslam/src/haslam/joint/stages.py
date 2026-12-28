# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The real stages of the joint loop: haslam.place, the module stage, the bridge, KiCad DRC and
the routed-physics recheck, behind the interface loop.JointLoop drives.

A `Layout` is one candidate solution on disk: a work board (the input with the placed poses
and all routing, critical copper locked, no guard zones) and the bookkeeping the next
iteration needs (which copper is critical and which module owns it, each module's guard
pours and module-stage values). Work boards live in the loop's work directory, each with
the input's project files beside it (KiCad's refill and DRC read the rules from them).

Stage by stage:
- place: haslam.place.pipeline.place on the input, written with haslam.place.writer.
- modules: haslam.route.critical_joint.optimize_modules (module parts and critical copper
  together), optionally limited to `modules` with the parts outside the window locked;
  guards per module from Session.guards; critical.write_joint writes poses and copper.
- route: every routing item locked, guards added, the bridge routes the rest; afterwards
  everything but the critical copper is unlocked again and the guards dropped.
- evaluate: kicad-cli DRC (zones refilled, as haslambench) and critical_recheck.recheck against
  the module-stage values (the critical copper alone).
- repair: replace.replace_window, ripup.plan_ripup, then modules and route on the result.
- finish: OUTPUT = the input with the final poses (haslam.place.writer) plus the final routing
  (critical_write.transplant), so nothing else of the input changes.
"""
from __future__ import annotations

import json
import math
import os
import shutil
import sys
import tempfile
import time
from contextlib import nullcontext
from dataclasses import dataclass, field
from pathlib import Path

from haslam import settings as _settings
from haslam.budget import now as clock_now

from .feedback import PartGeom
from .scorecard import PLACEMENT_TYPES, Scorecard, open_ids
from .timing import initial_checks


def _checkpoint_stage(output, stage):
    """Publish the held selection before costly DRC and ordinary-layout comparison."""
    import hashlib
    expected = os.environ.get("HASLAM_STAGE_CHECKPOINT")
    if not expected or output.resolve() != Path(expected).resolve():
        return
    summary = (stage or {}).get("summary") or {}
    if not summary.get("chosen"):
        return
    # The comparison can replace output with ordinary routing. Retain the
    # exact held geometry for diagnosis without creating another selectable
    # board. Restart recovery still requires output itself to match the hash.
    data = output.read_bytes()
    snapshot = output.parent / "stage-checkpoint.pcb.snapshot"
    part = snapshot.with_suffix(".part")
    part.write_bytes(data)
    os.replace(part, snapshot)
    record = dict(status="partial", board=output.name, snapshot=snapshot.name,
                  checkpoint_sha256=hashlib.sha256(data).hexdigest(),
                  stage=dict(summary=summary))
    target = output.parent / "stage-checkpoint.json"
    part = target.with_suffix(".part")
    part.write_text(json.dumps(record, default=str))
    os.replace(part, target)


def _require_check_room():
    """A cold placement can consume the entire reservation before KiCad starts."""
    from haslam import budget
    from haslam.stage.integrate import OutOfTime
    if min(budget.room(), budget.kept_room()) <= 0:
        raise OutOfTime("no time for the stage check before the finish reservation")


def _placement_window(stage_report, time_s, opts):
    """Apply the configured placement share to available wall time as well as work.

    Under counted work, annealing can run out the enclosing wall limit before
    a specialist has written any copper. Give placement its share of the
    unreserved wall time. The caller's existing finish reservation stays in
    force. Exiting the context releases the rest for holding and routing.
    """
    from haslam import budget
    total = opts.get("budget_s")
    if stage_report is None or not budget.work_mode() or not total or not 0 < time_s < total:
        return nullcontext()
    room = budget.room()
    free = min(room, budget.kept_room())
    if not math.isfinite(free) or free <= 0:
        return nullcontext()
    share = free * time_s / total
    stage_report.setdefault("placement_windows", []).append(
        dict(available_wall_s=round(free, 3), placement_wall_s=round(share, 3)))
    return budget.keep_wall(lambda: room - share)


def _log(msg):
    print(f"[haslam.joint {time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


@dataclass
class Layout:
    board: str                                      # routed work board
    poses: dict = field(default_factory=dict)       # every footprint: uuid -> (x, y, rot, side)
    crit: set = field(default_factory=set)          # critical (locked) copper uuids
    owners: dict = field(default_factory=dict)      # critical copper uuid -> module id
    guards: dict = field(default_factory=dict)      # module id -> [guard zone tuples]
    status: dict = field(default_factory=dict)      # module id -> module-stage status
    stage: dict = field(default_factory=dict)       # module id -> {u, plane_cover} (critical copper alone)
    info: dict = field(default_factory=dict)        # stage reports


def _project(src_board, dst_board):
    """Copy the project files of src_board beside dst_board (same stem)."""
    for ext in (".kicad_pro", ".kicad_dru", ".kicad_prl", ".haslam_intent.json"):
        s = Path(src_board).with_suffix(ext)
        t = Path(dst_board).with_suffix(ext)
        if s.exists() and s.resolve() != t.resolve():
            shutil.copy2(s, t)


# Every `opts` key the stages read. haslam.joint.cli keeps these with the stages; any other --set key is a setting of
# the run (haslam.settings), which each module reads itself (the loop's, the limits, bridge.KEY, finish.KEY, ...).
STAGE_KEYS = frozenset({
    "module_clock",       # the module stage keeps its clock (haslam.route.critical_joint.optimize_modules clock=True)
    # set by haslam.joint.cli from its flags
    "keep", "no_physics", "no_modules", "budget_s", "route_parallel", "first_last_mile", "first_blocked",
    "next_stage_s",       # placement: the time of the stages after it (exact_repack takes its share; default budget_s less the placement)
    # placer and module stage
    "writer", "edge_mate", "angle_step", "module_time", "window_module_time", "drop_modules_attempt",
    # window re-placement and rip-up
    "replace_time", "replace_margin", "cong_mult", "history_scale", "bump_mm", "legal_mm", "net_mult",
    "phys_mult", "big_pads", "max_cross",
    # routing
    "window_router", "window_route_s", "window_route_max_s", "window_passes", "window_rounds",
    "window_restart_open", "window_last_mile", "min_route_s", "finish_rounds", "finish_last_mile",
    "keep_input_locks",   # routing the task input has locked stays locked through every route (a held layout's copper,
                          # haslam.module); off: after each route all locked routing but critical copper is unlocked
    "portfolio_routers", "portfolio_first_s", "portfolio_growth",
    # power-stage synthesis in the pipeline (M3, haslam.stage.integrate; all off unless stage_modules is set)
    "stage_modules",      # folder of stage modules (*.module.json, or <board id>/*.module.json): rigid macros, held copper;
                          # "auto": the run builds the board's menu itself (haslam.stage.menu, a budget of its own)
    "stage_menu_trials",  # stage_modules=auto: the stage search's trials per cell (default 16)
    "stage_menu_seed",    # stage_modules=auto: the stage search's own seed (default 0; not the run's: one menu a board)
    "stage_soft_price",   # 1: the grid router pays for cutting the stages' soft spreading copper (copper_value)
    "stage_port_rounds",  # PST9 port rounds after round 0 (a compute bound; the rounds share the route's budget)
    "stage_rank",         # "tiebreak" (default) or "pst5": the key that picks the best port round
    "stage_pick_axes",    # comma list of front.pick_space names. Explicit "W" selects watts alone.
                          # "W,displaced" weighs the routing a candidate displaces against its watts (reference point)
    "stage_soft_out",     # M3: 1: the held stage's pour outside its hot loop (a buck's output, a boost's input) is
                          # soft: other nets may cross it (the router's hard_zone; KiCad's refill cuts it)
    "stage_feed_copper",  # 1: the feed copper's width is one of the stage's freedoms (integrate.front feed modes;
                          # soft feed pours from the held stage to its source and loads, integrate.feed_copper)
    "stage_disagreement", # JSON file {cell: {objective: value}}: the default flow's judged vector (the pick's scales)
    "stage_modules_fallback",  # a second folder of stage modules: a cell none of whose stage_modules variants can be
                          # held on the placed board takes these instead (reported: which menu, how many had a legal pose)
    "stage_judge",        # K > 0: K candidates spread along the front are held, placed around and judged by the
                          # evaluator before the pick (one cell; costs K placements and K evaluations)
    # evaluation
    "drc_timeout",
})


class DeliverDefault(Exception):
    """A stage run that must deliver the default flow's own result instead (no stage is held): haslam.joint.cli then
    runs the default flow afresh, with its full budget, so the delivered board is exactly what the run would have
    produced without any stage setting."""

    def __init__(self, why, stage_report):
        super().__init__(why)
        self.why, self.stage_report = why, stage_report


class HaslamStages:
    """The real stages (see the module docstring). `opts`: the keys in STAGE_KEYS. Every other setting of a run
    (the limits, bridge.KEY, finish.KEY, ...) is read by the module it belongs to through haslam.settings. The window
    re-placement margin is replace_margin (0.3 mm); the loop's window margin is the loop's own `margin` (loop.DEFAULTS)."""

    def __init__(self, input_path, workdir, opts=None, log=_log):
        self.input = Path(input_path).resolve()
        self.wd = Path(workdir)
        self.wd.mkdir(parents=True, exist_ok=True)
        self.opts = _settings.merge("stages", {}, opts)
        self.log = log
        self.brief = None
        self.brief_error = None          # why the brief failed (physics then not checked)
        self.terms = None
        self.locked = set()
        self.module_parts = {}
        self.writer_hz = []              # hazards of KiCad's writer, one list over every pose write
        self.place_hz = {}               # placement hazards for the caller, one per code (input_locked_errors)
        self.edge_parts = set()
        self.relations = None            # the intent's relations as placement compiled them (relations_status)
        self.relations_defaults = None
        self._stage_mods = []            # (path, module) of the held power stages (haslam.stage.integrate; opt-in)
        self._stage_cells = set()
        self._stage_locks = set()        # their locked vias: kept locked through every route
        self._resume_zones = {}
        self.stage_report = {}
        self.relations_error = None

    def relations_status(self, board_path):
        """The intent's relations measured on a written board (haslam.place.relations.Bundle.status, the oracle
        `haslam place` reports), or None when the board's intent file has none. A run that did not place (a
        given start) compiles them from the brief on the input board."""
        if self.relations is None:
            from haslam.place.relations import from_brief
            board = self._load(self.input)
            self.relations, err = from_brief(board, self._ensure_brief(board), str(self.input), self.opts)
            self.relations_error = self.relations_error or err
            if self.relations is None:
                return None
        return self.relations.status(self._load(board_path), defaults=self.relations_defaults)

    # ------------------------------------------------------------------ helpers
    def _input_locks(self):
        """uuids of the routing the task input has locked, kept locked after each route when keep_input_locks is set
        (a held layout's vias, haslam.module); empty otherwise."""
        if not self.opts.get("keep_input_locks"):
            return set()
        if getattr(self, "_in_locks", None) is None:
            from haslam.route import critical_write as W
            self._in_locks = {r["uuid"] for r in W.routing(self.input) if r.get("locked")}
        return self._in_locks

    def _path(self, it, name):
        d = self.wd / f"it{it:02d}"
        d.mkdir(parents=True, exist_ok=True)
        return d / f"{name}.kicad_pcb"

    def _load(self, path):
        from haslam.board.kicad_file import load
        return load(path)

    def _all_poses(self, board):
        return {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in board.footprints}

    def _write_poses(self, src, dst, poses):
        from haslam.place.writer import write
        wrep = write(str(src), str(dst), poses, mode=self.opts.get("writer", "auto"), log=None)
        self.writer_hz += (wrep or {}).get("hazards") or []
        _project(self.input, dst)
        return dst

    def place_hazards(self):
        """Placement hazards the caller must see (the latest placement's input_locked_errors)."""
        return list(self.place_hz.values())

    def writer_hazards(self):
        """The writer's post-write hazards (haslam.board.pcbnew_io.write_hazards) over the run, one per
        code: every pose write of a run re-reads the same input, so a format upgrade or merged
        duplicate drawings repeat on each intermediate file; the entry names the input and counts
        the writes."""
        out = {}
        for h in self.writer_hz:
            code = h.get("code")
            if code not in out:
                out[code] = dict(h, objects=[str(self.input.name)],
                                 evidence=dict(h.get("evidence") or {}, writes=0))
                out[code]["evidence"].pop("op", None)
            out[code]["evidence"]["writes"] += 1
        return list(out.values())

    # ------------------------------------------------------------------ place
    def place(self, seed, time_s):
        from haslam.place.pipeline import place
        t0 = clock_now()
        board = self._load(self.input)
        self.locked = {fp.uuid for fp in board.footprints if fp.locked}
        self.edge_parts = {fp.uuid for fp in board.footprints if fp.edge_cuts}
        # exact_repack's time comes from the stages after placement: the run's budget less the placement's
        opts = dict(self.opts)
        if self.opts.get("budget_s") and "next_stage_s" not in opts:
            opts["next_stage_s"] = max(0.0, float(self.opts["budget_s"]) - float(time_s))
        smods = None
        if self.opts.get("stage_modules"):      # opt-in (M3): synthesized power stages as rigid macros
            from haslam.stage import integrate as SI
            files = SI.module_files(self.input, self.opts["stage_modules"])
            self.stage_report = dict(modules=[f.name for f in files])
            if files:
                smods = SI.load_modules(files)
                menu = SI.menus(smods)          # preserve every variant for the independent copper hold
                opts.update(stage_module_dir=str(SI.placer_dir([vs[0][0] for vs in menu.values()], self.wd)),
                            stage_macro_alternatives={Path(vs[0][0]).name: [(Path(f).name, m) for f,m in vs[1:]]
                                                      for vs in menu.values()},
                            stage_rigid=True)
                feeds = SI.feed_currents(board, self.input, smods)
                if feeds:
                    opts["stage_feeds"] = feeds
                # module.apply always writes through pcbnew. Resolve it while
                # the full placement window is still available.
                from haslam.board.pcbnew_io import kicad_python, PcbnewError
                try:
                    kicad_python()
                except PcbnewError as exc:
                    self.stage_report["hold_error"] = str(exc)
                    raise DeliverDefault(str(exc), self.stage_report) from exc
        with _placement_window(self.stage_report if smods else None, time_s, opts):
            res = place(board, seed=seed, time_s=time_s, physics=not self.opts.get("no_physics"), workers=1,
                        log=lambda m: self.log(f"place: {m}"), edge_mate=bool(self.opts.get("edge_mate")),
                        angle_step=self.opts.get("angle_step") or None, board_path=str(self.input), opts=opts)
        out = self._path(0, "placed")
        if res.poses:
            self._write_poses(self.input, out, res.poses)
        else:
            shutil.copy2(self.input, out)
            _project(self.input, out)
        rep = res.report
        self._place_args = (seed, time_s)
        if smods:
            from haslam import budget
            # now() is infinite after a wall deadline. Subtract finite
            # ledger marks so a missed hold never emits NaN.
            slot = 1 if budget.work_mode() else 0
            t_hold = budget.mark()[slot]
            res = self._hold(out, smods, res, seed, time_s, opts, board, menu=menu)
            # the hold's counted seconds, for its need fit (stage_profile: stage.hold_charged_s)
            self.stage_report["hold_charged_s"] = round(budget.mark()[slot] - t_hold, 2)
            if not self._stage_cells:           # no stage held: the default flow's own result, not a perturbed one
                raise DeliverDefault("no stage is held", self.stage_report)
            rep = res.report
        for h in rep.get("hazards") or []:
            if h.get("code") == "input_locked_errors":
                self.place_hz[h["code"]] = h
        # connectors the placer pinned to the edge stay there: the windows must not pull them in
        self.locked |= set((rep.get("edge_pinned") or {}).get("uuids") or ())
        # big parts fixed before the seed (place.pipeline._anchor_tight_parts) stay there too
        self.locked |= set((rep.get("anchored") or {}).get("uuids") or ())
        # and parts a required near placed at their fixed pin (place.pipeline._pin_near)
        self.locked |= set((rep.get("near_pinned") or {}).get("uuids") or ())
        # the intent's relations as placement compiled them: the loop's report measures them on its output
        self.relations = getattr(res, "relations", None)
        self.relations_defaults = (rep.get("relations_applied") or {}).get("defaults")
        self.relations_error = rep.get("relations_error")
        legal = bool(rep.get("legal_grid") and not rep.get("exact") and not rep.get("outline_incomplete"))
        b = self._load(out)
        if self._stage_mods:
            self._pin_members(b, self._stage_mods)
        info = dict(place=dict(seconds=round(clock_now() - t0, 1), legal=legal, hpwl=rep.get("hpwl"),
                               scorecard=(rep.get("scorecard") or {}).get("total"), budget_s=rep.get("budget_s"),
                               crossings=rep.get("crossings"), untangle=rep.get("untangle"),
                               hpwl_outliers=rep.get("hpwl_outliers"),
                               input_locked_errors=rep.get("input_locked_errors"),
                               channel=rep.get("channel_term"),
                               stops=place_stops(rep)))
        if self.stage_report:                 # opt-in (M3): what the stage integration did at placement
            info["stage"] = self.stage_report
        return Layout(board=str(out), poses=self._all_poses(b), info=info)

    def _hold(self, placed, mods, res, seed, time_s, opts, board, menu=None):
        """M3: each cell's stage held on the placed board (haslam.stage.integrate).

        Per cell the front of (variant, pose, feed copper) on the placed board (front: objective vectors, only
        dominance prunes; the parts placement will not move, i.e. locked, edge-pinned, anchored or pinned near in
        the first placement's own lists, bind the pose). The choice on it is a step of its own (pick: reference
        point). With stage_judge=K and one cell, K candidates spread along the front (shortlist; the composed pick
        among them) are each held and the other parts placed again around them (a second placement with the stage
        parts locked and the module's footprint keep-outs over its copper), each is judged by the evaluator on its
        own placement (judge: stage watts and every limit's distribution over the corners; the displaced routing
        read again on that placement, the one the router will see), the front is rebuilt from the judged values
        and the pick made on it. Without it the composed pick is held (reported as not judged). A pose that
        cannot be held is left out and the front made again; a cell with no candidate left goes to the default
        flow. The stage report carries per cell the front, the shortlist, the judged values, the pick with its
        knee and neighbours, how the composed values ranked against the judged ones, and the count of held cells.
        Returns the placement result in use."""
        from shapely.ops import unary_union
        from haslam.route import critical_write as W
        from haslam.stage import integrate as SI
        before = {r["uuid"] for r in W.routing(placed)}
        held = Path(placed).with_name("stage_held.kicad_pcb")
        lg = lambda m: self.log(f"stage: {m}")
        self.stage_report["layouts"] = res.report.get("stage_module_layouts")
        if "stage_macro_selection" in res.report:
            self.stage_report["initial_macros"] = res.report["stage_macro_selection"]
        rep0 = res.report or {}
        imm = {f.uuid for f in board.footprints if f.locked}
        imm |= {p.uuid for p in getattr(res.problem, "parts", None) or [] if not p.movable}
        for k in ("edge_pinned", "anchored", "near_pinned"):
            imm |= set((rep0.get(k) or {}).get("uuids") or ())
        menu = menu or SI.menus(mods)
        b0 = self._load(placed)
        feeds = SI.feed_currents(b0, placed, mods)
        # Specialist offers include the actual host interfaces. Keep ordinary
        # tracks in competition with both routed pour widths. Explicit user
        # settings still take precedence.
        if "stage_feed_copper" not in self.opts and any(m.get("host_poses") for _,m in mods):
            modes = SI.FEED_MODES
        else:
            modes = SI.FEED_BUILT if self.opts.get("stage_feed_copper") else ("track",)
        K = int(self.opts.get("stage_judge") or 0)
        tried, why_not, cells_rep, state = {}, {}, {}, None
        dis = None                              # {cell: objective vector} of the default flow, for the pick's scales
        if self.opts.get("stage_disagreement"):
            import json
            try:
                dis = json.loads(Path(str(self.opts["stage_disagreement"])).read_text())
            except (OSError, ValueError) as e:
                self.stage_report["disagreement_error"] = f"{type(e).__name__}: {e}"

        # the hold's pose work is counted (budget rates stage_pose, stage_exact). With a fitted need of its own
        # (haslam.budget.stage_need("stage_hold"), from the budget allocation work) it stops there and the run delivers
        # the default flow (OutOfTime). Always respect the enclosing run budget.
        from haslam import budget as B
        t_hold0 = clock_now()
        need = getattr(B, "stage_need", None)
        if need is not None and "stage_hold" in getattr(B, "NEEDS", {}):
            self.stage_report["hold_size"] = B.board_size(str(self.input))
            t_end = t_hold0 + need("stage_hold", self.stage_report["hold_size"])
        else:
            t_end = None
        self.stage_report["hold_budget_s"] = None if t_end is None else round(t_end - t_hold0, 1)
        def stop():
            return (t_end is not None and clock_now() > t_end) or min(B.room(), B.kept_room()) <= 0
        fb_menu, menu_used = {}, {c: "stage_modules" for c in menu}
        if self.opts.get("stage_modules_fallback"):
            try:
                fb_menu = SI.menus(SI.load_modules(SI.module_files(self.input, self.opts["stage_modules_fallback"])))
            except Exception as e:  # noqa: BLE001 - reported: no fallback menu
                self.stage_report["fallback_menu_error"] = f"{type(e).__name__}: {e}"
        self.stage_report["menu"] = menu_used
        # Preserve the specialist default (loss, loop, exposure). An explicit
        # "W" is a user request for the loss axis alone.
        axes = (tuple(a for a in str(self.opts["stage_pick_axes"]).split(",") if a)
                if self.opts.get("stage_pick_axes") else SI.PICK_AXES)
        feed_atlas = None
        if "spatial" in axes:
            from haslam.stage.spatial import Atlas
            feed_atlas = Atlas(b0, feeds)

        from haslam.stage.pose_pool import PosePool
        pool = PosePool(b0, imm, feeds, modes, lg, stop, feed_atlas)
        if any(m.get("path_cell") for _, m in mods):
            from haslam.excite.beliefs import board_facts
            from haslam.stage.path_screen import Context
            pool.args["path_context"] = Context(b0, feeds, board_facts(None, str(placed)))

        def decide():
            """The composed pick of every cell, in turn: ([candidate], {cell: front}). A cell none of whose
            variants has a legal pose here (or could be held) takes the fallback menu's variants instead."""
            picks, fronts, blocked = [], {}, None
            for cell in list(menu):
                if stop():
                    raise SI.OutOfTime("the stage pose search reached the run's deadline")
                fr = pool.front(cell, menu[cell], blocked)
                if not fr["front"] and menu_used[cell] == "stage_modules" and fb_menu.get(cell):
                    self.stage_report.setdefault("menu_legal", {})[cell] = dict(
                        stage_modules=dict(variants=len(fr["variants"]), with_a_legal_pose=sum(1 for v in fr["variants"] if v["poses"]),
                                           not_held=sorted(tried.get(cell) or ())))
                    menu[cell], menu_used[cell] = fb_menu[cell], "stage_modules_fallback"
                    lg(f"{cell}: no variant of the menu can be held here; the fallback menu ({len(fb_menu[cell])} variants)")
                    fr = pool.front(cell, menu[cell], blocked)
                self.stage_report.setdefault("menu_legal", {}).setdefault(cell, {})[menu_used[cell]] = dict(
                    variants=len(fr["variants"]), with_a_legal_pose=sum(1 for v in fr["variants"] if v["poses"]))
                fronts[cell] = fr
                if not fr["front"]:
                    why_not[cell] = ["no candidate has a legal pose on this board"] + [
                        f"{v['module']}: {v.get('why')}" for v in fr["variants"] if v.get("why")]
                    continue
                if "spatial" in fr:
                    self.stage_report.setdefault("spatial", {})[cell] = fr["spatial"]
                i, prep = SI.pick(fr["front"], disagreement=(dis or {}).get(cell), axes=axes,
                                  retry_counts=pool.retry_counts(fr["front"]))
                c = fr["front"][i]
                fr["pick"] = dict(index=i, **prep)
                picks.append(c)
                g = c["_sp"].footprint(tuple(c["pose"]))
                blocked = g if blocked is None else unary_union([blocked, g])
            self.stage_report["pose_reuse"] = dict(cache_hits=pool.hits, rejected=len(pool.rejected))
            return picks, fronts

        def hold(cands):
            if stop():
                raise SI.OutOfTime("the stage's hold reached the run's deadline")
            mods_k = [(c["path"], c["_m"]) for c in cands]
            poses = {c["cell"]: tuple(c["pose"]) for c in cands}
            res_k, r = self._hold_once(placed, held, mods_k, res, seed, time_s, opts, imm, poses, lg)
            if r["held"] and not r["skipped"] and not stop():
                from haslam.stage import port_escape
                try:
                    board = self._load(held)
                    r["escape"] = {h["cell"]: port_escape.inspect(board, h["locked"]) for h in r["held"]}
                    if len(menu) == len(r["held"]) and not r.get("foreign_error"):
                        h = r["held"][0]
                        groups = {item["cell"]: item["locked"] for item in r["held"]} if len(menu)>1 else None
                        evidence = port_escape.together(r["escape"]) if groups else r["escape"][h["cell"]]
                        if evidence["trapped"] and not stop():
                            trial = Path(held).with_name("stage_relieved.kicad_pcb")
                            relief = port_escape.relieve(held, trial, h["locked"], immovable=imm,
                                                         report=evidence, stop=stop, groups=groups)
                            r["port_relief"] = relief
                            if relief["accepted"]:
                                os.replace(trial, held)
                                if groups:
                                    r["escape"] = relief["after"]["cells"]
                                else:
                                    r["escape"][h["cell"]] = relief["after"]
                except Exception as exc:  # keep an otherwise legal hold if evidence is unavailable
                    r["escape_error"] = f"{type(exc).__name__}: {exc}"
            for s_ in r["skipped"]:
                c = next((c for c in cands if c["cell"] == s_["cell"]), None)
                if c is not None:
                    # Keep the rejected pose and the conflicting items even
                    # when the next candidate runs out of time.
                    if s_.get("legal"):
                        self.stage_report.setdefault("rejected_poses", []).append(
                            dict(cell=c["cell"],module=c["module"],pose=list(c["pose"]),legal=s_["legal"]))
                    tried.setdefault(c["cell"], set()).add(c["module"])
                    pool.reject(c)
                    why_not.setdefault(c["cell"], []).append(
                        f"{c['module']}: " + "; ".join(map(str, s_["why"] if isinstance(s_["why"], list) else [s_["why"]]))[:300])
            return res_k, r, mods_k

        partial = None
        try:
            picks, fronts = decide()
            for cell, fr in fronts.items():
                cells_rep[cell] = dict(considered=fr["considered"], variants=fr["variants"],
                                       front=[SI.public(c) for c in fr["front"]], pick=fr.get("pick"), judged=None)
            one = len(menu) == 1 and len(picks) == 1 and len(fronts[picks[0]["cell"]]["front"]) > 1
            short = []
            if K > 0 and one:
                cell = picks[0]["cell"]
                fr = fronts[cell]["front"]
                short = SI.shortlist(fr, K)
                if not any(c is picks[0] for c in short):
                    short[-1] = picks[0]
                if not SI.needs_judge(short):
                    cells_rep[cell]["judged"] = dict(
                        candidates=[], pick=None,
                        skipped="the shortlist is one variant at one pose (feed copper only): nothing the placed "
                                "board could change; the composed pick stands")
                    short = []
            if short:
                facts = next((m.get("facts") for _f, m in menu[cell] if m.get("facts")), None)
                judged, kept = [], []
                for n, c in enumerate(short):
                    if pool.failed(c):
                        continue
                    try:
                        res_k, r, mods_k = hold([c])
                    except SI.OutOfTime:
                        if not kept:
                            raise
                        self.stage_report["shortlist_incomplete"] = True
                        break
                    row = dict(SI.public(c), index=fr.index(c), held=cell in SI.held_cells(r), replace=r.get("replace"))
                    if row["held"]:
                        keep = Path(placed).with_name(f"stage_cand{n}.kicad_pcb")
                        shutil.copy2(held, keep)
                        _project(self.input, keep)
                        bk = self._load(keep)
                        sp = SI.StagePose(bk, c["_m"], imm, feeds, exclude={u for h in r["held"] for u in h["via_uuids"]})
                        obj = dict(c["obj"])
                        if not sp.why:      # the routing displaced, read on the placement made around this candidate
                            obj["displaced"] = sp.room(sp.placed, c["feed_mode"])
                        try:
                            # the stage and its feeds' ends, with the margin of the evaluator's own board window
                            import inspect
                            from haslam.excite.evaluate import board_window
                            mrg = inspect.signature(board_window).parameters["margin"].default
                            win = sp.window(sp.placed, mrg) if not sp.why else None
                            pt = ((c["_m"].get("judged") or {}).get("terms") or {}).get("loss.part_temp")
                            j = SI.judge(keep, cell, facts, window=win, part_temp_W=pt)
                            row.update(judge_s=j["s"], judge_peak_rss_gb=j["peak_rss_gb"], judge_window=win)
                            obj.update(j["obj"])
                            row.update(limits=j["limits"], judged_axes=sorted(j["obj"]), notes=j["notes"],
                                       judge_state=j["state"],
                                       composed_axes=sorted(k for k in obj if k not in j["obj"] and k != "displaced"))
                        except Exception as e:  # noqa: BLE001 - reported: the candidate keeps its composed values
                            row["judge_error"] = f"{type(e).__name__}: {e}"[:300]
                        row["composed"] = dict(c["obj"])
                        row["obj"] = obj
                        kept.append((row, res_k, r, keep, mods_k, c))
                    judged.append(row)
                # a candidate the evaluator could not judge (its copper model reads the loop open) has no judged
                # vector: the front is rebuilt from the judged ones, or, if none was judged, from all as composed
                ok = [k_ for k_ in kept if k_[0].get("judged_axes")]
                if ok:
                    kept = ok
                accessible = [k for k in kept if k[2].get("escape", {}).get(cell, {}).get("clear")]
                if accessible and all(k[2].get("escape", {}).get(cell, {}).get("trapped") for k in kept
                                      if not k[2].get("escape", {}).get(cell, {}).get("clear")):
                    kept = accessible
                if kept:
                    jc = [k_[0] for k_ in kept]
                    jf = SI.non_dominated(jc)
                    i, prep = SI.pick(jf, disagreement=(dis or {}).get(cell))
                    win = next(k_ for k_ in kept if k_[0] is jf[i])
                    for row in jc:
                        row["on_judged_front"] = any(row is x for x in jf)
                    cells_rep[cell]["judged"] = dict(
                        candidates=judged, pick=dict(index=judged.index(jf[i]), front_index=jf[i]["index"], **prep),
                        agreement=SI.agreement([(row["composed"], row["obj"]) for row in jc]),
                        same_as_composed_pick=win[5] is picks[0])
                    state = (win[1], win[2], win[3], win[4], [win[5]])
                else:
                    cells_rep[cell]["judged"] = dict(candidates=judged, pick=None)
            while state is None and picks:              # the composed picks, held together
                if not any(pool.failed(c) for c in picks):
                    res_k, r, mods_k = hold(picks)
                    if not any(pool.failed(c) for c in picks):
                        keep = Path(placed).with_name("stage_pick.kicad_pcb")
                        shutil.copy2(held, keep)
                        state = (res_k, r, keep, mods_k, picks)
                        # A legal module may strand a host control pin. Compare one
                        # alternative at the same reservation, preserving the legal
                        # board if the trial fails, times out or lacks evidence.
                        if len(menu) == len(picks) == 1 and not stop():
                            cell = picks[0]["cell"]
                            blocked = r.get("escape", {}).get(cell, {}).get("trapped")
                            alternatives = [c for c in fronts[cell]["front"] if not pool.failed(c)
                                            and (c["pose"], c["module"]) != (picks[0]["pose"], picks[0]["module"])]
                            if blocked and alternatives:
                                i, _ = SI.pick(alternatives, disagreement=(dis or {}).get(cell), axes=axes)
                                trial = alternatives[i]
                                attempt = dict(cell=cell, trapped=blocked, pose=list(trial["pose"]), accepted=False)
                                self.stage_report.setdefault("escape_trials", []).append(attempt)
                                try:
                                    res2, r2, mods2 = hold([trial])
                                    attempt.update(escape=r2.get("escape"), skipped=r2.get("skipped"),
                                                   error=r2.get("escape_error") or r2.get("foreign_error"))
                                    if (cell in SI.held_cells(r2) and not r2.get("foreign_error")
                                            and r2.get("escape", {}).get(cell, {}).get("clear")):
                                        state = (res2, r2, held, mods2, [trial])
                                        attempt["accepted"] = True
                                except Exception as exc:
                                    attempt["error"] = f"{type(exc).__name__}: {exc}"
                        break
                    # A rejected neighbour can consume the rest of the pose
                    # budget. Save the post-legalization board before retrying.
                    # The final routing, module and release gates still apply.
                    survivors = SI.held_cells(r)
                    if (survivors and not r.get("foreign_error")
                            and all(h.get("legal") for h in r["held"])
                            and (partial is None or len(survivors) > len(partial[4]))):
                        kept = [c for c in picks if c["cell"] in survivors and not pool.failed(c)]
                        if len(kept) == len(survivors):
                            keep = Path(placed).with_name("stage_partial.kicad_pcb")
                            shutil.copy2(held, keep)
                            partial = (res_k, r, keep, mods_k, kept)
                picks, fronts = decide()                # without the poses that were not held
                for cell, fr in fronts.items():
                    cells_rep.setdefault(cell, {}).update(front=[SI.public(c) for c in fr["front"]], pick=fr.get("pick"),
                                           variants=fr["variants"], considered=fr["considered"])
        except Exception as e:  # noqa: BLE001 - opt-in: a failed hold leaves the placed board as the default flow has it
            self.stage_report["hold_error"] = f"{type(e).__name__}: {e}"
            if not isinstance(e, SI.OutOfTime) or partial is None:
                self.stage_report["summary"] = dict(cells=len(menu), held=0, not_held={
                    c: dict(why=[f"hold failed: {type(e).__name__}: {e}"]) for c in menu})
                self.log(f"stage: hold failed ({type(e).__name__}: {e}); default flow")
                return res
            self.stage_report["partial_on_timeout"] = sorted(SI.held_cells(partial[1]))
            self.log(f"stage: retry timed out, keeping {len(partial[4])} previously held cells")
            state = partial
        self.stage_report["front"] = cells_rep
        if state is None:
            self.stage_report["summary"] = dict(cells=len(menu), held=0, judged=bool(K), not_held={
                c: dict(why=why_not.get(c) or ["not held"], variants_tried=sorted(tried.get(c) or ())) for c in menu})
            return res
        res, r, keep, mods, cands = state
        shutil.copy2(keep, placed)
        _project(self.input, placed)
        r["immovable"] = len(imm)
        self.stage_report.update(hold=r)
        self._stage_cells = SI.held_cells(r)
        self._stage_feed_modes = {c["cell"]: c["feed_mode"] for c in cands if c["cell"] in self._stage_cells}
        self.stage_report["summary"] = dict(
            cells=len(menu), held=len(self._stage_cells), judged=bool(K and cells_rep and any(
                (v.get("judged") or {}).get("pick") for v in cells_rep.values())),
            chosen={c["cell"]: dict(module=c["module"], pose=c["pose"], feed_mode=c["feed_mode"],
                                    port_class=c.get("port_class"), moved_mm=c.get("moved_mm"),
                                    snap_mm=next((h.get("snap_mm") for h in r["held"] if h["cell"] == c["cell"]), None),
                                    legal=(r.get("legal") or {}).get(c["cell"]))
                    for c in cands if c["cell"] in self._stage_cells},
            not_held={c: dict(why=why_not.get(c) or ["not held"], variants_tried=sorted(tried.get(c) or ()))
                      for c in menu if c not in self._stage_cells})
        self._stage_mods = [(f, m) for f, m in mods if (m.get("source") or {}).get("cell") in self._stage_cells]
        self._stage_locks = {x["uuid"] for x in W.routing(placed) if x["locked"] and x["uuid"] not in before}
        return res

    def _rehold(self, placed, replacement, held, keep, imm, poses, lg, report):
        """Transfer the *actual* second placement to the bare host before retaining a subset.

        res2.poses may omit locked members, including those of the rejected stage.
        Reusing the old host loses the moves that cleared surviving modules.
        Applying again on top of the new host would duplicate their copper.
        """
        from haslam.stage import integrate as SI
        requested = {m["source"]["cell"] for _, m in keep}
        if replacement and requested:
            _require_check_room()
            with tempfile.TemporaryDirectory(prefix="rehold-", dir=Path(held).parent) as tmp:
                bare = Path(tmp) / "host.kicad_pcb"
                candidate = Path(tmp) / "held.kicad_pcb"
                host = self._load(placed)
                original = self._all_poses(host)
                target = self._all_poses(self._load(replacement))
                fixed = set(imm) | {fp.uuid for fp in host.footprints if fp.locked}
                moved = {u: p for u, p in target.items() if original.get(u) != p}
                if target.keys() == original.keys() and not fixed.intersection(moved):
                    self._write_poses(placed, bare, moved)
                    trial = SI.hold(bare, candidate, keep, log=lg, immovable=imm, poses=poses)
                    if self.opts.get("stage_soft_out"):
                        SI.soften_out(candidate, SI.held_cells(trial))
                    if SI.held_cells(trial) == requested:
                        b = self._load(candidate)
                        route = {t.uuid: t for t in host.tracks + host.vias}
                        copper = b.tracks + b.vias
                        new_ids = [u for h in trial["held"] for u in h["via_uuids"]]
                        kept = {t.uuid: t for t in copper if t.uuid in route}
                        added = [t.uuid for t in copper if t.uuid not in route]
                        if (self._all_poses(b) == target and kept == route
                                and len(kept) + len(added) == len(copper)
                                and len(set(added)) == len(added) and sorted(added) == sorted(new_ids)):
                            shutil.copy2(candidate, held)
                            report["reused_placement"] = True
                            return trial
        report["reused_placement"] = False
        return SI.hold(placed, held, keep, log=lg, immovable=imm, poses=poses)

    def _hold_once(self, placed, held, mods, res, seed, time_s, opts, imm, poses, lg):
        """One hold of `mods` at `poses` on the placed board into `held` (placed is not changed), the other parts
        placed again around the stages where they lie on them: (placement result, report)."""
        from haslam.place.pipeline import place
        from haslam.stage import integrate as SI
        r = SI.hold(placed, held, mods, log=lg, overlap_ok=True, immovable=imm, poses=poses)
        if self.opts.get("stage_soft_out"):
            SI.soften_out(held, SI.held_cells(r))
        cells = SI.held_cells(r)
        clash = {h["cell"] for h in r["held"] if h.get("conflicts")}
        replaced, first_result = None, res
        if clash:
            t0 = clock_now()
            _project(self.input, held)
            o2 = {k: v for k, v in opts.items() if k not in ("stage_module_dir", "stage_rigid", "stage_macro_alternatives")}
            with _placement_window(self.stage_report, time_s, opts):
                res2 = place(self._load(held), seed=seed, time_s=time_s, physics=not self.opts.get("no_physics"),
                             workers=1, log=lambda m: self.log(f"place (around stages): {m}"),
                             edge_mate=bool(self.opts.get("edge_mate")), angle_step=self.opts.get("angle_step") or None,
                             board_path=str(held), opts=o2)
            re_ = Path(placed).with_name("stage_replaced.kicad_pcb")
            if res2.poses:
                self._write_poses(held, re_, res2.poses)
            else:
                shutil.copy2(held, re_)
                _project(self.input, re_)
            left = SI.board_conflicts(re_, mods, cells, held_vias={u for h in r["held"] for u in h["via_uuids"]})
            r["replace"] = dict(seconds=round(clock_now() - t0, 1), conflicts_before=sorted(clash),
                                conflicts_after=left)
            if left:            # still on top of a stage: hold none of the clashing cells
                survivors = cells - left.keys()
                keep = [(f, m) for f, m in mods if (m.get("source") or {}).get("cell") in survivors]
                r2 = self._rehold(placed, re_, held, keep, imm, poses, lg, r["replace"])
                if r["replace"]["reused_placement"]:
                    res = res2
                    replaced = re_
                r["held"], r["skipped"] = r2["held"], r["skipped"] + r2["skipped"] + [
                    dict(cell=c, why=["after placing again: " + w for w in left[c]]) for c in left]
            else:
                shutil.copy2(re_, held)
                res = res2
                replaced = re_
        SI.drop_keepouts(held, held)
        _project(self.input, held)
        if r["held"]:                       # KiCad's verdict on each held stage as placed; synthesized again if not
            _require_check_room()
            r["legal"] = SI.legalize(held, mods, r, self.wd / "it00" / "stage_legal", log=lg)
        if r["held"]:
            # a stage that splits another net's pads (its vias and pours cutting that net's pour) is not held: the
            # router joins pads through pours and would leave the cut-off ones open
            _require_check_room()
            try:
                cuts = SI.foreign_cuts(held, r, self.wd / "it00" / "stage_foreign")
            except Exception as e:  # noqa: BLE001 - reported; the hold stands unchecked
                cuts, r["foreign_error"] = {}, f"{type(e).__name__}: {e}"[:300]
            if cuts:
                r["foreign_cuts"] = {c: {n: list(v) for n, v in d.items()} for c, d in cuts.items()}
                survivors = SI.held_cells(r) - cuts.keys()
                keep = [(f, m) for f, m in mods if (m.get("source") or {}).get("cell") in survivors]
                r["after_foreign_cuts"] = {}
                r2 = self._rehold(placed, replaced, held, keep, imm, poses, lg, r["after_foreign_cuts"])
                if not r["after_foreign_cuts"]["reused_placement"]:
                    res = first_result
                r["held"], r["skipped"] = r2["held"], r["skipped"] + r2["skipped"] + [
                    dict(cell=c, why=[f"splits {n}'s pads into {a} pieces (without the stage {b})"
                                      for n, (a, b) in sorted(d.items())]) for c, d in cuts.items()]
                SI.drop_keepouts(held, held)
                _project(self.input, held)
                if r["held"]:
                    _require_check_room()
                    r["legal"] = SI.legalize(held, mods, r, self.wd / "it00" / "stage_legal", log=lg)
        return res, r

    def _stage_route(self, lay, seed, time_s):
        """M3 route: the soft-copper price, PST9 port rounds (each with an equal share of the route's budget), the best
        round by stage_key, then the soft spreading zones written as the lowest-priority pours."""
        from haslam.stage import integrate as SI
        wd = self.wd / "it00" / "stage"
        wd.mkdir(parents=True, exist_ok=True)
        extra = {}
        escape = (self.stage_report.get("hold") or {}).get("escape") or {}
        if any(p["status"] == "via" for cell in escape.values() for p in cell.get("ports", ())):
            extra["stage_escape"] = escape
        if self.opts.get("stage_soft_price"):
            try:
                items, r = SI.soft_price(lay.board, self._stage_mods, self._stage_cells, wd,
                                         log=lambda m: self.log(f"stage: {m}"))
                extra["stage_soft"] = items
                self.stage_report["soft_price"] = r
            except Exception as e:  # noqa: BLE001 - opt-in: unpriced, reported
                self.stage_report["soft_price_error"] = f"{type(e).__name__}: {e}"
        fzones = []
        feeds = SI.feed_currents(self._load(lay.board), lay.board, self._stage_mods)
        if feeds:
            extra["stage_feeds"] = feeds        # the judged loads, for the plan's width_current_margin
        fmodes = getattr(self, "_stage_feed_modes", None) or {}
        R = int(self.opts.get("stage_port_rounds") or 0)
        share = time_s / (1 + R)
        mode = self.opts.get("stage_rank") or "tiebreak"
        rounds, best, state, src = [], None, {}, lay.board
        for k in range(1 + R):
            ex = dict(extra)
            rr = dict(round=k)
            prep = None
            if k > 0:
                win, prep = SI.port_round(src, self._stage_mods, self._stage_cells, state)
                rr["ports"] = prep
                if not win:
                    rr["stop"] = "no port to negotiate"
                    rounds.append(rr)
                    break
                ex["stage_ports"] = win
            new = self.route(lay, 0, seed, share, _stage=(ex, k))
            ri = new.info["route"]
            if "stage_branches" in ri:
                rr["stage_branches"] = ri["stage_branches"]
            rr.update(unconnected=ri.get("unconnected"), errors=ri.get("errors"))
            if R:
                key, sc = SI.stage_key(new.board, ri.get("unconnected") or 0, ri.get("errors") or 0, mode=mode)
                rr.update(key=list(key), cells=sc.get("cells"))
            else:
                key = (0,)
            if best is None or key < best[0]:
                best = (key, new, k)
            rounds.append(rr)
            src = new.board
            if prep and all(c.get("converged") for c in prep if "converged" in c):
                rr["stop"] = "converged"
                break
        else:
            if R:
                rounds[-1]["stop"] = f"round bound {R} (compute bound)"
        new = best[1]
        if any(v != "track" for v in fmodes.values()):      # the feed pours, along the tracks the router laid
            try:
                fzones, frep = SI.feed_copper(self._load(new.board), self._stage_mods, self._stage_cells, feeds, fmodes)
                self.stage_report["feed_copper"] = frep
            except Exception as e:  # noqa: BLE001 - opt-in: no feed pours, reported
                self.stage_report["feed_copper_error"] = f"{type(e).__name__}: {e}"
        _project(self.input, new.board)
        # Fund the original and the first proposed refill once. Rejected
        # proposals do not open fresh windows for subsequent attempts.
        with initial_checks(new.board, "spread", 2, following=2):
            n, checked = self._stage_spread(new.board, wd, fzones)
            opened = self._stage_open(new.board, checked)
        selected = {net for row in self.stage_report["spread_trials"] if row["kept"] for net in row["feed_nets"]}
        for feed in self.stage_report.get("feed_copper", []):
            feed["selected_for_spread"] = feed["net"] in selected
        if opened:
            # a stage net the router left open (most often far from the stage: a test point, a connector pin) is an
            # unconnected item like any other: the board is not clean, so cli runs the default flow and delivers
            # the board KiCad finds cleaner (cli.cleaner). It no longer forces the default flow by itself: on boards
            # the default flow does not finish either, that dropped every hold (round 5: 5 boards).
            self.stage_report["open_after_routing"] = opened
        self.stage_report.update(rounds=rounds, best_round=best[2], soft_zones=n)
        new.info["stage"] = self.stage_report
        return new

    def _stage_spread(self, board_path, wd, feeds):
        """Optional spreading must not cut the host's return or create new DRC errors.

        If all feeds fail together, first release the largest copper claim,
        then try module spreading alone. Each trial starts from identical
        routed copper. Keep that copper on any check failure.
        """
        from haslam import proc
        from haslam.route import drc, journal
        from haslam.stage import integrate as SI, legal

        trials = self.stage_report["spread_trials"] = []
        original = None
        proposals = []
        if feeds:
            proposals.append(("combined", feeds))
            if len({z[0] for z in feeds}) > 1:
                from shapely.geometry import Polygon
                area = {}
                for net, _, rings, *_ in feeds:
                    area[net] = area.get(net, 0.0) + Polygon(rings[0], rings[1:]).area
                largest = max(sorted(area), key=area.get)
                proposals.append(("reduced", [z for z in feeds if z[0] != largest]))
        proposals.append(("module", ()))
        for name, extra in proposals:
            folder = wd / name
            row = dict(proposal=name, feed_nets=sorted({z[0] for z in extra}), kept=False)
            trials.append(row)
            try:
                staged = drc.stage_board(board_path, self.input, folder)
                count = SI.add_soft(staged, staged, self._stage_mods, self._stage_cells, extra=extra)
                row["zones"] = count
                if not count:
                    continue
                if original is None:
                    original = drc.run(str(board_path), str(wd / "before_spread.json"))
                candidate = drc.run(str(staged), str(folder / "drc.json"))
                check = legal.compare(candidate, original)
                worse = journal.judge([original], candidate)
                row.update(before=drc.summary(original), after=drc.summary(candidate),
                           nets_more_open=check["unconnected_nets"], new_errors=check["new_errors"],
                           new_items=worse)
                if check["ok"] and not worse:
                    proc.publish(staged, board_path)
                    row["kept"] = True
                    return count, candidate
                self.log(f"stage: rejected {name} spreading, nets more open {row['nets_more_open']}, "
                         f"new errors {worse}")
            except Exception as exc:
                row["error"] = f"{type(exc).__name__}: {exc}"[:300]
                self.log(f"stage: spreading skipped: {row['error']}")
                break
        return 0, original

    def _stage_open(self, board_path, checked=None):
        """{cell: [net]}: held cells whose own input, switch or output net KiCad's DRC (zone refill) finds unconnected
        on the routed board (ground is left out: an open ground item elsewhere on the board is not the stage's)."""
        from haslam.route import drc
        from haslam.stage.legal import summarize
        try:
            d = self.wd / "it00" / "stage" / "open_check"
            d.mkdir(parents=True, exist_ok=True)
            if checked is None:
                checked = drc.run(str(board_path), str(d / "drc.json"))
            else:
                (d / "drc.json").write_text(json.dumps(checked), encoding="utf-8")
            _by_type, by_net, _u, _e = summarize(checked)
        except Exception as e:  # noqa: BLE001 - reported; without KiCad's verdict the board is delivered as routed
            self.stage_report["open_check_error"] = f"{type(e).__name__}: {e}"
            return {}
        out = {}
        for _f, m in self._stage_mods:
            nets = [(m.get("nets") or {}).get(r) for r in ("vin", "sw", "sw_out", "vout")]
            bad = sorted(n for n in nets if n and by_net.get(n))
            if bad:
                out[(m.get("source") or {}).get("cell")] = bad
        return out

    def _pin_members(self, board, modules):
        """Keep joint repair windows off rigid cells without writing user locks."""
        refs = set()
        for _, module in modules:
            refs.add(module["anchor"]["ref"])
            refs.update(slot["ref"] for slot in module["slots"])
        self.locked.update(f.uuid for f in board.footprints if f.ref in refs)
        return sorted(refs)

    def layout_from(self, board_path):
        """A Layout from a placed board (no loop placement: e.g. the human placement)."""
        out = self._path(0, "placed")
        shutil.copy2(board_path, out)
        _project(self.input, out)
        b = self._load(out)
        self._resume_zones = {}
        if any((z.name or "").startswith("haslam-pst:") for z in b.zones):
            original = self._load(self.input)
            def identity(board):
                return sorted((f.uuid, f.ref, f.lib_id, sorted((p.number, p.net or "") for p in f.pads))
                              for f in board.footprints)
            if identity(original) != identity(b):
                raise ValueError("cannot resume specialist copper on a different circuit")
            inherited = {z.uuid for z in original.zones}
            for z in b.zones:
                if z.uuid in inherited or z.footprint or not (z.name or "").startswith("haslam-pst:"):
                    continue
                if not z.uuid or z.uuid in self._resume_zones:
                    raise ValueError("ambiguous resumed zone identity")
                self._resume_zones[z.uuid] = z
            if self._resume_zones:
                self._stage_locks.update(x.uuid for group in (b.tracks, b.vias) for x in group if x.locked)
                self.stage_report["resume"] = dict(zones=len(self._resume_zones), locks=len(self._stage_locks))
        self.locked = {fp.uuid for fp in b.footprints if fp.locked}
        if self._resume_zones:
            # Recover ownership only. Re-running the stage would duplicate its copper.
            from haslam.stage import integrate as SI
            names = {z.name for z in self._resume_zones.values()}
            held = []
            for key in ("stage_modules", "stage_modules_fallback"):
                root = self.opts.get(key)
                if root:
                    for path, mod in SI.load_modules(SI.module_files(self.input, root)):
                        cell = SI.cell_of(mod)
                        if cell and any(n.startswith(f"haslam-pst:{cell}:") for n in names):
                            held.append((path, mod))
            self.stage_report["resume"]["pinned"] = self._pin_members(b, held)
        self.edge_parts = {fp.uuid for fp in b.footprints if fp.edge_cuts}
        return Layout(board=str(out), poses=self._all_poses(b))

    def _ensure_brief(self, board):
        if self.brief is None:
            try:
                from haslam.circuit.brief import build
                self.brief = build(board)
            except Exception as e:
                self.log(f"brief failed ({type(e).__name__}: {e})")
                self.brief_error = f"{type(e).__name__}: {e}"
                self.brief = {"structures": [], "nets": {}, "parts": {}}
            from haslam.route.critical_modules import modules_from_brief
            self.module_parts = {m.id: list(m.parts) for m in modules_from_brief(self.brief)}
            try:
                from haslam.place.stubs import make_terms
                self.terms, _ = make_terms(board, self.brief)
            except Exception as e:
                self.log(f"place terms failed ({type(e).__name__}: {e})")
                self.terms = None
        return self.brief

    # ------------------------------------------------------------------ module stage
    def modules(self, lay, it, only=None, window_parts=None, time_s=None):
        """Module stage on lay.board (all modules, or `only` with the parts outside
        `window_parts` locked). Returns a new Layout (routing as before plus new copper)."""
        from haslam.route.critical import Session, write_joint
        from haslam.route.critical_joint import optimize_modules
        t0 = clock_now()
        board = self._load(lay.board)
        brief = self._ensure_brief(board)
        out = self._path(it, "modules")
        new = Layout(board=str(out), poses=dict(lay.poses), crit=set(lay.crit), owners=dict(lay.owners),
                     guards=dict(lay.guards), status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))
        if only is not None and not only:
            shutil.copy2(lay.board, out)
            _project(self.input, out)
            new.info["modules"] = dict(skipped="no module in the window")
            return new
        locked = set(self.locked)
        if window_parts is not None:
            locked |= {fp.uuid for fp in board.footprints if fp.uuid not in set(window_parts)}
        t_mod = time_s if time_s is not None else float(self.opts.get("module_time", 90.0))
        if time_s is None and self.opts.get("budget_s"):
            t_mod = max(t_mod, 0.05 * float(self.opts["budget_s"]))   # a long budget: more module search
        try:
            sess = Session(lay.board, brief=brief, opts=dict(rails="none"), log=lambda m: None, board=board,
                           terms=self.terms)
            moved, copper, rep = optimize_modules(board, brief, terms=self.terms, locked=sorted(locked),
                                                  log=lambda m: self.log(f"modules: {m}"), time_s=t_mod, session=sess,
                                                  rails=only is None, modules=None if only is None else list(only),
                                                  clock=bool(self.opts.get("module_clock", True)), t_start=t0)
        except Exception as e:
            import traceback
            traceback.print_exc(file=sys.stderr)
            self.log(f"module stage failed: {type(e).__name__}: {e}")
            shutil.copy2(lay.board, out)
            _project(self.input, out)
            new.info["modules"] = dict(error=f"{type(e).__name__}: {e}")
            return new
        owners = {}
        for item in sess.space.routed:
            if item.uuid and item.owner:
                owners[item.uuid] = str(item.owner[0])
        guards = {}
        mods = list(sess.modules)
        try:
            for m in mods:
                sess.modules = [m]
                g = sess.guards()
                if g:
                    guards[m.id] = g
        finally:
            sess.modules = mods
        write_joint(lay.board, out, moved, copper, hazards=self.writer_hz)
        _project(self.input, out)
        new.poses.update({u: tuple(p) for u, p in moved.items()})
        new.crit |= {c.uuid for c in copper}
        new.owners.update(owners)
        for m in mods:
            new.status[m.id] = m.status
            new.guards.pop(m.id, None)
        new.guards.update(guards)
        new.stage = self._stage_values(out, it)
        dt_mod = clock_now() - t0
        new.info["modules"] = dict(seconds=round(dt_mod, 1), budget_s=round(t_mod, 1),
                                   stop="clock" if float(rep.get("seconds") or 0.0) >= 0.95 * t_mod else "done",
                                   moved=sorted(rep.get("moved") or {}),
                                   copper=len(copper), clock=rep.get("clock"), opt_phase_s=rep.get("phase_s"),
                                   modules=[dict(id=m["id"], u0=m.get("u0"), u=m.get("u"),
                                                                     status=m.get("status"))
                                                                for m in rep.get("modules") or []])
        return new

    def _stage_values(self, board_with_crit, it):
        """{module id: {u, plane_cover}} on the critical copper alone."""
        from haslam.route.critical_recheck import locked_only, stage_values
        lo = self._path(it, "crit_only")
        try:
            locked_only(board_with_crit, lo)
            _project(self.input, lo)
            return stage_values(lo, self.brief, terms=self.terms)
        except Exception as e:
            self.log(f"stage values failed: {type(e).__name__}: {e}")
            return {}

    # ------------------------------------------------------------------ route
    def release_near(self, lay, spots, reach=1.0):
        """Module ids whose critical copper lies on an unrouted connection's corridor (its
        items' segment grown by `reach` mm) or that a spot names by its parts: the copper
        that may be what blocks the last connections."""
        from shapely.geometry import LineString, Point

        from .ripup import _geom
        b = self._load(lay.board)
        corr = []
        for sp in spots:
            pts = list(sp.points)
            g = LineString(pts) if len(pts) >= 2 else Point(pts[0])
            corr.append(g.buffer(reach))
        out = set()
        for it in list(b.tracks) + list(b.vias):
            m = lay.owners.get(it.uuid)
            if m and it.uuid in lay.crit and any(_geom(it).intersects(c) for c in corr):
                out.add(m)
        refs = {r for sp in spots for r in sp.refs}
        ref_of = {fp.uuid: fp.ref for fp in b.footprints}
        for m, parts in self.module_parts.items():
            if any(ref_of.get(u) in refs for u in parts) and any(o == m for o in lay.owners.values()):
                out.add(m)
        return sorted(out)

    def release(self, lay, modules):
        """A layout whose `modules` give up their critical copper (unlocked: ordinary wiring
        the bridge may keep or rip) and their guard pours."""
        from haslam.route import critical_write as W
        mods = set(modules)
        uu = {u for u, m in lay.owners.items() if m in mods}
        out = Path(lay.board).with_name(Path(lay.board).stem + "_released.kicad_pcb")
        W.edit(lay.board, out, unlock=sorted(uu))
        _project(self.input, out)
        return Layout(board=str(out), poses=dict(lay.poses), crit=set(lay.crit) - uu,
                      owners={u: m for u, m in lay.owners.items() if u not in uu},
                      guards={m: g for m, g in lay.guards.items() if m not in mods},
                      status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))

    def _last_mile(self, board, it, nets, crit, deadline=None):
        """haslam.route.lastmile.close on a routed window's `nets` (those that are still split
        are joined by the grid router, ripping other nets' unlocked tracks in the way);
        `board` is replaced in place when anything was joined; the new copper is left
        unlocked (ordinary wiring for later windows). `deadline` (clock_now()): no join
        starts after it. Returns its report (None: nothing)."""
        from haslam.board import pcbnew_io
        from haslam.route import bridge as BR
        from haslam.route import constraints, lastmile
        from haslam.route import critical_write as W
        t0 = clock_now()
        d = self.wd / f"it{it:02d}" / "lastmile"
        d.mkdir(parents=True, exist_ok=True)
        try:
            info = pcbnew_io.export_dsn(board, d / "kicad.dsn")
            sev = BR.severities(board)
            plan = constraints.plan(info, board, dict(severities=sev))
            fills = pcbnew_io.zone_fills(board)["zones"]
            cand = d / "cand.kicad_pcb"
            r = lastmile.close(board, info, plan, fills, cand, nets=sorted(nets), sev=sev,
                               fixed=set(crit) | self._stage_locks | self._input_locks(),
                               log=lambda m: None, deadline=deadline)
        except Exception as e:  # noqa: BLE001 - the routed window stands
            return dict(error=f"{type(e).__name__}: {e}", seconds=round(clock_now() - t0, 1))
        if r.get("joined"):
            W.edit(cand, board, unlock=[u for u in r.get("added") or [] if u not in crit])
            _project(self.input, board)
        return dict(joined=r.get("joined"), failed=r.get("failed"), ripped=len(r.get("ripped") or []),
                    seconds=round(clock_now() - t0, 1))

    def close_open(self, lay, it, nets, time_s):
        """The kept board's last mile when no finishing stage could run: lastmile.close on
        `nets` (its open connections' nets) over the whole board, critical copper fixed, for
        about `time_s`. Returns a new Layout (the board unchanged when nothing was joined)."""
        t0 = clock_now()
        out = self._path(it, "routed")
        shutil.copy2(lay.board, out)
        _project(self.input, out)
        lm = self._last_mile(out, it, nets, lay.crit, deadline=t0 + float(time_s))
        self.log(f"last mile on the kept board, {len(nets)} nets: {last_mile_line(lm)}")
        new = Layout(board=str(out), poses=dict(lay.poses), crit=set(lay.crit), owners=dict(lay.owners),
                     guards=dict(lay.guards), status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))
        new.info["route"] = dict(seconds=round(clock_now() - t0, 1), status="last mile", finish="last mile",
                                 last_mile=lm, budget_s=round(float(time_s), 1))
        return new

    @property
    def finish_restarts(self):
        """True when the finishing stage is a restart portfolio (--route-parallel P > 1): it
        has its own restarts, so the loop's second (release) finishing try is not needed."""
        return int(self.opts.get("route_parallel", 1) or 1) > 1

    @property
    def window_route_s(self):
        """A window's router budget: window_route_s (60 s), doubled after each window whose
        router ran out of time, up to window_route_max_s (default max(60 s, 5 % of the
        budget)); halved back towards 60 s after one that completed in under a quarter."""
        return float(getattr(self, "_win_s", None) or self.opts.get("window_route_s", 60.0))

    def _adapt_window_s(self, rep):
        r = rep.get("router") or {}
        base = float(self.opts.get("window_route_s", 60.0))
        cap = float(self.opts.get("window_route_max_s", max(base, 0.05 * float(self.opts.get("budget_s") or 0))))
        cur = self.window_route_s
        if r.get("autorouter_stop") == "TIMED_OUT" or r.get("timed_out"):
            new = min(cap, 2 * cur)
        elif r.get("seconds") is not None and r["seconds"] < 0.25 * cur:
            new = max(base, cur / 2)
        else:
            new = cur
        if new != cur:
            self.log(f"window router budget {cur:.0f}s -> {new:.0f}s")
        self._win_s = new

    def _route_window(self, locked, raw, it, seed, time_s):
        """haslam.route.incremental.route_open on a window; with --route-parallel P > 1 and
        connections left open, two more differently seeded runs at once, the one leaving the
        fewest open kept (ties: the earliest)."""
        from concurrent.futures import ThreadPoolExecutor

        from haslam.route.incremental import route_open
        P = int(self.opts.get("route_parallel", 1) or 1)
        wd = self.wd / f"it{it:02d}" / "incremental"
        ropts = dict(keep=bool(self.opts.get("keep")), passes=int(self.opts.get("window_passes", 3)))

        def one(k, out, budget):
            # each restart draws its uuids from its own seeded stream (a thread does not inherit the run's scope, and
            # two threads sharing one stream would interleave in a racy order)
            import hashlib
            from haslam.route.critical_write import seeded_uuids, uuid_seed
            with seeded_uuids(uuid_seed("route_window", it, k, seed, hashlib.sha256(Path(locked).read_bytes()).hexdigest())):
                return _one(k, out, budget)

        def _one(k, out, budget):
            return route_open(locked, out, seed=seed + 7919 * k, time_s=budget, workdir=wd / f"r{k}" if k else wd,
                              opts=ropts, log=lambda m: self.log(f"incremental{'' if not k else ' #' + str(k)}: {m}"))
        t0 = clock_now()
        rep = one(0, raw, time_s)
        left = time_s - (clock_now() - t0)
        open0 = (rep.get("router") or {}).get("incomplete")
        # restarts help a window left with a few open connections; one that ran out of time
        # (many open) would only run out of time again
        timed_out = (rep.get("router") or {}).get("autorouter_stop") == "TIMED_OUT" or \
            (rep.get("router") or {}).get("timed_out")
        if (P < 2 or rep.get("status") != "routed" or not open0 or timed_out or left < 8.0
                or open0 > int(self.opts.get("window_restart_open", 8))):
            return rep
        outs = [raw.with_name(f"{raw.stem}.r{k}{raw.suffix}") for k in (1, 2)]
        with ThreadPoolExecutor(2) as ex:
            reps = list(ex.map(lambda ko: one(ko[0], ko[1], left), zip((1, 2), outs)))
        best, best_open = None, open0
        for k, (r, o) in enumerate(zip(reps, outs), 1):
            n = (r.get("router") or {}).get("incomplete")
            if r.get("status") == "routed" and n is not None and n < best_open and o.exists():
                best, best_open = (k, r, o), n
        self.log(f"incremental restarts: open {open0} -> "
                 f"{[(r.get('router') or {}).get('incomplete') for r in reps]}, kept #{best[0] if best else 0}")
        if best is None:
            return dict(rep, restarts=[(r.get("router") or {}).get("incomplete") for r in reps])
        shutil.copy2(best[2], raw)
        return dict(best[1], restarts=[open0] + [(r.get("router") or {}).get("incomplete") for r in reps], restart_kept=best[0])

    def _route_portfolio(self, lay, it, seed, time_s, t0):
        """The finishing stage as haslam.route.portfolio: the current placement with the loop's
        routing removed (the input's own copper kept) routed by parallel, growing, differently
        seeded restarts of critical_cli --last-mile-soft (first: its clean board is preferred,
        it redoes the module copper) and the bridge. The module ids stay, so the recheck judges
        the same modules as for the incumbent."""
        from haslam.route import critical_write as W
        from haslam.route import portfolio
        d = self.wd / f"it{it:02d}" / "portfolio"
        d.mkdir(parents=True, exist_ok=True)
        keep = {r["uuid"] for r in W.routing(self.input)}
        inp = d / "placed.kicad_pcb"
        held = self._input_locks() | self._stage_locks
        keep.update(held)
        cur = W.routing(lay.board)
        W.edit(lay.board, inp, remove=[r["uuid"] for r in cur if r["uuid"] not in keep],
               unlock=[r["uuid"] for r in cur if r["locked"] and r["uuid"] not in held] if held else "all",
               drop_guards=True)
        _project(self.input, inp)
        routers = self.opts.get("portfolio_routers") or [["haslam.route.critical_cli", ["--last-mile-soft"]],
                                                          ["haslam.route.cli", []]]
        P = int(self.opts.get("route_parallel", 1))
        raw = self._path(it, "route_raw")
        rep = portfolio.run(inp, raw, seed=seed % 1_000_000, time_s=time_s, parallel=P,
                            first_s=float(self.opts.get("portfolio_first_s",
                                                        min(max(120.0, time_s / 6), time_s / 1.5))),
                            growth=float(self.opts.get("portfolio_growth", 2.0)),
                            router=[(m, list(a)) for m, a in routers], workdir=d / "runs",
                            log=lambda m: self.log(m), finish=None)
        # finish=None: the loop's recheck and retweak judge this board next, as before finish existed;
        # where finish belongs in the joint loop is open (routing-stages.md, "Finish runs in the time left")
        if not raw.exists():
            raise RuntimeError(f"portfolio: no board ({rep.get('stop')})")
        _project(self.input, raw)
        out = self._path(it, "routed")
        W.edit(raw, out, drop_guards=True)
        _project(self.input, out)
        best = rep.get("best") or {}
        brep = rep.get("best_report") or {}
        new = Layout(board=str(out), poses=dict(lay.poses), crit=set(), owners={}, guards={},
                     status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))
        new.info["route"] = dict(seconds=round(clock_now() - t0, 1), status="routed", finish=True,
                                 stops=dict(portfolio=rep.get("stop")), router=best.get("router"),
                                 attempts=len(rep.get("attempts") or []), rank=best.get("rank"),
                                 blocked=brep.get("blocked"))
        return new

    def second_router_missing(self, name):
        """Why the loop's second router `name` cannot run here, or None."""
        from haslam.route import external
        return external.missing(name)

    def second_route(self, lay, it, seed, time_s, router):
        """The finishing stage's route of the whole board, critical copper locked, with `router` in the first slot."""
        return self.route(lay, it, seed=seed, time_s=time_s, finish=True, _router=router)

    def route(self, lay, it, seed, time_s, finish=False, nets=None, _stage=None, _router=None):
        """The bridge around everything already on lay.board (locked) and the guards. A
        window (it > 0) goes to the incremental router; `finish`: the full bridge with its
        repair rounds over the whole board, only the critical copper locked (the rest is
        ordinary wiring it may keep, shove or rip)."""
        from haslam.route import bridge as BR
        from haslam.route import critical_write as W
        from haslam.route.critical_recheck import merge_guards
        if it == 0 and not finish and self._stage_mods and _stage is None:
            return self._stage_route(lay, seed, time_s)      # opt-in (M3): held power stages
        t0 = clock_now()
        locked = self._path(it, "route_in") if _stage is None else self._path(it, f"route_in_s{_stage[1]}")
        keep = set(lay.crit) | self._input_locks() | self._stage_locks
        # SES has no faithful round trip for a curved track. Keep the native
        # arc through this pass and release the temporary lock afterwards.
        arcs = {r["uuid"] for r in W.routing(lay.board) if r["kind"] == "arc"} if finish else set()
        W.edit(lay.board, locked, lock=sorted(keep | arcs) if finish else "all", drop_guards=True)
        guards = merge_guards([g for _, gs in sorted(lay.guards.items()) for g in gs])
        if guards:
            W.append_items(locked, locked, zones=guards)
        _project(self.input, locked)
        raw = self._path(it, "route_raw") if _stage is None else self._path(it, f"route_raw_s{_stage[1]}")
        if it > 0 and not finish and self.opts.get("window_router", "incremental") == "incremental":
            # a window: only its open connections, one fast pass (haslam.route.incremental); the
            # loop's evaluate is the one DRC
            rep = self._route_window(locked, raw, it, seed, min(time_s, self.window_route_s))
            self._adapt_window_s(rep)
        elif finish and self.finish_restarts and _router is None:
            return self._route_portfolio(lay, it, seed, time_s, t0)
        else:
            bopts = dict(keep=bool(self.opts.get("keep")))
            # The initial attempt stays free to use every lane. On the
            # resumed placement, compete with pre-route thermal reservations.
            if it == 0 and self._resume_zones:
                bopts["reserve_thermals"] = True
            if it > 0 and not finish:
                # window_router=bridge: the loop's own last mile on the window's nets follows
                # (and the final board gets the "blocked" diagnosis, not each window)
                bopts.update(rounds=int(self.opts.get("window_rounds", 3)), passes=int(self.opts.get("window_passes", 16)),
                             last_mile=False, blocked=False)
            if it == 0 and self.opts.get("first_last_mile") is not None:
                # the first route follows the bridge's default (last mile on since c9c49d6);
                # --set first_last_mile=0 keeps it comparable to runs made before that
                bopts.update(last_mile=bool(self.opts["first_last_mile"]))
            if it == 0 and self.opts.get("first_blocked") is not None:
                # the bridge's diagnosis of what stays open (haslam.route.blocked) is read for the
                # final board only: when a finishing stage follows, iteration 0 does not spend it
                bopts.update(blocked=bool(self.opts["first_blocked"]))
            if finish:
                # the finishing stage: repair rounds until they stop improving, then the last
                # mile (haslam.route.lastmile: grid joins with negotiated rip-up)
                bopts.update(rounds=self.opts.get("finish_rounds", "auto"),
                             last_mile=bool(self.opts.get("finish_last_mile", True)))
            if _router is not None:
                bopts.update(first_router=_router)
            if _stage is not None:
                bopts.update(_stage[0])
            rep = BR.route(locked, raw, seed=seed, time_s=time_s, workdir=self.wd / f"it{it:02d}" / "bridge",
                           opts=bopts, log=lambda m: self.log(f"bridge: {m}"), task_input=self.input)
            if rep.get("thermal_access") and self._resume_zones:
                self.stage_report["thermal_access"] = rep["thermal_access"]
        out = self._path(it, "routed") if _stage is None else self._path(it, f"routed_s{_stage[1]}")
        src = raw if raw.exists() else locked
        allr = W.routing(src)
        W.edit(src, out, unlock=[r["uuid"] for r in allr if r["locked"] and r["uuid"] not in keep],
               drop_guards=True)
        _project(self.input, out)
        lm = None
        if it > 0 and not finish and nets and self.opts.get("window_last_mile", True):
            lm = self._last_mile(out, it, nets, lay.crit)
            self.log(f"last mile on {len(nets)} nets: {last_mile_line(lm)}")
        new = Layout(board=str(out), poses=dict(lay.poses), crit=set(lay.crit), owners=dict(lay.owners),
                     guards=dict(lay.guards), status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))
        fin = ((rep.get("repair") or {}).get("final") or rep.get("drc") or {})
        new.info["route"] = dict(seconds=round(clock_now() - t0, 1), status=rep.get("status"), guards=len(guards),
                                 finish=finish, stops=route_stops(rep), last_mile=lm,
                                 router_s=(rep.get("router") or {}).get("seconds"),
                                 router_cpu_s=(rep.get("router") or {}).get("cpu_s"),
                                 errors=fin.get("errors"), unconnected=fin.get("unconnected"),
                                 blocked=rep.get("blocked"))
        feeders = (rep.get("plane_escapes") or {}).get("stage_feeders")
        if feeders is not None:
            new.info["route"]["stage_feeders"] = feeders
        if "stage_branches" in rep:
            new.info["route"]["stage_branches"] = rep["stage_branches"]
        return new

    def power_copper_need(self, parts=None):
        """The kept board's power-copper pass's own budget (s): finish's own need for its parts and gate on a board of
        this size (power_copper_need), not a share of what the loop left. `parts`: the finish parts it runs (default
        finish.COPPER_PARTS)."""
        return power_copper_need(self.input, parts)

    def power_copper(self, lay, it, time_s, drc=None, parts=None):
        """haslam.route.finish's "power" part (haslam.route.power_copper) on the routed board of `lay`, with the task's
        rules, behind finish's journaled DRC gate (never worse than the board it got; `drc`: that board's KiCad DRC
        report, which the gate reuses). Returns a new Layout with the grown copper, or None when the gate kept
        nothing. Its zones (haslam-pc:) are output with the routing (finish)."""
        from haslam.route import bridge as BR
        from haslam.route.finish import COPPER_PARTS
        parts = list(parts or COPPER_PARTS)
        tag = "power" if parts == list(COPPER_PARTS) else "power-" + "-".join(parts)
        d = self.wd / f"it{it:02d}" / tag
        d.mkdir(parents=True, exist_ok=True)
        out = self._path(it, tag)
        shutil.copy2(lay.board, out)
        _project(self.input, out)
        rep = BR.finish_hook(out, self.input, d, parts, time_s, base_report=drc,
                             log=lambda m: self.log(m))
        summary = dict(parts=parts, kept=rep.get("kept"), entries=rep.get("entries"), seconds=rep.get("seconds"),
                       stage=(rep.get("stages") or {}).get("power"), skipped=(rep.get("parts") or {}).get("skipped"),
                       error=rep.get("error"))
        if not rep.get("kept"):
            lay.info["power_copper"] = summary
            return None
        new = Layout(board=str(out), poses=dict(lay.poses), crit=set(lay.crit), owners=dict(lay.owners),
                     guards=dict(lay.guards), status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))
        new.info["power_copper"] = summary
        return new

    def heavy_first(self, lay, it, nets, seed, time_s, protect):
        """haslam.route.heavy_first on the routed board of `lay`: the burnt `nets` laid first and the light wiring around
        them. Returns (new Layout, report), or (None, report) when no net could be laid. The caller judges it."""
        from haslam.route import heavy_first as HF
        d = self.wd / f"it{it:02d}" / "heavy"
        out = self._path(it, "heavy")
        rep = HF.relay(self.input, lay.board, out, nets, time_s=time_s, workdir=d, seed=seed,
                       fixed=set(lay.crit) | self._stage_locks | self._input_locks(), protect=protect, log=self.log)
        if not rep["laid"]:
            return None, rep
        new = Layout(board=str(out), poses=dict(lay.poses), crit=set(lay.crit), owners=dict(lay.owners),
                     guards=dict(lay.guards), status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))
        new.info["heavy_first"] = rep
        return new, rep

    def link_repair_need(self):
        """The kept board's link repair's own budget (s): haslam.route.link_repair.need."""
        from haslam.route import link_repair as LR
        return LR.need(self.input)

    def link_repair(self, lay, it, time_s):
        """haslam.route.link_repair on the routed board of `lay` (never worse than the board it got). Returns a new Layout,
        or None when it kept nothing. It stops with a DRC of the board left in the run's wall limit, for the caller's
        judgement (rail clear once ran into the limit and the run's last DRC got no time)."""
        from haslam import budget
        from haslam.route import drc
        from haslam.route import link_repair as LR
        time_s = min(float(time_s), budget.room() - drc.need_s(lay.board))
        if time_s <= 0:
            return None
        d = self.wd / f"it{it:02d}" / "links"
        d.mkdir(parents=True, exist_ok=True)
        out = self._path(it, "links")
        rep = LR.run(self.input, lay.board, out, time_s=time_s, workdir=d, log=lambda m: self.log(m))
        if not rep["kept"]:
            return None
        _project(self.input, out)
        new = Layout(board=str(out), poses=dict(lay.poses), crit=set(lay.crit), owners=dict(lay.owners),
                     guards=dict(lay.guards), status=dict(lay.status), stage=dict(lay.stage), info=dict(lay.info))
        new.info["link_repair"] = dict(kept=rep["kept"], tries=len(rep["tries"]), seconds=rep["seconds"],
                                       physics=[rep["start"]["physics"], rep["final"]["physics"]])
        return new

    def diagnose(self, lay, drc_report, it, time_s):
        """haslam.route.blocked on a board (as the bridge runs it on its final board): per open
        connection the board rule (or haslam default), fixed copper or congestion that keeps it
        open, with the admissible relaxations. `drc_report`: the board's KiCad DRC report
        (evaluate's). Returns the diagnosis, or dict(error=...)."""
        from haslam.board import pcbnew_io
        from haslam.route import bridge as BR
        from haslam.route import constraints
        d = self.wd / f"it{it:02d}" / "diagnose"
        d.mkdir(parents=True, exist_ok=True)
        deadline = clock_now() + max(1.0, float(time_s))
        try:
            info = pcbnew_io.export_dsn(lay.board, d / "kicad.dsn")
            sev = BR.severities(lay.board)
            plan = constraints.plan(info, lay.board, dict(severities=sev))
        except Exception as e:  # noqa: BLE001 - a diagnosis never costs the board
            return dict(error=f"{type(e).__name__}: {e}")
        return BR.diagnose(lay.board, self.input, self.input, info, plan, drc_report, sev, d, deadline=deadline,
                           log=self.log)

    # ------------------------------------------------------------------ evaluate
    def evaluate(self, lay, it):
        """(Scorecard, feedback dict(drc=report, None when it did not run, recheck=result))."""
        from haslam.route import drc as D
        from haslam.route.critical_recheck import recheck
        t0 = clock_now()
        d = self.wd / f"it{it:02d}" / "drc"
        staged = D.stage_board(lay.board, self.input, d)
        try:
            rep = D.run(staged, d / "drc.json", timeout=self.opts.get("drc_timeout"))
        except D.DrcError as e:
            self.log(f"DRC failed: {e}")
            rep = {"violations": [], "unconnected_items": [], "error": str(e)}
        s = D.summary(rep)
        card = Scorecard(unconnected=s["unconnected"], errors=s["errors"], errors_by_type=s["by_type"])
        card.placement_errors = placement_errors(rep)
        notes = []
        try:
            from .scorecard import copper_totals
            card.track_length_mm, card.vias = copper_totals(self._load(lay.board))
        except Exception as e:  # noqa: BLE001 - efficiency is reported, never needed
            self.log(f"copper totals failed: {type(e).__name__}: {e}")
        if rep.get("error"):
            # acceptance keeps the sentinel (nothing beats an unchecked board); the report says
            # "not checked" (Scorecard.to_dict: null)
            card.unconnected = card.errors = card.placement_errors = 10 ** 6    # 0 of these would rank it legal
            card.checked["drc"] = False
            notes.append(f"drc failed: {rep['error']}")
        else:
            try:
                from haslam.physics import burnt
                got = burnt.check(staged, board_path=self.input)
                card.burnt = got["burnt"]
                if got.get("unchecked") or got["unresolved"]:
                    notes.append(f"burnt connections not checked: {got.get('unchecked') or got['unresolved']}")
            except Exception as e:  # noqa: BLE001 - the ranked judge stands on DRC without it, and says so
                self.log(f"burnt connections not checked: {type(e).__name__}: {e}")
                notes.append(f"burnt connections not checked: {type(e).__name__}: {e}")
        rc = {}
        brief = self.brief
        if brief is None:
            brief = self._ensure_brief(self._load(lay.board))
        if self.brief_error:
            card.checked["brief"] = False
            notes.append(f"brief failed: {self.brief_error}")
        stage = {k: v for k, v in lay.stage.items() if lay.status.get(k) in ("routed", "partial")}
        try:
            if stage:
                rc = recheck(lay.board, brief, stage, terms=self.terms)
                card.modules = {k: (v or {}).get("u_routed") for k, v in (rc.get("modules") or {}).items()}
                card.open_modules = open_ids(rc.get("modules") or {})
                card.method = "recheck"
            elif (brief or {}).get("structures"):
                # no module stage (or nothing it routed): the routed physics of every module,
                # whoever drew its copper, still guards the acceptance
                from haslam.route.critical_recheck import board_physics
                ph = board_physics(lay.board, brief=brief, terms=self.terms)
                rc = dict(modules={}, retweak=[], rails=ph.get("_rails"))
                card.modules = {k: v.get("u") for k, v in ph.items() if not k.startswith("_") and isinstance(v, dict)}
                card.open_modules = open_ids(ph)
                card.method = "board_physics"
        except Exception as e:  # noqa: BLE001 - routing results stand without physics
            self.log(f"recheck failed: {type(e).__name__}: {e}")
            rc = {}
            card.modules, card.open_modules, card.method = {}, set(), ""
            card.checked["physics"] = False
            notes.append(f"physics not checked: recheck failed ({type(e).__name__}: {e})")
        if self.brief_error and not card.modules:
            # no brief: no module is known, so no physics was measured (not "0")
            card.checked["physics"] = False
        card.flagged = sorted(rc.get("retweak") or [])
        rails = rc.get("rails") or {}
        worst = [v for res in rails.values() if isinstance(res, dict) for v in res.values()
                 if isinstance(v, (int, float))]
        card.worst_rail_mohm = round(max(worst), 3) if worst else None
        if self.terms is not None:
            try:
                card.place_terms = float(self.terms.total(dict(lay.poses)))
            except Exception as e:
                self.log(f"place terms total failed: {type(e).__name__}: {e}")
        card.note = "; ".join(notes)
        lay.info["evaluate_s"] = round(clock_now() - t0, 1)
        return card, dict(drc=None if rep.get("error") else rep, recheck=rc)

    # ------------------------------------------------------------------ RUDY
    def rudy(self, lay):
        """The placer's routing-utilization map of a layout: (x0, y0, bin, util array)."""
        from haslam.place.anneal import Annealer
        from haslam.place.problem import Problem
        from haslam.place.state import State

        from .replace import net_kinds
        b = self._load(lay.board)
        P = Problem.build(b, net_kinds=net_kinds(self.brief or {}))
        st = State(P)
        for i in P.mov:
            p = P.parts[i]
            X, Y = P.grid_of(p.x0, p.y0)
            rots = [r.rot for r in p.rots]
            k = min(range(len(rots)), key=lambda kk: min(abs(rots[kk] - p.rot0) % 360, 360 - abs(rots[kk] - p.rot0) % 360))
            st.X[i], st.Y[i], st.K[i] = X, Y, k
        c = Annealer(P, st, terms=None, w_cong=1.0).cong
        return c.x0, c.y0, c.b, c.utilization()

    # ------------------------------------------------------------------ geometry for windows
    def geometry(self, lay):
        """(parts {uuid: PartGeom}, board bounds, part centres, refs) of a layout."""
        from haslam.board import transform
        b = self._load(lay.board)
        parts = {}
        for fp in b.footprints:
            cy = _courtyard(fp)
            box = cy.bounds if cy is not None else None
            if box is None:
                xy = [transform.pad_xy(fp, p) for p in fp.pads] or [(fp.x, fp.y)]
                box = (min(x for x, _ in xy) - 0.5, min(y for _, y in xy) - 0.5,
                       max(x for x, _ in xy) + 0.5, max(y for _, y in xy) + 0.5)
            parts[fp.uuid] = PartGeom(uuid=fp.uuid, ref=fp.ref, bbox=tuple(box), side=fp.side,
                                      pins=sum(1 for p in fp.pads if p.net),
                                      locked=bool(fp.locked or fp.uuid in self.locked or fp.uuid in self.edge_parts
                                                  or not fp.on_board))
        if b.outline:
            xs = [p.bounds for p in b.outline]
            bounds = (min(r[0] for r in xs), min(r[1] for r in xs), max(r[2] for r in xs), max(r[3] for r in xs))
        else:
            bxs = [g.bbox for g in parts.values()]
            bounds = (min(r[0] for r in bxs), min(r[1] for r in bxs), max(r[2] for r in bxs), max(r[3] for r in bxs))
        centres = {u: g.center for u, g in parts.items()}
        refs = {u: g.ref for u, g in parts.items()}
        return parts, bounds, centres, refs

    # ------------------------------------------------------------------ local repair
    def repair(self, lay, window, history, it, seed, time_s, bump_refs=(), attempt=0, legal_refs=(), drc=None):
        """Re-place the window, rip up what it invalidates, redo its modules, re-route.
        Returns (Layout or None, report)."""
        from haslam.route import critical_write as W

        from .replace import replace_window
        from .ripup import plan_ripup
        t0 = clock_now()
        o = self.opts
        board = self._load(lay.board)
        self._ensure_brief(board)
        rep = dict(attempt=attempt)
        res = replace_window(board, window, self.brief, history=history, seed=seed,
                             time_s=min(float(o.get("replace_time", 25.0)), max(5.0, 0.2 * time_s)),
                             cong_mult=float(o.get("cong_mult", 2.0)) * (1.5 ** min(attempt, 3)),
                             history_scale=float(o.get("history_scale", 1.0)), bump_mm=float(o.get("bump_mm", 0.25)),
                             bump_refs=bump_refs, margin=float(o.get("replace_margin", 0.3)), legal_refs=legal_refs,
                             legal_mm=float(o.get("legal_mm", 0.15)) * (1 + min(attempt, 3)), drc_report=drc,
                             net_weights={n: float(o.get("net_mult", 2.0)) for sp in window.spots
                                          if sp.kind == "unrouted" for n in sp.nets},
                             phys_mult=float(o.get("phys_mult", 2.0)) ** min(attempt, 2),
                             physics=not o.get("no_physics"), board_path=str(self.input), opts=o,
                             log=lambda m: self.log(f"replace: {m}"))
        rep["replace"] = {k: v for k, v in res.report.items() if k not in ("window",)}
        if not res.poses and (window.parts or res.report.get("rejected")):
            rep["outcome"] = res.report.get("rejected") or res.report.get("skipped") or "no part moved"
            return None, rep
        rip_win = _cover_moves(board, window, res.poses)
        new_area = _new_area(board, res.poses)
        plan = plan_ripup(board, rip_win, set(res.poses), lay.owners, self.module_parts,
                          fixed=self._stage_locks | self._input_locks(),
                          big_pads=int(o.get("big_pads", 20)), max_cross=int(o.get("max_cross", 4)),
                          also={u for sp in window.spots if sp.kind == "error" for u in sp.uuids},
                          supply_nets={n for n, d in ((self.brief or {}).get("nets") or {}).items()
                                       if isinstance(d, dict) and d.get("role") in ("ground", "rail", "power")},
                          local=self.opts.get("window_router", "incremental") == "incremental", new_area=new_area)
        rep["ripup"] = plan.to_dict()
        if not plan.remove and not res.poses:
            rep["outcome"] = "re-route window: no routing to rip up"
            return None, rep
        ripped = self._path(it, "ripped")
        W.edit(lay.board, ripped, remove=plan.remove)
        _project(self.input, ripped)
        placed = self._path(it, "replaced")
        if res.poses:
            self._write_poses(ripped, placed, res.poses)
        else:                       # a re-route window: the same placement, a new routing order
            shutil.copy2(ripped, placed)
            _project(self.input, placed)
        removed = set(plan.remove)
        mid = Layout(board=str(placed), poses=dict(lay.poses), crit=set(lay.crit) - removed,
                     owners={u: m for u, m in lay.owners.items() if u not in removed},
                     guards={m: g for m, g in lay.guards.items() if m not in set(plan.redo)},
                     status=dict(lay.status), stage=dict(lay.stage), info={})
        mid.poses.update({u: tuple(p) for u, p in res.poses.items()})
        left = time_s - (clock_now() - t0)
        # the last attempt at a window leaves its modules' nets to the bridge: their critical
        # copper and guards may be what blocks the corridor (acceptance prices the physics)
        # odd attempts drop them, even attempts redo them (long budgets alternate)
        drop = attempt >= int(o.get("drop_modules_attempt", 1)) and attempt % 2 == 1
        redo = [] if (o.get("no_modules") or drop) else plan.redo
        rep["modules_dropped"] = sorted(plan.redo) if drop and not o.get("no_modules") else []
        mod = self.modules(mid, it, only=redo, window_parts=window.parts,
                           time_s=min(float(o.get("window_module_time", 20.0)), max(5.0, 0.15 * left)))
        rep["modules"] = mod.info.get("modules")
        left = time_s - (clock_now() - t0)
        min_route = 20.0 if o.get("window_router", "incremental") == "incremental" else 75.0
        if left < float(o.get("min_route_s", min_route)):
            # Freerouting killed before it writes a session leaves the window unrouted
            rep["outcome"] = f"no time left to route ({left:.0f}s)"
            return None, rep
        routed = self.route(mod, it, seed=seed, time_s=left,
                            nets=set(plan.nets) | {n for sp in window.spots for n in sp.nets})
        rep["route"] = routed.info.get("route")
        rep["seconds"] = round(clock_now() - t0, 1)
        return routed, rep

    # ------------------------------------------------------------------ output
    def finish(self, lay, output):
        """OUTPUT = input + final poses + final routing (nothing else changes)."""
        from haslam.route import critical_write as W
        output = Path(output).resolve()
        output.parent.mkdir(parents=True, exist_ok=True)
        base = {fp.uuid: fp for fp in self._load(self.input).footprints}
        moved = {}
        for u, p in lay.poses.items():
            fp = base.get(u)
            if fp is None or fp.locked:
                continue
            if math.dist((fp.x, fp.y), p[:2]) > 1e-6 or abs(((fp.rot - p[2]) + 180) % 360 - 180) > 1e-6:
                moved[u] = p
        tmp = self.wd / "final_placed.kicad_pcb"
        if moved:
            self._write_poses(self.input, tmp, moved)
        else:
            shutil.copy2(self.input, tmp)
        # written beside OUTPUT and renamed: a run stopped mid-write (the kept board's last mile
        # may use the write reserve) leaves the previous incumbent, never a cut-off file
        part = output.with_name(output.name + ".part")
        W.transplant(lay.board, tmp, part)
        carry_pc_zones(lay.board, part)       # the kept board's power-copper and reference pours, if any
        if self._stage_mods:                  # opt-in (M3): the held stage copper and soft pours are output too
            from haslam.stage.integrate import carry_zones
            carry_zones(lay.board, part)
        elif self._resume_zones:
            # A restart bypasses placement and hold. Carry only the named
            # module zones that survived the route on this same circuit.
            routed = self._load(lay.board)
            keep = set()
            for z in routed.zones:
                prior = self._resume_zones.get(z.uuid)
                if prior is None:
                    continue
                if (z.uuid in keep or (z.name, z.net, z.layers) != (prior.name, prior.net, prior.layers)
                        or not z.outline.equals(prior.outline)):
                    raise ValueError("changed resumed specialist zone")
                keep.add(z.uuid)
            if keep != self._resume_zones.keys():
                raise ValueError("route lost resumed specialist copper")
            carry_pc_zones(lay.board, part, resumed=keep)
        if self._stage_locks:
            retained = {item["uuid"] for item in W.routing(part) if item["locked"]}
            missing = self._stage_locks - retained
            if missing:
                raise ValueError(f"route lost {len(missing)} locked specialist routing items")
        os.replace(part, output)
        out = dict(moved=len(moved), output=str(output))
        if self._stage_mods:
            _checkpoint_stage(output, self.stage_report)
            out["stage_check"] = self._stage_check(output)
        return out

    def _stage_check(self, output):
        """M3: KiCad's verdict on the delivered board as the benchmark judges it (kicad-cli DRC with zone refill, the
        task's project rules beside a copy in the work directory, including any verified bridge): unconnected
        count and errors by type, so a stage run's report states its delivered connectivity, not the route's."""
        import json as _json
        from haslam.route import drc as D
        d = self.wd / "stage_check"
        d.mkdir(parents=True, exist_ok=True)
        b = d / "delivered.kicad_pcb"
        shutil.copy2(output, b)
        _project(self.input, b)
        try:
            rep = D.run(str(b), str(d / "drc.json"), cache=False)
        except Exception as e:  # noqa: BLE001 - a check: reported, never changes the output
            return dict(error=f"{type(e).__name__}: {e}")
        bridges = []
        if rep.get("unconnected_items") and not any(v.get("severity")=="error" for v in rep.get("violations",())):
            from haslam.stage.bridges import close
            try:
                candidate, added = close(b, rep, D.run)
                if added:
                    part = output.with_name(output.name + '.bridge')
                    shutil.copy2(b, part)
                    os.replace(part, output)
                    rep, bridges = candidate, added
            except Exception as exc:
                self.log(f"stage bridge unavailable: {exc}")
        errs = {}
        for v in rep.get("violations") or []:
            if v.get("severity") == "error":
                errs[v["type"]] = errs.get(v["type"], 0) + 1
        res = dict(unconnected=len(rep.get("unconnected_items") or []), errors=sum(errs.values()), errors_by_type=errs)
        if bridges:
            res["bridges"] = bridges
        self.log(f"stage: delivered board, KiCad with zone refill: {res['unconnected']} unconnected, "
                 f"{res['errors']} errors {errs}")
        (d / "check.json").write_text(_json.dumps(res))
        return res


def power_copper_need(board_path, parts=None):
    """Seconds of the kept board's power-copper pass for `board_path`: haslam.route.finish's own need for the finish
    parts it runs (`parts`, default finish.COPPER_PARTS: power, planes, return_vias) and its gate (finish.need, the
    fitted NEED rows, the COEF estimates of parts without one, and one DRC's margin), the same need finish tests
    before it starts a part. (Before, a separate fit, PC_NEED, gave less than finish's own test asked for on large
    boards: power copper was skipped on fastino at 310 s given, 354 s estimated.)"""
    from haslam.route import finish
    return float(finish.need(board_path, tuple(parts or finish.COPPER_PARTS)))


CARRIED_ZONES = ('(name "haslam-pc:', '(name "haslam-ref:')


def carry_pc_zones(src, dst, *, resumed=None):
    """Append to `dst` the copper zones haslam drew on `src`: power copper's (named haslam-pc:...,
    haslam.route.power_copper.zone_sexpr) and the reference planes and pours (haslam-ref:..., haslam.route.ref_planes).
    The joint loop's output is the input plus poses and routing, and these pours are routing a route task may add
    (the scorer transplants added zones). Returns how many were carried."""
    from haslam.route.critical_write import _blocks, _insert, _uuid_of
    st = Path(src).read_text(encoding="utf-8")
    blocks = (st[a:b] for _h, a, b in _blocks(st, ("zone",)))
    if resumed is None:
        zs = [z for z in blocks if any(t in z for t in CARRIED_ZONES)]
    else:
        zs = [z for z in blocks if _uuid_of(z) in resumed]
        if len(zs) != len(resumed) or {_uuid_of(z) for z in zs} != resumed:
            raise ValueError("missing or repeated resumed zone block")
    if not zs:
        return 0
    dt = Path(dst).read_text(encoding="utf-8")
    Path(dst).write_text(_insert(dt, [z if z.endswith("\n") else z + "\n" for z in zs]), encoding="utf-8")
    return len(zs)


def _courtyard(fp, *pose):
    """A footprint's courtyard (or body) at a pose as one geometry, else None."""
    from shapely.ops import unary_union

    from haslam.board import transform
    polys = transform.courtyard(fp, *pose, which="extent")
    if not polys:
        return None
    g = unary_union(polys)
    return None if g.is_empty else g


def _new_area(board, poses, grow=0.3):
    """The moved parts' footprints (courtyard, else pads) at their new poses, grown by
    `grow` mm: where their copper now is. None when nothing moved."""
    from shapely.geometry import Point
    from shapely.ops import unary_union

    from haslam.board import transform
    fp_of = {fp.uuid: fp for fp in board.footprints}
    geoms = []
    for u, (x, y, rot, side) in poses.items():
        fp = fp_of.get(u)
        if fp is None:
            continue
        cy = _courtyard(fp, x, y, rot, side)
        if cy is not None:
            geoms.append(cy.buffer(grow))
        for p in fp.pads:
            px, py = transform.pad_xy(fp, p, x, y, rot, side)
            geoms.append(Point(px, py).buffer(max(p.size) / 2 + grow))
    return unary_union(geoms) if geoms else None


def _cover_moves(board, window, poses):
    """The window grown to cover the moved parts' new courtyards (the closed-loop legality
    repair may move a part beyond the annealer's rectangle): copper there must go too."""
    import dataclasses

    from haslam.board import transform
    fp_of = {fp.uuid: fp for fp in board.footprints}
    x0, y0, x1, y1 = window.rect
    for u, (x, y, rot, side) in poses.items():
        fp = fp_of.get(u)
        if fp is None:
            continue
        cy = _courtyard(fp, x, y, rot, side)
        b = cy.bounds if cy is not None else None
        if b is None:
            xy = [transform.pad_xy(fp, p, x, y, rot, side) for p in fp.pads] or [(x, y)]
            b = (min(a for a, _ in xy) - 0.5, min(c for _, c in xy) - 0.5,
                 max(a for a, _ in xy) + 0.5, max(c for _, c in xy) + 0.5)
        x0, y0, x1, y1 = min(x0, b[0]), min(y0, b[1]), max(x1, b[2]), max(y1, b[3])
    return dataclasses.replace(window, rect=(x0, y0, x1, y1))


def place_stops(rep):
    """Why the placer's stages stopped: the annealer ('planned moves done' or 'clock'), the
    exact closed loop ('legal', 'round cap', 'clock')."""
    a = rep.get("anneal") or {}
    out = dict(anneal={"moves": "planned moves done", "budget": "clock"}.get(a.get("schedule"), a.get("schedule")))
    cl = rep.get("closed_loop")
    if isinstance(cl, dict):
        out["closed_loop"] = "legal" if not cl.get("end") else ("round cap" if cl.get("rounds", 0) >= 8 else "clock")
    out["legal"] = bool(rep.get("legal_grid") and not rep.get("exact"))
    return out


def last_mile_line(lm):
    """One log line for HaslamStages._last_mile's report (joined/failed are counts)."""
    if not lm:
        return "nothing"
    if lm.get("error"):
        return f"error {lm['error']}"
    return (f"joined {lm.get('joined') or 0}, failed {lm.get('failed') or 0}, "
            f"ripped {lm.get('ripped') or 0} ({lm.get('seconds')}s)")


def route_stops(rep):
    """Why a bridge or route_open call stopped: Freerouting's autorouter (COMPLETED,
    STAGNATION, NO_IMPROVEMENT, TIMED_OUT, MAX_PASSES), its optimizer (below_threshold,
    timed_out, work_budget, skipped), the bridge's repair rounds (clean, no improvement, time, round cap)."""
    r = rep.get("router") or {}
    rr = r.get("report") or {}
    out = dict(autorouter=r.get("autorouter_stop") or rr.get("autorouter_stop"),
               optimizer=r.get("optimizer_stop") or rr.get("optimizer_stop"))
    rp = rep.get("repair")
    if isinstance(rp, dict):
        rounds = rp.get("rounds") or []
        why = next((x.get("stopped") for x in reversed(rounds) if x.get("stopped")), None)
        fin = rp.get("final") or {}
        if why is None:
            why = "clean" if fin and not fin.get("errors") and not fin.get("unconnected") else "round cap"
        out["repair"] = why
        out["repair_rounds"] = max(0, len(rounds) - 1)
    return out


def placement_errors(drc_report):
    """KiCad placement-type errors that involve no routing item (pads and footprints only):
    the placement's, not the router's."""
    from .feedback import parse_item
    n = 0
    for v in drc_report.get("violations") or []:
        if v.get("severity") != "error" or v.get("type") not in PLACEMENT_TYPES:
            continue
        kinds = {parse_item(x)["kind"] for x in v.get("items") or []}
        if kinds and kinds <= {"pad", "footprint", "other"}:
            n += 1
    return n

