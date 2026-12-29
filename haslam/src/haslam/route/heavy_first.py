# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Heavy copper first: lay the nets whose tracks burn again, before the light wiring that took their room.

A router that joins every net at the width that fits leaves a 15 A net the gap between signals. Where such a net burns
(haslam.physics.burnt), it is easier to route the signals around wide copper than to widen it between them:

1. lift the burnt nets' own copper and all light wiring (nets whose planned current a Default-width track carries);
2. lay the burnt nets into the free room, largest current first, each terminal joined to the net's copper so far at the
   widest step that fits, from the width for its part's current (critical_physics.track_width) down to the net's class,
   at each step on one layer if it can be, else with vias (power copper sets more beside them);
3. put back the light wiring that the new copper left clear;
4. route what is open (haslam.route.incremental, everything else fixed), then the bridge's last mile.

With `protect` the last mile may not rip the new copper. That keeps it wide, and can leave light nets open; without it,
the last mile may lay it thin again. Neither is better on every board, so the caller tries both and judges the results.

This only makes a candidate. The joint loop (haslam.joint.loop, `final_heavy_first`) widens it with power copper and keeps
it only when it ranks better than the board it had. Copper that is fixed (locked in the input, a stage's, a module's) is
never lifted; a net with a zone of its own is left to that zone.
"""
from __future__ import annotations

import shutil
from collections import defaultdict
from itertools import product
from pathlib import Path

STEP = 0.8      # ratio of the widths tried one after the other: the grid between them, not a limit


def currents(board, inj):
    """{net: A}: the current that flows through each net between its planned terminals."""
    give, take = defaultdict(float), defaultdict(float)
    seen = set()
    for f in board.footprints:
        for p in f.pads:
            k = f"{f.ref}.{p.number}"
            if p.net and k not in seen and inj.get(k):
                seen.add(k)
                (give if inj[k] > 0 else take)[p.net] += abs(inj[k])
    return {n: max(give[n], take[n]) for n in set(give) | set(take)}


def widths(amps, least):
    """Widths to try for a current, widest first, down to `least`."""
    from .critical_physics import track_width
    w, out = track_width(amps), []
    while w > least:
        out.append(round(w, 3))
        w *= STEP
    return out + [least]


def in_the_way(space, light, tracks, vias):
    """Uuids of the `light` tracks and vias nearer to the new copper than the board's own rules allow between the two
    nets: class clearances, custom rules, and hole clearances (constraints.pair_clearances)."""
    from shapely import STRtree
    from shapely.geometry import LineString, Point

    from .arcs import track_coords
    from .constraints import pair_clearances
    # (net, layers, width or diameter, drill or None for a track), on centre lines: a buffered circle is a polygon inside it
    new = [(n, (l,), w, None) for n, l, w, *_ in tracks] + [(n, tuple(space.cu), d, h) for n, _x, _y, d, h, *_ in vias]
    lines = [LineString([p, q]) for _n, _l, _w, p, q, *_ in tracks] + [Point(x, y) for _n, x, y, *_ in vias]
    shapes = list(dict.fromkeys(new))
    tree, cache = STRtree(lines), {}

    def reach(a, b):
        """Centre distance that shapes a and b need, None when they share no layer."""
        if (a, b) not in cache:
            need = []
            for l in set(a[1]) & set(b[1]):
                c = pair_clearances(space.info, space.rb, a[0], b[0], l,
                                    a[2] if a[3] is None else None, b[2] if b[3] is None else None,
                                    None if a[3] is None else a[2:], None if b[3] is None else b[2:])
                need.append(c[("w" if a[3] is None else "v") + ("w" if b[3] is None else "v")])
            cache[a, b] = max(need) + (a[2] + b[2]) / 2 if need else None
        return cache[a, b]
    lost = set()
    for i in light:
        if hasattr(i, "start"):
            me, g = (i.net, (i.layer,), i.width, None), LineString(track_coords(i))
        else:
            me, g = (i.net, tuple(i.layers), i.size, i.drill), Point(i.x, i.y)
        far = max((r for r in (reach(s, me) for s in shapes) if r is not None), default=None)
        if far is None:
            continue
        for k in tree.query(g, predicate="dwithin", distance=far):
            r = reach(new[k], me)
            if r is not None and lines[k].distance(g) < r - 1e-6:
                lost.add(i.uuid)
                break
    return lost


def lay(pcb, nets, inj, amps, log=lambda m: None):
    """Lay `nets` on `pcb` (their copper lifted). Returns (tracks, vias, {net: (joined, failed)}, space): the items
    as critical_write.append_items takes them, locked, and the routing space with the board's rules."""
    from shapely.ops import unary_union

    from . import critical
    from . import critical_write as W
    from .critical_modules import Module, anchor, route_hop
    from .critical_rails import _comp_anchors
    from .width_human import class_width
    s = critical.Session(str(pcb), opts=dict(rails="none", kinds=(), guards=(), complete_mm=0.0, island_mm=0.0,
                                             thermal_spokes=False, place_allocs=False, intent_source="none",
                                             keep_escapes=False), log=lambda m: None)
    sp, ctx = s.space, s.ctx
    from haslam.board.kicad_file import load
    b = load(pcb, rules=True)
    ref = {f.uuid: f.ref for f in b.footprints}
    m = Module(id="heavy_first", kind="rail", spec={}, parts=[])
    layers = list(dict.fromkeys((sp.cu[0], sp.cu[-1])))
    rep = {}
    for net in sorted(nets, key=lambda n: (-amps.get(n, 0.0), n)):
        least = class_width(b, net) or b.rules.netclasses["Default"].track_width
        ts, seen, part = [], set(), defaultdict(float)
        for it in sp.pads:
            if it.net != net or it.kind != "pad" or it.fp is None or (it.fp, str(it.owner[1])) in seen:
                continue
            seen.add((it.fp, str(it.owner[1])))
            t = sp.terminal(it.fp, [it.owner[1]])
            a = abs(inj.get(f"{ref.get(it.fp)}.{it.owner[1]}", 0.0))
            if t is not None and a > 0:           # sense and gate pins of the net are light wiring: routed later
                ts.append(t)
                part[it.fp] += a
        # by the current of their part, whose pins hang together: a 12 A pin must not join over the track of a 1 A pin
        heavy = sorted(((t, part[t.fp]) for t in ts), key=lambda x: (-x[1], -x[0].geom.area))
        if len(heavy) < 2:
            continue
        start = heavy[0][0]
        failed, joined = [], 0
        for _ in heavy:
            comp = sp.component(net, [(start.geom, tuple(start.layers))])
            ids = {id(x) for x in comp}
            rest = [x for x in heavy if not any(x[0] is f for f in failed) and not any(id(i) in ids for i in x[0].items)]
            if not rest:
                break
            geo = unary_union([x.geom.buffer(x.r) if x.r > 0 else x.geom for x in comp])
            t, a = min(rest, key=lambda x: (-x[1], geo.distance(x[0].geom)))
            side = ctx.side_layer(t.fp)
            # the widest that fits, then as few layers: a thin track on one layer is what burnt
            for w, via in product(widths(a, least), (False, True) if len(layers) > 1 else (False,)):
                rt = route_hop(ctx, m, f"heavy:{net}:{t.fp}:{t.pad}", net, [anchor(t)], _comp_anchors(ctx, comp),
                               [w], layers, via=via, via_cost=5.0,
                               layer_factor={l: 1.0 if l == side else 1.5 for l in layers},
                               max_len=2.5 * geo.distance(t.geom) + 5.0, optional=True)
                if rt is not None:
                    break
            if rt is None:
                failed.append(t)
            else:
                joined += 1
        rep[net] = (joined, len(failed))
    tracks = [(it.net, next(iter(it.layers)), it.width, tuple(it.geom.coords[0]), tuple(it.geom.coords[-1]),
               W.new_uuid(), True) for it in sp.routed if it.kind == "track" and it.net in rep]
    vias = [(it.net, it.geom.x, it.geom.y, it.width, it.drill, W.new_uuid(), True)
            for it in sp.routed if it.kind == "via" and it.net in rep]
    log(f"heavy first: {rep} ({len(tracks)} tracks, {len(vias)} vias)")
    return tracks, vias, rep, sp


