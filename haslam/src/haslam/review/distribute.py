# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Propose additive copper distributions around solved paths.

Only explicitly loaded nets can grow. The editor must recheck native fills,
clearances, mating, AC, return paths and thermal relief on a separate board.
"""
from collections import defaultdict
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache
import math

import shapely as sh

from haslam.materials import RHO_CU_OHM_MM
from haslam.route.arcs import track_coords
from .fills import _areas
from . import copper_reuse as memo
from .probe import _clearance
from .refine import _corners
from .summary import digest


# Defaults on a new ZONE in the campaign writer. The PCB's rules can be
# stricter. An external editor may create a different effective shape.
_ZONE_GAP = .5
_ZONE_WEB = .25
_GRID = 1.e-6  # mm, KiCad's coordinate precision

_unions = ContextVar("proposal_unions",default=None)


@contextmanager
def reuse_unions():
    """Share identical obstacle queries across alternatives on one board.

    Immutable Shapely geometries, their order and precision are the key.
    A displaced plane or added branch therefore misses even on the same net.
    Release all temporary polygons before the next request.
    """
    @lru_cache(maxsize=512)
    def merge(shapes,precision):
        return sh.union_all(shapes)
    token = _unions.set(merge)
    try:
        with memo.session():
            yield
    finally:
        _unions.reset(token)
        merge.cache_clear()


def _union(items):
    merge = _unions.get()
    if merge is None or len(items)<2:
        return sh.union_all(items)
    return merge(tuple(items),tuple(sh.get_precision(items)))


def infer_compact(snapshot, loads):
    """Return hypotheses, with pin and topology evidence, never requirements.

    Inspect these only when the user has not declared switching nets. A label
    such as SW1 on a keyboard is insufficient. Unknown parts may be missed.
    """
    from haslam.circuit.netlist import Netlist
    from .suggest import _survey, _SW

    nl = Netlist.from_board(snapshot.board)
    hints = defaultdict(set)
    for h in _survey(snapshot, nl, {}).get("hypotheses", ()):
        net = h.get("switch")
        if net in loads and (h.get("inductors") or h["kind"] == "discrete_commutation"):
            refs = {r for _, a, b in h["path"] for r in (a, b)}
            refs.update(h.get("inductors", []))
            hints[net].add(f'possible {h["kind"]} through {", ".join(sorted(refs))}')
    for net in nl.nets.keys() & loads.keys():
        parts = [nl.parts[r] for r in nl.nets[net].refs if "dnp" not in nl.parts[r].attrs]
        # Bootstrap return of a half bridge, including designs without a
        # local inductor. A VS pin alone is often an ordinary supply.
        switches = sorted(p.ref for p in parts if p.prefix == "Q" and len(p.nets) >= 3)
        if len(switches)>=2:
            for p in parts:
                if p.prefix not in ("U","IC"):
                    continue
                fn = {pin.fn:pin.net for pin in p.active_pins()}
                for low, high, bias, node in (("LO","HO","VB","VS"), ("LO","HO","HB","HS"),
                                               ("LGATE","UGATE","BOOT","PHASE")):
                    terminals = {fn.get(k) for k in (low, high, bias, node)}
                    if fn.get(node)!=net or None in terminals or len(terminals)!=4:
                        continue
                    bootstrap = sorted(c.ref for c in parts if c.prefix=="C" and c.nets=={net,fn[bias]})
                    if bootstrap:
                        refs = ", ".join([p.ref+"."+node,*switches,*bootstrap])
                        hints[net].add(f"possible half bridge through {refs}")
        inductors = [p.ref for p in parts if p.prefix == "L" and len(p.nets) == 2]
        if not inductors:
            continue
        diodes = [p.ref for p in parts if p.prefix == "D" and len(p.nets) == 2 and
                  {x.fn for x in p.active_pins()} == {"A", "K"}]
        for part in parts:
            if part.prefix not in ("U", "IC"):
                continue
            for pin in part.active_pins():
                if pin.net != net:
                    continue
                evidence = {pin.label, *inductors}
                if pin.fn in ("OUT", "OUTPUT") and diodes:
                    evidence.update(diodes)
                elif not _SW.fullmatch(pin.fn):
                    continue
                hints[net].add(f'possible switching path through {", ".join(sorted(evidence))}')
    return {n: sorted(hints[n]) for n in sorted(hints)}


def _controls(loads, pitch, fixed, compact, targets, limit):
    def names(items):
        return isinstance(items, (list, tuple, set, frozenset, dict)) and all(
            isinstance(n, str) and n for n in items)
    if not isinstance(loads, dict) or not loads or not names(loads):
        raise ValueError("provide loads keyed by net")
    if type(pitch) not in (int, float) or not math.isfinite(pitch) or pitch <= 0:
        raise ValueError("pitch must be positive and finite")
    if not names(fixed) or not names(compact) or isinstance(fixed, dict) or isinstance(compact, dict):
        raise ValueError("fixed and compact must list net names")
    if targets is not None and (not names(targets) or isinstance(targets, dict) or not targets or set(targets)-loads.keys()):
        raise ValueError("targets must name loaded nets")
    if limit is not None and (type(limit) is not int or limit < 1):
        raise ValueError("limit must be a positive integer")


def _profile(snapshot, net, loads, pitch, base=None):
    """Use local dissipation to focus growth on electrically active branches."""
    if base is None:
        base = snapshot.solve(net, loads, pitch=pitch, sections=True)
    if "error" in base:
        return base
    flow = base["injection_A"]
    contacts = [(flow[k], g, ll) for k, g, ll in snapshot.pads[net] if k in flow]
    extent = sh.union_all([land for _, land, _ in contacts])
    x0, y0, x1, y1 = extent.bounds
    span = math.hypot(x1-x0, y1-y0)
    amps = sum(x for x in flow.values() if x > 0)
    paths = defaultdict(list)
    for layer, data in base["attribution"].items():
        if "error" in data:
            return dict(error="incomplete track attribution")
        lookup = {(t.uuid, t.start, t.mid, t.end, t.width): t
                  for t, _ in snapshot._strokes.get((net, layer), ())}
        for row in data["tracks"]:
            mid = tuple(row["mid_mm"]) if row["mid_mm"] else None
            t = lookup[row["uuid"],tuple(row["start_mm"]),mid,tuple(row["end_mm"]),row["width_mm"]]
            line = sh.LineString(track_coords(t))
            if not line.length or not t.width:
                continue
            # Cross-section currents are unavailable at shared copper and
            # around corners. Use exclusive loss there only as a heuristic
            # for spreading. No inferred current is reported to the caller.
            currents = [abs(s["current_A"]) for s in row.get("sections", ())]
            if not currents:
                ohms = RHO_CU_OHM_MM * line.length / (t.width * snapshot.thickness[layer])
                currents = [math.sqrt(row["exclusive_loss_W"]/ohms)]
            paths[layer].append((line, t.width, min(1., max(currents)/amps)))
    return dict(loss_W=base["loss_W"], paths=paths, span=span, contacts=contacts)


def _wants(profile, compact, direct, scale):
    """Seed both the supply and return, including same-face shortcuts."""
    paths = profile["paths"]
    lands = defaultdict(list)
    for amps, land, layers in profile["contacts"]:
        for layer in layers:
            lands[layer].append((amps, land))
    for layer in sorted(paths.keys() | lands.keys()):
        active, swaths = [], []
        for line, width, weight in paths.get(layer, []):
            # Geometric mean interpolates between the local track width and
            # terminal span. Independent alternatives explore different spreads.
            growth = scale * weight * math.sqrt(width * profile["span"])
            if growth < _GRID:
                continue
            active.append(line.buffer(width/2, quad_segs=2))
            swaths.append(line.buffer(width/2+growth, quad_segs=2))
        if compact and not active:
            continue  # no expansion onto an idle layer of a switching net
        pads = lands[layer]
        if direct:
            sinks = [g for a, g in pads if a < 0]
            sources = [g for a, g in pads if a > 0]
            if sources and sinks:
                # Nearest pairs in both directions cover fan-in and fan-out
                # without laying a chord for every cross product.
                for starts, ends in ((sources, sinks), (sinks, sources)):
                    tree = sh.STRtree(ends)
                    for p in starts:
                        q = ends[tree.nearest(p)]
                        line = sh.LineString([p.centroid, q.centroid])
                        width = min(math.sqrt(p.area), math.sqrt(q.area))
                        if line.length and width:
                            radius = scale * math.sqrt(width * line.length)/2
                            swaths.append(line.buffer(radius, quad_segs=2))
        if swaths:
            room = sh.union_all(swaths)
            terminals = [g for _, g in pads]
            if compact:
                # Do not expose fresh switch-node copper outside the pad and
                # active trace envelope. The user can freeze it entirely.
                room = room.intersection(sh.union_all(active+terminals).convex_hull)
            yield layer, room, sh.union_all(active), terminals


def _rings(shape):
    """KiCad's additive writer accepts simple rings up to 512 vertices."""
    grid = sh.set_precision(shape, _GRID)
    pending = list(_areas(grid))
    while pending:
        g = pending.pop()
        if not g.interiors and len(g.exterior.coords) <= 513:
            # Floating-point simplify can miss exact diagonal runs on the
            # editor's integer grid, including the closing corner. Preserve
            # the original coordinates and ring order on valid requests.
            simple = g.simplify(0.)
            points = simple.exterior.coords[:-1]
            corners = _corners(points)
            yield simple if len(corners) == len(points) else sh.Polygon(corners)
            continue
        x0, y0, x1, y1 = g.bounds
        if g.interiors:
            c = sh.Polygon(g.interiors[0]).representative_point()
            x, y = c.x, c.y
        else:
            x, y = (x0+x1)/2, (y0+y1)/2
        if x1-x0 >= y1-y0:
            parts = [sh.box(x0,y0,x,y1), sh.box(x,y0,x1,y1)]
        else:
            parts = [sh.box(x0,y0,x1,y), sh.box(x0,y,x1,y1)]
        for part in parts:
            for piece in _areas(g.intersection(part)):
                if piece.area < g.area:
                    pending.append(piece)


