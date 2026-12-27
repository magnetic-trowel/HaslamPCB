# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Placement and routing smoke tests without any previous layout."""
from pathlib import Path
from multiprocessing import Pool
import sys,json,re
import numpy as np
from haslam.board.transform import courtyard
from fresh19g import load,copy_host,emit,drc,route,cpu
from elastic19f import BLOCK,XY,pt


def arrange(b,seed,importance=None):
    """Greedy compact fanout on a legal lattice, retaining fixed footprints."""
    rng=np.random.default_rng(seed)
    x,y,w,h=b.outline[0].bounds
    X,Y=np.meshgrid(np.arange(x+1,w,.5),np.arange(y+1,h,.5))
    nets={f.ref:{p.net for p in f.pads if p.net and p.net!='GND'} for f in b.footprints}
    placed={}
    taken=[]
    def bounds(f):
        boxes=np.array([g.bounds for g in courtyard(f,which='extent')])
        return np.r_[boxes[:,:2].min(axis=0),boxes[:,2:].max(axis=0)]
    for f in b.footprints:
        if f.locked:
            placed[f.ref]=(f.x,f.y)
            taken.append(bounds(f))
    importance=importance or {}
    for f in sorted((f for f in b.footprints if not f.locked),key=lambda f:-len(f.pads)-importance.get(f.ref,0)):
        a,c,u,v=bounds(f)-[f.x,f.y,f.x,f.y]
        dx=round((f.pads[0].x-f.x)*8)/8-(f.pads[0].x-f.x)
        dy=round((f.pads[0].y-f.y)*8)/8-(f.pads[0].y-f.y)
        xx=X+dx
        yy=Y+dy
        ok=(xx+a>=x+.8)&(xx+u<=w-.8)&(yy+c>=y+.8)&(yy+v<=h-.8)
        gap=1.6 if w>35 else 1.25
        for l,t,r,bottom in taken:
            ok&=(xx+a>r+gap)|(xx+u<l-gap)|(yy+c>bottom+gap)|(yy+v<t-gap)
        if not ok.any():
            raise ValueError('packing')
        cost=np.hypot(xx-w/2,yy-h/2)+rng.uniform(0,2,size=X.shape)
        for ref,(px,py) in placed.items():
            if nets[ref]&nets[f.ref]:
                cost+=len(nets[ref]&nets[f.ref])*np.hypot(xx-px,yy-py)
        i=np.argmin(np.where(ok,cost,np.inf))
        px,py=xx.flat[i],yy.flat[i]
        placed[f.ref]=(px,py)
        taken.append((px+a,py+c,px+u,py+v))
    return placed


def exercise(job):
    root,h,seed=job
    out=root/f'{h}-{seed}'
    src=Path('designs')/h/'out'
    path=copy_host(src,out)
    table=out/'fp-lib-table'
    table.write_text(table.read_text().replace('${KIPRJMOD}',str(src.resolve())))
    p=src/path.name
    b=load(p)
    start=cpu()
    try:
        poses=arrange(b,seed)
        def relocate(m):
            if m[1]!='footprint':
                return m[0]
            ref=re.search(r'\(property "Reference" "([^"]+)"',m[0])[1]
            return XY.sub(lambda t:'(at '+pt(poses[ref]),m[0],count=1)
        path.write_text(BLOCK.sub(relocate,p.read_text()))
        board=load(path)
        for f in board.footprints:
            np.testing.assert_allclose([f.x,f.y],poses[f.ref],rtol=0,atol=1e-6)
        from repair19g import stitches,filled
        raw=path.read_text()
        for plane in (None,'GND'):
            try:
                tracks,vias,tries=route(board,seed,tries=12,plane=plane)
            except ValueError:
                if plane:
                    raise
                continue
            path.write_text(raw)
            emit(path,tracks,vias)
            status=drc(path)
            if status['opens'] and plane:
                vias.extend(stitches(load(path),filled(path),'GND'))
                path.write_text(raw)
                emit(path,tracks,vias)
                status=drc(path)
            result=dict(tries=tries,tracks=len(tracks),vias=len(vias),**status)
            if not any(status.values()):
                break
    except ValueError as e:
        result=dict(failed=str(e))
    result.update(family=h,seed=seed,cpu=cpu()-start)
    (out/'result.json').write_text(json.dumps(result))
    return result


if __name__=='__main__':
    with Pool(2) as pool:
        for r in pool.imap_unordered(exercise,[(Path(sys.argv[1]),h,s) for h in ('edge','split','watt','dual')
                                              for s in (317,811,1549)]):
            print(r,flush=True)
