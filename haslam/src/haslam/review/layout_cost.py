# SPDX-License-Identifier: GPL-3.0-or-later
"""Small pad-coordinate model for exploring *unrouted* layouts.

No field solution is implied. Actual pin offsets, fixed interfaces and declared
current paths determine the springs. Candidate scoring uses distances in mm,
not measured loss or a coupling model. The routed reviewer decides.
"""
from __future__ import annotations

from collections import defaultdict
from functools import lru_cache
from math import sqrt

import numpy as np
import shapely as sh

from .settle import _SNAP, _bounds, _center


def _contacts(rows):
    """Collect outward pads and keepouts. A PTH conducts on both faces."""
    pins = {}
    for layer, net, pin, box, clearance in rows:
        if layer=="*":
            # Drills obstruct both sides, but add no extra net terminal.
            pins[net,None,tuple(box),clearance] = 3
            continue
        if layer not in ("F.Cu","B.Cu"):
            continue
        key = net,pin,tuple(box),clearance
        pins[key] = pins.get(key,0) | (1 if layer=="F.Cu" else 2)
    for row,mask in pins.items():
        yield *row,mask


def _obstructed(a,b,boxes,gap):
    """Lengths inside inflated rectangles, per trial and per obstruction.

    Each direct path segment is clipped in both Cartesian slabs. Keep the
    dimensions separate so a diagonal near a pad isn't priced as going
    through the entire pad. Collinear grazing is a conservative estimate.
    """
    a = np.asarray(a,float).reshape(-1,1,2)
    delta = np.asarray(b,float).reshape(-1,1,2)-a
    inverse = 1./np.where(delta==0,1e-12,delta)
    p = (boxes[:,:,:2]-gap-a)*inverse
    q = (boxes[:,:,2:]+gap-a)*inverse
    # Two slabs, always. Avoid the two generic reductions over millions
    # of tiny two-element rows. In particular, preserve parallel grazes.
    near, far = np.minimum(p,q), np.maximum(p,q)
    start = np.maximum(0.,np.maximum(near[:,:,0],near[:,:,1]))
    end = np.minimum(1.,np.minimum(far[:,:,0],far[:,:,1]))
    return np.maximum(end-start,0.)*np.linalg.norm(delta,axis=2)


def _proximity(a,b,points,diameter):
    """Direct length weighted by relative victim-pad size, never a voltage."""
    a = np.asarray(a,float).reshape(-1,1,2)
    delta = np.asarray(b,float).reshape(-1,1,2)-a
    v = points-a
    length2 = (delta**2).sum(axis=2)
    t = np.clip((v*delta).sum(axis=2)/np.maximum(length2,1e-20),0.,1.)
    gap = np.linalg.norm(v-t[:,:,None]*delta,axis=2)
    return np.sqrt(length2)*diameter/np.maximum(gap+diameter,1e-12)


