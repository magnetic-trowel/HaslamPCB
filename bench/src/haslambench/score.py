# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent scoring: rebuild the board from the task input, then run DRC under the
reference rules.

The scorer never judges the file a method wrote. It transplants only what the task lets
a method change into a fresh copy of the task input: tracks, arcs and vias for routing,
plus, in route and joint tasks, the copper zones and net copper graphics a method adds and pads'
own zone connection; footprint poses (position, rotation, side) and the place and angle of the moved
parts' visible Reference and Value labels for placement. Edits to anything
else (rules, outline, keepouts, the zones the task gives, other pad properties, layers, nets)
therefore cannot change a score. Since task spec 12 the task inputs carry no net-carrying pours or
copper graphics (prepare.py): what a method builds is all its own, and the human reference's pours
and power polygons reach the scorer as added copper, judged like a method's. They are still detected, and make the result invalid:

  route  placement, pad nets, every other board object untouched; routing only on the
         board's copper layers (copper on a new net is kept and counted: it cannot
         connect anything); added zones legal (below)
  joint  as place (added zones and pads' zone connection excepted: never in the placement that
         is judged), then as route, added zones included (joint and joint-fixed tasks)
  place  pad nets and every non-pose property untouched (a label may move, v18, not be hidden, resized,
         put on another layer or taken off the board); locked footprints unmoved; no
         footprints added or removed; no copper added

