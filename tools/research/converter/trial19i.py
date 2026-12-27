# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired, budgeted research arms on the same four-layer cold start."""
import os,sys,json,time,resource,random,traceback
from multiprocessing import Pool
from pathlib import Path
import numpy as np
from haslam.stage.feedback import Relax,Descent,Allocation,front
from fresh19g import load,route,copy_host,drc
from evolve19h import move
from elastic19f import apply,pt
from field19i import DRIVE,HEAT,measure,unpack

ROOT=Path(os.environ.get('I','.'))
cpu=time.process_time


def serialize(raw,b,detail,vias,*,voids=()):
    lines,width=detail[:2]
    parts=[raw.rstrip()[:-1]]
    for (net,z,a,c),w in zip(lines,width):
        parts.append(f'(segment (start {pt(a)}) (end {pt(c)}) (width {w:.3f}) (layer "{b.stackup.copper[-z]}") (net {json.dumps(net)}))')
    zones=[dict(net='GND',layer='In1.Cu',outline=[(0,0),(112,0),(112,82),(0,82)],holes=list(voids))]
    return apply('\n'.join(parts)+')',dict(zones=zones,vias=vias))


def descent(b,result,method,k):
    metrics,detail,response,refs=result
    energy={n:v.mean() for n,v in detail[2].items()}
    model=(Relax if method=='h' else Descent)(b,[[r] for r in refs],DRIVE,energy,
                                             np.zeros((len(b.tracks),2)),HEAT,'GND')
    if method=='i':
        model.target(response,[(.5,.3,.2),(.2,.6,.2),(.2,.1,.7)][k%3])
    shift,_=model.descend(iterations=2,trust=4/(1+k%3))
    if method=='i' and not os.environ.get('M19I_REPLAY'):
        # A single move can require another block to vacate first.
        # Recheck the projected subset against the unchanged incumbent.
        for j in sorted(np.flatnonzero(shift.any(axis=1)),key=lambda j:-HEAT.get(refs[j],0.)):
            single=model.zero.copy()
            single[j]=shift[j]
            if model.legal(single):
                shift=single
                break
        else:
            return {}
    return {f.ref:(f.x+delta[0],f.y+delta[1]) for f,index in zip(b.footprints,model.owner)
            if np.any(delta:=shift[index])}


def valid(path):
    d=json.loads(path.read_text())
    return not(d['unconnected_items'] or d['schematic_parity'] or any(v['severity']=='error' for v in d['violations']))


