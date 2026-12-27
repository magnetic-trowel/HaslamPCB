# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Last mile: close the few connections Freerouting leaves open with the critical router's
grid search, ripping up the unlocked tracks of other nets that stand in the way.

On splits A+B the bridge leaves 1-3 unconnected items on about 30 % of attempts (benchmark run
crit-v6, 10x budget: 29 of 99, all unconnected-only), and more time does not close them:
Freerouting stops (COMPLETED or STAGNATION) and its own last-mile rip-up has already run.
What is left is of two kinds:

- a signal connection Freerouting found no path for (paw3395: MOSI, J2.4 to U2.11);
- copper of a plane net KiCad sees as cut off: a pad outside the fill of its zone, a fill
  island of a split pour (Freerouting treats a plane as one conduction area, so it never
  sees these as open).

`close` reads the board as KiCad sees it (the routed board's tracks and vias, every zone's
refilled copper), finds each open net's connected parts (copper of the net touching on a
shared layer, as KiCad 10's connectivity joins it: see parts) and joins each smaller part to the
rest: a grid route (GridRouter.connect, every segment and via checked exactly against the
bridge's rules) from the part's copper to the other parts' copper within a growing window,
first around everything, then with the window's unlocked tracks and vias of other nets
taken out and priced per cell crossed (RIP_COST). Of those, only the ones the new copper
would violate are ripped. A ripped net goes back on the queue and is joined again by the
same search (negotiated rip-up and re-route, PathFinder-like: a net's copper gets dearer to
rip each time, HIST_WEIGHT, and is left alone after HIST_MAX rip-ups; MAX_JOINS bounds the
whole). What stays open goes to the repair loop, which routes it with the new copper fixed. A pad walled in by its own footprint (a microphone's centre pad
inside its ring) is left through a via in the pad, as the human board does.

The bridge runs it after its repair rounds with `last_mile` (off by default; repair._last_mile).

    close(board, info, plan, fills, out, nets=open_nets(drc_report)) -> report

Lengths are mm. Nothing here changes how a board is scored: the caller keeps a result only
when KiCad's DRC on the re-opened board is better.
"""
from __future__ import annotations

from contextlib import contextmanager

from haslam import settings as _settings

from haslam.budget import charge, left as time_left, now as clock_now, passed
import numpy as np
from shapely import STRtree
from shapely.geometry import LineString, Polygon, box
from shapely.ops import unary_union

from haslam.board.kicad_file import load

from . import critical_write as W
from .constraints import pad_join
from .critical_grid import Anchor, GridRouter
from .critical_space import Space, TOL
from .quantize import fit

MARGINS = (1.0, 3.0, 8.0)       # mm around a part and the nearest other part: search windows
WIDE = 15.0                     # mm around a part: the last window, before any rip-up
RIP_MARGINS = (1.0, 3.0)        # windows whose foreign unlocked copper may be ripped
MAX_RIP = 40                    # tracks and vias ripped for one connection at most
VIA_COSTS = (None, 12.0)        # the grid router's via cost, then a dear one (cells per via)
MAX_JOINS = 40                  # joins per close() at most (the negotiated re-routes included)
HIST_WEIGHT = 2.0               # a net's copper costs (1 + HIST_WEIGHT * times ripped) x RIP_COST
HIST_MAX = 3                    # a net ripped this often is not ripped again
SOFT_FACTOR = 3.0               # critical copper (close's `soft`) costs this many times more to rip
TXN_JOINS = 24                  # joins one rip-up transaction (close) makes at most
RETRY_NO_PROGRESS = 1           # turns a net is queued again for after a turn that did not lower its open count
RIP_COST = 20.0                 # per cell of foreign copper crossed in a rip-up search (crossing a
                                # 0.25 mm track at 0.2 mm clearance costs as much as an 18 mm detour)


# ----------------------------------------------------------------------------- connectivity
def _fill_polys(fills):
    """{net: {layer: [Polygon]}} from pcbnew_io.zone_fills()["zones"]."""
    out = {}
    for z in fills or []:
        net = z.get("net")
        if not net:
            continue
        for layer, polys in (z.get("layers") or {}).items():
            for rings in polys:
                if rings and len(rings[0]) >= 3:
                    g = Polygon(rings[0], [h for h in rings[1:] if len(h) >= 3])
                    g = g if g.is_valid else g.buffer(0)
                    for p in getattr(g, "geoms", [g]):
                        if not p.is_empty:
                            out.setdefault(net, {}).setdefault(layer, []).append(p)
    return out


class _Node:
    __slots__ = ("kind", "item", "layers", "copper", "layer")

    def __init__(self, kind, item, layers, copper, layer=None):
        self.kind, self.item, self.layers, self.copper, self.layer = kind, item, set(layers), copper, layer


def parts(space, fills, net):
    """The connected parts of `net` as KiCad joins its copper: [[_Node]], largest first
    (by pads, then fill area). Pads, tracks, vias and fill pieces of the net join wherever
    their copper touches on a layer they share. KiCad 10.0.7 joins a track to a fill, a pad
    or another track anywhere along its body, not only at its ends: a track crossing a fill
    of its net with both ends outside it, two tracks crossing in an X, a track passing over
    a pad are all one cluster in pcbnew's connectivity (copper_items --clusters on a
    synthetic board, haslam/tests/test_route_lastmile.py). The old ends-only rule split parts
    KiCad sees joined (solar-small: GND's U101.1, its track ending 0.05 mm short of the pad,
    a part of its own), and the last mile spent its joins on those while KiCad's one gap,
    an exposed pad's fill island, stayed open. repair.net_clusters joins by the same rule."""
    nodes = []
    for it in space.pads:
        if it.net == net and it.kind == "pad":
            # the copper KiCad's connectivity tests (Item.conn: arcs not grown by the export's error)
            nodes.append(_Node("pad", it, it.layers, it.conn if it.conn is not None else it.geom))
    for it in space.existing + space.routed:
        if it.net != net:
            continue
        if it.kind == "track":
            nodes.append(_Node("track", it, it.layers, it.geom.buffer(it.r), layer=next(iter(it.layers))))
        elif it.kind == "via":
            nodes.append(_Node("via", it, it.layers, it.geom.buffer(it.r)))
    for layer, polys in (fills.get(net) or {}).items():
        for p in polys:
            nodes.append(_Node("fill", p, [layer], p, layer=layer))
    parent = list(range(len(nodes)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(i, j):
        a, b = find(i), find(j)
        if a != b:
            parent[a] = b

    eps = 1e-6
    tree = STRtree([n.copper for n in nodes]) if nodes else None
    for i, a in enumerate(nodes):
        for j in tree.query(a.copper.buffer(eps)):
            j = int(j)
            if j <= i:
                continue
            b = nodes[j]
            if not a.layers & b.layers or a.copper.distance(b.copper) > eps:
                continue
            if a.kind == b.kind == "pad":
                curved = a.item.conn is not None or b.item.conn is not None
                if not pad_join(a.copper, b.copper, curved):
                    continue
            join(i, j)
    # the connectivity pass is work a budget must see: a net whose joins kept adding copper made
    # each later pass dearer (atrivatech ch32v003: D+ re-joined 205 times, 50 s a turn uncharged)
    charge("lastmile_part_nodes", len(nodes))
    groups = {}
    for i in range(len(nodes)):
        groups.setdefault(find(i), []).append(nodes[i])

    def size(g):
        return (sum(1 for n in g if n.kind == "pad"), sum(n.copper.area for n in g if n.kind == "fill"))
    return sorted(groups.values(), key=size, reverse=True)


_SHRUNK = {}     # (id(fill copper), shrink) -> (copper, shrunk copper); holds the copper, so ids are not reused


def _shrunk(copper, shrink):
    """copper.buffer(-shrink), kept per fill: every last-mile try of a part with a fill shrank the same
    pour again (78 s of a 199-part restart's 2,560 s of attempts)."""
    key = (id(copper), shrink)
    hit = _SHRUNK.get(key)
    if hit is None:
        if len(_SHRUNK) > 4096:
            _SHRUNK.clear()
        hit = _SHRUNK[key] = (copper, copper.buffer(-shrink))
    return hit[1]


def _anchors(part, shrink, clip=None):
    """Routing anchors for the copper of a part (fills shrunk by `shrink`, so a track end
    lands inside them), the ones meeting `clip` (a box) when given."""
    out = []
    for n in part:
        if clip is not None and not n.copper.intersects(clip):
            continue
        it = n.item
        if n.kind == "pad":
            out.append(Anchor(it.geom, tuple(sorted(it.layers)), it.pos, kind="pad"))
        elif n.kind == "track":
            out.append(Anchor(it.geom, tuple(it.layers), None, grow=it.r * 0.8, kind="track"))
        elif n.kind == "via":
            out.append(Anchor(it.geom, tuple(it.layers), (it.geom.x, it.geom.y), grow=it.r * 0.8, kind="via"))
        else:
            g = _shrunk(n.copper, shrink)
            if clip is not None:
                g = g.intersection(clip)
            if not g.is_empty and g.area > 1e-4:
                out.append(Anchor(g, (n.layer,), None, kind="zone"))
    return out


# ----------------------------------------------------------------------------- routing
class _SoftRouter(GridRouter):
    """A GridRouter that may cross `soft` copper (foreign tracks and vias taken out of the
    space for a rip-up search) at a price per cell crossed, so a route rips only what a
    detour of that many cells per cell cannot avoid. `soft`: [(item, cost per cell)]."""

    def __init__(self, sp, **kw):
        super().__init__(sp, **kw)
        self.soft = []
        self.soft_grow = 0.0     # mm more around soft copper (a via of the net reaches further than a track)

    def _pull(self, net, layer, w, pts, tol=TOL, keep=()):
        """Do not shortcut across copper the negotiated path paid to avoid.

        Soft items are absent from Space during this search. Leave crossings
        already chosen by the grid negotiable, including unavoidable rip-ups.
        """
        if self.soft and len(pts) > 2:
            path = LineString(pts)
            bounds = path.envelope
            keep = list(keep)
            for it, cost in self.soft:
                if cost <= 0 or layer not in it.layers:
                    continue
                gap = self.sp.need(it, net, "track", layer) or 0.
                radius = it.r + gap + w / 2
                if bounds.distance(it.geom) < radius <= path.distance(it.geom):
                    keep.append((it.geom, radius))
        return super()._pull(net, layer, w, pts, tol, keep=keep)

    def cost_layer(self, grid, net, layer, w, layer_factor=1.0, skip=()):
        c = super().cost_layer(grid, net, layer, w, layer_factor, skip)
        if self.soft:
            fin = np.isfinite(c)
            for it, k in self.soft:
                if layer in it.layers and k > 0:
                    m = np.zeros(c.shape, bool)
                    nd = self.sp.need(it, net, "track", layer) or 0.0
                    grid.within(it.geom, it.r + nd + w / 2.0 + (self.soft_grow + 0.75 * grid.res if self.soft_grow else 0.0), m)
                    c[m & fin] += k * layer_factor
        return c


class _EdgeRouter(_SoftRouter):
    """Retry raster-blocked pads with contacts along the actual land edge.

    GridRouter already uses free cells inside the pad, then rays through its
    centre. A legal exit between two obstacles can miss every such ray.
    Project nearby free cells onto the land and test each short connection
    exactly. The usual search joins these contacts to the other terminal,
    including via legality, instead of treating a local exit as a route.
    """

    def _escapes(self, grid, net, width, a, layer, li, cost, plane):
        from shapely.geometry import Point
        from shapely.ops import nearest_points

        found = super()._escapes(grid, net, width, a, layer, li, cost, plane)
        land = a.geom_on(layer)
        if land is None or land.is_empty:
            return found
        # Keep the centre on copper even where the old escape permits
        # some overhang. Leave two nanometres against coordinate rounding.
        inset = max(0., self.sp.pad_overlap - width / 2) + .000002
        inside = land.buffer(-inset)
        if inside.is_empty:
            return found
        reach = width / 2 + 2 * grid.res
        i0, i1, j0, j1 = grid._span(land.bounds, reach)
        if i0 > i1 or j0 > j1:
            return found
        available = np.isfinite(cost[li, j0:j1+1, i0:i1+1])
        known = {k for k, _ in found}
        for dj, di in zip(*np.nonzero(available)):
            i, j = int(i0 + di), int(j0 + dj)
            k = li * plane + j * grid.nx + i
            if k in known:
                continue
            cell = grid.xy(i, j)
            point = Point(cell)
            contact = nearest_points(inside, point)[0]
            if contact.distance(point) > reach:
                continue
            start = (contact.x, contact.y)
            if not self.sp.track_violations(net, layer, width, start, cell, first=True):
                found.append((k, [start]))
        return found


def _bounds(anchors):
    bs = [a.geom.bounds for a in anchors]
    return min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)


def _window(src, others, margin):
    """The box around a part's anchors and the nearest copper of the other parts, grown by
    `margin` mm."""
    sg = unary_union([a.geom for a in src])
    best = None
    for p in others:
        for n in p:
            d = n.copper.distance(sg)
            if best is None or d < best[0]:
                best = (d, n.copper)
    x0, y0, x1, y1 = _bounds(src)
    if best is not None:
        from shapely.ops import nearest_points
        q = nearest_points(best[1], sg)[0]
        x0, y0, x1, y1 = min(x0, q.x), min(y0, q.y), max(x1, q.x), max(y1, q.y)
    return box(x0 - margin, y0 - margin, x1 + margin, y1 + margin)


def _try(gr, sp, net, part, others, win, widths, *, fixed_src=None):
    """A route from `part` to the other parts' copper inside `win`, committed: (route, new
    items) or None. A route whose own vias crowd each other (the search checks a via only
    against committed copper) is searched again with vias dearer."""
    grid = None
    for w in widths:
        # only the layers whose rules allow this width (sdi-mipi: ddr3 0.2 mm outside, at most
        # 0.162 mm inside; one width for all layers made 50 track_width errors)
        cu = [l for l in sp.cu if _width_ok(sp, net, l, w)]
        if not cu:
            continue
        # A narrow tongue of a pour may accept only the smaller legal widths.
        # Recompute both landing regions without changing any width limits.
        inset = w / 2 + 0.02
        src = _anchors(part, inset) if fixed_src is None else fixed_src
        dst = [a for p in others for a in _anchors(p, inset, clip=win)]
        if not src or not dst:
            continue
        if grid is None:
            charge("lastmile_try")
            grid = gr.window([Anchor(win, tuple(sp.cu))], margin=0.0)
        for vc in VIA_COSTS:
            rt = gr.connect(net, src, dst, w, cu, via=len(cu) > 1, window=grid, via_cost=vc)
            # one search's rasters (each layer's costs over the window) cost by the window's cells
            charge("lastmile_cells", grid.nx * grid.ny * len(cu))
            if rt is None or not (rt.segs or rt.vias):
                break
            new = _commit(sp, rt)
            if new is not None:
                return rt, new
    return None


def _width_ok(sp, net, layer, w):
    mn, _opt, mx = sp.width_limits(net, layer)
    return w >= (mn or 0.0) - 1e-6 and (mx is None or w <= mx + 1e-6)


def widths_of(sp, net, layers=None):
    """The track widths to try for `net`, widest first: each layer's opt and min (of `layers`,
    default all), in whole nm inside that layer's [min, max]."""
    ws = set()
    for l in layers or sp.cu:
        mn, opt, mx = sp.width_limits(net, l)
        ws.update(fit(w, mn, mx) or w for w in (opt, mn) if w and w > 0)
    return sorted(ws, reverse=True) or [0.2]


def _own(it):
    """Whether `it` is copper this close() added (owner ("lastmile", join number))."""
    return isinstance(it.owner, tuple) and it.owner[:1] == ("lastmile",)


def _restore(sp, items):
    for it in items:
        (sp.routed if _own(it) else sp.existing).append(it)
        for l in it.layers:
            if l in sp.items:
                sp.items[l].append(it)
    sp.invalidate()


def _conflicts(sp, it, new):
    """Whether existing item `it` (of another net) breaks a requirement against the new copper."""
    if it.kind == "track":
        c = list(it.geom.coords)
        layer = next(iter(it.layers))
        for a, b in zip(c[:-1], c[1:]):
            if any(v[0] in new for v in sp.track_violations(it.net, layer, it.width, a, b)):
                return True
        return False
    if it.kind == "via":
        return any(v[0] in new for v in sp.via_violations(it.net, it.geom.x, it.geom.y, size=it.width,
                                                           drill=it.drill, layers=list(it.layers)))
    return True


def _join(gr, sp, net, part, others, widths, fixed, hist=None, soft=(), rip=True):
    """One route from `part` to the other parts: (route, new items, ripped items) or None.
    `hist` {net: times ripped} prices a net's copper RIP_COST * (1 + HIST_WEIGHT * times)
    per cell (PathFinder's history cost) and leaves it alone after HIST_MAX rip-ups. `soft`:
    uuids of locked copper (critical copper) that a last rip-up tier may take out too, at
    SOFT_FACTOR times the price, when nothing else lets the join through."""
    hist = hist if hist is not None else {}
    src = _anchors(part, min(widths) / 2 + 0.02)
    x0, y0, x1, y1 = _bounds(src)
    wide = box(x0 - WIDE, y0 - WIDE, x1 + WIDE, y1 + WIDE)    # every direction, not only the nearest part's
    for win in [_window(src, others, m) for m in MARGINS] + [wide]:
        got = _try(gr, sp, net, part, others, win, widths)
        if got is not None:
            return got[0], got[1], []
    if not rip:
        return None
    tiers = [(m, False) for m in RIP_MARGINS] + ([(m, True) for m in RIP_MARGINS] if soft else [])
    for m, with_soft in tiers:
        win = _window(src, others, m)

        def rippable(it):
            if it.uuid in soft:
                return with_soft
            return not it.locked and it.uuid not in fixed
        # the board's unlocked copper, and what earlier joins of this close() laid (a join is
        # not final: the first nets through a 0.4 mm-pitch row can wall in a later one, qubik
        # bmps U2.11 behind /CELLX's via); each net at most HIST_MAX times
        cand = {id(it): it for l in sp.cu for it in sp.query(l, win.bounds)
                if it.kind in ("track", "via") and it.net != net
                and (it.owner == "existing" and rippable(it) or _own(it))
                and it.geom.intersects(win) and hist.get(it.net, 0) < HIST_MAX}
        cand = list(cand.values())
        if not cand or (with_soft and not any(it.uuid in soft for it in cand)):
            continue
        sp.remove(cand)
        gr.soft = [(it, RIP_COST * (1.0 + HIST_WEIGHT * hist.get(it.net, 0)) * (SOFT_FACTOR if it.uuid in soft else 1.0))
                   for it in cand]
        try:
            got = _try(gr, sp, net, part, others, win, widths)
        finally:
            gr.soft = []
        if got is None:
            _restore(sp, cand)
            continue
        rt, new = got
        keep = [it for it in cand if not _conflicts(sp, it, set(new))]
        # an earlier join goes as a whole when any piece of it must (no dangling remains)
        gone = {it.owner for it in cand if _own(it) and it not in keep}
        keep = [it for it in keep if not (_own(it) and it.owner in gone)]
        _restore(sp, keep)
        ripped = [it for it in cand if it not in keep]
        rest = [it for it in sp.routed if _own(it) and it.owner in gone]
        if rest:
            sp.remove(rest)
            ripped += rest
        if len(ripped) > MAX_RIP:
            sp.remove(new)
            _restore(sp, ripped)
            continue
        return rt, new, ripped
    return None


# the DRC report shows net names unescaped ("A/B" for the board's "A{slash}B")
from haslam.drc_items import board_nets, open_nets, unescape  # noqa: E402,F401


def round_robin(nets, reached):
    """`nets` in last-mile order across rounds: the nets no round has reached first, then those
    reached longest ago (`reached` {net: round that last reached it}), by name within each. A
    round's deadline stops it part-way down the queue; in name order every round started again
    at the top, so a large group early in the alphabet (a bus) took every round and later nets
    never had a turn (alphaonex86 socket7, with bus names parsed: about 40 cpu_d[n] / cpu_a[n]
    nets reached, eth_* and tsen_* never, about 100 more open per seed)."""
    return sorted(nets, key=lambda n: (reached.get(n, -1), n))


@contextmanager
def _pad_retry(sp, net, protected):
    """Relax only the ordinary SMD via obstacles during the fallback search.

    Both the raster and exact checks consult Item.smd. A global switch
    alone cannot express a power stage and unrelated parts on one rail.
    """
    if not protected:
        saved = sp.via_in_pad
        sp.via_in_pad = True
        try:
            yield True
        finally:
            sp.via_in_pad = saved
        return
    relaxed = [it for it in sp.pads if it.net == net and it.smd and it.owner not in protected]
    for it in relaxed:
        it.smd = False
    try:
        yield bool(relaxed)
    finally:
        for it in relaxed:
            it.smd = True


def close(board, info, plan, fills, out, nets=None, sev=None, fixed=(), log=print, max_parts=8, soft=(),
          max_joins=MAX_JOINS, deadline=None, rip=True, txn=True, pad_retry=True, edge_retry=False):
    """Join the parts of the open nets of `board` (`nets`, default every net with more
    than one part; see the module docstring) and write the result to `out`, the new copper
    locked. `board` has its project files beside it; `fills`: pcbnew_io.zone_fills(board)
    ["zones"] (refilled with those rules); `fixed`: uuids never ripped (pre-routes); `soft`:
    locked uuids a last rip-up tier may take out (critical copper; the caller judges the
    physics). `max_joins` bounds the joins (None: no bound), `deadline` (clock_now())
    the time: no join starts after it; `rip` False: joins around everything only, nothing is
    ripped. `edge_retry` tries a finer raster and off-axis land contacts before any via-in-pad retry.
    Rip-up works in transactions (see below); `txn` False keeps every join (for a caller
    that reroutes the ripped nets afterwards). Copper of the nets that reaches no pad (stranded:
    left by a rip-up here or by an earlier stage) is taken out, not joined. Returns {joined, failed,
    ripped: [uuid], ripped_soft: [uuid], pruned: [uuid] (stranded copper taken out), rerouted: [net],
    added: [uuid], nets: {net: status}, undone, reached: [net] (the nets that had a turn, as `nets`
    names them; see round_robin), open: {net: connections still missing}}."""
    import time
    cap = max_joins if max_joins is not None else float("inf")

    def more():
        return joins < cap and not passed(deadline)
    soft = set(soft or ())
    b = load(board)
    sp = Space(b, info, plan=plan, sev=sev or {})
    gr = _SoftRouter(sp)
    fp = _fill_polys(fills)
    fixed = set(fixed)
    rep = dict(joined=0, failed=0, ripped=[], added=[], nets={})
    known = sorted({it.net for it in sp.pads if it.net and it.kind == "pad"})
    if nets is None:
        nets = known
        given = {}
    else:
        # the DRC report names nets unescaped ("A/B" for the board's "A{slash}B")
        given = dict(zip(board_nets(nets, known), nets))     # board name -> caller's
        nets = list(given)
    # copper that reaches no pad goes first, for nothing: no join can make it carry current (stranded)
    pruned_ids = {it.uuid: it.net for net in nets for it in prune(sp, fp, net, fixed)}
    open_now = {net: count for net in nets if (count := _open_count(sp, fp, net))}
    queue = list(open_now)
    # a net goes back on the queue only after progress: when its open count falls below the
    # lowest it has had (best), or once more (RETRY_NO_PROGRESS) after a turn that did not lower
    # it, e.g. a closed net ripped open again. best only falls, so no net is retried for ever
    # (atrivatech ch32v003: D+'s free joins left it at 2 open, and it was queued again 205 times
    # until the run's wall ceiling, delivering 26 open where earlier builds left 3)
    best, stale = {}, {}
    rep["reached"] = []      # the nets that had a turn, in order, named as the caller named them
    # rip-up as transactions: an open net's join, and the re-joins of the nets it rips (and of
    # the nets those rip), are kept only when the nets touched end with fewer missing connections
    # than before; otherwise the new copper goes and the ripped copper comes back. A greedy
    # cascade made things worse in 16 of 20 rounds that ripped 30 or more items (fm4dd
    # i2c24io: 5 open -> 30); a net's copper gets dearer to rip each time (hist), and is left
    # alone after HIST_MAX rip-ups; what stays open goes back to the repair loop's router
    hist = {}
    ripped_ids = {}
    joins = 0
    best.update(open_now)

    protected = None

    def join_net(net, local, added, removed, before):
        """Join `net`'s parts (at most max_parts joins); nets it rips go to `local`. True when
        parts are still left after max_parts joins (a pour in many pieces)."""
        nonlocal joins, protected
        widths = widths_of(sp, net)
        status = rep["nets"].setdefault(net, [])
        # a part that finds no join is passed over and the net's next smaller part tried: one
        # walled-in part ended the whole net (fona 800: GND's U1.77, which only a rule break
        # reaches, kept three free joins of other GND parts from being tried; 10 -> 7 open)
        stuck, done = set(), 0
        for _ in range(max_parts):
            ps = [p for p in parts(sp, fp, net) if _relevant(p)]
            cand = [p for p in ps if not stuck & {id(n.item) for n in p}]
            if len(ps) < 2 or not cand or not more():
                return False
            small = cand[-1]
            if small is ps[0]:
                return False                        # only the largest part is left untried
            if not _anchors(small, min(widths) / 2 + 0.02):
                status.append("no anchors")
                stuck |= {id(n.item) for n in small}
                continue
            rest = [p for p in ps if p is not small]
            got = _join(gr, sp, net, small, rest, widths, fixed, hist, soft, rip)
            if got is None and edge_retry and more():
                edge = _EdgeRouter(sp, res=gr.res / 2, max_cells=gr.max_cells)
                got = _join(edge, sp, net, small, rest, widths, fixed, hist, soft, rip=False)
                if got is not None:
                    status.append("land edge retry")
            if got is None and not sp.via_in_pad and pad_retry:
                # a pad walled in by its own footprint (a microphone's centre pad inside its
                # ring) is left only through a via in the pad, as the human boards do it
                if protected is None:
                    from haslam.stage.via_policy import repair_pins
                    protected = repair_pins(b, board)
                with _pad_retry(sp, net, protected) as retry:
                    if retry:
                        got = _join(gr, sp, net, small, rest, widths, fixed, hist, soft, rip)
                    else:
                        status.append("stage via in pad forbidden")
                if got is not None:
                    status.append("via in pad")
            if got is None:
                status.append("no route")
                rep["failed"] += 1
                stuck |= {id(n.item) for n in small}
                continue
            rt, new, ripped = got
            joins += 1
            rep["joined"] += 1
            for it in new:
                it.owner = ("lastmile", joins)
            added += new
            removed += ripped
            hit = set()
            for n in dict.fromkeys(it.net for it in ripped):
                # a rip that cuts a net leaves a side of it reaching no pad (a via ripped between
                # two layers' tracks): that side goes too, or it stays open where KiCad sees it
                gone = prune(sp, fp, n, fixed)
                removed += gone
                pruned_ids.update((it.uuid, it.net) for it in gone)
            for it in ripped:
                if not _own(it):
                    ripped_ids[it.uuid] = it.net
                if it.net not in hit:
                    hit.add(it.net)
                    hist[it.net] = hist.get(it.net, 0) + 1
                before.setdefault(it.net, open_now.get(it.net, 0))
                if it.net != net and it.net not in local:
                    local.append(it.net)
            status.append(f"joined ({len(rt.segs)} segs, {len(rt.vias)} vias, ripped {len(ripped)})")
            done += 1
        return done > 0     # parts left after max_parts tries; again later only if some joined

    while queue and more():
        root = queue.pop(0)
        rep["reached"].append(given.get(root) or (unescape(root) if given else root))
        added, removed, before, local = [], [], {root: open_now.get(root, 0)}, [root]
        saved = (dict(hist), dict(ripped_ids), rep["joined"], rep["failed"], joins, dict(pruned_ids))
        left = False
        while local and more() and joins - saved[4] < TXN_JOINS:
            net = local.pop(0)
            left |= join_net(net, local, added, removed, before) and net == root
        after = {n: _open_count(sp, fp, n) for n in before}
        if not txn or sum(after.values()) < sum(before.values()):
            open_now.update(after)
            # nets still open (a pour in many pieces, a ripped net not re-joined): their turn later
            # only after progress (best, stale above)
            for n, v in after.items():
                if v < best.get(n, float("inf")):
                    best[n], stale[n] = v, 0
                else:
                    stale[n] = stale.get(n, 0) + 1
            queue += [n for n, v in after.items() if v and n not in queue and (n != root or left)
                      and stale[n] <= RETRY_NO_PROGRESS]
            log(f"last mile {root}: kept, {sum(before.values())} -> {sum(after.values())} open on "
                f"{len(before)} nets ({joins - saved[4]} joins)")
            continue
        mine = {id(it) for it in added}
        sp.remove(added)
        _restore(sp, [it for it in removed if id(it) not in mine])
        hist.clear(); hist.update(saved[0])
        ripped_ids.clear(); ripped_ids.update(saved[1])
        pruned_ids.clear(); pruned_ids.update(saved[5])
        rep["joined"], rep["failed"] = saved[2], saved[3] + 1
        rep["undone"] = rep.get("undone", 0) + 1
        log(f"last mile {root}: undone, {sum(before.values())} -> {sum(after.values())} open on "
            f"{len(before)} nets ({joins - saved[4]} joins)")
    rep["ripped"] = sorted(ripped_ids)
    rep["ripped_soft"] = sorted(u for u in ripped_ids if u in soft)
    rep["rerouted"] = sorted(n for n in set(ripped_ids.values())
                             if len([p for p in parts(sp, fp, n) if _relevant(p)]) < 2)
    rep["pruned"] = sorted(pruned_ids)
    rep["open"] = {given.get(n) or n: v for n in open_now if (v := _open_count(sp, fp, n))}
    rep["added"] = _write(sp, board, out, remove=rep["ripped"] + rep["pruned"])
    # which join laid each new item: a caller may take out the joins KiCad's DRC faults
    rep["join_of"] = {it.uuid: it.owner[1] for it in sp.routed if _own(it)}
    boxes = {}
    for it in sp.routed:
        if _own(it):
            b, j = it.bbox, it.owner[1]
            o = boxes.get(j, b)
            boxes[j] = (min(o[0], b[0]), min(o[1], b[1]), max(o[2], b[2]), max(o[3], b[3]))
    rep["join_box"] = boxes
    return rep


DROP_NEAR = 0.5     # mm: an error that names no join's copper is put on the joins this close to it


def drop_joins(board, out, rep, report, types=None):
    """`out` = `board` without the joins (lastmile.close's `rep`) that an error of KiCad's DRC
    `report` of one of `types` (None: all) names, or, when it names none of them (a starved
    thermal names the zone and the pad), whose copper lies within DROP_NEAR of it. Returns
    the joins taken out (a set of join numbers)."""
    join_of = rep.get("join_of") or {}
    boxes = rep.get("join_box") or {}
    bad = set()
    for v in report.get("violations") or []:
        if v.get("severity") != "error" or (types is not None and v.get("type") not in types):
            continue
        named = {join_of[i.get("uuid")] for i in v.get("items") or [] if i.get("uuid") in join_of}
        if not named:
            for i in v.get("items") or []:
                p = i.get("pos") or {}
                x, y = p.get("x"), p.get("y")
                if x is None:
                    continue
                named |= {j for j, b in boxes.items() if b[0] - DROP_NEAR <= x <= b[2] + DROP_NEAR
                          and b[1] - DROP_NEAR <= y <= b[3] + DROP_NEAR}
        bad |= named
    if bad:
        W.edit(board, out, remove=[u for u, j in join_of.items() if j in bad])
    return bad


def _write(sp, board, out, remove=(), locked=True, lock=frozenset()):
    """`out` = `board` without `remove` (uuids) plus the space's new copper (`locked` or not;
    the uuids in `lock` locked whatever `locked` says); returns the new copper's uuids."""
    tracks = [(it.net, next(iter(it.layers)), it.width, tuple(it.geom.coords[0]), tuple(it.geom.coords[-1]),
               it.uuid, locked or it.uuid in lock) for it in sp.routed if it.kind == "track"]
    vias = [(it.net, it.geom.x, it.geom.y, it.width, it.drill, it.uuid, locked or it.uuid in lock)
            for it in sp.routed if it.kind == "via"]
    W.edit(board, out, remove=list(remove)) if remove else W.edit(board, out)
    if tracks or vias:
        W.append_items(out, out, tracks=tracks, vias=vias)
    return [it.uuid for it in sp.routed]


def _open_count(sp, fp, net):
    """Missing connections of `net` as its parts count them (parts - 1)."""
    return max(0, len([p for p in parts(sp, fp, net) if _relevant(p)]) - 1)


def _relevant(part):
    """A part KiCad's ratsnest counts: every part but a lone fill piece. KiCad 10.0.7 leaves only an
    orphaned cluster of one zone-fill item out of its ratsnest (an island the zone's island rule keeps
    or drops, never a missing connection); a part of tracks and vias that reaches no pad is a cluster
    like any other, and its missing connection one of the DRC's unconnected items (eurovibes belegt:
    a +3V3 track on In1.Cu and one on F.Cu ending at one point with no via there, the In1.Cu side
    reaching no pad; counted as a tail here, it was never joined nor diagnosed, and KiCad kept it
    open to the end; test_route_kicad.py checks it on a synthetic board)."""
    return {n.kind for n in part} != {"fill"}


def stranded(part, fixed=()):
    """Whether `part` is copper that reaches no pad and no fill of its net: tracks and vias only, all of
    them the board's own unlocked copper (not `fixed`). It carries no current to any pin, so taking it
    out closes its missing connection without new copper (a join would add a stub to it instead)."""
    return all(n.kind in ("track", "via") and n.item.owner == "existing" and not n.item.locked
               and n.item.uuid not in fixed for n in part)


def prune(sp, fp, net, fixed=()):
    """Take the stranded parts of `net` (see stranded) out of `sp`; returns their items."""
    out = []
    for p in parts(sp, fp, net):
        if stranded(p, fixed):
            out += [n.item for n in p]
    if out:
        sp.remove(out)
    return out


def _commit(sp, rt):
    """Add a route's copper to the space; None (nothing added) when two of its own vias
    break the same-net pitch or hole-to-hole distance (the search checks each via only
    against committed copper)."""
    new = []
    for (x, y) in rt.vias:
        if sp.via_violations(rt.net, x, y):
            sp.remove(new)
            return None
        it = sp.add_via(rt.net, x, y, owner=("lastmile", ""))
        it.uuid = W.new_uuid()
        new.append(it)
    for i, (l, a, b2) in enumerate(rt.segs):
        it = sp.add_track(rt.net, l, rt.seg_w(i), a, b2, owner=("lastmile", ""))
        it.uuid = W.new_uuid()
        new.append(it)
    return new


# ----------------------------------------------------------------------------- plane escapes
def ground_vias(sp, board, plan, fp, brief=None, log=print):
    """Arm E (docs/topics/routing/routing-stages.md, stage 3): power_copper's ground vias at the
    SMD ground pads of capacitors and decoupled ICs (power_copper.ground_via_pads, the same
    selection and placement, lay_ground_vias), laid before routing so their sites are reserved
    rather than fitted afterwards (plane_escapes writes them locked). Necked lands (the plan's PadRule.neck) keep the via off the
    land as in power copper. Committed to `sp`; returns the number of vias."""
    from . import power_copper as PC
    if brief is None:
        from haslam.circuit.brief import build
        brief = build(board)
    _power, ground, _sw, _victims = PC.classify(brief, board.nets)
    pads = PC.ground_via_pads(sp, brief, ground)
    rules = getattr(plan, "pad_rules", None) or {}
    necks = {id(it): rules[it.idx].neck for it in pads if it.idx in rules and rules[it.idx].neck is not None}
    n = sum(1 for _ in PC.lay_ground_vias(sp, pads, fp, necks, _settings.merge("power_copper", PC.DEFAULTS), owner="escape-gvia"))
    for it in sp.routed:
        if not it.uuid:
            it.uuid = W.new_uuid()
    log(f"plane escapes: {n} ground vias at {len(pads)} decap and IC ground pads (arm E)")
    return n


ESCAPE_MARGINS = (0.5, 1.5)        # mm windows for a pad's escape to its plane: short ones only (a 3 mm one
                                   # took a channel on fm4dd i2c24io: 5 -> 10 open)


def _feeder_widths(geom, widths):
    """Try the terminal's short dimension before flooding adjacent pad access.

    Keep every original width. The per-layer checks in _try still apply.
    """
    from math import dist
    rect = geom.minimum_rotated_rectangle
    if rect.is_empty or rect.geom_type != "Polygon":
        return widths
    corners = list(rect.exterior.coords)
    span = min(dist(a, b) for a, b in zip(corners, corners[1:]))
    w = fit(span, min(widths), max(widths))
    return widths if w is None else [w] + [v for v in widths if v != w]


def _stage_branches(sp, fp, stage_nets, deadline):
    """Find a single outstanding host terminal opposite a locked breakout.

    Identify stage parts by their connections to held pours. Leave trees
    with multiple outstanding terminals to the general router.
    """
    refs = {p.owner[0] for p in sp.pads if p.kind == "pad" and p.net in stage_nets}
    nets = {t.net for t in sp.existing if t.kind == "track" and t.locked and t.net}
    for net in sorted(nets - fp.keys()):
        if passed(deadline):
            break
        groups = parts(sp, fp, net)
        if len(groups) != 2:
            continue
        for branch, host in (groups, groups[::-1]):
            if len(host) != 1 or host[0].kind != "pad":
                continue
            if (any(n.kind == "track" and n.item.locked for n in branch)
                    and any(n.kind == "pad" and n.item.owner[0] in refs for n in branch)):
                yield net, host[0].item
                break


def _stage_feeders(gr, sp, fp, pending, rep, deadline):
    """Spend remaining escape time on lone host terminals of held stage nets.

    Rebuild connectivity after successes so later pads can branch off these
    routes. A detour allowance proportional to the gap avoids searching the
    entire board. GridRouter.window enforces its usual cell budget.
    """
    stats = rep["stage_feeders"] = dict(attempts=[], pending=len(pending))
    current = None
    for net, pad in pending:
        if passed(deadline):
            break
        stats["pending"] -= 1
        if current != net:
            groups = parts(sp, fp, net)
            targets = [g for g in groups if any(n.kind == "fill" for n in g)] if net in fp else [
                g for g in groups if any(n.kind == "track" and n.item.locked for n in g)]
            current = net
        part = next((g for g in groups if len(g) == 1 and g[0].item is pad), None)
        if not part or not targets:
            continue
        gap = min(pad.geom.distance(n.copper) for g in targets for n in g)
        win = _window(_anchors(part, 0), targets, max(max(ESCAPE_MARGINS), gap / 2))
        widths = _feeder_widths(pad.geom, widths_of(sp, net))
        got = _try(gr, sp, net, part, targets, win, widths)
        stats["attempts"].append(dict(net=net, pad=pad.owner, gap_mm=gap, joined=got is not None,
                                      target="pour" if net in fp else "breakout",
                                      widths_mm=sorted({it.width for it in got[1] if it.kind == "track"}) if got else []))
        if got is not None:
            current = None
            rep["nets"][net][0] += 1
            rep["nets"][net][1] -= 1
            rep["escaped"] += 1
            rep["failed"] -= 1


def plane_escapes(board, info, plan, fills, out, sev=None, log=print, deadline=None, margins=ESCAPE_MARGINS,
                  balls=True, escape_opts=None):
    """Join every pad of a plane net (a net with zone fill) that the fill does not reach to
    that fill, before any routing: a short stub and, where the fill is on another layer, a
    via (the human boards' "power first": a GND pin of a QFN gets its own via to the GND
    plane next to it); with `balls`, the ball grids' escape plans first (escape.run: dog-bones
    and escapes, `escape_opts`).
    `board` is the unrouted input with its project files beside it, `fills` its refilled
    zones (pcbnew_io.zone_fills). Short searches stay within `margins` of the pad.
    Optional stage_feeders then tries longer joins without rip-up.
    The new copper is written unlocked to `out`
    (the router may move or rip it). Returns {escaped, failed, nets: {net: [escaped,
    failed]}, added, escape (escape.run's report), dog_bones: (vias laid, balls planned)}."""
    import time
    b = load(board)
    sp = Space(b, info, plan=plan, sev=sev or {})
    gr = GridRouter(sp)
    fp = _fill_polys(fills)
    rep = dict(escaped=0, failed=0, nets={}, added=[])
    if balls:
        # whole-package escape plans first (haslam.route.escape): dog-bones and escapes of the
        # ball grids, and the certificate of what no routing can escape under the rules
        from . import escape
        eo = dict(escape_opts or {}, _board=str(board))
        # the fixed dog-bones are laid (measured better under Freerouting than any laid plan);
        # the plan and its certificate are computed for the report (escape_plan false: neither)
        # the plan needs its LP whatever the share: escape_min_s at least (a restart's later
        # attempts reuse it from the cache, escape._cache_get)
        esc = dict(packages=[], blocked=[], laid=0, wanted=0) if eo.get("escape_plan") is False else escape.run(sp, info, eo, log=log,
                         deadline=None if deadline is None else clock_now() + max(
                             float(eo.get("escape_min_s", 45.0)), 0.7 * max(0.0, time_left(deadline))))
        rep["escape"] = esc
        rep["dog_bones"] = escape.dog_bones(sp, info, log=log)    # after the plan: it plans the bare board
    from . import constraints as CN
    if fp and CN.setting_env("escape_ground_vias", board, escape_opts):
        rep["ground_vias"] = ground_vias(sp, b, plan, fp, log=log)
    pending, stage_nets = [], set()
    if (escape_opts or {}).get("stage_feeders"):
        from .hotloop import STAGE_PREFIX, hard_zone
        stage_nets = {z["net"] for z in fills or [] if z.get("net") and
                      (z.get("name") or "").startswith(STAGE_PREFIX) and hard_zone(z["name"])}
    for net in sorted(fp):
        if passed(deadline):
            break
        if not any(it.net == net and it.kind == "pad" for it in sp.pads):
            continue
        widths = widths_of(sp, net, sp.cu[:1])
        st = rep["nets"].setdefault(net, [0, 0])
        ps = parts(sp, fp, net)
        planes = [p for p in ps if any(n.kind == "fill" for n in p)]
        if not planes:
            continue
        for p in ps:
            if passed(deadline):
                break
            if any(n.kind == "fill" for n in p) or not any(n.kind == "pad" for n in p):
                continue
            src = _anchors(p, max(widths) / 2 + 0.02)
            if not src:
                continue
            got = None
            for m in margins:
                x0, y0, x1, y1 = _bounds(src)
                win = box(x0 - m, y0 - m, x1 + m, y1 + m)
                got = _try(gr, sp, net, p, planes, win, widths)
                if got is not None:
                    break
            if got is None:
                st[1] += 1
                rep["failed"] += 1
                if net in stage_nets and len(p) == 1:
                    pending.append((net, p[0].item))
                continue
            st[0] += 1
            rep["escaped"] += 1
    if stage_nets:
        for net, pad in _stage_branches(sp, fp, stage_nets, deadline):
            rep["nets"][net] = [0, 1]
            rep["failed"] += 1
            pending.append((net, pad))
    if pending:
        _stage_feeders(gr, sp, fp, pending, rep, deadline)
    # unlocked: ordinary copper the router may move or rip where a signal needs the room (locked,
    # one escape on fm4dd i2c24io took a channel: 5 -> 10 open)
    # arm E's ground vias and their pad-to-via tracks are written locked: a reserved site, fixed
    # wiring for Freerouting, never ripped or unlocked by the repair loop (bridge fixed_uuids)
    gv = {it.uuid for it in sp.routed if isinstance(it.owner, tuple) and it.owner[:1] == ("escape-gvia",)}
    rep["added"] = _write(sp, board, out, locked=False, lock=gv)
    log(f"plane escapes: {rep['escaped']} escaped, {rep['failed']} left to the router "
        f"({', '.join(f'{n} {a}/{a + f}' for n, (a, f) in rep['nets'].items() if a or f)})")
    return rep
