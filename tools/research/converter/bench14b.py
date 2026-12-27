# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Serial, interleaved cost check on saved copper, excluding placement and KiCad."""
import argparse
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from audit14b import key,models_for
from catalog13 import require
from kit13 import read,save
from layout14 import evaluate
from kernel12d import warmup


def benchmark(out):
    warmup()
    models = models_for(out)
    sel = read(out/'selection.json')
    records = {n:read(out/(n+'.json')) for n in read(out/'search.json')['names']}
    # Fixed by disposition and edit, before looking at any timing.
    examples = {}
    for n,r in records.items():
        if r['edit']=='control' or r['parent']:
            examples.setdefault((r['edit'],n in sel['complete_s']),n)
    paired = {}
    errors = Counter()
    with TemporaryDirectory(dir=out) as folder:
        cache = Path(folder)
        def solve(n,index,reuse=False):
            r = records[n]
            return evaluate(models[r['card']],r,out/(n+'.kicad_pcb'),index,
                            cache if reuse else None,r['parent'] if reuse else None)
        for j,n in enumerate(examples.values()):
            r = records[n]
            parent = r['parent']
            if parent and not (cache/(parent+'.npz')).exists():
                # Populate just the parent as in the previous generation.
                p = records[parent]
                evaluate(models[p['card']],p,out/(parent+'.kicad_pcb'),1,cache)
            sample = dict(edit=r['edit'],completed=n in sel['complete_s'])
            truth = {key(s):s[1] for s in read(out/(n+'.cold'))['rows']}
            for accelerated in (bool(j%2),not j%2):
                t = perf_counter()
                rows = solve(n,1,accelerated)['rows']
                if not accelerated or sample['completed']:
                    rows += solve(n,0)['rows']
                sample['search_s' if accelerated else 'direct_s'] = perf_counter()-t
                for row in rows:
                    for axis in ('loss_W','ripple_V','max_C','headroom_A'):
                        errors[axis] = max(errors[axis],abs(row[1][axis]-truth[key(row)][axis]))
                    require(row[1]['reasons']==truth[key(row)]['reasons'],'inconsistent feasibility')
            paired[n] = sample
            print(n,sample,flush=True)
    result = dict(paired=paired,max_abs=errors)
    for k in ('search_s','direct_s'):
        result[k] = sum(p[k] for p in paired.values())
    save(out/'paired.json',result)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folders',type=Path,nargs='+')
    for path in parser.parse_args().folders:
        benchmark(path)
