# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Uncertainty-aware scheduling. Mesh drift is empirical, never a certificate."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import sys
from kit13 import read,save,digest
from pipeline15b import diagnostics,require,file_hash
from broad15b import extract,field_options,simulate
from mesh15g import levels
from switch15 import metrics
from search15 import score,summarize


def objectives(m):
    return (*score(m),-m['efficiency'])


def optimistic(history):
    """Extrapolate one more observed step in each favorable direction."""
    if len(history)<2:
        return None
    a,b = history[-2:]
    if a['transition'] or b['transition'] or a['modes']!=b['modes']:
        return None
    x,y = (objectives(h['metrics']) for h in (a,b))
    return tuple(v-abs(u-v) for u,v in zip(x,y,strict=True))


def witness(bound,known):
    # Strict improvement everywhere covers any nonempty subset of objectives.
    if bound is not None:
        for name,point in known.items():
            if all(a<b for a,b in zip(point,bound,strict=True)):
                return name


def decision(history,known,*,exhausted=False,certify=False):
    better = witness(optimistic(history),known)
    if better and not certify:
        return 'defer',better
    if exhausted or (better and certify):
        return 'verify',None
    return 'refine',None


def verify(path,r,known):
    """Exact pruning only on nested case sets on the comparison mesh."""
    m = r['model']
    start = perf_counter()
    field = extract(path,m,True,repair_seams=r.get('repair_seams',False),**field_options(r))
    require(field['modes']==field['cycles'],'missing modes')
    rows = simulate(m,field,[1.25],True,retry_transition=True)
    better = witness(objectives(metrics(rows)),known)
    if better:
        return dict(action='dominated',by=better,partial=metrics(rows),seconds=perf_counter()-start)
    rows.extend(simulate(m,field,[1.],True,retry_transition=True))
    seconds = perf_counter()-start
    flags = diagnostics(m,rows,refinement=2)['flags']
    return dict(action='direct',metrics=metrics(rows),flags=flags,seconds=seconds)


def evaluate(job):
    out,n,known,replay,certify = job
    path = out/(n+'.kicad_pcb')
    r = read(out/(n+'.route'))
    require(file_hash(path)==r['sha'],'PCB changed')
    history = []
    reason = None
    m = r['model']
    t = perf_counter()
    if replay:
        log = read(out/(n+'.ac'))
        require(log['sha']==r['sha'],'stale adaptive study')
    try:
        if replay:
            # Reproduce the same stopping rule on frozen adaptive logs.
            # Never open the independent cold run.
            reason = log.get('error')
            for step in log.get('history',[]):
                history.append(step)
                if decision(history,known,certify=certify)[0]!='refine':
                    break
        else:
            stream = levels(path,m)
            try:
                for f,step in stream:
                    rows = simulate(m,f,[1.25,1.],retry_transition=True)
                    step.update(metrics=metrics(rows),elapsed=perf_counter()-t,
                                modes=[x['mode'] for x in rows],
                                transition=any(x.get('transition_unresolved') for x in rows))
                    history.append(step)
                    del f
                    if decision(history,known,certify=certify)[0]!='refine':
                        break
            finally:
                stream.close()
    except (ArithmeticError,MemoryError,ValueError) as exc:
        reason = str(exc)
    elapsed = (history[-1]['elapsed'] if history else log['seconds']) if replay else perf_counter()-t
    action,by = decision(history,known,exhausted=True,certify=certify)
    if action=='defer' and not reason:
        result = dict(action=action,by=by,seconds=0.)
    else:
        start = perf_counter()
        try:
            result = verify(path,r,known)
        except (ArithmeticError,MemoryError,ValueError) as exc:
            result = dict(action='unresolved',error=str(exc),seconds=perf_counter()-start)
    return dict(result,name=n,sha=r['sha'],levels=len(history),adaptive_s=elapsed,reason=reason)


def search(out,names,workers,*,replay=False,certify=False,batch_size=8):
    if batch_size<=0:
        raise ValueError('positive batch size required')
    known = {}
    t = perf_counter()
    results = {}
    with ProcessPoolExecutor(workers) as pool:
        for start in range(0,len(names),batch_size):
            chunk = names[start:start+batch_size]
            # Freeze witnesses for each batch. Only fully verified operating
            # designs can suppress further work, even in the unconstrained view.
            jobs = [(out,n,known.copy(),replay,certify) for n in chunk]
            for r in pool.map(evaluate,jobs):
                n = r['name']
                results[n] = r
                if r['action']=='direct' and not r['flags']:
                    known[n] = objectives(r['metrics'])
            save(out/'selection.json',dict(results=results,certify=certify,replay=replay,
                 elapsed=perf_counter()-t,workers=workers,batch_size=batch_size,order=digest(names)))
            print(len(results),len(known),flush=True)
    def front(operating):
        return summarize({n:dict(r,witness=None) for n,r in results.items()
                          if r['action']=='direct' and (not operating or not r['flags'])})
    save(out/'fronts.json',dict(all=front(False),operating=front(True),
        deferred=[n for n,r in results.items() if r['action']=='defer'],
        unresolved=[n for n,r in results.items() if r['action']=='unresolved'],
        scope='Direct comparison mesh, finite corner set. Deferred boards may change the front.'))
    return results


if __name__=='__main__':
    out = Path(sys.argv[1])
    search(out,read(out/'batch.json')['names'],int(sys.argv[2]),
           replay='--replay' in sys.argv,certify='--certify' in sys.argv)