def _zone_parts(shape):
    parts,region = memo.cached(_zones,shape,memo.measured(shape))
    return list(parts),region


def _zones(shape,precision):
    """Return writable zones and the envelope left for the sheet estimate.

    A cut through a hole can turn a printable polygon into a large piece
    and a tab too narrow for a zone of its own. Rejoin the tab along its
    cut if that preserves a simple ring. Never bridge gaps or fill a hole.
    This necessary width test cannot replace a native refill.
    """
    kept, tabs = [], []
    for part in _rings(shape):
        # Keep exact-width channels. A full inward offset collapses a
        # rectangle with width exactly equal to the specified minimum.
        if part.buffer(-(_ZONE_WEB-_GRID)/2).is_empty:
            tabs.append(part)
        else:
            kept.append(part)
    omitted = False
    for tab in tabs:
        for i, other in enumerate(kept):
            if not tab.touches(other):
                continue
            merged = other.union(tab)
            if merged.geom_type != "Polygon" or merged.interiors or not merged.is_valid:
                continue
            points = _corners(merged.exterior.coords[:-1])
            if len(points) <= 512:
                kept[i] = sh.Polygon(points)
                break
        else:
            omitted = True
    return kept, sh.union_all(kept) if omitted else shape


def _halo(g,width):
    return memo.cached(_margin,g,width,memo.measured(g),limit=1536)


