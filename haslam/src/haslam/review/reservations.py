# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind optional local connections to an exact, unrouted, placed board."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from . import __version__, access_guard, layout_links, stage
from .checks import protected
from .summary import digest


def _edit(rows):
    return dict(geometry=dict(tracks=[
        dict(net=r["net"],layer=r["layer"],width=r["width_mm"],start=a,end=b)
        for r in rows for a,b in zip(r["points_mm"],r["points_mm"][1:])]))


def plan(snapshot, spec, *, checks, intent):
    if not isinstance(spec,dict) or spec.keys()-{"opens","exclude_nets","route_sensitive","trial_paths"}:
        raise ValueError("--reserve accepts optional opens, exclude_nets, route_sensitive and trial_paths")
    if "trial_paths" in spec and not isinstance(spec["trial_paths"],list):
        raise ValueError("trial_paths must be a list")
    blocked = spec.get("exclude_nets", [])
    if not isinstance(blocked,list) or not all(isinstance(n,str) for n in blocked):
        raise ValueError("exclude_nets must list net names")
    keep = protected(checks)
    # A sensitive net still needs an initial route. Require an explicit
    # invitation for the reported open, and only on the pre-route copy.
    # Zone nets and all existing copper remain ineligible in propose().
    opens = spec.get("opens",[])
    invited = spec.get("route_sensitive",[])
    if any(not isinstance(v,list) or not all(isinstance(n,str) for n in v) for v in (opens,invited)):
        raise ValueError("opens and route_sensitive must list net names")
    if not set(invited)<=set(opens)&keep or set(invited).intersection(blocked):
        raise ValueError("route_sensitive must name observed open sensitive nets without exclusions")
    access_guard.require(snapshot,intent)
    info = layout_links.propose(snapshot,opens=opens,trial_paths=spec.get("trial_paths"),
                                exclude_nets=set(blocked)|(keep-set(invited)),intent=intent)
    if invited:
        info["pending"].append("Check the newly routed sensitive signals, impedance and coupling in the host.")
    rows = []
    for row in info.pop("reservations"):
        if stage.protected_zone_conflicts(snapshot,_edit([row]),keep):
            info["skipped"]["protected_fill"] = info["skipped"].get("protected_fill",0)+1
        else:
            rows.append(dict(id=f"R{len(rows)+1}",**row))
    inputs = dict(spec=spec,checks=checks,intent=intent)
    return dict(info, schema="haslam.review.lanes/1",solver_version=__version__,
                reservations=rows, inputs=inputs, request_sha256=digest(inputs),
                fill_inputs_sha256=digest(snapshot.saved.inputs))


def _selected(report, key):
    chosen = report["reservations"]
    if key!="all":
        chosen = [r for r in chosen if r["id"]==key]
    if not chosen:
        raise ValueError("select a reservation ID from the report")
    return chosen


def compact(report, key=None):
    rows = report["reservations"]
    return dict(board_sha256=report["board_sha256"], count=len(rows),
                suggestions=_selected(report,key) if key else rows[:1], pending=report["pending"],
                scope=report["scope"],skipped=report["skipped"], reason=report.get("reason"))


def write(snapshot, report, key, destination):
    """Never evaluate coordinates provided by a stored report as commands."""
    from haslam.board.kicad_file import from_tree, parse_board
    from haslam.route import critical_write as W
    from .dc import Snapshot
    source = Path(snapshot.board.path)
    if source.suffix!=".kicad_pcb":
        raise ValueError("offline staging requires a KiCad 10 board")
    files = stage._files(source)
    text = files[".kicad_pcb"].decode("utf-8")
    W.require_kicad10(text)
    live = Snapshot(source)
    current = plan(live,**report["inputs"])
    if report!=current or snapshot.saved.board_sha256!=current["board_sha256"]:
        raise ValueError("changed board, rules, request, solver or reservations")
    rows = _selected(current,key)
    additions = _edit(rows)
    nets = {r["net"] for r in rows}
    edits,end,priority = stage._source_edits(text,{})
    tracks, parts = defaultdict(list), []
    with W.seeded_uuids(W.uuid_seed(current["board_sha256"], current["request_sha256"], key)):
        for kind,block,t in stage._geometry(additions["geometry"],live,nets,set(),priority):
            tracks[kind].append(t)
            parts.append(block)
    intent = current["inputs"]["intent"]
    if stage.access_conflicts(live, additions, access_guard.regions(intent)):
        raise ValueError("reservation conflicts with an access region")
    stage._screen(live, {}, tracks, protected(current["inputs"]["checks"]))
    pieces, offset = [],0
    for a,b,replacement in edits+[(end,end,"".join(parts))]:
        pieces.extend([text[offset:a],replacement])
        offset=b
    output = "".join(pieces)+text[offset:]
    parsed = from_tree(parse_board(output),source,text_length=len(output),rules=False)
    def identity(t):
        return (t.layer,t.net,t.width,tuple(t.start),tuple(t.end))
    if sorted(map(identity,tracks["tracks"])) != sorted(map(identity,parsed.tracks)):
        raise ValueError("staged connections differ from the reservations")
    if files!=stage._files(source) or sha256(files[".kicad_pcb"]).hexdigest()!=current["board_sha256"]:
        raise ValueError("source changed during staging")
    files.pop(".kicad_pcb")
    files[".kicad_pcb"]=output.encode("utf-8")
    from . import realization
    routes=realization.receipt(realization.inventory(parsed))
    hashes = stage._write(destination, files)
    return dict(schema="haslam.review.reserved/1",board="board.kicad_pcb",variant=key,
                board_sha256=hashes["board.kicad_pcb"],parent_sha256=current["board_sha256"],
                request_sha256=current["request_sha256"],files=hashes,nets=sorted(nets),
                context=realization.context(live.board,current["inputs"]),
                segments=len(parts),locked=False,routes=routes,refilled=False,pending=current["pending"])