class Geometry:
    def __init__(self, score, compact, sensitive, loops):
        self.score = score
        self.scene = scene = score.scene
        self.names = scene.names
        self.origin = scene.origin
        board_shape = sh.union_all(scene.board.outline)
        self.planes = {}
        for z in scene.board.zones:
            if z.net and not z.footprint and z.connect!="none":
                coverage = z.outline.intersection(board_shape).area/board_shape.area
                self.planes[z.net] = max(coverage,self.planes.get(z.net,0.))
        self.compact, self.sensitive = compact,sensitive
        self.local = lru_cache(None)(self._local)
        self.parts = {}
        nets = defaultdict(list)
        terminals = {}
        self.owner = []
        self.net = []
        self.pin = []
        masks,gaps = [],[]

        def collect(name, lands):
            boxes = []
            for net,pin,b,gap,mask in lands:
                i = len(self.owner)
                self.owner.append(name)
                self.net.append(net)
                self.pin.append(pin)
                masks.append(mask)
                gaps.append(gap)
                if net and pin:
                    nets[net].append(i)
                    terminals[net,pin] = i
                boxes.append(b)
            return boxes

        boxes = collect(None,_contacts(score.static))
        for n in self.names:
            start = len(self.owner)
            boxes.extend(collect(n,_contacts(score.at(n,self.origin[n]))))
            self.parts[n] = slice(start,len(self.owner))
        self.base = np.asarray(boxes,float).reshape(-1,4)
        self.faces, self.pad_gaps = masks, gaps
        self.nets = {k:np.array(v,int) for k,v in nets.items() if len(v)>1}
        self.members = {n:tuple(sorted(set(self.net[s]) & self.nets.keys()))
                        for n,s in self.parts.items()}
        self.loops = [np.array([terminals[net,p] for net,a,b in group for p in (a,b)])
                      for group in loops]
        self.legs = []
        for net,a,b,current in score.pairs:
            i,j = terminals[net,a],terminals[net,b]
            self.legs.append((i,j,(current/score.peak)**2 if current is not None else None))
        self.partner = defaultdict(list)
        for i,j,_ in self.legs:
            self.partner[i].append(j)
            self.partner[j].append(i)
        self.incident = defaultdict(list)
        for idx,(i,j,wt) in enumerate(self.legs):
            for n in {self.owner[i],self.owner[j]}:
                self.incident[n].append(idx)
        self.centre = np.array(_center(scene.bounds))
        self.corridors = []
        self.hot = []
        for i,j,w in self.legs:
            net = self.net[i]
            if net in compact and (j,i) not in self.hot and (i,j) not in self.hot:
                self.hot.append((i,j))
            layers = masks[i] & masks[j]
            if not layers:
                continue
            other = np.array([p for p,k in enumerate(self.net) if k!=net and masks[p]&layers],int)
            clearance,width = score.rules[net]
            gaps_mm = np.maximum(clearance,np.asarray(gaps)[other])+width/2
            self.corridors.append((i,j,other,gaps_mm,self.spring_weight(i,j,w)))
        self.victims = np.array([i for i,k in enumerate(self.net) if k in sensitive and self.pin[i]],int)
        for k in sorted(compact & self.nets.keys()):
            if not any(self.net[i]==k for i,j in self.hot):
                pads = self.nets[k]
                self.hot.extend((pads[0],p) for p in pads[1:])

        self._returns(masks,gaps,board_shape)

    def _returns(self,masks,gaps,outline):
        """Reserve room at the package edge before reaching a reference plane.

        Four local test sites, not an interconnect design. Avoid guessed
        diameters and any unresolved embedded via restrictions.
        """
        board = self.scene.board
        rules = board.rules
        self.returns = []
        nonlands = np.asarray([pin is None for pin in self.pin])
        if any(k.footprint and k.vias for k in board.keepouts):
            return
        known = set()
        for net in sorted(self.planes & self.score.rules.keys()):
            nc = rules.netclasses.get(board.nets[net].netclass)
            diameter = max(rules.via_min, (nc and nc.via_diameter) or 0.)
            drill = max(rules.via_drill_min, (nc and nc.via_drill) or 0.)
            if not 0<drill<diameter or diameter<drill+2*rules.annular_min:
                continue
            clearance = self.score.rules[net][0]
            radius = diameter/2
            omit = sh.union_all([k.outline for k in board.keepouts if k.vias])
            for face,side in ((1,"F.Cu"),(2,"B.Cu")):
                # A through via can reach any continuous region on another
                # layer. Erode independently before taking the union so two
                # complementary slivers cannot promise a nonexistent landing.
                targets = {}
                for layer in board.stackup.copper:
                    if layer==side:
                        continue
                    polygons = [z.outline for z in board.zones if z.net==net and layer in z.layers
                                and z.connect!="none" and not z.footprint]
                    if polygons:
                        targets[layer] = sh.union_all(polygons).difference(omit).buffer(-radius)
                if not targets:
                    continue
                area = sh.union_all(list(targets.values()))
                layers = tuple(targets)
                area = area.intersection(outline.buffer(-radius-rules.edge_clearance))
                sh.prepare(area)
                distances = np.maximum(np.maximum(clearance,np.asarray(gaps))+radius,
                                       rules.hole_clearance+drill/2)
                distances[nonlands] = np.maximum(distances[nonlands],rules.hole_to_hole+drill/2)
                for i,j,_ in self.legs:
                    for p in (i,j):
                        if p in known or self.net[p]!=net or masks[p]!=face:
                            continue
                        known.add(p)
                        self.returns.append((p,area,layers,diameter,distances))

    def _access(self,boxes,moved=None):
        """Projected local exit occupancy. Same-net pads still need room."""
        for i,area,layer,diameter,distances in self.returns:
            # For a stationary via probe, check other stationary contacts
            # once. Only pads belonging to the trial component can change
            # availability. Moving probes still need all the contacts.
            fixed = moved is not None and not moved.start <= i < moved.stop
            sample = boxes[:1] if fixed else boxes
            a,b,c,d = sample[:,i].T
            x,y = (a+c)/2,(b+d)/2
            step = distances[i]+_SNAP
            u = np.stack((a-step,c+step,x,x),axis=1)
            v = np.stack((y,y,b-step,d+step),axis=1)
            open_ = sh.contains_xy(area,u,v)
            if fixed:
                mask = np.ones(len(distances),bool)
                mask[moved] = False
                static = boxes[0,mask]
                dx = np.maximum(0.,np.maximum(static[:,0]-u.T,u.T-static[:,2]))
                dy = np.maximum(0.,np.maximum(static[:,1]-v.T,v.T-static[:,3]))
                open_ &= ~np.any(dx*dx+dy*dy < distances[mask]**2,axis=1)
                open_ = np.broadcast_to(open_,(len(boxes),4)).copy()
                nearby,d2 = boxes[:,moved],distances[moved]**2
            else:
                nearby,d2 = boxes,distances**2
            for site in range(4):
                if fixed and not open_[0,site]:
                    continue
                dx = np.maximum(0.,np.maximum(nearby[:,:,0]-u[:,site,None],u[:,site,None]-nearby[:,:,2]))
                dy = np.maximum(0.,np.maximum(nearby[:,:,1]-v[:,site,None],v[:,site,None]-nearby[:,:,3]))
                open_[:,site] &= ~np.any(dx*dx+dy*dy<d2,axis=1)
            yield i,layer,diameter,open_

    def _local(self, n, angle):
        return np.array([b for _,_,b,_,_ in _contacts(self.score.at(n,(0,0,angle)))],
                        dtype=float).reshape(-1,4)

    def boxes(self, state):
        boxes = self.base.copy()
        for n,(x,y,a) in state.items():
            boxes[self.parts[n]] = self.local(n,a)+(x,y,x,y)
        return boxes

    def harmonic(self, angles):
        """Solve a star per net instead of biasing high-degree nets by pad count.

        Fixed pins have known world coordinates. Express free translations
        relative to the centre so unanchored islands start in the interior.
        A translation and a pin offset are different for asymmetrical parts.
        """
        from scipy.sparse import coo_matrix
        from scipy.sparse.linalg import lsqr

        idx = {n:i for i,n in enumerate(self.names)}
        hub = {k:len(idx)+i for i,k in enumerate(self.nets)}
        offsets = (self.base[:,:2]+self.base[:,2:])/2-self.centre
        for n,a in angles.items():
            b = self.local(n,a)
            offsets[self.parts[n]] = (b[:,:2]+b[:,2:])/2
        row,col,val,right = [],[],[],[]

        def spring(i,j,dx,w):
            for c,sign in ((i,1),(j,-1)):
                if c is not None:
                    row.append(len(right))
                    col.append(c)
                    val.append(sign*sqrt(w))
            right.append(dx*sqrt(w))

        for net,pads in self.nets.items():
            for i in pads:
                spring(idx.get(self.owner[i]),hub[net],-offsets[i],
                       self.net_weight(net)/len(pads))
        for i,j,w in self.legs:
            spring(idx.get(self.owner[i]),idx.get(self.owner[j]),
                   offsets[j]-offsets[i],self.spring_weight(i,j,w))
        if not right:
            return {n:(*self.centre,a) for n,a in angles.items()}
        size = len(idx)+len(hub)
        mat = coo_matrix((val,(row,col)),shape=(len(right),size)).tocsr()
        pos = np.stack([lsqr(mat,b)[0] for b in np.asarray(right).T],axis=1)+self.centre
        return {n:(*map(float,pos[idx[n]]),a) for n,a in angles.items()}

    def spring_weight(self,i,j,w):
        if w is None:
            return 1.
        if self.net[i] in self.planes:
            # A broad pour may spread DC current. Price its pull
            # using the relative land and board scales. Don't discount the
            # high-frequency local return, even when it shares that net.
            b = self.base[[i,j]]
            land = (b[:,2:]-b[:,:2]).max()
            x,y,u,v = self.scene.bounds
            scale = min(1.,land/max(1e-12,min(u-x,v-y)))
            return w*(1.-self.planes[self.net[i]]*(1.-scale))
        return w

    def net_weight(self, net):
        if net in self.compact or net in self.sensitive:
            return 1.
        if net in self.planes:
            # A zone is an opportunity, never proof that copper connects.
            return (1.-self.planes[net])/max(1,len(self.nets))
        return 1./max(1,len(self.nets))

    def anchors(self, n, state, fixed):
        """Incident counterpart pads in absolute coordinates for face alignment."""
        boxes = self.boxes(state)
        positions = (boxes[:,:2]+boxes[:,2:])/2
        s = self.parts[n]
        for i in range(s.start,s.stop):
            k = self.net[i]
            candidates = [j for j in self.nets.get(k,())
                          if self.owner[j]!=n and (not self.owner[j] or self.owner[j] in fixed)]
            if not candidates:
                continue
            near = sorted(candidates,key=lambda j:np.sum((positions[j]-positions[i])**2))
            for j in dict.fromkeys([p for p in self.partner[i] if p in candidates]+near[:2]):
                other = self.owner[j]
                if other:
                    group = [b for _,skip,b in self.scene.blocks_of(other,state[other]) if not skip]
                else:
                    x,y = positions[j]
                    group = [b for _,skip,b in self.scene.blocks if not skip and
                             b[0]<=x<=b[2] and b[1]<=y<=b[3]]
                yield i-s.start,positions[j],(_bounds(group) if group else boxes[j])

    def sidestep(self,n,state):
        """Move a blocker to either side of a straight loaded path.

        A passive with no incident high-current net can determine the
        entire route. Generate tangent translations in the path frame.
        """
        own = self.parts[n]
        rows = [(i,j,ids,gap) for i,j,ids,gap,_ in self.corridors
                if self.owner[i]!=n and self.owner[j]!=n]
        if not rows:
            return
        b = self.boxes(state)
        pos = (b[:,:2]+b[:,2:])/2
        for i,j,ids,gap in rows:
            moving = (ids>=own.start)&(ids<own.stop)
            group = ids[moving]
            if not len(group):
                continue
            width = gap[moving]
            hit = _obstructed(pos[i],pos[j],b[None,group],width[:,None])[0]>0
            if not np.any(hit):
                continue
            dx,dy = pos[j]-pos[i]
            normal = np.array([-dy,dx])/np.hypot(dx,dy)
            h = (b[group,2:]-b[group,:2])/2+width[:,None]
            reach = h @ np.abs(normal)
            side = (pos[group]-pos[i]) @ normal
            for shift in (min(-reach-side)-_SNAP,max(reach-side)+_SNAP):
                yield np.asarray(state[n][:2])+normal*shift

    def measures(self, state):
        """Extra explanations only. Keep unlike quantities on separate axes."""
        b = self.boxes(state)
        pos = (b[:,:2]+b[:,2:])/2
        lengths = {k:float(np.ptp(pos[v],axis=0).sum()) for k,v in self.nets.items()}
        loaded = [(w, float(np.linalg.norm(pos[i]-pos[j]))) for i,j,w in self.legs if w is not None]
        exposure = self._exposure(lambda i:pos[i],b[None,:,:])
        blocked = sum(float(_obstructed(pos[i],pos[j],b[None,other],gap[:,None]).sum())
                      for i,j,other,gap,_ in self.corridors)
        return dict(direct_obstruction_mm=blocked if self.corridors else None,
                    sensitive_exposure_mm=float(exposure[0]) if exposure is not None else None,
                    compact_span_mm=sum(lengths.get(k,0.) for k in sorted(self.compact)) if self.compact else None,
                    sensitive_span_mm=sum(lengths.get(k,0.) for k in sorted(self.sensitive)) if self.sensitive else None,
                    weighted_feed_mm=(sum(w*d for w,d in loaded)/sum(w for w,d in loaded) if loaded else None))

    def _exposure(self,at,boxes):
        if not len(self.victims) or not self.hot:
            return None
        v = boxes[:,self.victims]
        pts = (v[:,:,:2]+v[:,:,2:])/2
        size = (v[:,:,2:]-v[:,:,:2]).max(axis=2)
        return sum(_proximity(at(i),at(j),pts,size).max(axis=1) for i,j in self.hot)

    def routing(self,state):
        """Compact witnesses for a person or model handing poses to a router."""
        b = self.boxes(state)
        pos = (b[:,:2]+b[:,2:])/2
        obstacles,hot,feeds = [],[],[]
        for i,j,other,gap,w in self.corridors:
            if not len(other):
                continue
            cut = _obstructed(pos[i],pos[j],b[None,other],gap[:,None])[0]
            k = cut.argmax()
            if cut[k]>0:
                row = dict(leg=[self.net[i],self.pin[i],self.pin[j]],
                           blocker=self.pin[other[k]] or "keepout or drill",overlap_mm=float(cut[k]))
                obstacles.append((w*cut[k],row))
        for i,j,w in self.legs:
            if w is not None:
                feeds.append((self.spring_weight(i,j,w)*np.linalg.norm(pos[i]-pos[j]),[self.net[i],self.pin[i],self.pin[j]]))
        if len(self.victims):
            v = b[self.victims]
            size = (v[:,2:]-v[:,:2]).max(axis=1)
            for i,j in self.hot:
                risk = _proximity(pos[i],pos[j],pos[None,self.victims],size)[0]
                p = self.victims[risk.argmax()]
                hot.append((risk.max(),dict(leg=[self.net[i],self.pin[i],self.pin[j]],
                                            sensitive_pad=self.pin[p],sensitive_net=self.net[p])))
        hints = {}
        if obstacles:
            hints["check_detour"] = max(obstacles,key=lambda r:r[0])[1]
        if hot:
            hints["separate_sensitive_route"] = max(hot,key=lambda r:r[0])[1]
        if feeds:
            hints["reserve_width"] = max(feeds,key=lambda r:r[0])[1]
        if self.planes:
            hints["verify_plane_access"] = sorted(self.planes)
        if self.returns:
            hints["test_via_escapes"] = [dict(pin=self.pin[i],diameter_mm=d,
                      clear_directions=[axis for axis,ok in zip(("left","right","up","down"),free[0]) if ok],
                      **(dict(layer=layers[0]) if len(layers)==1 else dict(possible_layers=list(layers))))
                for i,layers,d,free in self._access(b[None,:,:])]
        return hints

    def rank(self,n,state,poses):
        """Update only moved pad coordinates for a batch of local candidates."""
        own = self.parts[n]
        box = self.boxes(state)
        # Do not grow temporary arrays like poses times the whole board.
        count = max(1, 32768//max(1,len(box)))
        result = []
        for start in range(0,len(poses),count):
            coords = np.array(poses[start:start+count],float)
            trial = np.broadcast_to(box,(len(coords),*box.shape)).copy()
            for a in dict.fromkeys(coords[:,2]):
                rows = coords[:,2]==a
                trial[rows,own] = self.local(n,a)[None,:,:]+coords[rows,:2][:,None,[0,1,0,1]]
            result.extend(self._cost(trial,n))
        return np.asarray(result)

    def best(self,states):
        """Reuse the same objective for a simultaneous group change."""
        best = None
        value = float("inf")
        count = max(1,32768//max(1,len(self.base)))
        for start in range(0,len(states),count):
            chunk = states[start:start+count]
            scores = self._cost(np.stack([self.boxes(s) for s in chunk]))
            i = int(np.argmin(scores))
            if scores[i]<value:
                best,value = chunk[i],scores[i]
        return best

    def _cost(self,boxes,n=None):
        """Pre-route ordering only. Each term is a distance proxy in mm."""
        pos = (boxes[:,:,:2]+boxes[:,:,2:])/2
        cost = np.zeros(len(pos))
        for k in (self.nets if n is None else self.members[n]):
            cost += self.net_weight(k)*np.ptp(pos[:,self.nets[k]],axis=1).sum(axis=1)
        for leg in (range(len(self.legs)) if n is None else self.incident[n]):
            i,j,w = self.legs[leg]
            cost += np.linalg.norm(pos[:,i]-pos[:,j],axis=1)*self.spring_weight(i,j,w)
        # A moved resistor can block a power corridor without sharing a net.
        # Static obstacles cancel on unchanged legs.
        for i,j,other,gap,w in self.corridors:
            if n is not None and self.owner[i]!=n and self.owner[j]!=n:
                own = self.parts[n]
                active = (other>=own.start)&(other<own.stop)
                other,gap = other[active],gap[active]
            if len(other):
                cut = _obstructed(pos[:,i],pos[:,j],boxes[:,other],gap[:,None])
                cost += w*cut.sum(axis=1)
        exposure = self._exposure(lambda i:pos[:,i],boxes)
        if exposure is not None:
            cost += exposure
        for group in self.loops:
            if n is not None and not any(self.owner[i]==n for i in group):
                continue
            p = pos[:,group]
            p -= p.mean(axis=1,keepdims=True)
            x,y = p[:,:,0],p[:,:,1]
            twice = abs(x*np.roll(y,1,axis=1)-y*np.roll(x,1,axis=1))
            cost += np.sqrt(twice.sum(axis=1)/2)
        for i,_,diameter,free in self._access(boxes, self.parts[n] if n is not None else None):
            cost += diameter*(1.-free.mean(axis=1))
        return cost