def _margin(g,width,precision):
    # Enlarge the radius so chords between arc vertices stay outside the
    # nominal circle. Extra precision allowance covers the final grid snap.
    return g.buffer((width+2*_GRID)/math.cos(math.pi/20), quad_segs=5)


def movable_ids(snapshot, movable):
    """Identify saved fills and their surviving clipped pieces in a trial.

    Never release a new pour, an uncertain outline or a protected net.
    Shapes from a projected cut must be shared by the sheet and clearance
    views. An unchanged polygon retains its original identity.
    """
    ids = {id(g) for row in snapshot.saved.layers if row.net in movable
           and row.status=="saved_unverified" for g in row.polygons}
    for net,source,parts in getattr(snapshot,"_clipped_planes",()):
        if net in movable and id(source) in ids:
            ids.update(id(g) for g in parts)
    return ids


class _Room:
    """Per-board obstacle index. Reserve protected and unmodeled planes."""
    def __init__(self, snapshot, movable, *, board_clearance=False):
        self.buffered = {}
        board = snapshot.board
        r = board.rules
        self.tol = max(_ZONE_WEB/10, r.max_error)
        self.edge = sh.union_all(board.outline).buffer(-r.edge_clearance-self.tol*2) if board.outline else None
        self.rules = r
        self.keepouts = board.keepouts
        self.gap = {n: max(_ZONE_GAP, _clearance(board, n), r.hole_clearance)
                    for n in set(board.nets) | set(snapshot.pads) | {""}}
        self.track_gap = {n: max(_clearance(board, n), r.hole_clearance) for n in self.gap}
        for f in board.footprints:
            for p in f.pads:
                self.track_gap[p.net] = max(self.track_gap.get(p.net, 0.), p.clearance,
                                            r.mask_to_copper + (p.mask_margin if p.mask_margin is not None else r.mask_margin))
                self.gap[p.net] = max(_ZONE_GAP, self.track_gap[p.net])
        for zone in board.zones:
            self.gap[zone.net] = max(self.gap.get(zone.net, _ZONE_GAP), zone.clearance)
            self.track_gap[zone.net] = max(self.track_gap.get(zone.net, 0.), zone.clearance)
        if board_clearance:
            # These trials emit per-net rule clearances instead of a
            # generic zone default. Keep pad/mask/plane overrides.
            self.gap = dict(self.track_gap)
        flexible = movable_ids(snapshot,movable)
        self.shapes = {}
        self.trees = {}
        for layer in snapshot.z:
            items = [(n, g, id(g) in flexible) for n,g,_ in snapshot._shapes.get(layer, ())]
            items += [("", g, False) for g in snapshot._holes]
            items += [("", k.outline, False) for k in board.keepouts if layer in k.layers and k.copperpour]
            items += [("", g, False) for g in board.netless.get(layer,())]
            for z in board.zones:
                if layer in z.layers and snapshot.zones.get(z.net, set()) - {"saved_unverified"}:
                    items.append(("", z.outline, False))
            self.shapes[layer] = items
            self.trees[layer] = sh.STRtree([g for _,g,_ in items])
        self.radius = max(self.gap.values()) + 4*self.tol

    def preserves(self, layer, plane, halo, net):
        """Reject cuts that split a saved island or lose a same-net contact.

        Reserve half the minimum printable feature beyond the cut. The editor
        must still check active connections and spokes after real refilling.
        """
        remaining = plane.difference(halo)
        if remaining.is_empty or remaining.geom_type != "Polygon":
            return False
        for i in self.trees[layer].query(halo, predicate="intersects"):
            other, g, _ = self.shapes[layer][i]
            if other==net and g is not plane and g.intersects(plane) and not g.intersects(remaining):
                return False
        return True

    def gap_for(self, a, b):
        return max(self.gap.get(a, _ZONE_GAP), self.gap.get(b, _ZONE_GAP))

    def free(self, net, layer, desired, claimed, yield_planes):
        """Clip to the available space. A blocked side cannot cap the other."""
        if self.edge is not None:
            desired = memo.intersection(desired,self.edge)
        if desired.is_empty:
            return
        block, own, planes = [], [], []
        indices = self.trees[layer].query(desired, predicate="dwithin", distance=self.radius)
        for i in indices:
            other, g, movable = self.shapes[layer][i]
            if other == net:
                own.append(g)
            elif movable and yield_planes:
                planes.append((other,g))
            else:
                margin = self.gap_for(net,other)+2*self.tol
                key = (id(g), margin)
                if key not in self.buffered:
                    self.buffered[key] = _halo(g, margin)
                block.append(self.buffered[key])
        for other, geom in claimed.items():
            if other != net:
                block.append(_halo(geom,self.gap_for(net,other)+2*self.tol))
        clear = memo.difference(desired,_union(block)) if block else desired
        for other, plane in planes:
            if clear.is_empty:
                break
            # Test cumulative cuts by *all* earlier assigned rails too.
            cuts = [clear, *(g for n,g in claimed.items() if n!=other)]
            halo = _halo(_union(cuts),self.gap_for(net,other)+self.tol+_ZONE_WEB/2)
            if plane.intersects(halo) and not self.preserves(layer,plane,halo,other):
                clear = clear.difference(_halo(plane,self.gap_for(net,other)+2*self.tol))
        return clear, _union(own), planes


