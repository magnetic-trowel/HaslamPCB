# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M19k development stages on earlier hosts, evaluation on held-out hosts."""
from trial19j import ROOT,SENSE,DRIVE,HEAT,serialize,cpu,load,unpack,copy_host,drc,valid,front
from haslam.stage.orient import orient,place
from haslam.stage.powerpack import arrange
from haslam.stage.trunks import route_power
from field19i import score,response,measure
import numpy as np
from multiprocessing import Pool
import sys,json,traceback,resource

PROBES={**SENSE,'U2.8':'R2.2'}
BANKS=[('Q1','Q2',['C1','C2','C3'],'BUS','SW1'),('Q3','Q4',['C4','C5','C6'],'SYS','SW2')]


def prepare(b,raw,key,stage):
    loops=[([hi,lo,c],12. if stage==2 else 6.) for hi,lo,caps,*_ in BANKS for c in caps] if stage>=2 else []
    poses=arrange(b,key,DRIVE,loops=loops)
    poses=orient(b,poses,DRIVE,loops,passes=1,diagonal=stage>=2)
    return place(raw,poses),poses


def experiment(job):
    seed,stage=job
    base=ROOT.parent/'m19j'/f'base{seed}'
    p=copy_host(base,ROOT/f'iter{stage}'/str(seed))
    raw=(base/'blank.pcb').read_text()
    b=load(base/'sun.kicad_pcb')
    t=cpu()
    try:
        blank,poses=prepare(b,raw,seed,stage)
        p.write_text(blank)
        board=load(p)
        prep=cpu()-t
        from haslam.stage.commutate import distribute
        if stage>=3:
            final,initial,vs,k,state=distribute(board,DRIVE,PROBES,seed,aggressors=['SW1','SW2'],sensitive=['FB','FBG'],price=32,tries=3)
        else:
            final,initial,vs,k=route_power(board,DRIVE,PROBES,seed,plane='GND',spread=[n for n in DRIVE if not n.startswith('SW')],tries=3)
        cost=cpu()-t-prep
        (p.parent/'center.pcb').write_text(serialize(blank,board,initial,vs))
        p.write_text(serialize(blank,board,final,vs))
        from audit19j import check
        if stage>=4:
            from haslam.stage.commutate import pours
            from elastic19f import apply,filled
            p.write_text(apply(p.read_text(),dict(zones=pours(state,DRIVE),vias=[])))
        checks=drc(p) if stage>=4 else check(p)
        if any(checks.values()):
            return seed,str(checks)[:120]
        from metrics19j import refine
        if stage>=4:
            from audit19j import extract
            d=extract(p,.6,filled(p))
            bc=load(p.parent/'center.pcb')
            model=response(bc,score(bc,*unpack(bc),{},as_built=True),[],.25)
            d['mutual']=.1*np.sqrt(model.noise(np.zeros((1,2)))[0])
        else:
            d=refine(p.parent)
        return seed,sum(bool(a) for x,y,a in poses.values()),round(prep,2),round(cost,2),k,round(d['watts'],4),round(d['mutual'],6),max(d['kelvin_mv'])
    except Exception as exc:
        if not str(exc).startswith('unrouted'):
            traceback.print_exc()
        return seed,str(exc)[:110],round(cpu()-t,2)


from haslam.stage.commutate import distribute,pours
from spectrum19k import impedance
from elastic19f import apply
from trial19j import grow


def evaluate(board,initial,final,vs,cache):
    lines,_=initial
    _,width=final
    detail=score(board,lines,vs,cache,routed=(lines,width))
    model=response(board,detail,[],.75)
    zero=np.zeros((1,2))
    modes=impedance(board,lines,width,vs,BANKS)
    return [float(sum(detail[2].values()).mean()),float(model.thermal(zero)[0]),
            float(.1*np.sqrt(model.noise(zero)[0])),float(sum(x['ac_w'] for x in modes))],modes


def choose(values):
    # Equal votes per physical axis. No hard ripple or coupling cutoffs.
    feasible=front(values)
    a=np.asarray(values)[feasible]
    objectives=np.c_[a[:,0]+a[:,3],a[:,1],a[:,2]]
    rank=(objectives[:,None,:]>objectives[None,:,:]).sum(axis=1)
    return feasible[int(np.lexsort((objectives[:,0],rank.sum(axis=1),rank.max(axis=1)))[0])]


