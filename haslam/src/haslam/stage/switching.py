# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Host adapter for the M19m placement/router and M19n field operators."""
from copy import deepcopy
from types import SimpleNamespace
import math

import numpy as np
import shapely as sh
from haslam.board.model import Track, Via
from haslam.board.transform import to_board
from . import powerpack, orient, redistribute, boundary, operating, converter
from .commutation import switch_nodes


def winding_screen(board, cell, drive):
    """Rated DC stress per distinct switch state on tracks and lands alone.

    The eventual refill can redistribute current. Never count an unfilled
    zone outline as conducting copper or use this estimate as a sign-off.
    """
    from haslam.physics.width import physics_net
    from haslam.route.critical_recheck import _z_of, pad_poly
    from haslam.route.critical_physics import heat_law
    copper, z = _z_of(board)
    thickness = dict(zip(copper, board.stackup.cu_thickness))
    rating = cell["winding_limit_A"]
    rows = []
    for net in switch_nodes(cell):
        pads = []
        for f in board.footprints:
            for p in f.pads:
                if p.net != net:
                    continue
                layers = [l for l in copper if l in p.layers or "*.Cu" in p.layers]
                if layers:
                    land = pad_poly(f, p, layers[0])
                    if any(not land.equals(pad_poly(f,p,l)) for l in layers[1:]):
                        raise ValueError(f"layer-dependent land on {net}")
                    pads.append((f"{f.ref}.{p.number}", land, layers))
        states = drive[net]
        seen = set()
        for i, values in enumerate(zip(*states.values(), strict=True)):
            inj = {k:float(v) for k,v in zip(states, values) if v}
            key = tuple(inj.items())
            if not inj or key in seen:
                continue
            seen.add(key)
            if not math.isclose(sum(inj.values()), 0., abs_tol=1e-10) or not inj.keys() <= {p[0] for p in pads}:
                raise ValueError(f"incomplete winding contacts on {net}")
            # Use the width gate's board reference for the film coefficient.
            rise = float(cell.get("trace_rise_c") or 10.)
            result = physics_net(net, board.tracks, board.vias, pads, {}, inj, rating, rise,
                                 outer={copper[0], copper[-1]}, t_of=thickness, z=z,
                                 board_h=z[copper[-1]], law=heat_law(), precise=True, sheet_thermal=True)
            if result["resistance_model"] != "sheet":
                raise ValueError(f"{net}: {result.get('resistance_note') or result['resistance_model']}")
            rows.append(dict(net=net, state=i, rise_C=result["hot_rise_c"], density_A_mm2=result["j_a_mm2"]))
        if not seen:
            raise ValueError(f"no active winding state on {net}")
    axes = {"winding_"+k:max(r[k] for r in rows) for k in ("rise_C", "density_A_mm2")}
    if not all(math.isfinite(v) and v >= 0 for v in axes.values()):
        raise ValueError("invalid winding estimate")
    return axes, rows


def winding_clearances(board, cell, routing_A):
    """Use the host's actual pour gap on rated trials, retaining the baseline offer.

    At a fine pitch lead, extra local clearance can consume much of a
    winding's exit. KiCad still applies pair rules during refill and DRC.
    """
    if routing_A is None or board.rules is None:
        return {}
    from .copper import net_clearance
    return {net: net_clearance(board, net) or .2 for net in switch_nodes(cell)}


