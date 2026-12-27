# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Observe completed proposals at matched CPU checkpoints. Never substitute a cold start."""
from trial19l import (ROOT,valid,load,copy_host,prepare,build,select,write,cpu,DRIVE,
                      np,Pool,resource,json,sys)
from haslam.stage.orient import place
from haslam.stage.redistribute import descend
import os
from pathlib import Path

HOSTS=range(58200,58422)
BUDGETS=(8,16,24)
R=ROOT/'ranked'


def eligible(seed):
    d=ROOT/f'base{seed}/drc.json'
    return d.exists() and valid(d)


def run(job):
    seed,arm=job
    if not eligible(seed):
        return seed,'no start'
    dir=R/str(seed)/arm
    if (dir/'history.json').exists():
        return seed,'done'
    base=ROOT/f'base{seed}'
    p=copy_host(base,dir)
    raw=(base/'blank.pcb').read_text()
    b=load(base/'sun.kicad_pcb')
    cache={}
    solve=build
    choose=select
    if arm=='m':
        from trial19m import solve,choose,pack
        from haslam.stage.boundary import Store
        cache['disk']=Store(dir/'boundary.db')
    if not hasattr(run,'warm'):
        p.write_text(raw)
        try:
            solve(load(p),raw,12,6,cache)
        except (ValueError,ArithmeticError,StopIteration):
            pass
        run.warm=True
    rng=np.random.default_rng(seed+[1871,5113,8689][seed%3])
    values=[]
    candidates=[]
    moves=[]
    start=cpu()
    while cpu()-start<BUDGETS[-1] or not values:
        if len(moves)>=60:
            break
        i=len(moves)
        key=int(rng.integers(2**30))
        item=dict(key=key)
        prior=target=None
        t=cpu()
        try:
            if values and i%3!=2:
                parent=candidates[choose(values)]
                poses,target=descend(parent['board'],parent['poses'],DRIVE,parent['detail'],i//3)
                blank=place(raw,poses)
                prior=parent['paths']
                item['target']=target
            else:
                if arm=='m' and i%2==1:
                    blank,poses=pack(b,raw,key,5)
                else:
                    blank,poses=prepare(b,raw,key,5 if i%2==0 else 1)
            p.write_text(blank)
            board=load(p)
            item['placement']=cpu()-t
            x=solve(board,blank,key,6,cache,prior,target)
            item.update(x['metrics'])
            x['poses']=poses
            candidates.append(x)
            values.append(x['val'])
            item['id']=len(values)
        except (ValueError,ArithmeticError,StopIteration) as e:
            item['failure']=str(e)[:95]
        item['cpu']=cpu()-t
        item['end']=cpu()-start
        moves.append(item)
    elapsed=cpu()-start
    history=dict(seed=seed,arm=arm,elapsed=elapsed,moves=moves,values=values,
                 rss=resource.getrusage(0).ru_maxrss,selected={})
    for cap in (*BUDGETS,'complete'):
        n=sum('id' in m and (cap=='complete' or m['end']<=cap) for m in moves)
        pick=choose(values[:n])+1 if n else 0
        history['selected'][str(cap)]=pick
        if pick:
            dest=dir/str(pick)
            if not (dest/'score.json').exists():
                r=candidates[pick-1]
                pcb=copy_host(base,dest)
                write(pcb,r)
                (dest/'score.json').write_text(json.dumps(dict(seed=seed,arm=arm,pick=pick,
                     prediction=values[pick-1],rotations={k:a for k,(_,_,a) in r['poses'].items() if a},
                     modes=r['modes'],polygons=len(r['polygons']))))
    temp=dir/'pending.json'
    temp.write_text(json.dumps(history))
    temp.replace(dir/'history.json')
    return seed,history['selected'],len(values)


if __name__=='__main__':
    with Pool(int(sys.argv[2])) as pool:
        for result in pool.imap_unordered(run,[(i,sys.argv[1]) for i in HOSTS]):
            print(result,flush=True)
