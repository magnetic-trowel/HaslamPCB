# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reusable routed-board operators. Proposals require refill and a downstream gate."""
from dataclasses import dataclass
from collections import defaultdict
from itertools import combinations
from math import pi, cos, sin

import shapely as sh

from haslam.optimization import Registry, Operator
from haslam.route.critical_recheck import pad_poly
from .barrelbank import banks
from .boundary import overlays
from .corridors import Density
from .integrate import board_inside
from .spread import proposals,centerline


@dataclass
class Routing:
    board: object
    fills: dict
    drive: dict
    field: dict
    returns: tuple
    switches: tuple
    protected: tuple
    voids: tuple
    # Process options are explicit. Do not infer via-in-pad permission from a land.
    capped: bool = False
    via: tuple = ()  # diameter, drill, clearance (mm)
    profile: object = None

    @property
    def rails(self):
        return self.drive.keys() - set(self.protected+self.returns+self.switches)


def captures(c):
    """Physical shared copper, independent of layer order. Exclude free-standing via annuli."""
    parts = defaultdict(list)
    blocked = list(c.voids)
    pads = defaultdict(list)
    for net, layers in c.fills.items():
        for layer, gs in layers.items():
            parts[net, layer].extend(gs)
    for f in c.board.footprints:
        for p in f.pads:
            g = pad_poly(f,p)
            blocked.append(g)
            for l in c.board.stackup.copper:
                if l in p.layers or '*.Cu' in p.layers:
                    pads[p.net,l].append(g)
    for t in c.board.tracks:
        g = centerline(t).buffer(t.width/2+.002)
        parts[t.net,t.layer].append(g)
        if t.net in c.protected or t.width <= .161:
            blocked.append(g)
    for v in c.board.vias:
        blocked.append(sh.Point(v.x,v.y).buffer(v.size/2))
    metal = {key:sh.union_all(gs) for key,gs in parts.items()}
    return metal, pads, sh.union_all(blocked)


def barrels(c, *, stitch=False):
    """Rank loaded vias by all layer spans. Stitch return lands toward the largest plane."""
    diameter, drill, gap = c.via
    if not diameter > drill > 0 or not gap > 0:
        raise ValueError("Invalid via process")
    radius = diameter/2
    metal, pads, blocked = captures(c)
    layers = c.board.stackup.copper
    inside = board_inside(c.board).buffer(-radius)
    added = []
    targets = set(c.returns) if stitch else c.rails | set(c.switches)
    for net in sorted(targets - set(c.protected),
                      key=lambda n:(-c.field['loss'].get(n,0),n)):
        foreign = sh.union_all([g for (n,l),g in metal.items() if n!=net])
        free = inside.difference(sh.union_all([foreign,blocked]).buffer(radius+gap+.01))
        planes = {l:metal[net,l] for l in layers if (net,l) in metal}
        if len(planes)<2:
            continue
        if stitch:
            dest = max(planes,key=lambda l:planes[l].area)
            sites = []
            for l,g in planes.items():
                if l == dest:
                    continue
                for piece in sh.get_parts(g):
                    if not any(piece.intersects(p) for p in pads[net,l]):
                        continue
                    shared = piece.intersection(planes[dest]).buffer(-radius-.01).intersection(free)
                    if shared.is_empty:
                        continue
                    for pad in pads[net,l]:
                        if piece.intersects(pad):
                            sites.append(sh.shortest_line(pad,shared).coords[-1])
        else:
            common = sh.union_all([a.intersection(b) for a,b in combinations(planes.values(),2)])
            shared = common.buffer(-radius-.01).intersection(free)
            sites = []
            for (n,x,y),w in sorted(c.field['barrels'].items(),key=lambda p:-p[1]):
                if net!=n or w<=0:
                    continue
                for d in (diameter+gap+.03, diameter*1.5+gap, 2*diameter+gap):
                    ring = [(x+d*cos(i*pi/8), y+d*sin(i*pi/8)) for i in range(16)]
                    site = next((xy for xy in ring if shared.covers(sh.Point(xy))),None)
                    if site:
                        sites.append(site)
                        break
        for x,y in sites:
            p = sh.Point(x,y)
            if free.covers(p):
                added.append(dict(net=net,x=x,y=y,size=diameter,drill=drill))
                blocked = blocked.union(p.buffer(radius))
                free = free.difference(p.buffer(diameter+gap+.01))
    return added


