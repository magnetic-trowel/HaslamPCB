# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold, paired replay. Never count screening success as a routed result."""
import csv, sys, json, time
from collections import Counter,defaultdict
from pathlib import Path
from multiprocessing import Pool
import numpy as np
from trial19f import trial, inputs, load, cpu
from field19d import verify, fills_of

SEEDS=[617,947,1223]
CAP=30.


def read(path):
    return json.loads(path.read_text())


def recover(root):
    ps=list(map(Path,read(root/'parents.json')))
    tasks=[]
    for sub in ['run','repeat']:
        for p in sorted((root/sub).glob('*/trial.json')):
            d=read(p)
            if 'dc' not in d:
                i=d['index']
                tasks.append((root/'rollback',ps[i%len(ps)],i,d['seed'],d['arm'],True))
    with Pool(4) as pool:
        for r in pool.imap_unordered(trial,tasks):
            print(r,flush=True)


def audit(args):
    folder,parent,d=args
    path=folder/(d['family']+'.kicad_pcb')
    b=load(path)
    old=inputs(parent)[0]
    fp={f.ref:f for f in b.footprints}
    assert len(fp)==len(b.footprints)==len(old.footprints)
    i=d['axis']
    outline=list(old.outline[0].bounds)
    outline[2+i]+=d['width']
    np.testing.assert_allclose(outline,b.outline[0].bounds,rtol=0,atol=1e-6)
    offsets=defaultdict(set)
    for f in old.footprints:
        q=fp[f.ref]
        shift=d['width'] if (f.x,f.y)[i]>d['position'] else 0.
        pos=[f.x,f.y,f.rot]
        pos[i]+=shift
        np.testing.assert_allclose(pos,[q.x,q.y,q.rot],rtol=0,atol=1e-6)
        assert f.side==q.side
        if len(f.ref)==4:
            offsets[f.ref[1]].add(shift)
    assert len(offsets)==2 and all(len(v)==1 for v in offsets.values())
    report=read(folder/'drc.json')
    assert not report['unconnected_items'] and not report['schematic_parity']
    assert not any(v['severity']=='error' for v in report['violations'])
    return len(b.tracks),len(b.vias),dict(Counter(v['type'] for v in report['violations']))


def replay(root,sub,cap=CAP,check=False):
    ps=list(map(Path,read(root/'parents.json')))
    data={}
    tasks=[]
    rows=[]
    for file in sorted((root/sub).glob('*/trial.json')):
        d=read(file)
        cost=d['cpu']+d['parent_cpu']
        folder=file.parent
        valid='dc' in d
        primary=d
        retry=root/'rollback'/folder.name
        if not valid and (retry/'trial.json').exists():
            d=read(retry/'trial.json')
            cost+=d['cpu']
            folder=retry
        row=dict(primary,first=valid,work=cost,folder=str(folder.relative_to(root)),
                 accepted='dc' in d and cost<=cap,dc=d.get('dc'),loss=d.get('loss'))
        rows.append(row)
        if row['accepted']:
            idx=d['index']
            data.setdefault((idx,d['seed']),{})[d['arm']]=row
            row.update(terminals=d['terminals'],bounds=d['bounds'])
            tasks.append((folder,ps[idx%len(ps)],d))
    if check:
        with Pool(5) as pool:
            for row,(tracks,vias,warnings) in zip((r for r in rows if r['accepted']),pool.map(audit,tasks)):
                row.update(tracks=tracks,total_vias=vias,warnings=sum(warnings.values()),warning_types=warnings)
    paired=[]
    for key,p in sorted(data.items()):
        if len(p)==2:
            e,f=p['e'],p['f']
            assert e['terminals']==f['terminals'] and e['bounds']==f['bounds']
            assert e['initial']==f['initial'] and e['source']==f['source']
            paired.append((e,f))
    return rows,paired


def refine(args):
    root,row=args
    folder=root/row['folder']
    target=folder/'score.json'
    if target.exists():
        return
    path=folder/(row['family']+'.kicad_pcb')
    start=cpu()
    board=load(path)
    fills=fills_of(path)  # independent pcbnew refill and polygon reader
    coarse,_=verify(board,fills,.5,3)
    fine,(points,faces,T)=verify(board,fills,.32,7)
    np.savez_compressed(folder/'heat.npz',points=points,faces=faces,temperature=T)
    target.write_text(json.dumps(dict(trial=row,solves=[coarse,fine],cpu=cpu()-start)))
    print(folder.name,round(fine['total_W']*1000,3),flush=True)


def finalists(pairs):
    ids=set()
    for family in ['east','north','fork']:
        group=[p for p in pairs if p[0]['family']==family]
        for arm in (0,1):
            ids.update(p[0]['index'] for p in sorted(group,key=lambda p:p[arm]['dc'])[:2])
    return ids


def sample(root,pre=False):
    _,pairs=replay(root,'run')
    ids={e['index'] for e,f in pairs if e['index']%17==0}
    if not pre:
        ids.update(finalists(pairs))
    with Pool(4) as pool:
        pool.map(refine,[(root,row) for pair in pairs if pair[0]['index'] in ids for row in pair],chunksize=1)


if __name__=='__main__':
    root=Path(sys.argv[1])
    if sys.argv[2]=='recover':
        recover(root)
    else:
        sample(root,sys.argv[2]=='pre')
