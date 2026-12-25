# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Where a pad can be reached by copper at all: the geometry behind the `pad_unreachable` finding.

KiCad lets a part stand in a rule area that forbids only tracks and vias, and on the far side of a
Margin line, but no track can then end on its pads: the net stays open whatever the router does.
The board's own copper decides it, with no weight:

- On each copper layer the centre line of the narrowest legal track (w wide) stays w / 2 out of every
  rule area that forbids tracks there, and w / 2 + the edge clearance off every Margin shape. What is
  left of the outline is the layer's free region; it falls into pieces.
- Pieces of different layers are one component where a via fits in both. Rule areas can divide a board
  into regions on purpose (an isolation gap, a panel: haslam.place.barriers): the largest component and
  every other of at least barriers.MIN_REGION_SHARE is board to use. What a Margin shape cuts off
  a region (the strip between it and the board edge) is not, unless the parts do not fit without it (a
  line through the middle: then the line itself is no border either), nor is a sliver between areas.
- A pad is reachable when its copper meets, on a layer it has, a piece its net can use, or a zone
  of its own net (its outline less the areas that forbid fills). Pads of a part that touch and
  share a net are one conductor: one of them is enough.
- A net can use those components, and any other one a locked pad of the net sits in. That a net's pads all
  lie in the same region is not decided here (barriers prices the nets that cross).
- Nets with a single conductor on the board need no track.

Not claimed reachable: a via inside a small surface-mount pad (the routers do not place one), and
pours the flow may add later. An exposed pad (haslam.route.thermal_vias takes vias in it) is, where the
rule area lets a via pass and the track leaves on another layer. Areas a movable footprint owns
move with it: haslam.place.exact judges them pair by pair.
"""
import shapely
from shapely.geometry import box

from haslam.board import transform

from .barriers import CAPACITY, MIN_REGION_SHARE

TOUCH = 1e-6         # mm: numerical slack of "meets"
EP_RATIO = 2.0       # haslam.route.thermal_vias.EP_RATIO: an exposed pad against the part's next-largest pad


def _cu_layers(board):
    return [n for n in (board.layers or {}) if n.endswith(".Cu")] or ["F.Cu", "B.Cu"]


def area_layers(ko, cu):
    """The copper layers a rule area applies to (no layers at all: every one)."""
    ly = set(ko.layers or ())
    if not ly or "*.Cu" in ly:
        return set(cu)
    out = {c for c in cu if c in ly}
    if "F&B.Cu" in ly:
        out |= {c for c in cu if c in ("F.Cu", "B.Cu")}
    return out


def pad_layers(pd, side, cu):
    """The copper layers a pad has copper on."""
    if pd.kind == "thru_hole" or (pd.drill and pd.kind != "np_thru_hole"):
        return list(cu)
    ly = set(pd.layers or ())
    if "*.Cu" in ly:
        return list(cu)
    if "F&B.Cu" in ly:
        ly |= {"F.Cu", "B.Cu"}
    if not ly:
        ly = {"F.Cu" if side == "F" else "B.Cu"}
    return [c for c in cu if c in ly]


def track_width(board):
    """The narrowest track the board allows (its minimum, else its Default class's width; 0, the
    most permissive, when it states neither)."""
    r = getattr(board, "rules", None)
    nc = (getattr(r, "netclasses", None) or {}).get("Default") if r is not None else None
    return float(getattr(r, "track_min", 0.0) or getattr(nc, "track_width", 0.0) or 0.0)


def via_diameter(board):
    r = getattr(board, "rules", None)
    nc = (getattr(r, "netclasses", None) or {}).get("Default") if r is not None else None
    return float(getattr(r, "via_min", 0.0) or getattr(nc, "via_diameter", 0.0) or 0.0)


def _polys(g):
    return [q for q in getattr(g, "geoms", [g]) if q.geom_type == "Polygon" and q.area > 0]


def conductors(fp, cu):
    """A footprint's pads with a net, grouped into conductors: [(net, [pad index])]. Pads of one net
    whose copper touches on a common layer, or that the part bonds inside (jumper pad groups), are one."""
    from .legalize import pad_shape
    out = []
    bonded = [set(g) for g in fp.jumpers or []]
    num = [pd.number for pd in fp.pads]
    by_net = {}
    for k, pd in enumerate(fp.pads):
        ly = set(pad_layers(pd, fp.side, cu)) if pd.net and pd.kind != "np_thru_hole" else ()
        if ly:
            by_net.setdefault(pd.net, []).append((k, pad_shape(pd), ly))
    for net, ps in by_net.items():
        groups = []
        for k, g, ly in ps:
            hit = [q for q in groups if any((ly & l2 and g.intersects(g2)) or
                                            any(num[k] in b and num[k2] in b for b in bonded) for k2, g2, l2 in q)]
            new = [(k, g, ly)] + [m for q in hit for m in q]
            groups = [q for q in groups if q not in hit] + [new]
        out += [(net, sorted(k for k, _, _ in q)) for q in groups]
    return out


def exposed_pad(fp):
    """Index of the part's exposed pad: a surface-mount pad at least EP_RATIO x the next largest."""
    a = sorted(((pd.size[0] * pd.size[1], -k) for k, pd in enumerate(fp.pads) if pd.net), reverse=True)
    if len(a) < 2 or a[0][0] < EP_RATIO * a[1][0] or fp.pads[-a[0][1]].drill:
        return None
    return -a[0][1]


