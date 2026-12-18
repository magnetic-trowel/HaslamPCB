# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fresh routed holdout. Keep cold reference and online work in separate runs."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import sys
from kit13 import read,save,digest
from pipeline15b import setup,SPECS,tasks,route,diagnostics,require,parts,network,file_hash
from spread15e import trial
from broad15b import extract,field_options,simulate
from board15 import inspect,copper
from switch15 import metrics


def variants(out,pool,h,offset,n):
    parents = []
    roots = list(pool.map(route,tasks(out,h['options'],offset,n,0,h['seed'],h['routing'],{})))
    for r in roots:
        if r and 'distribution_bus' in r:
            save(out/(r['name']+'.json'),r)
            parents.append(r['name'])
    print('parents',len(parents),flush=True)
    jobs = [(out,p,offset+n+i,1,(2.,5.,11.,24.,48.)[i%5],{}) for i,p in enumerate(parents)]
    return roots+list(pool.map(trial,jobs))


def generate(out,pool):
    n = 164
    h = setup(out,SPECS['crossing'],n,915731)
    records = variants(out,pool,h,0,n)
    seen = {}
    for r in records:
        if r:
            seen.setdefault(r['copper'],r['name'])
    save(out/'batch.json',dict(names=list(seen.values()),attempts=len(records)))
    print('unique',len(seen),flush=True)


def peak_bytes():
    if sys.platform=='win32':
        import ctypes as c
        stats = (c.c_size_t*12)()
        process = c.windll.kernel32.GetCurrentProcess()
        if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(process),c.byref(stats),c.sizeof(stats)):
            raise OSError('working set unavailable')
        return stats[8//c.sizeof(c.c_size_t)]
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*(1 if sys.platform=='darwin' else 1024)


def cold(path,m,r):
    require(copper(path)==r['copper'] and inspect(path,parts(m),r['stack'])==r['warnings'],'geometry mismatch')
    h = read(path.parent/'input.json')
    require(h['parts_sha'][h['options'].index(m)]==digest(parts(m)) and network(m)==r['compensation'],'model mismatch')
    t = perf_counter()
    f = extract(path,m,True,repair_seams=True,**field_options(r))
    require(f['cycles']==f['modes'],'reduced reference')
    assembly = perf_counter()-t
    rows = simulate(dict(m,lines=m['lines'][::-1]),f,[1.,1.25],True,retry_transition=True)
    seconds = perf_counter()-t
    return dict(rows=rows,metrics=metrics(rows),faces=f['faces'],cycles=f['cycles'],seconds=seconds,
                assembly=assembly,flags=diagnostics(m,rows,refinement=2)['flags'],peak=peak_bytes())


def work(job):
    out,name,mode = job
    r = read(out/(name+'.route'))
    path = out/(name+'.kicad_pcb')
    dest = out/(name+'.'+mode)
    require(file_hash(path)==r['sha'],'changed PCB')
    if dest.exists():
        require(read(dest)['sha']==r['sha'],'changed run')
        return 'resume'
    require(mode in ('cold','ac','plain'),'unknown experiment')
    t = perf_counter()
    try:
        if mode=='cold':
            result = cold(path,r['model'],r)
        else:
            from mesh15g import screen
            result = screen(path,r['model'],r,cache=mode!='plain')
    except (ArithmeticError,MemoryError,ValueError) as exc:
        result = dict(error=str(exc),seconds=perf_counter()-t)
    save(dest,dict(result,sha=r['sha'],elapsed=perf_counter()-t))
    return result.get('error','ok')


def supplement(out,pool):
    # A contiguous block of additional fresh starts, independent of scores.
    from bench15g import budget
    batch = read(out/'batch.json')
    h = read(out/'input.json')
    offset = batch['attempts']
    require(not batch.get('supplement'),'already supplemented')
    batch['supplement'] = n = 16
    records = variants(out,pool,h,offset,n)
    budgets = read(out/'budgets.json')
    seen = {read(out/(k+'.route'))['copper'] for k in batch['names']}
    for r in records:
        if r and r['copper'] not in seen:
            seen.add(r['copper'])
            batch['names'].append(r['name'])
            budgets[r['name']] = budget(out/(r['name']+'.kicad_pcb'))
    batch['attempts'] += len(records)
    save(out/'budgets.json',budgets)
    save(out/'batch.json',batch)


if __name__=='__main__':
    from collections import Counter
    out,mode,workers = sys.argv[1:4]
    out = Path(out)
    with ProcessPoolExecutor(int(workers)) as pool:
        if mode=='generate':
            generate(out,pool)
        elif mode=='supplement':
            supplement(out,pool)
        else:
            counts = Counter()
            names = read(out/'batch.json')['names']
            for i,s in enumerate(pool.map(work,[(out,n,mode) for n in names]),1):
                counts[s] += 1
                if i%20==0 or i==len(names):
                    print(i,counts,flush=True)
