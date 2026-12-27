# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Evolution with package-bound electrical, control and electrothermal models."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from random import Random
from time import perf_counter
from subprocess import SubprocessError
from shapely.errors import GEOSException
from kit13 import read,save,digest
from stage15 import synthesize,WIDTHS,ASSUMPTIONS,SPECS
from package15b import parts,network,drives,MAX_TJ,filter_limits
from board15 import route_board,file_hash
from search15 import summarize,score,witness,diversify,routing_options,VIEWS
from catalog13 import require
import sys


def route(task):
    out,model,i,gen,seed,parent,routing = task
    if 'extension' in routing:
        from spread15e import trial
        return trial((out,parent['name'],i,gen,routing['extension'],{}),adaptive=routing['incremental']=='adaptive')
    rng = Random(seed)
    name = f'b{i:05}'
    width = rng.choice(routing['widths'] or WIDTHS)
    stack = parent['stack'] if parent and rng.random()<.8 else rng.choice(['thin','standard','heavy'])
    pour = None
    if routing['pours']=='on' or (routing['pours']=='auto' and rng.random()<.55):
        pour = dict(net=rng.choice(['VIN','OUT','GND']),radius=rng.choice([5,7,9,11]))
    driven = routing.get('incremental') in ('density','spread','adaptive') and model['kind']=='four'
    if driven and pour:
        pour = dict(net='GND',style='return')
    if driven and parent and parent.get('density'):
        from density15d import weights
        # Favor wide copper under crowding while retaining width exploration.
        options = routing['widths'] or WIDTHS
        load = weights(model,parts(model),parent)
        if rng.random()<max(load.values())/sum(load.values()):
            width = max(options)
    start = perf_counter()
    errors = []
    fallback = driven and routing['incremental'] in ('spread','adaptive')
    for trial in range(12 if fallback else 5):
        try:
            path = out/(name+'.kicad_pcb')
            if driven:
                from density15d import generate
                geometry = generate(path,model,seed+trial,parent if trial<5 else None,stack,width,pour,
                                    compact=trial>=5)
            else:
                mode = routing.get('incremental',False)
                geometry = route_board(path,model,seed+trial,parent,stack,width,pour,
                                       modern='portfolio' if mode in ('density','spread','adaptive') else mode)
            r = dict(name=name,seed=seed+trial,parent=parent and parent['name'],generation=gen,
                     width=width,stack=stack,pour=pour,model=model,compensation=network(model),
                     repair_seams=routing.get('incremental') in ('portfolio','density','spread','adaptive'),
                     route_s=perf_counter()-start,failures=errors,**geometry)
            save(out/(name+'.route'),r)
            return r
        except (ValueError,ArithmeticError,SubprocessError,GEOSException) as exc:
            errors.append('KiCad DRC execution failed' if isinstance(exc,SubprocessError) else str(exc)[:120])
    save(out/(name+'.failed'),dict(errors=errors,seconds=perf_counter()-start))
    return None


def tasks(out,options,offset,n,gen,seed,routing,pool):
    scores = {k:score(v['screen']) for k,v in pool.items()}
    parents = diversify(scores,{k:k for k in scores},min(14,len(pool))) if pool else []
    from spread15e import mutations
    variants = mutations(pool,parents) if routing.get('incremental') in ('spread','adaptive') and routing['pours']!='off' else iter(())
    for i in range(offset,offset+n):
        if gen and i%2:
            choice = next(variants,None)
            if choice:
                key,extension = choice
                parent = pool[key]
                yield out,parent['model'],i,gen,seed+i*101,parent,dict(routing,extension=extension)
                continue
        parent = pool[parents[(i-offset)%len(parents)]] if parents and i%6 else None
        model = options[i%len(options)]
        if parent and (i%4 or parent['model']['kind']!=model['kind']):
            model = parent['model']
        yield out,model,i,gen,seed+i*101,parent,routing


def setup(out,spec,target,seed,eligible=None,extra_lines=(),widths=None,pours='auto',packet=None,*,negative_controls=False,incremental="spread"):
    routing = routing_options(widths,pours)
    routing["incremental"] = incremental
    options = [dict(m,package_model=True) for m in synthesize(spec,eligible,extra_lines)]
    if not negative_controls:
        options = [m for m in options if not filter_limits(m)]
    require(options,'no supported package circuit')
    require(target>0 and seed>=0,'invalid budget')
    Random(seed).shuffle(options)
    out.mkdir(parents=True,exist_ok=False)
    header = dict(options=options,spec=spec,target=target,seed=seed,eligible=eligible,extra_lines=extra_lines,
                  negative_controls=negative_controls,routing=routing,assumptions=ASSUMPTIONS,parts_sha=[digest(parts(m)) for m in options])
    save(out/'input.json',header)
    if packet:
        save(out/'packet.json',packet)
    return header