def stitch_directions(reports, source, observer):
    """Worst raw pin peak slope per siemens, including ties and mesh disagreement.

    Negative across every sampled mesh suggests a proposal. Do not use these
    infinitesimal slopes as finite-via scores or as a production acceptance gate.
    """
    import math
    rows = {}
    pitches = set()
    reference = None
    for report in reports:
        pitch = report["pitch"]
        if pitch in pitches:
            raise ValueError("duplicate stitch mesh")
        pitches.add(pitch)
        ob, = [o for o in report["observations"] if o["id"] == "pickup.peak"
               and o["scope"]["source"] == source and o["scope"]["observer"] == observer]
        if any(ob.get(k) for k in ("open", "invalid", "invalid_why")):
            raise ValueError("invalid stitch observation")
        fund, edge = (ob["transfer"][key] for key in ("fund", "edge"))
        z = complex(*fund["z"])
        b = edge["z"][1]
        points = report["corners"][source]
        context = (report["board"], report["mesh"]["nsub"], fund["f_Hz"], edge["f_Hz"],
                   [(p["I_A"], p.get("I_pk_A"), p.get("D"), p["t_i_s"]) for p in points])
        if reference is not None and context != reference:
            raise ValueError("stitch board or excitation changed")
        reference = context
        if not all(math.isfinite(v) for v in ob["values"]):
            raise ValueError("nonfinite stitch observation")
        worst = max(ob["values"])
        active = [p for p, v in zip(points, ob["values"], strict=True) if v == worst]
        seen = set()
        for f, e in zip(fund["stitch_gradients"], edge["stitch_gradients"], strict=True):
            key = tuple(f[k] for k in ("net", "x", "y"))
            if key in seen or key != tuple(e[k] for k in ("net", "x", "y")):
                raise ValueError("ambiguous stitch site")
            seen.add(key)
            row = rows.setdefault(key, dict(net=key[0], x=key[1], y=key[2], slopes=[]))
            if "unresolved" in f or "unresolved" in e:
                row.setdefault("unresolved", []).append(pitch)
                continue
            dz = complex(*f["dZ_dG_ohm2"])
            db = e["dZ_dG_ohm2"][1]
            df = (z.conjugate()*dz).real / abs(z) if z else abs(dz)
            de = (db if b > 0 else -db if b < 0 else abs(db)) / (math.tau * edge["f_Hz"])
            slope = max(df*2/pi*abs(sin(pi*p.get("D", .5)))*p["I_A"]
                        + de*p.get("I_pk_A", p["I_A"])/p["t_i_s"] for p in active)
            if not math.isfinite(slope):
                raise ArithmeticError("invalid peak slope")
            row["slopes"].append(dict(pitch_mm=pitch, V_per_S=slope))
        if seen != rows.keys():
            raise ValueError("stitch coverage changed")
    if not pitches or not rows:
        raise ValueError("no stitch measurements")
    for row in rows.values():
        if len(row["slopes"]) + len(row.get("unresolved", ())) != len(pitches):
            raise ValueError("stitch coverage changed")
        if "unresolved" not in row:
            row["worst_slope"] = max(item["V_per_S"] for item in row["slopes"])
    return sorted(rows.values(), key=lambda row: (row.get("worst_slope", math.inf), row["net"], row["x"], row["y"]))


def directed_stitches(vias, reports, source, observer):
    """Partition the proposed through vias by the consistency of the predicted direction.

    Keep process dimensions and the control group for refilled comparisons.
    """
    def key(site):
        return site["net"], site["x"], site["y"]

    vias = list(vias)
    candidates = {key(v): v for v in vias}
    rows = stitch_directions(reports, source, observer)
    if len(candidates) != len(vias) or set(candidates) != {key(row) for row in rows}:
        raise ValueError("stitch proposals differ from probed locations")
    groups = dict(descending=[], ascending=[], uncertain=[])
    for row in rows:
        group = "uncertain"
        if "unresolved" not in row:
            if row["worst_slope"] < 0:
                group = "descending"
            elif all(v["V_per_S"] > 0 for v in row["slopes"]):
                group = "ascending"
        groups[group].append(candidates[key(row)])
    return groups


