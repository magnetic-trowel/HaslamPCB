# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8b.4 free placement benchmark. Run from tools/research/buck."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import json
import numpy as np
from geometry7 import PORTS, inspect, digest
from layout84 import family, placement, signature
from layout83 import load_mesh
from release7 import reopen
from update83 import direct, Anchor
from bench83 import objectives

SPANS = (1.6, .95)
GRANT = 9<<30


def evaluate(root,seed):
    out = root/f'{seed}.json'
    if out.exists():
        return json.loads(out.read_text())
    try:
        boards,cuts,edit = family(seed)
    except ValueError as exc:
        return str(exc)
    rows = []
    for j,b in enumerate(boards):
        path = root/f'p{seed:04}-{j}.kicad_pcb'
        path.write_text(b.render())
        if inspect(path)!=len(b.vias):
            raise ValueError('via count changed')
        sha = digest(path)
        rows.append(dict(id=path.stem,seed=seed,index=j,sha256=sha,
                         drc=reopen(path,sha),sites=b.sites,widths=b.widths,
                         traces=b.traces,vias=b.vias,area=b.area(),edit=edit,
                         cuts=cuts,topology=signature(cuts),placement=placement(b.sites)))
    for label,span in zip(('base','fine'),SPANS):
        for j,row in enumerate(rows):
            t = perf_counter()
            m = load_mesh(root/(row['id']+'.kicad_pcb'),span)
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
            row[label] = dict(trial=objectives(z).tolist(),cold=objectives(ref).tolist(),
                              cold_s=cold,mesh_s=mesh_s,max_error=float(abs(z-ref).max()),
                              triangles=len(m.xyz),**stats)
    out.write_text(json.dumps(rows,allow_nan=False))
    return rows


def study(root,count=200,workers=3):
    root.mkdir(parents=True,exist_ok=True)
    seeds,placements,graphs,failed = [],set(),set(),{}
    with ProcessPoolExecutor(workers) as pool:
        start = perf_counter()
        for first in range(0,2000,40):
            jobs = {s:pool.submit(evaluate,root,s) for s in range(first,first+40)}
            for s,job in jobs.items():
                try:
                    result = job.result()
                except ValueError as exc:
                    if str(exc) not in ('expected a two-manifold foil','open or nonmanifold conductor'):
                        raise
                    result = str(exc)
                if isinstance(result,str):
                    failed[s] = result
                    continue
                r = result[0]
                if r['placement'] in placements or r['topology'] in graphs:
                    failed[s] = 'duplicate'
                    continue
                placements.add(r['placement'])
                graphs.add(r['topology'])
                seeds.append(s)
                print(s,len(seeds),round(perf_counter()-start),flush=True)
                if len(seeds)==count:
                    for pending in jobs.values():
                        pending.cancel()
                    (root/'manifest.json').write_text(json.dumps(dict(seeds=seeds,failed=failed)))
                    return
    raise RuntimeError('insufficient unique boards')


def serial(root):
    """Replay one family per consecutive block of 25 on an idle machine."""
    seeds = json.loads((root/'manifest.json').read_text())['seeds'][::25]
    records = []
    for s in seeds:
        pair = json.loads((root/f'{s}.json').read_text())
        paths = [root/(r['id']+'.kicad_pcb') for r in pair]
        if any(digest(p)!=r['sha256'] for p,r in zip(paths,pair)):
            raise ValueError('stale board')
        meshes = []
        for p in paths:
            t = perf_counter()
            meshes.append(load_mesh(p,SPANS[0]))
            prep = perf_counter()-t
        t = perf_counter()
        anchor = Anchor(meshes[0],PORTS,grant=GRANT)
        startup = perf_counter()-t
        samples = []
        for i in range(3):
            def fresh():
                t = perf_counter()
                z = direct(meshes[1],PORTS,grant=GRANT)
                return z,perf_counter()-t
            if (i+len(records))%2:
                ref,cold = fresh()
            z,stats = anchor.trial(meshes[1])
            if not (i+len(records))%2:
                ref,cold = fresh()
            np.testing.assert_allclose(z,ref,rtol=1e-7,atol=1e-10)
            samples.append((cold,stats['seconds']))
        records.append(dict(seed=s,samples=samples,prep=prep,startup=startup))
        del anchor
    (root/'serial.json').write_text(json.dumps(records))
    a,b = np.median([r['samples'] for r in records],axis=1).T
    print(np.median(a),np.median(b),a.sum()/b.sum(),sum(r['startup'] for r in records),
          sum(r['prep'] for r in records),a.sum(),b.sum())


if __name__=='__main__':
    import sys
    {'study':study,'serial':serial}[sys.argv[1]](Path(sys.argv[2]))