def seed_batch(out,h,executor):
    n = max(4,int(.45*h['target']))
    start = perf_counter()
    rows = list(executor.map(route,tasks(out,h['options'],0,n,0,h['seed'],h['routing'],{})))
    save(out/'initial.json',dict(seconds=perf_counter()-start,attempts=n,names=[r['name'] for r in rows if r]))
    print(out.name,'seeded',sum(bool(r) for r in rows),file=sys.stderr,flush=True)


def solve(task):
    from broad15b import field_options,extract,simulate
    from energy15f import EnergyError
    from switch15 import metrics
    out,n,known = task
    r = read(out/(n+'.route'))
    path = out/(n+'.kicad_pcb')
    require(file_hash(path)==r['sha'],'stale geometry')
    t = perf_counter()
    try:
        m = r['model']
        def assemble():
            return extract(path,m,repair_seams=r.get('repair_seams',False),
                           density='distribution_bus' in r,**field_options(r))
        try:
            f = assemble()
        except EnergyError as exc:
            if not r.get('adaptive'):
                raise
            # Change the initial lattice, keeping the geometry and RAM budget.
            # Never clip an unphysical eigenvalue or hide a failed retry.
            start_pitch = r['span_mm']
            r['span_mm'] = start_pitch*2**.5
            r['failures'].append(str(exc))
            try:
                f = assemble()
            except EnergyError as second:
                r['failures'].append(str(second))
                r.update(span_mm=start_pitch,resolved_mm=1.5)
                f = assemble()
        rows = simulate(m,f,[1.25])
        first = metrics(rows)
        w = witness(first,known)
        if w is None:
            rows.extend(simulate(m,f,[1.]))
        if f.get('hot'):
            from density15d import distribution
            r['density'] = distribution(f)
        r['energy'] = f['energy']
        if f['mesh_history']:
            r['mesh_history'] = f['mesh_history']
        r.update(screen=first,metrics=metrics(rows),rows=rows,witness=w,
                 R=f['R'].tolist(),L=f['L'].tolist(),solve_s=perf_counter()-t,
                 **{k:f[k] for k in ('field_s','thermal_s','modes','faces','cycles')})
        save(out/(n+'.json'),r)
        return {k:v for k,v in r.items() if k not in ('rows','R','L')}
    except (ValueError,ArithmeticError,RuntimeError,MemoryError,GEOSException) as exc:
        save(out/(n+'.failed'),dict(errors=[str(exc)[:140]],seconds=perf_counter()-t+r['route_s']))
        return None