def growth(c):
    profile = c.profile or Density(c.board,c.field['samples'],c.field['amps'])
    return proposals(c.board,c.fills,sorted(c.rails),c.field['amps'],limit=None,
                     profile=profile,protected=c.protected,growth_only=True)['zones']


def switch_pours(c):
    """Keep plated alternatives, but require actual switch copper.

    A winding on the device face may have no barrels at all. Grow around
    its loaded surface segments, without also expanding unrelated rails.
    """
    targets = set(c.switches).intersection(c.drive).difference(c.protected+c.returns)
    if not targets:
        return []
    plated = overlays(c.board,c.fills,c.field['loss'],voids=c.voids,
                      exclude=c.returns+c.protected,layers=c.board.stackup.copper)
    if any(z["net"] in targets for z in plated):
        return plated
    profile = c.profile or Density(c.board,c.field['samples'],c.field['amps'])
    zones = proposals(c.board,c.fills,sorted(targets),c.field['amps'],limit=None,
                      profile=profile,protected=c.protected,growth_only=True)['zones']
    if c.voids:
        from haslam.route.stage_fill import clip_additions
        zones = clip_additions(dict(zones=zones), (), c.voids)["zones"]
    return zones


def paired_landings(c):
    """Carry a hot through via sideways on two short copper collars.

    Unlike a bare duplicate this can relieve a narrow neck with no shared
    capture. Retain the original barrel. Never assume in-pad permission.
    """
    diameter, drill, gap = c.via
    if not diameter > drill > 0 or not gap > 0:
        raise ValueError("Invalid via process")
    metal, pads, blocked = captures(c)
    allowed = (c.rails | set(c.switches)) - set(c.protected)
    inside = board_inside(c.board).buffer(-diameter/2-.02)
    plated = {(v.net, v.x, v.y):v for v in c.board.vias if not getattr(v,'locked',False)}
    zones, vias = [], []
    keep = list(c.voids)
    keep.extend(sh.LineString([t.start,t.end]).buffer(t.width/2+.01)
                for t in c.board.tracks if t.net in c.protected or t.width<=.161)
    for key,w in sorted(c.field['barrels'].items(),key=lambda p:-p[1]):
        net,x,y = key
        if w<=0 or net not in allowed or key not in plated:
            continue
        at = sh.Point(x,y)
        if any(at.intersects(p) for (n,l),gs in pads.items() for p in gs):
            continue
        anchors = [l for l in c.board.stackup.copper
                   if (net,l) in metal and metal[net,l].intersects(at)]
        if len(anchors)<2:
            continue
        mask = sh.union_all(keep+[g for (n,l),g in metal.items() if n!=net]+
                            [p for (n,l),gs in pads.items() if n!=net for p in gs])
        d = (plated[key].size+diameter)/2+gap+.04
        for i in range(16):
            p = sh.Point(x+d*cos(i*pi/8),y+d*sin(i*pi/8))
            if not inside.covers(p) or blocked.distance(p)<diameter/2+gap+.01:
                continue
            shape = sh.LineString([at,p]).buffer(diameter/2+.02,quad_segs=4)
            if shape.distance(mask)<gap+.01:
                continue
            for layer in anchors:
                zones.append(dict(net=net,layer=layer,outline=list(shape.exterior.coords)[:-1],holes=[]))
            vias.append(dict(net=net,x=p.x,y=p.y,size=diameter,drill=drill))
            blocked = blocked.union(p.buffer(diameter/2))
            keep.append(shape)
            break
    return dict(vias=vias,zones=zones)


