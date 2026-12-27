# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Turn fetched boards into benchmark tasks.

Recipe (after PCBWorld): convert to the installed KiCad version, keep each board's own
rules, qualify boards whose human layout is fully connected and free of error-level
DRC violations, keep the human copper as the reference, split by pad count. A board also
qualifies only if its human layout passes the benchmark's own scoring as if it were a
method's output (the round trip), so every qualified task is solvable under the rules
methods are held to.

A task gives what is truly given and nothing the method should build (task spec 12): the
board outline, keepouts and rule areas, the design rules, the anchored parts (locked, or
carrying Edge.Cuts; in place-fixed and joint-fixed also the mechanical interface), antenna
radiator copper (tuned geometry; kicad_scripts/antenna_rules.py), and copper without a net
(logos, copper text). Tracks, vias, teardrops, and the copper pours and copper graphics on a
net are stripped from every task input (pcbnew_ops._given_copper): the method makes its own
planes, and the scorer charges it for everything it builds.

The design rules are the design's own (task spec 13, correct_rules): a board imported from Eagle or Altium has the
rules its source file states, not the KiCad defaults the import leaves it with, and a board with recorded changes
(design-rules.json, task data) has those. task.json lists every change with its basis: "source" (the source states it)
or "human_copper" (no file of the design states the rule; its human copper keeps the value). `--rules original`
prepares the task under the rules as imported.

Task kinds (the inputs prepare builds; joint kinds run on a place input):
  joint-fixed  the headline task: from the circuit, the outline and the fixed mechanical
         interface, place and route (the place-fixed input)
  route  diagnostic for a router alone: placement kept, all copper above removed (locked
         copper optionally kept)
  place  diagnostic for a placer alone: copper removed and unlocked footprints moved to a
         staging area off-board; locked footprints stay where the designer put them, and so does
         artwork (silkscreen-only footprints), which a method may move
  place-fixed  like place, but the board's mechanical interface (connectors, mounting holes,
         user controls; kicad_scripts/mech_rules.py) also stays at the human pose, locked
