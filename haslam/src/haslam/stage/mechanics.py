# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Mechanical contracts for re-layout of assembled designs."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

import shapely as sh
from haslam.board.transform import courtyard
from haslam.board.kicad_file import load


def _parts(board):
    """Use individual footprint identities for repeated, purely mechanical drills."""
    from collections import Counter
    counts = Counter(f.ref for f in board.footprints if f.pads)
    result = {}
    for f in board.footprints:
        if not f.pads:
            continue
        key = f.ref
        if counts[key]>1:
            # Plated mounting features can consist of a central drill and
            # several plated holes sharing one otherwise unused terminal.
            # Keep the whole instance fixed by UUID. Any electrical net or
            # second terminal still makes duplicate references ambiguous.
            holes=all(p.kind=="np_thru_hole" and not p.net for p in f.pads)
            isolated=(all(p.kind=="thru_hole" and not p.net and getattr(p,"drill",0)
                          and getattr(p,"number","") for p in f.pads)
                      and len({p.number for p in f.pads})==1)
            if not (holes or isolated):
                raise ValueError("duplicate populated reference "+key)
            key = "@uuid:"+f.uuid
            if not f.uuid or key in counts:
                raise ValueError("ambiguous mechanical identity")
        if key in result:
            raise ValueError("duplicate mechanical identity")
        result[key] = f
    return result


def anchor_parts(board, keys=None):
    return {k:f for k,f in _parts(board).items() if (f.locked if keys is None else k in keys)}


def interfaces(board):
    from haslam.circuit.brief import build
    parts = build(board,facts=False)["parts"]
    result = {}
    for key,f in _parts(board).items():
        if key!=f.ref:
            result[key] = "mechanical"
            continue
        part = parts.get(f.uuid,{})
        kind = part.get("kind")
        if f.locked or part.get("external") or kind in {"relay","connector","switch","mounting_hole","fiducial","button"} or re.search(
            r"connector|header|socket|mountinghole|terminalblock|switch|pushbutton|dipsw|\bSW\d+\b",
            " ".join([f.ref,f.lib_id,f.value]),re.I):
            result[f.ref] = kind or "fixed"
    return result


def extents(f):
    from haslam.route.critical_recheck import pad_poly
    if f.pads and re.search("fiducial",f.lib_id,re.I):
        return {}
    own = courtyard(f,which="extent")
    if not own and f.pads:
        own = [sh.union_all([pad_poly(f,p) for p in f.pads]).convex_hull]
    result = {f.side:sh.union_all(own)} if own else {}
    rear = courtyard(f,which="opposite")
    if rear:
        result["B" if f.side=="F" else "F"] = sh.union_all(rear)
    return result


def access(f, bounds):
    """Reserve a straight approach to the nearest edge for likely side entries.
    A conservative 2-D screen only. Heights and cable bend radii remain unknown.
    """
    from haslam.review.intent import approach
    return approach(f, extents(f).get(f.side), bounds)


def inspect(board, anchors):
    from haslam.review.intent import obstacle_inventory, overlaps, with_fixed_objects
    from math import dist
    parts = _parts(board)
    outline = sh.union_all(board.outline)
    moved, outside, missing = [], [], []
    regions = []
    for ref,src in anchors.items():
        dst = parts.get(ref)
        if (dst is None or dst.side!=src.side or dist((src.x,src.y),(dst.x,dst.y))>1e-5
                or abs((src.rot-dst.rot+180)%360-180)>1e-5):
            moved.append(ref)
        g = access(src,outline.bounds)
        if g is not None:
            regions.append((ref,src.side,"access",g))
    for ref,f in parts.items():
        if not (f.courtyard or f.body):
            missing.append(ref)
        for side,g in extents(f).items():
            if ref not in anchors and g.difference(outline).area>1e-5:
                outside.append(ref)
            regions.append((ref,side,"body",g))
    advisory = []
    for label, f in with_fixed_objects(board, {}).items():
        for side,g in extents(f).items():
            explicit = bool(f.courtyard) if side==f.side else bool(f.courtyard_back)
            regions.append((label,side,"padless_courtyard" if explicit else "estimated_body",g))
    conflicts = []
    for row, _ in overlaps(regions):
        (advisory if "estimated_body" in row["kind"] else conflicts).append(row)
    return dict(anchors=sorted(anchors),moved=moved,overlap=conflicts,outside=outside,
                pad_only=missing,padless=obstacle_inventory(board),estimated_overlap=advisory,
                clear=not (moved or conflicts or outside or missing))


