# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Section evidence for proposal ordering. Never adds a synthetic current to the field."""
from collections import Counter,defaultdict
from math import dist
import shapely as sh
from evolve16d import shapes
from relax16f2 import sections


def divider_paths(p,pos,angles,ts,vs,model):
    """Identify unambiguous DC paths through two-resistor dividers.

    Assume zero controller input current at DC. Do not assign that current
    to stubs, unconnected rails, dynamic pins or ambiguous parallel routes.
    """
    pads = defaultdict(list)
    for k,part in p.items():
        for n,g,pt in shapes(part,pos[k],angles.get(k,0)):
            pads[n].append((k,g))
    result = {}
    for net,lands in pads.items():
        rs = [(k,g) for k,g in lands if k.startswith('R') and len(p[k]['lands'])==2]
        if len(rs)!=2 or any(not (k.startswith('R') or 'exits' in p[k]) for k,_ in lands):
            continue
        rails = {n for k,_ in rs for n in p[k]['pins'].values() if n!=net}
        if rails not in ({'GND','VIN'},{'GND','OUT'}):
            continue
        try:
            ohms = sum(float(p[k]['value']) for k,_ in rs)
        except (TypeError,ValueError):
            continue
        if not ohms>0:
            continue
        drive = max(model['lines']) if 'VIN' in rails else model['vo']
        # For each midpoint remove a tiny slice of its conductor. A current
        # can be inferred only for a bridge separating both resistor lands.
        parts = [(i,t.layer,t.line().buffer(t.width/2)) for i,t in enumerate(ts) if t.net==net]
        holes = [(-1,2,sh.Point(x,y).buffer(.3)) for x,y,n in vs if n==net]
        items = parts+holes+[(-1,0,g) for _,g in lands]
        start,end = [next(i for i,(_,_,h) in enumerate(items) if h is g) for _,g in rs]
        def connected(nodes):
            seen = {start}
            stack = [start]
            while stack:
                _,z,h = nodes[stack.pop()]
                for j,(_,l,g) in enumerate(nodes):
                    if j not in seen and (l==z or 2 in (l,z)) and h.intersects(g):
                        stack.append(j)
                        seen.add(j)
            return end in seen
        if not connected(items):
            continue
        for j,(i,z,g) in enumerate(parts):
            t = ts[i]
            u,v = [(b-a)/dist(t.a,t.b) for a,b in zip(t.a,t.b)]
            x,y = t.line().centroid.coords[0]
            cut = sh.LineString([(x+s*v*t.width,y-s*u*t.width) for s in (-1,1)]).buffer(1e-5)
            split = g.difference(cut)
            pieces = list(split.geoms) if split.geom_type=='MultiPolygon' else []
            if len(pieces)==2:
                trial = list(items)
                trial[j] = i,z,pieces[0]
                trial.append((i,z,pieces[1]))
                if not connected(trial):
                    result[i] = drive/ohms
    return result


def estimate(ts,field,rows,p,r,vs):
    # One face may cover both a pour and one or more drawn tracks. Integrate
    # each transverse section once, never sum branch proxies as net loss.
    capture = {} if r.get('relax')==10 else None
    samples = sections(ts,field,rows,capture=capture,fractions=(.500001,.211327,.788673,.076949,.923051))
    recovered = 0
    if capture is not None and r['intent'].get('fusion'):
        # Missing sections often sit over a drill or a cutout in a pad. Search
        # the remaining intervals on that branch only. Still require a full cut.
        gaps = [i for i,t in enumerate(ts) if t.net in r['intent']['loads'] and not capture['covered'][i]]
        if gaps:
            extra = {}
            cuts = sections([ts[i] for i in gaps],field,rows,capture=extra,
                            fractions=tuple((j+.500001)/16 for j in range(16)))
            for j,i in enumerate(gaps):
                if extra['covered'][j]:
                    samples[i].extend(cuts[j])
                    capture['ports'][i] = extra['ports'][j]
                    capture['covered'][i] = True
                    recovered += 1
    oblique = 0
    if capture is not None and r['intent'].get('portfolio') and r['intent'].get('fusion'):
        missing = [i for i in gaps if not capture['covered'][i]]
        if missing:
            angled = {}
            choices = [(f,s) for f in (.500001,.2,.8) for s in (-1.,-.4,.4,1.)]
            cuts = sections([ts[i] for i in missing],field,rows,capture=angled,
                            fractions=[f for f,s in choices],slopes=[s for f,s in choices])
            for j,i in enumerate(missing):
                if angled['covered'][j]:
                    samples[i].extend(cuts[j])
                    capture['ports'][i] = angled['ports'][j]
                    capture['covered'][i] = True
                    oblique += 1
    aux = divider_paths(p,r['pos'],r.get('angles',{}),ts,vs,r['model'])
    coverage = Counter()
    if oblique:
        coverage['oblique'] = oblique
    if recovered:
        coverage["recovered"] = recovered
    output = []
    for i,(t,cuts) in enumerate(zip(ts,samples)):
        if t.net in r['intent']['loads']:
            coverage['power'] += 1
            coverage['midpoint'] += int(cuts[0] is not None)
            good = [x for x in cuts if x is not None]
            coverage['covered'] += bool(good)
            coverage['multiple'] += len(good)>1
            output.append(max(good,default=None))
        else:
            coverage['auxiliary'] += 1
            coverage['divider'] += i in aux
            output.append(aux.get(i))
    return dict(**({'port_sections':capture} if capture else {}),section_A=output,section_coverage=dict(coverage),divider_indices=sorted(aux))
