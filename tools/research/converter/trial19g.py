# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired fresh-routing replay. One common route charged in full to each arm."""
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path
import resource,sys,json,traceback
import numpy as np
from trial19f import copy_host,load,drc,solve,cpu,currents,filled,strip_blocks,apply
from field19d import Fields,FREQ,sources
from haslam.stage.corridors import Density
from haslam.stage.distribution import Distribution
from haslam.stage.spread import proposals


def ground(b,fills,pitch=.65,adjoint=False):
    drive,heat=sources(b)
    field=Fields(b,fills,pitch)
    ac=defaultdict(list)
    voltage=0j
    data={k:np.fft.rfft(v)[1]*np.sqrt(2)/len(v) for k,v in drive['GND'].items() if np.ndim(v)}
    for phase in [1,1j]:
        _,samples,v=field.solve('GND',{k:float((x/phase).real) for k,x in data.items()},FREQ)
        voltage+=phase*(v['U9.4']-v['J1.2'])
        for l,xy,w in samples:
            ac[l].append((xy,w))
    extra=cpu()
    if adjoint:
        # Reciprocity gives a magnitude bound on transfer sensitivity.
        # Excite the actual observation port. Mesh topology is invariant
        # under drive changes, so match triangle data directly.
        _,adj,_=field.solve('GND',{'U9.4':1.,'J1.2':-1.},FREQ)
        grouped=defaultdict(list)
        for l,xy,w in adj:
            grouped[l].append((xy,w))
        for l,items in ac.items():
            for i,(xy,w) in enumerate(items):
                ref,z=grouped[l][i%len(grouped[l])]
                if not np.array_equal(xy,ref):
                    raise ValueError('inconsistent reciprocal discretization')
                items[i]=(xy,w+np.sqrt(w*z))
    return abs(voltage),ac,heat,cpu()-extra


def read(file):
    return json.loads(file.read_text())


def run(folder):
    base=folder/'base'
    info=read(base/'route.json')
    if info.get('failed') or info['errors'] or info['opens'] or info['parity']:
        return
    source=base/(info['family']+'.kicad_pcb')
    start=cpu()
    b=load(source)
    fills=filled(source)
    dc,samples=solve(b,fills)
    noise,ac,heat,adj_cpu=ground(b,fills,adjoint=True)
    raw=strip_blocks(source.read_text())
    protect={t.net for t in b.tracks if t.net.split('/')[-1].startswith(('FB','DIV','RESET','GATE'))}
    shared=cpu()-start-adj_cpu
    results={}
    for arm in ('fg' if info['index']%2 else 'gf'):
        amps=currents(b)
        t=cpu()
        out=folder/arm
        path=copy_host(base,out)
        if arm=='f':
            model=Density(b,samples,amps)
        else:
            amps=dict(amps,VIN=sum(max(0.,float(np.mean(v))) for v in sources(b)[0]['VIN'].values()))
            model=Distribution(b,samples,amps,heat,'GND',ac)
        spec=proposals(b,fills,amps.keys(),amps,limit=28,profile=model,protected=protect)
        if arm=='g':
            spec['vias'].extend(model.bridges(b,fills,spec['vias']))
        path.write_text(apply(raw,spec))
        growth=cpu()-t
        status=drc(path)
        check=cpu()-t-growth
        row=dict(arm=arm,route=info['cpu'],shared=shared,design=growth,check=check,
                 zones=len(spec['zones']),taps=len(spec['vias']),initial=sum(dc.values()),
                 before=noise,**status)
        if not any(status.values()):
            new=load(path)
            metal=filled(path)
            loss,_=solve(new,metal)
            value,_,_,_=ground(new,metal)
            row.update(dc=sum(loss.values()),loss=loss,noise=value)
        row.update(adjoint=adj_cpu if arm=='g' else 0.,cpu=cpu()-t+info['cpu']+shared+(adj_cpu if arm=='g' else 0.),field=cpu()-t-growth-check,
                   peak=max(resource.getrusage(i).ru_maxrss for i in [0,-1]))
        results[arm]=row
    (folder/'pair.json').write_text(json.dumps(results))
    return [folder.name,*(tuple(round(d.get(k,0)*m,2) for k,m in [('dc',1000),('noise',1e6),('cpu',1)]) for d in [results['f'],results['g']])]


def evaluate(folder):
    if (folder/'pair.json').exists() and int(folder.name.split('-')[0])>=30:
        return
    try:
        return run(folder)
    except Exception:
        (folder/'exception.log').write_text(traceback.format_exc())
        return [folder.name,'exception']


if __name__=='__main__':
    root=Path(sys.argv[1])
    work=sorted(f.parent.parent for f in root.glob('*-*/base/route.json') if
                int(sys.argv[2])<=int(f.parent.parent.name.split('-')[0])<int(sys.argv[3]))
    with Pool(int(sys.argv[4])) as pool:
        for r in pool.imap_unordered(evaluate,work):
            if r:
                print(r,flush=True)
