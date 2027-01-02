# SPDX-License-Identifier: GPL-3.0-or-later
"""Compact blank-layout interchange. No pose hints for movable parts."""
from .anchors import mounting, require_mount_positions
from collections import Counter


def _mm(pt):
    return [round(v, 6) for v in pt]


def _bounds(g):
    return _mm(g.bounds) if g is not None and not g.is_empty else None


def _pad(p, f, copper):
    from haslam.board.transform import pad_xy, place_geom
    from haslam.place.legalize import hole_shape, pad_shape
    layers = [layer for layer in p.layers if layer in copper]
    shapes = [place_geom(pad_shape(p, layer), 0, 0, 0, f.side) for layer in layers]
    hole = hole_shape(p)
    drill = _bounds(place_geom(hole, 0, 0, 0, f.side)) if hole is not None else None
    boxes = [_bounds(g) for g in shapes]
    box = boxes[0] if boxes and all(b == boxes[0] for b in boxes) else boxes or None
    return [p.number, p.net, _mm(pad_xy(f, p, 0, 0, 0)), layers, box, drill]


def _rings(area, owners, labels):
    from haslam.board.transform import rotate
    f = owners[area.footprint] if area.footprint else None

    def point(x, y):
        # Unlike library-frame geometry these coordinates already reflect side.
        return _mm(rotate(x-f.x, y-f.y, -f.rot) if f else (x, y))

    return dict(owner=labels[f.uuid] if f else None, layers=area.layers,
                rings=[[point(*p) for p in r.coords]
                       for r in (area.outline.exterior, *area.outline.interiors)])


def brief(snapshot, fixed=()):
    """Give an editor only the geometry and connectivity needed to sketch poses.

    Boxes and rule minima are planning aids. The native CAD checks remain necessary.
    No UUIDs, file paths, metadata, decorative drawings, fills or existing movable poses.
    """
    from .placement import _extent
    from .probe import _clearance
    b = snapshot.board
    require_mount_positions(b.footprints)
    refs = Counter(f.ref for f in b.footprints)
    if isinstance(fixed, str) or set(fixed) - set(refs):
        raise ValueError("fixed must list known references")
    if any(f.pads and (not f.ref or refs[f.ref]!=1) for f in b.footprints):
        raise ValueError("assign unique references before sketching")
    owners = {f.uuid: f for f in b.footprints}
    if len(owners)!=len(b.footprints):
        raise ValueError("ambiguous footprint identity")
    from .intent import obstacle_labels
    labels = {f.uuid:name for name,f in obstacle_labels(b)}
    parts = {}
    for f in sorted(b.footprints, key=lambda x: x.ref):
        anchor = mounting(f) or f.locked or f.ref in fixed or not f.pads or bool(f.edge_cuts)
        if anchor and "haslam_pose_unknown" in f.attrs:
            raise ValueError("fixed part has no pose: " + f.ref)
        parts[labels[f.uuid]] = dict(
            value=f.value, side=f.side,
            fixed=_mm((f.x, f.y, f.rot)) if anchor else None,
            bounds={face: _bounds(g) for face, g in _extent(f, 0, holes=True).items()},
            courtyard=bool(f.courtyard),
            pads=[_pad(p, f, snapshot.z) for p in f.pads])
    r = b.rules
    kinds = ("tracks", "vias", "pads", "footprints", "copperpour")
    from . import fixed_copper
    return dict(
        **({"fixed_copper":fixed_copper.inventory(snapshot.saved.artwork)} if snapshot.saved.artwork else {}),
        frame="All dimensions mm, +Y down, positive degrees turn rightward vector up. "
              "Local offsets and boxes at 0 degrees include side mirroring. "
              "fixed=[x,y,angle] or null. Boxes=[xmin,ymin,xmax,ymax]. "
              "Pads=[number,net,local anchor,layers,copper box or boxes by layer,hole box]. "
              "Area rings=outer then holes, local if owner. Bounds and minima are approximate. "
              "Check access, board rules and actual copper in CAD.",
        outline=[[_mm(p) for p in g.exterior.coords] for g in b.outline],
        slots=[[_mm(p) for p in r.coords] for g in b.outline for r in g.interiors],
        keepouts=[dict(**_rings(k, owners, labels), forbid=[a for a in kinds if getattr(k, a)])
                  for k in b.keepouts],
        zones=[dict(**_rings(z, owners, labels), net=z.net, connect=z.connect) for z in b.zones],
        existing_routes=dict(tracks=len(b.tracks), vias=len(b.vias)),
        copper_mm=snapshot.thickness,
        minima=dict(track=r.track_min, edge=r.edge_clearance, drill_gap=r.hole_to_hole,
                    hole_copper=r.hole_clearance, annulus=r.annular_min,
                    via=[r.via_min, r.via_drill_min], gap=r.clearance,
                    net_gaps={n: _clearance(b, n) for n in sorted(b.nets)
                              if n and _clearance(b, n) > r.clearance},
                    custom_rules=bool(r.custom or r.dru_rejected)),
        parts=parts)


