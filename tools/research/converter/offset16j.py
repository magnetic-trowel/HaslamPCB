# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Fixed-placement ablation after ordinary symmetric width allocation."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
import sys
import numpy as np
from evolve16d import tracks_of,obstacles,allocate
from board15 import Return,emit,load,nets_for
from joint16 import read,save,parts,simulate,diagnostics,metrics
from recover16e import checked
from noise16i import field
from interference16j import score,pickup
from shift16j import open_side


def test_pair(job):
    d,k,out = job
    a = read(d/(k+'.json'))
    m = a['model']
    r = read(d/(a['layout']+'.route'))
    p = parts(m)
    board = load(d/(a['layout']+'.kicad_pcb'))
    ts = tracks_of(board)
    vs = [(v.x,v.y,v.net) for v in board.vias]
    bus = Return(**r['distribution_bus']) if r['pour'] else None
    spread = replace(bus,outline=r['thermal_outline']) if r.get('thermal_outline') else None
    angles = r.get('angles',{})
    obs = obstacles(p,r['pos'],angles,vs,bus)
    demand = a['intent']
    base = allocate(ts,obs,vs,demand['loads'],demand['heat'],2.4,.25,())
    work = Counter()
    changed = open_side(base,obs,2.4,demand['loads'],(),work,dict(zip(base,demand['section_A'],strict=True)))
    data = dict(rail=d.name,key=k,work=dict(work))
    if base==changed:
        return dict(data,status='unchanged')
    codes = {net:i for i,net in enumerate(sorted(nets_for(p)),1)}
    def grid(x):
        return round((x-11)*10,5)
    try:
        for arm,tracks in [('base',base),('offset',changed)]:
            path = out/(d.name+'-'+k+'-'+arm+'.kicad_pcb')
            lines = [(*map(grid,(*t.a,*t.b)),t.layer,codes[t.net],t.width) for t in tracks]
            drills = [(grid(x),grid(y),codes[n]) for x,y,n in vs]
            emit(path,p,r['pos'],r['stack'],(lines,drills),None,bus=bus,spread=spread,angles=angles)
            f = checked(path,m,density=True)
            rows = simulate(m,f,[1.,1.25],True,retry_transition=True)
            extra,_ = score(m,rows,field(path,.10,adaptive=True),pickup(path,f),256)
            data[arm] = dict(metrics(rows),**extra,flags=diagnostics(m,rows,refinement=2)['flags'],
                             copper_W=max(x['copper_W'] for x in rows))
            del f
    except (ValueError,ArithmeticError,MemoryError) as exc:
        return dict(data,status='unresolved',reason=str(exc))
    return dict(data,status='paired')


def experiment(root,workers):
    out = root/'offsets'
    out.mkdir(exist_ok=True)
    jobs = []
    for rail in ('boost','crossing'):
        d = root/('i-'+rail)
        result = read(d/'joint.json')
        records = result['records']
        choices = {}
        for k in sorted(result['ranked'],key=lambda k:records[k]['metrics']['loss_W']):
            choices.setdefault(records[k]['layout'],k)
        keys = list(choices.values())
        for j in np.linspace(0,len(keys)-1,6,dtype=int):
            jobs.append((d,keys[j],out))
    with ProcessPoolExecutor(workers) as pool:
        rows = list(pool.map(test_pair,jobs))
    save(root/'offsets.json',rows)
    print(Counter(x['status'] for x in rows))


if __name__=='__main__':
    experiment(Path(sys.argv[1]),int(sys.argv[2]))
