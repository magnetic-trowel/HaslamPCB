# SPDX-License-Identifier: GPL-3.0-or-later
"""Local two-terminal escapes on an already placed, unrouted board.

The open disk with the contacts as diameter defines geometric neighbours
on each shared face. This avoids a global distance threshold. A remaining
open net reported by the router can be reconsidered on a fresh blank copy.
Only suggest centerlines, never edit a protected route or assume a refill.
"""
from __future__ import annotations

from collections import Counter
import math

import shapely as sh

from haslam.board.model import Track
from . import access_guard
from .guide import Space
from .probe import _clearance


def _point(shape):
    p = shape.centroid
    return round(p.x,6),round(p.y,6)


def _paths(a,b):
    """Straight line, octilinear escapes, then orthogonal elbows."""
    yield a,b
    x,y = a
    u,v = b
    dx,dy = u-x,v-y
    if dx and dy:
        d = min(abs(dx),abs(dy))
        p,q = math.copysign(d,dx),math.copysign(d,dy)
        for r,s in ((x+p,y+q),(u-p,v-q),(x,v),(u,y)):
            m = round(r,6),round(s,6)
            if m!=a and m!=b:
                yield a,m,b


def _detours(space,net,layer,width,a,b):
    """Escape on the outside of blocking pads after a failed router attempt.

    A straight run can cross the next pin in a row. Test both sides of the
    blockers' clearance envelope before asking for a layer change or a move.
    Every full-width leg must still pass the ordinary screen.
    """
    line = sh.LineString((a,b))
    boxes = []
    for gap,tree in space._groups(net,layer):
        margin = gap+width/2+2.e-6  # Two editor units beyond the screen's edge.
        for i in tree.query(line,predicate="dwithin",distance=margin):
            x,y,u,v = tree.geometries[i].bounds
            boxes.append((x-margin,y-margin,u+margin,v+margin))
    if not boxes:
        return
    x,y,u,v = zip(*boxes)
    if a[1]!=b[1]:
        for t in (round(min(x),6),round(max(u),6)):
            if t not in (a[0],b[0]):
                yield a,(t,a[1]),(t,b[1]),b
    if a[0]!=b[0]:
        for t in (round(min(y),6),round(max(v),6)):
            if t not in (a[1],b[1]):
                yield a,(a[0],t),(b[0],t),b


def _neighbors(a,b,other):
    # A contact in the open diameter disk has a negative dot product.
    # Use integer editor units so contacts on the boundary stay on it.
    ax,ay = a
    bx,by = b
    return all((x-ax)*(x-bx)+(y-ay)*(y-by)>=0 for x,y in other)


def _nm(p):
    return tuple(round(v*1e6) for v in p)


def _option(space,net,layer,width,points):
    for a,b in zip(points,points[1:]):
        limit,_ = space.room(Track("",net,layer,width,a,b))
        if limit is None or width>limit:
            return False
    return True


def _carry(snapshot, paths, contacts, space, exclude, opens, result):
    """Rebind trial paths on the true placed board. Never trust forecast clearance."""
    board = snapshot.board
    if not isinstance(paths, list):
        raise ValueError("trial_paths must be a list")
    def number(x):
        return type(x) in (int, float) and math.isfinite(x)

    work = []
    skipped = Counter()
    for row in paths:
        if not isinstance(row, dict) or row.keys() != {"pins", "net", "face", "width_mm", "xy_mm"}:
            raise ValueError("expected trial_paths from one layout alternative")
        n, face, pins = row["net"], row["face"], row["pins"]
        width, points = row["width_mm"], row["xy_mm"]
        if (not isinstance(n, str) or not n or n not in board.nets
                or face not in ("F.Cu", "B.Cu") or not isinstance(pins, list) or len(pins) not in (1,2)
                or not all(isinstance(k, str) and k for k in pins)
                or not number(width) or width<=0 or not isinstance(points, list) or len(points)<2
                or not all(isinstance(p, list) and len(p)==2 and all(map(number,p)) for p in points)):
            raise ValueError("invalid trial path, width or terminals")
        if len(set(pins))!=2:
            skipped["escape_or_repeated_pin"] += 1
            continue
        if n in exclude:
            skipped["zone_or_exclusion"] += 1
            continue
        nc = board.rules.netclasses.get(board.nets[n].netclass)
        if (not nc or not nc.track_width or width < max(board.rules.track_min, nc.track_width)
                or round(width,6)!=width or _clearance(board,n)<=0):
            skipped["unresolved_rules"] += 1
            continue
        xy = [tuple(round(z,6) for z in p) for p in points]
        if len(set(xy))!=len(xy) or not sh.LineString(xy).is_simple:
            skipped["degenerate"] += 1
            continue
        # An ambiguous, stale or changed contact must not turn into a dangling stub.
        lands = snapshot.pads.get(n, ())
        if any(sum(k==key for k,_,_ in lands)!=1 or not any(
                key==k and face in layers and g.contains(sh.Point(point)) for k,g,layers in lands)
                for key,point in zip(pins,(xy[0],xy[-1]))):
            skipped["contact_mismatch"] += 1
            continue
        if n not in opens and not _neighbors(_nm(xy[0]), _nm(xy[-1]),
                                              (p for other,p in contacts[face] if other!=n)):
            skipped["nonlocal"] += 1
            continue
        work.append((n not in opens, sh.LineString(xy).length, n, pins, face, width, xy))
    # Keep a forest per net. This pre-route should leave nonlocal topology to the
    # host and must not turn a repeated proposal into overlapping fixed copper.
    parent = {}
    def root(k):
        while k in parent:
            k = parent[k]
        return k
    for _,_,n,pins,face,width,xy in sorted(work):
        a,b = (root((n,k)) for k in pins)
        if a==b:
            skipped["already_linked"] += 1
            continue
        if not _option(space,n,face,width,xy):
            skipped["clearance"] += 1
            continue
        parent[a] = b
        space.added[face].append((n,sh.LineString(xy),width/2))
        result["reservations"].append(dict(net=n,terminals=pins,layer=face,
                                            width_mm=width,points_mm=[list(p) for p in xy]))
    result["skipped"] = dict(skipped)
    return result