def evolve(out,h,executor):
    initial = read(out/'initial.json')
    start = perf_counter()
    pool,history,seen = {},[],set()
    target = h['target']
    count = initial['attempts']
    names = initial['names']
    gen = 0
    while True:
        known = {k:pool[k]['metrics'] for k in summarize(pool)['protection']} if pool else {}
        for r in executor.map(solve,[(out,n,known) for n in names]):
            if r and r['copper'] not in seen:
                pool[r['name']] = r
                seen.add(r['copper'])
        history.append(dict(generation=gen,unique=len(pool),attempts=count))
        print(out.name,history[-1],flush=True,file=sys.stderr)
        save(out/'progress.json',dict(names=list(pool),history=history))
        if len(pool)>=target or count>=5*target+12:
            break
        gen += 1
        n = max(4,min(target//3,int((target-len(pool))*1.25)))
        jobs = tasks(out,h['options'],count,n,gen,h['seed'],h['routing'],pool)
        names = [r['name'] for r in executor.map(route,jobs) if r]
        count += n
    require(pool,'no solved package layouts')
    fronts = summarize(pool)
    best = max((r for r in pool.values() if not r['witness']),key=lambda r:r['metrics']['efficiency'])
    result = dict(fronts=fronts,winner=best['name'],metrics=best['metrics'],spec=h['spec'],
                  names=list(pool),attempts=count,history=history,seconds=initial['seconds']+perf_counter()-start,
                  target_met=len(pool)>=target,pruned=sum(bool(r['witness']) for r in pool.values()),
                  scope='Manufacturer controller lands, provisional support BOM, averaged control, research use only.',
                  release=False)
    save(out/'result.json',result)
    return result


def diagnostics(m,rows,trace=False,refinement=1):
    from control15b import loop,startup
    cases = [dict(vin=r['vin'],stress=r['stress'],current_A=r.get('current_A',m['io']),loop=loop(m,r),
                  startup=startup(m,r,refinement,trace)) for r in rows]
    notes = filter_limits(m)
    if any(x.get('transition_unresolved') for x in rows):
        notes.append('unresolved switching mode at thermal equilibrium')
    tj = MAX_TJ[m['kind']]
    peak = max(r['temperature_C']['U1'] for r in rows)
    if peak>tj:
        notes.append('estimated controller temperature exceeds operating range')
    if not all(c['loop']['positive_margin'] for c in cases):
        notes.append('unresolved or nonpositive loop margin')
    if any(c['startup']['rise90_s'] is None for c in cases):
        notes.append('startup did not reach 90 percent')
    return dict(cases=cases,flags=notes,controller_C=peak,operating_limit_C=tj,
                min_phase_deg=min((x for c in cases for x in c['loop']['phase_deg']),default=None),
                start_peak_A=max(c['startup']['peak_A'] for c in cases),
                start_peak_V=max(c['startup']['peak_V'] for c in cases),
                start_end_error_V=max(abs(c['startup']['final_V']-m['vo']) for c in cases))


def publish(out):
    from shutil import copyfile
    from route15c import path_mohm
    import csv
    t = perf_counter()
    result = read(out/'result.json')
    alternatives = []
    from broad15b import field_options,extract,simulate
    from switch15 import metrics
    # A raw-objective pruning witness may itself violate application limits.
    # Re-certify every skip with a complete, in-domain witness or finish it.
    eligible,skipped,recovered,unresolved = {},{},[],{}
    records = [read(out/(n+'.json')) for n in result['names']]
    for r in sorted(records,key=lambda x:bool(x['witness'])):
        n = r['name']
        require(file_hash(out/(n+'.kicad_pcb'))==r['sha'],'stale board')
        m = r['model']
        if r['witness']:
            w = witness(r['screen'],{k:v['metrics'] for k,v in eligible.items()})
            if w:
                skipped[n] = w
                continue
            try:
                field = extract(out/(n+'.kicad_pcb'),m,repair_seams=r.get('repair_seams',False),**field_options(r))
                r['rows'].extend(simulate(m,field,[1.],retry_transition=True))
                del field
                r.update(metrics=metrics(r['rows']),witness=None)
                save(out/(n+'.completed'),r)
                recovered.append(n)
                d = diagnostics(m,r['rows'])
            except (ValueError,ArithmeticError,MemoryError,GEOSException) as exc:
                unresolved[n] = str(exc)
                save(out/(n+'.control'),dict(flags=['unresolved'],error=str(exc)))
                continue
        else:
            try:
                d = diagnostics(m,r['rows'])
            except (ValueError,ArithmeticError,MemoryError,GEOSException) as exc:
                unresolved[n] = str(exc)
                save(out/(n+'.control'),dict(flags=['unresolved'],error=str(exc)))
                continue
        if not d['flags']:
            eligible[n] = r
        save(out/(n+'.control'),d)
        alternatives.append(dict(board=n,controller=parts(m)['U1']['value'],stack=r['stack'],
            width=r['width'],path_mohm=path_mohm(m,r['R']),**r['metrics'],**{v:n in f for v,f in result['fronts'].items()},
            **{k:v for k,v in d.items() if k not in ('cases','flags')},flags=' | '.join(d['flags'])))
    result.update(operating_fronts=summarize(eligible) if eligible else {v:[] for v in VIEWS},
                  unresolved_publish=unresolved,operating_witness=skipped,recovered=recovered)
    for x in alternatives:
        x.update({'operating_'+v:x['board'] in f for v,f in result['operating_fronts'].items()})
    with (out/'alternatives.csv').open('w',newline='') as stream:
        writer = csv.DictWriter(stream,fieldnames=list(alternatives[0]) if alternatives else ['board'])
        writer.writeheader()
        writer.writerows(alternatives)
    from winners15d import extrema
    leaders = extrema({n:v['metrics'] for n,v in eligible.items()}) if eligible else {}
    result['extrema'] = leaders
    result['recommendation'] = next((x for x in alternatives if x['board']==leaders.get('efficiency')),None)
    for role,n in leaders.items():
        record = eligible[n]
        model = record['model']
        copyfile(out/(n+'.kicad_pcb'),out/(role+'.kicad_pcb'))
        save(out/(role+'.json'),dict(**record,parts=parts(model),ports=drives(model['kind']),
             control=diagnostics(model,record['rows'],True),release=False))
    result['mesh_policy'] = read(out/'input.json')['routing']['incremental']
    result['exploratory_mesh'] = result['mesh_policy']=='adaptive'
    result['control_and_export_s'] = perf_counter()-t
    result['scope'] = ('Raw fronts include out-of-range trials. Operating fronts apply modeled limits only. '
                       'Averaged control, approximate loss and cooling, provisional support BOM. Research only.')
    if result['exploratory_mesh']:
        result['scope'] += ' Adaptive screening only. Re-evaluate the full candidate set before selection.'
    save(out/'result.json',result)
    return result


def search(spec,out,target=40,workers=3,seed=150015,*,eligible=None,extra_lines=(),packet=None,widths=None,pours='auto',negative_controls=False,incremental="spread"):
    require(workers>0,'invalid worker count')
    h = setup(out,spec,target,seed,eligible,extra_lines,widths,pours,packet,negative_controls=negative_controls,incremental=incremental)
    with ProcessPoolExecutor(workers) as executor:
        seed_batch(out,h,executor)
        evolve(out,h,executor)
    result = publish(out)
    if incremental:
        from polish15c import polish
        return polish(out,workers)
    return result


if __name__=='__main__':
    for rail,spec in SPECS.items():
        search(spec,Path(sys.argv[1])/rail,int(sys.argv[2]),int(sys.argv[3]),151507,negative_controls=True,incremental=False)
