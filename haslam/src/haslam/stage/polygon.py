# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Host adapter for the coupled polygon reference. All mesh lengths in metres."""
from collections import defaultdict
import numpy as np
import shapely as sh
from haslam.physics import surface_mesh as sm
from haslam.route import arcs
from haslam.route.critical_recheck import pad_poly
from haslam.materials import VIA_PLATING_MM


def elevations(stack):
    count=len(stack.cu_thickness)
    if count<2 or count!=len(stack.gaps)+1 or count!=len(getattr(stack,"copper",stack.cu_thickness)):
        raise ValueError("incomplete copper stack")
    z=[0.]
    for d,a,b in zip(stack.gaps,stack.cu_thickness,stack.cu_thickness[1:]):
        z.append(z[-1]+.001*(d+(a+b)/2))
    return z


def geometry(b,fills,span,*,return_pads=False):
    stack=b.stackup
    z=elevations(stack)
    shapes=defaultdict(list)
    pads=defaultdict(list)
    holes={}
    def hole(net,x,y,d,outline=(),span_z=None):
        if d<=0:
            raise ValueError("invalid drill")
        lo,hi=span_z or (z[0],z[-1])
        holes[net,x,y,lo,hi]=sm.Barrel(net,(x*.001,y*.001),lo,hi,(d+VIA_PLATING_MM)*.0005,
                                 VIA_PLATING_MM*.001,sides=8,outline=outline)
    for f in b.footprints:
        for p in f.pads:
            if not p.net or p.kind=="np_thru_hole":
                continue
            for i,l in enumerate(stack.copper):
                if l in p.layers:
                    g=pad_poly(f,p,l)
                    shapes[p.net,i].append(g)
                    if i==0 or stack.copper[0] not in p.layers:
                        pads[f.ref+"."+p.number,p.net,i].append(g)
            if p.drill:
                from haslam.board.transform import pad_angle
                from shapely.affinity import rotate
                angle=-pad_angle(f,p)
                ring=()
                if p.slot:
                    w,h=p.slot
                    dx,dy=max(w-h,0)/2,max(h-w,0)/2
                    slot=sh.LineString([(p.x-dx,p.y-dy),(p.x+dx,p.y+dy)]).buffer(
                        (min(w,h)+VIA_PLATING_MM)/2,quad_segs=4)
                    ring=tuple((x*.001,y*.001) for x,y in rotate(
                        slot,angle,origin=(p.x,p.y)).exterior.coords[:-1])
                hole(p.net,p.x,p.y,p.drill,ring)
    for t in b.tracks:
        if t.net:
            path=arcs.arc_coords(*arcs.sme_to_csa(t.start,t.mid,t.end)) if t.mid else (t.start,t.end)
            shapes[t.net,stack.copper.index(t.layer)].append(sh.LineString(path).buffer(t.width/2))
    for v in b.vias:
        if v.net:
            ids=[stack.copper.index(l) for l in v.layers]
            lo,hi=min(ids),max(ids)
            hole(v.net,v.x,v.y,v.drill,span_z=(z[lo],z[hi]))
            for i in range(lo,hi+1):
                shapes[v.net,i].append(sh.Point(v.x,v.y).buffer(v.size/2))
    for net,planes in fills.items():
        for l,gs in planes.items():
            if net:
                shapes[net,stack.copper.index(l)].extend(gs)
    copper=[]
    for (net,i),parts in sorted(shapes.items()):
        union=sh.union_all(parts,grid_size=1e-6)
        simplified=union.simplify(min(.01,span*.01),preserve_topology=True)
        copper.append(sm.Copper(net,z[i],sh.transform(simplified,lambda xy:xy*.001),
                                stack.cu_thickness[i]*.001))
    mesh=sm.build(copper,barrels=list(holes.values()),span=span*.001,repair_seams=True,max_faces=65000)
    if return_pads:
        return mesh,pads
    return mesh,terminals(mesh,pads,z)


def terminals(mesh,pads,z):
    flat=np.ptp(mesh.xyz[:,:,2],axis=1)==0
    ids=np.flatnonzero(flat)
    tris=sh.polygons(mesh.xyz[ids,:,:2]*1000)
    tree=sh.STRtree(tris)
    contacts={}
    for (key,net,i),parts in pads.items():
        g=sh.union_all(parts)
        local=[j for j in tree.query(g) if mesh.nets[ids[j]]==net and mesh.xyz[ids[j],0,2]==z[i]]
        area=sh.area(sh.intersection(tris[local],g))
        if key in contacts and i==1 and (key,net,0) in pads:
            continue
        if not area.sum()>0 or key in contacts:
            raise ValueError("unresolved or duplicate terminal "+key)
        contacts[key]=(ids[local],area/area.sum())
    return contacts

