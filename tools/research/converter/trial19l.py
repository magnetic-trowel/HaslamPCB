# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M19l search over power paths, private senses and broadband loops."""
from trial19k import (DRIVE,PROBES,BANKS,ROOT,load,copy_host,prepare,cpu,apply,serialize,front,
                       valid,measure,unpack,score,response,choose,impedance,Pool,resource)
from haslam.stage.redistribute import negotiate,spread,pours
import shapely as sh
import numpy as np
import sys,json


def antenna(b):
    f=next(f for f in b.footprints if f.ref=='U4')
    return [sh.box(f.x-9,f.y-1,f.x+9,f.y+5)]


def build(b,raw,seed,level,cache,prior=None,target=None):
    start=cpu()
    zones=antenna(b)
    hot=['SW1','SW2']
    final,center,vs,k,state=negotiate(b,DRIVE,PROBES,seed,aggressors=hot,
            sensitive=['FB','FBG'],price=42,tries=2,voids=zones,prior=prior,release=['FB','FBG',target])
    t=cpu()
    detail=score(b,center[0],vs,cache,routed=(center[0],final[1]))
    polygons,extra=spread(state,DRIVE,detail[4])
    if level>=3:
        from haslam.stage.redistribute import spreading_width
        approx=spreading_width(state,DRIVE,extra)
        detail=score(b,center[0],vs,cache,routed=(center[0],approx))
    q=cpu()
    model=response(b,detail,[],.75)
    zero=np.zeros((1,2))
    if level>=4:
        from spectrum19l import impedance as broadband
        modes=broadband(b,center[0],approx,vs,BANKS)
    else:
        modes=impedance(b,center[0],final[1],vs,BANKS)
    val=[float(sum(detail[2].values()).mean()),float(model.thermal(zero)[0]),
         float(.1*np.sqrt(model.noise(zero)[0])),float(sum(x['ac_w'] for x in modes))]
    if level>=4:
        val[0]*=.74  # median direct / graph ratio on development pass 3
        val.extend([max(m['pickup_uv'] for m in modes),max(abs(g) for m in modes for g in m['gate_nh'])])
    metrics=dict(routing=t-start,pours=q-t,field=cpu()-q,reused=state[0].hits,paths=len(state[0].paths))
    return dict(val=val,metrics=metrics,paths=state[0].paths,polygons=polygons,final=final,
                center=center,vs=vs,detail=detail,modes=modes,board=b,raw=raw,voids=zones)


def write(p,r):
    text=serialize(r['raw'],r['board'],r['final'],r['vs'],
                   voids=[list(g.exterior.coords)[:-1] for g in r['voids']])
    p.write_text(apply(text,dict(zones=r['polygons'],vias=[])))


def pilot(job):
    seed,level=job
    base=ROOT.parent/'m19k'/f'base{seed}'
    p=copy_host(base,ROOT/f'pilot{level}'/str(seed))
    b=load(base/'sun.kicad_pcb')
    raw=(base/'blank.pcb').read_text()
    key=int(np.random.default_rng(seed+[3167,5981,7321][seed%3]).integers(2**30))
    try:
        blank,poses=prepare(b,raw,key,5)
        p.write_text(blank)
        x=build(load(p),blank,key,level,{})
        if level>=5:
            from haslam.stage.redistribute import descend
            from haslam.stage.orient import place
            pos,target=descend(x['board'],poses,DRIVE,x['detail'])
            blank=place(raw,pos)
            p.write_text(blank)
            x=build(load(p),blank,key+1,level,{},x['paths'],target)
        elif level>=3:
            x=build(x['board'],blank,key+1,level,{},x['paths'])
        write(p,x)
        from trial19f import drc,filled
        from audit19j import extract
        check=drc(p)
        if any(check.values()):
            return seed,check
        v=extract(p,.6,filled(p))
        return seed,x['metrics'],x['val'],v['watts']
    except ValueError as e:
        return seed,str(e)[:95]



def select(values):
    ids=front(values)
    a=np.array(values)[ids]
    # Equal votes for loss, thermal and signal integrity. Avoid splitting
    # the noise vote into three just because we have three observables.
    rank=(a[:,None,:]>a[None,:,:]).sum(1)
    vote=np.c_[rank[:,[0,3]].mean(1),rank[:,1],rank[:,[2,4,5]].mean(1)]
    return ids[int(np.lexsort((a[:,0],vote.sum(1),vote.max(1)))[0])]


def campaign(job):
    from haslam.stage.orient import place
    from haslam.stage.redistribute import descend
    seed,budget=job
    base=ROOT/f'base{seed}'
    if not (base/'drc.json').exists() or not valid(base/'drc.json'):
        return seed,'no start'
    out=ROOT/'ranked'/str(seed)/'l'
    p=copy_host(base,out)
    raw=(base/'blank.pcb').read_text()
    b=load(base/'sun.kicad_pcb')
    tr,vs=unpack(b)
    cache={}
    initial=measure(b,tr,vs,cache)
    if not hasattr(campaign,'warm'):
        p.write_text(raw)
        try:
            build(load(p),raw,12,6,{})
        except (ValueError,ArithmeticError,StopIteration):
            pass
        campaign.warm=True
    rng=np.random.default_rng(seed+[3167,5981,7321][seed%3])
    moves=[]
    values=[]
    candidates=[]
    t0=cpu()
    while cpu()-t0<budget:
        t=cpu()
        i=len(moves)
        key=int(rng.integers(2**30))
        item=dict(key=key)
        prior=target=None
        try:
            if values and i%3!=2:
                parent=candidates[select(values)]
                poses,target=descend(parent['board'],parent['poses'],DRIVE,parent['detail'],i//3)
                blank=place(raw,poses)
                prior=parent['paths']
                item['target']=target
            else:
                blank,poses=prepare(b,raw,key,5 if i%2==0 else 1)
            p.write_text(blank)
            board=load(p)
            item['placement']=cpu()-t
            x=build(board,blank,key,6,cache,prior,target)
            item.update(x['metrics'])
            if cpu()-t0<=budget:
                x['poses']=poses
                candidates.append(x)
                values.append(x['val'])
                item['id']=len(values)
            else:
                item['late']=True
        except (ValueError,ArithmeticError,StopIteration) as e:
            item['failure']=str(e)[:90]
        item['cpu']=cpu()-t
        moves.append(item)
    elapsed=cpu()-t0
    if values:
        pick=select(values)+1
        r=candidates[pick-1]
        write(p,r)
        poses=r['poses']
    else:
        pick=0
        poses={}
        r=dict(polygons=[],modes=[])
        p.write_text(serialize(raw,b,initial[1][:2],vs))
    scores=[[*initial[0],None,None,None],*values]
    row=dict(seed=seed,budget=budget,elapsed=elapsed,pick=pick,values=scores,moves=moves,
             rotations={r:a for r,(x,y,a) in poses.items() if a},polygons=len(r['polygons']),modes=r['modes'],
             frontier=[i+1 for i in front(values)] if values else [0],rss=resource.getrusage(0).ru_maxrss)
    (out/'score.json').write_text(json.dumps(row))
    return seed,pick,len(values)


if __name__=='__main__':
    arg=sys.argv[1]
    with Pool(10 if arg=='run' else 5) as pool:
        if arg=='run':
            jobs=pool.imap_unordered(campaign,[(s,12) for s in range(53400,53634)])
        else:
            jobs=pool.imap_unordered(pilot,[(s,int(arg)) for s in [48120,48123,48135,48152,48178]])
        for row in jobs:
            print(row,flush=True)