def planning(snapshot, spec, *, solve, loads, checks, intent=None):
    """Bind sketch inputs separately from the post-route electrical report."""
    from . import __version__
    from .checks import compact_nets, protected
    from .summary import digest
    if not all(isinstance(v, dict) for v in (spec, loads, checks)):
        raise ValueError("pass objects for the layout request, loads and checks")
    fixed = spec.get("fixed", [])
    if not isinstance(fixed, list) or not all(isinstance(f, str) for f in fixed):
        raise ValueError("fixed must list references")
    geometry = brief(snapshot, fixed)
    compact = list(compact_nets(checks))
    sensitive = list(protected(checks))
    result = dict(schema="haslam.review.layout/1" if solve else "haslam.review.sketch/1",
                  solver_version=__version__, board_sha256=snapshot.saved.board_sha256,
                  fill_inputs_sha256=digest(snapshot.saved.inputs),
                  request_sha256=digest(dict(spec=spec, loads=loads, checks=checks, intent=intent)),
                  warnings=list(snapshot.warnings))
    if any(geometry["existing_routes"].values()) or snapshot.board.copper:
        raise ValueError("use --sketch or --layout before routing, with no track, via or copper drawing")
    if intent is not None:
        from .intent import inspect
        if not isinstance(intent, dict):
            raise ValueError("intent must be an object")
        result["circuit"] = inspect(snapshot, intent, loads=loads or None)["circuit"]
    else:
        from .dc_paths import survey
        result["circuit"] = survey(snapshot.board)
    if "heat" in checks:
        from .heat import preliminary
        result["balance_limit"] = preliminary(snapshot,checks["heat"])
    if not solve:
        if set(spec)-{"fixed", "fixed_overlaps", "drive", "service"}:
            raise ValueError("--sketch accepts fixed, fixed_overlaps, service and drive, use --layout for a placement")
        from .intent import fixed_geometry, with_fixed_objects
        held = {f.ref:f for f in snapshot.board.footprints if f.pads and geometry["parts"][f.ref]["fixed"] is not None}
        assembly = fixed_geometry(with_fixed_objects(snapshot.board, held), spec.get("fixed_overlaps", ()))
        if "service" in spec:
            from .layout_service import Service
            from .layout_search import _directions
            _,_,drive,_ = _directions(snapshot.board,loads,spec,checks)
            result["service"] = Service(snapshot.board,spec["service"],held,drive,checks).catalog()
            # Include only named board probes, never file names, coordinates or user notes.
            result["observations"] = dict(
                sense={k:{n:row[n] for n in ("net","positive","negative") if n in row}
                       for k,row in checks.get("sense",{}).items()},
                loops={k:{n:row[n] for n in ("drive","receiver","current_A","di_dt_A_per_s") if n in row}
                       for k,row in checks.get("loops",{}).items()},
                part_W=checks.get("heat",{}).get("part_W",{}))
        if assembly:
            geometry["fixed_geometry"] = assembly
        result.update(geometry=geometry, drive=spec.get("drive", []), loads_A=loads,
                      compact_nets=sorted(compact), preserve_nets=sorted(sensitive))
        from .escape_path import pin_exits
        exits = pin_exits(snapshot,set(sensitive))
        if exits:
            result["pin_exits"] = exits
        if intent is not None:
            result.update(intent=intent)
        return result
    from .layout_search import propose
    search = {k:v for k,v in spec.items() if k!="pickup"}
    competing = bool(spec.keys() & {"concepts","priorities","tried","service"})
    if competing:
        from .concepts import compete
        placement = compete(snapshot,spec,loads=loads,checks=checks,intent=intent)
    else:
        placement = propose(snapshot, search, loads=loads, checks=checks, intent=intent)
    if not competing and intent is not None:
        from .intent import screen_placement
        screen_placement(snapshot, intent, placement)
    if not competing and "pickup" in spec:
        from .layout_pickup import annotate
        annotate(snapshot,placement,spec["pickup"],checks,intent)
    result.update(placement=placement, inputs=dict(spec=spec, loads=loads, checks=checks, intent=intent))
    return result


