# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Adaptive direct solves. A worse partial envelope cannot improve with more draws."""
from time import perf_counter
from catalog9b import Choice
from fresh12 import solve,write
from run12 import read
from design12 import AXES
from pareto10 import prune

# Rounded up from M12c's matched screen vs QR discrepancies. These trigger
# more work near numerical decisions, never relax an engineering requirement.
GUARD = dict(loss_W=6.96e-5,ripple_V=3.335e-6,max_C=.03913,
             headroom_A=.000237,phase_deg=.00136,gain_dB=.000323)


def near_limit(metrics,limits):
    return any(abs(metrics[k]-v)<=GUARD[k] for k,v in limits.items())


def verify(task):
    out,name = task
    data = read(out/(name+'.json'))
    path = out/(name+'.kicad_pcb')
    d = Choice(**data['choice'])
    job = path,data['sha'],data['stack'],d
    if data['fast'].get('resolved'):
        from solve12d import complete
        result = complete(job,data['fast'])
    else:
        result = solve(job,True)
    return name,result


def vector(r):
    return tuple(r['metrics'][a] for a in AXES)


def initial(pool):
    """Check the predicted front in each family, including flagged contenders."""
    groups = {}
    for name,data in pool.items():
        group = groups.setdefault(data['choice']['stage'],{})
        group[name] = vector(next(iter(data['fast']['results'].values())))
    return sorted(set().union(*(prune(group) for group in groups.values())))


def calibrate(pool,checked):
    # Do not treat the difference between *different* scenario envelopes as
    # discretization error. Compare only the same stressed operating points.
    errors = {k:GUARD[k] if any(v['fast'].get('resolved') for v in pool.values()) else 0. for k in AXES}
    for name,control in checked.items():
        ref = {(i,r['card'],r['vin']):r for i,r in control['rows']}
        for i,r in pool[name]['fast']['rows']:
            point = ref[i,r['card'],r['vin']]
            for a in AXES:
                errors[a] = max(errors[a],abs(point[a]-r[a]))
    return errors


def classify(pool,checked,errors):
    """Return a direct dominance witness or require another solve.

    All variants on a board share the three power and thermal coordinates.
    Require strict improvement on each axis to also protect power-only ties.
    """
    eligible = {}
    for name,data in checked.items():
        for r in data['results'].values():
            if not r['reasons']:
                eligible[name] = vector(r)
                break
    skipped,pending = {},[]
    for name,data in pool.items():
        if name in checked:
            continue
        rows = data['fast']['results'].values()
        bound = [min(r['metrics'][a] for r in rows)-errors[a] for a in AXES]
        for other,v in eligible.items():
            if (pool[other]['choice']['stage']==data['choice']['stage']
                    and all(x<y for x,y in zip(v,bound,strict=True))):
                skipped[name] = other
                break
        else:
            pending.append(name)
    return skipped,pending


def extra_checks(pool,checked,skipped,views):
    """Protect optional margin objectives too. A witness must cover each network."""
    from auditstress11 import reference
    from fresh12 import options
    reuse = any(v['fast'].get('resolved') for v in pool.values())
    errors = {axis:GUARD.get(axis,0.) if reuse else 0. for view in views for axis in view}
    for name,control in checked.items():
        for q in options(Choice(**pool[name]['choice'])):
            _,screen = reference(pool[name]['fast']['rows'],q)
            _,truth = reference(control['rows'],q)
            for marker,row in screen.items():
                for a in errors.keys() & row.keys():
                    if row[a] is not None and truth[marker][a] is not None:
                        errors[a] = max(errors[a],abs(row[a]-truth[marker][a]))
    def vector(m,axes):
        if any(m.get(k) is None for k in axes):
            return None
        return [m[k] if op=='min' else -m[k] for k,op in axes.items()]
    todo = set()
    for axes in views:
        witnesses = [(pool[n]['choice']['stage'],v) for n,r in checked.items()
                     for x in r['results'].values() if not x['reasons']
                     and (v:=vector(x['metrics'],axes)) is not None]
        for name in skipped:
            stage = pool[name]['choice']['stage']
            if stage=='integrated' and set(axes)&{'phase_deg','gain_dB'}:
                continue
            for row in pool[name]['fast']['results'].values():
                v = vector(row['metrics'],axes)
                if v is None or not any(s==stage and all(x<y-errors[a] for x,y,a in zip(w,v,axes))
                                        for s,w in witnesses):
                    todo.add(name)
                    break
    return sorted(todo)


def refine(pool,evaluate,*,views=()):
    checked = {}
    todo = initial(pool)
    rounds = []
    while todo:
        rounds.append(todo)
        actual = dict(evaluate(todo))
        if set(actual)!=set(todo):
            raise ValueError('incomplete verification')
        checked.update((k,actual[k]) for k in todo)
        errors = calibrate(pool,checked)
        skipped,todo = classify(pool,checked,errors)
        if views and not todo:
            todo = extra_checks(pool,checked,skipped,views)
    if not checked:
        raise ValueError('no layouts to check')
    return checked,dict(rounds=rounds,screen_error=errors,witnesses=skipped)


def selective(out,names,executor,*,verify_margins=False):
    from optimize11 import VIEWS
    start = perf_counter()
    pool = {n:read(out/(n+'.json')) for n in names if n}
    def evaluate(todo):
        from concurrent.futures import as_completed
        tasks = sorted(todo,key=lambda n:-pool[n]['fast']['faces'])
        for future in as_completed([executor.submit(verify,(out,n)) for n in tasks]):
            name,result = future.result()
            write(out/(name+'.json'),dict(pool[name],direct=result))
            yield name,result
    checked,report = refine(pool,evaluate,views=list(VIEWS.values()) if verify_margins else ())
    report['verify_margins'] = verify_margins
    report.update(seconds=perf_counter()-start,verified=list(checked),
                  direct_worker_s=sum(v['seconds'] for v in checked.values()))
    write(out/'selection.json',report)
    return report
