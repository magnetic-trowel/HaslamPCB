# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pareto evolution of compiled, reviewed converter applications."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
import sys
from kit13 import read,save
from validate13 import inspect_job
from catalog13 import require
from layout14 import compile_jobs,candidate
from pareto10 import diversify,prune
from verify12 import GUARD


def setup(folder,out,packet=None):
    report,data = inspect_job(folder,packet)
    require(report['status']=='research_ready','invalid or blocked packet')
    models = compile_jobs(data['request'],report['eligible'])
    out.mkdir(parents=True,exist_ok=False)
    save(out/'input.json',dict(report=report,packet=data))
    return models


def batch(pool,models,out,first,count,seed,generation=0,parents=None):
    keys = sorted(models)
    jobs = []
    for i in range(first,first+count):
        parent = parents[(i-first)%len(parents)] if parents and i%7 else None
        key = parent['card'] if parent else keys[i%len(keys)]
        t = None if i<len(keys) else seed+i*100
        jobs.append((out,models[key],key,i,generation,parent['name'] if parent else None,t))
    return list(pool.map(candidate,jobs))


# All objectives are minimized internally. Higher current margin is better.
AXES = ('loss_W','ripple_V','max_C','headroom_A')
VIEWS = dict(power=2,thermal=3,protection=4)


def vector(result):
    m = result['metrics']
    return tuple(-m[a] if a=='headroom_A' else m[a] for a in AXES)


def viable(results):
    return any(not v['reasons'] for v in results.values())


def survivor_pool(records,capacity):
    # Compensation alternatives share power, temperature and limit values.
    scores = {r['name']:vector(next(iter(r['fast']['results'].values()))) for r in records
              if viable(r['fast']['results'])}
    by_name = {r['name']:r for r in records}
    chosen = diversify(scores,{name:name for name in scores},min(capacity,len(scores))) if scores else []
    return [by_name[name] for name in chosen]


def population(records):
    # A second controller on the same copper is a distinct electrical application.
    seen = set()
    kept = []
    for r in records:
        if 'fast' not in r:
            continue
        identity = r['card'],r['stack'],r['copper']
        if identity not in seen:
            kept.append(r)
            seen.add(identity)
    return kept


