# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rebuild each solved M15c circuit under identical material and width budgets."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from collections import Counter
from statistics import median
from time import perf_counter
import sys
from board15 import file_hash,GEOSException,SubprocessError
from kit13 import read,save
from density15d import generate
from broad15b import extract,simulate
from catalog13 import require
from package15b import network,parts
from stage15 import ASSUMPTIONS
from kit13 import digest


def worst(rows):
    stress = [x for x in rows if x['stress']==1.25]
    return dict(peak_C=max(x['max_C'] for x in stress),
                U1_C=max(x['temperature_C']['U1'] for x in stress),
                copper_W=max(x['copper_W'] for x in stress),
                loss_W=max(x['loss_W'] for x in stress))


def pair(task):
    base,out,n = task
    b = read(base/(n+'.json'))
    cold = read(base/(n+'.cold'))
    m = b['model']
    config = read(base/'input.json')
    require(config['assumptions']==ASSUMPTIONS and
            config['parts_sha'][config['options'].index(m)]==digest(parts(m)) and
            b['compensation']==network(m) and cold['sha']==b['sha']==file_hash(base/(n+'.kicad_pcb')),
            'stale baseline')
    dest = out/(n+'.json')
    path = out/(n+'.kicad_pcb')
    if dest.exists():
        old = read(dest)
        require(old['source']==b['sha'] and ('sha' not in old or file_hash(path)==old['sha']),'stale pair')
        return
    start = perf_counter()
    record = dict(source=b['sha'],name=n,old=worst(cold['rows']),errors=[])
    for attempt in range(5):
        try:
            r = generate(path,m,b['seed']+attempt,None,b['stack'],b['width'],bool(b['pour']))
            break
        except (ValueError,ArithmeticError,GEOSException,SubprocessError) as exc:
            record['errors'].append(str(exc)[:120])
    else:
        save(dest,dict(**record,failed='routing'))
        return
    record.update(sha=r['sha'],route_s=perf_counter()-start,copper=r['copper'])
    try:
        field = extract(path,m,repair_seams=True)
        record.update(new=worst(simulate(m,field,[1.25])))
    except (ArithmeticError,ValueError,GEOSException,MemoryError,RuntimeError) as exc:
        record.update(failed=str(exc)[:120])
    save(dest,record)


def compare(base,out):
    rows = [read(out/(n+'.json')) for n in read(base/'result.json')['names']]
    ok = [x for x in rows if 'new' in x]
    stats = dict(total=len(rows),paired=len(ok),distinct=len({r['copper'] for r in ok}),
                 rejected=Counter(x['failed'] for x in rows if 'failed' in x))
    for key in ok[0]['old']:
        delta = [x['new'][key]-x['old'][key] for x in ok]
        stats[key] = dict(lower=sum(x<0 for x in delta),median_change=median(delta),
                          **{k:median(x[k][key] for x in ok) for k in ['old','new']})
    return stats


if __name__=='__main__':
    base,out = map(Path,sys.argv[1:3])
    out.mkdir(exist_ok=True,parents=True)
    with ProcessPoolExecutor(int(sys.argv[3])) as executor:
        jobs = [(base,out,n) for n in read(base/'result.json')['names']]
        for i,_ in enumerate(executor.map(pair,jobs),1):
            if i%10==0:
                print('matched attempts',i,flush=True)
    print(compare(base,out))
