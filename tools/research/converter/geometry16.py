# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Convert solved switching states to placement links, returns and routing priorities."""
from collections import defaultdict
from dataclasses import asdict
from subprocess import SubprocessError
from time import perf_counter
import numpy as np
from shapely.geometry import box
from board15 import emit,thermal_zone,GEOSException,require
from package15b import parts,terminals,drives,BODIES,network
from switch15 import operating
from control15b import loop
from paths10 import plan,Land
from place10 import BODY
from pour10 import terminal_layout
from route15c import Policy
from kit13 import save
import maze10


def intent(m,rows):
    p = parts(m)
    def net(pin):
        k,i = pin.split('.')
        return p[k]['pins'][i]
    rms = np.zeros(5)
    jump = np.zeros(5)
    for row in rows:
        rms = np.maximum(rms,row['port_A2'])
        events = row['events']
        for i,e in enumerate(events):
            prev = events[i-1]
            # Inductor current is continuous. Only switched port injections
            # change instantaneously, including their return branches.
            delta = np.array([0.,0.,e['a']-prev['a'],e['b']-prev['b'],0.])*e['start'][0]
            jump = np.maximum(jump,delta**2)
    links,loads = [],defaultdict(float)
    for j,branch in enumerate(drives(m['kind'])):
        for a,b in branch:
            require(net(a)==net(b),'unbalanced port')
            w = float(rms[j]+jump[j])
            links.append((a,b,w))
            loads[net(a)] += w
    return dict(links=links,loads=dict(loads),rms_A=np.sqrt(rms).tolist(),jump_A=np.sqrt(jump).tolist())


def pilot(m):
    # Zero interconnect model ranks initial circuits only. An unavailable
    # pilot cannot prove that every layout fails.
    field = dict(R=np.zeros((5,5)),L=np.zeros((5,5)),heat=np.zeros((0,5,5)),
                 contacts=['U1','L1','C1','C6']+(['D1'] if m['kind']=='diode' else []))
    from stage15 import operating_cases
    rows = [dict(operating(dict(m,io=i),field,v,s,circuit_only=True),current_A=i)
            for s in (1.25,1.) for v,i in operating_cases(m)]
    from profile17b import evaluate
    weighted = evaluate(m,field,rows,ideal=True)['metrics'] if 'profile' in m else {}
    return dict(intent=intent(m,rows),rows=rows,**weighted,
                positive_margin=all(loop(m,r)['positive_margin'] for r in rows))


def corridor(p,pos,kind,links,half):
    # Include representative exposed lands of grouped package terminals.
    # The field solve later distributes currents across the whole group.
    lands = {}
    groups = {a:g for g in terminals(kind) for a in g}
    for k,part in p.items():
        x,y = pos[k]
        for j,(i,u,v,w,h) in enumerate(part['lands']):
            key = f'{k}.{i}'
            shape = box(x+u-w/2,y+v-h/2,x+u+w/2,y+v+h/2)
            if key in lands:
                if shape.area>lands[key].shape.area:
                    lands[key+'#'+str(j)] = lands[key]
                else:
                    key += '#'+str(j)
            lands[key] = Land(part['pins'][str(i)],shape)
    targets = set()
    for a,b,_ in links:
        for pin in (a,b):
            if lands[pin].net=='GND':
                targets.add(max(groups.get(pin,[pin]),key=lambda x:lands[x].shape.area))
    return plan(box(11,11,69,59),lands,{'GND':[]},terminals=targets,width=.3,half=half)[1]['GND']


class Driven(Policy):
    def __init__(self,p,pos,width,attempt,intent):
        super().__init__(p,pos,width,None,attempt)
        self.burden = intent['loads']
        self.power = set(self.burden)
        self.active = {pin.split('.')[0] for a,b,_ in intent['links'] for pin in (a,b)}

    def prepare(self,order,first,pads,codes,tracks,vias,obstacles):
        self.route_context = tracks,codes
        order = super().prepare(order,first,pads,codes,tracks,vias,obstacles)
        self.pads.extend(o for o in obstacles if o[4]==1 and o[6]==0)
        if self.attempt%2==0:
            order.sort(key=lambda n:(n!=first,-self.burden.get(n,0)))
        return order

    def finish(self,tracks,vias):
        # Arbitrary-angle stitch launches and fractional-grid fanout are
        # immutable. The width allocator only sweeps Manhattan grid edges.
        from route15c import box as bounds
        fixed = tracks[:self.prefix]
        self.pads.extend(bounds(t) for t in fixed)
        self.prefix = 0
        expanded,_ = super().finish(tracks[len(fixed):],vias)
        return fixed+expanded,vias

    def priority(self,key,ref):
        return int(ref not in self.active)