def _selected(report, key):
    from .summary import digest
    options = report["placement"]["alternatives"]
    if digest(report["inputs"]) != report["request_sha256"]:
        raise ValueError("changed placement request, regenerate the report")
    for row in options:
        if digest([report["board_sha256"], row["place"]])[:16] != row["id"]:
            raise ValueError("changed placement geometry")
    if key is None:
        return options[0] if options else None
    choices = [r for r in options if r["id"] == key]
    if len(choices) != 1:
        raise ValueError("select a single placement ID from this report")
    return choices[0]


def trial_comparison(plan):
    """Distinguish a different routing experiment from a projected gain."""
    exit_plan=plan.get("exit_plan",{})
    guide=exit_plan.get("advice")
    if not guide:
        return None
    sequence=exit_plan["route_order"]
    a,b=guide["relative_to"],guide["alternative"]
    estimates={p["id"]:p["estimates"] for p in plan["alternatives"]}
    if sequence[:2]!=[a,b] or len(set(sequence))!=len(sequence) or set(sequence)-set(estimates):
        raise ValueError("unmatched route trial advice")
    axes=guide["estimate_changes"]

    def change(key):
        return {m:round(estimates[key][m]-estimates[a][m],5)
                for m in axes if m in estimates[key] and m in estimates[a]}

    if change(b)!=axes:
        raise ValueError("stale trial estimates")
    helps=sorted(k for k,v in axes.items() if v<0)
    costs=sorted(k for k,v in axes.items() if v>0)
    view=dict(relative_to=a,alternative=b,lower_estimates=helps,higher_estimates=costs)
    if helps:
        view["purpose"]="estimated tradeoff" if costs else "test lower estimates"
    else:
        view.update(purpose="exploration only",
                    caution="No displayed estimate improves. Keep the control.")
        for key in sequence[2:]:
            other=change(key)
            if other.keys()==axes.keys() and any(v<0 for v in other.values()):
                view["also_inspect"]=dict(id=key,estimate_changes=other)
                break
    return view


