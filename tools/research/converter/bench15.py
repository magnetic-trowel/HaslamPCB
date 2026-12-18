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


def bench(out,round_index=0):
    data = read(out/'input.json')
    options = synthesize(data['spec'],data.get('eligible'),data.get('extra_lines',()))
    chosen = {}
    for n in read(out/'result.json')['names']:
        r = read(out/(n+'.json'))
        chosen.setdefault(((r['pour'] or {}).get('net'),bool(r['witness'])),r)
    pairs = []
    for j,r in enumerate(chosen.values()):
        path = out/(r['name']+'.kicad_pcb')
        require(file_hash(path)==r['sha'] and r['model'] in options,'stale board')
        row = dict(name=r['name'],skipped=bool(r['witness']),pour=r['pour'])
        m = r['model']
        if j==0:
            for direct in (False,True):
                evaluate(m,extract(path,m,direct),[1.25],direct)
        results = []
        for direct in (bool((j+round_index)%2),not (j+round_index)%2):
            start = perf_counter()
            f = extract(path,m,direct)
            t = perf_counter()
            rows = evaluate(m,f,[1.25,1.] if direct or not r['witness'] else [1.25],direct)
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
    for j in range(3):
        for root in sys.argv[1:]:
            bench(Path(root),j)