def shortcuts(c):
    """Oblique bypasses between actual same-net plated contacts on any face."""
    zones = []
    metal, _, blocked = captures(c)
    for net in sorted(c.rails,key=lambda n:(-c.field['loss'][n],n)):
        if not c.field['loss'][net]:
            continue
        vs = [v for v in c.board.vias if v.net==net]
        for layer in c.board.stackup.copper:
            foreign = sh.union_all([g for (n,l),g in metal.items() if n!=net and l==layer])
            free = board_inside(c.board).difference(foreign.buffer(.24)).difference(blocked.buffer(.22))
            for a,b in combinations(vs,2):
                line = sh.LineString([(a.x,a.y),(b.x,b.y)])
                # Preserve landing clearance around both endpoints, use existing
                # copper to close the gap to the protected annulus.
                own = metal.get((net,layer),sh.Polygon())
                if own.distance(sh.Point(a.x,a.y))>0 or own.distance(sh.Point(b.x,b.y))>0:
                    continue
                for g in sh.get_parts(line.buffer(min(a.size,b.size)).intersection(free)):
                    if (g.geom_type=='Polygon' and g.difference(own).area>.05 and
                            len(sh.get_parts(g.intersection(own)))>=2):
                        zones.append(dict(net=net,layer=layer,outline=list(g.exterior.coords)[:-1],
                                          holes=[list(h.coords)[:-1] for h in g.interiors]))
    return zones


def terminal(c, additional):
    drive = {k:v for k,v in c.drive.items() if k not in c.protected}
    return banks(c.board,drive,additional=additional,voids=c.voids)


def portfolio():
    """A generator can emit zero legal sites. The runner records that separately."""
    return {
        'paired_landings': ('mixed',paired_landings,('drill','linear')),
        'loaded_pairs': ('vias',barrels,('drill','linear')),
        'return_stitches': ('vias',lambda c:barrels(c,stitch=True),('drill','return','linear')),
        'terminal_pair': ('vias',lambda c:terminal(c,1),('capped','linear')),
        'terminal_bank': ('vias',lambda c:terminal(c,2),('capped','linear')),
        'one_sided': ('zones',growth,('linear',)),
        'oblique_bypass': ('zones',shortcuts,('linear',)),
        'parallel_pour': ('zones',lambda c:overlays(c.board,c.fills,c.field['loss'],voids=c.voids,
            exclude=c.returns+c.switches+c.protected,layers=c.board.stackup.copper),('linear',)),
        'switch_pour': ('zones',switch_pours,('linear','switch')),
    }


# Deliberately independent of the current implementation table.
REQUIRED = ('paired_landings','loaded_pairs','return_stitches','terminal_pair','terminal_bank',
            'one_sided','oblique_bypass','parallel_pour','switch_pour')


def obstacle_view(c):
    """Conservative strokes for linear proposal generators only.

    Bound chord error on both sides. Realization, DRC and field extraction
    still operate on the original arcs and widths.
    """
    from copy import copy
    from dataclasses import replace
    from haslam.board.geom import ARC_TOL, arc_points, circle_center
    if not any(t.mid for t in c.board.tracks):
        return c
    board = copy(c.board)
    board.tracks = []
    for t in c.board.tracks:
        if not t.mid:
            board.tracks.append(t)
            continue
        if circle_center(t.start, t.mid, t.end) is None:
            raise ValueError("Degenerate copper arc " + t.uuid)
        points = arc_points(t.start, t.mid, t.end, ARC_TOL)
        # Even a near-full circle of radius below tolerance needs coverage.
        margin = ARC_TOL * (2 if len(points) == 2 else 1)
        for i, (a, b) in enumerate(zip(points, points[1:])):
            board.tracks.append(replace(t, start=a, end=b, mid=None, width=t.width + 2*margin,
                                        uuid=f"{t.uuid}:chord:{i}"))
    return replace(c, board=board)


