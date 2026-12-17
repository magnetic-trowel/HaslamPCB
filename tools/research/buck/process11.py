# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry and fabrication envelopes in mm. No vendor capabilities assumed."""
import math
import numpy as np
import shapely as sh
from shapely.geometry import LineString,Point
from mount5 import load,pad_shape,place_geom,saved_fills


def closest(features):
    """Different-net distance for (net, geometry, radius, label) primitives."""
    best = None
    by_net = {}
    for n,g,r,label in features:
        by_net.setdefault(n or ('unconnected',label),[]).append((g,r,label))
    prior = []
    for group in by_net.values():
        if prior:
            a,ra,la = zip(*group)
            b,rb,lb = zip(*prior)
            for start in range(0,len(a),64):
                aa = np.asarray(a[start:start+64],object)[:,None]
                gaps = sh.distance(aa,b)-np.asarray(ra[start:start+64])[:,None]-rb
                i,j = np.unravel_index(np.argmin(gaps),gaps.shape)
                if best is None or gaps[i,j]<best[0]:
                    best = float(gaps[i,j]),la[start+i],lb[j]
        prior.extend(group)
    return best


def measure(path):
    """Audit straight tracks, rectangular SMDs, through holes and saved fills."""
    b = load(path)
    if not b.outline or b.stackup.source=='default' or b.graphics or b.copper:
        raise ValueError('explicit stack and supported copper required')
    board = sh.union_all(b.outline)
    layers = {name:[] for name in b.stackup.copper}
    pads,holes = [],[]
    missing_paste = []
    for f in b.footprints:
        for p in f.pads:
            if p.shape!='rect' or p.kind!='smd' or p.drill:
                raise ValueError('unsupported land')
            key = f.ref+'.'+p.number
            for layer in p.layers:
                if layer in layers:
                    shape = place_geom(pad_shape(p,layer),f.x,f.y,f.rot,f.side)
                    pads.append((shape,key))
                    layers[layer].append((p.net,shape,0,key))
                    if layer.replace('.Cu','.Paste') not in p.layers:
                        missing_paste.append(key)
    for i,t in enumerate(b.tracks):
        if t.mid or t.width<=0:
            raise ValueError('unsupported track')
        layers[t.layer].append((t.net,LineString([t.start,t.end]),t.width/2,f'track{i}'))
    for i,v in enumerate(b.vias):
        if v.type!='through' or v.drill<=0 or v.size<v.drill:
            raise ValueError('unsupported via')
        hole = Point(v.x,v.y)
        holes.append((i,hole,v.drill/2,f'via{i}'))
        for layer in layers:
            layers[layer].append((v.net,hole,v.size/2,f'via{i}'))
    for i,(net,layer,g) in enumerate(saved_fills(path)):
        layers[layer].append((net,g,0,f'zone{i}'))
    gaps = [closest(fs) for fs in layers.values()]
    gap = min((v for v in gaps if v is not None),default=None)
    edge = min((float(board.boundary.distance(g))-r if board.covers(g) else -r,label)
               for fs in layers.values() for _,g,r,label in fs)
    spacing = closest(holes)
    pad_gap = min(((float(g.distance(h))-r,key,label) for g,key in pads for _,h,r,label in holes),default=None)
    return dict(width=min((t.width for t in b.tracks),default=None),
                space=gap[0] if gap else None,edge=edge[0],hole_space=spacing[0] if spacing else None,
                hole_to_pad=pad_gap[0] if pad_gap else None,
                drill=min((v.drill for v in b.vias),default=None),
                ring=min(((v.size-v.drill)/2 for v in b.vias),default=None),
                thickness=sum(b.stackup.cu_thickness)+sum(b.stackup.gaps),
                limiting=dict(space=gap,edge=edge,holes=spacing,pad=pad_gap),missing_paste=missing_paste)


def envelope(m,*,etch=0.,registration=0.,drill_radius=0.,edge_error=0.,thickness_error=0.):
    """Independent radial deviations. Worst direction per feature, no yield inference."""
    if not all(math.isfinite(x) and x>=0 for x in (etch,registration,drill_radius,edge_error,thickness_error)):
        raise ValueError('invalid process variation')
    losses = dict(width=2*etch,space=2*etch,edge=edge_error+etch,drill=2*drill_radius,
                  hole_space=2*(registration+drill_radius),hole_to_pad=registration+drill_radius+etch,
                  ring=etch+registration+drill_radius)
    result = {k:None if m[k] is None else round(m[k]-loss,9) for k,loss in losses.items()}
    d = result['drill']
    if d is not None and d<=0:
        raise ValueError('nonpositive finished hole')
    result['aspect'] = round((m['thickness']+thickness_error)/d,9) if d else None
    return result


def margins(values,requirements):
    """Positive is slack. Missing features remain explicit and unscored."""
    result = {}
    for k,limit in requirements.items():
        if k not in values or not math.isfinite(limit) or limit<0:
            raise ValueError('invalid process requirement')
        x = values[k]
        result[k] = None if x is None else (limit-x if k=='aspect' else x-limit)
    return result
