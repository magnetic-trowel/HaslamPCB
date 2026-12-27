# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired field and switching sweep of KiCad-refilled M8b.5 boards."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import json
import numpy as np
from bench84 import SPANS,GRANT,PORTS,load_mesh,direct,Anchor,objectives
from layout85 import family,save,digest,equivalent
from buck85 import simulate


def evaluate(root,seed):
    out = root/f'{seed}.json'
    if out.exists():
        rows = json.loads(out.read_text())
        for r in rows:
            if digest(root/(r['id']+'.kicad_pcb'))!=r['sha256']:
                raise ValueError('stale digest')
        return rows
    try:
        pair,info = family(seed)
        rows = []
        for j,(b,zone) in enumerate(pair):
            path = root/f'v{seed:04}-{j}.kicad_pcb'
            r = save(path,b,zone,info['branch'])
            rows.append(dict(r,seed=seed,index=j,**info))
    except ValueError as exc:
        return str(exc)[:70]
    if rows[1]['holes']!=rows[0]['holes']+int(info['kind']=='parallel'):
        return 'changed branch connectivity'
    if info['kind']=='pour' and rows[0]['added']-rows[1]['added']<.25:
        return 'insufficient pour change'
    if equivalent(*rows):
        # The candidate is physically unchanged. Reuse the baseline, retaining
        # both KiCad records. The study excludes this pair from timed samples.
        for label,span in zip(('base','fine'),SPANS):
            path = root/(rows[0]['id']+'.kicad_pcb')
            m = load_mesh(path,span)
            z = direct(m,PORTS,grant=GRANT)
            result = dict(cold=objectives(z).tolist(),buck=simulate(path,m,label=='fine'))
            for row in rows:
                row[label] = result
        out.write_text(json.dumps(rows,allow_nan=False))
        return rows
    for label,span in zip(('base','fine'),SPANS):
        for j,r in enumerate(rows):
            path = root/(r['id']+'.kicad_pcb')
            t = perf_counter()
            m = load_mesh(path,span)
            mesh_s = perf_counter()-t
            def fresh():
                t = perf_counter()
                z = direct(m,PORTS,grant=GRANT)
                return z,perf_counter()-t
            if (seed+j)%2:
                ref,cold = fresh()
            if j:
                z,stats = anchor.trial(m)
                del anchor
            else:
                t = perf_counter()
                anchor = Anchor(m,PORTS,grant=GRANT)
                z = anchor.ports
                stats = dict(seconds=perf_counter()-t)
            if not (seed+j)%2:
                ref,cold = fresh()
            np.testing.assert_allclose(z,ref,rtol=1e-7,atol=1e-10)
            buck = simulate(path,m,label=='fine')
            r[label] = dict(trial=objectives(z).tolist(),cold=objectives(ref).tolist(),
                            cold_s=cold,mesh_s=mesh_s,max_error=float(abs(z-ref).max()),
                            triangles=len(m.xyz),buck=buck,**stats)
    out.write_text(json.dumps(rows,allow_nan=False))
    return rows


def attempt(root,seed):
    try:
        return evaluate(root,seed)
    except (ValueError,MemoryError) as exc:
        if str(exc)!='open or nonmanifold conductor' and not str(exc).startswith(
                'dense workspace needs an estimated '):
            raise
        return type(exc).__name__+' '+str(exc)[:75]


def study(root,count=200,workers=3):
    root.mkdir(parents=True,exist_ok=True)
    seeds,placements,trees,failed = [],set(),set(),{}
    controls = []
    prior = root/'manifest.json'
    rejected = json.loads(prior.read_text())['failed'] if prior.exists() else {}
    with ProcessPoolExecutor(workers) as pool:
        start = perf_counter()
        for first in range(0,2000,36):
            jobs = {}
            for s in range(first,first+36):
                if str(s) in rejected:
                    jobs[s] = None
                else:
                    jobs[s] = pool.submit(attempt,root,s)
            for s,job in jobs.items():
                if job is None:
                    failed[s] = rejected[str(s)]
                    continue
                result = job.result()
                if isinstance(result,str):
                    failed[s] = result
                    print('skip',s,result,flush=True)
                    continue
                r = result[0]
                if equivalent(*result):
                    controls.append(s)
                    continue
                if r['placement'] in placements or r['tree'] in trees:
                    failed[s] = 'duplicate'
                    continue
                placements.add(r['placement'])
                trees.add(r['tree'])
                seeds.append(s)
                print(s,len(seeds),round(perf_counter()-start),flush=True)
                if len(seeds)==count:
                    for pending in jobs.values():
                        if pending is not None:
                            pending.cancel()
                    (root/'manifest.json').write_text(json.dumps(dict(
                        seeds=seeds,failed=failed,controls=controls)))
                    return
    raise RuntimeError('insufficient unique boards')


if __name__=='__main__':
    import sys
    study(Path(sys.argv[1]))