def explore(c, evaluate, *, trace=None, extra=None, insist=()):
    """Evaluate against the same parent. The adapter owns DRC, physics and export."""
    unavailable = {}
    if not c.via:
        unavailable['drill'] = 'No through-via process supplied'
    if not c.capped:
        unavailable['capped'] = 'Filled and capped via-in-pad not authorized'
    if not c.returns:
        unavailable['return'] = 'No return plane designated'
    if not c.switches:
        unavailable['switch'] = 'No switching nets designated'
    try:
        c = obstacle_view(c)
    except ValueError as exc:
        unavailable['linear'] = str(exc)
    def operator(name,kind,generate,needs):
        def run(ctx):
            items = generate(ctx)
            spec = dict(vias=[],zones=[])
            if kind=='mixed':
                spec = items
            else:
                spec[kind] = items
            count = len(spec['vias'])+len(spec['zones'])
            if not count:
                return dict(proposed=0, evaluated=0, reason='No qualifying copper or legal site')
            result = evaluate(name,spec)
            if not result or ('objectives' not in result and not result.get('rejected')):
                raise ValueError(f'Missing assessment of {name}')
            nets = sorted({p["net"] for p in spec["vias"] + spec["zones"]})
            return dict(proposed=count, vias=len(spec['vias']), zones=len(spec['zones']), nets=nets,
                        evaluated=int('objectives' in result), result=result)
        return Operator(name,run,needs)
    registry = Registry().register(*(operator(k,*v) for k,v in portfolio().items()))
    for name, spec in (extra or {}).items():
        registry.register(operator(name,*spec))
    return registry.execute(c,required=REQUIRED,unavailable=unavailable,trace=trace,insist=insist)


def compare(parent, base, realize, *, trace, insist=(), extra=None):
    """One round on any adapter. No file formats, part names or layouts assumed.

    realize(name, spec) must return either a rejection reason or (Routing,
    objective samples) on the refilled, reopened and rule-checked geometry.
    Keep the parent, require the full axis set and forbid sense degradation.
    """
    from collections import Counter
    from haslam.optimization import CoverageError, frontier, intervals

    trace.clear()
    trace['complete'] = False
    boxes = {'parent':intervals(base)}
    expected = boxes['parent'].keys()

    # Compare on the KiCad nanometre grid. Rounding raw coordinates to
    # 10 nm before and after 1 nm serialization can straddle a half-step.
    def key(net,x,y,drill,size):
        return (net,*(format(float(v),".6f") for v in (x,y,drill,size)))

    def signature(vias):
        return Counter(key(v.net,v.x,v.y,v.drill,v.size) for v in vias)

    def measure(name,spec):
        answer = realize(name,spec)
        if isinstance(answer,str) and answer:
            return dict(rejected=answer)
        child, samples = answer
        box = intervals(samples)
        if box.keys()!=expected:
            raise CoverageError('Objective loss in '+name)
        before,after = signature(parent.board.vias),signature(child.board.vias)
        wanted = Counter(key(v['net'],v['x'],v['y'],v['drill'],v['size']) for v in spec['vias'])
        if before+wanted != after:
            raise CoverageError('Via mismatch after refill in '+name)
        def zones(board):
            return Counter((z.net,l) for z in board.zones for l in z.layers)
        if zones(parent.board)+Counter((z['net'],z['layer']) for z in spec['zones']) != zones(child.board):
            raise CoverageError('Pour mismatch after refill in '+name)
        import numpy as np
        taps = parent.field['offset']
        if child.field['offset'].keys()!=taps.keys():
            raise CoverageError('Missing sense observations in '+name)
        for k, values in child.field['offset'].items():
            if np.shape(values)!=np.shape(taps[k]) or not np.isfinite(values).all():
                raise CoverageError('Invalid sense observations in '+name)
            if np.any(np.abs(values)>np.abs(taps[k])+1e-8):
                return dict(rejected='sense degradation', measured=box)
        boxes[name] = box
        return dict(objectives={k:x for k,(x,y) in box.items()},intervals=box,
                    via_delta=len(child.board.vias)-len(parent.board.vias))

    explore(parent,measure,trace=trace,insist=insist,extra=extra)
    trace['complete'] = False
    front = frontier(boxes)
    for name,event in trace['operators'].items():
        event['retained'] = name in front
    trace['complete'] = True
    return front,boxes