def terminals(board, cell):
    """Balanced layout probes between switch, winding and capacitor terminals.

    A unit commutation state measures transfer resistance when current is
    unknown. This is a routing excitation, not a claim of delivered power.
    """
    roles, nets = cell["roles"], cell["nets"]
    ic, = roles["controller"]
    coil, = roles["inductor"]
    floating = cell["topology"]=="floating_buck"
    buck = cell["topology"]=="buck" or floating
    hot = roles["input_caps" if buck else "output_caps"]
    cold = roles.get("output_caps" if buck else "input_caps",[])
    drive = {}
    amp = cell.get("current_A") or 1.
    if not math.isfinite(amp) or amp<=0:
        raise ValueError("invalid switching current")

    paired=cell["topology"]=="buck_boost_4switch"
    split=False
    def branch(net, a, b, active=None):
        def pins(refs):
            if not buck and not paired and net==nets["gnd"] and ic in refs:
                from haslam.circuit.roles import switch_emitter
                dedicated=sorted({ic+"."+p.number for f in board.footprints if f.ref==ic
                                  for p in f.pads if p.net==net and switch_emitter(getattr(p,"pinfunction",""))})
                if dedicated:
                    return dedicated
            if net==nets["gnd"] and ic in refs:
                from haslam.excite.dc import ground_terminals
                return sorted(set(ground_terminals((ic+"."+p.number,getattr(p,"pintype",""),
                    getattr(p,"pinfunction","")) for f in board.footprints if f.ref==ic
                    for p in f.pads if p.net==net)))
            return sorted({f.ref+"."+p.number for f in board.footprints if f.ref in refs
                           for p in f.pads if p.net==net})
        x,y = pins(a),pins(b)
        if not x or not y:
            raise ValueError("no paired power terminals on "+net)
        state=np.full(2 if paired or floating or split else 1,float(amp))
        if active is not None:
            state[1-active]=0.
        row=drive.setdefault(net,{})
        for pins,sign in ((x,1.),(y,-1.)):
            for pin in pins:
                row[pin]=row.get(pin,0.)+sign*state/len(pins)

    switches = set(roles.get("switches",[])) | {ic}
    if floating:
        # The common series path carries inductor current in BOTH states.
        # Only the on state draws from the input capacitor. During freewheel
        # the diode returns to its positive terminal through the same bus.
        diode, = roles["rectifier"]
        shunt = roles["series_shunt"]
        branch(nets["vin"],hot,shunt,0)
        branch(nets["gnd"],[ic],hot,0)
        branch(nets["sw"],[coil],[ic],0)
        branch(nets["sw"],[coil],[diode],1)
        branch(nets["vin"],[diode],shunt,1)
        branch(nets["vout"],shunt,cold)
        branch(nets["output_return"],cold,[coil])
        return drive,[([ic,diode,cap],amp**2/len(hot)) for cap in hot]
    if paired:
        # In charge the winding returns through the output low side.
        # In discharge it draws from the input low side. Never merge
        # the two ground injections into a cancelling average current.
        # A discrete controller may sense either switch node. Never
        # inject winding current at its sense or gate-driver pins.
        devices=cell.get("devices") or dict.fromkeys(("in_high","in_low","out_high","out_low"),ic)
        hi,lo,oh,ol=([devices[k]] for k in ("in_high","in_low","out_high","out_low"))
        branch(nets["sw"],hi,[coil],0)
        branch(nets["sw"],lo,[coil],1)
        branch(nets["sw_out"],[coil],ol,0)
        branch(nets["sw_out"],[coil],oh,1)
        from .commutation import bank_path,return_path
        for net,a,b in bank_path(cell,"in",hi,cold)+return_path(cell,"out",cold,ol):
            branch(net,b,a,0)
        for net,a,b in bank_path(cell,"out",oh,hot)+return_path(cell,"in",hot,lo):
            branch(net,a,b,1)
        loops=[(list(dict.fromkeys([ic,*sorted(switches),cap,coil])),amp**2/2) for cap in cold+hot]
        return drive,loops
    from .commutation import switch_legs
    hi,lo=switch_legs(board,cell)
    if not hi or not lo:
        raise ValueError("unresolved switching leg or series path")
    # Separate high and low conduction instead of sharing one current
    # between mutually exclusive switch pads. With no cold bank use the
    # hot bank ground as the return probe for the low-side path.
    split=hi!=lo
    if split:
        for active,device in enumerate((hi,lo)):
            a,b=(device,[coil]) if buck else ([coil],device)
            branch(nets["sw"],a,b,active)
        if buck:
            branch(nets["vin"],hot,hi,0)
            if cold:
                branch(nets["gnd"],cold,hot,0)
            branch(nets["gnd"],cold or hot,lo,1)
        else:
            branch(nets["vout"],hi,hot,0)
            if cold:
                branch(nets["gnd"],hot,cold,0)
            branch(nets["gnd"],lo,cold or hot,1)
    else:
        branch(nets["sw"],hi,[coil])
        branch(nets["vin" if buck else "vout"],hot,hi)
        branch(nets["gnd"],lo,hot)
    if cold:
        if buck:
            branch(nets["vout"],[coil],cold)
        else:
            branch(nets["vin"],cold,[coil])
    loops = [(list(dict.fromkeys([*hi,*lo,cap,coil])),amp**2) for cap in hot]
    return drive,loops


def state_weights(drive):
    """Use all routed conduction states, including single-node freewheel loops."""
    sizes={len(amps) for row in drive.values() for amps in row.values()}
    if len(sizes)!=1 or not next(iter(sizes)):
        raise ValueError("inconsistent conduction states")
    n,=sizes
    return (1./n,)*n


def pose(board, moves):
    for f in board.footprints:
        f.x,f.y,f.rot = moves[f.ref]
        for p in f.pads:
            p.x,p.y = to_board(p.lx,p.ly,f.x,f.y,f.rot,f.side)


def local(board,cell,extra=()):
    refs = {r for values in cell["roles"].values() for r in values} | set(extra)
    parts = [f for f in board.footprints if f.ref in refs]
    if (len(board.stackup.copper)<2 or len(parts)!=len(refs) or
            any(f.locked or f.side!="F" or not f.pads for f in parts)):
        raise ValueError("requires movable front components and at least two copper layers")
    b = deepcopy(board)
    b.footprints = deepcopy(parts)
    for f in b.footprints:
        f.pads=converter.layout_pads(f)
        if not any(p.net for p in f.pads):
            raise ValueError("member without electrical terminals")
    if len(b.stackup.copper)>2:
        # The local routing canvas uses only outer foil and through barrels.
        # Preserve the physical span. All host solves use the original stack.
        s=b.stackup
        distance=sum(s.gaps)+sum(s.cu_thickness[1:-1])
        s.er=[sum(s.gaps)/sum(d/e for d,e in zip(s.gaps,s.er))]
        s.copper=[s.copper[0],s.copper[-1]]
        s.gaps=[distance]
        s.cu_thickness=[s.cu_thickness[0],s.cu_thickness[-1]]
    b.tracks,b.vias,b.zones,b.keepouts = [],[],[],[]
    pose(b,{f.ref:(0.,0.,0.) for f in parts})
    area = 0
    from .relax_host import envelope
    for f in b.footprints:
        x,y,w,h = envelope(f)
        area += (w-x+2)*(h-y+2)
        f.value = f.fields.get("MPN") or f.value
    # A local search canvas, cropped to actual geometry before host fitting.
    extent = max(16,math.ceil(1.65*math.sqrt(area)))
    b.outline = [sh.box(0,0,extent,extent)]
    return b


