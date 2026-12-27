# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M19l paired study. Separate timed decisions, validation and export."""
import json
import sys
from multiprocessing import Pool
from pathlib import Path
import numpy as np
import shapely as sh
from results19k import rows,leaders,read,R,ROOT,refine,summarize
from audit19k import load,filled
from compare19k import compare
from trial19k import valid
from haslam.route.critical_recheck import pad_poly

HOSTS=range(53400,53634)


def clear(pcb):
    b=load(pcb)
    u=next(f for f in b.footprints if f.ref=='U4')
    area=sh.box(u.x-9,u.y-1,u.x+9,u.y+5).buffer(-.001)
    if any(area.intersects(pad_poly(f,p)) for f in b.footprints for p in f.pads):
        return False
    if any(sh.Point(v.x,v.y).distance(area)<=v.size/2 for v in b.vias):
        return False
    if any(sh.LineString([t.start,t.end]).distance(area)<=t.width/2 for t in b.tracks):
        return False
    return not any(g.intersects(area) for layers in filled(pcb).values() for gs in layers.values() for g in gs)


def check(i):
    from inspect19k import geometry
    geometry(i,'l')
    folder=R/str(i)/'l'
    older=R/str(i)/'k'
    if not (older/'clear.json').exists():
        (older/'clear.json').write_text(json.dumps(clear(older/'check/sun.kicad_pcb')))
    out=folder/'clear.json'
    if not out.exists():
        out.write_text(json.dumps(clear(folder/'check/sun.kicad_pcb')))
    return i,read(out)


def sample(pairs):
    ids={a['seed'] for a,b in pairs if (a['seed']-HOSTS.start)%13==0}
    for arm in range(2):
        eligible=[p[arm] for p in pairs if all(r['valid'] for r in p) and p[arm]['pick']]
        for axis in ('watts','peak','rise','mutual'):
            ids.update(r['seed'] for r in sorted(eligible,key=lambda r:r['verified'][axis])[:2])
    both=[b for a,b in pairs if a['valid'] and b['valid'] and b['pick'] and
          all(b['verified'][k]<a['verified'][k] for k in ('watts','rise','mutual'))]
    ids.update(r['seed'] for r in sorted(both,key=lambda r:r['verified']['watts'])[:3])
    return sorted(ids)


def get():
    return rows(HOSTS,'kl')


def verify(workers):
    p=get()
    with Pool(workers) as pool:
        for result in pool.imap_unordered(refine,[(i,m,True) for i in sample(p) for m in 'kl']):
            print(result,flush=True)
        for i,ok in pool.imap_unordered(check,[b['seed'] for a,b in p]):
            if not ok:
                print('blocked',i,flush=True)


def export(out):
    from report19k import release,contrast
    out.mkdir(parents=True,exist_ok=True)
    p=get()
    assert len(p)==sum(f.exists() and valid(f) for f in (ROOT/f'base{i}/drc.json' for i in HOSTS))
    for a,b in p:
        a['clear']=read(R/str(a['seed'])/'k/clear.json')
        b['clear']=read(R/str(b['seed'])/'l/clear.json')
        if b['seed'] in sample(p):
            assert all('fine' in r and 'spectrum' in r for r in (a,b))
    selected=leaders([(a,b) for a,b in p if b['clear'] and a['valid']])
    summary=summarize(p,'kl')
    summary['baseline_clear']=sum(a['clear'] for a,b in p)
    summary['antenna_clear']=sum(b['clear'] for a,b in p)
    summary['antenna_clear_valid']=sum(b['clear'] and b['valid'] for a,b in p)
    from compare19l import describe
    stats=describe(p)
    if stats['matched']['retained']!=[summary['all'][k] for k in ('screen','front')]:
        raise ValueError('paired Pareto cross-check failed')
    (out/'paired.json').write_text(json.dumps(stats,indent=2))
    data=dict(summary=summary,leaders={k:r['seed'] for k,r in selected.items()},rows=p)
    (out/'results.json').write_text(json.dumps(data,indent=1))
    coverage=dict(shortlist=compare(p),periodic=compare(p,True,HOSTS.start))
    for record in coverage.values():
        record['l_wins']=record.pop('k_wins')
    (out/'comparison.json').write_text(json.dumps(coverage,indent=1))
    print(data['leaders'],flush=True)
    with Pool(5) as pool:
        winners={r['seed']:r for r in selected.values()}
        pickup=dict(pool.map(release,[(r,out) for r in winners.values()]))
    for i in winners:
        if not clear(ROOT/f'solar-{i}/sun.kicad_pcb'):
            raise ValueError('released antenna blocked')
    (out/'pickup-refined.json').write_text(json.dumps(pickup))
    if 'paired' in selected:
        contrast(selected['paired']['seed'],out,'kl')


if __name__=='__main__':
    if sys.argv[1]=='verify':
        verify(int(sys.argv[2]))
    elif sys.argv[1]=='export':
        export(Path(sys.argv[2]))
    else:
        p=get()
        print(len(p),len(sample(p)))
        if len(p)>3:
            print(json.dumps(summarize(p,'kl')))