def compact(report, key=None):
    """Present poses only on request. Never present a pre-route score as measured."""
    from .dc_paths import notice
    plan = report["placement"]
    # A constrained author drawing can require a different first trial.
    # Present the same ID a caller following route_order would actually stage.
    order = plan.get("exit_plan",{}).get("route_order",[])
    preferred = (order[0] if key is None and order and
                 report["inputs"]["spec"].get("route_trials") else key)
    row = _selected(report, None if key=="all" else preferred)
    out = {k:report[k] for k in ("board_sha256","request_sha256")}
    out.update(scope=plan["scope"], held=plan["held"], pending=plan["coverage"]["pending"],
               count=len(plan["alternatives"]))
    if "exit_plan" in plan:
        out["exit_plan"] = plan["exit_plan"]
        if key is None and (comparison:=trial_comparison(plan)):
            out["trial_comparison"]=comparison
    if report.get("warnings"):
        out["warnings"] = report["warnings"]
    if plan.get("padless"):
        out["padless"] = plan["padless"]
    if plan.get("fixed_copper"):
        out["fixed_copper"] = plan["fixed_copper"]
    if plan.get("fixed_geometry"):
        out["fixed_geometry"] = plan["fixed_geometry"]
    if "shortlist" in plan and key is None:
        out.update(shortlist=plan["shortlist"], unavailable=plan["unavailable"],
                   estimates_only=plan["estimates_only"], priorities=plan["priorities"],
                   blocked_concepts=[k for k,v in plan["concept_audit"].items() if not v["ids"]])
        if "service" in report["inputs"]["spec"]:
            out["service"] = {}
            for label,entry in plan["concept_audit"].items():
                trial = entry.get("service",{})
                out["service"][label] = dict(id=trial.get("id"),parent=trial.get("parent"),
                    ready=trial.get("ready",False),changed=trial.get("changed",[]),
                    reason=trial.get("reason",entry.get("reason")),
                    rejected=trial.get("rejected",{}),
                    inferred=[k for k,r in trial.get("matched",{}).items() if r["basis"]!="declared"],
                    diagnostics=trial.get("diagnostics",[])[:3])
        if not plan["shortlist"] and row:
            out["step"] = "All drawings have been tried. Retain the earlier trials or supply a new concept."
            return out
    if not row:
        out.update(step=plan.get("reason", "Review the placement constraints."),
                   conflicts=plan["conflicts"][:5])
        if "escape" in plan:
            out["escape"] = plan["escape"]
    elif key=="all":
        out.update(alternatives=[dict(id=r["id"], kind=r["kind"], estimates=r["estimates"])
                                 for r in plan["alternatives"]])
    else:
        out.update(id=row["id"], kind=row["kind"], estimates=row["estimates"],
                   step="Stage this ID on a copy. Keep the parent, route, refill and compare actual results.")
        if row.get("routing"):
            hints = out["routing"] = dict(row["routing"])
            if not key and "pickup" in hints:
                hints["pickup"] = {k:v for k,v in hints["pickup"].items() if k!="scenarios"}
            if not key and "coupling" in hints:
                hints["coupling"] = {n:{k:v for k,v in r.items() if k!="scenarios"}
                                     for n,r in hints["coupling"].items()}
            vias = hints.get("test_via_escapes", [])
            if not key and len(vias)>1:
                hints["via_sites"] = len(vias)
                hints["test_via_escapes"] = [min(vias, key=lambda v:len(v["clear_directions"]))]
        if key:
            out["place"] = row["place"]
    notice(report, out)
    if "balance_limit" in report:
        out["balance_limit"] = report["balance_limit"]
    if key is None and "circuit_review" in out:
        out["step"] = out["circuit_review"]["first"]["question"]
    return out


def _verify(before, after, poses):
    """Read back all pads, including unchanged footprints and back-side poses."""
    from haslam.board.transform import pad_xy
    from math import dist, remainder
    if after.netless!=before.netless:
        raise ValueError("fixed copper changed during placement")
    if len(after.footprints) != len(before.footprints):
        raise ValueError("component count changed")
    # The writer rounds coordinates and angles to KiCad file precision.
    # Missing or duplicate UUIDs yield synthetic keys containing coordinates.
    # Our text writer cannot reorder parts. Check that key provenance is
    # unchanged and retain every explicit, unique identifier.
    for f,g in zip(before.footprints,after.footprints):
        synthetic = {"uuid_synthesized","uuid_duplicate"}
        flags = synthetic.intersection(f.flags)
        if flags != synthetic.intersection(g.flags) or (not flags and f.uuid!=g.uuid):
            raise ValueError("component identity changed")
        x,y,a,side = poses.get(f.uuid,(f.x,f.y,f.rot,f.side))
        if ((f.ref,f.lib_id,f.value,f.locked,side) != (g.ref,g.lib_id,g.value,g.locked,g.side)
                or dist((g.x,g.y),(x,y)) > 1e-6 or abs(remainder(g.rot-a,360)) > 1e-6
                or len(g.pads)!=len(f.pads)):
            raise ValueError("saved pose differs for " + f.ref)
        for p,q in zip(f.pads,g.pads):
            expected = pad_xy(f,p,g.x,g.y,g.rot)
            if ((p.net,p.number,p.kind,p.layers,p.shape,p.size)!=(q.net,q.number,q.kind,q.layers,q.shape,q.size)
                    or abs(remainder(p.lrot-q.lrot,360))>2e-6 or dist(expected, (q.x,q.y))>2e-6):
                raise ValueError("saved pad differs for " + f.ref + "." + p.number)


