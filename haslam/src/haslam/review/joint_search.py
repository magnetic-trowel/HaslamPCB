# SPDX-License-Identifier: GPL-3.0-or-later
"""Schedule legal local mutations using current, receivers and usable copper."""
import math

import numpy as np
import shapely as sh

from .trial_paths import _inventory, _clearance


def sections(a,b,width,domain,step):
    """Independent left and right room, clipped at the first foreign boundary."""
    d=np.subtract(b,a)
    length=float(np.linalg.norm(d))
    if not length:
        return []
    n=max(1,math.ceil(length/step))
    p=a+((np.arange(n)+.5)/n)[:,None]*d
    normal=np.array([-d[1],d[0]])/length
    # Beyond a segment length, extending a sheet laterally has diminishing
    # value. Discount lateral distance by a 45-degree spreading envelope.
    spread=width/2+length*np.minimum(np.arange(n)+.5,n-np.arange(n)-.5)/n
    rays=sh.linestrings(np.stack([p-spread[:,None]*normal,p+spread[:,None]*normal],axis=1))
    cuts=sh.intersection(rays,domain)
    parts,owner=sh.get_parts(cuts,return_index=True)
    sizes=np.full(n,width,dtype=float)
    good=sh.distance(parts,sh.points(p[owner]))<1.e-8
    np.maximum.at(sizes,owner[good],sh.length(parts[good]))
    return [(length/n,float(x)) for x in sizes]


def corridors(m,state,row,intent,losses):
    """Compare route-tree branches with available one-sided growth on each face."""
    board=m.scene.board
    objects,_=_inventory(m.scene,state,intent)
    wires=row["trial_paths"]
    obstacles=[(face,net,geom,gap,0.) for face,net,_,geom,gap in objects]
    for w in wires:
        obstacles.append((w["face"],w["net"],sh.LineString(w["xy_mm"]),
                          _clearance(board,w["net"]),w["width_mm"]/2))
    outline=sh.union_all(board.outline).buffer(-m.scene.edge)
    domains={}
    rails={}
    for w in wires:
        net,face=w["net"],w["face"]
        if net not in losses or len(w["pins"])!=2:
            continue
        if (net,face) not in domains:
            gap=_clearance(board,net)
            block=[g.buffer(r+(clear if k is None or layer=="*" else max(clear,gap)))
                   for layer,k,g,clear,r in obstacles if layer in ("*",face) and k!=net]
            domains[net,face]=outline-sh.union_all(block)
        points=w["xy_mm"]
        samples=[v for a,b in zip(points,points[1:])
                 for v in sections(a,b,w["width_mm"],domains[net,face],w["width_mm"])]
        if samples:
            rail=rails.setdefault(net,dict(branches=0,length_mm=0.,nominal_squares=0.,grown_squares=0.))
            rail["branches"]+=1
            rail["length_mm"]+=sum(d for d,_ in samples)
            rail["nominal_squares"]+=sum(d/w["width_mm"] for d,_ in samples)
            rail["grown_squares"]+=sum(d/t for d,t in samples)
    row["routing"]["growth"]=rails
    return rails


def rank(rows):
    """Rank experiments by ordinal regret per physical family, without scalar units."""
    families=(("relative_feed_cost","grown_feed","density_cost"),
              ("drive_fan_mm2","drive_span_mm","drive_mm"),
              ("preview_pickup_nH","uncancelled_nH","victim_exposure_mm"),
              ("preview_rise_K","heat_interaction"),
              ("plane_edge_cost","return_gap_mm","trial_return_gap_mm"))
    base=rows[0]["estimates"]
    groups=[[k for k in group if all(k in r["estimates"] for r in rows)] for group in families]
    # Dropping a planned wire must never improve the return coverage score.
    if "trial_return_gap_mm" in groups[-1]:
        def pairs(r):
            refs=r["routing"]["inner_planes"]["paired_reference"]
            return tuple(sorted((w["net"],tuple(sorted(w["pins"]))) for w in r["trial_paths"]
                                if w["net"] in refs and len(w["pins"])==2))
        if len({pairs(r) for r in rows})>1:
            groups[-1].remove("trial_return_gap_mm")
    def score(r):
        e=r["estimates"]
        ranks=[sum(sum(t["estimates"][k]<e[k] for t in rows) for k in g)/len(g) for g in groups if g]
        access=tuple(max(0,e[k]-base[k]) for k in ("unrouted_priority","unescaped_pads","unrouted_branches"))
        return (*access,sum(ranks),max(ranks),e["grown_feed"],e["max_displacement_mm"],r["id"])
    return sorted(rows[1:],key=score)