def _strips(room, net, layer, line, width, growth, claimed):
    """Slide a second round-ended stroke outward and trim blocked intervals.

    At every cross-section the added stroke overlaps half the original.
    This works even when the opposite edge was already routed at clearance
    and a new zone's local clearance would cut off its contact.
    """
    if len(line.coords) != 2:
        return
    w = round(min(line.length, width/2+growth), 6)
    if w <= width/2 or w < room.rules.track_min or width < room.rules.track_min:
        return
    a, b = line.coords
    nx, ny = (a[1]-b[1])/line.length, (b[0]-a[0])/line.length
    r = w/2
    tol = room.rules.max_error+2*_GRID
    edge = room.edge.buffer(-r) if room.edge is not None else None
    items = room.trees[layer].query(line, predicate="dwithin", distance=room.radius+w)
    neighbors = [room.shapes[layer][i][:2] for i in items]
    neighbors.extend(("", k.outline) for k in room.keepouts if layer in k.layers and k.tracks)
    neighbors.extend(claimed)
    blockers = []
    for other, g in neighbors:
        if net == other:
            continue
        gap = max(room.track_gap[net], room.track_gap.get(other, room.track_gap[""]))
        if line.distance(g) < w+gap+tol:
            blockers.append(_halo(g, gap+r+tol))
    occupied = sh.union_all(blockers)
    for sign in (-1, 1):
        # Pull each end inside the donor length by half its width. That
        # keeps the endpoint tie completely within the two rounded strokes.
        inset = width/2 if w > width else 0.
        spine = sh.LineString([(x+sign*nx*r+d*ny, y+sign*ny*r-d*nx)
                              for (x,y),d in ((a,inset),(b,-inset))])
        remaining = spine.difference(occupied)
        if edge is not None:
            remaining = remaining.intersection(edge)
        for piece in sh.get_parts(remaining):
            if piece.geom_type != "LineString" or piece.length < w:
                continue
            coords = [[round(x,6), round(y,6)] for x,y in piece.coords]
            if coords[0] != coords[-1]:
                yield dict(net=net, layer=layer, start=coords[0], end=coords[-1], width=w)
                if w > width:
                    # A geometric overlap conducts, but editors can diagnose
                    # off-axis endpoints as dangling. Bias the tie inward by
                    # three grid units so rounding the two ends cannot push
                    # its cap past the original blocked edge at clearance.
                    for x, y in (coords[0],coords[-1]):
                        reach = max(0., r-3*_GRID)
                        end = [round(x-sign*nx*reach,6),round(y-sign*ny*reach,6)]
                        if end != [x,y]:
                            yield dict(net=net, layer=layer, start=[x,y], end=end, width=width)


