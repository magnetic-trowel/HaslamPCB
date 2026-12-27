# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Point-of-load voltage taps and separate DCR pickups for buck applications."""
from collections import Counter
from itertools import groupby
import numpy as np
import shapely as sh
from layout14 import require
import maze10
from fab11 import load,saved_fills,pad_shape,place_geom
from route15c import box,drill


def groups(integrated):
    result = {'J2.1':['R1.1'],'J2.2':['R3.2' if integrated else 'R2.2']}
    if not integrated:
        result['J2.1'].append('R3.1')
        result.update({'L1.1':['R10.1'],'L1.2':['R11.1','C15.2']})
    return result


class Taps:
    """Reserve each sense tree as foreign copper except at its designated land."""
    def __init__(self,parts,pos,integrated):
        self.spec = groups(integrated)
        self.saved = {}
        self.parts,self.pos = parts,pos

    def pad(self,key):
        ref,pin = key.split('.')
        part = self.parts[ref]
        _,u,v,w,h = next(x for x in part['lands'] if str(x[0])==pin)
        x,y = self.pos[ref]
        return part['pins'][pin],round(10*(x+u-11)),round(10*(y+v-11)),w,h

    def __call__(self,pads,codes,tracks,vias,obstacles):
        self.saved = {}
        for target,leaves in self.spec.items():
            net,x,y,w,h = self.pad(target)
            n = codes[net]
            points = [(x,y)]
            for pin in leaves:
                name,a,b,_,_ = self.pad(pin)
                require(name==net,'wrong sense network')
                pads[net].remove((a,b,pin.split('.')[0]))
                points.append((a,b))
            # Permit the tree to enter only the designated SMD lands. Keep
            # their via exclusion even on the same net. All power is foreign.
            fake = -100-len(self.saved)
            mask = []
            for l,b,r,t,z,c,k in obstacles:
                if k==1 and c==n and any(abs((l+r)/2-u)<=.51 and abs((b+t)/2-v)<=.51 for u,v in points):
                    c = fake
                mask.append((l,b,r,t,z,c,k))
            g = maze10.mask(np.array(mask,float),fake,.2)
            tree = np.zeros(2*581*481,bool)
            # Stop just inside the pad. Leave its center for the power tree.
            dx,dy = int(w*5)-2,int(h*5)-2
            require(min(dx,dy)>0,'sense land too small')
            tree[:581*481].reshape(481,581)[y-dy:y+dy+1,x-dx:x+dx+1] = True
            bounds = x-dx,y-dy,x+dx,y+dy
            traces,holes = [],[]
            for u,v in points[1:]:
                steps = maze10.path(g,tree,v*581+u,180,28,bounds)
                require(len(steps)>1,'no sense path '+target)
                tree[steps] = True
                a,b,z = maze10.decode(steps[0])
                for delta,run in groupby(np.diff(steps)):
                    count = len(list(run))
                    end = z*581*481+b*581+a+int(delta)*count
                    i,j,k = maze10.decode(end)
                    if k!=z:
                        holes.append((a,b,n))
                        g[2,max(0,b-7):b+8,max(0,a-7):a+8] = 2
                    else:
                        traces.append((a,b,i,j,z,n,.2))
                    a,b,z = i,j,k
                    bounds = (min(a,bounds[0]),min(b,bounds[1]),max(a,bounds[2]),max(b,bounds[3]))
            for l,b,r,t,z,c,k in [box(t) for t in traces]+[drill(v) for v in holes]:
                obstacles.append((l,b,r,t,z,fake,k))
            tracks.extend(traces)
            vias.extend(holes)
            self.saved[target] = dict(tracks=traces,vias=holes)