def generations(out,pool,models,records,target,seed,seed_s):
    require(target>=len(models),'need a seed for every controller')
    start = perf_counter()
    gen = 0
    log = []
    while True:
        kept = population(records)
        count = len({r['copper'] for r in kept if viable(r['fast']['results'])})
        print(out.name,'generation',gen,'routed',len(kept),'viable unique',count,flush=True,file=sys.stderr)
        log.append(dict(generation=gen,attempts=len(records),routed=len(kept),unique=count))
        if count>=target or len(records)>=max(32,5*target):
            break
        gen += 1
        parents = survivor_pool(kept,min(14,max(2,target//8)))
        n = min(max(4,target//4),max(4,target-count))
        records.extend(batch(pool,models,out,len(records),n,seed,gen,parents))
    summary = dict(target=target,unique=count,attempts=len(records),generations=log,seed=seed,
                   seed_s=seed_s,evolve_s=perf_counter()-start,names=[r['name'] for r in kept])
    save(out/'search.json',summary)
    require(kept,'no solved boards, see failed candidate logs')
    return kept


def full_board(task):
    out,model,record = task
    from layout14 import evaluate
    from fresh12 import envelope
    name = record['name']
    path = out/(name+'.kicad_pcb')
    base = evaluate(model,record,path,0)
    rows = base['rows']+record['fast']['rows']
    q = model['choice']
    results = {q.key:envelope(rows,q)}
    save(out/(name+'.full'),dict(sha=record['sha'],rows=rows,results=results,seconds=base['seconds'],
                               span_mm=base.get('span_mm',1.5),recentered=base.get('recentered',False),
                               extra_workspace=base.get('large_workspace',False)))
    return name,results,base['seconds']


def initial_front(pool):
    # Always include the best measured seeds within each card family.
    initial = {n for n,r in pool.items() if r['edit']=='control'}
    for card in {r['card'] for r in pool.values()}:
        scores = {k:vector(next(iter(r['fast']['results'].values()))) for k,r in pool.items()
                  if r['card']==card and viable(r['fast']['results'])}
        initial.update(prune(scores))
    return initial


def witness(screen,verified):
    # Extrema over an incomplete scenario set can only get worse. Keep ties
    # and protect every projection, including efficiency-only selection.
    if not viable(screen):
        return 'invalid stressed condition'
    lower = vector(next(iter(screen.values())))
    for name,results in verified.items():
        if not viable(results):
            continue
        upper = vector(next(iter(results.values())))
        # M12 numerical guards trigger more solves only, never change ranks.
        if all(x+GUARD[axis]<y for x,y,axis in zip(upper,lower,AXES,strict=True)):
            return name
    return None


def fronts(verified):
    points = {k:vector(next(iter(vals.values()))) for k,vals in verified.items() if viable(vals)}
    return {view:sorted(prune({k:v[:d] for k,v in points.items()})) for view,d in VIEWS.items()}


def try_full_board(task):
    from shapely.errors import GEOSException
    try:
        return full_board(task)
    except (ValueError,ArithmeticError,MemoryError,GEOSException) as exc:
        return task[2]['name'],None,str(exc)


def verify(out,executor,models,records):
    start = perf_counter()
    pool = {r['name']:r for r in records}
    checked,witnesses = {},{}
    durations,unresolved = {},{}
    def complete(keys):
        tasks = [(out,models[pool[k]['card']],pool[k]) for k in sorted(keys)]
        for k,result,seconds in executor.map(try_full_board,tasks):
            if result is None:
                unresolved[k] = seconds
                continue
            checked[k] = result
            durations[k] = seconds
    complete(initial_front(pool))
    # When workloads differ, worst loss alone does not order efficiency.
    efficiency = {k:min(p['efficiency'] for _,p in read(out/(k+'.full'))['rows']) for k in checked}
    pending = []
    for k in sorted(pool.keys()-checked.keys()-unresolved.keys()):
        marker = witness(pool[k]['fast']['results'],checked)
        if marker in efficiency and efficiency[marker] <= min(
                p['efficiency'] for _,p in pool[k]['fast']['rows']):
            marker = None
        if marker:
            witnesses[k] = marker
        else:
            pending.append(k)
    complete(pending)
    front = fronts(checked)
    save(out/'selection.json',dict(fronts=front,witnesses=witnesses,complete_s=durations,
                                   unresolved=unresolved,wall_s=perf_counter()-start))
    require(front['thermal'],'no feasible complete board')
    return front


def publish(out,models,records,front):
    from layout14 import graph,file_hash
    from shutil import copyfile
    from catalog13 import reviewed
    import csv
    _,review = reviewed()
    selection = read(out/'selection.json')
    require(selection['fronts']==front,'selection changed')
    cards = {}
    for r in records:
        name = r['name']
        path = out/(name+'.full')
        if name not in selection['complete_s']:
            continue
        full = read(path)
        require(full['sha']==r['sha'],'different board')
        for key,result in full['results'].items():
            if result['reasons']:
                continue
            k = name+'/'+key
            cards[k] = dict(board=name,network=key,controller=r['card'],stack=r['stack'],
                            min_efficiency=min(p['efficiency'] for i,p in full['rows']),
                            **{axis:result['metrics'][axis] for axis in AXES})
    best = min(cards.values(),key=lambda x:(-x['min_efficiency'],x['loss_W'],x['ripple_V'],
                                            x['max_C'],-x['headroom_A'],x['board']))
    name = best['board']
    item = next(r for r in records if r['name']==name)
    model = models[item['card']]
    app = dict(model['app'],stack=item['stack'])
    source = out/(name+'.kicad_pcb')
    require(file_hash(source)==item['sha'],'changed selection')
    copyfile(source,out/'efficiency.kicad_pcb')
    save(out/'efficiency.json',dict(**best,parts=app['parts'],checks=model['checks'],
          graph=graph(app,model['nets'],model['revision']),sha=item['sha'],claims=review['policy'],
          rows=read(out/(name+'.full'))['rows'],release=False))
    with (out/'alternatives.csv').open('w',newline='',encoding='utf8') as f:
        writer = csv.DictWriter(f,fieldnames=[*best,*front])
        writer.writeheader()
        for entry in cards.values():
            writer.writerow(dict(entry,**{k:entry['board'] in v for k,v in front.items()}))
    run = read(out/'search.json')
    feasible = {c['board'] for c in cards.values()}
    summary = dict(recommendation=best,unresolved=selection.get('unresolved',{}),feasible_verified=len(feasible),fronts=front,geometries=run['unique'],target=run['target'],
                   attempts=run['attempts'],screened=len(records),verified=len(selection['complete_s']),
                   target_met=run['unique']>=run['target'],pruned=len(selection['witnesses']),seconds=run['seed_s']+run['evolve_s']+selection['wall_s'],
                   scope='Exploratory worst-case efficiency over sampled, routed applications. '
                         'Unbounded model uncertainty. No procurement or production approval.',release=False)
    save(out/'result.json',summary)
    return summary


def routing_options(widths,pours):
    from math import isfinite
    require(pours in ('auto','on','off'),'unsupported pour policy')
    if widths is not None:
        require(widths and all(isfinite(w) and .2<=w<48 for w in widths),'width outside routing grid')
    return dict(widths=widths,pours=pours)


def search(folder,out,packet=None,*,target=40,workers=3,seed=2148800,widths=None,pours='auto'):
    from kernel12d import warmup
    require(workers>0 and target>0 and seed>=0,'positive budget and workers, nonnegative seed required')
    start = perf_counter()
    routing = routing_options(widths,pours)
    models = setup(folder,out,packet)
    if pours=='off':
        require(all(m['choice'].integrated for m in models.values()),'discrete buck needs return corridor')
    save(out/'routing.json',routing)
    for m in models.values():
        m.update(routing)
    require(target>=len(models),'budget below controller count')
    warmup()
    with TemporaryDirectory(dir=out) as tmp,ProcessPoolExecutor(workers) as executor:
        for model in models.values():
            model['cache'] = Path(tmp)
        count = max(len(models),(target*2+4)//5)
        initial = batch(executor,models,out,0,count,seed)
        records = generations(out,executor,models,initial,target,seed,perf_counter()-start)
        front = verify(out,executor,models,records)
    return publish(out,models,records,front)