def run(seed,method,budget,base,initial,root,cache):
    folder=root/method
    folder.mkdir(parents=True,exist_ok=True)
    p=folder/'tmp.pcb'
    rng=random.Random(seed+([3167,5981,7321][seed%3]))
    scheduler=Allocation()
    archive=[initial]
    scale=initial[-1][0]
    values=[scale]
    moves=[]
    start=cpu()
    k=0
    while cpu()-start<budget:
        t=cpu()
        op=scheduler.choose() if method=='i' else int(method=='h')
        raw,b,tracks,vias,result=archive[rng.choice(front(values))]
        item=dict(op=op)
        gain=0.
        key=rng.randrange(2**30)
        try:
            poses=descent(b,result,method,k) if op else {}
            if op:
                k+=1
            item['moved']=len(poses)
            retain=None
            if method=='i' and op:
                # Move one high-leverage component and reopen incident nets.
                poses=dict(sorted(poses.items(),key=lambda x:-HEAT.get(x[0],0.))[:1])
                item['moved']=len(poses)
                dirty={pad.net for f in b.footprints if f.ref in poses for pad in f.pads}
                dirty.add('GND')
                retain=([q for q in tracks if q[0] not in dirty],[v for v in vias if v['net'] not in dirty])
            elif method=='i' and len(moves)%3!=2:
                # Preserve logic when restarting the largest loss contributors.
                worst=sorted(DRIVE,key=lambda n:-result[1][2][n].mean())
                dirty=set(worst[:2+k%3])|{'GND'}
                retain=([q for q in tracks if q[0] not in dirty],[v for v in vias if v['net'] not in dirty])
            raw=move(raw,poses) if poses else raw
            if poses or b.tracks:
                p.write_text(raw)
                candidate=load(p)
            else:
                candidate=b
            item['placement']=cpu()-t
            opts=dict(plane='GND',wire=.16,diam=.46,gap=.16,fanout=True,layers=3)
            try:
                tr,vs,tries=route(candidate,key,tries=1 if retain else 2,retain=retain,
                                  priority_nets=DRIVE if method=='i' else (),**opts)
                item['reused']=len(retain[0]) if retain else 0
            except ValueError:
                if retain is None:
                    raise
                tr,vs,tries=route(candidate,key,tries=1,priority_nets=DRIVE,**opts)
                item['fallback']=True
            item['routing']=cpu()-t-item['placement']
            trial=measure(candidate,tr,vs,cache)
            item['cache']=trial[1][-1]
            item['field']=cpu()-t-item['placement']-item['routing']
            if cpu()-start>budget:
                item['late']=True
            else:
                val=trial[0]
                gain=float(np.maximum(0,(np.min(values,axis=0)-val)/scale).sum())
                values.append(val)
                archive.append((raw,candidate,tr,vs,trial))
                item['id']=len(values)-1
        except (ValueError,ArithmeticError,StopIteration) as exc:
            item['failure']=str(exc)[:48]
        item['cpu']=cpu()-t
        scheduler.record(op,gain,item['cpu'])
        moves.append(item)
    elapsed=cpu()-start
    # Compare the low-loss extreme of the archive. Report other axes as-is.
    pick=min(front(values),key=lambda i:values[i][0])
    raw,b,tr,vs,result=archive[pick]
    row=dict(seed=seed,method=method,budget=budget,elapsed=elapsed,values=np.array(values).tolist(),
             frontier=front(values),pick=pick,moves=moves,loss={n:x.tolist() for n,x in result[1][2].items()},
             rss=resource.getrusage(0).ru_maxrss)
    path=copy_host(base,folder)
    path.write_text(serialize(raw,b,result[1],vs))
    (folder/'score.json').write_text(json.dumps(row))
    return row


def bench(job):
    seed,budget,name=job
    base=ROOT/f'base{seed}'
    root=ROOT/name/str(seed)
    if not (base/'drc.json').exists() or not valid(base/'drc.json'):
        return seed,'no start'
    try:
        b=load(base/'sun.kicad_pcb')
        tr,vs=unpack(b)
        cache={}
        result=measure(b,tr,vs,cache)
        initial=((base/'blank.pcb').read_text(),b,tr,vs,result)
        # Warm up compiled kernels before timing any policy.
        from haslam.stage.gridhost import pathfind,reserve
        g=np.zeros((3,5,5),np.int32)
        holes=g[0].copy()
        d=np.full(g.size,100000000,np.int32)
        pathfind(g,holes,d,d.copy(),d.copy(),(2,2),(2,2),1,False,False)
        reserve(g,holes,np.array([[2,2,0]]),1,.125,.16,.46,.16)
        # A single representative trial pays compilation outside the budget.
        if not hasattr(bench,'warm'):
            tmp=root/'warm.pcb'
            root.mkdir(exist_ok=True,parents=True)
            tmp.write_text(initial[0])
            try:
                route(load(tmp),0,tries=1,plane='GND',wire=.16,diam=.46,gap=.16,fanout=True,layers=3)
            except ValueError:
                pass
            bench.warm=True
        log=[]
        for m in ('ghi','hig','igh')[seed%3]:
            row=run(seed,m,budget,base,initial,root,cache.copy())
            log.append((m,len(row['moves']),len(row['values']),row['pick'],round(row['elapsed'],2)))
        return seed,log
    except Exception:
        traceback.print_exc()
        return seed,'failed'


if __name__=='__main__':
    name,a,count,budget,workers=sys.argv[1:]
    with Pool(int(workers)) as pool:
        for row in pool.imap_unordered(bench,[(i,float(budget),name) for i in range(int(a),int(a)+int(count))]):
            print(row,flush=True)