_RESET = """
import pcbnew as k,json,sys
src,dest,refs=sys.argv[1:]
b=k.LoadBoard(src)
pins=set(json.loads(refs))
center=b.GetBoardEdgesBoundingBox().GetCenter()
for f in b.GetFootprints():
    if f.GetReference() in pins or "@uuid:"+f.m_Uuid.AsString() in pins or f.IsLocked() or not f.GetPadCount():
        f.SetLocked(True)
    else:
        f.SetPosition(center)
        f.SetOrientationDegrees(0)
k.PCB_IO_MGR.Save(k.PCB_IO_MGR.KICAD_SEXP,dest,b)
"""


def plane_layer(board,net):
    """Pick one neutral host return layer without consulting any previous routes."""
    stack = board.stackup
    layers = list(stack.copper)
    if len(layers)<2 or layers[0]!="F.Cu" or layers[-1]!="B.Cu":
        raise ValueError("expected an ordered copper stack with both outer faces")
    if len(layers)==2:
        return layers[-1]
    # A through pad reaches inner copper directly. For surface grounds
    # start on the buried layer with the shortest total vertical travel.
    z = [0.]
    for a,gap,b in zip(stack.cu_thickness,stack.gaps,stack.cu_thickness[1:]):
        z.append(z[-1]+.5*(a+b)+gap)
    if len(z)!=len(layers) or not all(y>x for x,y in zip(z,z[1:])):
        raise ValueError("unable to determine buried return depth")
    faces = [z[i] for f in board.footprints for p in f.pads
             if p.net==net and p.kind=="smd" for i in (0,-1) if layers[i] in p.layers]
    return layers[min(range(1,len(z)-1),key=lambda i:sum(abs(v-z[i]) for v in faces))]


def reference_plane(path):
    """Rebuild one neutral return from outline, stack and a single ground."""
    from haslam.circuit.names import GND_RE
    from .copper import _append_zones,STAGE_ZONE_MIN_THICKNESS
    from .integrate import board_inside
    board = load(path)
    nets = {p.net for f in board.footprints for p in f.pads
            if p.net and GND_RE.search(p.net.split("/")[-1] or p.net)}
    if len(nets)!=1 or board.zones or board.tracks or board.vias:
        raise ValueError("requires a blank host and one unambiguous ground")
    shape = board_inside(board)
    if shape is None or shape.is_empty:
        raise ValueError("no groundable outline")
    net, = nets
    layer = plane_layer(board,net)
    zones = [(net,layer,[list(g.exterior.coords),*[list(h.coords) for h in g.interiors]],
              "host-return",0,STAGE_ZONE_MIN_THICKNESS) for g in sh.get_parts(shape)]
    _append_zones(path,zones)
    return layer


def _reset_plan(source, fixed, fixed_overlaps):
    from haslam.board import sexpr
    from haslam.board.kicad_file import parse_board, from_tree
    from haslam.review.intent import fixed_geometry, with_fixed_objects
    text = source.read_text(encoding="utf8")
    tree = parse_board(text)
    board = from_tree(tree, source, text_length=len(text), rules=True)
    anchors = interfaces(board)
    parts = _parts(board)
    if isinstance(fixed, str):
        raise ValueError("fixed must name known, unambiguous parts")
    for ref in fixed:
        if ref not in parts:
            raise ValueError("fixed must name known, unambiguous parts")
        anchors.setdefault(ref, "declared")
    for ref, f in parts.items():
        if f.edge_cuts:
            anchors.setdefault(ref, "edge_cuts")
    # A blank job cannot reuse an anchored subroute or route into its
    # terminals. Preserve the entire input and require routed-board review.
    locked = {key: [x.uuid for x in getattr(board, key) if x.locked]
              for key in ("tracks", "vias", "zones")}
    problems = []
    if any(locked.values()):
        counts = ", ".join(f"{len(v)} {k}" for k, v in locked.items() if v)
        problems.append(f"blank reset cannot retain locked copper ({counts}) and its terminals")
    if board.copper or any(z.footprint for z in board.zones):
        problems.append("blank reset cannot retain copper artwork or footprint zones")
    if any(sexpr.flag(g, "locked") for g in sexpr.kids(tree, "group")):
        problems.append("blank reset cannot resolve inherited locks of a locked group")
    assembly = fixed_geometry(with_fixed_objects(board, anchor_parts(board, anchors)), fixed_overlaps)
    if any(r["status"] == "approval_required" for r in assembly):
        problems.append("unresolved fixed courtyard overlap; inspect reset_preflight before approving fixed_overlaps")
    return board, text, dict(fixed=anchors, locked_copper=locked, fixed_geometry=assembly, holds=problems)