def attached(board, local):
    """Transport footprint-owned rule areas with their owner before extraction."""
    from shapely.affinity import translate,rotate
    by_id = {f.uuid:f for f in local.footprints}
    source = {f.uuid:f for f in board.footprints}
    for k in board.keepouts:
        if k.footprint not in by_id or k.outline is None:
            continue
        f = by_id[k.footprint]
        old = source[k.footprint]
        g = translate(rotate(k.outline,old.rot-f.rot,origin=(old.x,old.y)),f.x-old.x,f.y-old.y)
        yield k,g


def check_attached(board,local):
    for k,g in attached(board,local):
        if k.vias and any(g.distance(sh.Point(v.x,v.y))<=v.size/2 for v in local.vias):
            raise ValueError("via in moving footprint keepout")
        if k.tracks and any((not k.layers or t.layer in k.layers or
                any("*" in l or "&" in l for l in k.layers)) and
                g.distance(sh.LineString([t.start,t.end]))<=t.width/2 for t in local.tracks):
            raise ValueError("track in moving footprint keepout")


def contact_screen(board,drive,weights,alternatives,*,moments):
    """Keep each plated hole on the board. Screen possible lead locations
    separately so a duplicate pin never creates a zero-ohm connection."""
    options={key:range(len(alternatives[key])) for rows in drive.values() for key in rows if key in alternatives}
    if not options:
        return operating.operating(board,{},drive,weights,pitch=.2,moments=moments), None
    losses=[]
    worst=None
    for indices in operating.assignments(options):
        field=operating.operating(board,{},drive,weights,pitch=.2,moments=moments,lead_indices=indices)
        losses.append(field["watts"])
        if worst is None or field["watts"]>worst["watts"]:
            worst=field
    return worst,dict(pins=list(options),cases=len(losses),
                      assumption="one lead per repeated pin, worst local sheet loss",
                      range_W=[min(losses),max(losses)])


def host_envelope(board, module):
    """Request a repack only if no quarter-turn can fit the usable host bounds.

    A successful access proposal already certifies a fit. Absence of a
    proposal alone proves nothing, so compare the whole rigid footprint
    including tracks and barrels before spending another routing trial.
    """
    if module.get("host_poses") or module.get("current_path_poses"):
        return None
    from .integrate import StagePose
    sp = StagePose(board, module)
    if sp.why or sp.inside is None or sp.inside.is_empty or sp.cy_all.is_empty:
        return None
    def spans(g):
        x, y, u, v = g.bounds
        return u-x, v-y
    w, h = spans(sp.inside)
    a, b = spans(sp.cy_all)
    def fits(x, y):
        return x <= w+1e-7 and y <= h+1e-7
    if fits(a, b) or fits(b, a):
        return None
    # Keep the long dimension of the baseline parallel to the host's.
    return (w, h) if (a >= b) == (w >= h) else (h, w)


def _split_necks(board, state, caps):
    """Localize a clearance bottleneck to spans of one local track width.

    Keep the router's logical nets aligned with physical tracks. The union
    of the round-ended pieces is the original capsule before growth.
    """
    plan, lines, widths, vias = state
    child = deepcopy(board)
    child.tracks = []
    spans, sizes = [], []
    for track, (net, z, a, b), width in zip(board.tracks, lines, widths, strict=True):
        count = 1
        if 0 < width < caps.get(track.net, 0):
            count = max(1, math.ceil(math.dist(a,b) / width))
        points = np.linspace(a,b,count+1) if count > 1 else (a,b)
        for start, end in zip(points, points[1:]):
            piece = deepcopy(track)
            piece.start, piece.end = tuple(start), tuple(end)
            piece.uuid = str(len(spans))
            child.tracks.append(piece)
            spans.append((net,z,piece.start,piece.end))
            sizes.append(width)
    return child, (plan,spans,np.array(sizes),vias)


def switch_offset(board, cell, state, limit, *, spread=False, steer=False, taper=False):
    """Offer pad-scale switch-node growth without altering the quiet baseline."""
    from .shoulder import continuous
    from .commutation import clear_tracks
    plan, lines, widths, vias = state
    ports = set(cell["roles"]["controller"] + cell["roles"]["inductor"])
    caps = {}
    for net in switch_nodes(cell):
        lands = [min(p.size) for f in board.footprints if f.ref in ports for p in f.pads if p.net == net]
        if lands:
            cap = min(limit, max(lands) if spread else min(lands))
            if any(t.net == net and t.width < cap for t in board.tracks):
                caps[net] = cap
    if not caps:
        return None
    if taper:
        board, state = _split_necks(board, state, caps)
        if len(state[1]) == len(lines):
            return None
        plan, lines, widths, vias = state
    restricted = tuple(plan.voids) + tuple(g for k, g, _, _ in plan.areas if k.tracks)
    gap = .206
    if spread:
        # A fine-pitch lead constrains its own exit, not the whole winding.
        # Use the host clearance for this trial, then recheck all pairs.
        gaps = winding_clearances(board, cell, cell.get("winding_limit_A"))
        gap = max(gaps.values(), default=.2) + .006
    shifted, new = continuous(plan.board, lines, widths, vias, caps, gap=gap, limit=limit,
                              voids=restricted, steer=steer)
    if not np.any(new > widths):
        return None
    candidate = deepcopy(board)
    for t, (_, _, a, b), w in zip(candidate.tracks, shifted, new, strict=True):
        t.start, t.end, t.width = a, b, float(w)
    blocked = set()
    clear_tracks(candidate, .2, blocked=blocked)
    if blocked:
        raise ValueError("switch offset blocked by pair rule")
    changes = []
    for i, (t, old) in enumerate(zip(candidate.tracks, board.tracks)):
        shift = max(math.dist(t.start, old.start), math.dist(t.end, old.end))
        if t.width < old.width + 2*shift - 1e-10:
            raise ValueError("switch offset lost parent copper after pair clearance")
        new[i] = t.width
        if t.width > old.width:
            changes.append(dict(net=t.net, before_mm=old.width, after_mm=t.width, offset_mm=shift))
    if not changes:
        return None
    return candidate, (plan, shifted, new, vias), changes