def _sided(room, profiles, order, compact):
    claimed = defaultdict(list)
    tracks = []
    areas = {}
    for net in order:
        if net in compact:
            continue
        gain = 0.
        for layer, paths in profiles[net]["paths"].items():
            for line, width, weight in paths:
                growth = weight*math.sqrt(width*profiles[net]["span"])/2
                if growth < _GRID:
                    continue
                for t in _strips(room, net, layer, line, width, growth, claimed[layer]):
                    axis = sh.LineString([t["start"], t["end"]])
                    claim = _halo(axis, t["width"]/2)
                    claimed[layer].append((net, claim))
                    tracks.append(t)
        for layer, items in claimed.items():
            fresh = [g for n,g in items if n == net]
            if fresh:
                existing = sh.union_all([g for n,g,_ in room.shapes[layer] if n == net])
                gain += sh.union_all(fresh).difference(existing).area
        if gain:
            areas[net] = gain
    if tracks:
        return dict(kind="sided", nets=sorted({t["net"] for t in tracks}),
                    added_area_mm2=areas, exposed_planes=[],
                    geometry=dict(tracks=tracks, vias=[], pours=[],
                                  pending=["native connectivity, refill and DRC",
                                           "all affected loads, return paths and impedance"]))


def _bundle(room, profiles, order, compact, kind, scale, direct, yield_planes):
    if kind == "sided":
        return _sided(room, profiles, order, compact)
    pours = []
    added = defaultdict(float)
    affected = set()
    claimed = defaultdict(dict)
    # Give each loaded net a first claim around its live branches before
    # filling the remaining space. This prevents a high-loss feed entirely
    # swallowing the room needed to fix a neighboring return or switch neck.
    for net in order:
        for layer, minimum, _, _ in _wants(profiles[net],net in compact,False,scale/3):
            claimed[layer][net] = minimum
    for net in order:
        for layer, desired, active, pads in _wants(profiles[net],net in compact,direct,scale):
            claimed[layer].pop(net,None)
            allow_cuts = yield_planes and net not in compact and not active.is_empty
            available = room.free(net,layer,desired,claimed[layer],allow_cuts)
            if not available:
                continue
            clear, own, planes = available
            pieces = []
            for g in _areas(clear):
                core = g.buffer(-_ZONE_WEB/2,quad_segs=2)
                if core.is_empty:
                    continue
                for seed in _areas(core.buffer(_ZONE_WEB/2,quad_segs=2).simplify(room.tol)):
                    if not seed.intersects(active) and sum(p.intersects(seed) for p in pads) < 2:
                        continue
                    # Require at least a printable contact with existing
                    # copper. Tiny islands often vanish during native refill.
                    if seed.intersection(own).area < _ZONE_WEB**2:
                        continue
                    parts, _ = _zone_parts(seed)
                    for part in parts:
                        new = part.difference(own).area
                        if new <= _ZONE_WEB**2:
                            continue
                        ring = [list(p) for p in part.exterior.coords[:-1]]
                        pours.append(dict(layer=layer,net=net,ring=ring))
                        added[net] += new
                        pieces.append(part)
            if pieces:
                combined = sh.union_all(pieces)
                claimed[layer][net] = combined
                affected.update(n for n,g in planes if combined.distance(g)<room.gap_for(net,n))
    if pours:
        return dict(kind=kind, nets=sorted(added), added_area_mm2=dict(added),
                    exposed_planes=sorted(affected), geometry=dict(tracks=[], vias=[], pours=pours,
                    pending=["native refill, connectivity and DRC", "all affected loads and returns",
                             "thermal relief, switch area, pickup and controlled impedance"]))


