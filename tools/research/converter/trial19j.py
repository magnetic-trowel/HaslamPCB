# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reserve paths before logic, compare against the unchanged G/H/I policies."""
from pathlib import Path
import os,sys,json,time,resource,traceback
from multiprocessing import Pool
import numpy as np
from haslam.stage.trunks import Trunks
from field19i import DRIVE,HEAT,measure,unpack
from trial19i import ROOT,cpu,serialize,load,route,copy_host,valid,drc,move,front

SENSE={'U1.29':'R1.2','U1.30':'R1.1','U1.13':'R2.2','U1.14':'R2.1',
       'U2.9':'R2.2','U2.10':'R2.1'}

def attempt(b,key,mode,tries=2):
    plan=Trunks(DRIVE,SENSE,escape=mode!=0,price=[0,0,26,70][mode])
    return route(b,key,plane='GND',wire=.16,diam=.46,gap=.16,fanout=True,layers=3,planner=plan,tries=tries)

def pilot(job):
    seed,mode=job
    base=ROOT.parent/'m19i'/f'base{seed}'
    out=ROOT/f'pilot{mode}'/str(seed)
    p=copy_host(base,out)
    raw=(base/'blank.pcb').read_text()
    p.write_text(raw)
    if os.getenv('PACK'):
        from haslam.stage.powerpack import arrange
        raw=move(raw,arrange(load(p),seed,DRIVE))
        p.write_text(raw)
    b=load(p)
    start=cpu()
    try:
        tr,vs,k=attempt(b,seed,mode,tries=3)
        routed=cpu()-start
        val,detail,_,_=measure(b,tr,vs,{})
        field=cpu()-start-routed
        p.write_text(serialize(raw,b,detail,vs))
        return seed,mode,k,round(routed,2),round(field,2),val.round(5).tolist(),str(drc(p))[:76]
    except Exception as exc:
        return seed,mode,repr(exc)[:120],round(cpu()-start,2)

from haslam.stage.powerpack import arrange
from haslam.stage.shoulder import shoulders
from trial19i import descent

def grow(candidate):
    raw,b,tr,vs,result=candidate
    lines,width,loss,flow,heat,hits=result[1]
    order=sorted((n for n in DRIVE if not n.startswith('SW')),key=lambda n:-loss[n].mean())
    changed,new=shoulders(b,lines,width,vs,order)
    return (changed,new),int(np.sum(new>width))


def run(seed,base,out,budget):
    rng=np.random.default_rng(seed+[3167,5981,7321][seed%3])
    b=load(base/'sun.kicad_pcb')
    tr,vs=unpack(b)
    cache={}
    original=(base/'blank.pcb').read_text()
    startpoint=(original,b,tr,vs,measure(b,tr,vs,cache))
    p=copy_host(base,out)
    # Exclude first-use compiler cost, just as for the historical policies.
    if not hasattr(run,'warm'):
        p.write_text(original)
        try:
            attempt(load(p),12,2,1)
        except ValueError:
            pass
        run.warm=True
    start=cpu()
    candidates=[startpoint]
    scores=[startpoint[-1][0]]
    moves=[]
    best=0
    expanded=None
    while cpu()-start<budget:
        t=cpu()
        i=len(moves)
        mode=3 if i%3!=1 else 2
        raw,board,_,_,result=candidates[best]
        item=dict(mode=mode)
        key=int(rng.integers(2**30))
        try:
            if i==1:
                raw=original
                item['op']='fixed'
            elif i%3==2 and best:
                # Move all interdependent groups in the descent proposal.
                poses=descent(board,result,'h',i%3)
                item['op']='joint'
                item['moved']=len(poses)
                raw=move(raw,poses)
            else:
                item['op']='pack'
                poses=arrange(b,key,DRIVE)
                item['moved']=len(poses)
                raw=move(original,poses)
            p.write_text(raw)
            candidate=load(p)
            item['placement']=cpu()-t
            tr,vs,k=attempt(candidate,key,mode,tries=2)
            item['routing']=cpu()-t-item['placement']
            trial=measure(candidate,tr,vs,cache)
            item['field']=cpu()-t-item['placement']-item['routing']
            if cpu()-start<=budget:
                item['id']=len(scores)
                scores.append(trial[0])
                candidates.append((raw,candidate,tr,vs,trial))
                if trial[0][0]<scores[best][0]:
                    best=len(scores)-1
                    expanded=None
            else:
                item['late']=True
        except (ValueError,ArithmeticError,StopIteration) as e:
            item['failure']=str(e)[:70]
        if expanded is None and cpu()-start<budget:
            when=cpu()
            detail,moved=grow(candidates[best])
            if cpu()-start<=budget:
                expanded=detail,moved
            item['grow']=cpu()-when
        item['cpu']=cpu()-t
        moves.append(item)
    elapsed=cpu()-start
    raw,board,tr,vs,trial=candidates[best]
    detail,changed=expanded or (trial[1],0)
    if changed:
        (out/'center.pcb').write_text(serialize(raw,board,trial[1],vs))
    p.write_text(serialize(raw,board,detail,vs))
    row=dict(seed=seed,method='j',budget=budget,elapsed=elapsed,values=np.asarray(scores).tolist(),
             frontier=front(scores),pick=best,moves=moves,expanded=changed,
             loss={n:x.tolist() for n,x in trial[1][2].items()},rss=resource.getrusage(0).ru_maxrss)
    (out/'score.json').write_text(json.dumps(row))
    return seed,len(scores),best,changed,round(float(scores[best][0]),3),round(elapsed,2)


def bench(job):
    seed,name,budget=job
    base=ROOT/f'base{seed}'
    if not (base/'drc.json').exists() or not valid(base/'drc.json'):
        return seed,'no start'
    try:
        return run(seed,base,ROOT/name/str(seed)/'j',budget)
    except Exception:
        traceback.print_exc()
        return seed,'failed'


if __name__=='__main__':
    name,a,count,budget,workers=sys.argv[1:]
    with Pool(int(workers)) as pool:
        for row in pool.imap_unordered(bench,[(i,name,float(budget)) for i in range(int(a),int(a)+int(count))]):
            print(row,flush=True)
