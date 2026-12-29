# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Open short parallel paths through the free side of an existing route.

Reserve narrow thermal exits and the contacts to a return plane before
borrowing room. The proposed zone must span both electrodes on a single
printable region, including after space reserved by earlier proposals.
"""
from collections import defaultdict
from functools import lru_cache
from types import SimpleNamespace
import math

import shapely as sh

from haslam.materials import RHO_CU_OHM_MM
from haslam.route.arcs import track_coords
from . import commutate
from . import distribute as D
from . import reinforce as R
from .copper_overlay import _blocks
from .fill_preview import _open
from .guarded import _masks
from .probe import _clearance


def _electrodes(snapshot,n,states):
    """Unique terminal pairs. A plated pad can use either outer face."""
    seen = set()
    for state in states:
        for l,p,q,share in R._contacts(snapshot,n,state):
            if l not in ("F.Cu","B.Cu"):
                continue
            a,b = sorted((p.centroid.coords[0],q.centroid.coords[0]))
            if (l,a,b) not in seen and a!=b:
                seen.add((l,a,b))
                yield l,p,q,share


def _parts(region,own,margin):
    body = _open(region,D._ZONE_WEB)
    for part in D._areas(body):
        if part.intersection(own).area<D._ZONE_WEB**2 or part.difference(own).area<D._ZONE_WEB**2:
            continue
        for piece in D._zone_parts(part.simplify(margin).intersection(region))[0]:
            yield piece


def _aperture(view,n,layer,desired,blocked,movable,claims,gap,margin):
    """Clip against exact-layer obstacles. Clip plane apertures cumulatively."""
    if view.board.outline:
        edge = sh.union_all(view.board.outline).buffer(-view.board.rules.edge_clearance-margin)
        desired = desired.intersection(edge)
    obstacles = list(blocked)
    own = []
    planes = []
    for other,g,extra in _blocks(view,layer):
        if n==other:
            own.append(g)
            continue
        clearance = max(gap[n],gap.get(other,0.),extra)+2*margin
        if not sh.dwithin(desired,g,clearance):
            continue
        if id(g) in movable:
            planes.append((other,g,movable[id(g)]))
            continue
        obstacles.append(D._halo(g,clearance))
    for other,g in claims.items():
        if other!=n:
            obstacles.append(D._halo(g,max(gap[n],gap[other])+2*margin))
    if obstacles:
        desired = desired.difference(sh.union_all(obstacles))
    for other,plane,settings in planes:
        # Keep each contact and the declared web on the original return.
        space = max(gap[n],gap[other],settings.clearance)+settings.min_thickness/2+margin
        pins = [g for net,g,_ in view._shapes[layer] if net==other and id(g) not in movable
                and g.intersects(plane) and sh.dwithin(g,desired,space)]
        if pins:
            desired = desired.difference(D._halo(sh.union_all(pins),space))
        cut = sh.union_all([desired,*(g for k,g in claims.items() if k!=other)])
        left = plane.difference(D._halo(cut,space))
        if left.is_empty or left.geom_type!="Polygon":
            desired = desired.difference(D._halo(plane,space))
    return desired,sh.union_all(own)


def expand(snapshot,view,trial,editable,compact,rows,*,bridges=True):
    """Try centerline-independent local growth and plated-pad shortcuts."""
    zones = {z.uuid:z for z in view.board.zones}
    movable = {id(p):zones[row.zone] for row in snapshot.saved.layers
               if row.net in editable-compact and row.status=="saved_unverified"
               for p in row.polygons if row.zone in zones}
    guard = commutate._relief_regions(snapshot) if snapshot.saved.layers else {}
    gap = {n:_clearance(view.board,n) for n in set(view.board.nets)|set(editable)|{""}}
    margin = max(D._ZONE_WEB/32,view.board.rules.max_error)

    def quiet(n,l):
        names = rows[n][0].get("protected")
        if names:
            mask = _masks(snapshot,names,SimpleNamespace(tol=margin))
            if l in mask:
                return [mask[l]]
        return []
    claims = defaultdict(dict)
    prior = defaultdict(dict)
    for z in trial["request"]["geometry"]["pours"]:
        prior[z["layer"]].setdefault(z["net"],[]).append(sh.Polygon(z["ring"]))
    for layer,groups in prior.items():
        for n,parts in groups.items():
            groups[n] = sh.union_all(parts)

    @lru_cache(None)
    def occupied(n,l):
        # An unrestricted low-priority corridor can erase a perfectly good
        # return already reserved by the parent, including on another rail.
        return ([g for _,g in guard.get(l,())] +
                [D._halo(g,max(gap[k],gap[n])+2*margin) for k,g in prior[l].items() if k!=n])

    flare = False
    additions = []
    # One additional rail per trial keeps the intervention interpretable.
    # Start with the most expensive residual path lacking a saved pour.
    priority = (n for n in rows if n not in compact and not snapshot.fills.get(n))
    focus = min(priority,key=lambda n:(-rows[n][0]["parent_W"],n),default=None)
    spans = []
    for n in rows:
        if n in compact:
            if trial.get("branch",{}).get("net")!=n or trial["kind"]=="branch-vias":
                continue
            for l in snapshot.z:
                if not snapshot._strokes.get((n,l)):
                    continue
                hull = sh.union_all([g for k,g,_ in snapshot._shapes.get(l,()) if k==n]).convex_hull
                spread = rows[n][0].get("spread")
                if spread:
                    # Minimize I²ρL/(wt) + qLw per supported centerline.
                    # The hull, victim reserve and real local clearances
                    # still bound this initial electrical width.
                    width = math.sqrt(RHO_CU_OHM_MM*spread/view.thickness[l])
                    routes = [sh.LineString(track_coords(t)) for t,_ in snapshot._strokes[n,l]]
                    hull = hull.intersection(sh.union_all(routes).buffer(width/2))
                free,own = _aperture(view,n,l,hull,[g for _,g in guard.get(l,())]+quiet(n,l),{},claims[l],gap,margin)
                pieces = list(_parts(free,own,margin))
                if pieces:
                    claims[l][n] = sh.union_all(pieces)
                    flare = True
            continue
        if n!=focus:
            continue
        pairs = list(_electrodes(snapshot,n,rows[n]))
        faces = {l:sh.union_all([g for k,g,_ in snapshot._shapes[l] if k==n]) for l in ("F.Cu","B.Cu")}
        for l,p,q,share in pairs if bridges else ():
            other = "B.Cu" if l=="F.Cu" else "F.Cu"
            if other not in view.z:
                continue
            # A wing starts at an existing plated access. Its distal end
            # must earn an active contact to the opposite sheet.
            a,b = [g.intersection(faces[other]).area>=D._ZONE_WEB**2 for g in (p,q)]
            if a==b:
                continue
            src,dst = (p,q) if a else (q,p)
            line = sh.LineString([src.centroid,dst.centroid])
            width = math.sqrt(line.length*math.sqrt(min(src.area,dst.area))*share)
            for half in (width,width/2):
                free,own = _aperture(view,n,other,line.buffer(half,quad_segs=5),
                                     occupied(n,other),movable,claims[other],gap,margin)
                added = []
                for patch in D._areas(free):
                    if not all(patch.intersection(g).area>=D._ZONE_WEB**2 for g in (src,dst)):
                        continue
                    added.extend(_parts(patch,own,margin))
                if added:
                    wing = sh.union_all(added)
                    if wing.difference(own).area >= D._ZONE_WEB**2:
                        claims[other][n] = sh.union_all([claims[other].get(n,sh.Polygon()),wing])
                        spans.append((n,wing,src.centroid,dst.centroid))
                    break
        for l,p,q,share in pairs:
            span = sh.LineString([p.centroid,q.centroid])
            terminal = math.sqrt(min(p.area,q.area))*share
            radius = max(span.length/2,math.sqrt(span.length*terminal))
            if radius < D._ZONE_WEB/2:
                continue
            for half in (radius,radius/2):
                target = span.buffer(half,quad_segs=5)
                free,own = _aperture(view,n,l,target,occupied(n,l),movable,claims[l],gap,margin)
                found = False
                for g in D._areas(free):
                    if not all(g.intersection(pad).area>=D._ZONE_WEB**2 for pad in (p,q)):
                        continue
                    pieces = list(_parts(g,own,margin))
                    if pieces:
                        claims[l][n] = sh.union_all([claims[l].get(n,sh.Polygon()),*pieces])
                        found = True
                if found:
                    break
    for layer,allocated in claims.items():
        for n,region in allocated.items():
            for piece in D._zone_parts(region)[0]:
                additions.append(dict(net=n,layer=layer,board_clearance=True,
                                      ring=[list(p) for p in piece.exterior.coords[:-1]]))
    if not additions:
        return []
    # Same-net overlap can leave an entire lower-priority KiCad zone
    # without saved fill. Emit each net once, preserving real holes.
    grouped = defaultdict(list)
    for row in trial["request"]["geometry"]["pours"] + additions:
        grouped[row["net"],row["layer"]].append(sh.Polygon(row["ring"]))
    merged = []
    for (n,l),parts in grouped.items():
        region = sh.union_all(parts)
        for piece in D._zone_parts(region)[0]:
            merged.append(dict(net=n,layer=l,board_clearance=True,
                              ring=[list(p) for p in piece.exterior.coords[:-1]]))
    trial["request"]["geometry"]["pours"] = merged
    trial["nets"] = sorted(set(trial["nets"])|{p["net"] for p in additions})
    if flare:
        trial["kind"] = "branch-flare"
    trial["added_corridors"] = len(additions)
    return spans


def fed(spans,vias):
    """A second-face path needs paid access beyond its existing terminal."""
    for net,region,a,b in spans:
        points = [sh.Point(v["at"]) for v in vias if v["net"]==net]
        if not any(region.covers(p) and p.distance(b)<p.distance(a) for p in points):
            return False
    return True
