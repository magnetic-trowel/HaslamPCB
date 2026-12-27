# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Full-loop placement scoring and free copper boundaries for the solar experiment."""
from trial19l import (DRIVE,PROBES,ROOT,negotiate,score,antenna,cpu,BANKS,response,prepare,
                      np,load,copy_host,write,Pool,sys)
from trial19k import front
from haslam.stage.boundary import evolve,Store


def pack(b,raw,key,stage):
    from haslam.stage.orient import orient,place
    from haslam.stage.powerpack import arrange
    loops=[([hi,lo,c],6.) for hi,lo,caps,*_ in BANKS for c in caps]
    loops.append((['U1','R6','R7'],6. if stage!=4 else 14.))
    if stage==4:
        loops.extend([(['U1',hi,lo],3.) for hi,lo,*_ in BANKS])
    poses=arrange(b,key,DRIVE,loops=loops)
    poses=orient(b,poses,DRIVE,loops,passes=2 if stage==4 else 1,diagonal=True)
    return place(raw,poses),poses


def solve(b,raw,seed,level,cache,prior=None,target=None,*,oblique=False):
    if 'disk' not in cache:
        cache['disk']=Store(ROOT/('cache-'+str(seed)+'.db'))
    disk=cache['disk']
    before={k:v[:] for k,v in disk.counts.items()}
    start=cpu()
    zones=antenna(b)
    final,center,vs,k,state=negotiate(b,DRIVE,PROBES,seed,aggressors=['SW1','SW2'],
            sensitive=['FB','FBG'],price=42,tries=2,oblique=oblique,voids=zones,prior=prior,release=['FB','FBG',target])
    t=cpu()
    detail=score(b,center[0],vs,cache,routed=(center[0],final[1]))
    polygons,width,area=evolve(state,DRIVE,detail[4],level,disk)
    detail=score(b,center[0],vs,cache,routed=(center[0],width))
    q=cpu()
    model=response(b,detail,[],.75)
    zero=np.zeros((1,2))
    if level>=3:
        from loops19m import estimate
        modes=estimate(b,center[0],width,vs,disk,zones)
    else:
        from spectrum19l import impedance
        modes=impedance(b,center[0],width,vs,BANKS)
    val=[float(sum(detail[2].values()).mean())*.74,float(model.thermal(zero)[0]),
         float(.1*np.sqrt(model.noise(zero)[0])),float(sum(x['ac_w'] for x in modes)),
         max(m['pickup_uv'] for m in modes),max(abs(g) for m in modes for g in m['gate_nh']),area]
    disk.flush()
    stats={k:[x-y for x,y in zip(v,before.get(k,[0,0]))] for k,v in disk.counts.items()}
    metrics=dict(straightened=state[0].straightened,routing=t-start,pours=q-t,field=cpu()-q,reused=state[0].hits,paths=len(state[0].paths),cache=stats)
    return dict(val=val,metrics=metrics,paths=state[0].paths,polygons=polygons,final=final,
                center=center,vs=vs,detail=detail,modes=modes,board=b,raw=raw,voids=zones)


def choose(values):
    a=np.asarray(values)
    # Plane charging estimate at the front reference separation.
    electric=a[:,0]+a[:,3]+a[:,6]*8.854e-12*4.1e-6/.000236*23**2*250000
    objective=np.c_[electric,a[:,1],a[:,4],a[:,5]]
    ids=front(objective)
    x=objective[ids]
    rank=(x[:,None,:]>x[None,:,:]).sum(1)
    return ids[int(np.lexsort((x[:,0],rank.sum(1),rank.max(1)))[0])]


def pilot(job):
    from trial19f import drc,filled
    from audit19j import extract
    from results19l import clear
    seed,level=job
    base=ROOT.parent/'m19k'/f'base{seed}'
    p=copy_host(base,ROOT/f'pilot{level}'/str(seed))
    b=load(base/'sun.kicad_pcb')
    raw=(base/'blank.pcb').read_text()
    key=int(np.random.default_rng(seed+[3167,5981,7321][seed%3]).integers(2**30))
    blank,poses=(pack if level>=4 else prepare)(b,raw,key,level if level>=4 else 5)
    p.write_text(blank)
    try:
        x=solve(load(p),blank,key,level,{})
    except (ValueError,StopIteration,ArithmeticError) as exc:
        return seed,str(exc)[:90]
    write(p,x)
    status=drc(p)
    if any(status.values()) or not clear(p):
        return seed,'rejected',status
    v=extract(p,.6,filled(p))
    return seed,round(v['watts'],4),np.round(x['val'],4).tolist(),x['metrics']


if __name__=='__main__':
    with Pool(5) as pool:
        for row in pool.imap_unordered(pilot,[(s,int(sys.argv[1])) for s in [48120,48123,48135,48152,48178]]):
            print(row,flush=True)