def campaign(job):
    seed,dev,budget=job
    base=(ROOT.parent/'m19j' if dev else ROOT)/f'base{seed}'
    if not (base/'drc.json').exists() or not valid(base/'drc.json'):
        return seed,'no start'
    out=ROOT/('iter5' if dev else 'ranked')/str(seed)/'k'
    p=copy_host(base,out)
    original=(base/'blank.pcb').read_text()
    b=load(base/'sun.kicad_pcb')
    tr,vs=unpack(b)
    cache={}
    initial=measure(b,tr,vs,cache)
    opts=dict(aggressors=['SW1','SW2'],sensitive=['FB','FBG'])
    if not hasattr(campaign,'warm'):
        p.write_text(original)
        try:
            distribute(load(p),DRIVE,PROBES,12,price=32,tries=1,**opts)
        except ValueError:
            pass
        campaign.warm=True
    rng=np.random.default_rng(seed+[3167,5981,7321][seed%3])
    tries=[]
    values=[]
    candidates=[]
    t0=cpu()
    while cpu()-t0<budget:
        t=cpu()
        i=len(tries)
        key=int(rng.integers(2**30))
        item={'key':key}
        try:
            if i%3==2 and values:
                blank,board,poses,*_=candidates[choose(values)]
                item['reuse']=True
            else:
                blank,poses=prepare(b,original,key,5 if i%3==0 else 1)
                p.write_text(blank)
                board=load(p)
            item['placement']=cpu()-t
            t1=cpu()
            final,center,vs,k,state=distribute(board,DRIVE,PROBES,key,price=[42,24,62][i%3],
                                             tries=2 if not values else 1,**opts)
            item['routing']=cpu()-t1
            moment=cpu()
            val,modes=evaluate(board,center,final,vs,cache)
            item['field']=cpu()-moment
            if cpu()-t0<budget:
                polygons=pours(state,DRIVE)
                item['pours']=cpu()-moment-item['field']
                if cpu()-t0<=budget:
                    candidates.append((blank,board,poses,final,center,vs,polygons,modes))
                    values.append(val)
                    item['id']=len(values)
            if 'id' not in item:
                item['late']=True
        except (ValueError,ArithmeticError,StopIteration) as e:
            item['failure']=str(e)[:88]
        item['cpu']=cpu()-t
        tries.append(item)
    elapsed=cpu()-t0
    if values:
        idx=choose(values)
        blank,board,poses,final,center,vs,polygons,modes=candidates[idx]
        pick=idx+1
        p.write_text(apply(serialize(blank,board,final,vs),dict(zones=polygons,vias=[])))
    else:
        # Retain the exact common start if no new complete candidate qualified.
        pick=0
        center=initial[1][:2]
        poses={}
        modes=[]
        polygons=[]
        blank=original
        vs=unpack(b)[1]
        p.write_text(serialize(blank,b,center,vs))
    (out/'center.pcb').write_text(serialize(blank,b,center,vs))
    scores=[[*initial[0],None],*values]
    row=dict(seed=seed,budget=budget,elapsed=elapsed,pick=pick,values=scores,moves=tries,
             rotations={r:a for r,(x,y,a) in poses.items() if a},polygons=len(polygons),modes=modes,
             frontier=[i+1 for i in front(values)] if values else [0],rss=resource.getrusage(0).ru_maxrss)
    (out/'score.json').write_text(json.dumps(row))
    return seed,pick,len(values),np.round(scores[pick][:3],5).tolist(),len(row['rotations']),len(polygons)


def worker(seed):
    return campaign((seed,False,16))


if __name__=='__main__':
    if sys.argv[1]=='run':
        with Pool(int(sys.argv[2])) as pool:
            for row in pool.imap_unordered(worker,range(48120,48348)):
                print(row,flush=True)
    else:
        stage=int(sys.argv[1])
        with Pool(5) as pool:
            seeds=(37020,37039,37059,37118,37214)
            jobs=[(i,True,12) for i in seeds] if stage==5 else [(i,stage) for i in seeds]
            for row in pool.imap_unordered(campaign if stage==5 else experiment,jobs):
                print(row,flush=True)