def extract(board,fills,span,*,intent=None,components=None,grant=3<<30,ratio=.26,cache=None,adaptive=False):
    from . import susceptibility as su
    from time import perf_counter
    start=perf_counter()
    circuit=list(su.pairs(board,intent,components))
    if not circuit:
        raise ValueError("no sensitive port pairs")
    mesh,pads=geometry(board,fills,span,return_pads=True)
    z=elevations(board.stackup)
    stack=board.stackup
    er=sum(stack.gaps)/sum(d/e for d,e in zip(stack.gaps,stack.er)) if len(z)>2 else stack.er[0]
    def run(m):
        return _solve(m,terminals(m,pads,z),circuit,span,ratio,er,grant,cache,adaptive)
    result,indicator=run(mesh)
    if adaptive:
        # Weight by squared diameter to avoid spending refinement on tiny
        # slivers already resolved by the polygon boundary triangulation.
        edges=mesh.xyz-np.roll(mesh.xyz,1,axis=1)
        indicator*=np.max(np.sum(edges**2,axis=2),axis=1)
        order=np.argsort(-indicator,kind="stable")
        cumulative=np.cumsum(indicator[order])
        if not cumulative[-1]>0:
            raise ArithmeticError("no field indicator")
        marked=order[:1+np.searchsorted(cumulative,.55*cumulative[-1])]
        if len(mesh.xyz)+6*len(marked)>65000:
            raise MemoryError("local refinement budget")
        fine=mesh.refine(marked)
        refined,_=run(fine)
        refined.update(coarse=result,marked=len(marked))
        result=refined
    result["seconds"]=perf_counter()-start
    if len(z)>2:
        result["dielectric"]=dict(model="series effective permittivity",er=er,levels_m=z)
    return result


def hotspots(mesh,indicator,span):
    """Net-specific overlap per physical neighbourhood for copper proposals."""
    bins=defaultdict(float)
    centers=mesh.xyz.mean(axis=1)*1000
    for net,(x,y,z),w in zip(mesh.nets,centers,indicator):
        bins[net,int(x//span),int(y//span)]+=float(w)
    return [[n,x,y,w] for (n,x,y),w in sorted(bins.items()) if w>0]


def _solve(mesh,contacts,circuit,span,ratio,er,grant,cache,adaptive):
    from . import susceptibility as su
    from haslam.physics.peec import Green,Coupled,capacitance
    from math import pi
    from time import perf_counter
    start=perf_counter()
    indicator=np.zeros(len(mesh.xyz))
    def accumulate(values):
        total=values.sum()
        if total>0:
            indicator[:]+=values/total
    g=Green(mesh,span*.001*ratio,er,grant,cache=cache)
    model=Coupled(mesh,g,contacts)
    result=dict(faces=len(mesh.xyz),setup=perf_counter()-start,span=span,rows={})
    result.update(reused=g.reused,pairs=g.pairs)
    cols={}
    for bd,s,o,sw,P in circuit:
        hz=P["f_sw"].typ
        if not np.isfinite([hz,P["D"].typ,P["I"].typ,P["V"].typ]).all() or not (
                hz>0 and 0<P["D"].typ<1 and P["I"].typ>=0 and P["V"].typ>0):
            raise ValueError("invalid operating point")
        if np.max(mesh.thickness*np.sqrt(
                pi*4e-7*pi*hz/(mesh.sheet*mesh.thickness)))>1:
            raise ValueError("outside thin conductor scope")
        if s.name+" -> "+o.name in result["rows"]:
            raise ValueError("duplicate port pair")
        if sw not in cols:
            q=np.zeros(len(mesh.xyz)) if adaptive else None
            cols[sw]=capacitance(mesh,g,sw,charges=q)
            if adaptive:
                accumulate(abs(q))
        c,err=cols[sw]
        patterns,v=su.patterns(bd,s,o,hz)
        loads=[(e.pa,e.pb,e.z(2*pi*hz)) for e in bd.circuit.elems if e.pa and e.pb]
        z,r=model.solve(hz,patterns,loads)
        if adaptive:
            # Integrated squared sheet current per face and drive/adjoint overlap.
            energies=[]
            for _,curr,*_ in r:
                j=curr[:model.D.shape[1]]
                moment=(model.W @ j).reshape(3,-1)
                div=(model.B @ j).reshape(-1,3).sum(axis=1)
                energy=mesh.sheet*(np.sum(abs(moment)**2,axis=0)+model.var*abs(div)**2)/model.area
                energies.append(energy)
                accumulate(energy)
            accumulate(np.sqrt(energies[0]*energies[1]))
        e=su.electric({n:-q for n,q in c.items() if n!=sw},v,sw,hz)
        risk=2/pi*abs(np.sin(pi*P["D"].typ))*(abs(z[0,1])*P["I"].typ+abs(e)*P["V"].typ)
        result["rows"][s.name+" -> "+o.name]=dict(hz=hz,I=P["I"].typ,V=P["V"].typ,D=P["D"].typ,z=[z[0,1].real,z[0,1].imag],
            electric=[e.real,e.imag],risk_V=risk,C=c,charge_error=err,
            residual=max(x[2] for x in r),kcl=max(x[3] for x in r))
    result["seconds"]=perf_counter()-start
    if adaptive and "coarse" not in result:
        result["pads"]={k:float(indicator[ids[w>0]].sum()) for k,(ids,w) in contacts.items()}
        result["hotspots"]=hotspots(mesh,indicator,span)
    return result,indicator
