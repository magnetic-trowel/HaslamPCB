# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-route current and heat experiments. Never certify an unfilled zone."""
from collections import defaultdict
import numpy as np
import shapely as sh
from scipy import sparse
from scipy.sparse.csgraph import connected_components, dijkstra
from scipy.sparse.linalg import spsolve
from scipy.spatial.distance import cdist


class Sheet:
    """Square sheet conductances with insulating boundaries, including slots."""
    def __init__(self, shape, step):
        if shape.is_empty:
            raise ValueError("empty sheet")
        self.shape = shape
        x,y,r,b = shape.bounds
        nx,ny = np.maximum(1,np.ceil(np.array([r-x,b-y])/step).astype(int))
        if nx*ny>16384:
            raise ValueError("provisional grid budget")
        self.step = step
        grid = np.indices((nx,ny)).reshape(2,-1).T*step
        grid += [(x+r-(nx-1)*step)/2,(y+b-(ny-1)*step)/2]
        ids = np.arange(len(grid)).reshape(nx,ny)
        edges = np.vstack([np.stack([a.ravel(),b.ravel()],1) for a,b in
                           ((ids[:-1],ids[1:]),(ids[:,:-1],ids[:,1:]))])
        sh.prepare(shape)
        valid = sh.contains_xy(shape,*grid.T)
        edges = edges[valid[edges].all(axis=1)]
        # Endpoint membership alone would short narrow slots.
        edges = edges[sh.covers(shape,sh.linestrings(grid[edges]))]
        self.xy = grid[valid]
        self.a,self.b = (valid.cumsum()-1)[edges].T
        if not len(self.a):
            raise ValueError("sheet unresolved")
        self.adj = sparse.csr_matrix((np.ones(len(self.a)),(self.a,self.b)),shape=(len(self.xy),)*2)
        self.adj += self.adj.T
        self.labels = connected_components(self.adj,directed=False)[1]

    def node(self,p):
        d = ((self.xy-p)**2).sum(axis=1)
        for i in np.argsort(d,kind="stable"):
            if d[i]>2*self.step**2:
                break
            if d[i]==0 or self.shape.covers(sh.LineString([p,self.xy[i]])):
                return int(i)
        raise ValueError("unresolved contact or outside provisional sheet")

    def matrix(self,g):
        a,b = self.a,self.b
        return sparse.csr_matrix((np.r_[g,g,-g,-g],(np.r_[a,b,a,b],np.r_[a,b,b,a])),
                                 shape=self.adj.shape)

    def current(self,p,q,spread=True):
        i,j = self.node(p),self.node(q)
        if self.labels[i]!=self.labels[j]:
            raise ValueError("disconnected trial sheet")
        if i==j:
            if not self.shape.covers(sh.LineString([p,q])):
                raise ValueError("unresolved sheet turn")
            return [(p,q,1.)]
        if not spread:
            _,pred = dijkstra(self.adj,indices=i,return_predecessors=True)
            path=[j]
            while path[-1]!=i:
                path.append(pred[path[-1]])
            pts=[p,*self.xy[path[::-1]],q]
            return [(u,v,1.) for u,v in zip(pts,pts[1:])]
        ids = (self.labels==self.labels[i])
        ids[j]=False
        lap = self.matrix(np.ones(len(self.a)))
        rhs = np.zeros(len(self.xy))
        rhs[i],rhs[j] = 1.,-1.
        v = np.zeros_like(rhs)
        v[ids] = spsolve(lap[ids][:,ids],rhs[ids])
        if not np.isfinite(v).all() or np.max(abs(lap@v-rhs))>1e-8:
            raise ValueError("return current residual")
        return [(p,self.xy[i],1.),*zip(self.xy[self.a],self.xy[self.b],v[self.a]-v[self.b]),
                (self.xy[j],q,1.)]


def moments(edges,step):
    # Integrate each directed edge with its signed fraction of one ampere.
    a,b,w = map(np.asarray,zip(*edges))
    n = np.maximum(1,np.ceil(np.linalg.norm(b-a,axis=1)/step).astype(int))
    if n.sum()>8192:
        raise ValueError("trial segment budget")
    ix = np.repeat(np.arange(len(n)),n)
    d = ((b-a)/n[:,None])[ix]
    t = np.arange(len(ix))-(np.cumsum(n)-n)[ix]+.5
    return a[ix]+t[:,None]*d,d*w[ix,None]