def reset_preflight(source, *, fixed=(), fixed_overlaps=()):
    """Inspect a proposed blank job without invoking an editor or writing files."""
    return _reset_plan(Path(source), fixed, fixed_overlaps)[2]


def _verify_reset(before, after, anchors):
    """Check electrical identities and unchanged hard poses before publishing a blank."""
    from collections import Counter
    from math import dist
    # CAD can reorder objects or assign missing UUIDs. Compare the multisets
    # of non-electrical poses and library identities independent of order.
    def objects(b):
        return Counter((f.ref,f.lib_id,f.side,round(f.x,6),round(f.y,6),round(f.rot,6)%360)
                       for f in b.footprints if not f.pads)
    if objects(before)!=objects(after):
        raise ValueError("fixed object pose or identity changed during reset")
    old, new = _parts(before), _parts(after)
    if old.keys() != new.keys() or set(anchors) != set(anchor_parts(after)):
        raise ValueError("interface lock or identity lost during reset")
    def pins(f):
        return Counter((p.number, p.net, p.kind) for p in f.pads)
    for ref, f in old.items():
        g = new[ref]
        if (f.side != g.side or f.lib_id != g.lib_id or pins(f) != pins(g)):
            raise ValueError("functional attachment changed during reset: " + ref)
        if ref in anchors and (dist((f.x, f.y), (g.x, g.y)) > 1e-5 or
                               abs((f.rot-g.rot+180)%360-180) > 1e-5):
            raise ValueError("anchor pose changed during reset: " + ref)
    if after.tracks or after.vias or after.zones or after.copper or len(after.keepouts)!=len(before.keepouts):
        raise ValueError("incomplete routing reset")



def prepare(source,dest,*,fixed=(),fixed_overlaps=()):
    """Preserve interfaces and explicit functional anchors. Reset every free pose."""
    from haslam.board.pcbnew_io import kicad_python
    if source.resolve()==dest.resolve() or dest.exists():
        raise ValueError("choose a new output file")
    sidecars = (".kicad_pro",".kicad_dru",".haslam_intent.json")
    if any(dest.with_suffix(ext).exists() for ext in sidecars):
        raise ValueError("destination has existing project sidecars")
    b,text,plan = _reset_plan(source, fixed, fixed_overlaps)
    if plan["holds"]:
        raise ValueError("; ".join(plan["holds"]))
    anchors = plan["fixed"]
    dest.parent.mkdir(parents=True,exist_ok=True)
    from haslam.route.critical_write import _blocks
    import tempfile
    chunks=[]
    pos=0
    for kind,a,z in _blocks(text,("via","segment","arc","zone")):
        if kind=="zone" and "(keepout" in text[a:z]:
            continue
        chunks.append(text[pos:a])
        pos=z
    with tempfile.TemporaryDirectory() as td:
        blank=Path(td)/"blank.kicad_pcb"
        blank.write_text("".join(chunks)+text[pos:],encoding="utf8")
        candidate=Path(td)/"reset.kicad_pcb"
        subprocess.run([*kicad_python(),"-c",_RESET,str(blank),str(candidate),json.dumps(sorted(anchors))],check=True)
        _verify_reset(b, load(candidate), anchors)
        with dest.open("xb") as output:
            output.write(candidate.read_bytes())
    for ext in sidecars:
        if source.with_suffix(ext).exists():
            shutil.copyfile(source.with_suffix(ext),dest.with_suffix(ext))
    return anchors


if __name__=="__main__":
    print(json.dumps(prepare(*map(Path,sys.argv[1:]))))
