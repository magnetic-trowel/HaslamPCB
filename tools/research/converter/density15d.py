# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Current-weighted placement and return distribution for packaged converters."""
from random import Random
from collections import defaultdict
from dataclasses import asdict
import numpy as np
from board15 import emit,place,Return,nets_for,require
from package15b import parts,drives,terminals,BODIES
from place10 import BODY,legal_sites,mutate
from escape10 import fanout
from route15c import Policy,expand,box,drill,fits
from catalog9b import STACKS
import maze10


def distribution(field):
    """Dissipation-equivalent RMS volume current density in A/mm^2."""
    temperature,watts,scale,vin,stress = field['hot']
    mesh = field['domain'].mesh
    tri = mesh.xyz*1000
    area = np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1)/2
    volume = area*mesh.thickness*1000
    rho = mesh.sheet*mesh.thickness*scale*1000
    j = np.sqrt(np.maximum(watts,0)/(rho*volume))
    nets = np.asarray(mesh.nets)
    records = {}
    for k in sorted(set(nets)):
        ids = nets==k
        power = watts[ids].sum()
        if power<=0:
            continue
        # Power-weighted median avoids steering on a single corner singularity.
        order = np.argsort(j[ids])
        cdf = np.cumsum(watts[ids][order])/power
        records[k] = dict(watts=power,j50=float(j[ids][order[np.searchsorted(cdf,.5)]]),
            center_mm=np.average(tri[ids].mean(axis=1),axis=0,weights=watts[ids]).tolist())
    return dict(vin=vin,stress=stress,hot_C=temperature,nets=records)


def weights(m,p,parent):
    # Two-state CCM second moments, evaluated across the requested line range.
    load = m['io']
    amps2 = np.zeros(5)
    for v in m['lines']:
        ratio = m['vo']/v
        i = max(1.,ratio)
        amps2 = np.maximum(amps2,load**2*np.array([ratio**2,1.,i*ratio,i,i*i]))
    foil = STACKS[parent['stack']]['foil'] if parent else STACKS['standard']['foil']
    burden = defaultdict(float)
    for flow,links in zip(amps2,drives(m['kind']),strict=True):
        for a,b in links:
            ref,pin = a.split('.')
            burden[p[ref]['pins'][pin]] += float(flow)
    if parent and parent.get('density'):
        data = parent['density']['nets']
        # Convert the resolved local J back to equivalent I through a minimum
        # neck. Extra budget goes to the nets dissipating most in crowded areas.
        feedback = {k:r['watts']*(r['j50']*foil*.2)**2 for k,r in data.items() if k in burden}
        if sum(feedback.values()):
            scale = sum(burden.values())/sum(feedback.values())
            for k,w in feedback.items():
                burden[k] += scale*w
    return dict(burden)


def pins(p):
    return {k:{r[0]:r[1:] for r in sorted(a['lands'],key=lambda x:x[3]*x[4])} for k,a in p.items()}