def _project(live, placement, selected, text):
    """Serialize one freshly computed pose without trusting external editor data."""
    from pathlib import Path
    from haslam.board.kicad_file import from_tree, parse_board
    from haslam.place.writer import reposition
    from haslam.route.critical_write import require_kicad10
    from .stage import _source_edits

    source = Path(live.board.path)
    require_kicad10(text)
    refs = {f.ref:f for f in live.board.footprints}
    poses = {}
    for ref, pose in selected["place"].items():
        f = refs[ref]
        if mounting(f) or f.locked or ref in placement["held"]:
            raise ValueError("fixed footprint in placement")
        poses[f.uuid] = (*pose,f.side)
    edits,_,_ = _source_edits(text,{})
    chunks, start = [], 0
    for a,b,_ in edits:
        chunks.append(text[start:a])
        start=b
    chunks.append(text[start:])
    output, moved = reposition("".join(chunks), poses) if poses else ("".join(chunks), 0)
    board = from_tree(parse_board(output), source, text_length=len(output), rules=False)
    _verify(live.board,board,poses)
    return output,moved


def stage_layout(snapshot, report, key, destination):
    """Replay the chosen layout on the exact parent, dropping all stale fill results."""
    from hashlib import sha256
    from pathlib import Path

    from .dc import Snapshot
    from .stage import _files, _write

    selected = _selected(report,key)
    source = Path(snapshot.board.path)
    if source.suffix!=".kicad_pcb":
        raise ValueError("offline staging requires a KiCad 10 board")
    files = _files(source)
    text = files[".kicad_pcb"].decode("utf-8")
    # Re-evaluate the authoritative spec. Trust no saved coordinates or editor commands.
    live = Snapshot(source)
    args = report["inputs"]
    replay = planning(live, args["spec"], solve=True, loads=args["loads"],
                      checks=args["checks"], intent=args["intent"])
    if (any(replay[k]!=report[k] for k in
            ("board_sha256","fill_inputs_sha256","request_sha256","solver_version"))
            or _selected(replay,key)["place"] != selected["place"]):
        raise ValueError("placement does not match current board, rules, request or solver")
    if not selected["place"]:
        raise ValueError("unchanged placement, use the original board")
    output, moved = _project(live,replay["placement"],selected,text)
    if files!=_files(source) or sha256(files[".kicad_pcb"]).hexdigest()!=report["board_sha256"]:
        raise ValueError("board changed during staging")
    files.pop(".kicad_pcb")
    files[".kicad_pcb"] = output.encode("utf-8")
    hashes = _write(destination, files)
    return dict(schema="haslam.review.placed/1", variant=key, board="board.kicad_pcb",
                board_sha256=hashes["board.kicad_pcb"], parent_sha256=report["board_sha256"],
                request_sha256=report["request_sha256"], files=hashes, moved=moved, refilled=False,
                pending=["Check orientation, mechanical constraints and mating.",
                         "Use --reserve on the unrouted placement to screen optional short connections.",
                         "Route and refill, then run native DRC and compare actual electrical performance."])
