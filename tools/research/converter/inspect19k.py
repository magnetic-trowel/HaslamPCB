# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent pose invariants and post-benchmark repair diagnostics."""
from results19k import R,ROOT,read,HOSTS,Pool,np
from trial19k import load,copy_host,place,serialize,drc,apply,pours,distribute,DRIVE,PROBES
import sys


def geometry(seed,arm='k'):
    folder=R/str(seed)/arm
    if not (folder/'score.json').exists():
        return
    board=load(folder/'sun.kicad_pcb')
    angles=read(folder/'score.json')['rotations']
    source=load(ROOT/f'base{seed}/sun.kicad_pcb')
    original={f.ref:f for f in source.footprints}
    if len(board.footprints)!=len(original):
        raise ValueError('footprint count changed')
    for f in board.footprints:
        src=original[f.ref]
        angle=angles.get(f.ref,0)
        if src.locked and (f.x,f.y,f.rot)!=(src.x,src.y,src.rot):
            raise ValueError('moved host anchor')
        rad=np.deg2rad(angle)
        u,v=np.cos(rad),np.sin(rad)
        if abs((f.rot-angle+180)%360-180)>1e-7:
            raise ValueError('lost angle')
        for a,c in zip(src.pads,f.pads,strict=True):
            dx,dy=a.x-src.x,a.y-src.y
            if (a.number,a.net)!=(c.number,c.net) or abs((a.lrot-c.lrot+180)%360-180)>1e-6:
                raise ValueError('land or net changed')
            if abs(c.x-f.x-u*dx-v*dy)>2e-6 or abs(c.y-f.y+v*dx-u*dy)>2e-6:
                raise ValueError('lost pad transform')
    return seed,len(angles),sum(a%90!=0 for a in angles.values())


def repair(seed,arm):
    src=R/str(seed)/arm
    raw=(ROOT/f'base{seed}/blank.pcb').read_text()
    f=load(src/'sun.kicad_pcb')
    poses={q.ref:(q.x,q.y,q.rot) for q in f.footprints if not q.locked}
    blank=place(raw,poses)
    p=copy_host(src,ROOT/'repaired'/str(seed)/arm)
    p.write_text(blank)
    b=load(p)
    final,center,vs,k,state=distribute(b,DRIVE,PROBES,seed,aggressors=['SW1','SW2'],
                                      sensitive=['FB','FBG'],price=32,tries=10)
    p.write_text(apply(serialize(blank,b,final,vs),dict(zones=pours(state,DRIVE),vias=[])))
    return seed,arm,drc(p)


if __name__=='__main__':
    if sys.argv[1]=='poses':
        with Pool(2) as pool:
            for r in pool.imap_unordered(geometry,HOSTS):
                if r:print(r,flush=True)
    else:
        for p in R.glob('*/*/verified.json'):
            if any(read(p)[key] for key in ('errors','opens','parity')):
                try:
                    print(repair(int(p.parent.parent.name),p.parent.name),flush=True)
                except ValueError as e:
                    print(p.parent.parent.name,str(e)[:90],flush=True)
