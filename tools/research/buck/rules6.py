# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explicit synthetic experiment rules, independent of solver success."""
from dataclasses import dataclass,fields
from itertools import combinations
import numpy as np
from shapely.geometry import box,LineString
from shapely import union_all
from coupon6 import PADS,pads,tracks,ROUTES,SITES,OUTPUT,COST,LIBRARY


def check_artwork(route):
    """Coupon DRC on the actual pad rectangles and swept tracks.

    One copper layer has routing, with no pours, drilled holes or keepouts.
    Every footprint body must fit inside its pad envelope plus 0.1 mm.
    """
    outline = box(-3,-4,15,12).buffer(-.25)
    nets = {}
    bodies = []
    for ref in PADS:
        lands = []
        for x,y,net in pads(ref):
            p = box(x-.4,y-.4,x+.4,y+.4)
            lands.append(p)
            nets.setdefault(net,[]).append(p)
        bodies.append(union_all(lands).envelope.buffer(.1))
    if any(a.intersects(b) for a,b in combinations(bodies,2)):
        raise ValueError("assembly courtyard overlap")
    for x,y,u,v,w,net in tracks(ROUTES[route]):
        if w<.2:
            raise ValueError("track below minimum width")
        nets.setdefault(net,[]).append(LineString([(x,y),(u,v)]).buffer(w/2))
    copper = [union_all(items) for items in nets.values()]
    if any(p.geom_type!='Polygon' for p in copper):
        raise ValueError("disconnected net")
    if any(not outline.covers(p) for p in copper+bodies):
        raise ValueError("edge clearance")
    if any(a.distance(b)<.15 for a,b in combinations(copper,2)):
        raise ValueError("copper clearance or short")


@dataclass(frozen=True)
class Limits:
    # Experiment assumptions, not manufacturer ratings. Uncertainty is a
    # specified numerical guard on each side, not a statistical estimate.
    peak_C: float = 125.
    ripple_V: float = .015
    switch_V: float = 18.
    peak_A: float = 2.4
    a_rms_A: float = 1.2
    b_rms_A: float = .8
    out_rms_A: float = .5
    in_V: float = 25.
    out_V: float = 10.
    guard_C: float = .1
    guard_A: float = .005
    guard_V: float = .02
    guard_ripple_V: float = .00005
    victim_scale_V: float = .05

    def __post_init__(self):
        if any(not np.isfinite(getattr(self,f.name)) or getattr(self,f.name)<0
               for f in fields(self)) or self.victim_scale_V==0:
            raise ValueError("invalid experiment limits")


def upper(value,uncertainty,limit):
    if not np.isfinite([value,uncertainty,limit]).all() or uncertainty<0:
        raise ValueError("invalid rating check")
    if value+uncertainty<=limit:
        return 'feasible'
    return 'infeasible' if value-uncertainty>limit else 'unresolved'


def corner(row,pop,limits):
    names = ['U1','L1',*[ref for ref,c in zip(SITES,pop,strict=True) if c!='0'],*OUTPUT]
    n = len(names)+1
    m = np.asarray(row['metrics'])
    power = row['power_W']
    temp = row['temperature_C']
    if (list(row['refs'])!=names or set(power)!=set(names) or set(temp)!=set(names)
            or len(m)!=2*n+3 or not np.isfinite(m).all() or min(m)<=0
            or not np.allclose(m[n+4:],[power[k] for k in names],rtol=1e-10,atol=1e-12)
            or not 0<=row['residual_K']<.002 or not abs(row['balance_W'])<1e-4
            or not abs(row['thermal_W'])<1e-8 or not 0<row['duty']<1):
        raise ValueError("incomplete or unbalanced corner")
    for k in ('R_ohm','L_H'):
        matrix = np.asarray(row[k])
        if (matrix.shape!=(n,n) or not np.isfinite(matrix).all() or
                not np.allclose(matrix,matrix.T,atol=1e-18) or np.linalg.eigvalsh(matrix)[0]<=0):
            raise ValueError("invalid field matrix")
    watts = m[2]+sum(power.values())
    if watts>m[0]+1e-9:
        raise ValueError("board power exceeds total")
    checks = {}
    def test(name,value,guard,limit):
        checks[name] = dict(value=value,interval=[value-guard,value+guard],limit=limit,
                            status=upper(value,guard,limit))
    test('ripple_V',m[4],limits.guard_ripple_V,limits.ripple_V)
    test('switch_V',m[3],limits.guard_V,limits.switch_V)
    test('choke_A',m[6],limits.guard_A,limits.peak_A)
    for name,t in temp.items():
        test(name+'_C',t,limits.guard_C,limits.peak_C)
    if [p['ref'] for p in row['capacitors']]!=names[2:]:
        raise ValueError("capacitor order")
    for i,p in enumerate(row['capacitors'],2):
        ref = names[i]
        rms = m[i+5]
        output = ref in OUTPUT
        rating = limits.out_rms_A
        if not output:
            code = pop[SITES.index(ref)]
            if p['C']!=LIBRARY[code].C or p['L']!=LIBRARY[code].L:
                raise ValueError("wrong part")
            rating = limits.a_rms_A if code=='A' else limits.b_rms_A
        test(ref+'_rms_A',rms,limits.guard_A,rating)
        # Conservative dielectric voltage bound for a periodic capacitor:
        # mean rail plus DC coupling and T*Irms/C (Cauchy-Schwarz).
        # The pickup has no shared DC conductor, and mean capacitor I is 0.
        r = row['R_ohm'][i]
        rail = 3.32 if output else row['vin']
        dc = (abs(r[0])+(0 if output else .045))*(5+m[0])/row['vin']+abs(r[-1])*5/3.32
        bound = rail+dc+2e-6*(rms+limits.guard_A)/p['C']
        test(ref+'_dielectric_bound_V',bound,limits.guard_V,limits.out_V if output else limits.in_V)
    hottest = max(temp,key=temp.get)
    return dict(vin=row['vin'],board_W=watts,peak_C=temp[hottest],hottest=hottest,
                victim_ratio=m[1]/limits.victim_scale_V,checks=checks)


def aggregate(corners,pop):
    if {p['vin'] for p in corners}!={11.,13.,15.} or len(corners)!=3:
        raise ValueError("missing line")
    statuses = {entry['status'] for p in corners for entry in p['checks'].values()}
    status = ('infeasible' if 'infeasible' in statuses else
              'unresolved' if 'unresolved' in statuses else 'feasible')
    winners = {key:max(corners,key=lambda p:p[key]) for key in ('board_W','peak_C','victim_ratio')}
    return dict(status=status,objectives=[p[k] for k,p in winners.items()]+[sum(COST[c] for c in pop)],
                witness={k:p['vin'] for k,p in winners.items()} | {'cost':pop},
                corners=corners)