"""
import hashlib
import json
import shutil
from pathlib import Path

from . import design_rules, score, tools
from .boardfiles import STEM, board_path, copper_layers, install_rules, unconnected_ignored
from .kicad_scripts import layer_plan

TASK_KINDS = ("route", "place", "place-fixed")
# 2: place tasks keep locked footprints in place (1 moved them off-board, so boards with
#    locked parts could not be placed legally and the human placement scored invalid)
# 3: teardrops are stripped with the routing (left behind they were stray copper and marked
#    the human pad positions in place tasks); footprints sharing a uuid get unique ones; the
#    record lists the pads each footprint has outside the outline in the human placement
# 4: qualification also requires the round trip (the human layout scored like a method's
#    output); it drops boards whose routing relies on what tasks strip, e.g. teardrops that
#    carry a connection or DRC rules keyed to the human copper's groups
# 5: footprints carrying Edge.Cuts graphics stay in place in place tasks and may not be moved,
#    like locked ones (staged off-board they broke the board outline)
# 6: zones sharing a uuid get unique ones: KiCad 10.0.7's zone filler deadlocks when two
#    zones on different nets share a layer, overlap, and tie on priority and uuid (KiCad 4
#    boards store `(tstamp 0)`), so such boards never got through prepare. Otherwise the uuid
#    only orders overlapping same-net zones, whose copper is the same either way, so tasks
#    of earlier specs stay valid
# 7: place-fixed tasks (and joint-fixed from their input); route and place tasks unchanged
# 8: place-fixed classifier rules 4 (the user's judgement calls); other kinds unchanged
# 9: place-fixed classifier rules 5: castellated edge pads and 4UCONN connectors are connectors
#    (14 parts on 4 of the 213 merit boards changed class); other kinds unchanged
# 10: KiCad's uuid generator is seeded from the sha256 of each file prepare loads, so the uuids
#    KiCad invents for objects a file stores none for (KiCad 5/6 boards, missing or partial
#    tstamps, pads before KiCad 9), and the save order that follows them, are the same every
#    time: the same source bytes give byte-identical task files. Before, each preparation of
#    such a board drew random uuids, and an output stored from one preparation, re-scored
#    against another, showed unchanged objects as removed and added (invalid). Boards that
#    store every uuid give the same files as under spec 9, except that the teardrop zones
#    (saved without uuid) of a place-fixed reference now keep one order; tasks of earlier
#    specs stay valid on their own, but outputs are scored only against the task they were
#    made from
# 11: tasks are limited to the copper layers the board uses (kicad_scripts/layer_plan.py): a board
#    whose human copper is complete (or an Eagle import's 16-layer default) loses the inner layers
#    it never used, and layers still inside the even stack are forbidden by a rule area. Boards
#    that keep their layers give the same files as under spec 10 (haslamres aliases their runs); a
#    prepared task of an earlier spec may be of a changed board, so all must be prepared again
# 12: every task starts from the circuit and the outline: the copper pours and copper graphics on a net are
#    stripped from every task input with the routing (before, every zone stayed and methods could only add more,
#    so each task kept the human plane layout). Kept as given: rule areas and keepouts, copper without a net or
#    on a net no pad carries (it connects nothing), footprint copper, and antenna radiator copper
#    (kicad_scripts/antenna_rules.py; never on a ground or supply rail). The human reference keeps
#    its pours and qualifies only if they pass as added copper (score v17: added zones judged by their filled
#    copper, net copper graphics transplanted as routing). Boards with no net-carrying pour or graphic give the
#    same task files as under spec 11 (haslamres aliases their runs)
# 13: the input's pads carry the schematic's pin types and names. Half of the corpus are imports whose pads have neither,
#    and the pin facts recovered from their schematics (pintypes.json beside the board file) went to the physics
#    evaluator only, so it scored modules a method could not see in its input (a buck whose switch pin is known by name
#    alone). They are written on the task's board, on the pads that carry neither, before anything is stripped. A board
#    without such a file, or whose pads are annotated, gives the same files as under spec 12 (haslamres aliases its runs).
#    And the design rules are the design's own (correct_rules): the finer rules an Eagle or Altium source states, which
#    the import drops, and recorded changes (design-rules.json beside the board). Before, such a board was judged by
#    KiCad's defaults, which its human copper breaks in hundreds of places. Boards without either keep their files
# 14: artwork stays where the designer drew it in place and place-fixed tasks, unlocked: footprints that are only
#    silkscreen (pcbnew_ops._is_artwork). Before, they were staged with the parts, which loses the only thing that says
#    where they belong (nothing in the circuit does), while the same drawing made of board-level silkscreen was given in
#    place. The parts are staged as before, but close up where artwork was. Boards without such a footprint, and every
#    route task, give the same files as under spec 13 (haslamres aliases their runs)
TASK_SPEC = 14
# Oldest spec each task kind is still valid under.
MIN_TASK_SPEC = {"route": 13, "place": 14, "joint": 14, "place-fixed": 14, "joint-fixed": 14}
# The headline task kind (reports and summaries lead with it); route and place are diagnostics of the router
# and the placer alone.
HEADLINE_KIND = "joint-fixed"
# The task input each kind starts from (joint = place and route, from the place task's input).
INPUT_KIND = {"route": "route", "place": "place", "joint": "place",
              "place-fixed": "place-fixed", "joint-fixed": "place-fixed"}
# Place-like task inputs: footprints staged off-board, `movable` recorded.
PLACE_INPUTS = ("place", "place-fixed")
# Task inputs whose round trip does not decide qualification: a board that fails it keeps its
# route and place tasks, and runs skip only its tasks of this kind.
OPTIONAL_INPUTS = ("place-fixed",)


def split_of(pads):
    if pads <= 31:
        return "A"
    if pads <= 100:
        return "B"
    return "C"


POSE_KEYS = ("uuid", "x", "y", "rot", "back")


def pose(row):
    return {k: row[k] for k in POSE_KEYS}


def _strip_stats(st):
    out = {k: v for k, v in st.items() if k not in ("placement", "path", "ok")}
    out["locked_placement"] = [pose(r) for r in st["placement"] if r["locked"]]
    return out


def _fixed_mech(ref, pf, overrides):
    """Classify the reference's footprints, apply the board's overrides, and build
    pf/reference: the human layout with the fixed parts locked (the place-fixed input and the
    human references for place-fixed and joint-fixed are made from it)."""
    from .kicad_scripts.mech_rules import apply_overrides

    cls = tools.run_ops("classify-mech", board_path(ref))
    rows = cls["footprints"]
    applied = apply_overrides(rows, overrides)
    fixed = [dict(uuid=r["uuid"], ref=r["ref"], fpid=r["fpid"], value=r["value"], cls=r["class"],
                  evidence=r["evidence"], anchored=r["anchored"]) for r in rows if r["fixed"]]
    href = pf / "reference"
    href.mkdir(parents=True)
    install_rules(ref, href)
    uuids = pf / "fixed-uuids.json"
    uuids.write_text(json.dumps([r["uuid"] for r in fixed]))
    tools.run_ops("lock-footprints", board_path(ref), board_path(href), uuids)
    uuids.unlink()
    human = pf / "human-placement"
    human.mkdir()
    install_rules(ref, human)
    tools.run_ops("strip-routing", board_path(href), board_path(human))
    counts = {}
    for r in fixed:
        counts[r["cls"]] = counts.get(r["cls"], 0) + 1
    return href, dict(rules_version=cls["rules_version"], overrides=applied, counts=counts,
                      fixed_mech=[{k if k != "cls" else "class": v for k, v in r.items()} for r in fixed])


def _drc(board, out_json):
    """summarize_drc of the board, its unconnected count from pcbnew where the project ignores
    that check (DRC then reports none: a human layout would qualify, and a task start read 0,
    without any check of connectivity; score._uncapped counts outputs the same way)."""
    report = tools.run_drc(board, out_json)
    # Preserve the reporting mode for later inherited-violation comparisons.
    Path(out_json).write_text(json.dumps(report))
    drc = tools.summarize_drc(report)
    if unconnected_ignored(board):
        drc.update(unconnected=score._uncapped(board, drc["unconnected"])[0], unconnected_by="pcbnew")
    return drc


def restrict_layers(ref, drc=None):
    """Limit the board in `ref` to the copper layers it uses (layer_plan.py), in place. drc: the
    board's _drc result, if already run. Returns the plan applied, or None (board untouched)."""
    board = board_path(ref)
    use = tools.run_ops("layer-use", board)
    dru = ref / f"{STEM}.kicad_dru"
    dru_text = dru.read_text(errors="replace") if dru.exists() else None
    unconnected = None
    if layer_plan.needs_completeness(use):
        unconnected = (drc or _drc(board, ref / "drc.json"))["unconnected"]
    plan = layer_plan.plan(use, dru_text, unconnected)
    if plan:
        spec = ref / "layer-plan.json"
        spec.write_text(json.dumps(plan))
        tools.run_ops("restrict-layers", board, board, spec)
        spec.unlink()
    return plan