def diversify(search,objectives,boxes,n,poses,costs,blocked):
    """Offer the best discrete step in each independent field direction."""
    m=search.m
    step=max(1,16384//len(boxes))
    best={}
    for start in range(0,len(poses),step):
        group=poses[start:start+step]
        b=np.broadcast_to(boxes,(len(group)+1,*boxes.shape)).copy()
        for i,(x,y,a) in enumerate(group,1):
            b[i,m.parts[n]]=m.local(n,a)+(x,y,x,y)
        measures=objectives.values(b)
        if hasattr(m,"inner") and n in m.inner.owners:
            measures["plane_edge_cost"]=m.inner.costs(b)
        if blocked:
            from .layout_cost import _obstructed
            centres=(b[:,:,:2]+b[:,:,2:])/2
            measures["crowding"]=sum(w*_obstructed(centres[:,i],centres[:,j],
                b[:,other],gap[:,None]).sum(axis=1) for i,j,other,gap,w in blocked)
        measures.update(objectives.fields.evaluate(b)[0])
        for key,vec in measures.items():
            if vec[0]<=0 or key=="feed_moment_mm":
                continue
            j=int(np.argmin(vec))
            if vec[j]<vec[0]:
                idx=start+j-1
                option=(float(vec[j]/vec[0]),float(costs[idx]),n,poses[idx])
                best[key]=min(best.get(key,option),option)
    return best


class Joint:
    def __init__(self,search,objectives,opts,intent):
        self.search,self.obj,self.intent=search,objectives,intent
        self.loss,self.j=opts["loss_W"],opts["j_eff_A_mm2"]
        self.owners=set()
        if hasattr(search.m,"inner"):
            self.owners.update(search.m.inner.owners)
        ids=[*objectives.fields.active,*objectives.victims]
        ids.extend(p for pair in objectives.drive for p in pair)
        ids.extend(p for pins,_ in objectives.preview.heaters.values() for p in pins)
        self.owners.update(search.m.owner[i] for i in ids if search.m.owner[i] is not None)
        self.base=None

    def measure(self,state,row):
        rails=corridors(self.search.m,state,row,self.intent,self.loss)
        if self.base is None:
            self.base=rails
        e=row["estimates"]
        scaled=[]
        for net,w in self.loss.items():
            old,new=self.base.get(net),rails.get(net)
            # Don't credit a missing branch as free copper.
            ratio=1.
            if old and new and old["branches"]==new["branches"]:
                ratio=new["grown_squares"]/old["grown_squares"]
            scaled.append((w/max(self.loss.values()),ratio,self.j.get(net,0.)))
        e["grown_feed"]=sum(w*v for w,v,j in scaled)
        e["density_cost"]=sum(j*v for w,v,j in scaled)/max(self.j.values(),default=1.)

    def bottlenecks(self,boxes):
        """Let movable obstructions yield to a second trace pitch of growth."""
        from .layout_cost import _obstructed
        m=self.search.m
        centres=(boxes[:,:2]+boxes[:,2:])/2
        self.blocked=[]
        owners=set()
        for i,j,other,gap,_ in m.corridors:
            net=m.net[i]
            if not len(other) or net not in self.j:
                continue
            _,width=m.score.rules[net]
            space=gap+width/2
            hits=_obstructed(centres[i],centres[j],boxes[None,other],space[:,None])[0]>0
            if hits.any():
                owners.update(m.owner[k] for k in other[hits] if m.owner[k] is not None)
                self.blocked.append((i,j,other,space,self.j[net]/max(self.j.values())))
        return owners

    def offers(self,additional,gen):
        # Interleave receiver, loop and thermal champions with feed moves.
        axes=sorted(additional)
        if axes:
            axes=axes[gen%len(axes):]+axes[:gen%len(axes)]
        if "crowding" in axes:
            axes.remove("crowding")
            axes.insert(0,"crowding")
        if "plane_edge_cost" in axes:
            axes.remove("plane_edge_cost")
            axes.insert(0,"plane_edge_cost")
        return [(*additional[k][2:],k) for k in axes]
