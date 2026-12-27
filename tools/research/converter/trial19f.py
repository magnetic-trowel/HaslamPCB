# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Matched incremental redesign from previously routed controller boards."""
from collections import defaultdict
import json, random, resource, shutil, subprocess, sys, time
from multiprocessing import Pool
from pathlib import Path
from functools import lru_cache
import numpy as np
import shapely as sh
from haslam.stage.corridors import Corridor, Density, allocate, groups, spaces, transport, cross
from haslam.stage.clusters import discover
from haslam.stage.spread import proposals
from field19d import LOADS, Fields, load, sources
from elastic19f import filled, strip_blocks, update, apply
from kicad_command import kicad_cli


def cpu():
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    return time.process_time()+r.ru_utime+r.ru_stime


def drc(path):
    dest=path.parent/'drc.json'
    subprocess.run([*kicad_cli(),'pcb','drc','--refill-zones','--save-board','--schematic-parity',
                    '--format','json','-o',dest,path],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
    d=json.loads(dest.read_text())
    return dict(errors=[v['type'] for v in d['violations'] if v['severity']=='error'],
                opens=len(d['unconnected_items']),parity=len(d['schematic_parity']))


def copy_host(folder,out):
    out.mkdir(parents=True,exist_ok=True)
    for pattern in ('*.kicad_pro','*.kicad_dru','*.haslam_intent.json','*.kicad_sch','fp-lib-table'):
        for f in folder.glob(pattern):
            shutil.copy(f,out)
    return out/next(folder.glob('*.kicad_pcb')).name


def solve(b,fills,pitch=.65):
    field=Fields(b,fills,pitch)
    samples=defaultdict(list)
    loss={}
    for net,row in sources(b)[0].items():
        loss[net],data,_=field.solve(net,{k:float(np.mean(v)) for k,v in row.items()})
        for layer,xy,w in data:
            samples[net,layer].append((xy,w))
    return loss,samples


def currents(b):
    amps=defaultdict(float)
    for c in discover(b):
        a=LOADS[int(c.connector[1:])-2]
        for n in [c.rail,c.drain,c.return_net]:
            amps[n]+=a
    return dict(amps)


def prepare(pair):
    folder,out=pair
    path=copy_host(folder,out)
    shutil.copy(folder/path.name,path)
    status=drc(path)
    if any(status.values()):
        print(folder,status,flush=True)
        return
    b=load(path)
    rigid=[[f.ref for f in b.footprints if len(f.ref)==4 and f.ref[1]==j] for j in '12']
    choices=[]
    for axis in range(2):
        for ids,positions in spaces(b,axis,rigid).items():
            if not 0<len(ids)<5:
                continue
            cuts=[p for p in positions if any(cross(t.start,t.end,Corridor(axis,p,1)) is not None
                                             for t in b.tracks)]
            if cuts:
                choices.append((axis,ids,cuts))
    if not choices:
        return
    if '(filled_polygon' not in path.read_text():
        print('no reference fill',folder,flush=True)
        return
    fills=filled(path)
    start=cpu()
    loss,samples=solve(b,fills)
    density=Density(b,samples,defaultdict(lambda:float('inf'),currents(b)))
    rates=[]
    for t in b.tracks:
        line=sh.LineString([t.start,t.end])
        watts,a=density(t,line)
        rates.append((watts/line.length,a))
    data=dict(source=str(folder),choices=choices,rates=rates,loss=loss,field_cpu=cpu()-start)
    (out/'parent.json').write_text(json.dumps(data))
    return str(out)


def parents(root):
    seen=set()
    tasks=[]
    for base in [root.parent/x for x in ('m19d','m19e/final/307','m19e/541','m19e/307')]:
        for f in sorted(base.glob('*/score.json')):
            if f.parent.name.split('-')[0] not in ('east','north','fork') or '-ep' in f.parent.name:
                continue
            if not json.loads(f.read_text()).get('solves'):
                continue
            b=load(next(f.parent.glob('*.kicad_pcb')))
            key=(tuple(sorted((p.ref,p.x,p.y,p.rot) for p in b.footprints)),
                 tuple(sorted((t.start,t.end,t.width,t.net,t.layer) for t in b.tracks)))
            if key in seen:
                continue
            seen.add(key)
            tasks.append((f.parent,root/'parents'/str(len(tasks))))
    with Pool(6) as pool:
        ok=list(filter(None,pool.map(prepare,tasks)))
    print(len(tasks),len(ok))
    if not ok:
        raise ValueError('No usable M19d/e parents')
    (root/'parents.json').write_text(json.dumps(sorted(ok)))

@lru_cache(4)
def inputs(folder):
    path=next(folder.glob('*.kicad_pcb'))
    return load(path),filled(path),strip_blocks(path.read_text()),json.loads((folder/'parent.json').read_text())


def trial(args):
    root,folder,index,seed,arm,*rollback=args
    if (root/f'{index}-{seed}-{arm}'/'trial.json').exists():
        return 'cached'
    start=time.monotonic()
    base=cpu()
    out=root/f'{index}-{seed}-{arm}'
    path=copy_host(folder,out)
    b,fills,text,data=inputs(folder)
    amps=currents(b)
    axis,ids,positions=random.Random(index).choice(data['choices'])
    cuts=[Corridor(axis,p,round(2+((index*101)%997)*.022,3)) for p in positions]
    initial=random.Random(index*10000+seed).choice(cuts)
    cut=initial
    profile=None
    quiet=set()
    if arm=='f':
        rates={i:w for i,(w,a) in enumerate(data['rates'])}
        cut=allocate(b,cuts,initial,amps,rates,groups(b))
        profile=transport(b,cut,data['rates'])
        quiet={t.net for t in b.tracks if t.net.split('/')[-1].startswith(('FB','DIV','RESET','GATE'))}
    raw=update(text,cut)
    path.write_text(raw)
    placed=load(path)
    def shift(xy):
        xy=xy.copy()
        xy[xy[:,axis]>cut.at,axis]+=cut.width
        return xy
    prior={n:{l:[sh.transform(g,shift).buffer(0) for g in gs] for l,gs in layers.items()}
           for n,layers in fills.items() if n in amps}
    placement=cpu()-base
    spec=dict(zones=[],vias=[]) if rollback else proposals(placed,prior,amps.keys(),amps,profile=profile,protected=quiet)
    path.write_text(apply(raw,spec))
    design=cpu()-base
    status=drc(path)
    check=cpu()-base
    row=dict(index=index,seed=seed,arm=arm,source=data['source'],axis=axis,width=cut.width,
             initial=initial.at,position=cut.at,ports=ids,options=len(cuts),family=path.stem,
             zones=len(spec['zones']),vias=len(spec['vias']),placement=placement,growth=design-placement,
             drc=check-design,parent_cpu=data['field_cpu'] if arm=='f' else 0.,**status)
    if not any(status.values()):
        done=load(path)
        ports={f.ref:[f.x,f.y,f.rot] for f in done.footprints if f.ref.startswith('J')}
        for f in b.footprints:
            if f.ref in ports:
                expected=[f.x,f.y,f.rot]
                if f.ref in ids:
                    expected[axis]+=cut.width
                assert np.allclose(expected,ports[f.ref],rtol=0,atol=1e-6)
        row['terminals']=ports
        row['bounds']=done.outline[0].bounds
        loss,_=solve(done,filled(path))
        row.update(dc=sum(loss.values()),loss=loss)
    row.update(field=cpu()-base-check,cpu=cpu()-base,wall=time.monotonic()-start,
               rss=max(resource.getrusage(w).ru_maxrss for w in [0,-1]))
    (out/'trial.json').write_text(json.dumps(row))
    return [index,seed,arm,row.get('dc'),round(row['cpu'],2),status]


if __name__=='__main__':
    root=Path(sys.argv[1])
    ps=list(map(Path,json.loads((root.parent/'parents.json').read_text())))
    tasks=[]
    for i in range(int(sys.argv[2]),int(sys.argv[3])):
        seeds=list(map(int,sys.argv[5:]))
        for seed in (seeds if root.name=='repeat' else [seeds[i%len(seeds)]]):
            for arm in ('ef' if (seed+i)%3 else 'fe'):
                if root.name=='repeat' and seed==seeds[i%len(seeds)]:
                    continue
                tasks.append((root,ps[i%len(ps)],i,seed,arm))
    with Pool(int(sys.argv[4])) as pool:
        for result in pool.imap_unordered(trial,tasks):
            print(result,flush=True)