def propose(snapshot, *, opens=(), exclude_nets=(), intent=None, trial_paths=None):
    """Screen a mutually compatible set on the exact staged board.

    'opens' carries prior routing feedback, not permission to remove copper.
    'exclude_nets' names hard routing exclusions such as controlled pairs.
    The report contains no executable edits. Retain the pure placement.
    """
    board = snapshot.board
    for field,names in (("opens",opens),("exclude_nets",exclude_nets)):
        if not isinstance(names,(list,tuple,set,frozenset)) or any(
                not isinstance(n,str) or not n or n not in board.nets for n in names):
            raise ValueError(field+" must list known net names")
    if intent is not None and not isinstance(intent,dict):
        raise ValueError("expected a board intent object")
    opens,exclude = set(opens),set(exclude_nets)
    result = dict(board_sha256=snapshot.saved.board_sha256,reservations=[],skipped={},
                  scope="Optional routes on a copy of this placement. No copper has been added.",
                  pending=["Verify width, current, impedance and pair intent.",
                           "Route remaining nets, refill and check connectivity and native DRC."])
    if snapshot.saved.artwork and not (board.tracks or board.vias or board.copper):
        from . import fixed_copper
        result.update(reason=fixed_copper.NEXT,fixed_copper=fixed_copper.inventory(snapshot.saved.artwork))
        return result
    if board.tracks or board.vias or board.copper:
        result["reason"] = "Use an unrouted copy. Leave the routed and protected copper intact."
        return result
    if not board.outline:
        result["reason"] = "A closed board outline is required."
        return result
    if board.rules.custom or board.rules.dru_rejected:
        result["pending"].append("Verify custom rules in the native editor.")
    view = access_guard.constrained(snapshot,access_guard.regions(intent))
    space = Space(view)
    planes = {z.net for z in board.zones}
    contacts = {l:[] for l in ("F.Cu","B.Cu")}
    work = []
    skipped = Counter()
    for net,lands in snapshot.pads.items():
        for _,g,layers in lands:
            if not g.is_empty:
                for layer in contacts:
                    if layer in layers:
                        contacts[layer].append((net,_nm(_point(g))))
        if trial_paths is not None or len(lands)!=2 or net not in board.nets:
            continue
        if net in planes or net in exclude:
            skipped["zone_or_exclusion"] += 1
            continue
        (u,left,fl),(v,right,fr) = lands
        groups = snapshot.connectivity["terminal_groups"].get(net,())
        if u.rsplit(".",1)[0]==v.rsplit(".",1)[0] or len(groups)!=2:
            skipped["same_package_or_joined"] += 1
            continue
        faces = sorted(set(fl)&set(fr)&contacts.keys())
        if not faces:
            skipped["no_shared_face"] += 1
            continue
        nc = board.rules.netclasses.get(board.nets[net].netclass)
        width = nc and nc.track_width
        if not width or not math.isfinite(width) or width<max(board.rules.track_min,1.e-6) or (
                _clearance(board,net)<=0 or width!=round(width,6)):
            skipped["unresolved_rules"] += 1
            continue
        if left.is_empty or right.is_empty:
            skipped["unresolved_contact"] += 1
            continue
        a,b = _point(left),_point(right)
        if a==b or not left.contains(sh.Point(a)) or not right.contains(sh.Point(b)):
            skipped["unresolved_contact"] += 1
            continue
        work.append((net not in opens,math.dist(a,b),net,[u,v],a,b,faces,width))

    if trial_paths is not None:
        return _carry(snapshot,trial_paths,contacts,space,exclude|planes,opens,result)
    # An explicitly reported open gets first use of a shared lane. Otherwise
    # a short local connection should not have to detour around a longer one.
    for nearby,_,net,pins,a,b,faces,width in sorted(work):
        options = []
        local = False
        for face in faces:
            if nearby and not _neighbors(_nm(a),_nm(b),(p for n,p in contacts[face] if n!=net)):
                continue
            local = True
            for points in _paths(a,b):
                if _option(space,net,face,width,points):
                    length = sh.LineString(points).length
                    options.append((length,len(points),face,points))
            if not options and not nearby:
                for points in _detours(space,net,face,width,a,b):
                    if _option(space,net,face,width,points):
                        options.append((sh.LineString(points).length,len(points),face,points))
                direct = Track("",net,face,width,a,b)
                obstruction = space.room(direct)[1] if not options else None
                if obstruction and obstruction.get("kind")=="pad":
                    # Only reported opens pay for a free-angle path through
                    # the remaining channel. Retain all earlier reservations.
                    from .path_search import _detour
                    points = _detour(space,net,face,width,a,b)
                    if points:
                        options.append((sh.LineString(points).length,len(points),face,points))
            # Per-net spatial indices include most of the board. Release
            # them once the last elbow on this net has been tested.
            space.trees.pop((net,face),None)
        if not options:
            skipped["blocked" if local else "not_neighbors"] += 1
            continue
        _,_,face,points = min(options)
        space.added[face].append((net,sh.LineString(points),width/2))
        result["reservations"].append(dict(net=net,terminals=pins,layer=face,
                                          width_mm=width,points_mm=[list(p) for p in points]))
    result["skipped"] = dict(skipped)
    return result
