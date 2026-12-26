# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Geometry-native loss and sensing on arbitrary board stacks and terminal profiles."""
from collections import defaultdict

import numpy as np

from haslam.physics.copper_sheet import evaluate
from haslam.route.critical_recheck import pad_poly


def lead_cases(board,drive):
    """Enumerate every electrically distinct populated hole per driven
    logical pin. Never use this for parallel lands on a common slug."""
    from haslam.place.legalize import pad_shape
    choices={}
    for f in board.footprints:
        groups=defaultdict(list)
        for p in f.pads:
            token=f.ref+"."+p.number
            if token in drive.get(p.net,{}):
                groups[token].append(p)
        for token,group in groups.items():
            if (len(group)>1 and all(p.drill and p.kind=="thru_hole" for p in group)
                    and all(pad_shape(p).intersection(pad_shape(q)).area<1e-10
                            for j,p in enumerate(group) for q in group[:j])):
                choices[token]=range(len(group))
    return assignments(choices)


def assignments(choices):
    import math
    from itertools import product
    if math.prod(map(len,choices.values()))>64:
        raise ValueError("provide populated lands for large compound contact set")
    return [dict(zip(choices,case)) for case in product(*choices.values())]


def operating(board, fills, drive, weights, *, pitch, sense=None, moments=False, elements=False, hz=0., temperature_delta=0.,
              lead_indices=None):
    """One balanced real excitation per state. Use separate quadratures for AC.

    temperature_delta is a prescribed uniform copper temperature change (K).
    RMS current is in amperes. 'weights' are dwell fractions, never efficiencies.
    """
    w = np.asarray(weights, float)
    if (not drive or w.ndim != 1 or np.any(w < 0) or not np.isclose(w.sum(), 1., rtol=1e-10)
            or not np.isfinite(temperature_delta) or not np.isfinite(hz) or hz < 0):
        raise ValueError("Invalid operating conditions")
    if hz and temperature_delta:
        raise ValueError("Uniform DC resistivity scaling cannot correct AC redistribution")
    resistivity = 1. + .00393 * temperature_delta
    if resistivity <= 0:
        raise ValueError("Nonphysical resistance")
    stack = board.stackup
    layers, t = stack.copper, stack.cu_thickness
    z = np.cumsum([0]+[g+(a+c)/2 for g,a,c in zip(stack.gaps,t,t[1:])])
    pads, samples, barrels = defaultdict(list), defaultdict(list), defaultdict(float)
    # Repeated pad numbers can describe a solder land, a copper slug
    # and a bank of plated holes. Excite the front once. Preserve the
    # back contact separately so the finite barrel impedance stays in series.
    from haslam.board.model import Via
    import shapely as sh
    barrels_in_land = []
    for f in board.footprints:
        groups = defaultdict(list)
        for p in f.pads:
            if p.net in drive:
                groups[p.net,p.number].append(p)
        for (net,number),group in groups.items():
            key = f.ref+'.'+number
            if len(group)==1:
                p, = group
                pads[net].append((key,pad_poly(f,p),p.layers))
                continue
            if lead_indices and key in lead_indices:
                # Keep each hole and its finite barrel. Exciting a lead on
                # the front must never tie alternative pitches together.
                selected=lead_indices[key]
                if not 0<=selected<len(group) or not all(p.drill and p.kind=="thru_hole"
                        and layers[0] in p.layers for p in group):
                    raise ValueError("invalid plated lead assignment for "+key)
                for j,p in enumerate(group):
                    for layer in layers:
                        if layer in p.layers:
                            port=key if j==selected and layer==layers[0] else f"{key}:{layer}:{j}"
                            pads[net].append((port,pad_poly(f,p,layer),[layer]))
                    barrels_in_land.append(Via(p.uuid,net=net,x=p.x,y=p.y,size=min(p.size),
                                                drill=p.drill,layers=layers))
                continue
            for layer in layers:
                metal = [pad_poly(f,p,layer) for p in group if layer in p.layers]
                if not metal:
                    continue
                g = sh.union_all(metal)
                if g.geom_type!="Polygon":
                    if key in drive[net] or key in (sense or {}) or key in (sense or {}).values():
                        raise ValueError("disjoint pads for "+key)
                    # Repeated floating lands are separate conductors. A common
                    # number alone must not short them through an ideal port.
                    for j,piece in enumerate(sh.get_parts(g)):
                        pads[net].append((f"{key}:{layer}:{j}",piece,[layer]))
                    continue
                pads[net].append((key if layer==layers[0] else key+":"+layer,g,[layer]))
            for p in group:
                if p.drill:
                    barrels_in_land.append(Via(p.uuid,net=net,x=p.x,y=p.y,size=min(p.size),
                                                drill=p.drill,layers=layers))
    offset, loss, amps = {}, {}, {}
    potentials = {}
    flows = {}
    panels = {}
    for net, row in drive.items():
        profile = np.array(list(row.values()), float)
        if profile.shape != (len(row), len(w)) or not np.isfinite(profile).all():
            raise ValueError(f"Invalid terminal profile {net}")
        tokens = {k for k,_,_ in pads[net]}
        if not row.keys() <= tokens or not np.allclose(profile.sum(0),0.,atol=1e-9):
            raise ValueError(f"Unknown or unbalanced terminals on {net}")
        taps = {k:v for k,v in (sense or {}).items() if v in tokens}
        for k in taps:
            offset[k] = np.zeros(len(w), complex)
        scale = profile.clip(min=0).sum(0)
        amps[net] = float(np.sqrt(w @ scale**2))
        loss[net] = np.zeros(len(w))
        for i in np.flatnonzero(scale):
            inj = dict(zip(row,profile[:,i]))
            r = evaluate(net, board.tracks, list(board.vias)+barrels_in_land, pads[net], fills.get(net,{}), inj,
                         dict(zip(layers,t)), stack.thickness, dict.fromkeys(layers,.001),
                         z=dict(zip(layers,z)), pitch=pitch, loss_map="closed" if moments or elements else True,
                         electrical_only=True, adaptive=True, hz=hz)
            mult = scale[i]**2 * resistivity
            power = loss[net][i] = r['power'] * mult
            if elements:
                m=r["moments"]
                panels[net,i]=(m[:,:3].real,m[:,3:]*scale[i])
            if moments:
                m=r["moments"].real
                flows[net,i]=(np.cross(m[:,:3],m[:,3:]).sum(axis=0)/2,m[:,3:].sum(axis=0))
            volts = r['pad_V']
            potentials[net,i]={k:float(v.real*scale[i]*resistivity) for k,v in volts.items()}
            delivered = sum(a * volts[k].real for k,a in inj.items() if a)*scale[i]*resistivity
            if not np.isclose(delivered, power, rtol=1e-5, atol=1e-10):
                raise ArithmeticError("Terminal power disagrees with dissipation")
            for k,v in taps.items():
                offset[k][i] = (volts[k]-volts[v])*scale[i]*resistivity
            for l,xy,q in r['loss_map']:
                samples[net,l].append((xy, q * mult * w[i]))
            for x,y,l,q in r['barrel_loss']:
                barrels[net,x,y] += float(q * mult * w[i])
    if offset.keys() != (sense or {}).keys():
        raise ValueError("Unobserved sense terminal")
    watts = float(w @ np.sum(list(loss.values()), axis=0))
    if not np.isclose(watts, sum(q.sum() for parts in samples.values() for xy,q in parts),
                      rtol=1e-5, atol=1e-10):
        raise ArithmeticError("Loss map disagrees with terminal power")
    return dict(watts=watts, loss={k:float(w@v) for k,v in loss.items()}, cases=loss,
                samples=samples, barrels=dict(barrels), amps=amps, offset=offset, potentials=potentials, flows=flows, panels=panels)