Added zones (route, joint and joint-fixed tasks, score v10, v17; pcbnew_ops._added_zones). In joint
tasks the placement half ignores them (and pads' zone connection) and judges legality on the
placement alone; the routing half transplants and checks them onto that placement exactly as
in a route task. A route method may add copper
pours. A zone the task input does not have (by uuid; teardrops are routing and stay ignored)
is transplanted with everything it carries (outline, layers, net, priority, clearance, pad
connection and thermal settings, minimum width, island removal) but not its fill: DRC refills
every zone of the rebuilt board (--refill-zones), and the uncapped unconnected count fills
them too, at the start and the end alike, so a pour that joins pads counts as connecting them.
Integrity (`zones`; any violation makes the result invalid and is listed in zone_problems):
  - a copper zone, not a rule area or keepout (those switch DRC checks off locally);
  - only on the board's enabled copper layers;
  - on a net the task has, by name: no new nets and no net-less zones (floating copper connects
    nothing and is not routing);
  - judged by the copper it fills, not by its outline (v17): KiCad clips the fill to the board
    outline less the edge clearance and knocks out every rule area that forbids pours, and DRC checks the refilled copper (copper_edge_clearance,
    items_not_allowed, clearance, width, zones_intersect), so an outline past the edge, across a
    keepout or over another zone at equal priority is legal (the filler breaks priority ties by
    uuid, the same way on every fill, and knocks the winner out of the other net's zone), and so is a
    pour on a board whose Edge.Cuts do not chain into a closed outline (KiCad fills and checks it
    against the outline it infers; v10 to v15 refused every added zone there);
  - a uuid no other zone has (KiCad 10.0.7's filler deadlocks on overlapping zones of different
    nets that tie on priority and uuid).
Added copper graphics (v17; pcbnew_ops._added_graphics): board-level shapes on an enabled copper
layer on a task net are routing, transplanted like tracks; one without a net, or on a new net or
another layer, stays a foreign change.
The zones the task gives (rule areas, keepouts, net-less copper, antenna radiators; prepare.py)
must stay exactly as given (outline, net, layers, settings; not deleted): an edit is a foreign
change (`untouched`). A pad's own zone connection (zone_connect, e.g. solid
on a heat pad) may change; it is transplanted, and every other pad property stays as given.
No cap on count or area: area is bounded by the outline, and an output whose refill makes DRC
exceed HASLAM_DRC_TIMEOUT fails to score like any other. `copy` also lists added zones whose
outline matches a human zone on the same net and a shared layer (IoU >= 0.8); one such zone
makes the output a suspect copy.

Clean pass = valid, fully connected, and no error-level DRC violations (board's own
severities; library-environment checks excluded). `clean_strict` / `legal_strict` also need
no violation of STRICT_CHECKS whatever the board's project says (a second DRC with those
checks promoted to error, run only when the project downgrades one of them; otherwise they
equal clean / legal). Each score also reports how much of the
output matches the human layout exactly (`copy`), a check for leaked reference answers.
"""
import json
import os
import shutil
import threading
from pathlib import Path

from . import tools
from .boardfiles import board_path, install_rules, unconnected_ignored

# 8: unconnected counted by pcbnew where the project ignores the check (_uncapped)
# 9: route placement integrity with the place side's pose tolerance (transplant-routing)
# 10: route and joint tasks may add copper zones and set pads' zone connection (see the docstring)
# 11: clean_strict / legal_strict / errors_strict (fixed-severity profile, STRICT_CHECKS)
# 12: the integrated scorer: 10 and 11 together, and duplicate uuids matched by content on both sides
#     (11 had meant different things on the decide and route-finish lines)
# 13: placement errors (and so legal, legal_strict) count only violations not inside one footprint;
#     a part's own pads, copper, holes and keepout are reported as placement_errors_library (user
#     decision 2026-11-22: placement cannot change them)
# 14: nor violations of locked parts only (with each other, or with the board edge, zones, keepouts):
#     input errors, reported as placement_errors_locked (user decision 2026-11-22)
# 15: a footprint is named by its ref only where one footprint holds that ref: a violation among parts
#     that share one (REF**, logos, copied mounting holes) is judged (13 let them stack for free)
# 16: a method is judged on its own violations (user decision 2026-12-17). A violation the task input already has
#     (its own DRC report: the same type between the same items by uuid, items no allowed change can move apart)
#     is inherited: left out of errors, errors_by_type, placement errors, clean and legal, and reported as
#     errors_inherited / errors_by_type_inherited / placement_errors_inherited. shorting_items between items that
#     carry no net join no two nets and are dropped (netless_shorts). placement_errors_beyond_human: the
#     method's placement-type errors the human layout does not have, item by item (haslamres legal_h)
# 17: added zones are judged by their filled copper (an outline past the board edge or across a no-pour
#     keepout is legal: the fill is clipped and knocked out, DRC checks it; overlapping zones at equal priority
#     are legal: the filler breaks the tie by uuid, which must be unique), and copper graphics on a task net are routing (transplanted). With task spec 12 the human
#     reference's pours and power polygons are added copper, and qualify the board only if they pass
# 18: KiCad reports every track conflict. Require the same reporting mode
#     for inherited errors and the output even for previously prepared tasks.
# 18: two kinds of input errors 16 missed are inherited: a footprint text ("Footprint text of U1": 16 read a part
#     called "text", so it was no rigid violation) and unresolved_variable without any item (tools.ITEMLESS_INPUT_TYPES).
#     A board without an outline stays an error and is reported as blocking: the task input is defective
#     Also in 18: a placement may move and turn the visible Reference and Value labels of the parts it places (not hide, resize
#     or re-layer them, nor take them off the board). A label's place depends on the parts around it, so a finished
#     layout moves them; before, doing so was a foreign change and silkscreen checks judged the library's position.
#     An output that leaves its labels alone scores exactly as in v17
SCORE_VERSION = 18
# KiCad 10's DRC report stops listing unconnected items at 499 and other violations at 199
# per type (drc_engine ERROR_LIMIT / EXTENDED_ERROR_LIMIT).
DRC_UNCONNECTED_CAP = 499
DRC_TYPE_CAPS = (199, 499)

# KiCad 10 DRC type keys that make a placement illegal (as named in its JSON report).
PLACEMENT_ERROR_TYPES = ("courtyards_overlap", "copper_edge_clearance", "clearance", "hole_clearance",
                         "hole_to_hole", "holes_co_located", "items_not_allowed", "malformed_courtyard",
                         "npth_inside_courtyard", "pth_inside_courtyard", "shorting_items")


# Checks scored as errors whatever the board's project says (clean_strict, legal_strict): a
# short, a clearance or hole-clearance breach, copper too close to the edge, overlapping
# courtyards and parts in a rule area make a board that does not work or cannot be built as
# drawn. Of 2,454 qualified boards with project files, 184 downgrade courtyards_overlap, 96
# copper_edge_clearance, 69 hole_clearance, 49 clearance and 7 shorting_items, so `clean` means
# different things on different boards (dev-eval-plan H12). Unconnected items are counted by
# pcbnew where the project ignores them (_uncapped), so both columns count them. Custom
# .kicad_dru rules keep their own severities (a designer's per-object waiver).
STRICT_CHECKS = ("shorting_items", "clearance", "hole_clearance", "copper_edge_clearance", "courtyards_overlap",
                 "items_not_allowed")


def _summarize(report, refs=None, base=None, fixed=None, human=None):
    """tools.summarize_drc of the method's own violations (tools.split_drc against the task input's DRC report
    `base`, under the caller's rule `fixed`; net-less shorts dropped), plus:
      errors_by_type_between  own errors a placement can change (tools.drc_by_scope, given the board's
                              footprint_refs `refs`);
      errors_by_type_within / errors_by_type_locked   errors inside one footprint / of locked parts only, own
                              or inherited (what the part or the input is, reported as before);
      errors_inherited, errors_by_type_inherited, netless_shorts   what was left out (a type the report lists only
                              up to its cap is never inherited: its unlisted violations may be the method's);
      errors_by_type_beyond_human, errors_by_type_between_beyond_human   own errors the human layout's DRC
                              report `human` does not have (None without it).
    Without base every violation but a net-less short is the method's."""
    sp = tools.split_drc(report, base, fixed, unsure=_report_capped(report))
    own = dict(report, violations=sp["own"])
    d = tools.summarize_drc(own)
    sc = tools.drc_by_scope(own, refs=refs)
    every = tools.drc_by_scope(dict(report, violations=sp["own"] + sp["inherited"]), refs=refs)
    inh = tools.errors_by_type(sp["inherited"])
    d.update(errors_by_type_between=sc["between"], errors_by_type_within=every["within"],
             errors_by_type_locked=every["locked"], errors_inherited=sum(inh.values()), errors_by_type_inherited=inh,
             netless_shorts=sum(tools.errors_by_type(sp["netless"]).values()),
             errors_by_type_beyond_human=None, errors_by_type_between_beyond_human=None)
    if human is not None:
        beyond = tools.unmatched_errors(sp["own"], human)
        d.update(errors_by_type_beyond_human=tools.errors_by_type(beyond),
                 errors_by_type_between_beyond_human=tools.drc_by_scope(dict(violations=beyond), refs=refs)["between"])
    return d


def _report_capped(report):
    """Types a DRC report lists only up to its cap (DRC_TYPE_CAPS, any severity): the report may leave some out."""
    n = {}
    for v in report.get("violations", []):
        n[v.get("type")] = n.get(v.get("type"), 0) + 1
    return {t for t, c in n.items() if c in DRC_TYPE_CAPS}


def _placement_types(by):
    return None if by is None else {k: v for k, v in by.items() if k in PLACEMENT_ERROR_TYPES}


def inherited_from(input_board, rigid, human_board=None):
    """What a scored board's violations are compared with (score 16): the task input board it was made from (its DRC
    report: drc.json beside it, written by prepare), whether only rigid violations (tools.rigid_violation) can be
    inherited (tasks that move parts) or every matched one (route tasks: the placement is the input's, checked by
    integrity), and the human layout's board (its drc.json) for placement_errors_beyond_human."""
    return dict(board=Path(input_board), rigid=rigid, human=Path(human_board) if human_board else None)


def _report_beside(board, scoring_dir, tag):
    """The DRC report of a task board: drc.json beside it (prepare writes it with the board), else measured now."""
    p = Path(board).parent / "drc.json"
    if p.exists():
        report = json.loads(p.read_text())
        if report.get("track_check") == tools.TRACK_CHECK:
            return report
    return tools.run_drc(board, Path(scoring_dir) / f"{tag}-drc.json")


def _base_args(base, scoring_dir, refs):
    if base is None:
        return {}
    fixed = (lambda v: tools.rigid_violation(v, refs)) if base["rigid"] else None
    return dict(base=_report_beside(base["board"], scoring_dir, "input"), fixed=fixed,
                human=_report_beside(base["human"], scoring_dir, "human") if base["human"] else None)


def placement_errors(drc):
    """Placement-type errors that make a placement illegal: those a placement can change (score 13: not
    inside one footprint; score 14: nor between locked parts only; score 15: a ref two footprints share
    names neither). A summary without the split (a caller's own summarize_drc) is taken whole, as before."""
    by = drc.get("errors_by_type_between", drc["errors_by_type"])
    return {k: v for k, v in by.items() if k in PLACEMENT_ERROR_TYPES}


def library_errors(drc):
    """Placement-type errors inside one footprint whose ref no other footprint holds (its own pads, copper,
    holes, keepout): reported, not judged (score 13, 15)."""
    return {k: v for k, v in (drc.get("errors_by_type_within") or {}).items() if k in PLACEMENT_ERROR_TYPES}


def locked_errors(drc):
    """Placement-type errors of locked parts only (with each other, the board edge, zones or keepouts):
    input errors, reported, not judged (score 14)."""
    return {k: v for k, v in (drc.get("errors_by_type_locked") or {}).items() if k in PLACEMENT_ERROR_TYPES}


def footprint_refs(stats):
    """Each ref on the board -> one flag per footprint holding it: True where a placement may not move it
    (locked, or carrying Edge.Cuts), from the stats' placement rows. The one record of which refs name one
    footprint (within) and which name fixed footprints only (locked) for tools.drc_by_scope."""
    refs = {}
    for r in (stats or {}).get("placement") or []:
        refs.setdefault(r["ref"], []).append(bool(r.get("anchored") or r.get("locked")))
    return refs


def _strict_profile(board):
    """(project dict, its rule severities, the STRICT_CHECKS the board's project downgrades)."""
    pro = Path(board).with_suffix(".kicad_pro")
    try:
        d = json.loads(pro.read_text(encoding="utf-8", errors="replace")) if pro.exists() else {}
    except ValueError:
        d = {}
    rs = ((d.get("board") or {}).get("design_settings") or {}).get("rule_severities") or {}
    return d, rs, [c for c in STRICT_CHECKS if rs.get(c, "error") != "error"]


def _strict_report(board, sdir):
    """DRC report of a copy of `board` in sdir whose project has every STRICT_CHECKS check at error (the board is not
    re-saved; only the copy's .kicad_pro changes)."""
    d, rs, down = _strict_profile(board)
    sdir = _fresh_dir(sdir)
    sb = board_path(sdir)
    shutil.copy2(board, sb)
    install_rules(Path(board).parent, sdir)
    for c in down:
        rs[c] = "error"
    sb.with_suffix(".kicad_pro").write_text(json.dumps(d, indent=2))
    return tools.run_drc(sb, sdir / "drc.json")


def _strict_input_report(board, scoring_dir):
    """The task input's DRC report under the fixed-severity profile, which a strict DRC's inherited violations are
    matched against (a check the project ignores is not in the input's own report). Cached beside the input as
    drc-strict.json: every output of the task shares it."""
    cache = Path(board).parent / "drc-strict.json"
    if cache.exists():
        report = json.loads(cache.read_text())
        if report.get("track_check") == tools.TRACK_CHECK:
            return report
    rep = _strict_report(board, Path(scoring_dir) / "strict-input")
    tmp = Path(f"{cache}.{os.getpid()}.{threading.get_ident()}")
    try:
        tmp.write_text(json.dumps(rep))
        os.replace(tmp, cache)  # atomic: arms scoring the same board at once
    except OSError:
        pass                    # a read-only task: measured again next time
    return rep


def blocking_errors(report, refs):
    """{type: n} of a task input's error-level violations that keep every method from `clean` (score 16): no placement
    can change them (tools.rigid_violation) and the scorer cannot inherit them, because the board has no outline
    (tools.no_outline: a defective task, to repair or drop), an item has no uuid or their
    type fills the DRC report's cap (the input's and the output's capped lists need not hold the same violations).
    Net-less shorts are no errors."""
    errs = tools.split_drc(report)["own"]
    counts, out = tools.errors_by_type(errs), {}
    for v in errs:
        if v.get("severity") != "error" or not tools.rigid_violation(v, refs):
            continue
        if tools.violation_key(v) is None or counts.get(v["type"]) in DRC_TYPE_CAPS:
            out[v["type"]] = out.get(v["type"], 0) + 1
    return out


def input_drc_record(input_board, scoring_dir):
    """What the scorer judges a task's outputs against, for storing with the task so a later judgment needs no KiCad:
    the input's DRC report, its strict-profile report (None when the project downgrades no STRICT_CHECKS check), its
    footprint refs (footprint_refs) and blocking_errors."""
    refs = footprint_refs(tools.run_ops("stats", input_board))
    rep = _report_beside(input_board, scoring_dir, "input")
    strict = _strict_input_report(input_board, scoring_dir) if _strict_profile(input_board)[2] else None
    return dict(score_version=SCORE_VERSION, refs=refs, report=rep, strict_report=strict,
                blocking=blocking_errors(rep, refs))


def _strict_drc(staged, scoring_dir, drc):
    """DRC summary under the fixed-severity profile: `drc` itself when the staged board's project
    downgrades none of STRICT_CHECKS, else a second DRC of a copy whose project has them all at
    error, judged against the task input under the same profile (score 16)."""
    down = _strict_profile(staged)[2]
    if not down:
        return drc, []
    rep = _strict_report(staged, Path(scoring_dir) / "strict")
    base = drc.get("_base")
    args = {}
    if base is not None:
        args = _base_args(dict(base, human=None), scoring_dir, drc.get("_refs"))
        args["base"] = _strict_input_report(base["board"], scoring_dir)
    return _summarize(rep, drc.get("_refs"), **args), down


def _strict_fields(staged, scoring_dir, drc):
    sdrc, down = _strict_drc(staged, scoring_dir, drc)
    return sdrc, dict(errors_strict=sdrc["errors"], errors_by_type_strict=sdrc["errors_by_type"],
                      strict_promoted=down)


def _fresh_dir(d):
    d = Path(d)
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
    return d


def _rebuild(op, output_board, input_board, rules_dir, scoring_dir, reference_board=None, flags=()):
    """Transplant the allowed changes of output_board into input_board (pcbnew op), install
    the reference rules beside the result. Returns (staged board path, transplant report).

    The output is opened next to the input's project files, never its own: KiCad takes
    board properties (text variables) and other settings from the project, so a board
    opened without them re-saves differently and every output would look changed.
    """
    scoring_dir = _fresh_dir(scoring_dir)
    staged = board_path(scoring_dir)
    method_dir = scoring_dir / "method"
    method_dir.mkdir()
    shutil.copy2(output_board, board_path(method_dir))
    install_rules(Path(input_board).parent, method_dir)
    extra = [reference_board] if reference_board else []
    tr = tools.run_ops(op, board_path(method_dir), input_board, staged, *extra, *flags)
    (scoring_dir / "rebuild.json").write_text(json.dumps(tr, indent=1))  # what was transplanted, what else changed
    if tr.get("loadable"):
        install_rules(rules_dir, scoring_dir)
    return staged, tr


def _uncapped(board, drc_unconnected, cache=None):
    """Unconnected count without DRC's cap: DRC's own count below the cap, else pcbnew's
    connectivity count after a zone fill (identical to DRC's where both are below the cap).
    Also pcbnew's count when the board's project ignores unconnected items, which DRC then does
    not report (3 qualified boards, e.g. gamaphy-freedom-rp2040, read 0 unconnected for every
    output, an empty one included). The start and the output of a task share the reference
    project, so both are counted the same way. Returns (count, was_capped)."""
    capped = drc_unconnected >= DRC_UNCONNECTED_CAP
    if not capped and not unconnected_ignored(board):
        return drc_unconnected, False
    if cache is not None and Path(cache).exists():
        return json.loads(Path(cache).read_text())["unconnected"], capped
    n = tools.run_ops("unconnected", board)["unconnected"]
    if cache is not None:
        tmp = Path(f"{cache}.{os.getpid()}.{threading.get_ident()}")
        tmp.write_text(json.dumps(dict(unconnected=n)))
        os.replace(tmp, cache)  # atomic: arms scoring the same board at once
    return n, capped


def _capped_types(drc):
    """Error types whose count sits exactly at a DRC report cap: their count is a lower bound."""
    return sorted(t for t, n in drc["errors_by_type"].items() if n in DRC_TYPE_CAPS)


def _measure(staged, scoring_dir, base=None):
    """(stats, DRC summary) of a staged board; base (inherited_from): what its violations are compared with."""
    st = tools.run_ops("stats", staged)
    refs = footprint_refs(st)
    drc = _summarize(tools.run_drc(staged, Path(scoring_dir) / "drc.json"), refs, **_base_args(base, scoring_dir, refs))
    drc["_refs"], drc["_base"] = refs, base
    (Path(scoring_dir) / "stats.json").write_text(json.dumps(st, indent=1))  # full KiCad statistics
    return st, drc


def _unloadable(tr, **extra):
    return dict(valid=False, integrity=dict(loadable=False), error=tr.get("error"),
                score_version=SCORE_VERSION, **extra)


def _copy_fields(tr, allow_copy):
    copy = tr.get("copy")
    return dict(copy=copy, suspect_copy=bool(copy and copy.get("suspect")) and not allow_copy)


def score_routing(output_board, input_board, input_stats, start_unconnected, ref_stats,
                  rules_dir, scoring_dir, reference_board=None, allow_copy=False, allow_zones=False, base=None):
    """Score a routed board against its unrouted input and the human reference. allow_zones:
    the method may add copper zones and set pads' zone connection (route tasks). base (inherited_from):
    the task input whose violations are inherited, not the method's."""
    staged, tr = _rebuild("transplant-routing", output_board, input_board, rules_dir, scoring_dir,
                          reference_board, flags=("--zones",) if allow_zones else ())
    if not tr.get("loadable"):
        return _unloadable(tr, clean=False, completion=0.0)
    st, drc = _measure(staged, scoring_dir, base)
    unconnected, out_capped = _uncapped(staged, drc["unconnected"])
    start, start_capped = _uncapped(input_board, start_unconnected,
                                    cache=Path(input_board).parent / "unconnected.json")
    out, foreign = tr["output"], tr["foreign"]
    integrity = dict(
        placement=tr["n_placement_moved"] == 0,
        pad_nets=out["padnet_hash"] == input_stats["padnet_hash"],
        layers=tr["bad_layer"] == 0,
        untouched=foreign["count"] == 0,
    )
    zones = {}
    if allow_zones:
        integrity["zones"] = tr["n_zone_problems"] == 0
        zones = dict(zones_added=tr["zones_added"], zone_problems=tr["zone_problems"],
                     pad_zone_connections=tr["pad_zone_connections"], graphics_added=tr.get("graphics_added", 0))
    valid = all(integrity.values())
    completion = max(0.0, min(1.0, 1.0 - unconnected / max(1, start)))
    ref_wl = ref_stats.get("track_length_mm") or 0
    sdrc, strict = _strict_fields(staged, scoring_dir, drc)
    return dict(
        valid=valid, integrity=integrity, foreign=foreign, **_copy_fields(tr, allow_copy),
        new_net_items=tr["new_net_items"], **zones,
        clean=valid and unconnected == 0 and drc["errors"] == 0,
        clean_strict=valid and unconnected == 0 and drc["errors"] == 0 and sdrc["errors"] == 0, **strict,
        completion=round(completion, 4) if valid else 0.0,
        start_unconnected=start, unconnected=unconnected,
        drc_unconnected=drc["unconnected"], start_unconnected_drc=start_unconnected,
        unconnected_capped=out_capped or start_capped, drc_capped=_capped_types(drc),
        errors=drc["errors"], warnings=drc["warnings"],
        errors_by_type=drc["errors_by_type"],
        errors_inherited=drc["errors_inherited"], errors_by_type_inherited=drc["errors_by_type_inherited"],
        netless_shorts=drc["netless_shorts"],
        placement_errors_beyond_human=_placement_types(drc["errors_by_type_beyond_human"]),
        track_length_mm=st["track_length_mm"], vias=st["vias"],
        wl_ratio=round(st["track_length_mm"] / ref_wl, 4) if ref_wl else None,
        via_delta=st["vias"] - ref_stats.get("vias", 0),
        score_version=SCORE_VERSION,
    )


def score_route_task(task_dir, output_board, scoring_dir, record, allow_copy=False):
    task_dir = Path(task_dir)
    t = record["tasks"]["route"]
    inp, ref = board_path(task_dir / "route" / "input"), board_path(task_dir / "reference")
    return score_routing(output_board, inp, t["input_stats"],
                         t["input_drc"]["unconnected"], record["reference"]["stats"],
                         task_dir / "reference", scoring_dir,
                         reference_board=ref, allow_copy=allow_copy,
                         allow_zones=True, base=inherited_from(inp, rigid=False, human_board=ref))


def score_place_task(task_dir, placed_board, scoring_dir, record, allow_copy=False, kind="place"):
    """Score placement legality and quality (before routing). Also returns the stats of the
    rebuilt board (None if the output could not be loaded), which a routing probe starts from;
    the rebuilt board itself is board.kicad_pcb in scoring_dir. kind: the place task
    (place or place-fixed) whose input and record the output is judged against."""
    task_dir = Path(task_dir)
    inp, ref = board_path(task_dir / kind / "input"), board_path(task_dir / "reference")
    staged, tr = _rebuild("transplant-placement", placed_board, inp, task_dir / "reference", scoring_dir, ref)
    if not tr.get("loadable"):
        return _unloadable(tr, legal=False), None
    st, drc = _measure(staged, scoring_dir, inherited_from(inp, rigid=True, human_board=ref))
    tin = record["tasks"][kind]["input_stats"]
    foreign = tr["foreign"]
    integrity = dict(
        pad_nets=tr["output"]["padnet_hash"] == tin["padnet_hash"],
        locked=tr["n_locked_moved"] == 0,
        footprints=tr["n_missing"] == 0 and tr["n_extra"] == 0,
        no_copper=tr["routing_added"] == 0,
        untouched=foreign["count"] == 0,
    )
    valid = all(integrity.values())
    outside = outside_count(st["placement"], record["reference"].get("pads_outside", {}))
    place_errors = placement_errors(drc)
    sdrc, strict = _strict_fields(staged, scoring_dir, drc)
    place_errors_strict = placement_errors(sdrc)
    ref = record["reference"]["stats"]
    score = dict(
        valid=valid, integrity=integrity, foreign=foreign, **_copy_fields(tr, allow_copy),
        locked_moved=tr["locked_moved"], legal=valid and outside == 0 and not place_errors,
        legal_strict=valid and outside == 0 and not place_errors and not place_errors_strict,
        placement_errors_strict=place_errors_strict, strict_promoted=strict["strict_promoted"],
        outside=outside, placement_errors=place_errors, placement_errors_library=library_errors(drc),
        placement_errors_locked=locked_errors(drc), placement_errors_inherited=_placement_types(drc["errors_by_type_inherited"]),
        placement_errors_beyond_human=_placement_types(drc["errors_by_type_between_beyond_human"]),
        netless_shorts=drc["netless_shorts"],
        hpwl_mm=st["hpwl_mm"],
        hpwl_ratio=round(st["hpwl_mm"] / ref["hpwl_mm"], 4) if ref["hpwl_mm"] else None,
        unconnected=_uncapped(staged, drc["unconnected"])[0], drc_unconnected=drc["unconnected"],
        drc_capped=_capped_types(drc), score_version=SCORE_VERSION,
    )
    return score, st


def score_joint_task(task_dir, output_board, scoring_dir, record, allow_copy=False, input_kind="place"):
    """Place and route together, from the input of the place task input_kind (place for joint,
    place-fixed for joint-fixed). The output's footprint poses
    are transplanted into the place input (placement integrity and legality, judged on the
    placement alone), then its tracks and vias into that placement (route integrity and
    route metrics). Valid only if both are; clean = valid, legal, fully routed, no errors."""
    task_dir, scoring_dir = Path(task_dir), Path(scoring_dir)
    ref_board = board_path(task_dir / "reference")
    placed_dir = scoring_dir / "placement"
    inp = board_path(task_dir / input_kind / "input")
    base = inherited_from(inp, rigid=True, human_board=ref_board)   # parts move: only rigid violations are inherited
    staged_p, tp = _rebuild("transplant-placement", output_board, inp,
                            task_dir / "reference", placed_dir, ref_board, flags=("--zones",))
    if not tp.get("loadable"):
        return _unloadable(tp, clean=False, legal=False, completion=0.0)
    pst, pdrc = _measure(staged_p, placed_dir, base)
    start, _ = _uncapped(staged_p, pdrc["unconnected"], cache=placed_dir / "unconnected.json")
    tin = record["tasks"][input_kind]["input_stats"]
    place_integrity = dict(
        pad_nets=tp["output"]["padnet_hash"] == tin["padnet_hash"],
        locked=tp["n_locked_moved"] == 0,
        footprints=tp["n_missing"] == 0 and tp["n_extra"] == 0,
        untouched=tp["foreign"]["count"] == 0,
    )
    s = score_routing(output_board, staged_p, pst, start, record["reference"]["stats"], task_dir / "reference",
                      scoring_dir / "routing", reference_board=ref_board, allow_copy=allow_copy, allow_zones=True,
                      base=base)
    if not s.get("valid") and s.get("integrity", {}).get("loadable") is False:
        return s
    outside = outside_count(pst["placement"], record["reference"].get("pads_outside", {}))
    place_errors = placement_errors(pdrc)
    psdrc, _ = _strict_drc(staged_p, placed_dir, pdrc)
    place_errors_strict = placement_errors(psdrc)
    valid = all(place_integrity.values()) and s["valid"]
    legal = valid and outside == 0 and not place_errors
    legal_strict = legal and not place_errors_strict
    ref = record["reference"]["stats"]
    s.update(
        integrity={**{f"place_{k}": v for k, v in place_integrity.items()},
                   **{f"route_{k}": v for k, v in s["integrity"].items()}},
        place_foreign=tp["foreign"], place_copy=tp.get("copy"),
        suspect_copy=s["suspect_copy"] or (bool((tp.get("copy") or {}).get("suspect")) and not allow_copy),
        locked_moved=tp["locked_moved"], valid=valid, legal=legal, outside=outside,
        placement_errors=place_errors, placement_errors_library=library_errors(pdrc),
        placement_errors_locked=locked_errors(pdrc), hpwl_mm=pst["hpwl_mm"],
        placement_errors_inherited=_placement_types(pdrc["errors_by_type_inherited"]),
        placement_errors_beyond_human=_placement_types(pdrc["errors_by_type_between_beyond_human"]),
        place_netless_shorts=pdrc["netless_shorts"],
        hpwl_ratio=round(pst["hpwl_mm"] / ref["hpwl_mm"], 4) if ref["hpwl_mm"] else None,
        clean=legal and s["unconnected"] == 0 and s["errors"] == 0,
        legal_strict=legal_strict, placement_errors_strict=place_errors_strict,
        clean_strict=legal_strict and s.get("clean_strict", False),
        completion=s["completion"] if valid else 0.0,
    )
    return s


def outside_count(placement, allowed):
    """Footprints with more pad centres outside the board outline than the same footprint
    has in the human placement (edge connectors may overhang as far as the designer's do)."""
    return sum(1 for r in placement if (r.get("pads_outside") or 0) > allowed.get(r["uuid"], 0))


def potential(s):
    """Ranking key for best-of-k (higher is better): clean, then completion, errors, length."""
    if not s or not s.get("valid"):
        return (-1, 0, 0, 0)
    return (1 if s.get("clean") else 0, s.get("completion", 0), -s.get("errors", 0),
            -(s.get("track_length_mm") or 0))


def place_potential(s, probe):
    """Best-of-k for placement: legal, then probe routing potential, then shorter HPWL."""
    if not s or not s.get("valid"):
        return (-1,)
    return (1 if s.get("legal") else 0, *potential(probe), -(s.get("hpwl_mm") or 0))
