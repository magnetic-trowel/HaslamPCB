# SPDX-License-Identifier: GPL-3.0-or-later
"""Explain a saved overlap that involves a footprint without its own courtyard.

These witnesses describe geometry. They cannot create a design-rule exception
or change eligibility, placement, clearance checks, or the overlap itself.
"""
from __future__ import annotations

from functools import lru_cache
from hashlib import sha256
from pathlib import Path

import shapely as sh

from haslam.board import kicad_file as cad
from haslam.board.transform import courtyard, place_geom
from haslam.place.legalize import pad_shape


def _fabrication(node,f,side):
    """Extract only closed fabrication contours on this physical board side."""
    opens,rings = [],[]
    unsupported = 0
    for shape in node:
        if not isinstance(shape,list) or not shape or shape[0] not in cad.FP_SHAPES:
            continue
        if side+".Fab" not in cad._shape_layers(shape):
            continue
        try:
            o,r = cad.shape_pieces(shape,cad.geom.ARC_TOL)
        except (TypeError,ValueError,IndexError):
            unsupported += 1
            continue
        opens.extend(o)
        rings.extend(r)
    contours,info = cad.geom.polygons(opens,rings,eps=cad.COURTYARD_CHAIN_EPS)
    # Native points are already mirrored on the back. Rotate and translate
    # them in the saved board frame without another library-side reflection.
    fab = sh.union_all([place_geom(g,f.x,f.y,f.rot,"F") for g in contours])
    clean = not fab.is_empty and not (unsupported or any(info.values()))
    return fab,dict(closed_contours=len(contours),complete=clean,unsupported=unsupported,**info)


def _nodes(snapshot):
    """Reopen only for actual conflicts. Never mix contours from different files."""
    p = Path(snapshot.board.path)
    if p.suffix.lower()==".json" or not p.is_file():
        return {}
    raw = p.read_bytes()
    if sha256(raw).hexdigest()!=snapshot.saved.board_sha256:
        raise ValueError("board changed before assembly inspection")
    tree = cad.parse_board(raw.decode("utf-8"))
    nodes = [n for n in tree if isinstance(n,list) and n and n[0] in {"footprint","module"}]
    parts = snapshot.board.footprints
    if len(nodes)!=len(parts):
        return {}
    # The board loader assigns unique identities in native footprint order.
    return {f.uuid:node for f,node in zip(parts,nodes)
            if not (source:=cad.value(node,"uuid")) or source==f.uuid}


def _shapes(f,side,node):
    own = side==f.side
    estimated = own and not f.courtyard
    env = sh.union_all(courtyard(f,which="extent" if own else "opposite"))
    fab,info = _fabrication(node,f,side)
    layer = side+".Cu"
    lands = [place_geom(pad_shape(p,layer),f.x,f.y,f.rot,f.side) for p in f.pads
             if layer in p.layers and p.kind!="np_thru_hole"]
    pads = sh.union_all(lands)
    union = fab.union(pads)
    details = dict(ref=f.ref,uuid=f.uuid,pads=len(lands),fab=info,
                   source="estimated rectangle" if estimated else "courtyard")
    return details,dict(envelope=env,fab=fab,pads=pads,occupied=union,
                        substituted=union if estimated else env)


def _compare(a,b):
    if a.is_empty or b.is_empty:
        return None
    return dict(gap_mm=a.distance(b),intersection_mm2=a.intersection(b).area)


def _label(readings,parts):
    pads = readings["pads"]
    if pads and pads["intersection_mm2"]>0:
        return "pad overlap"
    if not all(p["fab"]["complete"] for p in parts):
        return "incomplete Fab"
    if readings["fab"]["intersection_mm2"]>0:
        return "Fab overlap"
    if readings["occupied"]["intersection_mm2"]>0:
        return "Fab and pad overlap"
    if readings["substituted"]["intersection_mm2"]>0:
        return "courtyard conflict remains"
    if not readings["substituted"]["gap_mm"] or not readings["occupied"]["gap_mm"]:
        return "contours touch"
    return "overlap depends on estimate"


def annotate(snapshot,preflight):
    """Leave the existing conflicts in place and attach short references to evidence."""
    parts = {f.uuid:f for f in snapshot.board.footprints}
    pending = []
    for hit in preflight["conflicts"]:
        if hit.get("kind")!=["body","body"] or "uuids" not in hit:
            continue
        pair = [parts[uid] for uid in hit["uuids"]]
        estimated = [f.ref for f in pair if f.side==hit["side"] and not f.courtyard]
        if estimated:
            pending.append((hit,estimated))
    if not pending:
        return
    nodes = _nodes(snapshot)

    @lru_cache(None)
    def shapes(uid,side):
        f = parts[uid]
        return _shapes(f,side,nodes.get(uid,[]) if "haslam_pose_unknown" not in f.attrs else [])

    detail = []
    for hit,estimated in pending:
        a,b = (shapes(uid,hit["side"]) for uid in hit["uuids"])
        sources = [a[0],b[0]]
        left,right = a[1],b[1]
        readings = {k:_compare(left[k],right[k]) for k in left}
        readings.update(envelope_to_occupied=_compare(left["envelope"],right["occupied"]),
                        occupied_to_envelope=_compare(left["occupied"],right["envelope"]))
        finding = _label(readings,sources)
        short = hit["assembly_gap"] = dict(estimated=estimated,basis=finding,detail=len(detail))
        if all(p["fab"]["complete"] for p in sources):
            short["fab_gap_mm"] = round(readings["fab"]["gap_mm"],6)
        detail.append(dict(side=hit["side"],basis=finding,sources=sources,measurements=readings))
    preflight["assembly_gaps"] = dict(
        scope="Same-side drawing geometry. Occupied combines closed Fab contours and copper lands. "
              "Substituted replaces only estimated envelopes in this diagnostic. "
              "Keep the original conflict. Verify actual package, tolerances and assembly access.",
        pairs=detail)
