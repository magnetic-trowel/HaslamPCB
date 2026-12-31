# SPDX-License-Identifier: GPL-3.0-or-later
"""One live placement and drawing transaction with no intermediate user files."""
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from . import __version__, drawing, sketch, stage
from .dc import Snapshot
from .summary import digest


def _board_in(folder, files, pcb):
    """Use the regular parser, including sidecars, on exact serialized bytes."""
    directory = Path(folder)
    payload = {k:v for k,v in files.items() if k!=".kicad_pcb"}
    payload[".kicad_pcb"] = pcb
    stage._write(directory, payload)
    result = Snapshot(directory/"board.kicad_pcb")
    if result.saved.board_sha256!=sha256(pcb).hexdigest():
        raise ValueError("draft readback mismatch")
    return result, payload


def _connectivity(snapshot):
    from .plane_access import predict
    c = snapshot.connectivity
    paths = predict(snapshot)
    planes = {z.net for z in snapshot.board.zones if z.net}
    opens = set(c["split_nets"])
    limits = [v for v in c.get("contact_limits",[]) if not v["alternate_path"]]
    return dict(split_without_plane=sorted(opens-planes),
                pending_plane_nets=sorted(opens&planes),
                groups={k:c["terminal_groups"][k] for k in sorted(opens)},
                possible_shorts=c["possible_shorts"], contact_limits=limits,
                plane_access=paths, refill=sorted(planes))


