# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The KiCad -> Freerouting -> KiCad pipeline.

    route(input, output, seed=0, time_s=600)

1. KiCad exports the DSN and everything the DSN leaves out (pcbnew_io.export_dsn). Locked
   tracks and vias in the input (pre-routes) go in as fixed wiring: Freerouting routes around
   them and does not return them, KiCad's import keeps them as they are, the repair loop
   never touches them. Zones are never edited: Freerouting sees them as planes, which other
   nets may cross, except zones named "haslam-crit:..." (haslam.route.critical's pours), which are
   also hard obstacles for the other nets.
2. constraints.plan computes what KiCad's DRC will require; translate.apply writes it into
   the DSN (classes, clearance matrix, pin and obstacle classes, vias).
3. Freerouting routes with settings that stop it narrowing tracks, inside its own deadline.
   With opts first_router "tracemaker", TraceMaker (a separate GPL-3.0-or-later program, run by
   haslam.route.tracemaker on its own wall clock) routes the escaped input instead, with the plane
   policy as its layer options, and its board goes on to step 5 as Freerouting's would.
4. The session is fixed up (translate.fix_session) and imported by KiCad into OUTPUT.
5. repair.loop runs KiCad's DRC on the result and repairs what it finds (see repair).

The output is written as soon as a routed board exists and replaced only by better ones,
so a run that is killed still leaves its best board. Returns a JSON-able report.
"""
from haslam import settings as _settings
from haslam import budget as _budget
from haslam.budget import left as time_left, now as clock_now
import contextlib
import json
import math
import os
import shutil
import tempfile
import time
from pathlib import Path

from haslam.board import pcbnew_io
from haslam.proc import publish

from . import constraints, drc, external, freerouting, specctra, stepcache, tracemaker, translate

def check_import(ses_path, res):
    """Compare what a session holds (specctra.session_counts) with what KiCad's import put
    on the board (`res` from pcbnew_io.import_ses: its routing minus the items that were
    there before). KiCad 10.0.7 skips wires and vias with an unknown layer or padstack with
    only a log warning, and puts a wire whose net it cannot find on net 0
    (specctra-freerouting-integration.md). Returns (check, hazards)."""
    want = specctra.session_counts(specctra.read(ses_path))
    kept = set(res.get("kept") or ())
    got = {}
    for r in res.get("routing") or ():
        if r["uuid"] in kept:
            continue
        c = got.setdefault(r.get("net") or "", dict(segments=0, arcs=0, vias=0))
        c[{"track": "segments", "arc": "arcs", "via": "vias"}[r["kind"]]] += 1
    missing, extra = {}, {}
    for net in sorted(set(want) | set(got)):
        w, g = want.get(net, {}), got.get(net, {})
        for k in ("segments", "arcs", "vias"):
            d = int(g.get(k, 0)) - int(w.get(k, 0))
            if d < 0:
                missing.setdefault(net, {})[k] = -d
            elif d > 0:
                extra.setdefault(net, {})[k] = d
    polygons = sum(c["polygons"] for c in want.values())
    total = {k: sum(c[k] for c in want.values()) for k in ("segments", "arcs", "vias")}
    check = dict(session=total, landed={k: sum(c.get(k, 0) for c in got.values()) for k in total},
                 missing=missing, extra=extra, polygons_ignored=polygons)
    hazards = []
    if extra:
        hazards.append(dict(
            code="ses_import_wrong_net", severity="block", category="electrical",
            message=(f"KiCad's import of the routed session put copper on nets the session did not route "
                     f"({len(extra)} nets{', including no net' if '' in extra else ''}): that copper may "
                     f"short other nets."),
            objects=sorted(extra)[:20], evidence=dict(extra=dict(list(extra.items())[:20]),
                                                     missing=dict(list(missing.items())[:20])),
            fix="Do not use this board; report it (a net-name translation between KiCad and the router "
                "is wrong)."))
    if missing:
        n = sum(sum(v.values()) for v in missing.values())
        hazards.append(dict(
            code="ses_import_incomplete", severity="warn", category="data",
            message=(f"KiCad's import skipped {n} of the router's tracks, arcs or vias on {len(missing)} nets "
                     f"(unknown layer or via padstack); those connections stay open."),
            objects=sorted(missing)[:20], evidence=dict(missing=dict(list(missing.items())[:20]), session=total),
            fix="Check the open connections in the DRC report; report the board if they persist."))
    if polygons:
        hazards.append(dict(
            code="ses_import_polygons_ignored", severity="info", category="data",
            message=f"KiCad ignores the {polygons} polygon wires the router returned (zones stay KiCad's).",
            objects=[], evidence=dict(polygons=polygons), fix="None needed unless those areas were meant as copper."))
    return check, hazards


def import_session(board, ses_path, dst):
    """pcbnew_io.import_ses plus check_import. Returns the import result with
    `import_check` and every hazard (write check, pre-route re-netting, session check)
    under `hazards`."""
    res = pcbnew_io.import_ses(board, ses_path, dst)
    check, hz = check_import(ses_path, res)
    res["import_check"] = check
    res["hazards"] = list(res.get("hazards") or []) + hz
    return res


DEFAULT_OPTS = dict(
    fanout=False,            # Freerouting's fanout pre-pass narrows tracks (see freerouting.py):
                             # True everywhere, "first" for the first route only (repair rounds
                             # re-route what was narrowed without it)
    thermal_repair=True,     # starved thermals get spoke corridors in the repair loop
    passes=0,                # 0: autorouter runs until it stops improving
    repair=True,             # post-route DRC repair loop
    rounds=5,                # repair rounds at most (each also bounded by the time left); "auto": until
                             # repair.FAILS rounds in a row are not better, or the time is spent (a round
                             # replaces the board only when it is better, so more rounds never make it worse)
    router_share=0.6,        # share of the budget for the first routing; "auto": max(0.6, 1 - repair_reserve_s
                             # / time left), the same 0.6 up to a 1,500 s budget and more beyond, since the
                             # router stops by itself (COMPLETED / STAGNATION) and leaves the rest to repair
    repair_reserve_s=600.0,  # with router_share "auto": the time kept for the repair rounds at long budgets
    last_mile=True,          # after the repair rounds, join what is still open with the grid router and
                             # rip-up (haslam.route.lastmile; repair._last_mile). On by default since the
                             # A+B k=3 suite at 57487e6: cp1 0.727 -> 0.909, cpk 0.818 -> 0.970, 0 errors
    last_mile_reserve_s=90.0,  # with last_mile: the repair rounds stop this much before the deadline
    last_mile_free_first=True,  # one last-mile round before those that joins without ripping anything
    stitch_pours=True,       # before and after the last mile: through vias where the fill of a net's part KiCad
                             # sees apart lies over another part's fill (haslam.route.pour_stitch; repair.stitch_pours),
                             # DRC-judged like a round; only for missing connections on nets with a zone
    planes="cost",           # inner plane layers (translate.plane_layers): "cost" (traces there cost
                             # plane_cost x, so they go there only when nothing shorter exists), "keep"
                             # (Freerouting power layers, no traces; a repair round with open connections
                             # may use them), "strict" (power layers, never), "allow" (KiCad's types)
    plane_cost=4.0,          # plane-layer trace cost for planes="cost"
    outer_surcharge=None,    # outer-layer trace cost per signal layer beyond two (None: Freerouting's 0.2)
    neckdown=False,          # Freerouting's neck-down at pins, floored at the board's legal minimum width
    start_necked=True,       # the fork's autorouter.start_necked (its default true): a net whose connection once
                             # needed the neck-width retry, or that has any trace narrower than its class when the
                             # pass loop starts (translate.tie_pins' 0.05 mm pin ties count), routes every later
                             # connection at the neck width without trying its class width. False: each connection
                             # tries its class width first and necks alone (obd-solar 96x66: VBAT 0 -> 53 %,
                             # VBUS 0 -> 81 % of length at class width on the first route)
                             # (kept true here, so power_width_bench's baseline stays the production default;
                             # the nd_nostart arm sets it false)
    neck_rewiden=0,          # the fork's autorouter.neck_rewiden (HaslamPCB patch 06d2686-neck-rewiden; older builds
                             # ignore it): after a connection routed at the neck width, re-widen its traces where they
                             # clear. 0 off, 1 class width only, n > 1 also n - 1 widths between neck and class
                             # (power_width_bench arms nd_rewiden, nd_rewiden3)
    neck_rewiden_end=False,  # with neck_rewiden: re-widen once when Freerouting's routing ends (autorouter.neck_rewiden_end),
                             # keeping the neck within neck_rewiden_keepout_um of every connection still open, instead of
                             # after each necked connection (arms nd_rwend, nd_corridor_end)
    neck_rewiden_keepout_um=2000,
    neck_corridor_um=0,      # the fork's autorouter.neck_corridor_um (HaslamPCB patch): a necked retry first searches
                             # a route with room for the class width beyond this radius (um) of the connection's pins,
                             # laid at the neck (neck_rewiden widens it); else the plain neck. 0 off (arm nd_corridor)
    fat_pins=False,          # DSN only: each small power pad's pin polygon grows by a breakout corridor to where its
                             # class width fits (haslam.route.pad_stubs.fatten_dsn; power_width_bench arm fatpads)
    neck_floor="min",        # neck_width_um: "min" (the largest legal minimum, as before) or "class" (at least the
                             # narrowest class width: a necked power track keeps a signal's width, not the fab minimum)
    power_boards=True,       # a net with a planned current (constraints.current_nets) never starts necked, necks
                             # down at pins and retries a failed connection at its need before the neck (the fork's
                             # autorouter.current_net_widths_um); other nets route as before.
    plane_escapes=True,      # before routing, join each pad of a zone net that the input's fill does not
                             # reach to that fill with a short stub and via (lastmile.plane_escapes),
                             # unlocked: the plane connections the human boards make first
    stage_feeders=False,     # trial extra unlocked connections to placed power stages after short escapes
    ball_escapes=True,       # with them, whole-package escape plans for ball grids (escape.run): dog-bones,
                             # escapes, and the certificate of balls no routing can escape (report "blocked")
    escape_share=0.15,       # of the time left: the plane escapes' and escape plans' share at most
    escape_min_s=45.0,       # but the escape plans get this much at least (cached for a restart's later attempts)
    blocked=True,            # at the end, diagnose the connections still open (haslam.route.blocked): the report's
                             # "blocked" names the board rule (or haslam default) that makes each impossible; in a
                             # budget of its own (blocked.need_s from the board's pads and its open connections)
    thermal_via_s=60.0,      # with thermal vias to place (haslam.route.thermal_vias: a hot part over a heat-sink
                             # plate on the other face): seconds kept from the repair rounds for their pass and DRC
    pad_shapes="kicad",      # pin shapes in the DSN: "kicad" (KiCad's export: rounded corners and arcs as
                             # chords inside the outline, up to 4 um at r 0.25 mm, 10 um on custom pads) or
                             # "outside" (polygons that contain the pad's copper, translate.circumscribe_pins)
    import_tails=False,      # arm D: in each repair round, rule D tails (exact check only) on the tracks the
                             # session import added; a tail the round's DRC names goes back to its raw shape
    finish=False,            # at the end, in a budget of its own: haslam.route.finish (stage 7: rule D tails, taut arcs,
                             # power copper, one journaled DRC gate; never worse). Off for library callers (the
                             # joint loop's stages, placement probes); on by default in `haslam.route.cli route`
                             # unless HASLAM_FINISH_KEPT=1, which a restart portfolio sets for its attempts: it
                             # runs finish once on the kept board (restart.py --finish, haslam.route.portfolio)
    finish_parts=None,       # with finish: its parts (default finish.PARTS: tails, taut, power); finish runs in a
                             # budget of its own (finish.need) on top of the run's time, not in what routing left
    power_copper=False,      # power copper alone, through finish (parts ["power"]): widen rails and grounds,
                             # ground vias at decap/IC pads, stitch pours, kept only where DRC is no worse
    pad_trim=None,           # Freerouting's centre ends cut back to the pad edge, through finish (part "trim",
                             # last); None = when the pad_entry setting is "edge"
    first_router="freerouting",  # the first routing (step 3): "freerouting"; "tracemaker" (haslam.route.tracemaker,
                             # a separate GPL program, routes the escaped input; every later stage runs as after
                             # Freerouting, the repair rounds re-routing with Freerouting); "tracemaker-only"
                             # (TraceMaker on the input and nothing else: no escapes, no repair, no DRC);
                             # "trouting" (haslam.route.external: a separate MIT program in a sandbox, on the input
                             # without the escapes; every later stage runs as after Freerouting)
    trouting_setups=4,       # with "trouting": how many of its setups are tried (the trial's; its own default is 6)
    tracemaker=None,         # with TraceMaker: the build (HASLAM_HOME/tracemaker-<sha8>, e.g. "db5950f4") or a path
    tm_seconds=600.0,        # with TraceMaker: its --time, each variant's limit on the tm_clock (not counted work)
    tm_clock="wall",         # with TraceMaker: "wall" (--time in wall seconds, as first run) or "cpu" (in each
                             # variant's own thread CPU seconds, so a busy host does not change it; needs the
                             # thread-cpu-clock build, tracemaker="db5950f4-thread-cpu-clock"; haslam.route.tracemaker)
    tm_threads=8,            # with TraceMaker: its --threads (= its portfolio of variants; keep it fixed)
    tm_planes="haslam",         # with "tracemaker": the plane policy as its layer options ("haslam": plane layers cost
                             # plane_cost x, strict planes get no tracks) or "none" (TraceMaker's own)
    # read further down with these defaults; declared here so a run's --set can name them (haslam.settings)
    drc=True,                # without the repair loop: a closing KiCad DRC of the output for the report
    router_share_alone=0.9,  # without the repair loop: the first routing's share of the time
    router_grace=None,       # seconds Freerouting may run past its job timeout before it is killed (None: freerouting.GRACE_S)
    strict_planes=None,      # inner layers routed as strict planes whatever `planes` says (a list of layer names)
    physics_guard=None,      # soft copper the last mile may rip: None marks it from the critical stage's physics guard
    thermal_pads=None,       # pads given thermal spokes in the repair loop: "all", a list of pad keys, None (route cli --thermal-pads)
    reserve_thermals=False,  # protect attainable, contested zone connections before routing
    region_level=False,      # repair: also the region level of rip-up (repair.LEVELS "region")
    no_band=False,           # plan: no escape band around fine-pitch parts (constraints)
    escape_plane_layers=False,  # escape plans: route escapes on plane layers too (escape.run)
    escape_via_in_pad=False,  # escape plans: vias in the balls' pads (filled and capped) where the fab allows (escape.run)
    escape_plan=None,        # False: skip the whole-package escape plan and its certificate (lastmile)
)


# zones that haslam.route.critical emitted: hard obstacles for the other nets
CRIT_PREFIX = "haslam-crit:"


def _log(msg):
    print(f"[haslam.route {time.strftime('%H:%M:%S')}] {msg}", flush=True)


def severities(board_path):
    """DRC rule severities from the board's project file (as the scorer reads them)."""
    pro = Path(board_path).with_suffix(".kicad_pro")
    try:
        d = json.loads(pro.read_text(encoding="utf-8", errors="replace"))
        return ((d.get("board") or {}).get("design_settings") or {}).get("rule_severities") or {}
    except (OSError, ValueError):
        return {}


def _add_soft(opts, board_path, locked, report, log):
    """Locked items in `locked` (uuids) that are marked soft copper (critical_write.soft_uuid, laid by
    haslam.em.pnr --lock) join opts' `soft_fixed`, with the physics guard of critical.soft_marked unless
    the caller gave one (haslam.route.critical passes its session's): the last mile may then rip them as
    its last tier and keeps such a board only when routed physics holds. Freerouting and the repair
    rounds still route around them (they stay in `fixed_uuids`)."""
    from .critical_write import is_soft
    soft = sorted(u for u in locked if is_soft(u))
    report["soft_items"] = len(soft)
    if not soft:
        return
    if opts.get("physics_guard") is None:
        from .critical import soft_marked
        opts.update(soft_marked(board_path, soft))
    else:
        opts["soft_fixed"] = sorted(set(opts.get("soft_fixed") or ()) | set(soft))
    log(f"soft copper: {len(soft)} locked items the last mile may rip under the physics guard")


def route(input_path, output_path, seed=0, time_s=600.0, workdir=None, opts=None, log=_log, task_input=None):
    """Route `input_path` into `output_path`; returns the report. `task_input`: the board the task gave, when
    `input_path` already carries copper an earlier stage of ours wrote: the diagnosis (haslam.route.blocked) calls
    only the task's own copper the input's. None: `input_path` is that board."""
    t0 = clock_now()
    fork = stepcache.fork_context(input_path, seed, time_s, opts)   # HASLAM_STEP_CACHE: fork points
    opts = _settings.merge("bridge", DEFAULT_OPTS, opts)
    input_path, output_path = Path(input_path).resolve(), Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    own_wd = workdir is None
    wd = Path(workdir).resolve() if workdir else Path(tempfile.mkdtemp(prefix="haslam-route-", dir=output_path.parent))
    wd.mkdir(parents=True, exist_ok=True)
    report = dict(input=str(input_path), seed=seed, budget_s=time_s, opts=opts)
    original_input = input_path
    t_start = t0
    # finish (stage 7) has a budget of its own, finish.need (its parts' and its gate's fitted needs), on top of the
    # routing's time_s: the run may take time_s plus that, and finish never gets only what routing left. Where the
    # run's wall limits (haslam.budget.room: the hard deadline, the work-mode ceiling) cannot hold both, routing
    # gives up the difference, unless they cannot hold even finish's need (then routing keeps its time)
    fin_need = finish_need(input_path, opts)
    keep = contextlib.nullcontext()
    if fin_need:
        cut = routing_cut(time_s, fin_need, _budget.room())
        report["finish_budget"] = dict(need_s=fin_need, routing_cut_s=round(cut, 1))
        time_s -= cut
        # the cut above is in counted seconds, fixed at the start; the run's wall limits are wall seconds, and a host
        # busier than the counted rates assume (wall per counted second 2.8-3.4 in finish-budget-5) let routing use
        # the wall finish needed. So routing also keeps finish's need in wall seconds (finish_wall_need: at the wall
        # per counted second measured so far), re-evaluated as it goes: routing ends that much before the run's wall
        # limits, whatever its counted deadlines say (as routing_cut: not where the room cannot hold even finish's need,
        # where routing comes first)
        if _budget.room() >= fin_need:
            keep = _budget.keep_wall(finish_wall_need(input_path, fin_need, _budget.mark()))

    def left():
        # (a run that starts on an already infinite clock has no time: inf - inf is nan, which no comparison stops)
        return -1.0 if t0 == math.inf else time_s - (clock_now() - t0)

    first = opts.get("first_router") or "freerouting"
    if first not in ("freerouting", "tracemaker", "tracemaker-only", *external.ROUTERS):
        raise ValueError(f"first_router {first!r}: freerouting, tracemaker, tracemaker-only or {', '.join(external.ROUTERS)}")
    try:
        keep.__enter__()
        if first == "tracemaker-only":
            # TraceMaker alone, called as in the hybrid: the arm that shows what haslam's stages add
            out = wd / "tracemaker" / "out.kicad_pcb"
            report["router"] = tm = tracemaker.route(
                input_path, out, wd / "tracemaker", seconds=opts["tm_seconds"], threads=opts["tm_threads"],
                seed=seed, bin_spec=opts.get("tracemaker"), log=log, clock=opts.get("tm_clock") or "wall")
            if not tm["ok"]:
                raise RuntimeError(f"TraceMaker wrote no board (rc {tm['rc']}{', killed' if tm['killed'] else ''})")
            publish(out, output_path)
            report["status"] = "routed"
            return report
        # 1-2: export and plan
        kdsn = wd / "kicad.dsn"
        info = pcbnew_io.export_dsn(input_path, kdsn)
        sev = severities(input_path)
        opts["severities"] = sev
        opts["seed"] = seed
        # the hot-loop stage (haslam.route.hotloop; off by default): cells laid and locked, return-plane
        # keep-outs and hot-loop pours, written into a work board that is routed in the input's place
        from . import hotloop
        hl = hotloop.stage(input_path, info, wd / "hotloop", opts, log=log, time_s=time_s)
        if hl is not None:
            report["hotloop"] = {k: v for k, v in hl.items() if k not in ("hazards", "guards", "_ko")}
            report.setdefault("hazards", []).extend(hl.get("hazards") or [])
            if hl.get("board"):
                input_path = Path(hl["board"]).resolve()
                info = pcbnew_io.export_dsn(input_path, kdsn)
        # reference planes (haslam.route.ref_planes): the inner layers next to the outer ones become planes of the
        # circuit's ground, written into a work board that is routed in the input's place, so the plane escapes and
        # the plane-layer pricing below treat them as they treat a designer's plane
        from . import ref_planes
        try:
            rp = ref_planes.pre_route(input_path, wd / "ref-planes", log=log)
        except Exception as e:  # noqa: BLE001 - no planes: the input is routed as it is
            rp = dict(board=None, error=f"{type(e).__name__}: {e}"[:300])
            log(f"ref planes: {rp['error']}")
        report["ref_planes"] = {k: v for k, v in rp.items() if k != "board"}
        if rp.get("board"):
            input_path = Path(rp["board"]).resolve()
            info = pcbnew_io.export_dsn(input_path, kdsn)
        if any(hotloop.hard_zone(z.get("name")) for z in info.get("zones") or []):
            opts["crit_zones"] = [z for z in pcbnew_io.zone_fills(input_path)["zones"]
                                  if hotloop.hard_zone(z.get("name"))]
        if opts.get("reserve_thermals") and opts.get("thermal_pads") is None:
            from . import thermal_access
            from haslam.board.kicad_file import load as load_board
            try:
                rows = thermal_access.assess(load_board(input_path), input_path, info=info)
                access = thermal_access.reservations(rows)
                opts["thermal_pads"] = access["requested"]
            except Exception as e:  # noqa: BLE001 - advisory planner, keep the normal route and DRC
                access = dict(error=f"{type(e).__name__}: {e}"[:300])
            report["thermal_access"] = access
        plain_input = input_path    # without the escapes below, for a router that lays its own
        p = constraints.plan(info, input_path, opts)
        for k in ("ripup_cost_big", "ripup_big_pads"):   # the board's HASLAM_<NAME> text variable, else --set
            opts[k] = constraints.setting(k, input_path, opts)
        zoned = any(z.get("net") for z in info.get("zones") or [])
        share = strict_share(opts, seed, input_path)
        planes = zoned and opts.get("plane_escapes")
        balls = bool(constraints.setting("ball_escapes", input_path, opts))   # HASLAM_BALL_ESCAPES, --set, default
        if balls:
            from .escape import has_grid
            balls = has_grid(info)    # no ball grid: no escape stage (its staging and Space cost time)
        if planes or (zoned and share) or balls:
            te = clock_now()
            staged = drc.stage_board(input_path, input_path, wd / "escapes")
            fills = pcbnew_io.zone_fills(staged)["zones"] if zoned else []   # refilled with the board's rules
        if zoned and share and opts.get("planes", "cost") == "cost":
            fp_ = translate.fill_planes(info, fills)
            opts["strict_planes"] = sorted(l for l, (n, a) in fp_.items() if a >= share)
            report["plane_fill_shares"] = {l: [n, round(a, 3)] for l, (n, a) in fp_.items()}
        if planes or balls:
            from . import lastmile
            esc = wd / "escapes" / "escaped.kicad_pcb"
            got = lastmile.plane_escapes(staged, info, p, fills if planes else [], esc, sev=sev, log=log, balls=balls,
                                         deadline=clock_now() + max(10.0, opts.get("escape_share", 0.15) * left()),
                                         escape_opts=opts)
            report["plane_escapes"] = {k: v for k, v in got.items() if k not in ("added", "escape")}
            if got.get("escape"):
                # the escape plan per package (per ball: layer, side, via, exit), and what no routing
                # can escape under the board's rules (the "blocked" section's packages)
                report["escape"] = {k: v for k, v in got["escape"].items() if k not in ("blocked", "hazards")}
                # haslam's own via blocking an escape the rules allow (escape.own_via): a hazard
                report.setdefault("hazards", []).extend(got["escape"].get("hazards") or [])
                if got["escape"]["blocked"]:
                    report["blocked_packages"] = got["escape"]["blocked"]
            if got["added"]:
                esc_in = drc.stage_board(esc, input_path, wd / "escaped")
                input_path = esc_in
                info = pcbnew_io.export_dsn(input_path, kdsn)
                p = constraints.plan(info, input_path, opts)
            report["plane_escapes"]["seconds"] = round(clock_now() - te, 1)
        if opts.get("stage_escape") and left() > 0:
            from . import host_close
            try:
                reserved, evidence = host_close.reserve_branches(
                    input_path, wd / "stage-branches", opts["stage_escape"], info, p, sev,
                    clock_now() + opts.get("escape_share", 0.15) * left(), log)
            except Exception as exc:  # the unmodified host is still routable
                reserved, evidence = None, dict(accepted=False, error=f"{type(exc).__name__}: {exc}"[:300])
            report["stage_branches"] = evidence
            if reserved:
                input_path = reserved
                info = pcbnew_io.export_dsn(input_path, kdsn)
                p = constraints.plan(info, input_path, opts)
        p.plane_policy = plane_policy(opts)
        p.plane_cost = opts.get("plane_cost")
        p.strict_planes = opts.get("strict_planes") or []
        p.outer_surcharge = opts.get("outer_surcharge")
        p.pad_shapes = opts.get("pad_shapes") or "kicad"
        tree = specctra.read(kdsn)
        report["translate"] = translate.apply(tree, p, info)
        if opts.get("fat_pins"):
            # landing polygons for small power pads (pad_stubs.fatten_dsn): DSN only, the real pads come back
            from haslam.board.kicad_file import load as load_board
            from . import pad_stubs
            report["fat_pins"] = pad_stubs.fatten_dsn(tree, pad_stubs.plan(load_board(input_path, rules=True)), info)
            log(f"fat pins: {report['fat_pins']}")
        report["permuted"] = translate.permute(tree, seed)
        report["plan"] = plan_summary(p)
        if "thermal_access" in report:
            access = report["thermal_access"]
            access["corridors"] = sum(o.why.startswith("thermal spokes ") for o in p.obstacles)
            log(f"thermal access: {access['corridors']} corridors, {len(access.get('constrained', []))} "
                f"constrained lands, {access.get('unknown', 0)} unknown " + access.get("error", ""))
        report.setdefault("hazards", []).extend(p.unheld_rules)
        dsn = wd / "board.dsn"
        specctra.write(tree, dsn)
        translate.write_rules(p, dsn)
        log(f"plan: {len(p.classes)} classes, {len(p.obstacle_classes)} obstacle classes, "
            f"{report['translate'].get('obstacles')} obstacles ({clock_now() - t0:.1f}s)")
        if getattr(p, "current_nets", None):
            log(f"plan: nets with a planned current (need, mm) "
                f"{ {n: round(w, 3) for n, w in sorted(p.current_nets.items())} }"
                + (f"; ground needs from an assumed load current (class prior): {p.need_assumed}"
                   if getattr(p, "need_assumed", None) else ""))
            report.setdefault("plan", {}).update(current_nets=dict(p.current_nets),
                                                 need_assumed=list(getattr(p, "need_assumed", None) or []))
        if p.notes.get("dru_rejected"):
            log(f"rules: KiCad drops the .kicad_dru ({p.notes['dru_rejected']}); no custom rules applied")

        # 3: route. Freerouting stops itself at its job timeout and writes what it has; it is
        # killed only past its grace period, inside our deadline. If it still writes nothing,
        # one quick pass gives a partial board, and the output is never missing.
        settings = router_settings(p, opts)
        reserve = 20.0 if opts.get("repair") else 10.0
        grace = opts.get("router_grace")
        grace = freerouting.GRACE_S if grace is None else grace
        budget = router_budget(left(), opts)
        if first == "tracemaker":
            # TraceMaker on the escaped input (the plane escapes in place), on its own wall clock. Its
            # time stands for the router's share: the stages after it get the budget they get after
            # Freerouting (t0 moves by the clock it spent less that share; under counted work, haslam.budget,
            # it charges nothing, so t0 moves back by the share)
            run = None
            tb = clock_now()
            out = wd / "tracemaker" / "out.kicad_pcb"
            report["router"] = tm = tracemaker.route(
                input_path, out, wd / "tracemaker", seconds=opts["tm_seconds"], threads=opts["tm_threads"],
                seed=seed, extra=tm_layer_args(p, info, opts), bin_spec=opts.get("tracemaker"), log=log,
                clock=opts.get("tm_clock") or "wall")
            t0 += (clock_now() - tb) - budget
            tm["router_share_s"] = round(budget, 1)
            from .critical_write import routing
            if tm["ok"]:
                publish(out, output_path)
                report["status"] = "routed"
            else:
                # as a Freerouting run without a session: the input goes on unrouted, and the
                # repair rounds and the last mile route what they can
                log(f"tracemaker wrote no board (rc {tm['rc']}): the repair rounds start from the input")
                publish(input_path, output_path)
                report["status"] = "no_session"
            routed = routing(output_path)
        elif first == "trouting":
            # as TraceMaker above: the stages after it get the budget they get after Freerouting
            from haslam.place.pipeline import _default_workers
            run = None
            tb = clock_now()
            report["router"] = ext = external.trouting(plain_input, wd / "external", cpu_s=budget, log=log,
                                                       setups=int(opts["trouting_setups"]), jobs=_default_workers())
            _budget.add_cpu(ext["cpu_s"])      # in a process namespace of its own, which os.times() does not see
            t0 += (clock_now() - tb) - budget
            ext["router_share_s"] = round(budget, 1)
            if not ext["ok"]:       # the rounds below would be our own router on an unrouted board
                raise external.ExternalRouterError(f"trouting wrote no board (rc {ext['rc']}, killed {ext['killed']}): {ext['error']}")
            report["status"] = "routed"
            publish(ext["board"], output_path)
            from .critical_write import routing
            routed = routing(output_path)
        else:
            run = freerouting.route(dsn, wd / "board.ses", wd, passes=opts.get("passes") or 0, settings=settings,
                                    budget_s=budget, hard_s=max(budget, min(budget + grace, left() - reserve)),
                                    log_path=wd / "freerouting.log")
            report["router"] = dict(seconds=run.seconds, rc=run.rc, timed_out=run.timed_out, report=run.report,
                                    settings=settings)
            # final_state COMPLETED also ends a run whose work budget ran out inside its first pass, with most
            # connections never tried: the stop reason and the passes say which (freerouting.stop_text)
            report["router"]["first_pass_cut"] = freerouting.first_pass_cut(run.report)
            log(f"freerouting: rc={run.rc} {run.seconds:.1f}s state={run.report.get('final_state')} "
                f"{freerouting.stop_text(run.report)} score={run.report.get('router_score')}")
        if run is None:
            pass    # TraceMaker's board is in place
        elif run.ses is None and left() > 25:
            quick = max(10.0, min(60.0, (left() - 15) * 0.5))
            log(f"freerouting wrote no session ({'killed' if run.timed_out else 'rc=' + str(run.rc)}): "
                f"one quick pass ({quick:.0f}s)")
            run = freerouting.route(dsn, wd / "board_quick.ses", wd, passes=1, settings=settings, budget_s=quick,
                                    hard_s=max(quick, min(quick + grace, left() - 10)),
                                    log_path=wd / "freerouting_quick.log")
            report["router_quick"] = dict(seconds=run.seconds, rc=run.rc, timed_out=run.timed_out,
                                          report=run.report)
        if run is None:
            pass
        elif run.ses is None:
            # nothing from the router (a board too big for one pass in the time: polarfire SoM,
            # every attempt): the input goes on unrouted, and the repair rounds and the last
            # mile route what they can, instead of ending the attempt with no board
            publish(input_path, output_path)
            from .critical_write import routing
            routed = routing(output_path)
            report["status"] = "no_session"
        else:
            # 4: import
            ses = specctra.read(run.ses)
            report["session"] = translate.fix_session(ses, p)
            ses_k = wd / "board_kicad.ses"
            specctra.write(ses, ses_k)
            imp = import_session(input_path, ses_k, output_path)
            routed = imp.get("routing") or []
            report["import_check"] = imp["import_check"]
            report.setdefault("hazards", []).extend(imp["hazards"])
            report["status"] = "routed"
        stepcache.save_fork(fork, "routed", {"board": output_path, "ses": run.ses if run else None}, clock_now() - t0)
        # the input's locked tracks and vias (pre-routes): exported as fixed wiring, never
        # returned by Freerouting, kept as they are by KiCad's import; the repair loop never
        # rips, widens or unlocks them
        opts["fixed_uuids"] = sorted(r["uuid"] for r in routed if r.get("locked"))
        report["fixed_items"] = len(opts["fixed_uuids"])
        # ... but those marked soft (haslam.em.pnr's physics copper) the last mile may rip, as its last
        # tier, under the physics guard
        _add_soft(opts, input_path, [r["uuid"] for r in routed if r.get("locked")], report, log)

        # 5: DRC and repair. The stages after routing end at t0 + time_s: what follows them has a budget of its own
        # (the diagnosis: blocked.need_s; finish: finish.need; the CLI's recheck: board_hazards.recheck_need), so no
        # slice is kept for it. Each runs while the run's wall room (haslam.budget.room) holds its need
        from .finish import size_of
        n_pads = size_of(original_input)["pads"]
        final_rep = None
        from . import thermal_vias
        try:
            hot = thermal_vias.planned(original_input, opts)[0]
        except Exception as e:  # noqa: BLE001 - unreadable operating facts: no thermal vias
            log(f"thermal vias: {type(e).__name__}: {e}")
            hot = []
        tv_s = min(float(opts.get("thermal_via_s") or 0.0), 0.1 * time_s) if hot else 0.0
        # the hot-loop escape round's time is kept from the repair rounds (hdmi2rgb H: the rounds used it all,
        # so no keep-out was lifted for the 12 connections it held open)
        esc_s = 0.0
        if hl is not None and hl.get("_ko"):
            # with the cell stage the round may end in Freerouting repair rounds (hotloop.escape_round)
            cells = (hl.get("settings") or {}).get("cells")
            esc_s = min(max(120.0, 0.15 * time_s), 0.25 * time_s) if cells else min(max(60.0, 0.08 * time_s), 0.2 * time_s)
        from . import repair
        r0 = repair.round0_need(n_pads)
        if opts.get("repair") and _budget.room() >= r0:
            # the loop's round 0 (the DRC every later stage reuses) gets its own need even when routing used the time
            # (where routing also spent the wall time kept for finish, budget.lend opens it for that DRC, which finish
            # starts from too; the deadline is then finite, and the loop's later steps see the spent keep and stop)
            with _budget.lend(repair.round0_wall_s(output_path)):
                until = max(t0 + time_s - tv_s - esc_s, clock_now() + r0)
            report["repair"] = repair.loop(input_path, output_path, wd, p, info, opts, deadline=until, log=log)
            final_rep = report["repair"].pop("_report", None)
            report.setdefault("hazards", []).extend(report["repair"].pop("hazards", None) or [])
            if hl is not None and hl.get("_ko") and final_rep and left() > 30 \
                    and (report["repair"].get("final") or {}).get("unconnected"):
                # a cell's own pin walled in by its keep-out: open that pin's corridor, last mile again
                try:
                    got = hotloop.escape_round(input_path, output_path, wd / "hotloop-escape", p, info, opts, hl,
                                               final_rep, deadline=t0 + time_s - tv_s, log=log)
                except Exception as e:  # noqa: BLE001 - the routed board stands
                    log(f"hotloop escape round: {type(e).__name__}: {e}")
                    got = None
                if got is not None:
                    final_rep, summ, p, opened = got
                    report["repair"]["final"] = summ
                    report["hotloop"]["escapes_opened"] = opened
                    report["hotloop"]["keepout_lifted"] = hl.get("keepout_lifted") or []
                    report.setdefault("hazards", []).extend(
                        h for h in hl.get("hazards") or [] if h.get("code") == "hotloop_keepout_lifted")
            if hot and left() > 20:
                # after the repair and last-mile rounds, which judge connections only: the hot parts'
                # thermal vias and solid heat pads, judged by KiCad's DRC like a round (haslam.route.thermal_vias)
                report["thermal_vias"] = thermal_vias.run(input_path, output_path, wd, p, info, opts,
                                                          deadline=t0 + time_s,
                                                          best=report["repair"].get("final"), log=log)
                tv_rep = report["thermal_vias"].pop("_report", None)
                if report["thermal_vias"].get("thermal"):
                    # the push-back: what each hot part's heat path costs, what was done, what would
                    # change it (haslam.route.thermal_vias.pushback), beside "blocked"
                    report["thermal"] = report["thermal_vias"]["thermal"]
                if report["thermal_vias"].get("kept"):
                    report["repair"]["final"] = report["thermal_vias"]["after"]
                    final_rep = tv_rep or final_rep
            opens = (report["repair"].get("final") or {}).get("unconnected")
            if opts.get("blocked") and final_rep and opens:
                from . import blocked as _blocked
                need = _blocked.need_s(n_pads, opens)
                diag = finish_time(need, left(), min(_budget.room(), _budget.kept_room()))
                report["blocked_budget"] = dict(need_s=round(need, 1), given_s=round(diag, 1))
                if diag > 0:
                    report["blocked"] = diagnose(output_path, input_path, task_input or original_input, info, p, final_rep, sev, wd,
                                                 deadline=clock_now() + diag, log=log, opts=opts)
                    report.setdefault("hazards", []).extend(report["blocked"].get("hazards") or [])
        elif opts.get("drc", True) and left() > 20:
            staged = drc.stage_board(output_path, input_path, wd / "drc")
            rep = drc.run(staged, wd / "drc" / "drc.json", timeout=max(10, left() - 5))
            report["drc"] = drc.summary(rep)
        report.setdefault("hazards", []).extend(no_verdict(report, opts, _budget.room(), r0))
        if hl is not None and hl.get("guards") and output_path.exists():
            # the keep-outs guided the routing only; the output never carries them (the pours stay)
            from . import critical_write as W
            W.edit(output_path, output_path, drop_guards=True)
            if final_rep and (report.get("repair") or {}).get("final", {}).get("unconnected"):
                report.setdefault("hazards", []).extend(hotloop.blocked_by_keepout(
                    final_rep, hl["guards"], gnd={g["net"] for g in hl["guards"]}))
        hc = clear_hook(output_path, input_path, wd / "hotloop-clear", opts, deadline=t0 + time_s, log=log,
                        report=report)
        if hc is not None:
            report["hotloop_clear"] = hc
        stepcache.save_fork(fork, "repaired", {"board": output_path}, clock_now() - t0)
        keep.__exit__(None, None, None)
        keep = contextlib.nullcontext()
        parts = finish_parts(opts, p)
        fin_s = 0.0
        if parts:
            from . import finish
            # its own budget (finish.need), or what routing left when that is more; never past the run's wall limits
            # (room, wall seconds, in counted seconds at the run's measured wall per counted second)
            need_s = finish.need(output_path, parts)
            fin_s = finish_time(need_s, left(), _budget.room() / _budget.wall_rate(min_s=need_s))
            report.setdefault("finish_budget", {}).update(need_s=need_s, given_s=round(fin_s, 1))
        if parts and finish.can_start(output_path, parts, fin_s):
            # the keep-outs dropped above are ground copper over the ground plane, which refills there: the
            # repair loop's DRC stands for the board (a DRC more cost aifryz K finish's power part, skipped for
            # time, and with it the ground vias round the cell: 1.49 -> 2.24 nH)
            report["finish"] = finish_hook(output_path, input_path, wd / "finish", parts, time_s=fin_s,
                                           base_report=final_rep if opts.get("repair") else None, log=log)
            report.setdefault("hazards", []).extend(report["finish"].pop("hazards", None) or [])
        elif parts:
            from haslam import hazards as H
            why = f"time: {fin_s:.0f} s to the run's wall limit, {need_s:.0f} s needed"
            report["finish"] = dict(skipped=why, parts=parts)
            report.setdefault("hazards", []).append(H.make(
                "finish_part_skipped", "info", "data",
                f"The finish stage ({', '.join(parts)}) did not run: the run's hard deadline left no room for it "
                f"({why}); the board has the router's copper shapes and widths.",
                objects=list(parts), evidence=dict(reason=why, parts=list(parts)),
                fix="Run python -m haslam.route.cli finish on the board, or give the run a later hard deadline."))
        elif opts.get("finish_deferred"):
            # a portfolio attempt (HASLAM_FINISH_KEPT=1): the wrapper finishes the board it keeps (P6)
            report["finish"] = dict(skipped="deferred: the restart portfolio finishes the kept board")
        if report.get("blocked_packages"):
            # packages no routing can escape under the board's rules (escape.certificate), in front
            # of the per-connection diagnosis
            blk = report.setdefault("blocked", {})
            blk["packages"] = report.pop("blocked_packages")
            # relaxations beyond the fab's standard class are manufacturing hazards (haslam.route.fab)
            for c in blk["packages"]:
                report.setdefault("hazards", []).extend(c.get("hazards") or [])
            blk["summary"] = [c["summary"] for c in blk["packages"]] + list(blk.get("summary") or [])
        stepcache.save_fork(fork, "final", {"board": output_path}, clock_now() - t0, report)
        return report
    finally:
        keep.__exit__(None, None, None)
        report["opts"] = {k: v for k, v in opts.items()
                          if k not in ("crit_zones", "fixed_uuids", "severities", "soft_fixed", "physics_guard",
                                       "intent", "stage_soft", "stage_ports")}
        report["seconds"] = round(clock_now() - t_start, 2)
        if own_wd and not opts.get("keep"):
            shutil.rmtree(wd, ignore_errors=True)
        else:
            report["workdir"] = str(wd)


def clear_hook(board, input_path, workdir, opts, deadline, log=_log, report=None):
    """haslam.route.hotloop.clear on a routed board when the hotloop_clear setting is on (design D: the cells'
    returns cleared of foreign copper after routing, kept per cell only when better); None when off. Its
    hazards go to `report`."""
    from . import hotloop
    if not hotloop.settings(input_path, opts).get("clear") or not Path(board).exists():
        return None
    if os.environ.get("HASLAM_CLEAR_KEPT") == "1":
        # a restart portfolio's attempt or final pass (tools/haslamres/restart.py --clear): the wrapper clears the board
        # it keeps once, with an allowance of its own, so clearing never depends on the time an attempt has left
        return dict(cells=[], skipped="deferred: the restart portfolio clears the kept board")
    rep = hotloop.clear(input_path, board, workdir, opts=opts, deadline=deadline, log=log)
    if report is not None:
        report.setdefault("hazards", []).extend(rep.pop("hazards", None) or [])
    return rep


def tm_layer_args(p, info, opts):
    """The attempt's plane policy as TraceMaker's layer options (opts tm_planes "haslam"): the inner plane
    layers (translate.plane_layers) cost plane_cost x where Freerouting's would (planes "cost"), and get
    no tracks where Freerouting's are power layers (the attempt's strict planes; planes "keep"/"strict":
    all of them). Vias still pass through and reach the fills there."""
    if (opts.get("tm_planes") or "haslam") == "none":
        return []
    planes = set(translate.plane_layers(info))
    pol = getattr(p, "plane_policy", "cost")
    if pol == "signal":
        return []
    strict = set(getattr(p, "strict_planes", None) or ()) if pol == "cost" else planes
    cost = {l: float(getattr(p, "plane_cost", None) or translate.PLANE_COST) for l in planes} if pol == "cost" else {}
    return tracemaker.layer_args(sorted(strict), cost)


def finish_parts(opts, plan=None):
    """The finish parts an attempt runs at its end: opts finish (finish_parts, else all), else the
    legacy single passes routed through it (power_copper -> "power", pad_trim -> "trim")."""
    if opts.get("finish"):
        from . import finish
        return list(opts.get("finish_parts") or finish.PARTS)
    parts = ["power"] if opts.get("power_copper") else []
    trim = opts.get("pad_trim")
    if trim if trim is not None else getattr(plan, "pad_entry", "centre") == "edge":
        parts.append("trim")
    return parts


def routing_cut(time_s, need_s, room_s):
    """Seconds routing gives up from its `time_s` so that finish's own `need_s` fits in the `room_s` the run's wall
    limits leave: none while both fit, and none when not even `need_s` fits (routing first: no finish without it)."""
    return max(0.0, time_s + need_s - room_s) if room_s >= need_s else 0.0


def no_verdict(report, opts, room_s, need_s):
    """[hazard] when the repair stage was asked for and ended without a KiCad DRC of the board it hands on: no repair
    round and no last mile ran, and what the report says of the board's errors and open connections is not checked."""
    if not opts.get("repair") or (report.get("repair") or {}).get("final"):
        return []
    from haslam import hazards as H
    err = next((r["drc_error"] for r in (report.get("repair") or {}).get("rounds") or [] if r.get("drc_error")), None)
    why = f"its first KiCad DRC failed: {err}" if err else \
        f"{room_s:.0f} s to the run's wall limit, {need_s:.0f} s needed for its first KiCad DRC"
    return [H.make("repair_not_run", "warn", "data",
                   f"The repair rounds and the last mile did not run ({why}): the board is as the router left it, its DRC "
                   f"errors not repaired and its open connections not retried.", objects=["repair"],
                   evidence=dict(reason=why),
                   fix="Run python -m haslam.route.cli lastmile on the board, or route it again on a less loaded host or "
                       "with a later hard deadline.")]


def finish_time(need_s, left_s, room_s):
    """finish's budget: its own `need_s`, or what routing left (`left_s`) when that is more, within `room_s`."""
    return min(max(need_s, left_s), room_s)


def finish_wall_need(board_path, need_s, mark):
    """A callable: the wall seconds finish's `need_s` (counted) takes at what this run has measured so far: its DRC
    margin (finish.safety_margin, one KiCad DRC) at the wall per charged second of this process's DRCs
    (drc.wall_need_s), the rest at the wall per counted second since `mark` (haslam.budget.wall_rate, once routing has
    done at least `need_s` of counted work; 1 before)."""
    from . import finish
    margin = finish.safety_margin(board_path)
    rest = max(0.0, float(need_s) - margin)

    def need():
        return rest * _budget.wall_rate(mark, min_s=need_s) + margin * drc.wall_rate()
    return need


def finish_need(board_path, opts, plan=None):
    """Seconds of budget the attempt's finish needs on `board_path` (finish.need of finish_parts), 0 without one."""
    parts = finish_parts(opts, plan)
    if not parts:
        return 0.0
    from . import finish
    return finish.need(board_path, parts)


def finish_hook(output_path, project_board, workdir, parts, time_s, base_report=None, log=_log):
    """haslam.route.finish on the routed `output_path` (with `project_board`'s rules), replacing it when
    the gate kept a change. `base_report`: the repair loop's DRC of that board (the gate reuses it).
    Returns the finish report without its journal and gate rounds."""
    from . import finish
    wd = Path(workdir)
    try:
        rep = finish.run(output_path, wd / "out.kicad_pcb", project=project_board, opts=dict(parts=tuple(parts)),
                         workdir=wd / "work", time_s=time_s, base_report=base_report, log=log)
    except Exception as e:      # noqa: BLE001 - a post-pass never costs the routed board
        from haslam import hazards as H
        log(f"finish: skipped: {type(e).__name__}: {e}")
        return dict(error=f"{type(e).__name__}: {e}", hazards=[H.make(
            "finish_failed", "warn", "data", f"The finish stage failed and was skipped: {type(e).__name__}: {e}"[:300],
            objects=["finish"], fix="Report the board; it is handed back as routed, without rule D tails, taut "
                                    "arcs or power copper.")])
    if rep.get("kept"):
        publish(wd / "out.kicad_pcb", output_path)
    for k in ("journal", "gate_rounds"):
        rep.pop(k, None)
    shutil.rmtree(wd / "work", ignore_errors=True)
    return rep


def diagnose(output_path, input_path, original_input, info, plan, drc_report, sev, wd, deadline, log=_log, opts=None):
    """haslam.route.blocked on the final board: what makes each open connection impossible. `original_input`: the
    board the task gave; its tracks and vias are the input's copper, every other one is ours."""
    from haslam.board.kicad_file import load
    from . import blocked
    try:
        staged = drc.stage_board(output_path, input_path, wd / "blocked")
        fills = pcbnew_io.zone_fills(staged)["zones"]
        inb = load(original_input)
        ids = {t.uuid for t in inb.tracks} | {v.uuid for v in inb.vias}
        out = blocked.diagnose(staged, info, plan, fills, drc_report, sev=sev, input_ids=ids, deadline=deadline,
                               log=log, opts=opts)
        log(f"blocked: {len(out['blocked'])} connections the rules block, {len(out['congestion'])} congestion, "
            f"{len(out['stranded'])} stranded copper, {out['undiagnosed']} not diagnosed"
            f"{', open nets KiCad names but haslam sees joined: ' + ', '.join(out['unseen']) if out['unseen'] else ''}"
            f" ({out['seconds']} s)")
        return out
    except Exception as e:  # noqa: BLE001 - a diagnosis never costs the routed board
        log(f"blocked: diagnosis failed: {type(e).__name__}: {e}")
        from haslam import hazards as H
        return dict(error=f"{type(e).__name__}: {e}", hazards=[H.make(
            "diagnosis_failed", "warn", "data", "The diagnosis of the open connections failed and was skipped: "
            f"{type(e).__name__}: {e}"[:300], objects=["blocked"], fix="Read an open connection as open for a reason "
                                                                       "not known, not as congestion.")])


def last_mile_only(input_path, board_path, output_path, time_s=120.0, seed=0, workdir=None, opts=None, log=print):
    """The post-route stage alone on a routed board: `board_path` (routed from the task's
    `input_path`, whose project files and own DRC errors are the reference) is checked with
    KiCad's DRC and handed to the last mile (repair._last_mile: its joins, the nested repair of
    what they rip, KiCad's DRC of every round). `output_path` gets the board, replaced only by a
    round KiCad finds better. The restart wrapper runs it on the board it keeps, so a board
    whose attempt ended late still gets its last mile (magtag 2.9in: the kept attempt ended at
    1,363 s of 1,519 s with 2 open connections that a last mile closes in 33 s). Returns a
    report like route()'s."""
    from . import repair
    t0 = clock_now()
    opts = _settings.merge("bridge", DEFAULT_OPTS, opts)
    input_path, output_path = Path(input_path).resolve(), Path(output_path).resolve()
    output_path.parent.mkdir(parents=True, exist_ok=True)
    own_wd = workdir is None
    wd = Path(workdir).resolve() if workdir else Path(tempfile.mkdtemp(prefix="haslam-lastmile-", dir=output_path.parent))
    wd.mkdir(parents=True, exist_ok=True)
    report = dict(input=str(input_path), board=str(board_path), seed=seed, budget_s=time_s, mode="last mile only")
    deadline = t0 + time_s - 5
    try:
        publish(board_path, output_path)
        info = pcbnew_io.export_dsn(input_path, wd / "kicad.dsn")
        opts["severities"] = severities(input_path)
        opts["seed"] = seed
        p = constraints.plan(info, input_path, opts)
        p.plane_policy = plane_policy(opts)
        p.plane_cost = opts.get("plane_cost")
        p.pad_shapes = opts.get("pad_shapes") or "kicad"
        from .critical_write import routing
        fixed = {r["uuid"] for r in routing(input_path) if r.get("locked")}   # the input's pre-routes
        from . import hotloop
        if hotloop.active(hotloop.settings(input_path, opts)):
            # the hot-loop stage's cell copper (locked on the routed board): the last mile keeps it
            fixed |= {r["uuid"] for r in routing(board_path) if r.get("locked")}
        opts["fixed_uuids"] = sorted(fixed)
        # soft copper (haslam.em.pnr's) on the board as it stands: the last mile's last tier may rip it
        _add_soft(opts, board_path, [r["uuid"] for r in routing(board_path) if r.get("locked")], report, log)
        staged = drc.stage_board(output_path, input_path, wd / "start")
        rep = drc.run(staged, wd / "start" / "drc.json", timeout=max(10, time_left(deadline)))
        if hotloop.active(hotloop.settings(input_path, opts)):
            # the keep-outs, with the corridors of the cell pins this board leaves open
            cz = hotloop.last_mile_crit_zones(input_path, board_path, info, wd / "hotloop", opts, log=log,
                                              drc_report=rep)
            if cz:
                opts["crit_zones"] = cz
                p = constraints.plan(info, input_path, opts)
                p.plane_policy = plane_policy(opts)
                p.plane_cost = opts.get("plane_cost")
                p.pad_shapes = opts.get("pad_shapes") or "kicad"
        best = drc.summary(rep)
        report["start"] = best
        log(f"last mile only: {best['errors']} errors {best['by_type']}, {best['unconnected']} unconnected")
        rounds = []
        # stitching vias for fill pieces KiCad sees apart, before the last mile and after it (repair.loop's order)
        got = repair.stitch_pours(input_path, output_path, wd / "stitch0", info, p, opts, deadline, best, rep, rounds,
                                  "stitch0", base=lambda: repair.input_errors(input_path, wd, deadline), log=log)
        if got is not None:
            best, rep, _d, uuids = got
            fixed |= set(uuids)
        if best["unconnected"] or best["errors"]:
            base = repair.input_errors(input_path, wd, deadline) if best["errors"] else {}
            before = rep
            rep = repair._last_mile(input_path, output_path, wd, p, info, opts, deadline, rounds, best, rep, fixed,
                                    log, base=base) or rep
            if rep is not before:       # the last mile kept a board: it may have cut a pour
                best = next((r for r in reversed(rounds) if r.get("final")), {}).get("final") or best
                repair.stitch_pours(input_path, output_path, wd / "stitch1", info, p, opts, deadline, best, rep,
                                    rounds, "stitch1", base=lambda: repair.input_errors(input_path, wd, deadline),
                                    log=log)
        final = next((r for r in reversed(rounds) if r.get("final")), {}).get("final") or best
        report.update(rounds=rounds, final=final, status="repaired")
        # the portfolio's final pass: the cells' returns cleared after the last mile, before finish
        hc = clear_hook(output_path, input_path, wd / "hotloop-clear", opts, deadline=deadline, log=log,
                        report=report)
        if hc is not None:
            report["hotloop_clear"] = hc
        return report
    finally:
        report["seconds"] = round(clock_now() - t0, 2)
        if own_wd and not opts.get("keep"):
            shutil.rmtree(wd, ignore_errors=True)
        else:
            report["workdir"] = str(wd)


def router_budget(left_s, opts):
    """Seconds for the first routing out of `left_s`: router_share of it (router_share_alone
    without the repair loop); router_share "auto" keeps repair_reserve_s for the repair
    rounds and never gives the router less than 0.6."""
    if not opts.get("repair"):
        share = opts.get("router_share_alone", 0.9)
    else:
        share = opts.get("router_share", 0.6)
        if share == "auto":
            reserve = float(opts.get("repair_reserve_s", 600.0))
            share = max(0.6, 1.0 - reserve / max(left_s, 1.0))
    return max(20.0, left_s * float(share))


def strict_share(opts, seed, board_path=None):
    """The attempt's plane_strict_share (constraints.setting: the board's HASLAM_PLANE_STRICT_SHARE,
    else opts, else "odd"): "odd" is 0.8 on odd seeds and none on even ones."""
    s = constraints.setting("plane_strict_share", board_path, opts)
    if s == "odd":
        return 0.8 if seed % 2 else None
    return float(s) if s else None


def plane_policy(opts, free_round_with_open=False):
    """translate's plane_policy for a routing: 'cost' (inner planes priced high), 'power'
    (inner planes carry no traces) or 'signal'. With opts planes 'keep', a repair round with
    open connections falls back to 'signal'."""
    pol = opts.get("planes", "cost")
    if pol == "cost":
        return "cost"
    if pol == "allow" or (pol == "keep" and free_round_with_open):
        return "signal"
    return "power"


def router_settings(p, opts, repair=False):
    # neck-down at pins: a net class's width is KiCad's default, not a limit (DRC checks the
    # board minimum and custom rules); with the fork's floor (min_trace_width_um, the largest
    # legal minimum) Freerouting may narrow a track into a pin narrower than the class
    neck = bool(opts.get("neckdown")) and bool(p.min_width)
    s = {"automatic_neckdown": "true" if neck else "false"}
    fan = opts.get("fanout")
    if not fan or (repair and fan == "first"):
        s["fanout.enabled"] = "false"
    s["copper_to_edge_clearance_um"] = specctra.fmt(p.edge_clearance * 1000)
    if p.neck_width:
        nw = p.neck_width
        if opts.get("neck_floor") == "class" and p.class_floor > nw:
            nw = p.class_floor
        s["neck_width_um"] = specctra.fmt(nw * 1000)
    if (p.neck_width and getattr(p, "current_nets", None)
            and opts.get("power_boards") not in (None, False, 0, "0", "false", "False", "")):
        # per net, the width its planned current needs: the fork never starts such a net necked (a necked start lays
        # the current on the neck for the whole connection: obd-solar, diode663), necks it down at pins, and retries
        # a connection that fails at class width at its need before the neck (older builds ignore it)
        s["autorouter.current_net_widths_um"] = ",".join(f"{_fr_name(n)}:{specctra.fmt(w * 1000)}"
                                                         for n, w in sorted(p.current_nets.items()))
        if getattr(p, "pad_shares", None):
            # the light pads and the share of that current each carries: their connections get the class width
            s["autorouter.pad_current_shares"] = ",".join(
                ":".join([_fr_name(n).replace("=", "%3D"), specctra.fmt(floor * 1000), *(f"{_fr_name(k).replace('=', '%3D')}={x:.4g}" for k, x in sorted(on.items()))])
                for n, (floor, on) in sorted(p.pad_shares.items()))
    if not opts.get("start_necked", True):
        s["autorouter.start_necked"] = "false"
    if int(float(opts.get("neck_rewiden") or 0)) > 0:
        s["autorouter.neck_rewiden"] = str(int(float(opts["neck_rewiden"])))
        if opts.get("neck_rewiden_end"):
            s["autorouter.neck_rewiden_end"] = "true"
            s["autorouter.neck_rewiden_keepout_um"] = specctra.fmt(float(opts.get("neck_rewiden_keepout_um") or 0))
    if float(opts.get("neck_corridor_um") or 0) > 0:
        s["autorouter.neck_corridor_um"] = specctra.fmt(float(opts["neck_corridor_um"]))
    if p.min_width:
        # the fork's floor for every neck-down (pads, fanout, retries); older builds ignore it
        s["min_trace_width_um"] = specctra.fmt(p.min_width * 1000)
    cost = ripup_cost(p, opts)
    if cost is not None:
        s["scoring.start_ripup_costs"] = str(cost)
    return s


def _fr_name(net):
    """A net name for the fork's net:value lists: '%', ',' and ':' percent-encoded (the fork decodes them)."""
    return net.replace("%", "%25").replace(",", "%2C").replace(":", "%3A")


def ripup_cost(p, opts):
    """Freerouting's start rip-up cost for this plan, or None for its own default (100): ripup_cost_big
    on boards with more than ripup_big_pads pins (constraints.DEFAULTS; HASLAM_<NAME> text variable or
    --set override, resolved in route() into opts). Only route() and its repair rounds set it: the
    last-mile-only pass keeps Freerouting's default, as in the A/B that chose it (fr-ripup-ab6)."""
    if opts.get("ripup_cost_big") is None or opts.get("ripup_big_pads") is None:
        return None
    big, cost = float(opts["ripup_big_pads"]), int(float(opts["ripup_cost_big"]))
    if len(p.pin_class) <= big or cost == 100:
        return None
    return cost


def plan_summary(p):
    return dict(
        classes={n: dict(nets=len(rc.nets), netclass=rc.netclass, widths=rc.widths, via=rc.via)
                 for n, rc in p.classes.items()},
        obstacle_classes=len(p.obstacle_classes), obstacles=len(p.obstacles), net_graphics=len(p.net_graphics),
        pins=len(p.pin_class), edge_clearance=p.edge_clearance, neck_width=p.neck_width, min_width=p.min_width,
        notes={k: v for k, v in p.notes.items() if k != "same_net_via_pitch"})
