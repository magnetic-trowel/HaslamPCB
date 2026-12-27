# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Targeted line, mesh and loaded passive checks. Never qualify failed solves."""
import csv
import json
from pathlib import Path
from time import perf_counter
from concurrent.futures import ProcessPoolExecutor,as_completed
import numpy as np
from bench8c import run,TIERS,population,load_mesh,condition,digest
from bench83 import objectives
from update83 import direct
from geometry7 import load,PORTS
from shapely.geometry import Point,LineString
from shapely import union_all


def controls(source):
    ledger = Path(__file__).resolve().parents[3]/'docs/research/physics/buck-m7.csv'
    with ledger.open() as f:
        rows = list(csv.DictReader(f))
    if len(rows)!=23:
        raise ValueError('incomplete M7 control')
    for r in rows:
        path = source/(r['id']+'.kicad_pcb')
        if digest(path)!=r['sha256']:
            raise ValueError('M7 digest mismatch')
        b = load(path)
        area = 0
        for l in ('F.Cu','B.Cu'):
            shapes = [Point(v.x,v.y).buffer(v.size/2) for v in b.vias]
            if l=='F.Cu':
                shapes.extend(Point(p.x,p.y).buffer(.4,cap_style='square')
                              for f in b.footprints for p in f.pads)
            shapes.extend(LineString([t.start,t.end]).buffer(t.width/2) for t in b.tracks if t.layer==l)
            area += union_all(shapes).area-sum(Point(v.x,v.y).buffer(v.drill/2).area for v in b.vias)
        r.update(area=area,kind='control')
    return rows


def read(out,r,tier):
    item = json.loads((out/(r['id']+'.'+tier)).read_text())
    if (item['sha256']!=r['sha256'] or item['id']!=r['id'] or item['tier']!=tier
            or tuple(item['settings'])!=TIERS[tier]):
        raise ValueError('stale run')
    return item


def queued(item,margin=1.5):
    # Only gross violations can skip additional work. The independent
    # enumeration measures whether this empirical screen misses candidates.
    return item['status']=='failed' or max(item['ratios'].values())<=margin


def passive(path,span,grant=9<<30):
    start = perf_counter()
    try:
        mesh = condition(load_mesh(path,span))
        z = direct(mesh,PORTS,grant=grant)
        result = dict(values=objectives(z).tolist(),faces=len(mesh.xyz))
    except (ArithmeticError,ValueError,MemoryError,RuntimeError) as exc:
        result = dict(reason=type(exc).__name__+' '+str(exc)[:90])
    return dict(result,seconds=perf_counter()-start)


def target(source,out,key,sha):
    path = source/(key+'.kicad_pcb')
    run(source,out,key,sha,('screen','audit','check'))
    dest = out/(key+'.field')
    if dest.exists():
        if json.loads(dest.read_text())['sha256']!=sha:
            raise ValueError('changed passive source')
        return
    result = {k:passive(path,TIERS[k][0]) for k in ('screen','audit','check')}
    if digest(path)!=sha:
        raise ValueError('changed geometry')
    dest.write_text(json.dumps(dict(result,id=key,sha256=sha),allow_nan=False))


def plan(source,out):
    rows = population(source)
    # First list is entirely screen-driven. Audit-only rescues are tracked
    # separately, never credited to the inexpensive workflow.
    chosen = []
    for r in rows:
        a,b = [read(out,r,t) for t in ('screen','audit')]
        if queued(a) or queued(b,1.20) or r['id'] in ('v0125-0','v0144-0','v0144-1'):
            chosen.append(r)
    return chosen


def retry_serial(source,out,rows):
    """Retry dense workspace refusals one at a time on a larger host."""
    for r in rows:
        key = r['id']
        dest = out/(key+'.field')
        data = json.loads(dest.read_text())
        path = source/(key+'.kicad_pcb')
        if data['sha256']!=r['sha256'] or digest(path)!=r['sha256']:
            raise ValueError('changed geometry')
        for k in TIERS:
            old = data.get(k,{})
            if old.get('reason','').startswith('MemoryError dense workspace') and 'retry' not in old:
                fresh = passive(path,TIERS[k][0],11<<30)
                fresh.update(seconds=fresh['seconds']+old['seconds'],retry=old)
                if digest(path)!=r['sha256']:
                    raise ValueError('changed geometry')
                data[k] = fresh
                dest.write_text(json.dumps(data,allow_nan=False))
                print(key,k,fresh.get('reason','ok'),flush=True)


def batch(source,out,rows,workers=2):
    start = perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        jobs = {pool.submit(target,source,out,r['id'],r['sha256']):r['id'] for r in rows}
        for f in as_completed(jobs):
            f.result()
            print(jobs[f],round(perf_counter()-start),flush=True)


if __name__=='__main__':
    import sys
    source,out = map(Path,sys.argv[1:3])
    rows = controls(source) if '--control' in sys.argv else plan(source,out)
    if '--serial-retry' in sys.argv:
        retry_serial(source,out,rows)
    else:
        batch(source,out,rows)