def propose(snapshot, loads, *, pitch=.5, fixed=(), compact=(), targets=None, limit=5, _results=None):
    """Generate independent edit requests on copies of this exact parent."""
    _controls(loads,pitch,fixed,compact,targets,limit)
    targets = set(targets if targets is not None else loads)
    fixed, compact = set(fixed), set(compact)
    b = snapshot.board
    locked = {item.net for items in (b.tracks,b.vias,b.zones) for item in items if item.locked}
    profiles, skipped = {}, {}
    for net in sorted(targets):
        if net in fixed or net in locked:
            skipped[net] = "preserve_nets" if net in fixed else "locked geometry"
            continue
        try:
            base = _results.get(net) if _results else None
            p = _profile(snapshot,net,loads[net],pitch,base)
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            p = dict(error=str(exc))
        if "error" in p:
            skipped[net] = p["error"]
        else:
            profiles[net] = p
    order = sorted(profiles,key=lambda n:(-profiles[n]["loss_W"],n))
    report = dict(board_sha256=snapshot.saved.board_sha256, fill_inputs_sha256=digest(snapshot.saved.inputs),
                  loads_sha256=digest(loads), targets=sorted(targets), compact=sorted(compact),
                  preserve_nets=sorted(fixed), skipped=skipped, trials=[])
    if not b.outline:
        report.setdefault("warnings", []).append("board edge not screened")
    if b.rules.custom or b.rules.dru_rejected:
        report.setdefault("warnings", []).append("custom rules require native checks")
    if not order:
        return report
    room = _Room(snapshot,profiles.keys()-compact)
    seen = set()
    plans = [
        ("distribution", order, .75, True, False),
        ("follow", order, .5, False, False),
        ("sided", order, .5, False, False),
        ("redistribute", order, 1., False, True),
        ("reverse", order[::-1], 1., True, False),
        ("focused", order[:1], 1., True, False),
    ]
    for kind, nets, scale, direct, yield_planes in plans:
        try:
            trial = _bundle(room,profiles,nets,compact,kind,scale,direct,yield_planes)
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            report.setdefault("errors",{})[kind] = str(exc)
            continue
        if not trial:
            continue
        key = digest(trial["geometry"])
        if key not in seen:
            report["trials"].append(trial)
            seen.add(key)
            if len(seen) == limit:
                break
    return report
