# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired control on fresh placements. Include failures in all timing totals."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from statistics import median
from evolve10 import inputs,build,route,render,place,inspect,write,recover


def trial(task):
    d,seed,extended = task
    p = build(d)
    pos = place(p,seed)
    result = dict(seed=seed,stage=d.stage,candidate=d.key)
    with TemporaryDirectory() as wd:
        file = Path(wd)/'check.kicad_pcb'
        for planned in ((True,) if extended else (seed%2==0,seed%2!=0)):
            start = perf_counter()
            row = {}
            try:
                if extended == "repair":
                    row["errors"] = []
                    routed = recover(p,pos,seed,.65,row["errors"])
                    if not routed:
                        raise ValueError("exhausted repairs")
                    tracks,vias = routed
                else:
                    tracks,vias = route(p,pos,seed,.65,planned=planned,reserve=extended)
                row.update(length=sum(abs(x-u)+abs(y-v) for x,y,u,v,*_ in tracks)/10,vias=len(vias))
                row['routing_s'] = perf_counter()-start
                file.write_text(render(p,pos,'standard',tracks,vias))
                inspect(file,p,'standard')
                row['ok'] = True
            except ValueError as exc:
                row.update(ok=False,reason=str(exc))
            row.setdefault('routing_s',perf_counter()-start)
            row['seconds'] = perf_counter()-start
            result['planned' if planned else 'plain'] = row
    return result


def compare(root,out,count=50,extended=False):
    options = inputs(root)
    jobs = [(ds[i%len(ds)],7000000+i,extended) for i in range(count) for ds in options.values()]
    with ProcessPoolExecutor(2) as pool:
        list(pool.map(trial,jobs[:2]))  # warm the compiled router
        rows = list(pool.map(trial,jobs))
    if extended:
        import json
        baseline = json.loads((out/'fanout.json').read_text())['rows']
        for a,b in zip(rows,baseline,strict=True):
            if (a['seed'],a['candidate'])!=(b['seed'],b['candidate']):
                raise ValueError('different control')
            a['plain'] = b['planned']
    summary = {}
    for stage in options:
        subset = [r for r in rows if r['stage']==stage]
        both = [r for r in subset if r['plain']['ok'] and r['planned']['ok']]
        summary[stage] = dict(total=len(subset),both=len(both))
        for k in ('plain','planned'):
            summary[stage][k] = dict(clean=sum(r[k]['ok'] for r in subset),
                route_s=sum(r[k]['routing_s'] for r in subset),
                total_s=sum(r[k]['seconds'] for r in subset),
                paired_vias=median(r[k]['vias'] for r in both) if both else None,
                paired_length=median(r[k]['length'] for r in both) if both else None)
    write(out/('repair.json' if extended=='repair' else 'extended.json' if extended else 'fanout.json'),dict(rows=rows,summary=summary))
    print(summary)


if __name__=='__main__':
    import sys
    compare(*map(Path,sys.argv[1:3]),extended='repair' if '--repair' in sys.argv else '--extended' in sys.argv)