def relay(project, routed, out, nets, time_s, workdir, seed=0, fixed=(), protect=True, log=lambda m: None):
    """Write to `out` the board `routed` with `nets` laid first and the light wiring routed around them, under
    `project`'s rules and intent. `fixed`: uuids of copper that stays. `time_s`: half for the open connections, the
    rest for the last mile. Returns a report; `laid` is empty, and nothing is written, when no net could be laid."""
    from haslam.board.kicad_file import load
    from haslam.budget import now
    from haslam.physics import burnt

    from . import bridge
    from . import critical_write as W
    from .critical_physics import track_width
    from .incremental import route_open
    from .power_repair import _project, new_items, strip_zones
    t0 = now()
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)

    def path(name):
        p = wd / f"{name}.kicad_pcb"
        _project(project, p)
        return p
    cur = path("cur")
    strip_zones(routed, cur)
    b = load(cur, rules=True)
    inj, _ambient, why = burnt.plan(b, project)
    if why:
        return dict(laid={}, why=why)
    zoned = {z.net for z in b.zones if z.net}
    nets = {n for n in nets if n not in zoned}
    amps = currents(b, inj)
    w0 = b.rules.netclasses["Default"].track_width
    heavy = {n for n, a in amps.items() if track_width(a) > w0} | zoned
    items = list(b.tracks) + list(b.vias)
    held = {i.uuid for i in items if i.locked}
    free = [i for i in items if i.uuid not in held and i.uuid not in fixed]
    own = {i.uuid for i in free if i.net in nets}
    light = [i for i in free if i.net not in heavy and i.net not in nets]
    bare = path("bare")
    W.edit(cur, bare, remove=own | {i.uuid for i in light})
    tracks, vias, laid, space = lay(bare, nets, inj, amps, log=log)
    if not tracks and not vias:
        return dict(laid={}, why="no burnt net could be laid")
    lost = in_the_way(space, light, tracks, vias)
    ours = {x[5] for x in tracks} | {x[5] for x in vias}
    guard = {i.uuid for i in items if i.uuid in fixed}
    if protect:
        guard |= {i.uuid for i in free if i.net in heavy and i.net not in zoned} - own
    kept, railed, opened, joined, done = path("kept"), path("railed"), path("opened"), path("joined"), path("done")
    W.edit(cur, kept, remove=own | lost, lock=guard)
    W.append_items(str(kept), str(railed), tracks=tracks, vias=vias)
    if not protect:
        free_rail = path("free")
        W.edit(railed, free_rail, unlock=ours)
        railed = free_rail
    half = float(time_s) / 2
    o = route_open(str(railed), str(opened), seed=seed, time_s=half, workdir=str(wd / "open"), log=lambda m: None)
    new_items(railed, opened, joined)
    left = max(half, float(time_s) - (now() - t0))
    lm = bridge.last_mile_only(str(railed), str(joined), str(done), time_s=left, seed=seed,
                               workdir=str(wd / "lastmile"), log=lambda m: None) or {}
    if not done.exists():
        shutil.copy2(joined, done)
    W.edit(done, out, unlock=(ours | guard) - held)
    _project(project, out)
    return dict(laid={n: list(v) for n, v in laid.items()}, protect=protect, lifted=len(light), lost=len(lost),
                route_open=o.get("status"), last_mile=lm.get("status"), unconnected=lm.get("unconnected"),
                seconds=round(now() - t0, 1))
