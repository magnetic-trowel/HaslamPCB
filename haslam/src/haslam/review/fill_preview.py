# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Trace changes in return connectivity under a tentative cut, before refilling."""
from collections import defaultdict
from itertools import count
import shapely as sh

from .dc import _finite_joins
from .distribute import _ZONE_WEB
from .fills import _areas


class _Paths:
    """Rebuild only the displaced nets. A shared index joins plated layers."""
    def __init__(self):
        self.parent = {}
        self.shapes = defaultdict(list)

    def root(self, k):
        self.parent.setdefault(k,k)
        while k!=self.parent[k]:
            self.parent[k] = self.parent[self.parent[k]]
            k = self.parent[k]
        return k

    def add(self, layer, net, shape, node):
        if not shape.is_empty:
            self.shapes[layer,net].append((shape,node))

    def join(self):
        for group in self.shapes.values():
            geometry,nodes = zip(*group)
            pairs = [(i,j) for i,j in sh.STRtree(geometry).query(geometry,predicate="intersects").T if i<j]
            for i,j,barrier in _finite_joins(geometry,pairs):
                if barrier is None:
                    self.parent[self.root(nodes[i])] = self.root(nodes[j])


def _open(g, web):
    if web<=0:
        return g
    return g.buffer(-web/2,quad_segs=6).buffer(web/2,quad_segs=6)


def preview(s, items, old, affected, gaps, edge, limit):
    """Report separated pads on a new approximation to the saved copper.

    Keep the *actual* fill as starting support. Remove displaced copper
    across all edits simultaneously. New solid-pour proposals can restore
    paths, but never count their uncut outline as a conductor. An opening
    by the zone's declared web simulates the loss of a narrow sliver.
    No guess at a pad's new thermal pattern, island removal, or clipping
    for custom rules can prove that a path will survive native refill.
    """
    paths = _Paths()
    fresh = count(-1,-1)
    zones = {z.uuid:z for z in s.board.zones}
    saved = {id(p) for row in s.saved.layers for p in row.polygons}
    new_ids = {}
    rules = s.board.rules
    if edge is not None:
        edge = edge.buffer(-rules.edge_clearance)
    if any(s.zones.get(n,set()) - {"saved_unverified"} for n in affected):
        raise ValueError("saved fill not available")
    for layer in s.z:
        rows = s._shapes.get(layer,())
        solids = []
        for n,g,u in rows:
            if id(g) in saved or id(g) in old:
                continue
            if n in affected:
                paths.add(layer,n,g,u)
            solids.append((n,g,s._local_gap.get(id(g),0.)))
        # Strokes and barrels displace foreign zones, even if they run on
        # another net in the same request.
        additions = []
        for item in items.get(layer,()):
            if item.pour:
                continue
            g = item.spine.buffer(item.width/2,quad_segs=12)
            additions.append((item.net,g,0.))
            if item.drill:
                hole = item.spine.buffer(item.drill/2)
                additions.append((item.net,hole,rules.hole_clearance))
            if item.net in affected:
                if item.drill:
                    g = g.difference(hole)
                node = new_ids.setdefault(id(item),next(fresh))
                paths.add(layer,item.net,g,node)
        # New zones take priority in reverse drawing order. Their active
        # copper must fit all solid obstacles and the minimum web.
        upper = []
        def clear(region,net,gap,others):
            cuts = []
            for other,g,required in others:
                if other==net:
                    continue
                space = max(gap,gaps.get(net,0.),gaps.get(other,0.),required)
                if not g.is_empty and region.distance(g)<=space:
                    cuts.append(g.buffer(space,quad_segs=8))
            return region.difference(sh.union_all(cuts)) if cuts else region
        for a in reversed(items.get(layer,())):
            if not a.pour:
                continue
            geom = a.spine.intersection(edge) if edge is not None else a.spine
            block = [("",q,rules.hole_clearance) for q in s._holes]
            block.extend((n,q,rules.hole_clearance) for n,q in s._plated.get(layer,()))
            block.extend(("",k.outline,0.) for k in s.board.keepouts if k.copperpour and layer in k.layers)
            p = _open(clear(geom,a.net,a.gap,[*solids,*additions,*upper,*block]),_ZONE_WEB)
            upper.append((a.net,p,a.gap))
            if a.net in affected:
                for g in _areas(p):
                    paths.add(layer,a.net,g,next(fresh))
        for row in s.saved.layers:
            if row.net not in affected or row.layer!=layer:
                continue
            settings = zones[row.zone]
            for part in row.polygons:
                left = clear(part,row.net,settings.clearance,[*additions,*upper])
                if left is not part and not left.equals(part):
                    left = _open(left,settings.min_thickness)
                for g in _areas(left):
                    paths.add(layer,row.net,g,next(fresh))
    paths.join()
    splits = []
    for net in sorted(affected):
        groups = defaultdict(lambda:defaultdict(list))
        for pad,node in s._terminals.get(net,()):
            groups[s._root(node)][paths.root(node)].append(pad)
        for split in groups.values():
            if len(split)>1:
                parts = sorted((sorted(v) for v in split.values()),key=lambda v:(len(v),v))
                splits.append(dict(net=net,groups=len(parts),examples=[v[:limit or None] for v in parts[:limit or None]]))
    return dict(model="Cut saved fill, open at its minimum web, add clipped proposed pours in priority order",
                affected=sorted(affected),split_count=len(splits),splits=splits[:limit or None],
                scope="Advisory only. Missing growth, thermal patterns, "
                "custom rule and island handling can change the result. Refill and check saved copper.")
