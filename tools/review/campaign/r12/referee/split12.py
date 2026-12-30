# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic for disconnected laminate in otherwise ineligible thermal cells.

Only split passive, unoccupied cells. No change to grading or primary area results.
"""
from __future__ import annotations
import argparse
import hashlib
import math
import resource
import time
from pathlib import Path
import numpy as np
from scipy import sparse
import shapely as sh
import warm12 as w
from warm12 import area,g,i,l,p,plain


class Fragments(area.Geometry):
    def __init__(self,m,domain):
        self.domain=domain
        self.ny,self.nx=m.lab.shape[1:]
        self.pitch=m.pitch
        self.x=m.x0+np.arange(self.nx+1)*m.pitch
        self.y=m.y0+np.arange(self.ny+1)*m.pitch
        if not sh.box(self.x[0],self.y[0],self.x[-1],self.y[-1]).covers(domain):
            raise ValueError("clipped window")
        sh.prepare(domain)
        xc=self.x[:-1]+m.pitch/2
        yc=self.y[:-1]+m.pitch/2
        self.area=sh.contains_xy(domain,xc[None,:],yc[:,None])*m.pitch**2
        self.border=area._cells_near(m,domain)
        j,i=np.where(self.border)
        pieces=sh.intersection(self.rectangles(j,i),domain)
        self.area[j,i]=sh.area(pieces)
        self.active=self.area>0
        self.error=abs(math.fsum(self.area.ravel())-domain.area)/domain.area
        if self.error>1e-6:
            raise ArithmeticError("substrate area mismatch")
        self.split={}
        for k in np.flatnonzero(sh.get_num_geometries(pieces)>1):
            leaves=[q for q in sh.get_parts(pieces[k]) if q.area>0]
            if len(leaves)<2:
                continue
            pos=(int(j[k]),int(i[k]))
            if any(x.geom_type!="Polygon" for x in leaves) or np.any(m.lab[:,pos[0],pos[1]]>=0):
                raise ValueError("ambiguous or copper-bearing split cell")
            self.split[pos]=leaves
        if not self.split:
            raise ValueError("no disconnected material")
        if any(m.cell(v.x,v.y) in self.split for v in m.vias):
            raise ValueError("via in split cell")


def expand(m,geom,gaps,air):
    """Partition only passive links incident on a split cell."""
    A,film,idx=area.matrix(m,geom,gaps,air)
    sep={};fresh=len(film)
    for (j,i),parts in geom.split.items():
        for layer in range(len(m.layers)):
            old=int(idx[layer,j,i])
            ids=[old,*range(fresh,fresh+len(parts)-1)]
            fresh+=len(parts)-1
            sep[old]=(j,i,parts,ids)
    weights=np.pad(film,(0,fresh-len(film)))
    for old,(j,i,parts,ids)in sep.items():
        weights[ids]=film[old]*sh.area(parts)/geom.area[j,i]
    edge=sparse.triu(A,k=1,format="coo")
    touched=np.isin(edge.row,list(sep))|np.isin(edge.col,list(sep))
    left=[];right=[];entries=[]
    n=int(geom.active.sum())
    js,xs=np.where(geom.active)
    largest=0.
    for k in np.flatnonzero(touched):
        u,v=edge.row[k],edge.col[k]
        if u not in sep:
            u,v=v,u
        j,i,parts,ids=sep[u]
        if u//n!=v//n:
            assert v in sep and u%n==v%n
            links=[(s,t,part.area)for s,t,part in zip(ids,sep[v][3],parts)]
            total=geom.area[j,i]
        else:
            r,c=js[v%n],xs[v%n]
            assert abs(j-r)+abs(i-c)==1
            if v in sep:
                peers,second=sep[v][2:]
            else:
                peers=[geom.rectangles(r,c).intersection(geom.domain)]
                second=[v]
            line=sh.LineString([(geom.x[max(i,c)],geom.y[max(j,r)]),
                (geom.x[min(i,c)+1],geom.y[min(j,r)+1])])
            total=line.intersection(geom.domain).length
            links=[]
            for s,piece in zip(ids,parts):
                first=line.intersection(piece)
                for t,other in zip(second,peers):
                    common=first.intersection(other).length
                    if common>0:
                        links.append((s,t,common))
        actual=math.fsum(q[2]for q in links)
        if min(total,actual)<=0:
            raise ValueError("unresolved split face")
        relative=abs(total-actual)/total
        largest=max(largest,relative)
        if relative>1e-6:
            raise ArithmeticError("fragment face mismatch")
        for s,t,length in links:
            left.append(s);right.append(t);entries.append(edge.data[k]*length/actual)
    off=sparse.coo_matrix((np.r_[edge.data[~touched],entries],
        (np.r_[edge.row[~touched],left],np.r_[edge.col[~touched],right])),shape=(fresh,fresh)).tocsc()
    off=off+off.T
    expanded=(off+sparse.diags(weights-np.asarray(off.sum(axis=1)).ravel())).tocsc()
    if not math.isclose(float(weights.sum()),float(film.sum()),rel_tol=1e-11):
        raise ArithmeticError("film area changed")
    assert expanded.nnz>=A.nnz
    return expanded,weights,idx,sep,largest


def replay(bm,cfg,record):
    m=bm.m
    geom=Fragments(m,area.laminate(bm.b))
    settings=cfg["thermal"]
    power,projection,proof=w.resistive(bm,cfg,record)
    parts,contacts=area.contacts(bm,geom,settings.get("part_W",{}))
    q=parts+area.dissipate(geom,projection,power)
    if any(q[:,:,j,i].any() for j,i in geom.split):
        raise ValueError("loaded split cell")
    heat=float(power.sum()+sum(settings.get("part_W",{}).values()))
    A,film,idx,sep,face=expand(m,geom,bm.b.stackup.gaps,settings["h_W_m2K"])
    xy=np.tile(np.column_stack(np.where(geom.active)[::-1]),(len(m.layers),1))
    extra=np.empty((len(film)-len(xy),2))
    for j,i,_,nodes in sep.values():
        extra[np.array(nodes[1:])-len(xy)]=[i,j]
    if len(m.layers)>=area.th.ND_LAYERS:
        perm=area.th.OR.nested_dissection(A,np.vstack([xy,extra]))
        lu=area.th.OR.OrderedLU(A,perm,dict(SymmetricMode=True))
    else:
        lu=area.sla.splu(A,permc_spec="MMD_AT_PLUS_A",options=dict(SymmetricMode=True))
    values=[]
    for source in q:
        rhs=np.pad(source[:,geom.active].ravel(),(0,len(extra)))
        assert math.isclose(float(rhs.sum()),heat,rel_tol=1e-11)
        rise=lu.solve(rhs)
        flow=float(film@rise)
        balance=abs(heat-flow)/heat
        residual=float(np.linalg.norm(A@rise-rhs)/np.linalg.norm(rhs))
        if not np.isfinite(rise).all() or rise.min()<0 or max(balance,residual)>1e-6:
            raise ArithmeticError("split heat balance failed")
        values.append(dict(rise_K=float(rise.max()),relative_energy=balance,relative_residual=residual,
                           input_W=heat,released_W=flow))
    return dict(status="passive split solved",split_cells=len(geom.split),added_nodes=len(extra),
                surface_mm2=geom.domain.area,relative_area=geom.error,
                relative_faces=face,dc=proof,area_weighted=values[0],equal_supported=values[1])


def run(root,folder,prior,out):
    plan=g.pin(folder)
    metas={rec["job"]:(row,rec) for row,rec in g.frozen(root,root/"audit.json")}
    for src in sorted(prior.glob("*/probe-*.json")):
        old=g.readpacket(src)
        if old.get("reason")!="cell would join disconnected substrate":
            continue
        assert old["binding"]==w.code()
        job=old["job"]
        row,rec=metas[job]
        data=root/job/src.name
        packet=g.readpacket(data)
        assert l.sha(data)==old["primary"]
        stamp=dict(script=l.sha(__file__),area=l.sha(src),primary=old["primary"],job=job,
                   board=old["board"],pitch_mm=old["pitch_mm"],grid=old["grid"])
        dest=out/job/src.name
        if dest.exists():
            present=g.readpacket(dest)
            assert all(present[k]==v for k,v in stamp.items())
            continue
        before=time.perf_counter();cpu=time.process_time()
        binding,cf,_,pitches=p.pages(root,folder,row,rec)
        assert packet["binding"]==binding and old["pitch_mm"] in pitches
        native,saved=g.entry(root,plan,row,rec)
        path,board,fills=saved
        g.normal(board,cf)
        cfg=i.inputs(row["data"],board)
        assert plain(cfg)==packet["inputs"]
        bm,issues=g.mesh(path,board,fills,cf["window_mm"],old["pitch_mm"])
        assert not issues and hashlib.sha256(bm.m.lab.tobytes()+bm.m.cov.tobytes()).hexdigest()==old["grid"]
        try:
            with w.f.em.Operator.temporary_kernels():
                result=replay(bm,cfg,packet)
        except (ValueError,ArithmeticError)as err:
            result=dict(status="unresolved",reason=str(err))
        del bm,board,fills,saved
        dest.parent.mkdir(parents=True,exist_ok=True)
        g.save(dest,plain(dict(**stamp,**result,cpu_s=time.process_time()-cpu,
              elapsed_s=time.perf_counter()-before,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))
        print(old["board"],old["pitch_mm"],result["status"],result.get("reason",""),flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    for arg in ("root","folder","prior","out"):
        parser.add_argument(arg,type=Path)
    run(**vars(parser.parse_args()))