RULES = ("design", "original")


def correct_rules(ref, fetched):
    """Give the project in `ref` the design's own rules, in place: the recorded changes of the board (fetched
    `design_rules`: a change set, haslam.feasibility.overrides, each change with its `basis`), else the finer rules its
    imported source states (fetched `source_pcb`; design_rules.source_changes). Returns the record for task.json
    (origin, changes with their edits [key, before, after], the source's stricter rules, which are not applied), or
    None: rules untouched, nothing to say."""
    if fetched.get("rules") == "original":
        return None
    p = ref / f"{STEM}.kicad_pro"
    stricter = {}
    if fetched.get("design_rules"):
        path = Path(fetched["design_rules"])
        spec = json.loads(path.read_text())
        if spec.get("rules") == "original":   # haslamres link_board_files: the original task was asked for
            return None
        changes = spec["changes"]
        rec = dict(origin="recorded", sha256=hashlib.sha256(path.read_bytes()).hexdigest(), note=spec.get("note"))
    else:
        src = design_rules.read_source(fetched["source_pcb"]) if fetched.get("source_pcb") else None
        if src is None:
            return None
        changes, stricter = design_rules.source_changes(src, json.loads(p.read_text()), copper_layers(board_path(ref)))
        rec = dict(origin="source", source=src["file"], format=src["format"])
    pro, done = json.loads(p.read_text()), []
    for ch in changes:
        dru = []
        edits = design_rules.change(pro, dru, ch)
        if dru:
            raise ValueError("a recorded design rule is a project value, not a custom rule (dru)")
        done.append(dict(ch, edits=edits or []))
    if any(c["edits"] for c in done):
        p.write_text(json.dumps(pro, indent=2) + "\n")
    return dict(rec, changes=done, stricter=stricter) if done or stricter else None


