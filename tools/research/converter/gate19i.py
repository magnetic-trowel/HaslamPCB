# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Post-search check. Charge physical re-extraction separately from search."""
from report19i import ROOT,read,collect,Pool
from audit19i import check
from trial19i import serialize,load,measure,unpack,copy_host


def incumbent(seed):
    d=ROOT/str(seed)
    for m in 'ghi':
        p=d/m
        if read(p/'score.json')['pick']==0:
            return p
    return d/'start'


def restore(seed):
    p=incumbent(seed)
    if p.name=='start' and not (p/'0.6.json').exists():
        src=ROOT.parent/f'base{seed}'
        b=load(src/'sun.kicad_pcb')
        tr,vs=unpack(b)
        detail=measure(b,tr,vs,{})[1]
        path=copy_host(src,p)
        path.write_text(serialize((src/'blank.pcb').read_text(),b,detail,vs))
        check((p,'0.6'))
    if not (p/'check.json').exists():
        check((p,'check'))


def eligible(folder):
    d=read(folder/'check.json')
    return not(d['errors'] or d['opens'] or d['parity'])


def guard(row):
    seed=row['seed']
    challenger=ROOT/str(seed)/row['method']
    start=incumbent(seed)
    choices=[p for p in [start,challenger] if eligible(p)]
    return min(choices,key=lambda p:read(p/'0.6.json')['watts']) if choices else None


if __name__=='__main__':
    seeds=[r['seed'] for r in collect()[::3] if incumbent(r['seed']).name=='start']
    with Pool(2) as pool:
        pool.map(restore,seeds)
    print(seeds)


def audited():
    import numpy as np
    import json
    from trial19i import front
    rows=collect()
    detail={}
    for m in 'ghi':
        good=better=0
        gated=[]
        for row in rows:
            if row['method']!=m:
                continue
            p=ROOT/str(row['seed'])/m
            good+=eligible(p)
            winner=guard(row)
            if winner:
                gated.append(read(winner/'0.6.json')['watts'])
                better+=winner!=incumbent(row['seed'])
        detail[m]=dict(valid=good,guarded=len(gated),better=better,mean=np.mean(gated))
    fine=[]
    retained=full=0
    for i in range(0,len(rows),3):
        batch=rows[i:i+3]
        paths=[ROOT/str(r['seed'])/r['method']/'refined.json' for r in batch]
        if all(p.exists() for p in paths):
            data=[read(p) for p in paths]
            a=np.array([r['metric'] for r in batch])
            b=np.array([[d['watts'],d['heat'][-1],d['coupling']] for d in data])
            fine.extend([[abs(r['sheet']/d['watts']-1),abs(d['heat'][0]-d['heat'][1]),
                          abs(r['metric'][2]/d['coupling']-1)] for r,d in zip(batch,data)])
            # Collapse numerically identical objective values before comparison.
            retained+=len(set(front(a.round(11)))&set(front(b.round(11))))
            full+=len(front(b.round(11)))
    detail['fine']=dict(n=len(fine),worst=np.max(fine,axis=0).tolist(),median=np.median(fine,axis=0).tolist(),
                        retained=retained,full=full)
    return detail