class Reach:
    """The free regions of a board and what each net can use of them. `on` is False (and no
    region is computed) on a board without a track-forbidding rule area or a Margin shape."""

    def __init__(self, P):
        board = P.board
        self.cu = cu = _cu_layers(board)
        owner = {p.uuid: p for p in P.parts}
        areas = []
        if P.is_error("items_not_allowed"):
            for ko in board.keepouts or []:
                own = owner.get(ko.footprint) if ko.footprint else None
                if ko.outline is None or ko.outline.is_empty or not ko.tracks:
                    continue
                if own is None or not own.movable:
                    areas.append((ko, area_layers(ko, cu)))
        self.areas = [(ko, ls) for ko, ls in areas if ls]
        margin = getattr(P, "margin_edges", None)
        w, d = track_width(board), via_diameter(board)
        self.w = w
        self.on = bool(self.areas) or margin is not None
        self._conductors(P)
        if not self.on:
            return
        e = float(P.edge_clearance or 0.0)
        out = P.outline
        if not any(o.area > 0 for o in board.outline or []):
            # no outline in the file (P.outline is a stand-in): only the areas and Margin shapes bound copper
            bs = [out.bounds] + [ko.outline.bounds for ko, _ in self.areas] + ([margin.bounds] if margin is not None else []) + \
                [(q.x, q.y, q.x, q.y) for p in P.parts for q in p.fp.pads]
            pad = max(1.0, w + d + e)
            out = box(min(b[0] for b in bs) - pad, min(b[1] for b in bs) - pad,
                      max(b[2] for b in bs) + pad, max(b[3] for b in bs) + pad)

        def free(gs, r):
            gs = [g.buffer(r) for g in gs if g is not None]
            if margin is not None:
                gs.append(margin.buffer(e + r))
            return out.difference(shapely.union_all(gs)) if gs else out
        self.free = {l: free(self._walls(l), w / 2) for l in cu}
        no_via = [ko.outline for ko in board.keepouts or [] if ko.vias and area_layers(ko, cu)
                  and (not ko.footprint or (ko.footprint in owner and not owner[ko.footprint].movable))]
        self.via_ok = free(no_via, d / 2)
        self.nofill = {l: [ko.outline for ko in board.keepouts or [] if ko.copperpour and l in area_layers(ko, cu)
                           and not ko.footprint] for l in cu}
        # the regions rule areas alone leave: each one's largest piece inside the Margin shapes is board to
        # use, the pieces those shapes cut off it are not
        self.comps = self._components(self.free)
        whole = self.comps
        if margin is not None:
            whole = self._components({l: shapely.union_all([g, margin.buffer(e + w / 2).intersection(out)])
                                      for l, g in self.free.items()})
        size = lambda c: sum(g.area for g in c.values())  # noqa: E731
        total = sum(size(c) for c in whole)
        top = lambda c: max(g.area for g in c.values())  # noqa: E731
        self.open, cut, whole_of = set(), [], {}
        for n, c in enumerate(whole):
            if n and size(c) < MIN_REGION_SHARE * total:
                continue
            inside = [k for k, q in enumerate(self.comps) if any(l in c and g.representative_point().within(c[l])
                                                                 for l, g in q.items())]
            main = shapely.union_all([g for k in inside[:1] for g in self.comps[k].values()])
            for k in inside:
                whole_of[k] = n
                # over or under the region's largest piece: another layer of it, not cut off by the line
                flat = shapely.union_all(list(self.comps[k].values()))
                if flat.intersection(main).area > 0.5 * flat.area:
                    self.open.add(k)
                else:
                    cut.append(k)
        # a line through the middle leaves pieces the board needs: the largest open until the parts fit
        split = set()
        need = [0.0, 0.0]
        for p in P.parts:
            if p.fp.on_board or p.movable:
                need[0 if p.s > 0 else 1] += p.area
        for k in sorted(cut):
            if CAPACITY * sum(top(self.comps[q]) for q in self.open) >= max(need):
                break
            self.open.add(k)
            if size(self.comps[k]) >= MIN_REGION_SHARE * size(whole[whole_of[k]]):
                split.add(whole_of[k])              # not just a strip along the edge
        # such a line is no border of the board the parts need, and nothing here says which side of it a pad on
        # it belongs to: its own band is open too (the edge check judges copper on the line itself)
        for n in sorted(split):
            band = {}
            for l, g in whole[n].items():
                here = [self.comps[k][l] for k in self.open if whole_of.get(k) == n and l in self.comps[k]]
                b = [q for q in _polys(g.difference(shapely.union_all([self.free[l]] + self._walls(l, w / 2))))
                     if sum(any(q.distance(h) <= TOUCH for h in _polys(x)) for x in here) > 1]
                if b:
                    band[l] = shapely.union_all(b)
            if band:
                self.open.add(len(self.comps))
                self.comps.append(band)
        self._nets(P)
        self._cache = {}

    def _walls(self, l, r=0.0):
        """The areas that forbid tracks on layer l, grown by r."""
        return [ko.outline.buffer(r) if r else ko.outline for ko, ls in self.areas if l in ls]

    # -------------------------------------------------------------- components
    def _components(self, free):
        nodes = [(l, g) for l in self.cu for g in _polys(free[l])]
        up = list(range(len(nodes)))

        def root(a):
            while up[a] != a:
                up[a] = up[up[a]]
                a = up[a]
            return a
        for a, (la, ga) in enumerate(nodes):
            via = None
            for b in range(a):
                lb, gb = nodes[b]
                if la == lb or root(a) == root(b) or not ga.intersects(gb):
                    continue
                if via is None:
                    via = ga.intersection(self.via_ok)
                if via.intersection(gb).area > 0:
                    up[root(a)] = root(b)
        comps = {}
        for a, (l, g) in enumerate(nodes):
            comps.setdefault(root(a), {}).setdefault(l, []).append(g)
        # largest first; ties by position, so the order is the file's no more
        return sorted(({l: shapely.union_all(gs) for l, gs in c.items()} for c in comps.values()),
                      key=lambda c: (-sum(g.area for g in c.values()), min(g.bounds for g in c.values())))

    def _conductors(self, P):
        self.groups = {p.i: conductors(p.fp, self.cu) for p in P.parts}
        count = {}
        for gs in self.groups.values():
            for net, _ in gs:
                count[net] = count.get(net, 0) + 1
        self.wired = {n for n, c in count.items() if c > 1}

    def _nets(self, P):
        self.use = {n: set(self.open) for n in self.wired}
        for p in P.parts:
            if p.movable or not p.fp.on_board:
                continue
            for net, ks in self.groups[p.i]:
                if net not in self.use or len(self.use[net]) == len(self.comps):
                    continue
                gs = self._copper(p.fp, ks, (p.x0, p.y0, p.rot0, p.side))
                self.use[net] |= {c for c, q in enumerate(self.comps)
                                  if any(l in q and g.distance(q[l]) <= TOUCH for l, g in gs)}
        self.zones = {}
        for z in P.board.zones or []:
            if z.net and not z.footprint and z.outline is not None and not z.outline.is_empty:
                for l in self.cu:
                    if l in z.layers or "*.Cu" in z.layers:
                        g = z.outline.difference(shapely.union_all(self.nofill[l])) if self.nofill[l] else z.outline
                        self.zones.setdefault((z.net, l), []).append(g)

    def region(self, net, layer):
        """What a pad of `net` on `layer` must meet: the free pieces the net can use and its zones."""
        key = (frozenset(self.use.get(net, ())), net if (net, layer) in self.zones else "", layer)
        if key not in self._cache:
            gs = [self.comps[c][layer] for c in key[0] if layer in self.comps[c]] + self.zones.get((net, layer), [])
            g = shapely.union_all(gs) if gs else shapely.Polygon()
            shapely.prepare(g)
            self._cache[key] = g
        return self._cache[key]

    def _copper(self, fp, ks, pose, placed=None):
        """[(layer, board geometry)] of a conductor's pads at a pose (`placed`: the exact check's pads
        there, [(geometry, pad index, pad)], one per pad in order)."""
        from .legalize import pad_shape
        out = []
        for k in ks:
            pd = fp.pads[k]
            for l in pad_layers(pd, fp.side, self.cu):
                own = bool(pd.layer_shapes)           # a padstack: `placed` holds one side's copper
                out.append((l, placed[k][0] if placed is not None and not own else
                            transform.place_geom(pad_shape(pd, l), *pose)))
        return out

    def _under_vias(self, net, l):
        """Where a via in a pad on layer l comes up: a via fits, and another layer's track reaches it."""
        key = ("via", frozenset(self.use.get(net, ())), l)
        if key not in self._cache:
            gs = [self.comps[c][m] for c in self.use.get(net, ()) for m in self.comps[c] if m != l]
            self._cache[key] = shapely.union_all(gs).intersection(self.via_ok) if gs else shapely.Polygon()
        return self._cache[key]

    # -------------------------------------------------------------- one part
    def unreachable(self, p, pose, skip=(), placed=None):
        """Conductors of part p that nothing can reach at `pose`: [(net, pad number)]."""
        out = []
        ep = exposed_pad(p.fp)
        for net, ks in self.groups[p.i]:
            if net not in self.wired or any(k in skip for k in ks):
                continue
            cu = self._copper(p.fp, ks, pose, placed)
            if any(g.distance(self.region(net, l)) <= TOUCH for l, g in cu):
                continue
            if ep in ks and any(g.intersects(self._under_vias(net, l)) for l, g in cu):
                continue
            out.append((net, p.fp.pads[ks[0]].number))
        return out

    def pads_under(self, p, pose, ko, geom, placed=None):
        """A conductor of part p whose copper lies wholly under a rule area at `geom` on every layer it
        has, so that no track of width w can end on it (areas that move with a footprint): its pad
        number, or None."""
        ls = area_layers(ko, self.cu)
        if not ls:
            return None
        grown = geom.buffer(self.w / 2)
        for net, ks in self.groups[p.i]:
            if net in self.wired and all(l in ls and grown.covers(g) for l, g in self._copper(p.fp, ks, pose, placed)):
                return p.fp.pads[ks[0]].number
        return None

    def pieces(self, p, g, skip=()):
        """The grid's form of the same rule: [(library rectangle, region key, growth in mm)], one per
        conductor. A square of side 2 h centred on a pad, h the pad's half-width rounded down,
        must lie in the pad's region grown by 2 h: along a straight border exactly the poses at which a
        track's end can sit on a round pad of that width. The square gives the annealer a cost that
        falls as the pad comes out. The pad taken is the conductor's widest."""
        out = []
        ep = exposed_pad(p.fp)
        for net, ks in self.groups[p.i]:
            if net not in self.wired or any(k in skip for k in ks):
                continue
            size = {k: min(p.fp.pads[k].size) for k in ks}
            # a drilled pad first (it can be left on every layer), then the widest
            k = max(ks, key=lambda q: (len(pad_layers(p.fp.pads[q], p.fp.side, self.cu)), size[q], -q))
            pd = p.fp.pads[k]
            n = max(1, int(size[k] / 2 / g + 1e-9))
            h = 2 ** (n.bit_length() - 1) * g        # rounded down to a power of two: few tables
            ls = tuple(pad_layers(pd, p.fp.side, self.cu))
            key = (frozenset(self.use[net]), tuple(net for l in ls if (net, l) in self.zones)[:1], ls, k == ep)
            u, v = pd.lx, pd.ly
            if pd.offset and pd.shape != "custom":
                c, s = transform.cos_sin(pd.lrot)
                u, v = u + pd.offset[0] * c + pd.offset[1] * s, v - pd.offset[0] * s + pd.offset[1] * c
            out.append(((u - h, v - h, u + h, v + h), (key, round(h, 4)), net))
        return out

    def table_geom(self, piece_key, net):
        """Region a piece with this key must lie in."""
        (_, _, ls, ep), h = piece_key
        gs = [self.region(net, l) for l in ls] + ([self._under_vias(net, l) for l in ls] if ep else [])
        return shapely.union_all(gs).buffer(2 * h)