def variant(board, cell, seed, store, extra=(), prior=None, *, avoid=False, feedback=None, pair_rules=False,
            reserve=(), envelope_mm=None, offsets=None, routing_A=None):
    b = local(board,cell,extra)
    if envelope_mm is not None:
        # powerpack and orient both reserve 1 mm on each edge of the
        # local routing canvas. The host's edge allowance is already
        # excluded from envelope_mm. Exact fit is still checked later.
        _, _, w, h = b.outline[0].bounds
        x, y = envelope_mm
        b.outline = [sh.box(0, 0, min(w, x+2), min(h, y+2))]
    roles,nets = cell["roles"],cell["nets"]
    drive,loops = terminals(b,cell)
    from .commutation import cycles,screen
    paths=cycles(b,cell)
    directed=bool(paths) and (seed//6+seed)%4!=0
    if directed:
        loops=[(list(dict.fromkeys(r for r,_ in path)),(cell.get("current_A") or 1.)**2/len(paths))
               for path in paths]
    plane = nets["gnd"]
    # Keep the original family alongside narrower spacing and width
    # envelopes. Final track widths still come from obstacle clearance.
    spacing = (1.,.25,.125,.375,.5,.18)[seed%6]
    negotiated=bool(feedback and feedback.get("negotiated"))
    if negotiated:
        # Compress the packing envelope with signal pressure. Width is
        # re-negotiated against the resulting geometry and actual contacts.
        lanes=len(feedback.get("links",()))
        spacing/=math.sqrt(1+lanes/max(1,len(feedback["paths"])))
    from .integrate import pad_clearance_failures
    repack=[]
    for attempt in range(3):
        xy = powerpack.arrange(b,seed,drive,(plane,),loops=loops,spacing=spacing)
        poses = orient.orient(b,xy,drive,loops,feedback=(feedback or {}).get("paths",()),
                              response=(feedback or {}).get("response",()),
                              corridors=feedback.get("local_pressure") if negotiated else None,
                              passes=6 if feedback else 4 if directed else 2,
                              cycles=paths if directed else (),diagonal=True,plane=plane,
                              spacing=spacing,step=max(.125,.5*spacing))
        moves={f.uuid:(*poses[f.ref],"F") for f in b.footprints}
        failures=list(pad_clearance_failures(board,moves))
        if not failures:
            break
        repack.append(dict(spacing_mm=spacing,failures=failures))
        spacing=max(spacing+max(f["required_mm"]-f["distance_mm"] for f in failures),
                    max(f["required_mm"] for f in failures))
    else:
        raise ValueError("insufficient intercomponent pad clearance")
    pose(b,poses)
    # The router needs one escape target per continuous pin. Preserve
    # all physical copper and holes for extraction, export and validation.
    from haslam.place.legalize import pad_shape
    original = {f.ref:f.pads for f in b.footprints}
    compound = []
    alternatives = {}
    for f in b.footprints:
        pins = {}
        for p in f.pads:
            pins.setdefault(p.number,[]).append(p)
        if len(pins)==len(f.pads):
            continue
        f.pads = []
        for group in pins.values():
            if len(group)==1:
                f.pads.extend(group)
                continue
            land = max(group,key=lambda p:pad_shape(p).area if "F.Cu" in p.layers else -1)
            if (land.number and land.net and all(p.kind=="thru_hole" and p.drill
                    and p.net==land.net and {"F.Cu","B.Cu"}<=set(p.layers) for p in group)):
                if all(pad_shape(p).intersection(pad_shape(q)).area<1.e-10
                       for j,p in enumerate(group) for q in group[:j]):
                    alternatives[f.ref+"."+land.number]=group
                else:
                    compound.append(f.ref+"."+land.number)
                f.pads.extend(group)
                continue
            if ("F.Cu" not in land.layers or any(p.net!=land.net or
                    not pad_shape(land).buffer(1e-7).covers(pad_shape(p)) for p in group)):
                raise ValueError("disjoint compound contact")
            representative = deepcopy(land)
            if any("B.Cu" in p.layers for p in group):
                if not any(p.drill for p in group):
                    raise ValueError("compound contact lacks a plated connection")
                representative.drill = max(p.drill for p in group)
            f.pads.append(representative)
            compound.append(f.ref+"."+land.number)
    # Route returns explicitly. Never assume authorization for capped vias.
    # A refillable host plane supplements but need not close these paths.
    from . import egress
    areas=[(k,g,.2,.6) for k,g in attached(board,b) if k.tracks or k.vias] if avoid else []
    if reserve:
        areas.extend(egress.reservations(b,reserve,.2,.6))
    # Scale the occupancy of the balanced state paths together. A declared
    # winding design maximum is not a simultaneous operating point. Keep
    # placement and the reported sheet probe on the original excitation.
    demand = drive
    if routing_A is not None:
        factor = routing_A / (cell.get("current_A") or 1.)
        demand = {n:{pin:np.asarray(v)*factor for pin,v in row.items()} for n,row in drive.items()}
    (lines,width),_,vias,attempts,state = redistribute.negotiate(
        b,demand,{},seed,aggressors=list(switch_nodes(cell)),sensitive=cell.get("sensitive",[]),
        pitch=.1 if routing_A is not None else .125, tries=18 if routing_A is not None else 10,
        prioritize_after=4,price=42,plane=None,escape=False,oblique=True,prior=prior,pair_rules=pair_rules,
        areas=areas,
        wire=.2,diam=.6,gap=.2,limit=min(3.1,.8+3*spacing))
    for f in b.footprints:
        f.pads = original[f.ref]
    b.tracks = [Track(str(i),n,b.stackup.copper[-z],float(w),a,c)
                for i,((n,z,a,c),w) in enumerate(zip(lines,width))]
    b.vias = [Via("v"+str(i),layers=b.stackup.copper,**v) for i,v in enumerate(vias)]
    from .commutation import clear_tracks
    blocked=set()
    clipped=clear_tracks(b,.2,blocked=blocked)
    if blocked and not pair_rules:
        return variant(board,cell,seed,store,extra,prior,avoid=avoid,feedback=feedback,pair_rules=True,
                       reserve=reserve,envelope_mm=envelope_mm,offsets=offsets,routing_A=routing_A)
    if clipped:
        for i,t in enumerate(b.tracks):
            width[i]=t.width
    try:
        check_attached(board,b)
    except ValueError:
        if avoid:
            raise
        # Retry with the transported rules on the escape grid. Keep the
        # original fast path and all already legal candidates.
        return variant(board,cell,seed,store,extra,prior,avoid=True,feedback=feedback,pair_rules=pair_rules,
                       reserve=reserve,envelope_mm=envelope_mm,offsets=offsets,routing_A=routing_A)
    def emit(b, state):
        lines = state[1]
        weights=state_weights(drive)
        field,contact_cases=contact_screen(b,drive,weights,alternatives,moments=bool(feedback))
        # Attribute sheet loss to the closest track of the same net and layer.
        heat = np.zeros(len(lines))
        for (n,layer),samples in field["samples"].items():
            ids = [i for i,t in enumerate(b.tracks) if t.net==n and t.layer==layer]
            if not ids:
                continue
            tree = sh.STRtree([sh.LineString([b.tracks[i].start,b.tracks[i].end]) for i in ids])
            for points,watts in samples:
                np.add.at(heat,np.asarray(ids)[tree.nearest(sh.points(points))],watts)
        zones,_,area = boundary.evolve(state,drive,heat,3,store)
        gaps = winding_clearances(board, cell, routing_A)
        for z in zones:
            geom = sh.Polygon(z["outline"],z["holes"])
            if geom.is_valid:
                b.zones.append(SimpleNamespace(net=z["net"],layers=[z["layer"]],outline=geom,
                    priority=1,clearance=gaps.get(z["net"], .2),min_thickness=.2,connect="solid"))
        uid = roles["controller"][0]
        recipe = converter.template(b,1,controller=uid,fixtures=(),
            ports=roles.get("input_caps",[])+roles.get("output_caps",[]),
            roles={v:k for k,v in nets.items()},refs={f.ref:f.ref for f in b.footprints},
            cell_kind="buck" if cell["topology"]=="floating_buck" else cell["topology"])
        # These are all owned traces, including shifted endpoints and ground
        # returns. Fixture pruning would sever real routes at grid-snapped pads.
        from haslam.board.transform import to_local
        anchor = next(f for f in b.footprints if f.ref==uid)
        def rel(pt):
            return list(to_local(*pt,anchor.x,anchor.y,anchor.rot,anchor.side))
        recipe["tracks"] = [dict(net=t.net,layer=t.layer,width=t.width,a=rel(t.start),b=rel(t.end)) for t in b.tracks]
        recipe["vias"] = [dict(net=v.net,x=rel((v.x,v.y))[0],y=rel((v.x,v.y))[1],
                               size=v.size,drill=v.drill) for v in b.vias]
        recipe["coverage"].update(internal_tracks=len(b.tracks),internal_vias=len(b.vias))
        recipe["placement_engine"] = "M19m"
        if len(board.stackup.copper)>2:
            recipe["stack"]=board.stackup.to_dict()
        module = converter.bind(board,recipe)
        if module["source"]["cell"]!=cell["cell"]:
            raise ValueError("ambiguous cell binding")
        module["source"].update(trial=seed)
        if cell.get("leg_ids"):
            module["source"]["leg_ids"]=cell["leg_ids"]
        module["objectives"] = ["watts","switch_area"]
        module["values"] = [float(field["watts"]),float(area)]
        plan = state[0]
        metrics = dict(compound=compound,placed=len(poses),paths=len(plan.paths),reused=plan.hits,
                       tries=attempts,sheet_W=float(field["watts"]),zones=len(b.zones),
                       vias=len(vias),tracks=len(lines),straightened=plan.straightened)
        metrics["unassigned_lands"]=sorted(f.ref+"."+p.number for f in b.footprints for p in f.pads if not p.net)
        if routing_A is not None:
            metrics["routing_demand_A"] = module["source"]["routing_demand_A"] = routing_A
            metrics["winding_clearance_mm"] = gaps
            metrics["routing_pitch_mm"] = plan.pitch
        if repack:
            metrics["pad_repack"]=repack
        if contact_cases:
            metrics["contact_cases"]=contact_cases
        if cell["topology"]=="floating_buck":
            metrics["current_screen"]=dict(state_weights=list(weights),load_boundary="differential output bank",
                                           assumption="equal conduction intervals for routing")
        metrics.update(screen(b,cell,paths),negotiated=negotiated,packing_mm=spacing,clearance_caps=clipped,pin_cycles=len(paths),directed=directed)
        if pair_rules:
            metrics["pair_reroute"]=dict(residual_nets=sorted(blocked))
        if len(board.stackup.copper)>2:
            metrics.update(canvas="outer foil and through barrels",host_layers=len(board.stackup.copper))
        if feedback and feedback.get("transfers"):
            from .guidance import transfers
            branches=[dict(p) for p in feedback["paths"]]
            z=transfers(b,{},branches,feedback["hz"],pitch=.2)
            from .loop_response import response
            closed=response(b,branches,paths)
            if closed:
                metrics["flux_mm2"]=max(c["area_mm2"] for c in closed)
                metrics["closure_mm"]=max(c["closure_mm"] for c in closed)
            metrics["port_ohm"]=sum(g["mean_ohm"] for g in z.values())
            metrics["port_hz"]=feedback["hz"]
        module["screen"]={k:metrics[k] for k in ("loop_mm","switch_mm2","exposure")}
        if cell.get("winding_limit_A"):
            try:
                axes, rows = winding_screen(b, cell, drive)
                metrics["winding_screen"] = dict(basis="tracks_only_dc", amps=cell["winding_limit_A"], states=rows)
                module["screen"].update(axes)
            except Exception as exc:
                metrics["winding_screen"] = dict(unavailable=str(exc)[:300])
        try:
            evidence=egress.inspect(board,b,drive,attached(board,b))
        except Exception as exc:
            # This local screen can add a retry, never discard a valid parent.
            evidence=dict(ports=[],trapped=[],unknown=[dict(error=str(exc)[:300])])
        if reserve:
            evidence["reserved"]=[p["net"] for p in reserve]
        metrics["pin_egress"]=evidence
        if not evidence["unknown"]:
            module["screen"]["trapped_ports"]=len(evidence["trapped"])
        return module,metrics,plan.paths

    pending = []
    note = {}
    if offsets is not None:
        modes = ["switch_offset"]
        if cell.get("winding_limit_A"):
            modes.extend(("switch_spread", "switch_steer", "switch_taper"))
        for key in modes:
            try:
                trial = switch_offset(b, cell, state, min(3.1, .8 + 3*spacing),
                                      spread=key != "switch_offset", steer=key in ("switch_steer","switch_taper"),
                                      taper=key == "switch_taper")
                if trial is None:
                    note[key] = dict(status="no additional width")
                elif any(len(trial[0].tracks)==len(old[0].tracks) and
                         all((a.start,a.end,a.width) == (b.start,b.end,b.width)
                             for a,b in zip(trial[0].tracks,old[0].tracks,strict=True)) for _,old in pending):
                    note[key] = dict(status="duplicate")
                else:
                    pending.append((key,trial))
            except Exception as exc:
                note[key] = dict(status="unavailable", reason=str(exc)[:300])
    result = emit(b, state)
    for key, trial in pending:
        try:
            candidate, route_state, changes = trial
            check_attached(board, candidate)
            module, metrics, _ = emit(candidate, route_state)
            metrics[key] = dict(status="candidate", changes=changes)
            module["source"][key] = True
            offsets.append((module, metrics))
            note[key] = dict(status="offered", count=len(changes))
        except Exception as exc:
            note[key] = dict(status="unavailable", reason=str(exc)[:300])
    result[1].update(note)
    return result


def _host_key(path, fills, components):
    """Exact identity within one dispatch, including the independent refill."""
    import hashlib
    import json
    def digest(p):
        return hashlib.sha256(p.read_bytes()).digest() if p.is_file() else None
    project = tuple(digest(path.with_suffix(ext)) for ext in
                    (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".haslam_intent.json"))
    # The evaluator discovers these reports if present. A cache entry
    # cannot substitute for rechecking geometry or operating evidence.
    reports = tuple(digest(path.parent / name) for name in ("drc.json", "score/drc.json"))
    copper = tuple((net, layer, tuple(hashlib.sha256(g.wkb).digest() for g in parts))
                   for net, layers in fills.items() for layer, parts in layers.items())
    return project, reports, copper, json.dumps(components, sort_keys=True, allow_nan=False)


def pickup_target(observations):
    """Pick the largest resolved switching contribution anywhere on the host."""
    candidates = []
    for ob in observations:
        if ob["id"] != "pickup.peak" or any(ob.get(k) for k in ("invalid", "invalid_why", "open")):
            continue
        scope = ob["scope"]
        if scope.get("source_kind") == "cell" and ob.get("transfer"):
            candidates.append((max(ob["values"]), scope["source"], scope["observer"]))
    if candidates:
        peak, source, observer = max(candidates)
        return dict(source=source, observer=observer, peak_V=peak)


def stitch_operators(path, target, components, receipt):
    """Share one reciprocal study between two additive proposals on one parent."""
    from . import evidence, opportunities
    from haslam.excite import evaluate
    groups = {}

    def propose(ctx, single):
        if not groups:
            groups.update(single=[], directed=[])
            sites = opportunities.barrels(ctx, stitch=True)
            receipt.update(target=target, sites=len(sites))
            if not target or len(sites) < 2:
                receipt["reason"] = "no switching pickup" if not target else "no distinct subset"
                return []
            source, observer = target["source"], target["observer"]
            facts = evidence.bind(ctx.board, components) if components else None
            reports = []
            try:
                for pitch in (.25, .20):
                    ev = evaluate.evaluate(str(path), controller_evidence=facts, fills=ctx.fills,
                                           sources=[source], transfer_probe=observer, pitch=pitch,
                                           stitch_sites=sites, log=lambda *_: None)
                    reports.append(ev)
                    receipt.setdefault("meshes", []).append(dict(pitch=pitch, seconds=ev["seconds"]))
                parts = opportunities.directed_stitches(sites, reports, source, observer)
            except (ValueError, ArithmeticError, RuntimeError, MemoryError) as exc:
                receipt["reason"] = f"{type(exc).__name__}: {exc}"
                return []
            receipt["counts"] = {k: len(v) for k,v in parts.items()}
            best = parts["descending"]
            groups["single"] = best[:1]
            if 1 < len(best) < len(sites):
                groups["directed"] = best
        return groups["single" if single else "directed"]

    needs = ("drill", "return", "linear")
    return {"return_single": ("vias", lambda c: propose(c, True), needs),
            "return_directed": ("vias", lambda c: propose(c, False), needs)}


def host_objectives(ev):
    """Physical axes only. Keep legacy scores and intent prices in diagnostics."""
    from .population import objectives
    axes = objectives(ev)
    for ob in ev["observations"]:
        if ob["id"] != "pickup.peak":
            continue
        name = ob["scope"]["observer"]
        for case, value in (("nominal", ob["values"][0]), ("worst", max(ob["values"]))):
            key = f"pickup.peak/{case}/{name}"
            axes[key] = max(axes.get(key, -math.inf), float(value))
    return axes


def host_preference(result, samples):
    """Choose a delivery from the conservative front without pruning it further.

    The same Study iterates identical lead cases, pitches and temperatures for
    each board. A shared mesh bias on an unchanged axis must not veto a gain
    elsewhere. Require no sampled regression and a separated gain on one axis.
    """
    from haslam.optimization import intervals
    boxes = result["intervals"]
    passing = {}
    for key in result["front"]:
        if key == "host":
            continue
        for k in ("host", key):
            if intervals(samples[k]) != boxes[k]:
                raise ValueError("host preference samples disagree with intervals")
        gain = sorted(axis for axis in boxes["host"] if boxes[key][axis][1] < boxes["host"][axis][0])
        if not gain:
            continue
        pairs = list(zip(samples["host"], samples[key], strict=True))
        delta = {axis: max(child[axis]-parent[axis] for parent, child in pairs) for axis in boxes["host"]}
        if all(d <= 0 for d in delta.values()):
            passing[key] = dict(separated=gain, maximum_delta=delta, cases=len(pairs))
    # The next pipeline stage needs a working board. Never break a trade-off
    # using a weighted score. Keep all alternatives for the caller.
    def better(a, b):
        differences = [x[k] - y[k] for x, y in zip(samples[a], samples[b], strict=True) for k in x]
        return max(differences) <= 0 and min(differences) < 0
    eligible = [k for k in passing if not any(better(j, k) for j in passing if j != k)]
    selected = min(eligible, default="host")
    return selected, passing


def refine(path, cell, folder, *, components=None, host_cache=None):
    """Expand the host frontier with the shared operator portfolio.

    Reopen each proposal, enforce the host rules and require non-regression
    across the mesh envelope and the routed evaluator before replacement.
    """
    from haslam.board.kicad_file import load
    from haslam.route import drc
    from haslam.route.critical_recheck import fills_of
    from haslam.excite import evaluate
    from haslam.physics.coverage import verified
    from . import additive, study, evidence
    import shutil

    def defects(p):
        from collections import Counter
        report = drc.run(str(p),str(p.parent/"check.json"),cache=False)
        return len(report["unconnected_items"]), dict(Counter(
            v["type"] for v in report["violations"] if v["severity"]=="error"))

    parent = drc.stage_board(path,path,folder/"host")
    opens,errors = defects(parent)
    if opens or errors:
        return dict(complete=False,reason=f"refinement blocked by {opens} opens and {sum(errors.values())} DRC errors",
                    opens=opens,errors=errors)
    b = load(parent)
    drive,_ = terminals(b,cell)
    nets = cell["nets"]
    solver = study.Study(drive,state_weights(drive),(nets["gnd"],),switch_nodes(cell),
        tuple(cell.get("sensitive",())),via=(.6,.3,.2),pitches=(.3,.2),sheet_only=True,
        lead_cases=tuple(operating.lead_cases(b,drive)))
    paths = {"host":parent}
    coverage = {}
    unavailable = {}
    from haslam.route.host_close import core_zones, lost_core
    from haslam.route.stage_fill import clip_additions
    protected = []
    original_zones = set()
    retention = {}

    def read(key,p):
        from time import monotonic
        start = monotonic()
        raw = []
        board,fills = load(p),fills_of(p, raw_zones=raw)
        if key == "host":
            original_zones.update(s["uuid"] for s in raw)
            protected.extend(core_zones(raw))
            ids = {s["uuid"] for s in protected}
            if any((z.name or "").startswith("haslam-pst:") and not z.name.endswith(":spread")
                   and z.uuid not in ids for z in getattr(board,"zones",())):
                raise ValueError("incomplete specialist fill evidence")
        elif protected:
            loss = lost_core(protected, raw)
            retention[key]["lost_mm2"] = loss
            if loss:
                return "protected fill loss"
        if key != "host":
            deposited = sorted({s["net"] for s in raw if s["uuid"] not in original_zones
                                and any(s["layers"].values())})
            retention[key]["filled_nets"] = deposited
            if key.endswith("/switch_pour") and not set(deposited).intersection(solver.switches):
                return "no switch pour after refill"
        # Only the routed host assessment is cell-independent. Always
        # regenerate the local study and evaluate all its alternatives.
        token = _host_key(p, fills, components) if host_cache is not None else None
        if host_cache is not None and token in host_cache:
            source, metrics, cost = host_cache[token]
            coverage[key] = dict(deepcopy(metrics), reused_from=source, seconds=monotonic()-start)
            board_cost[id(board)] = dict(cost)
            return board,fills
        facts=evidence.bind(board,components) if components else None
        ev = evaluate.evaluate(str(p),controller_evidence=facts,pitch=.42,cell_pitch=.21,nsub=2,n_corners=2,
                               fills=fills,log=lambda *_:None)
        if not verified(ev) or not ev["total"]["complete"] or not ev["cells"]:
            missing=ev["capabilities"].get("missing") or ev["total"].get("not_computed",[])
            unavailable[key]=dict(missing=missing,notes=[n for n in ev.get("notes",[]) if n.startswith("DC:")],
                                  questions=ev.get("questions",[]))
            return None
        coverage[key] = dict(cells=len(ev["cells"]),evidence=evidence.receipt(ev,facts),harm=ev["total"]["robust"],
                             worst=ev["total"]["worst"])
        # Include all host rails in the comparison. The local commutation
        # probe cannot see a long supply path or the connector return.
        loss = {}
        for observation in ev["observations"]:
            metric = observation["id"]
            if metric in ("loss.copper","loss.copper_ac"):
                loss[metric] = float(observation["values"][0])
        if "loss.copper" not in loss or not all(math.isfinite(x) for x in loss.values()):
            raise ValueError("missing routed copper loss")
        routed = host_objectives(ev)
        board_cost[id(board)] = dict(routed)
        coverage[key].update(routed, seconds=monotonic()-start, pickup_target=pickup_target(ev["observations"]))
        if host_cache is not None:
            host_cache[token] = (dict(cell=cell["cell"], candidate=key),
                                 deepcopy(coverage[key]), dict(board_cost[id(board)]))
        return board,fills

    def realize(key,name,spec):
        child = key+"/"+name
        requested = len(spec["zones"])
        # The comparison checks the exact serialized addition counts, so
        # pass the clipped proposal through to its geometry audit.
        spec.update(clip_additions(spec, protected, solver.voids))
        retention[child] = dict(cores=len(protected), requested=requested, submitted=len(spec["zones"]))
        if not spec["zones"] and not spec["vias"]:
            return "no space outside protected fill"
        if name == "switch_pour" and not any(z["net"] in solver.switches for z in spec["zones"]):
            return "no switch copper outside protected fill"
        candidate = drc.stage_board(paths[key],path,folder/key/name)
        candidate.write_text(additive.apply(candidate.read_text(),spec))
        if any(defects(candidate)):
            return "DRC or connectivity"
        paths[child] = candidate
        return read(child,candidate) or "incomplete routed host physics"

    board_cost = {}
    trace = {}
    from .commutation import return_regions
    seed=read("host",parent)
    if seed is None:
        return dict(complete=False,unavailable=unavailable,
                    reason="incomplete routed host physics: "+str(unavailable["host"]["missing"]))
    samples = {}
    guidance = {}
    extra = stitch_operators(parent, coverage["host"].get("pickup_target"), components, guidance)
    extra["return_regions"] = ("mixed",return_regions,("drill","return","linear"))
    result = solver.run({"host":seed},realize,generations=1,trace=trace,samples_out=samples,
                        extra=extra,
                        physical=lambda board,*_:board_cost[id(board)])
    trace["stitch_guidance"] = guidance
    boxes = result["intervals"]
    selected, trace["paired_preference"] = host_preference(result, samples)
    from .dispatch import digest, project_evidence
    trace["handoff"] = dict(
        scope="pre-finish host refinement", folder_relative_to_offers=folder.name, provisional=selected,
        selection="paired non-regression, then stable ID for incomparable improvements",
        alternatives={k: dict(board=str(paths[k].relative_to(folder)), sha256=digest(paths[k]),
                              project=project_evidence(paths[k]),
                              via_delta=len(load(paths[k]).vias)-len(b.vias) if k != "host" else 0,
                              improved=[axis for axis, (_, hi) in boxes[k].items() if hi < boxes["host"][axis][0]],
                              worsened=[axis for axis, (lo, _) in boxes[k].items() if lo > boxes["host"][axis][1]])
                      for k in result["front"] if k in boxes})
    if selected!="host":
        from .dispatch import added_barrels
        trace["added_barrels"] = added_barrels(b,load(paths[selected]))
        shutil.copyfile(paths[selected],path)
    trace.update(selected=selected,coverage=coverage,intervals=boxes,retention=retention)
    if unavailable:
        trace["unavailable"]=unavailable
    return trace