def plan(m,p,rng,parent,loads,anchors=None,site=None):
    """Fit the high-current port graph to legal sites, including package escapes."""
    pads = pins(p)
    hub = 'U1'
    groups = terminals(m['kind'])
    ground = max((int(x.split('.')[1]) for g in groups for x in g
                  if p[hub]['pins'][x.split('.')[1]]=='GND'),
                 key=lambda i:pads[hub][i][2]*pads[hub][i][3])
    _,escapes = fanout(p[hub])
    sizes = {k:np.array(BODY[v['package']])/2 for k,v in p.items()}
    sizes[hub] = np.maximum(sizes[hub],[max(abs(x) for seq in escapes.values()
                                            for _,(x,y) in seq)/10+.4, sizes[hub][1]+.7])
    # Find capacitors and their corresponding edge ports from the terminal graph.
    interfaces = []
    for port in drives(m['kind'])[:2]:
        a,b = port[0]
        refs = [t.split('.')[0] for t in (a,b)]
        connector = next(r for r in refs if p[r]['package']=='wire')
        cap = next(r for r in refs if r!=connector)
        net = p[a.split('.')[0]]['pins'][a.split('.')[1]]
        ends = [pads[hub][int(i)] for i,n in p[hub]['pins'].items() if n==net]
        if not ends:
            ends = [pads[hub][int(i)] for i,n in p[hub]['pins'].items() if n=='SW']
        interfaces.append((float(np.mean([q[0] for q in ends])),net,connector,cap))
    sides = list(zip([-1,1],sorted(interfaces)))
    if parent:
        random_center = np.array(parent['pos'][hub])+np.array([rng.randint(-4,4),rng.randint(-4,4)])*.5
        cx,cy = np.clip(random_center,[32,27],[48,43])
    else:
        cx,cy = rng.randint(34,46),rng.randint(27,43)
    # The return spine is perpendicular to the package rows and lands beyond
    # the exposed pad. Keep all five stitches collinear to avoid via detours.
    sign = rng.choice([-1,1])
    if site and site.get('compact'):
        from module16q import region
        import shapely as sh
        free_area = region(site)
        cy0 = anchors['J1'][1]
        def space(direction):
            return free_area.intersection(sh.box(cx-12,min(cy0,cy0-direction*10),
                                                 cx+12,max(cy0,cy0-direction*10))).area
        sign = max((sign,-sign),key=space)
    dx,dy,w,h = pads[hub][ground]
    # A repeated pad number can have fingers extending beyond the paddle.
    # Clear the complete projection along the stitch launch, on either side.
    edge = max(sign*b+height/2 for _,a,b,width,height in p[hub]['lands']
               if abs(a-dx)<=width/2+w/2+.3)
    y = round(cy+sign*(edge+.8),1)
    if anchors:
        shift = anchors['J1'][1]-round(y-sign*(pads['J1'][2][3]/2+.7),1)
        cy,y = round(cy+shift,1),round(y+shift,1)
    fixed = {hub:(float(cx),float(cy))}
    sites = {f'{hub}.{ground}':(float(cx+dx),y)}
    for side,(_,net,edge,cap) in sides:
        fixed[edge] = (40+25*side,round(y-sign*(pads[edge][2][3]/2+.7),1))
        if anchors:
            fixed[edge] = tuple(anchors[edge])
        sites[edge] = (fixed[edge][0]+pads[edge][2][0],y)
    # Candidate sites trade bus length against concentration on the two
    # sides of each filter. All coordinates are derived from legal envelopes.
    for side,(_,net,edge,cap) in sides:
        clearance = sizes[hub][0]+sizes[cap][0]+1.3
        offsets = np.arange(np.ceil(2*clearance)/2,abs(fixed[edge][0]-cx)-sum(
            sizes[k][0] for k in [edge,cap])-1.,.5)
        require(len(offsets),'no filter corridor')
        px = cx+side*offsets
        py = round(y-sign*(pads[cap][2][3]/2+.7),1)
        rail = px+pads[cap][1][0]
        target = cx+next(offset for offset,n,_,_ in interfaces if n==net)
        score = loads[net]*abs(rail-target)+loads['GND']*abs(px+pads[cap][2][0]-cx)
        score += loads[net]/2*abs(rail-fixed[edge][0]-pads[edge][1][0])
        index = rng.choices(list(range(len(px))),np.exp(-(score-score.min())/score.mean()*5))[0]
        fixed[cap] = (float(px[index]),py)
        sites[cap] = (round(float(px[index]+pads[cap][2][0]),1),y)
    choke = next(a.split('.')[0] for a,b in drives(m['kind'])[-1] if a.split('.')[0]!=hub)
    sx,sy = sizes[choke]
    boxes = np.array([(*xy,*(sizes[k]+sizes[choke]+1.3)) for k,xy in fixed.items()])
    free = legal_sites(sx,sy,11.+sy,boxes)
    if site and site.get('avoid'):
        line = sh.LineString(site['avoid'])
        free = free[sh.distance(sh.points(free),line)>np.hypot(sx,sy)+site['clearance_mm']]
    if site and site.get('compact'):
        free = free[sh.contains_xy(free_area.buffer(-np.hypot(sx,sy)),*free.T)]
        require(len(free),'blocked choke')
    cost = np.zeros(len(free))
    for i,net in p[choke]['pins'].items():
        landing = free+np.array(pads[choke][int(i)][:2])
        ends = np.array([(cx+seq[-1][1][0]/10,cy+seq[-1][1][1]/10)
                         for pin,seq in escapes.items() if p[hub]['pins'][str(pin)]==net])
        if not len(ends):
            ends = np.array([np.array(fixed[cap])+pads[cap][1][:2]
                             for _,n,_,cap in interfaces if n==net])
        require(len(ends),'no magnetic terminal')
        cost += loads[net]*np.abs(landing[:,None]-ends).sum(axis=2).min(axis=1)
    # Avoid the central thermal stitch and permit a cooler alternate side.
    cost[abs(free[:,1]-y)<sy+.7] = np.inf
    require(np.isfinite(cost).any(),'no inductor corridor')
    candidates = np.argsort(cost)[:min(np.isfinite(cost).sum(),rng.randint(6,90))]
    fixed[choke] = tuple(map(float,free[rng.choice(candidates)]))
    return fixed,sites,f'{hub}.{ground}'


