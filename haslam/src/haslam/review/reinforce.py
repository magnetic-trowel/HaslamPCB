# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compose compatible power-path edits before the native refill trial.

Current enters and leaves a layer at pads and barrels. Contact pairs guide
shortcuts on either face, including the return. No rail role or minimum
useful current is inferred from its name or initial width.
"""
from collections import defaultdict
from copy import copy
from dataclasses import replace
import math

import shapely as sh

from haslam.board.model import Track
from . import distribute as D
from .copper_reuse import ContactScreen
from .fills import _areas
from .guarded import _land_masks, _masks
from .guide import Space
from .probe import _clearance
from .refine import grow
from .summary import digest


def _line(t):
    return sh.LineString([t.start, t.end])


def _reserve(t):
    return D.memo.cached(_cap,tuple(t.start),tuple(t.end),t.width)


def _cap(a,b,width):
    # Keep the chord approximation outside the requested circular ends.
    return sh.LineString([a,b]).buffer(width/2/math.cos(math.pi/64),quad_segs=16)


def _view(source):
    view = copy(source)
    view.board = replace(source.board, tracks=list(source.board.tracks), vias=list(source.board.vias))
    view._shapes = defaultdict(list, {l:list(items) for l, items in source._shapes.items()})
    view._plated = defaultdict(list, {l:list(items) for l, items in source._plated.items()})
    view.fills = {n:{l:list(gs) for l, gs in layers.items()} for n, layers in source.fills.items()}
    return view


def _compact_added(snapshot, view, net):
    """New compact metal, in mm² summed across layers, before native refill.

    The composer only adds pours on compact nodes. Count their provisional
    clipped metal once, excluding prior pads, traces, fills and every bore.
    """
    area = 0.
    for layer, fills in view.fills.get(net, {}).items():
        old = snapshot.fills.get(net, {}).get(layer, ())
        extra = fills[len(old):]
        if not extra:
            continue
        occupied = [g for n,g,_ in snapshot._shapes.get(layer, ()) if n == net]
        occupied.extend(hole for _,hole in view._plated.get(layer, ()))
        occupied.extend(snapshot._holes)
        area += sh.union_all(extra).difference(sh.union_all(occupied)).area
    return area


def _contacts(view, net, row):
    """Contacts on each face, including injection by a loaded via."""
    layers = defaultdict(list)
    for key, g, ll in view.pads.get(net, ()):
        current = row["injection_A"].get(key, 0.)
        if current:
            for l in ll:
                layers[l].append((current, g))
    vias = {(v.x,v.y): v for v in view.board.vias if v.net == net}
    for x, y, layer, current, watts in row["vias"]:
        v = vias.get((x,y))
        if not v or not watts or layer not in v.layers:
            continue
        i = v.layers.index(layer)
        if i+1 < len(v.layers):
            g = sh.Point(x,y).buffer(v.size/2)
            layers[layer].append((-current,g))
            layers[v.layers[i+1]].append((current,g))
    total = sum(i for i in row["injection_A"].values() if i > 0)
    for l, contacts in layers.items():
        sinks = [[-i,p] for i,p in contacts if i < 0]
        for amps,p in sorted(contacts,key=lambda k:-k[0]):
            # A nearby, nearly idle barrel should not attract an entire
            # rail. Match larger throughflows first and spend each once.
            while amps > 0 and sinks:
                j = max(range(len(sinks)),key=lambda k:(min(amps,sinks[k][0]),-p.distance(sinks[k][1])))
                current,q = sinks[j]
                take = min(current,amps)
                amps -= take
                if current <= take:
                    sinks.pop(j)
                else:
                    sinks[j][0] -= take
                if p.disjoint(q):
                    yield l, p, q, min(1.,take/total)
    # An idle transition can be the missing link between a loaded pad and
    # a conductive plane. Give each driven pad an alternate access point.
    # Never pair two idle barrels on the basis of numerical residuals.
    for key,p,ll in view.pads.get(net, ()):
        amps = abs(row["injection_A"].get(key, 0.))
        if not amps:
            continue
        for l in ll:
            nearby = []
            for x,y,_,_,_ in row["vias"]:
                v = vias.get((x,y))
                if not v or l not in v.layers:
                    continue
                q = sh.Point(x,y).buffer(v.size/2)
                if p.disjoint(q):
                    nearby.append(q)
            if nearby:
                yield l, p, min(nearby,key=p.distance), amps/total


def _access(view, net, row, blocked):
    """Try one parallel barrel on a loaded transition, with short access arms.

    Require a direct copper contact or a legal arm back to the existing via
    on both faces. Reserve the whole pair atomically. A disconnected arm
    alone is never emitted.
    """
    b = view.board
    loss = defaultdict(float)
    flow = defaultdict(float)
    total = sum(i for i in row["injection_A"].values() if i > 0)
    for x,y,_,amps,watts in row["vias"]:
        loss[x,y] += watts
        flow[x,y] = max(flow[x,y],abs(amps)/total)
    screen = None
    for via in sorted((v for v in b.vias if v.net == net and v.type == "through" and
                       list(v.layers) == list(view.z) and flow[v.x,v.y]*v.size >= D._GRID),
                      key=lambda v:-loss[v.x,v.y]):
        d = max(via.size, via.drill+b.rules.hole_to_hole) + 2*b.rules.max_error + 2.e-6
        if screen is None:
            screen = ContactScreen(view)
            space = Space(view)
        best = None
        for i in range(16):
            x = round(via.x+d*math.cos(i*math.pi/8),6)
            y = round(via.y+d*math.sin(i*math.pi/8),6)
            new = replace(via, x=x, y=y, uuid="")
            disk = sh.Point(x,y).buffer(via.size/2)
            if any(blocked(net,l,disk) for l in via.layers):
                continue
            check = screen.contacts(new)
            if check is None:
                continue
            arms = []
            for l in [via.layers[0],via.layers[-1]]:
                # A grazed annulus can conduct through a tiny corner. Connect
                # the centers unless the new drill already sits over metal.
                if l in check and any(
                        n == net and g.covers(sh.Point(x,y)) for n,g,_ in view._shapes[l]):
                    continue
                t = Track("",net,l,via.size,(via.x,via.y),(x,y))
                room,_ = space.room(t)
                w = math.floor(min(via.size, room-2.e-6 if room is not None else via.size)*1.e6)/1.e6
                if w <= 0 or w < b.rules.track_min or blocked(net,l,_line(t).buffer(w/2)):
                    break
                arms.append(replace(t,width=w))
            else:
                # For fixed material and barrel geometry compare the series
                # sheet resistance of the arms in squares per mm thickness.
                cost = sum(_line(t).length/(t.width*view.thickness[t.layer]) for t in arms)
                if best is None or cost < best[0]:
                    best = cost, new, arms
                    if not arms:
                        break
        if best:
            return best[1:]


def _released_widths(snapshot, report, allowed, fixed, compact, *, extra_watts=None):
    """Let a wide stroke reclaim part of an editable, still connected fill."""
    movable = D.movable_ids(snapshot,allowed)
    shadow = _view(snapshot)
    for l, shapes in shadow._shapes.items():
        shadow._shapes[l] = [r for r in shapes if id(r[1]) not in movable]
    widths = grow(shadow,report,fixed=fixed,compact=compact,extra_watts=extra_watts)["alternative"].get("tracks",{})
    room = D._Room(snapshot, allowed)
    cuts = {}
    for t in snapshot.board.tracks:
        if t.uuid not in widths:
            continue
        line = _line(t)
        changes = {}
        for n, plane, can_move in room.shapes[t.layer]:
            if n == t.net or not can_move:
                continue
            zones = [z for z in snapshot.board.zones if z.net == n and t.layer in z.layers]
            gap = max(_clearance(snapshot.board,t.net),_clearance(snapshot.board,n),
                      *(z.clearance for z in zones))
            radius = widths[t.uuid]/2 + gap
            if plane.distance(line) > radius:
                continue
            key = n,t.layer,id(plane)
            cut = D._halo(line,radius)
            if key in cuts:
                cut = cut.union(cuts[key])
            web = max((z.min_thickness for z in zones), default=0.)
            if not room.preserves(t.layer,plane,cut.buffer(room.tol+web/2),n):
                del widths[t.uuid]
                break
            changes[key] = cut
        else:
            cuts.update(changes)
    return widths, cuts


def _compose(snapshot, report, order, widths, cuts, donor, compact, kind, masks, *, pulsed=None):
    view = _view(snapshot)
    guard, lands = masks
    def blocked(n,l,g):
        return kind == "balanced" and any(m is not None and m.intersects(g)
                                        for m in (guard.get(l), lands.get((n,l))))
    geometry = dict(tracks=[], vias=[], pours=[], pending=[
        "native zone refill, open nets, DRC, masks, land balance and plating",
        "current sharing, loop, pickup and every changed return after refill"])
    nets, changes = set(), {}
    for n,l,_ in cuts:
        if n not in nets:
            for layer, items in view.fills[n].items():
                view.fills[n][layer] = [p for g in items for p in _areas(
                    g.difference(cuts[n,layer,id(g)]) if (n,layer,id(g)) in cuts else g)]
            nets.add(n)
    if pulsed and cuts:
        # The sheet screen and obstacle query must see identical predicted
        # plane apertures. Never apply them to the saved source.
        for layer,items in view._shapes.items():
            view._shapes[layer] = [(n, g.difference(cuts[n,layer,id(g)]), tag)
                                   if (n,layer,id(g)) in cuts else (n,g,tag) for n,g,tag in items]
    for i,t in enumerate(view.board.tracks):
        if t.uuid in widths and t.net in order:
            resized = replace(t,width=widths[t.uuid])
            g = _reserve(resized)
            if blocked(t.net,t.layer,g):
                continue
            view.board.tracks[i] = resized
            view._shapes[t.layer].append((t.net,g,None))
            changes[t.uuid] = widths[t.uuid]
            nets.add(t.net)

    def add(t):
        view.board.tracks.append(t)
        view._shapes[t.layer].append((t.net,_reserve(t),None))
        geometry["tracks"].append(dict(net=t.net,layer=t.layer,width=t.width,
                                       start=list(t.start),end=list(t.end)))
        nets.add(t.net)

    corridors = defaultdict(list)
    for net in order:
        row = report["results"][net]
        states = [row]
        if pulsed and net in pulsed:
            from .bank import states as pulse_states
            states.extend(pulse_states(pulsed[net]))
            states.sort(key=lambda state:-state["loss_W"])
        parallel = next((v for state in states if (v:=_access(view,net,state,blocked))),None)
        if parallel:
            via, arms = parallel
            for t in arms:
                add(t)
            view.board.vias.append(via)
            center = sh.Point(via.x,via.y)
            drill = center.buffer(via.drill/2)
            annulus = center.buffer(via.size/2).difference(drill)
            for l in via.layers:
                view._plated[l].append((net,drill))
                view._shapes[l].append((net,annulus,None))
            geometry["vias"].append(dict(net=net,at=[via.x,via.y],size=via.size,drill=via.drill,
                                          layers=[via.layers[0],via.layers[-1]]))
            nets.add(net)
        space = Space(view)
        seen = set()
        pairs = (c for state in states for c in _contacts(view,net,state))
        for l,p,q,share in sorted(pairs,key=lambda c:-c[3]):
            a,b = [tuple(round(v,6) for v in g.centroid.coords[0]) for g in (p,q)]
            key = l,min(a,b),max(a,b)
            if a == b or key in seen:
                continue
            seen.add(key)
            width = share*min(math.sqrt(p.area),math.sqrt(q.area))
            t = Track("",net,l,width,a,b)
            capacity,_ = space.room(t)
            w = math.floor(min(width,capacity-2.e-6 if capacity is not None else width)*1.e6)/1.e6
            if w > 0 and w >= view.board.rules.track_min:
                shape = _line(t).buffer(w/2)
                if (not blocked(net,l,shape) and
                        not D._union([g for k,g,_ in view._shapes[l] if k==net]).covers(shape)):
                    add(replace(t,width=w))
            if kind == "paired" and width >= D._GRID:
                radius = math.sqrt(width*_line(t).length)
                corridors[net,l].append((_line(t).buffer(radius,quad_segs=3),p,q))

    room = D._Room(view, set(), board_clearance=bool(pulsed))
    claims = defaultdict(dict)
    extended = False
    for p in donor["geometry"].get("pours", []):
        n,l = p["net"],p["layer"]
        if n not in order and not (kind != "balanced" and n in compact):
            continue
        shape = sh.Polygon(p["ring"])
        claims[l][n] = claims[l][n].union(shape) if n in claims[l] else shape
        if kind != "paired":
            geometry["pours"].append(p)
        nets.add(n)
    for (n,l), choices in corridors.items():
        for desired,p,q in choices:
            free = room.free(n,l,desired,claims[l],False)
            if not free:
                continue
            clear, own, _ = free
            core = clear.buffer(-D._ZONE_WEB/2,quad_segs=2)
            for g in _areas(core.buffer(D._ZONE_WEB/2,quad_segs=2).simplify(room.tol)):
                if not all(g.intersection(contact).area >= D._ZONE_WEB**2 for contact in (p,q)):
                    continue
                old = claims[l].get(n,sh.Polygon())
                if g.difference(old.union(own)).area <= D._ZONE_WEB**2:
                    continue
                claims[l][n] = old.union(g)
                nets.add(n)
                extended = True
    for l,by_net in claims.items():
        for n,g in by_net.items():
            if kind == "paired":
                # Submit the union once per layer. Keep existing holes.
                parts, g = D._zone_parts(g)
                if not parts:
                    continue
                for part in parts:
                    geometry["pours"].append(dict(net=n,layer=l,ring=[list(x) for x in part.exterior.coords[:-1]]))
            free = room.free(n,l,g,{},False)
            if free:
                view.fills.setdefault(n,{}).setdefault(l,[]).extend(_areas(free[0]))
    if not changes and not any(geometry[k] for k in ("tracks","vias")) and not extended and not (pulsed and geometry["pours"]):
        return
    edit = dict(geometry=geometry)
    if changes:
        edit["tracks"] = changes
    return view, dict(kind=kind, edit=edit, nets=sorted(nets), exposed_planes=sorted({n for n,_,_ in cuts}))


def propose(snapshot, loads, *, report, trials, fixed=(), compact=(), pitch=.5, limit=3):
    """Offer measured sheet-screen hypotheses. Preserve the unedited parent."""
    D._controls(loads,pitch,fixed,compact,None,limit)
    if (report.get("board_sha256") != snapshot.saved.board_sha256 or
            report.get("fill_inputs_sha256") != digest(snapshot.saved.inputs) or
            report.get("loads_sha256") != digest(loads)):
        raise ValueError("report does not match source, rules and loads")
    b = snapshot.board
    locked = {obj.net for items in (b.tracks,b.vias,b.zones) for obj in items if obj.locked}
    live = {n for n in loads if "error" not in report["results"][n]} - locked - set(fixed)
    compact = set(compact)
    order = sorted(live-compact,key=lambda n:(-report["results"][n]["loss_W"],n))
    result = dict(trials=[], skipped={}, model="Provisional additive sheet solve. Native refill required.")
    if not order:
        result["skipped"]["all"] = "no editable loaded rail"
        return result
    sources = {t["kind"]:t for t in trials if set(t["nets"]) <= live and not t.get("exposed_planes")}
    room = D._Room(snapshot,set())
    masks = _masks(snapshot, compact | set(fixed), room), _land_masks(snapshot,room)
    widths = grow(snapshot,report,fixed=fixed,compact=compact)["alternative"].get("tracks",{})
    seen = set()
    for kind in ("paired", "balanced", "reinforced"):
        source = sources.get("guarded" if kind=="balanced" else "distribution")
        if not source:
            result["skipped"][kind] = "missing eligible pour donor"
            continue
        try:
            w, cuts = _released_widths(snapshot,report,set(order),fixed,compact) if kind=="paired" else (widths,{})
            built = _compose(snapshot,report,order,w,cuts,source,compact & live,kind,masks)
            if not built:
                result["skipped"][kind] = "no additional screened copper"
                continue
            view,trial = built
            key = digest(trial["edit"])
            if key in seen:
                continue
            seen.add(key)
            delta, drop = {}, {}
            for n in trial["nets"]:
                row = view.solve(n,loads[n],pitch=pitch)
                original = report["results"][n]
                if original.get("pitch_mm") != pitch:
                    original = snapshot.solve(n,loads[n],pitch=pitch)
                if "error" in row or "error" in original:
                    raise ValueError(f"{n} {row.get('error') or original['error']}")
                delta[n] = row["loss_W"] - original["loss_W"]
                drop[n] = row["drop_V"]
            if sum(delta.values()) >= 0:
                result["skipped"][kind] = "no predicted reduction in summed probe loss"
                continue
            trial["estimated_delta_W"] = delta
            trial["estimated_drop_V"] = drop
            added = trial["estimated_compact_added_mm2"] = {}
            for n in sorted(compact):
                try:
                    added[n] = _compact_added(snapshot, view, n)
                except sh.errors.GEOSException:
                    # Missing telemetry must not change trial selection.
                    added[n] = None
            result["trials"].append(trial)
            if len(result["trials"]) == limit:
                break
        except (ValueError, OverflowError, sh.errors.GEOSException) as exc:
            result["skipped"][kind] = str(exc)
    return result