def prepare_board(entry, fetched, tasks_dir, kinds=TASK_KINDS, keep_locked=False, force=False,
                  fixed_overrides=None):
    """Create tasks_dir/<id>/{reference,route,place,place-fixed}/ and task.json. Returns the task
    record. fixed_overrides: {"fix": [refs], "free": [refs]} for this board's place-fixed task."""
    tdir = Path(tasks_dir) / entry["id"]
    task_json = tdir / "task.json"
    if task_json.exists() and not force:
        old = json.loads(task_json.read_text())
        if old.get("rules", "design") == fetched.get("rules", "design") or old.get("task_spec", 1) < TASK_SPEC:
            return old
    if tdir.exists():
        shutil.rmtree(tdir)
    ref = tdir / "reference"
    ref.mkdir(parents=True)
    for key, ext in (("kicad_pro", ".kicad_pro"), ("kicad_dru", ".kicad_dru")):
        if fetched.get(key):
            shutil.copy2(fetched[key], ref / f"{STEM}{ext}")
    # Converting writes the current KiCad format; rules stay in the project files.
    conv = tools.run_ops("convert", fetched["kicad_pcb"], board_path(ref))
    pins = tools.run_ops("set-pins", board_path(ref), board_path(ref), fetched["pintypes"]) if fetched.get("pintypes") else None
    ref_stats = tools.run_ops("stats", board_path(ref))
    ref_drc = _drc(board_path(ref), ref / "drc.json")
    layers = restrict_layers(ref, ref_drc)
    rules = correct_rules(ref, fetched)
    changed = bool(rules) and any(c["edits"] for c in rules["changes"])
    if changed:
        rules["original_drc"] = {k: ref_drc[k] for k in ("unconnected", "errors")}   # the human layout before
    if layers or changed:  # the task's board is the restricted one, judged by the design's rules
        ref_stats = tools.run_ops("stats", board_path(ref))
        ref_drc = _drc(board_path(ref), ref / "drc.json")
    human_clean = ref_drc["unconnected"] == 0 and ref_drc["errors"] == 0
    record = dict(
        id=entry["id"], license=entry.get("license"), license_tier=entry.get("license_tier"),
        repo=entry["repo"], commit=entry.get("commit"), pcb_path=entry["pcb_path"],
        pcb_sha256=fetched.get("pcb_sha256"), tags=entry.get("tags") or [],
        split=split_of(ref_stats["pads"]), qualified=human_clean, human_clean=human_clean, task_spec=TASK_SPEC,
        footprint_uuids_reassigned=conv.get("footprint_uuids_reassigned", 0),
        zone_uuids_reassigned=conv.get("zone_uuids_reassigned", 0),
        has_project_rules=(ref / f"{STEM}.kicad_pro").exists(),
        reference=dict(stats=_strip_stats(ref_stats), drc=ref_drc,
                       pads_outside={r["uuid"]: r["pads_outside"] for r in ref_stats["placement"]
                                     if r.get("pads_outside")}),
        tasks={},
    )
    if pins:
        record["schematic_pins"] = dict({k: pins[k] for k in ("pads", "unmatched")}, sha256=fetched.get("pintypes_sha256"))
    if rules:
        record["design_rules"] = rules
    if fetched.get("rules", "design") != "design":
        record["rules"] = fetched["rules"]
    if layers:
        record["layer_restriction"] = layers
    for kind in kinds:
        kdir = tdir / kind / "input"
        kdir.mkdir(parents=True)
        install_rules(ref, kdir)
        mech = None
        if kind == "route":
            res = tools.run_ops("strip-routing", board_path(ref), board_path(kdir),
                                *(["--keep-locked"] if keep_locked else []))
        elif kind == "place-fixed":
            href, mech = _fixed_mech(ref, tdir / kind, fixed_overrides)
            res = tools.run_ops("strip-placement", board_path(href), board_path(kdir))
            moved = res.get("moved")
        else:
            res = tools.run_ops("strip-placement", board_path(ref), board_path(kdir))
            moved = res.get("moved")
        if res.get("given_copper") is not None:  # the same reference copper for every kind (keep_locked aside)
            record.setdefault("given_copper", {})[kind] = res["given_copper"]
        st = tools.run_ops("stats", board_path(kdir))
        drc = _drc(board_path(kdir), kdir / "drc.json")
        record["tasks"][kind] = dict(input_stats=_strip_stats(st), input_drc=drc,
                                     keep_locked=keep_locked if kind == "route" else "footprints")
        if kind in PLACE_INPUTS:  # footprints a placer may move (all others are anchored)
            record["tasks"][kind]["movable"] = moved
            if res.get("artwork"):  # silkscreen-only footprints left in place, movable too
                record["tasks"][kind]["artwork"] = res["artwork"]
        if mech:
            record["tasks"][kind].update(mech)
    if human_clean:
        record["roundtrip"] = _roundtrip(tdir, record)
        record["qualified"] = all(v["ok"] for k, v in record["roundtrip"].items() if k not in OPTIONAL_INPUTS)
    task_json.write_text(json.dumps(record, indent=1))
    return record


