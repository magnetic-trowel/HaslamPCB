# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched-mesh C1 control. Dimensions in mm up to mesh insertion."""
from dataclasses import replace
import json
import numpy as np
from edge8 import route,mesh_route,system,sweep,F


def pair(n=6,span=.7,flip=False):
    r = route('buck_c1')
    m,d = mesh_route(r,span)
    # Use the same rail triangulation in both solves. Cut the full
    # rectangular bridge out along its two existing horizontal seams.
    p = m.xyz*1000
    keep = ~((p[:,:,0].min(1)>=3.1-1e-9)&(p[:,:,0].max(1)<=3.9+1e-9)&
             (p[:,:,1].min(1)>=2.28-1e-9)&(p[:,:,1].max(1)<=3.72+1e-9))
    from field2 import geometry
    np.testing.assert_allclose(geometry(m)[1][~keep].sum(),.8*1.44e-6)
    xs = np.linspace(3.1,3.9,n+1)
    ys = np.r_[2.28,np.linspace(2.4,3.6,n+1),3.72]
    fixed = []
    def point(x,y):
        return (x*.001,y*.001,r.h*.001)
    for i in np.flatnonzero(keep):
        for j in range(3):
            a,b,c = np.roll(p[i],j,axis=0)
            if (np.allclose(sorted([a[0],b[0]]),[3.1,3.9]) and
                abs(a[1]-b[1])<1e-9 and min(abs(a[1]-ys[[0,-1]]))<1e-9):
                fixed.extend([point(x,a[1]),point(u,a[1]),c*.001]
                              for x,u in zip(xs,xs[1:]))
                keep[i] = False
                break
    if len(fixed)!=2*n:
        raise ValueError('unexpected rail interface')
    def strip(xgrid,ygrid):
        for x,u in zip(xgrid,xgrid[1:]):
            for y,v in zip(ygrid,ygrid[1:]):
                a,b,c,e = point(x,y),point(u,y),point(u,v),point(x,v)
                yield from ([[a,b,e],[e,b,c]] if flip else [[a,b,c],[a,c,e]])
    fixed.extend(strip(xs,ys))
    wings = [t for x in (2.9,3.9) for t in strip(np.linspace(x,x+.2,n//4+2),ys[1:-1])]
    def subset(tris):
        xyz = np.concatenate((m.xyz[keep],np.array(tris))).round(14)
        return replace(m,xyz=xyz,thickness=np.r_[m.thickness[keep],np.full(len(tris),18e-6)],
                       sheet=np.r_[m.sheet[keep],np.full(len(tris),1.72e-8/18e-6)],
                       pads=(-1,)*len(xyz),nets=tuple(np.array(m.nets)[keep])+('board',)*len(tris))
    return subset(fixed),subset(fixed+wings),d


def control(root,n=6,flip=False,steps=6):
    a,b,d = pair(n,flip=flip)
    rows = []
    for i in range(steps):
        za,ha = sweep(system(a,d,8192<<20),1)
        zb,hb = sweep(system(b,d,8192<<20),1)
        delta = (zb-za)[0].real
        rows.append(dict(faces=len(a.xyz),base=za[0].real.tolist(),
                         edit=zb[0].real.tolist(),delta=delta.tolist()))
        print(n,flip,i,len(a.xyz),np.round(delta*1e3,3),flush=True)
        if i+1==steps:
            break
        # Split identical edges in both members, including the shoulders.
        size = len(a.xyz)
        np.testing.assert_array_equal(a.xyz,b.xyz[:size])
        score = np.maximum(ha/ha.sum(axis=0),hb[:size]/hb.sum(axis=0)).max(axis=1)
        ids = np.argsort(-score,kind='stable')[:22]
        a,b = a.refine(ids),b.refine(ids)
    (root/f'pair-{n}-{int(flip)}.json').write_text(json.dumps(rows,indent=2))


def local(root,n=5,flip=False,steps=9,flat=False):
    from loss8 import assemble,sweep as sheet_sweep
    a,b,d = pair(n,flip=flip)
    def field(m):
        if flat:
            return sheet_sweep(assemble(m,d,max(F),8192<<20,odd=False,barrels=False),F)
        return sweep(system(m,d,8192<<20),1)
    rows = []
    for i in range(steps):
        # The wings and the original domain share exactly the same nodes.
        x,y,_ = b.xyz.mean(axis=1).T*1000
        inside = ~((y>2.4)&(y<3.6)&(((x>2.9)&(x<3.1))|((x>3.9)&(x<4.1))))
        a = replace(b,xyz=b.xyz[inside],thickness=b.thickness[inside],
                    sheet=b.sheet[inside],pads=tuple(np.array(b.pads)[inside]),
                    nets=tuple(np.array(b.nets)[inside]))
        za,ha = field(a)
        zb,hb = field(b)
        delta = (zb-za)[0].real
        rows.append(dict(faces=len(a.xyz),base=za[0].real.tolist(),
                         edit=zb[0].real.tolist(),delta=delta.tolist()))
        print(n,flat,i,len(b.xyz),np.round(delta*1e3,3),flush=True)
        hb[inside] -= ha
        score = (abs(hb)/za[0].real).max(axis=1)
        b = b.refine(np.argsort(-score,kind='stable')[:16])
    (root/f'local-{n}-{int(flat)}.json').write_text(json.dumps(rows,indent=2))


def shoulders(root,launch=False):
    from routes8 import run,reference
    from edge8 import variant
    from concurrent.futures import ThreadPoolExecutor
    options = dict(window=34.,slow=True,loss_band=1e9,
                   local_grid=(('X',2.7,3.3,12),('X',3.7,4.3,12),
                               ('Y',2.,2.6,15),('Y',3.4,4.,15)))
    def case(builder):
        folder = root/builder.__name__
        r = builder('buck_c1')
        if launch:
            run(folder,r,.2,**options)
        z,seconds = reference(folder,r,.2,**options)
        # 3.16 ns records. Start the taper after the 2.865 ns pulse.
        return z[0].real,window(folder,3.156e-9),seconds
    with ThreadPoolExecutor(2) as pool:
        a,b = pool.map(case,[route,variant])
    print('shoulder delta',b[0]-a[0],b[1]-a[1],a[2],b[2])
    (root/'shoulders.json').write_text(json.dumps(dict(
        base=a[0].tolist(),edit=b[0].tolist(),delta=(b[0]-a[0]).tolist(),
        tapered=(b[1]-a[1]).tolist())))


def window(folder,stop):
    """Use the same physical taper interval on the two staggered time axes."""
    def integral(name):
        t,v = np.loadtxt(folder/name,comments='%').T
        if .92*stop<2.87e-9 or t[-1]+1e-12<stop:
            raise ArithmeticError('incomplete excitation')
        phase = np.clip((t/stop-.92)/.08,0.,1.)
        taper = (1+np.cos(np.pi*phase))/2
        return (t[1]-t[0])*(np.exp(-2j*np.pi*np.outer(F,t)) @ (v*taper))
    return (integral('v0')/integral('i0')).real


def compare(root):
    from routes8 import reference
    from edge8 import variant
    values = {'Hz':F.tolist()}
    for step,sub in ((.2,'base'),(.1,'fine')):
        folders = [(root.parent/name/('fine' if step==.1 else '')/'buck_c1')
                   for name in ('.loss8','.edge8')]
        for path,build in zip(folders,(route,variant)):
            reference(path,build('buck_c1'),step,window=8.,slow=True,loss_band=1e9)
        values[sub] = (window(folders[1],3.156e-9)-window(folders[0],3.156e-9)).tolist()
    shoulders(root)
    values['local'] = json.loads((root/'shoulders.json').read_text())['tapered']
    for n in (5,6):
        values[f'panel{n}'] = json.loads((root/f'local-{n}-0.json').read_text())[-1]['delta']
    print(values)
    (root/'window.json').write_text(json.dumps(values,indent=2))


if __name__=='__main__':
    import argparse
    from pathlib import Path
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=['launch','read','panels','compare'])
    p.add_argument('root',type=Path)
    args = p.parse_args()
    args.root.mkdir(exist_ok=True,parents=True)
    if args.action=='compare':
        compare(args.root)
    elif args.action=='panels':
        control(args.root)
        control(args.root,8,True)
        local(args.root,flat=True)
        local(args.root)
        local(args.root,6,True)
    else:
        shoulders(args.root,args.action=='launch')
