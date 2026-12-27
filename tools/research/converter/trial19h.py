# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Equal-cap cold routing. Both methods pay for their common incumbent."""
import json, sys, resource, traceback
from pathlib import Path
from multiprocessing import Pool
import numpy as np
from trial19f import cpu, load, filled, copy_host, drc, solve, currents
from trial19g import read,ground,Distribution,sources,proposals,apply,strip_blocks
from audit19g import clean
from fresh19g import generate
from repair19g import retry

SEEDS=(2027,3559,4903)


def folders(root):
    return [root/f'{i}-{SEEDS[i%3]}' for i in range(401,641)]


def prepare(item):
    root,i=item
    seed=SEEDS[i%3]
    r=generate((root,i,seed))
    if r[1]:
        retry(root/f'{i}-{seed}')
    return r


def measure(path):
    board=load(path)
    metal=filled(path)
    dc,samples=solve(board,metal)
    noise,ac,heat,_=ground(board,metal,adjoint=True)
    return board,metal,dc,noise,samples,ac,heat


def grow(base,out,h):
    start=cpu()
    path=copy_host(base,out)
    src=base/path.name
    b,fills,dc,noise,samples,ac,heat=measure(src)
    amps=currents(b)
    amps['VIN']=sum(max(0.,float(np.mean(v))) for v in sources(b)[0]['VIN'].values())
    protect={t.net for t in b.tracks if t.net.split('/')[-1].startswith(('FB','DIV','RESET','GATE'))}
    model=Distribution(b,samples,amps,heat,'GND',ac)
    estimate=cpu()-start
    spec=proposals(b,fills,amps.keys(),amps,limit=28,profile=model,protected=protect)
    spec['vias'].extend(model.bridges(b,fills,spec['vias']))
    path.write_text(apply(strip_blocks(src.read_text()),spec))
    growth=cpu()-start-estimate
    status=drc(path)
    check=cpu()-start-growth-estimate
    row=dict(initial=sum(dc.values()),before=noise,estimate=estimate,growth=growth,check=check,
             **status)
    from haslam.physics.copper_sheet import OpenCircuit
    if not any(status.values()):
        try:
            feedback=measure(path)
        except OpenCircuit as exc:
            row['field_rejection']=str(exc)
    if any(status.values()) or 'field_rejection' in row:
        row.update(dc=sum(dc.values()),noise=noise,loss=dc,stage=base.name)
        feedback=(b,fills,dc,noise,samples,ac,heat)
    else:
        row.update(dc=sum(feedback[2].values()),loss=feedback[2],noise=feedback[3],stage=out.name)
    row.update(cost=cpu()-start,rss=max(resource.getrusage(w).ru_maxrss for w in [0,-1]))
    return row,feedback


def cache_field(folder,feedback):
    b,_,dc,noise,samples,ac,heat=feedback
    from haslam.stage.corridors import Density
    from shapely import LineString
    fields=Density(b,samples,{})
    ripple=Density(b,{('GND',l):items for l,items in ac.items()},{})
    weights=[]
    for t in b.tracks:
        line=LineString([t.start,t.end])
        weights.append([fields(t,line)[0],ripple(t,line)[0]])
    (folder/'weights.json').write_text(json.dumps(dict(weights=weights,heat=heat)))


def baseline(folder):
    file=folder/'g.json'
    if file.exists():
        return
    info=read(folder/'base/route.json')
    base=folder/'base'
    cost=info['cpu']
    valid=clean(info)
    if info.get('failed'):
        base=folder/'rescue'
        recovery=read(base/'retry.json')
        cost+=recovery['cpu']
        valid=clean(recovery)
    if not valid:
        result=dict(cpu=cost,failed=True)
    else:
        start=cpu()
        result,feedback=grow(base,folder/'g',info)
        cache_field(folder,feedback)
        result['cpu']=cost+cpu()-start
    pending=file.with_suffix('.tmp')
    pending.write_text(json.dumps(result))
    pending.replace(file)
    return result


def task(args):
    folder,mode=args
    try:
        if mode=='g':
            r=baseline(folder)
        else:
            from evolve19h import evolve
            r=evolve(folder,rounds=int(sys.argv[6]) if len(sys.argv)>6 else 2)
        if r:
            return folder.name,round(r['cpu'],2),r.get('dc')
    except Exception:
        (folder/(mode+'.err')).write_text(traceback.format_exc())
        return folder.name,'ERROR'


if __name__=='__main__':
    root=Path(sys.argv[1])
    mode=sys.argv[2]
    jobs=[(f,mode) for f in folders(root) if int(sys.argv[4])<=int(f.name.split('-')[0])<int(sys.argv[5])]
    with Pool(int(sys.argv[3])) as pool:
        tasks=pool.imap_unordered(prepare,[(root,int(f.name.split('-')[0])) for f,_ in jobs]) if mode=='route' else pool.imap_unordered(task,jobs)
        for result in tasks:
            if result:
                print(result,flush=True)
