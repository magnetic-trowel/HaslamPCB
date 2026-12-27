# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Holdout from the M15e uniform lattice plus memory scaling on both finalists."""
from pathlib import Path
import sys
from time import perf_counter
from board15 import require,file_hash
from kit13 import read,save
from broad15b import extract,coupled,simulate,field_options
from switch15 import metrics


def run(folder,out):
    for failure in sorted(folder.glob('b?????.failed')):
        if read(failure)['errors'][-1]!='nonpositive diffusion time':
            continue
        n = failure.stem
        r = read(failure.with_suffix('.route'))
        path = failure.with_suffix('.kicad_pcb')
        require(file_hash(path)==r['sha'],'changed holdout')
        dest = out/(n+'.uniform')
        if dest.exists():
            continue
        start = perf_counter()
        record = dict(name=n,sha=r['sha'],passed=False)
        try:
            f = extract(path,r['model'],repair_seams=True,**field_options(r))
            record.update(passed=True,energy=f['energy'],faces=f['faces'])
            rows = simulate(r['model'],f,[1.25,1.],retry_transition=True)
            record.update(metrics=metrics(rows),unresolved=any(x.get('transition_unresolved') for x in rows))
        except (ArithmeticError,ValueError,MemoryError) as exc:
            record.update(error=str(exc))
        save(dest,dict(**record,seconds=perf_counter()-start))
        print(n,record['passed'],flush=True)
    for n in sorted(set(read(folder/'result.json')['extrema'].values())):
        r = read(folder/(n+'.json'))
        path = folder/(n+'.kicad_pcb')
        require(r['sha']==file_hash(path),'changed finalist')
        hot = max(r['rows'],key=lambda x:x['max_C'])
        records = []
        for budget in [0,4,6,8]:
            options = dict(adaptive=True,span=3.5,grant=budget<<30) if budget else field_options(r)
            row = dict(budget=budget,uniform=not budget)
            try:
                f = extract(path,r['model'],True,repair_seams=True,**options)
                require(f['modes']==f['cycles'],'missing modes')
                x = coupled(r['model'],f,hot['vin'],hot['stress'],True)
                row.update(energy=f['energy'],faces=f['faces'],**metrics([x]))
                del f
            except (ArithmeticError,ValueError,MemoryError) as exc:
                row['error'] = str(exc)
            records.append(row)
            print(n,budget,row.get('max_C',row.get('error')),flush=True)
        save(out/(n+'.finalist'),records)


if __name__=='__main__':
    run(*map(Path,sys.argv[1:3]))