def _verdict(s, ok):
    return dict(ok=bool(s.get("valid") and ok),
                integrity=[k for k, v in (s.get("integrity") or {}).items() if not v],
                foreign=(s.get("foreign") or {}).get("by_kind"), errors_by_type=s.get("errors_by_type"),
                unconnected=s.get("unconnected"), outside=s.get("outside"),
                placement_errors=s.get("placement_errors"))


def _roundtrip(tdir, record):
    """Score the human layout of each task kind as if a method had produced it."""
    rt = tdir / "roundtrip"
    out = {}
    try:
        if "route" in record["tasks"]:
            s = score.score_route_task(tdir, board_path(tdir / "reference"), rt / "route", record,
                                       allow_copy=True)
            out["route"] = _verdict(s, s.get("clean"))
        if "place" in record["tasks"]:
            human = rt / "human-placement"
            human.mkdir(parents=True, exist_ok=True)
            tools.run_ops("strip-routing", board_path(tdir / "reference"), board_path(human))
            s, _ = score.score_place_task(tdir, board_path(human), rt / "place", record, allow_copy=True)
            out["place"] = _verdict(s, s.get("legal"))
        if "place-fixed" in record["tasks"]:
            s, _ = score.score_place_task(tdir, board_path(tdir / "place-fixed" / "human-placement"),
                                          rt / "place-fixed", record, allow_copy=True, kind="place-fixed")
            out["place-fixed"] = _verdict(s, s.get("legal"))
    finally:
        shutil.rmtree(rt, ignore_errors=True)
    return out


def load_tasks(tasks_dir, only=None, qualified_only=True, splits=None):
    recs = []
    for tj in sorted(Path(tasks_dir).glob("*/task.json")):
        r = json.loads(tj.read_text())
        if only and r["id"] not in only:
            continue
        if qualified_only and not r["qualified"]:
            continue
        if splits and r["split"] not in splits:
            continue
        recs.append(r)
    return recs