def compose(source, spec, *, loads, checks, intent=None, destination=None):
    """Compute once from explicit input. Never stage a saved report as authority."""
    if (not isinstance(spec,dict) or spec.keys()-{"layout","paths","fit","variant"}
            or not isinstance(spec.get("paths"),dict) or not isinstance(spec.get("layout"),dict)
            or type(spec.get("fit",False)) is not bool or not spec["layout"].get("requested")
            or "limit" in spec["layout"] or ("variant" in spec and not isinstance(spec["variant"],str))):
        raise ValueError("draft expects layout with requested poses, paths, optional fit and variant")
    source = Path(source)
    if source.suffix!=".kicad_pcb":
        raise ValueError("use a KiCad 10 board")
    files = stage._files(source)
    live = Snapshot(source)
    if files!=stage._files(source) or sha256(files[".kicad_pcb"]).hexdigest()!=live.saved.board_sha256:
        raise ValueError("board changed during import")
    request = dict(spec=spec, loads=loads, checks=checks, intent=intent)
    layout = dict(spec["layout"], limit=1)
    if live.saved.artwork:
        # This path must register netless artwork before judging the
        # requested placement. It cannot use the ordinary empty-board fit.
        layout.setdefault("exit_capacity",True)
    plan = sketch.planning(live, layout, solve=True,
                           loads=loads, checks=checks, intent=intent)
    result = dict(schema="haslam.review.draft/1", solver_version=__version__,
                  parent_sha256=live.saved.board_sha256, request_sha256=digest(request),
                  fill_inputs_sha256=plan["fill_inputs_sha256"], warnings=plan["warnings"],
                  inputs=request, ready=False, staged=False, refilled=False,
                  pending=["Check fitted placements, access, part orientation and assembly including text.",
                           "Refill all planes, verify native DRC and connectivity and rerun the physics.",
                           "A draft is not manufacturing or current-carrying approval."])
    placement = plan["placement"]
    if "fixed_copper" in placement:
        result["fixed_copper"] = placement["fixed_copper"]
    if "escape" in placement:
        result["escape"] = placement["escape"]
    movable = {f.ref for f in live.board.footprints}-set(placement["held"])
    if set(spec["layout"]["requested"])!=movable:
        raise ValueError("declare each movable part exactly once and name every fixed part")
    chosen = sketch._selected(plan,None)
    permitted = {"exact","joint"} if spec.get("fit",False) else {"exact"}
    if chosen is None or chosen["kind"] not in permitted:
        result.update(step=placement.get("reason") or placement.get("seed_issue")
                      or "Resolve placement conflicts or permit fit for this draft.",
                      conflicts=placement.get("conflicts",[]))
        return result
    text = files[".kicad_pcb"].decode("utf-8")
    projected, count = sketch._project(live,placement,chosen,text)
    result.update(moved=count, placement=chosen["kind"], place=chosen["place"],
                  held=placement["held"], placement_id=chosen["id"])
    for warning in ("silkscreen","fixed_silk","pickup"):
        if warning in chosen.get("routing",{}):
            result[warning] = chosen["routing"][warning]

    with TemporaryDirectory(prefix="haslam-draft-") as root:
        posed, members = _board_in(Path(root)/"posed",files,projected.encode("utf-8"))
        report = drawing.plan(posed,spec["paths"],checks=checks,intent=intent)
        result.update(initial=report["initial"], rejections=report["rejections"],
                      placement_sha256=posed.saved.board_sha256,
                      options=[dict(id=o["id"],changes=o["changes"]) for o in report["options"]])
        options = report["options"]
        if "variant" in spec:
            options = [v for v in options if v["id"]==spec["variant"]]
        if not options:
            result["step"] = "Resolve path conflicts or select an available variant."
            return result
        option = options[0]
        geometry = option["geometry"]
        content = drawing._compose(posed,geometry,members,digest([report["request_sha256"],option["id"]]))
        board, payload = _board_in(Path(root)/"drawn",files,content)
        sketch._verify(posed.board,board.board,{})
        from . import realization
        c = _connectivity(board)
        result["routes"] = realization.receipt(realization.inventory(board.board))
        result.update(board_sha256=board.saved.board_sha256, variant=option["id"],
                      changes=option["changes"], geometry=geometry, connectivity=c)
        if c["plane_access"]["unreachable"]:
            result["step"] = "A plane cannot reach the named terminals. Connect the faces or bridge the gap."
            return result
        if c["possible_shorts"] or c["split_without_plane"] or c["contact_limits"]:
            result["step"] = "Repair unconnected terminals, point contacts or possible shorts in the drawing."
            if c["split_without_plane"] and not c["possible_shorts"] and not c["contact_limits"]:
                from .escape_path import missing
                hint = missing(board,c["split_without_plane"][0],checks,intent)
                if hint:
                    result["open_hint"] = hint
            return result

    if stage._files(source)!=files:
        raise ValueError("source changed while constructing draft")
    result.update(ready=True,step="Check the proposal, refill and verify the staged copy." if destination else
                  "Inspect the proposal and use --draft with --stage to write a copy.")
    if destination:
        hashes = stage._write(destination,payload)
        result.update(staged=True,files=hashes,board="board.kicad_pcb")
        result["context"] = realization.context(board.board,request)
    return result


def compact(report):
    fields = ("ready","staged","step","warnings","pending","variant","moved","placement",
              "silkscreen","fixed_silk","escape","pickup","conflicts","options","rejections","board_sha256","parent_sha256",
              "routes","context","open_hint","fixed_copper")
    result = {k:report[k] for k in fields if k in report}
    if "pickup" in result:
        result["pickup"] = {k:v for k,v in result["pickup"].items() if k!="scenarios"}
    if report.get("placement")=="joint":
        result["place"] = report["place"]
    if "initial" in report:
        result["initial_conflicts"] = report["initial"].get("conflicts",[])[:3]
    if "connectivity" in report:
        c = report["connectivity"]
        result["connectivity"] = {k:v for k,v in c.items() if k not in ("groups","plane_access") and v}
        if c["pending_plane_nets"]:
            result["connectivity"]["plane_access"] = c["plane_access"]
        if c["split_without_plane"]:
            n = c["split_without_plane"][0]
            result["split"] = dict(net=n,terminals=c["groups"][n])
    return result
