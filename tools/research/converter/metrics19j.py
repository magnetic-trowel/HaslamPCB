# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Report bottleneck exposure using current-weighted lengths on the routed graph."""
import json,sys
from multiprocessing import Pool
import numpy as np
from field19i import DRIVE,network,unpack,response,score
from audit19j import R,load,extract,METHODS


def geometry(folder):
    p=folder/'sun.kicad_pcb'
    b=load(p)
    center=folder/'center.pcb'
    # The enlarged disks contain the complete original routes and endpoint
    # junctions. Use their new width on the original graph, and use the actual
    # shifted polygons for the independent sheet solve.
    template=load(center) if center.exists() else b
    lines,vs=unpack(template)
    widths=np.array([t.width for t in b.tracks])
    assert len(lines)==len(widths)
    if center.exists():
        # The regular KiCad importer sorts on position in work mode. Recover
        # the correspondence from the emitter's original parallel sequences.
        import re
        from collections import defaultdict
        index=defaultdict(list)
        def records(path):
            for line in path.read_text().splitlines():
                if line.startswith('(segment '):
                    x,y,u,v,w,layer,n=re.findall(r'\((?:start|end) ([-.0-9]+) ([-.0-9]+)\)',line)[0]+re.search(
                        r'\(end ([-.0-9]+) ([-.0-9]+)\) \(width ([-.0-9]+)\) \(layer "([^"]+)"\) \(net "([^"]+)"\)',line).groups()
                    yield n,layer,(float(x),float(y)),(float(u),float(v)),float(w)
        for old,new in zip(records(center),records(p),strict=True):
            assert old[:2]==new[:2]
            delta=max(np.linalg.norm(np.subtract(old[i],new[i])) for i in [2,3])
            if 2*delta>new[4]-old[4]+3e-6:
                raise ValueError('lost centerline coverage')
            index[old].append(new[4])
        widths=np.array([index[t.net,t.layer,t.start,t.end,t.width].pop() for t in template.tracks])
    return b,template,lines,widths,vs


def necks(folder):
    b,template,lines,widths,vs=geometry(folder)
    pins={f.ref+'.'+p.number:(round(p.x*8)/8,round(p.y*8)/8,bool(p.drill))
          for f in b.footprints for p in f.pads}
    total=np.zeros(5)
    for net,drive in DRIVE.items():
        ix=[i for i,t in enumerate(lines) if t[0]==net]
        tr=[lines[i] for i in ix]
        holes=[(v['x'],v['y'],v['drill']) for v in vs if v['net']==net]
        holes.extend((round(p.x*8)/8,round(p.y*8)/8,1.3) for f in b.footprints for p in f.pads if p.net==net and p.drill)
        w=widths[ix]
        _,amps,r=network(tr,w,holes,pins,drive)
        rms=np.sqrt((amps**2).mean(axis=1))
        length=np.array([np.linalg.norm(np.subtract(t[2],t[3])) for t in tr])
        load=rms**2*length
        total += [load.sum(),(load/w).sum(),load[w<=.25].sum(),
                  length[(w<=.25)&(rms>=1)].sum(),np.sum(r*rms**2*(w<=.25))]
    return dict(harmonic_mm=total[0]/total[1],fraction=total[2]/total[0],narrow_mm=total[3],watts=total[4])


def refine(folder):
    b,template,lines,widths,vs=geometry(folder)
    detail=score(template,lines,vs,{},as_built=True)
    model=response(template,detail,[],.125)
    out=extract(folder/'sun.kicad_pcb',.3)
    out['mutual']=.1*np.sqrt(model.noise(np.zeros((1,2)))[0])
    if (folder/'center.pcb').exists():
        out['center']=extract(folder/'center.pcb',.3)['watts']
    return out


def job(args):
    import traceback
    seed,fine=args
    for m in METHODS:
        folder=R/str(seed)/m
        out=folder/('fine.json' if fine else 'necks.json')
        if not (folder/'score.json').exists() or out.exists():
            continue
        try:
            out.write_text(json.dumps((refine if fine else necks)(folder)))
        except Exception:
            traceback.print_exc()
    return seed


if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        for seed in pool.imap_unordered(job,[(i,sys.argv[2]=='fine') for i in map(int,sys.argv[3:])]):
            print(seed,flush=True)