def mutual(source,receiver,step):
    # mu0/(4*pi), mm to nH. Soften at half-cell scale.
    a,u = moments(source,step)
    b,v = moments(receiver,step)
    value=0.
    for k in range(0,len(a),96):
        r=cdist(a[k:k+96],b,"sqeuclidean")
        r += (.5*step)**2
        np.sqrt(r,out=r)
        value += (np.einsum("ik,jk->ij",u[k:k+96],v)/r).sum()
    return float(.1*value)


def trace(paths,net,p,q):
    # Use routed trial trees before falling back to provisional detours.
    links=defaultdict(list)
    for item in paths:
        if item["net"]!=net or len(item["pins"])!=2:
            continue
        a,b=item["pins"]
        line=item["xy_mm"]
        links[a].append((b,line))
        links[b].append((a,line[::-1]))
    seen={p}
    todo=[(p,[])]
    for node,edges in todo:
        for dest,line in links[node]:
            if dest in seen:
                continue
            seen.add(dest)
            route=edges+[(x,y,1.) for x,y in zip(line,line[1:])]
            if dest==q:
                return route
            todo.append((dest,route))


class Preview:
    def __init__(self,model,checks):
        self.m=model
        self.outline=sh.union_all(model.scene.board.outline)
        self.zones=defaultdict(list)
        for zone in model.scene.board.zones:
            if zone.net and zone.connect!="none" and not zone.footprint:
                self.zones[zone.net].append(zone)
        self.heat=checks.get("heat") or {}
        self.heaters={}
        self.missing=[]
        for name,w in self.heat.get("part_W",{}).items():
            if w>0:
                pads=[i for i,pin in enumerate(model.pin) if pin and pin.rpartition(".")[0]==name]
                if pads:
                    self.heaters[name]=(pads,w)
                else:
                    self.missing.append(name)
        self.grids={}
        self.width=max(np.subtract(self.outline.bounds[2:],self.outline.bounds[:2]))

    def interaction(self,boxes):
        # Trial direction only. Reflect nearby sources at insulating box edges.
        pts=(boxes[:,:,:2]+boxes[:,:,2:])*.5
        centers=np.stack([pts[:,ids].mean(axis=1) for ids,_ in self.heaters.values()],axis=1)
        w=np.array([w for _,w in self.heaters.values()])
        a,b=np.array(self.outline.bounds).reshape(2,2)
        d=np.minimum(centers-a,b-centers).clip(min=self.width/64)
        peak=w[None,:]*(.5/d).sum(axis=2)
        for i,x in enumerate(centers.transpose(1,0,2)):
            radius=np.maximum(np.linalg.norm(centers-x[:,None],axis=2),self.width/64)
            peak+=np.where(np.arange(len(w))==i,0.,w[i]/radius)
        return peak.max(axis=1)

    def evaluate(self,state,row,fields):
        if not self.heaters and not fields.ports and not self.missing:
            return
        boxes=self.m.boxes(state)
        xy=(boxes[:,:2]+boxes[:,2:])*.5
        paths=row["trial_paths"]
        contacts=list(self.m.scene.contacts(state))
        domains={}
        def domain(net,face):
            if (net,face) not in domains:
                shape=self.outline
                if net in self.zones:
                    shape=shape.intersection(sh.union_all([z.outline for z in self.zones[net] if face in z.layers]))
                obstacles=[g.buffer(gap) if gap else g for _,f,n,_,g,gap in contacts
                           if f in (face,"*") and n!=net]
                obstacles.extend(sh.LineString(p["xy_mm"]).buffer(p["width_mm"]/2) for p in paths
                                 if p["net"]!=net and p["face"]==face and len(p["pins"])==2)
                domains[net,face]=shape.difference(sh.union_all(obstacles))
            return domains[net,face]
        report=dict(ports={},grids=[],holds=[],scope=(
            "Provisional planar DC currents. Trial trees or independent detours, ideal plane access. "
            "No via impedance, dielectric spacing, AC redistribution, final fill or package closure. "
            "Heat assumes complete vertical mixing, nominal FR4 and 35 um zone copper."))
        if self.missing:
            report["holds"].append("missing heater lands: "+", ".join(self.missing))
        for count in (18,28):
            step=self.width/count
            report["grids"].append(step)
            sheets={}
            def leg(i,j):
                net=self.m.net[i]
                if net not in self.zones:
                    path=trace(paths,net,self.m.pin[i],self.m.pin[j])
                    if path:
                        return path,"trial"
                    mask=self.m.faces[i]&self.m.faces[j]
                    faces=[f for f,m in (("F.Cu",1),("B.Cu",2)) if mask&m]
                else:
                    faces=sorted({f for z in self.zones[net] for f in z.layers})
                    if len(faces)!=1:
                        raise ValueError("ambiguous plane: "+net)
                for factor in (1,2,3):
                    # A missing centerline in a tight escape can be a
                    # sampling failure. Keep electrical integration and
                    # plane solve on the original comparison pitches.
                    spread=net in self.zones
                    if spread and factor>1:
                        break
                    for face in faces:
                        try:
                            key=net,face,factor
                            if key not in sheets:
                                sheets[key]=Sheet(domain(net,face),step/factor)
                            path=sheets[key].current(xy[i],xy[j],spread)
                            return path,"sheet" if spread else f"detour/{factor}"
                        except ValueError:
                            continue
                raise ValueError("missing trial connection: "+net)
            for name,groups in fields.ports.items():
                try:
                    pair=[]
                    kinds=[]
                    for group in groups:
                        edges=[]
                        for i,j in group:
                            segment,kind=leg(i,j)
                            edges.extend(segment)
                            kinds.append(kind)
                        pair.append(edges)
                    v=mutual(*pair,step)
                    report["ports"].setdefault(name,[]).append(dict(nH=v,legs=kinds))
                except ValueError as e:
                    report["holds"].append(name+" "+str(e))
            if self.heaters and not self.missing:
                try:
                    if count not in self.grids:
                        self.grids[count]=Sheet(self.outline,step)
                    grid=self.grids[count]
                    power=np.zeros(len(grid.xy))
                    for pads,w in self.heaters.values():
                        for i in pads:
                            power[grid.node(xy[i])]+=w/len(pads)
                    g=np.full(len(grid.a),.3*.0016)
                    lines=sh.linestrings(grid.xy[np.column_stack([grid.a,grid.b])])
                    # Count overlapping declarations only once on each physical layer.
                    occupied=defaultdict(list)
                    for net,items in self.zones.items():
                        for face in sorted({f for z in items for f in z.layers}):
                            occupied[face].append(domain(net,face))
                    for regions in occupied.values():
                        region=sh.union_all(regions)
                        sh.prepare(region)
                        g+=.000035*390*sh.covers(region,lines)
                    film=self.heat.get("h_W_m2K",0.)
                    film=sum(film.values()) if isinstance(film,dict) else 2*film
                    sink=film*self.outline.area*1.e-6/len(power)
                    if sink<=0:
                        raise ValueError("missing cooling")
                    temp=spsolve(grid.matrix(g)+sparse.eye(len(power),format="csr")*sink,power)
                    if not np.isfinite(temp).all() or not np.isclose(temp.sum()*sink,power.sum(),atol=0):
                        raise ValueError("thermal balance")
                    report.setdefault("rise_K",[]).append(float(temp.max()))
                except ValueError as e:
                    report["holds"].append(str(e))
        metrics=row["estimates"]
        if len(report.get("rise_K",[]))==2:
            metrics["preview_rise_K"]=max(report["rise_K"])
        if fields.ports and all(len(report["ports"].get(k,[]))==2 for k in fields.ports):
            metrics["preview_pickup_nH"]=max(abs(v["nH"]) for p in report["ports"].values() for v in p)
        report["holds"]=sorted(set(report["holds"]))
        row["routing"]["preview"]=report
