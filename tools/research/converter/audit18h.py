# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Verify identical copper, independent solves, all pair directions and brute-force dominance."""
from pathlib import Path
from sys import argv
from zipfile import ZipFile,ZIP_DEFLATED
import numpy as np
from audit18g import run,read,save,require
from power18g import groups,scenario,metrics
from model18f import AXES

OBJECTIVES = AXES+['inverse_hours']


def frontier(keys,x):
    # Independent O(n^2) oracle, including equal-objective ties.
    return {key for key,row in zip(keys,x)
            if not (np.all(x<=row,axis=1)&np.any(x<row,axis=1)).any()}


def compare(x,y):
    a,b = np.triu_indices(len(x),1)
    report = {}
    for k,u,v in zip(OBJECTIVES,x.T,y.T):
        p = np.sign(u[a]-u[b])
        q = np.sign(v[a]-v[b])
        report[k] = dict(pairs=len(p),ties=int(sum(p==0)),reversals=int(sum(p*q<0)),
                         changed=int(sum(p!=q)),max_delta=float(np.max(abs(u-v))))
    return report


def reference(mesh,w,div,variance):
    # An independently implemented vectorized panel kernel, including near interactions.
    from field2 import geometry,kernel,_volume
    geo = geometry(mesh)
    G = _volume(mesh,geo,kernel(mesh,geo))
    L = sum(x.T@(G@x) for x in w.transpose(1,0,2))
    return (L+div.T@((G.diagonal()*variance)[:,None]*div))*1e-7


def crosscheck(root,ledger):
    from board15 import extract
    from campaign18g import PARTS,ports
    selected = {}
    for k,b in ledger.items():
        if 'choices' in b:
            family = b['template']['part']
            selected.setdefault((family,b['layout']['quality']['requested_pour']),[]).append(k)
    records = {}
    for keys in selected.values():
        k = min(keys,key=lambda i:ledger[i]['faces'])
        b = ledger[k]
        path = root/'control'/b['board']
        drives = ports(PARTS[b['template']['part']])
        f = extract(path,dict(kind='cell'),True,1.2,port_drives=drives,electrical_only=True,projection=reference)
        records[k] = dict(faces=f['faces'],delta_H=float(abs(f['L']-b['L']).max()))
    return records


def analyze(root,*,campaign=False):
    out = root/'boards'
    summary = read(out/'evidence.json')
    stages = [read(root/f'stage{i}.json') for i in ([3] if campaign else range(4))]
    base,modern = [read(root/name/'ledger.json') for name in ('control','modern')]
    if campaign:
        stages = [dict(stage=key,workers=stages[0]['workers'],clock=read(root/key/'clock.json'),
                  samples={k:b for k,b in book.items() if 'board' in b})
                  for key,book in [('control',base),('modern',modern)]]+stages
    require(base.keys()==modern.keys(),'different jobs')
    samples = [x['samples'] for x in stages]
    layouts = {k for k,b in base.items() if 'board' in b}
    require(all(set(x)==layouts for x in samples),'missing replay')
    for k,b in base.items():
        c = modern[k]
        if 'board' in b:
            from board15 import load
            def signature(board):
                return board.stackup,sorted((f.ref,f.x,f.y,f.rot,f.side,f.value,
                    sorted((p.number,p.shape,p.size,p.net) for p in f.pads)) for f in board.footprints)
            require(signature(load(root/'control'/b['board']))==signature(load(root/'modern'/c['board'])),
                    'stack or footprint changed '+k)
        require(b.get('layout',{}).get('copper')==c.get('layout',{}).get('copper')
                and b.get('template')==c.get('template') and b.get('faces')==c.get('faces')
                and b.get('drc')==c.get('drc') and set(b.get('choices',{}))==set(c.get('choices',{})),
                'different geometry or candidate set '+k)
    plans,_ = groups(scenario(summary['raw']),read(root/'modern/input.json')['fab_mm'])
    prepared = {k:v for group in plans.values() for k,v in group.items()}
    keys,rows = [],[]
    for k,b in base.items():
        if k in summary['extra_failures']:
            continue
        for tag,x in b.get('choices',{}).items():
            keys.append(k+'|'+tag)
            ref = samples[-1][k]
            require(prepared[tag]['d']==x['design'],'BOM changed')
            m = metrics(prepared[tag],np.array(ref['R']),np.array(ref['L']),b['layout']['area_mm2'],
                        b['layout']['quality']['neck_mm'])
            rows.append([[z[t] for t in OBJECTIVES] for z in
                         (m,x['metrics'],modern[k]['choices'][tag]['metrics'])])
    direct,g,h = np.array(rows).transpose(1,0,2)
    truth = frontier(keys,direct)
    for name,val in [('control',g),('modern',h)]:
        saved = read(root/name/'summary.json')['front']
        require(set(saved)==frontier(keys,val),'optimizer frontier disagrees with exhaustive comparison')
    found = frontier(keys,h)
    require(len(keys)==summary['choices'],'candidate count')
    stats = []
    for i,stage in enumerate(stages):
        sample = samples[i]
        require(all(sample[k]['faces']==base[k]['faces'] for k in layouts),'mesh size mismatch')
        seconds = np.array([sample[k]['field_s'] for k in sorted(layouts)])
        deltas = {axis:max(float(np.max(abs(np.array(sample[k][axis])-samples[-1][k][axis])))
                           for k in layouts) for axis in ('R','L')}
        stats.append(dict(clock=stage['clock'],stage=stage['stage'],median_s=float(np.median(seconds)),
                          p95_s=float(np.quantile(seconds,.95)),max_abs=deltas))
    n = max(b['faces'] for b in base.values() if 'board' in b)
    summary['comparison'] = dict(layouts=len(layouts),max_faces=n,workers=stages[0]['workers'],
        stages=stats,control_clock=read(root/'control/clock.json'),directions=compare(direct,h),
        versus_control=compare(g,h),direct_count=len(truth),retained=len(found&truth),
        missed=sorted(truth-found),extra=sorted(found-truth),keys=sorted(truth),
        unique_copper=len({base[k]['layout']['copper'] for k in layouts}))
    summary['panel_check'] = crosscheck(root,base)
    save(out/'comparison.json',summary)
    if campaign:
        return summary
    package(root,'M18h',summary)
    print(stats,flush=True)
    print('direct',len(truth),'retained',len(found&truth),'extra',len(found-truth),flush=True)


def package(root,name,summary):
    out = root/'boards'
    with ZipFile(root/(name+'.zip'),'w',ZIP_DEFLATED) as bundle:
        for part in summary['leaders']:
            path = out/(part.replace('/','-')+'.kicad_pcb')
            bundle.write(path,path.name)
            project = path.with_suffix('.kicad_pro')
            if project.exists():
                bundle.write(project,project.name)
        if 'extremes' in summary:
            for path in (out/'alternatives').iterdir():
                if path.suffix in ('.kicad_pcb','.kicad_pro') or path.name=='winners.png':
                    bundle.write(path,'alternatives/'+path.name)
        for name in ('comparison.json','winners.png','other/winners.png'):
            if (out/name).exists():
                bundle.write(out/name,name)


if __name__=='__main__':
    root = Path(argv[1])
    if argv[2]!='report':
        run(root,int(argv[2]),'M18h')
    analyze(root)
