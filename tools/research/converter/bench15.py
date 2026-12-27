# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Interleaved serial field and switching timing, stratified by pour and disposition."""
from pathlib import Path
import sys
from time import perf_counter
from kit13 import read,save
from board15 import extract,file_hash
from stage15 import synthesize
from catalog13 import require
from switch15 import evaluate,metrics


def bench(out,round_index=0,*,by_device=False):
    data = read(out/'input.json')
    options = synthesize(data['spec'],data.get('eligible'),data.get('extra_lines',()))
    if 'parts_sha' in data:
        from broad15b import field_options,extract as assemble,simulate as run
        options = [dict(m,package_model=True) for m in options]
    else:
        assemble,run = extract,evaluate
    chosen = {}
    for n in read(out/'result.json')['names']:
        r = read(out/(n+'.json'))
        group = r['model']['kind'] if by_device else (r['pour'] or {}).get('net')
        chosen.setdefault((group,bool(r['witness'])),r)
    pairs = []
    for j,r in enumerate(chosen.values()):
        path = out/(r['name']+'.kicad_pcb')
        require(file_hash(path)==r['sha'] and r['model'] in options,'stale board')
        row = dict(name=r['name'],skipped=bool(r['witness']),pour=r['pour'])
        m = r['model']
        options_field = dict(repair_seams=True) if r.get('repair_seams') else {}
        if 'spread_mm' in r:
            options_field.update(field_options(r))
        if j==0:
            for direct in (False,True):
                run(m,assemble(path,m,direct,**options_field),[1.25],direct)
        results = []
        for direct in (bool((j+round_index)%2),not (j+round_index)%2):
            start = perf_counter()
            density = not direct and 'distribution_bus' in r
            f = assemble(path,m,direct,**options_field,**({'density':True} if density else {}))
            t = perf_counter()
            rows = run(m,f,[1.25,1.] if direct or not r['witness'] else [1.25],direct)
            if density:
                from density15d import distribution
                distribution(f)
            end = perf_counter()
            row['direct' if direct else 'search'] = dict(total_s=end-start,switch_s=end-t,field_heat_s=t-start)
            results.append(metrics([x for x in rows if x['stress']==1.25]))
            del f
        row['errors'] = {k:abs(v-results[1][k]) for k,v in results[0].items()}
        pairs.append(row)
    totals = {k:sum(r[k]['total_s'] for r in pairs) for k in ['search','direct']}
    print(out.name,totals,flush=True)
    save(out/f'paired-{round_index}.json',dict(totals=totals,pairs=pairs))


if __name__=='__main__':
    by_device = '--devices' in sys.argv
    for j in range(2 if by_device else 3):
        for root in sys.argv[1:]:
            if root!='--devices':
                bench(Path(root),j,by_device=by_device)