class Distribution(Policy):
    def __init__(self,p,pos,width,attempt,loads,parent,bus):
        super().__init__(p,pos,width,parent,attempt)
        self.bus = bus
        self.loads = loads

    def prepare(self,order,first,pads,codes,tracks,vias,obstacles):
        # Additional exposed-pad exits are limited by pad width, annulus
        # spacing and existing obstacles. No holes penetrate a component land.
        hub,pin = self.bus.anchor.split('.')
        a,b = self.bus.sites[self.bus.anchor]
        x,y = round(10*(a-11)),round(10*(b-11))
        _,dy,w,h = pins(self.parts)[hub][int(pin)]
        v = round(10*(self.pos[hub][1]+dy-11))
        for delta in range(10,int(w*5)-2,10):
            for u in (x-delta,x+delta):
                via = (u,y,codes[self.bus.net])
                track = (u,v,u,y,0,via[-1],.3)
                obs = [box(track),drill(via)]
                if fits(np.array(obs,float),np.array(obstacles,float)):
                    obstacles.extend(obs)
                    vias.append(via)
                    tracks.append(track)
        self.route_context = tracks,codes
        order = super().prepare(order,first,pads,codes,tracks,vias,obstacles)
        self.pads.extend(b for b in obstacles if b[4]==1 and b[6]==0)
        self.weight = {codes[n]:x for n,x in self.loads.items()}
        if self.attempt%2==0:
            order.sort(key=lambda k:-self.loads.get(k,0) if k!=first else -np.inf)
        return order

    def finish(self,tracks,vias):
        ground = 1+sorted(nets_for(self.parts)).index(self.bus.net)
        self.skeleton = dict(signature=self.signature,
            tracks=[t for t in tracks[self.prefix:] if t[5]!=ground],
            vias=[v for v in vias if v[2]!=ground])
        # Length times I^2 per original width estimates recoverable loss.
        def widen(i,t):
            return i>=self.prefix and t[5] in self.weight and (t[0]==t[2] or t[1]==t[3])
        power = [t for i,t in enumerate(tracks) if widen(i,t)]
        fixed = self.pads+[box(t) for t in tracks]+[drill(v) for v in vias]
        if not power:
            return tracks,vias
        power.sort(key=lambda t:-self.weight[t[5]]*(abs(t[0]-t[2])+abs(t[1]-t[3]))/t[-1])
        return ([t for i,t in enumerate(tracks) if not widen(i,t)]+
                expand(np.asarray(power,float),np.asarray(fixed,float),self.limit),vias)


def generate(path,m,seed,parent,stack,width,pour,*,compact=False,burden=None,thermal_radius=0,reservation=None,anchors=None,site=None):
    p = parts(m)
    BODY.update(BODIES)
    rng = Random(seed)
    loads = weights(m,p,parent) if burden is None else burden
    local = None
    if parent and 'distribution_bus' in parent and rng.randrange(2):
        protected = {t.split('.')[0] for branch in drives(m['kind']) for link in branch for t in link}
        for j in range(12):
            candidate = mutate(p,parent['pos'],seed+j)
            if all(tuple(parent['pos'][ref])==candidate[ref] for ref in protected):
                local = parent
                pos = candidate
                sites = parent['distribution_bus']['sites']
                anchor = parent['distribution_bus']['anchor']
                break
    if not local:
        fixed,sites,anchor = plan(m,p,rng,parent,loads,anchors,site)
        pos = place(p,seed,anchors_mm=fixed)
    initial = pos
    if reservation:
        from corridor16g import place_clear
        pos = place_clear(p,pos,reservation,width)
    x = [round(pt[0],1) for pt in sites.values()]
    y = sites[anchor][1]
    # Allocate return copper by RMS demand. A track-only run honors the
    # requested width cap, while a zone can spread heat beyond the spine.
    half = max(.5,width/2)
    if pour and not compact:
        half = round((half+1.)*(1+loads['GND']/sum(loads.values()))*rng.uniform(.8,1.4),1)
    lo,hi = min(x)-.6,max(x)+.6
    bus = Return('GND','B.Cu',[(lo,y-half),(hi,y-half),(hi,y+half),(lo,y+half)],sites,anchor)
    first = None
    for j in range(4):
        try:
            policy = Distribution(p,pos,width,j,loads,local,bus)
            search = maze10.route
            if reservation:
                from corridor16g import router
                policy.reserve_loads = loads
                policy.graded = reservation.get('graded',False)
                search = router(policy)
            taps = None
            if site and site.get('constrained'):
                from clearance16r import obstruct
                taps = obstruct(site)
            tracks,vias = search(p,pos,seed+10000000*j,width,first,reserve=j!=2,plane=bus,policy=policy,taps=taps)
            break
        except ValueError as exc:
            if not str(exc).startswith('unrouted '):
                raise
            first = str(exc).split()[1]
    else:
        raise ValueError('unrouted')
    if not pour:
        grid = lambda v:round(10*(v-11))
        tracks.append((grid(min(x)),grid(y),grid(max(x)),grid(y),1,1+sorted(nets_for(p)).index('GND'),width))
    from board15 import thermal_zone
    hub = next(k for k,v in p.items() if 'exits' in v)
    spread = thermal_zone(bus if pour else None,pos[hub],thermal_radius)
    opening = {}
    if reservation and reservation.get('early'):
        from paths16k import early
        (tracks,vias),opening = early((tracks,vias),p,pos,bus if pour else None,width,loads)
    result = emit(path,p,pos,stack,(tracks,vias),None,bus=bus if pour else None,spread=spread)
    if opening:
        result.update(opening=opening)
        policy.skeleton = None
    if reservation:
        result.update(reservation_pass=j,moved_for_width=[k for k in pos if tuple(pos[k])!=tuple(initial[k])])
    return dict(**result,distribution_bus=asdict(bus),loads=loads,passes=j+1,reused=policy.kept,skeleton=policy.skeleton)