def local_links(links,connectors):
    # Suppress steady external feed attraction only during placement. Retain
    # the capacitor-to-switch, choke and commutating return pin pairs.
    return [(a,b,w) for a,b,w in links
            if a.split('.')[0] not in connectors and b.split('.')[0] not in connectors]


def construct(path,m,demand,seed,parent,stack,width,pour,local=True,thermal_radius=0):
    kind = m['kind']
    p = parts(m)
    BODY.update(BODIES)
    hub = next(k for k,v in p.items() if 'exits' in v)
    connectors = [next(pin.split('.')[0] for link in port for pin in link
                       if p[pin.split('.')[0]]['package']=='wire') for port in drives(kind)[:2]]
    links = local_links(demand['links'],connectors) if local else demand['links']
    placer = terminal_layout
    if 'site' in demand:
        from module16q import terminal_layout as placer
    pos = placer(p,seed,links,terminals(kind),hub,connectors,
                 parent=parent['pos'] if parent else None,
                 **({'site':demand['site']} if 'site' in demand else {}))
    initial = pos
    if demand.get('reserve_width'):
        from corridor16g import place_clear
        pos = place_clear(p,pos,demand,width)
    bus = corridor(p,pos,kind,demand['links'],max(.6,width)) if pour else None
    first = None
    for j in range(4):
        policy = Driven(p,pos,width,j,demand)
        search = maze10.route
        if demand.get('reserve_width'):
            from corridor16g import router
            policy.reserve_loads = demand['loads']
            policy.graded = demand.get('graded',False)
            policy.quiet = demand.get('quiet',False)
            search = router(policy)
        try:
            taps = None
            if demand.get('site',{}).get('constrained'):
                from clearance16r import obstruct
                taps = obstruct(demand['site'])
            lines = search(p,pos,seed+j*10000000,width,first,reserve=j!=2,plane=bus,policy=policy,taps=taps)
            spread = thermal_zone(bus,pos[hub],thermal_radius)
            opening = {}
            if demand.get('early'):
                from paths16k import early
                lines,opening = early(lines,p,pos,bus,width,demand['loads'],policy=demand)
            info = emit(path,p,pos,stack,lines,None,bus=bus,spread=spread)
            if opening:
                info.update(opening=opening)
            if demand.get('reserve_width'):
                info.update(reservation_pass=j,moved_for_width=[k for k in pos if tuple(pos[k])!=tuple(initial[k])])
            info['local_filters'] = local
            if bus:
                info['distribution_bus'] = asdict(bus)
            return info
        except ValueError as exc:
            if not str(exc).startswith('unrouted '):
                raise
            first = str(exc).split()[1]
    raise ValueError('unrouted '+first)


def route(job):
    out,name,m,demand,seed,parent,stack,width,pour = job
    path = out/(name+'.kicad_pcb')
    t = perf_counter()
    errors = []
    for j in range(8):
        # Sample different spreading areas and keep a plain corridor fallback.
        radius = (5,7,9)[seed%3] if pour and j<5 else 0
        try:
            fixed = demand.get('site',{}).get('anchors')
            if m['kind']=='four' and (j>=2 or seed%2) and (not fixed or
                    fixed['J1'][1]==fixed['J2'][1] and fixed['J1'][0]>fixed['J2'][0]):
                from density15d import generate
                style = 'spine'
                g = generate(path,m,seed+j,parent,stack,width,pour,compact=j>=5,burden=demand['loads'],thermal_radius=radius,
                             reservation=demand if demand.get('reserve_width') else None,anchors=fixed,site=demand.get('site'))
            else:
                style = 'terminal'
                g = construct(path,m,demand,seed+j,parent,stack,width,pour,local=j<5,thermal_radius=radius)
            record = dict(name=name,model=m,stack=stack,width=width,seed=seed+j,
                          parent=parent and parent['name'],pour=pour,style=style,intent=demand,
                          compensation=network(m),repair_seams=True,failures=errors,
                          route_s=perf_counter()-t,**g)
            save(out/(name+'.route'),record)
            return record
        except (ArithmeticError,ValueError,GEOSException,SubprocessError) as e:
            errors.append('DRC execution' if isinstance(e,SubprocessError) else str(e)[:140])
    save(out/(name+'.failed'),dict(errors=errors,route_s=perf_counter()-t))
    return None