def check(path,integrated,saved):
    """Reconstruct sense copper from the saved file. Reject any extra contact."""
    spec = groups(integrated)
    require(spec.keys()==saved.keys(),'incomplete sense pairs')
    board = load(path)
    pads = {f'{f.ref}.{p.number}':(p.net,place_geom(pad_shape(p,'F.Cu'),f.x,f.y,f.rot,f.side))
            for f in board.footprints for p in f.pads}
    def grid(pt):
        return tuple(round((v-11)*10,5) for v in pt)
    def key(a,b,z,w):
        return (*sorted([tuple(a),tuple(b)]),z,w)
    filled = list(saved_fills(path))
    lengths = {}
    for target,leaves in spec.items():
        net,land = pads[target]
        require(all(pads[k][0]==net for k in leaves),'wrong pickup net')
        data = saved[target]
        expected = Counter(key((x,y),(u,v),z,w) for x,y,u,v,z,_,w in data['tracks'])
        holes = Counter((x,y) for x,y,_ in data['vias'])
        sense = [[pads[k][1] for k in leaves],[]]
        rest = [[p for k,(n,p) in pads.items() if n==net and k not in leaves and k!=target],[]]
        length = 0.
        for t in board.tracks:
            if t.net!=net:
                continue
            z = int(t.layer=='B.Cu')
            code = key(grid(t.start),grid(t.end),z,t.width)
            line = sh.LineString([t.start,t.end])
            if expected[code]:
                expected[code] -= 1
                length += line.length
                sense[z].append(line.buffer(t.width/2))
            else:
                rest[z].append(line.buffer(t.width/2))
        barrels = []
        for v in board.vias:
            if v.net!=net:
                continue
            code = grid((v.x,v.y))
            pad = sh.Point(v.x,v.y).buffer(v.size/2)
            dest = rest
            if holes[code]:
                holes[code] -= 1
                barrels.append(pad)
                dest = sense
            for layer in dest:
                layer.append(pad)
        require(not +expected and not +holes,'missing sense copper')
        for n,layer,g in filled:
            if n==net:
                rest[int(layer=='B.Cu')].append(g)
        for z in (0,1):
            overlap = sh.union_all(sense[z]).intersection(sh.union_all(rest[z]))
            require(overlap.is_empty or (z==0 and land.covers(overlap)),'shared sense copper '+target)
        # Flood only the isolated signal tree, traversing layers at its own vias.
        seen = [land,sh.Polygon()]
        remaining = [(z,p) for z in (0,1) for p in sense[z]]
        while remaining:
            old = len(remaining)
            later = []
            for z,p in remaining:
                if p.intersection(seen[z]).area>0:
                    seen[z] = seen[z].union(p)
                    if any(p is b for b in barrels):
                        seen[1-z] = seen[1-z].union(p)
                else:
                    later.append((z,p))
            require(len(later)<old,'open sense tree')
            remaining = later
        lengths[target] = length
    return lengths

def probes(integrated):
    return [[('U1.4' if integrated else 'U1.11','J2.2')],
            [('J2.1','R1.1')],[('R3.2' if integrated else 'R2.2','J2.2')]]


def transfer(domain,integrated,reference,grant):
    """Rows measure local ground, upper lead drop and lower lead drop."""
    from field2 import Dense,_mass
    from amr10 import predictor
    m = domain.mesh
    taps = probes(integrated)
    drives = [domain.drives[0],domain.drives[-1],taps[1]+taps[2]]
    if reference:
        solver = Dense(m,0,grant=grant)
        # Reciprocity. Inject one amp into each voltage pickup and read
        # the DC feeder, output and divider loop voltages independently.
        def row(pair):
            v = solver.solve(*pair).voltage
            return [sum(v[a]-v[b] for a,b in branch) for branch in drives]
        return np.array([row(t[0]) for t in taps])
    B,arms,area,i = predictor(m,drives[:2]+taps,78e6,grant,4.2)
    mass = _mass(B,arms,(arms**2).sum(axis=(1,2))/12,m.sheet/area)
    return i[:,2:].T @ (mass @ np.column_stack((i[:,:2],i[:,3]+i[:,4])))


class Feedback:
    def __init__(self,matrix):
        self.R = matrix
        require(matrix.shape==(3,3) and np.isfinite(matrix).all(),'invalid sense response')

    def __call__(self,op,duty,scale):
        # Single-ended error amplifier. Its local ground need not equal
        # the negative load terminal, even with an ideal Kelvin return.
        g,h,l = scale*op.current_A*(self.R[:,0]*duty+self.R[:,1])
        gi,hi,li = scale*self.R[:,2]
        top,bottom = op.upper_ohm,op.lower_ohm
        ref = op.output_V*bottom/(top+bottom)
        divider = (ref+g-l)/(bottom+li-gi)
        return ref+g+h+divider*(top+gi+hi)
