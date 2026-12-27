# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Summarize the fixed-mesh comparison, numerical injection suite and pair evidence."""
from pathlib import Path
from statistics import median
import sys
import numpy as np
from board15 import require,file_hash
from energy15f import check_energy,EnergyError
from kit13 import read,save


def injections():
    """Known spectra with a hidden rank-one perturbation, plus diagonal scalings."""
    rng = np.random.default_rng(151506)
    counts = dict(positive=0,negative=0,singular=0)
    for size in (3,8,32,96):
        for _ in range(32):
            v = rng.choice([-1.,1.],size)/np.sqrt(size)
            scale = 2.**rng.integers(-6,7,size=size)
            for name,minimum in [('negative',-.2),('positive',.2),('singular',0.)]:
                a = (np.eye(size)-(1-minimum)*np.outer(v,v))*np.outer(scale,scale)
                # Every two-variable principal submatrix remains positive.
                diag = np.sqrt(np.diag(a))
                off = a/np.outer(diag,diag)
                np.fill_diagonal(off,0.)
                require(abs(off).max()<1,'visible pair violation')
                try:
                    check_energy(a)
                    ok = True
                except EnergyError:
                    ok = False
                require(ok==(name=='positive'),'incorrect energy classification')
                counts[name] += 1
    return counts


def summarize(folder,d,out):
    names = sorted(p.stem for p in folder.glob('b?????.adaptive'))
    require(len(names)==202,'wrong archive')
    records = [read(d/(n+'.json')) for n in names]
    for r in records:
        n = r['name']
        require(r['sha']==file_hash(folder/(n+'.kicad_pcb'))==read(folder/(n+'.adaptive'))['sha'],
                'stale replay')
    rejected = [r for r in records if r['failed']]
    accepted = [r for r in records if not r['failed']]
    pairs = {r['name']:read(d/(r['name']+'.strip')) for r in rejected}
    errors = {}
    for method in ('original','sampled','corrected','higher','analytic32'):
        delta = [abs(p[method]/p['reference']-1) for p in pairs.values()]
        errors[method] = dict(maximum=max(delta),median=median(delta))
    def counts(group):
        return dict(count=len(group),early=sum(bool(r['bad_edges']) for r in group),
                    pair=sum(bool(r['violations']) for r in group),
                    original_guard_rejected=sum(r['old_guard']!='pass' for r in group),
                    corrected_passed=sum(r['status']=='pass' for r in group),
                    operating_errors=[r['name'] for r in group if 'error' in r])
    uniform = [read(d/(p.stem+'.uniform')) for p in sorted(folder.glob('b?????.failed'))
               if read(p)['errors'][-1]=='nonpositive diffusion time']
    for r in uniform:
        require(r['sha']==file_hash(folder/(r['name']+'.kicad_pcb')),'stale uniform')
    winners = {n:read(d/(n+'.finalist')) for n in read(folder/'result.json')['extrema'].values()}
    timing = {k:median(r[k] for r in records) for k in
              ('probe_s','kernel_s','old_guard_s','correction_s','baseline_s')}
    result = dict(archive='7b21466f',release=False,negative=rejected and counts(rejected),
                  controls=counts(accepted),narrow_pass=sum(r['narrow']['status']=='pass' for r in rejected),
                  uniform=dict(attempts=len(uniform),field_pass=sum(r['passed'] for r in uniform),
                               errors=[r['name'] for r in uniform if 'error' in r]),
                  injections=injections(),relative_errors=errors,median_s=timing,finalists=winners)
    print({k:v for k,v in result.items() if k!='finalists'})
    out.mkdir(parents=True,exist_ok=True)
    save(out/'converter-m15f-audit.json',result)
    save(out/'converter-m15f-pairs.json',pairs)
    # One record per mesh. Keep local paths out of the published data.
    keys = ('name','sha','failed','bad_edges','edge_ratio','violations','max_ratio','integrated',
            'corrected_ratio','old_guard','status','faces','cycles','error','old_guard_s','correction_s')
    save(out/'converter-m15f-meshes.json',dict(
        adaptive=[{k:r[k] for k in keys if k in r} for r in records],
        uniform=[{k:r[k] for k in ('name','sha','passed','faces','error','unresolved') if k in r}
                 for r in uniform]))


if __name__=='__main__':
    summarize(*map(Path,sys.argv[1:4]))
