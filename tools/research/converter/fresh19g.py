# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold routing trials on empty copper layers."""
from pathlib import Path
from trial19f import copy_host,load,drc,solve,cpu,currents
from elastic19f import BLOCK,strip_blocks,update,apply,pt,filled
from haslam.stage.corridors import spaces,Corridor
from haslam.stage.gridhost import route
import random,json,sys
from multiprocessing import Pool


def blank(root,index,seed):
    base=root.parent/'m19f'
    parents=json.loads((base/'parents.json').read_text())
    folder=base/'parents'/Path(parents[index%len(parents)]).name
    out=root/f'{index}-{seed}'/'blank'
    path=copy_host(folder,out)
    raw=strip_blocks((folder/path.name).read_text())
    raw=BLOCK.sub(lambda m:'' if m[1] in ('zone','segment','via') else m[0],raw)
    rng=random.Random(113407+index)
    dims=[]
    for i in rng.sample([0,1],2):
        path.write_text(raw)
        b=load(path)
        cells=[[f.ref for f in b.footprints if len(f.ref)==4 and f.ref[1]==j] for j in '12']
        cuts=[v for k,v in spaces(b,i,cells).items() if 0<len(k)<5]
        if cuts:
            cut=Corridor(i,rng.choice(rng.choice(cuts)),round(rng.uniform(1,18),3))
            raw=update(raw,cut)
            dims.append(vars(cut))
    path.write_text(raw)
    b=load(path)
    for cell in '12':
        f=next(f for f in b.footprints if f.ref=='U'+cell+'01')
        adj=[round(x*8)/8-x for x in (f.pads[0].x,f.pads[0].y)]
        def snap(m):
            if m[1]!='footprint' or not any('"'+q.ref+'"' in m[0] for q in b.footprints
                                              if len(q.ref)==4 and q.ref[1]==cell):
                return m[0]
            from elastic19f import XY
            return XY.sub(lambda t:'(at '+pt([float(t[j+2])+adj[j] for j in (0,1)]),m[0],count=1)
        raw=BLOCK.sub(snap,raw)
    path.write_text(raw)
    assert dims
    return path,folder.name,dims


def emit(path,tracks,vias):
    b=load(path)
    raw=path.read_text().rstrip()[:-1]
    for net,z,a,c in tracks:
        raw+=f'\n(segment (start {pt(a)}) (end {pt(c)}) (width 0.2) (layer "{b.stackup.copper[z]}") (net {json.dumps(net)}))'
    x,y,w,h=b.outline[0].bounds
    zones=[dict(net='GND',layer=l,outline=[(x,y),(w,y),(w,h),(x,h)],holes=[]) for l in b.stackup.copper]
    path.write_text(apply(raw+')',dict(zones=zones,vias=vias)).replace('feed-spread','reference-plane'))


def generate(args):
    root,i,seed=args
    completed=root/f'{i}-{seed}'/'base'/'route.json'
    if completed.exists():
        return i,'cached'
    start=cpu()
    path,parent,dims=blank(root,i,seed)
    out=path.parent.parent/'base'
    p=copy_host(path.parent,out)
    b=load(path)
    data=dict(index=i,seed=seed,parent=parent,dims=dims,family=path.stem,bounds=b.outline[0].bounds)
    try:
        tracks,vias,tries=route(b,seed)
        p.write_bytes(path.read_bytes())
        emit(p,tracks,vias)
        data.update(tracks=len(tracks),vias=len(vias),tries=tries,route=cpu()-start)
        data.update(drc(p))
        data['cpu']=cpu()-start
    except ValueError as e:
        data.update(failed=str(e),cpu=cpu()-start)
    (out/'route.json').write_text(json.dumps(data))
    return i,data.get('failed'),data.get('tries'),data.get('errors',[])[:3],data.get('opens'),round(cpu()-start,2)


if __name__=='__main__':
    root=Path(sys.argv[1])
    with Pool(int(sys.argv[4])) as pool:
        for r in pool.imap_unordered(generate,[(root,i,[317,811,1549][(i+(int(sys.argv[5]) if len(sys.argv)>5 else 0))%3]) for i in range(int(sys.argv[2]),int(sys.argv[3]))]):
            print(r,flush=True)
