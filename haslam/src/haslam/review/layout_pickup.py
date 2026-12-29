# SPDX-License-Identifier: GPL-3.0-or-later
"""Hypothetical drive/receiver paths on a posed blank.

Use ordered legs, not net names, for excitation, receiver direction and
component closures. No plane currents have been solved at this stage.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import math

import numpy as np
import shapely as sh

from haslam.physics.loop_kernel import mutual
from . import stage
from .escape_path import _class_width
from .loops import _link, external_links
from .path_search import _detour, _space


PITCHES = (.5,.25)


def _contacts(s, request):
    known = request.get("contact_layers",{})
    if not isinstance(known,dict) or any(not isinstance(k,str) or not isinstance(v,str) for k,v in known.items()):
        raise ValueError("contact_layers must map named pins to contact layers")
    used = set()
    groups = {}
    def locate(net,key):
        matches = [(g,ls) for pin,g,ls in s.pads.get(net,[]) if pin==key]
        if s.issues.get(net):
            raise ValueError("unsupported terminal geometry on "+net)
        if len(matches)!=1:
            raise ValueError("ambiguous terminal "+key)
        shape,ls = matches[0]
        face = known.get(key,ls[0] if len(ls)==1 else None)
        if not face or face not in ls or face not in s.z:
            raise ValueError("declare the actual contact layer for "+key)
        if shape.is_empty or not shape.contains(shape.centroid):
            raise ValueError("unresolved contact center for "+key)
        used.add(key)
        point = stage._point(tuple(round(x,6) for x in shape.centroid.coords[0]))
        return face,np.array([*point,s.z[face]])
    for role in ("drive","receiver"):
        pairs = []
        for net,p,q in request[role]:
            if p==q or net in {r[0] for r in pairs}:
                raise ValueError("use distinct nets and distinct terminals per leg")
            l,a = locate(net,p)
            m,b = locate(net,q)
            pairs.append((net,p,q,l,m,a,b))
        groups[role] = pairs
    if known.keys()-used:
        raise ValueError("contact_layers contains an unused pin")
    return groups


def _paths(s, groups, first, intent, *, local=False):
    space = _space(s,{"vias":[]},intent)
    planes = defaultdict(lambda:defaultdict(list))
    for z in s.board.zones:
        if z.net:
            # Preserve membership even for an unusable outline. Otherwise a
            # disconnected plane could silently become an assumed trace.
            plane = planes[z.net]
            if z.connect=="none" or z.footprint:
                continue
            for l in z.layers:
                plane[l].append(z.outline)
    rows = {}
    for role in (first,"receiver" if first=="drive" else "drive"):
        pins = []
        for net,p,q,l,m,a,b in groups[role]:
            ab = tuple(map(float,a[:2])),tuple(map(float,b[:2]))
            if ab[0]==ab[1]:
                raise ValueError("coincident contact centers")
            if net in planes:
                link = sh.LineString(ab)
                choices = [k for k,polys in planes[net].items() if k in s.z and
                           sh.union_all(polys).covers(link) and
                           sh.union_all(s.board.outline).covers(link)]
                if len(choices)!=1:
                    raise ValueError("need one unambiguous reference sheet spanning "+net)
                level, = choices
                z = s.z[level]
                points = [a,np.r_[a[:2],z],np.r_[b[:2],z],b]
            else:
                w = _class_width(s.board,net)
                if not w or l!=m:
                    raise ValueError("need one face and a class width for "+net)
                path = _detour(space,net,l,w,*ab,local=local)
                if not path:
                    raise ValueError("no provisional class-width path for "+net)
                space.added[l].append((net,sh.LineString(path),w/2))
                points = [a,*[np.r_[u,a[2]] for u in path[1:-1]],b]
            legs = [(u,v) for u,v in zip(points,points[1:]) if np.any(u!=v)]
            pins.append((net,p,q,legs))
        rows[role] = pins
    return rows


def _moments(path, pitch):
    pieces = []
    links = []
    for i,(_,_,_,segments) in enumerate(path):
        pieces.append(np.vstack([_link(a,b,pitch) for a,b in segments]))
        stop,start = segments[-1][1],path[(i+1)%len(path)][-1][0][0]
        links.append(_link(stop,start,pitch))
    if np.linalg.norm(np.vstack(pieces+links)[:,3:].sum(axis=0))>1.e-5:
        raise ValueError("unresolved closure")
    return pieces,links


def _term(left,right,pitch):
    a,b = [(p[:,:3],p[:,3:]) for p in (left,right)]
    if len(left)*len(right)>100_000_000:
        raise ValueError("projection exceeds direct summation budget")
    value = mutual(a,b,.45*pitch).real
    if not math.isfinite(value):
        raise ValueError("nonfinite pickup projection")
    return value


def validate(s, request):
    if (not isinstance(request,dict) or not {"drive","receiver"}<=request.keys()
            or request.keys()-{"drive","receiver","di_dt_A_per_s","current_A",
                                "contact_layers","external_links"}):
        raise ValueError("pickup needs a named checks.loops entry with drive and receiver")
    for k in ("di_dt_A_per_s","current_A"):
        if k in request and (type(request[k]) not in (float,int) or not math.isfinite(request[k])):
            raise ValueError("expected finite "+k)
    if external_links(s,request):
        raise ValueError("verify leg direction and declare missing external_links")


def project(s, request, *, intent=None, local=False):
    """On blank copper, try both routing orders and both quadratures.

    Do not fall back to straight non-plane legs when the obstacle search
    fails. Results are diagnostic and must never grant a routing permission.
    """
    validate(s,request)
    if s.board.tracks or s.board.vias or s.board.copper:
        raise ValueError("use the solved loop report on routed boards")
    estimates = []
    try:
        groups = _contacts(s,request)
        for first in ("drive","receiver"):
            routes = _paths(s,groups,first,intent,local=local)
            for pitch in PITCHES:
                source,xc = _moments(routes["drive"],pitch)
                sink,yc = _moments(routes["receiver"],pitch)
                terms = [(_term(u,v,pitch),routes["drive"][i][0],routes["receiver"][j][0])
                         for i,u in enumerate(source) for j,v in enumerate(sink)]
                strongest,drive,receiver = max(terms,key=lambda t:abs(t[0]))
                partial = math.fsum(t[0] for t in terms)
                closed = _term(np.vstack(source+xc),np.vstack(sink+yc),pitch)
                estimates.append(dict(first=first,pitch_mm=pitch,partial_nH=partial,closed_nH=closed,
                                      pair=[drive,receiver],pair_nH=strongest))
    except (ArithmeticError,ValueError,sh.errors.GEOSException) as exc:
        return dict(status="unresolved",reason=str(exc))
    signed = [row[k] for row in estimates for k in ("partial_nH","closed_nH")]
    spread = [0. if min(signed)<=0<=max(signed) else min(map(abs,signed)),max(map(abs,signed))]
    shared = sorted({leg[0] for leg in request["drive"]}&{leg[0] for leg in request["receiver"]})
    top = sorted({tuple(r["pair"]) for r in estimates})
    return dict(status="projection",magnitude_span_nH=spread,
                polarity_consistent=min(signed)*max(signed)>0,inspect_pairs=[list(p) for p in top],
                shared_nets=shared,scenarios=estimates,
                scope="Speculative class-width paths and straight sheet returns. "
                      "Contact access, actual current spread and polarity are unverified. "
                      "Route and check both loops and shared drops.")


def annotate(snapshot,placement,name,checks,intent,*,local=False):
    """Use the same serialized, unfilled poses as --stage. Never reorder them."""
    from .draft import _board_in
    from .sketch import _project
    loops = checks.get("loops")
    if not isinstance(name,str) or not name or not isinstance(loops,dict) or name not in loops:
        raise ValueError("pickup must name a checks.loops drive and receiver pair")
    request = loops[name]
    validate(snapshot,request)
    source = Path(snapshot.board.path)
    files = stage._files(source)
    if sha256(files[".kicad_pcb"]).hexdigest()!=snapshot.saved.board_sha256:
        raise ValueError("board changed during pickup projection")
    text = files[".kicad_pcb"].decode("utf-8")
    with TemporaryDirectory(prefix="haslam-pickup-") as root:
        for i,row in enumerate(placement["alternatives"]):
            projected,_ = _project(snapshot,placement,row,text)
            posed,_ = _board_in(Path(root)/str(i),files,projected.encode("utf-8"))
            report = project(posed,request,intent=intent,local=local)
            row.setdefault("routing",{})["pickup"] = dict(loop=name,**report)
    if files!=stage._files(source):
        raise ValueError("board or sidecars changed during pickup projection")
