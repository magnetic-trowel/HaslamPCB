# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Joint search over reviewed buck applications with routed Kelvin pickups."""
from dataclasses import replace
from time import perf_counter
from random import Random
from subprocess import SubprocessError
from shapely.errors import GEOSException
from layout14 import compile_jobs,place,layout,corridor,route,fill,render,inspect,copper,file_hash,mutate
from kit13 import read,save,digest
from catalog13 import require
from kelvin16b import Taps,check
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
import sys
from clock11 import options
from optimize11 import envelope
from pareto10 import diversify,prune,shortlist
from joint16 import DEFAULT,vector,alternatives
from place10 import BODY


def variants(request,eligible):
    base = compile_jobs(request,eligible)
    result = {}
    for card,m in base.items():
        valid = [x for x in m['app']['trials'] if not x['reasons']]
        for i in range(len(valid)):
            try:
                model = m if not i else compile_jobs(request,[card],option_index=i)[card]
            except ValueError:
                continue
            if 'operating_profile' in request:
                if not model['app']['controller']['channels_mohm']:
                    continue
                from profile17b import calibration
                model['profile'] = request['operating_profile']
                model.update(calibration(request.get('profile_models',{}),model['app']['controller']['mpn'],buck=True))
            result[f'{card}-{i}'] = model
    return result


def routed(job):
    out,key,model,index,seed,parent,stack,width,half = job
    name = f'b{index:05}'
    path = out/(name+'.kicad_pcb')
    start = perf_counter()
    d = model['choice']
    p = model['app']['parts']
    failures = []
    sampled_width = width
    radius = None
    if d.integrated and (model.get('pours')=='on' or (model.get('pours')!='off' and
            (model['app']['selected'].get('spread') or index%4==0 or parent))):
        radius = 7+index%4
    first = None
    for j in range(12):
        try:
            # Reduce load-path drop in offspring. Retain the sampled width
            # for congested escapes and unconstrained fresh starts.
            width = max(sampled_width,parent['width']) if parent and j<5 else sampled_width
            t = seed+j
            old = parent if j<5 else None
            if old and d.integrated:
                pos = mutate(p,old['pos'],t)
            elif old:
                pos = old['pos']
            else:
                pos = place(p,t) if d.integrated else layout(p,t)
            if not old:
                # Place divider and DCR filter near the pickup terminals.
                # Re-legalize all support parts around the power components.
                from place10 import legal_sites,BODY
                fixed = {k:v for k,v in pos.items() if k in (*d.bank,'J1','J2','Q1','Q2','L1','U1')}
                import numpy as np
                sizes = {k:np.array(BODY[v['package']])/2 for k,v in p.items()}
                sizes['U1'] += [1.6,1.]
                rng = Random(t)
                for target,refs in [('J2',['R1','R3','R2']),('L1',[] if d.integrated else ['R10','R11','C15'])]:
                    for k in refs:
                        boxes = np.array([(*xy,*(sizes[r]+sizes[k]+1.3)) for r,xy in fixed.items()])
                        free = legal_sites(*sizes[k],11.5 if d.integrated else pos['Q2'][1]+5.,boxes)
                        cost = abs(free-pos[target]).sum(axis=1)
                        if k in ('R3','R2'):
                            cost += abs(free-fixed['R1']).sum(axis=1)
                        fixed[k] = tuple(free[rng.choice(np.argsort(cost)[:16])])
                from escape10 import fanout
                fixed['U1'] = (pos['U1'][0],pos['U1'][1]-fanout(p['U1'])[0]/10)
                pos = place(p,t,anchors_mm=fixed)
            plane = None if d.integrated else corridor(pos,half)
            taps = Taps(p,pos,d.integrated)
            lines = route(p,pos,t,width,first,plane=plane,taps=taps,reserve=j%2==1)
            if d.integrated:
                path.write_text(render(p,pos,stack,*lines,header=model['header']))
                if radius:
                    from replay13 import spread
                    spread(path,pos,model['nets'],radius,exclude_lands=True)
                warnings = inspect(path,p,stack)
            else:
                _,warnings = fill(path,d,(pos,*lines),half,stack,header=model['header'],parts=p)
            lengths = check(path,d.integrated,taps.saved)
            r = dict(name=name,model=key,seed=t,parent=old and old['name'],stack=stack,width=width,
                     pos=pos,radius=radius,half=half,warnings=warnings,sha=file_hash(path),copper=copper(path),
                     kelvin=taps.saved,sense_mm=lengths,route_s=perf_counter()-start,failures=failures)
            save(out/(name+'.route'),r)
            return r
        except (ValueError,ArithmeticError,GEOSException,SubprocessError) as exc:
            first = str(exc).split()[1] if str(exc).startswith('unrouted ') else None
            failures.append('DRC execution' if isinstance(exc,SubprocessError) else str(exc)[:110])
    save(out/(name+'.failed'),dict(model=key,failures=failures,seconds=perf_counter()-start))
    return None

def assembly(model,d):
    from copy import deepcopy
    parts = deepcopy(model['app']['parts'])
    if not d.integrated:
        parts['R4'].update(value=f"{d.series}R",ohm=d.series)
        parts['C10'].update(value=f"{d.shunt/1000:g}nF",F=d.shunt*1e-12)
    return parts


def bind_quotes(models,quotes=None):
    """Bind complete assembly quotes to exact component values and stack."""
    from math import isfinite
    template = {}
    require(quotes is None or isinstance(quotes,dict),'invalid quotes')
    for model in models.values():
        stacks = [model['app']['selected']['stack']] if 'stack' in model['app']['selected'] else ['thin','standard','heavy']
        model['boms'] = {}
        for d in options(model['choice']):
            key = digest(assembly(model,d))
            model['boms'][d.key] = key
            template[key] = dict.fromkeys(stacks)
            if quotes is not None:
                prices = quotes.get(key)
                require(isinstance(prices,dict) and all(type(prices.get(s)) in (int,float) and
                        isfinite(prices[s]) and prices[s]>=0 for s in stacks),'incomplete assembly prices '+key)
        model['quotes'] = quotes
    return template


def setup(folder,out,packet=None,*,quotes=None,pours='auto',widths=None,seed=161621,light_load='M17c'):
    from validate13 import inspect_job
    from search14 import routing_options
    report,data = inspect_job(folder,packet)
    require(report['status']=='research_ready','unqualified application')
    options = routing_options(widths,pours)
    models = variants(data['request'],report['eligible'])
    if pours=='off':
        models = {k:m for k,m in models.items() if m['choice'].integrated and not m['app']['selected'].get('spread')}
    require(models,'no eligible buck with requested pours')
    for m in models.values():
        m['pours'] = pours
        if 'profile' in m:
            m['light_load'] = light_load
    template = bind_quotes(models,quotes)
    h = dict(packet=data,report=report,light_load=light_load,quotes=quotes,routing=options,seed=seed,models=sorted(models))
    out.mkdir(parents=True,exist_ok=False)
    save(out/'input.json',h)
    save(out/'quotes-template.json',template)
    return h,models


def generate(pool,out,h,models,count,offset=0,parents=()):
    keys = sorted(models)
    widths = h['routing']['widths'] or [.45,.6,.8,1.,1.25,1.5,1.8]
    jobs = []
    for j in range(count):
        i = offset+j
        seed = h['seed']+i*101
        rng = Random(seed)
        parent = parents[(j//2)%len(parents)] if parents and j%2==0 else None
        key = parent['model'] if parent else keys[(j//2 if parents else i)%len(keys)]
        m = models[key]
        stack = m['app']['selected'].get('stack',rng.choice(['standard','thin','heavy']))
        width = rng.choice(widths)
        half = rng.choice([2.,2.5,3.,3.6])
        jobs.append((out,key,m,i,seed,parent,stack,width,half))
    results = list(pool.map(routed,jobs))
    save(out/f'gen{offset}.json',dict(attempts=count,names=[r['name'] for r in results if r]))
    print(out.name,offset,'routed',sum(r is not None for r in results),flush=True,file=sys.stderr)
    return [r for r in results if r]


def field(path,r,model,index,reference=False,*,order=None,span=1.5):
    from kelvin16b import transfer,Feedback,probes
    from solve12d import thermal_geometry,Fabricated,thermal,project,CompactHeat,Coupled
    from replay13 import decode,Inputs
    from energy15f import verified_kernel
    t = perf_counter()
    d = model['choice']
    app = dict(model['app'],stack=r['stack'])
    process,cards = decode(app['builds'][index],Inputs())
    domain = thermal_geometry(Fabricated(path,d,process,span=span,probes=probes(d.integrated)))
    grant = 6<<30
    sense = transfer(domain,d.integrated,reference,grant)
    app['kelvin'] = Feedback(sense)
    sources,_,stats = project(domain.mesh,domain.drives,process.er,{},order=order or (100000 if reference else 8),
                              grant=grant,kernel=verified_kernel({}))
    if reference and order is None:
        require(len(sources.model.tau)==stats['cycles'],'incomplete full field')
    mesh = thermal(domain)
    solver = Coupled(domain,mesh,d,None,reference,sources=CompactHeat(sources),application=app)
    info = dict(span_mm=span,sense=sense.tolist(),seconds=perf_counter()-t,cycles=stats['cycles'],
                modes=len(sources.model.tau),energy=stats['energy'])
    return solver,cards,info


def run_build(path,r,model,index,reference=False,*,order=None,span=1.5):
    from solve12d import simulate_batch,points
    from adaptfab11 import margins,options
    solver,cards,info = field(path,r,model,index,reference,order=order,span=span)
    cases = solver.application['cases']
    if reference:
        rows = []
        for card in reversed(cards):
            for x in reversed(cases):
                v = solver.point(card,x.vin_V,ambient=x.ambient_C,operating=x)
                args = v.pop('loop_args')
                loops = {} if solver.d.integrated else {q.key:margins(*args,card.network(q),operating=x)
                                                       for q in options(solver.d)}
                rows.append(dict(v,card=card.label,vin=x.vin_V,loops=loops))
        batch = dict(points=rows)
    else:
        batch = simulate_batch(solver,cards)
    return [(index,row) for row in points({'data':batch},solver.d,'data',cards,cases=cases)],info


def recover_field(task):
    """Retry a failed energy guard at a new pitch, never bypass positivity."""
    out,model,name,reference = task
    path = out/(name+'.kicad_pcb')
    dest = out/(name+('.cold' if reference else '.fast'))
    data = read(dest)
    if data.get('error')!='mutual exceeds self-energy bound' or 'first_error' in data:
        return
    r = read(out/(name+'.route'))
    require(file_hash(path)==r['sha'],'board changed')
    start = perf_counter()
    data['first_error'] = data['error']
    rows,fields = [],{}
    try:
        for i in ([0,1] if reference else [1,0]):
            points,details = run_build(path,r,model,i,reference,span=1.25)
            fields[str(i)] = details
            rows.extend(points)
        data.update(rows=rows,fields=fields)
        del data['error']
    except (ValueError,ArithmeticError,MemoryError,GEOSException) as exc:
        data['error'] = str(exc)[:120]
    data['seconds'] += perf_counter()-start
    save(dest,data)


def measure(task):
    out,model,name,reference = task
    r = read(out/(name+'.route'))
    path = out/(name+'.kicad_pcb')
    dest = out/(name+('.cold' if reference else '.fast'))
    stamp = digest([r['sha'],model['revision'],model['app']['problem'],model['app']['parts'],
                    model['app']['builds'],model['app']['controller'],r['kelvin']])
    require(file_hash(path)==r['sha'],'changed geometry')
    if dest.exists():
        result = read(dest)
        require(result['stamp']==stamp,'changed application')
        return result.get('error','resume')
    if reference:
        require(copper(path)==r['copper'],'changed copper')
        inspect(path,model['app']['parts'],r['stack'])
        check(path,model['choice'].integrated,r['kelvin'])
    rows,info = [],{}
    t = perf_counter()
    try:
        for i in ([0,1] if reference else [1,0]):
            points,details = run_build(path,r,model,i,reference)
            info[str(i)] = details
            rows.extend(points)
        require(len(rows)==sum(len(x['cases']) for x in model['app']['builds'])*len(model['app']['cases']),
                'incomplete load sweep')
        result = dict(rows=rows)
    except (ValueError,ArithmeticError,MemoryError,GEOSException) as exc:
        result = dict(error=str(exc)[:120])
    require(file_hash(path)==r['sha'],'changed board after solve')
    save(dest,dict(result,stamp=stamp,fields=info,seconds=perf_counter()-t))
    return result.get('error','ok')


def retry(out,models,names,reference):
    for n in names:
        recover_field((out,models[read(out/(n+'.route'))['model']],n,reference))


def restore(out):
    h = read(out/'input.json')
    require(h['report']['packet_sha256']==digest(h['packet']),'packet mismatch')
    models = variants(h['packet']['request'],h['report']['eligible'])
    models = {k:dict(models[k],pours=h['routing']['pours']) for k in h['models']}
    for m in models.values():
        if 'profile' in m:
            m['light_load'] = h.get('light_load','M17b')
    bind_quotes(models,h.get('quotes'))
    return h,models


def batch(pool,out,models,names,reference=False):
    tasks = [(out,models[read(out/(n+'.route'))['model']],n,reference) for n in names]
    counts = Counter()
    for i,status in enumerate(pool.map(measure,tasks),1):
        counts[status] += 1
        if i%20==0 or i==len(tasks):
            print(out.name,reference,i,counts,flush=True,file=sys.stderr)


# Deterministic promotion from reduced fields, followed by direct verification.
AXES = (*DEFAULT,'regulation_V')
from profile17b import AXES as CYCLE,buck
SUPPORTED = {*CYCLE,*AXES,'efficiency','area_mm2','sense_mm','copper_W','cost'}
SCOPE = ('Buck CCM steady-state research. Local single-ended amplifier reference, dedicated load taps, '
         'ideal amplifier and nominal divider. Thermal and EMI assumptions remain uncalibrated. '
         'Discrete current headroom uses the nominal RC replica and hot winding impedance. '
         'Integrated loop stability, transient response and hardware qualification unresolved.')


def identity(name,d):
    return name if d.integrated else f'{name}-{d.series}-{d.shunt}'


def metrics(rows,d,model,r):
    report = envelope(rows,d)
    values = report['metrics']
    report['bom'] = model['boms'][d.key]
    # The legacy witness keys omit current, which aliases same-line loads.
    from optimize11 import DIRECTIONS
    for k,direction in DIRECTIONS.items():
        if k not in values or values[k] is None:
            continue
        def value(pair):
            row = pair[1]
            return row[k] if k in row else row['loops'][d.key][k]
        i,worst = (max if direction=='min' else min)(rows,key=value)
        report['drivers'][k] = [i,worst['card'],worst['vin'],worst['current_A']]
        if k=='max_C':
            report['drivers'][k].append(worst['hotspot'])
    if model['quotes'] is not None:
        values['cost'] = model['quotes'][report['bom']][r['stack']]
    for k,fn in [('regulation_V',lambda x:abs(x['output_V']-model['app']['command_V'])),
                 ('efficiency',lambda x:-x['efficiency'])]:
        i,worst = max(rows,key=lambda pair:fn(pair[1]))
        report['drivers'][k] = [i,worst['card'],worst['vin'],worst['current_A']]
    target = model['app']['command_V']
    values.update(regulation_V=max(abs(x['output_V']-target) for _,x in rows),
                  efficiency=min(x['efficiency'] for _,x in rows),
                  sense_mm=sum(r['sense_mm'].values()))
    def span(j):
        bounds = [r['pos'][k][j]+sign*BODY[part['package']][j]/2
                  for k,part in model['app']['parts'].items() for sign in (-1,1)]
        return max(bounds)-min(bounds)
    values['area_mm2'] = span(0)*span(1)
    if 'profile' in model:
        report['duty'] = buck(model,rows)
        values.update(report['duty']['metrics'])
    return report


def collect(out,models,names,reference=False):
    records = {}
    for name in names:
        r = read(out/(name+'.route'))
        model = models[r['model']]
        data = read(out/(name+('.cold' if reference else '.fast')))
        for d in options(model['choice']):
            key = identity(name,d)
            if 'error' in data:
                records[key] = dict(layout=name,model=r['model'],status='unresolved',error=data['error'])
            else:
                item = metrics(data['rows'],d,model,r)
                status = 'outside_model_limits' if item['reasons'] else 'eligible'
                records[key] = dict(layout=name,model=r['model'],status=status,**item)
    return records


def scores(records,axes):
    return {k:vector(r['metrics'],axes) for k,r in records.items() if r['status']=='eligible'}


def ordered_front(valid,balanced):
    """Use equal relative regret on varying objectives of the observed front."""
    front = list(prune(valid))
    if not balanced or len(front)<2:
        return sorted(front,key=lambda k:(valid[k],k))
    limits = [(min(col),max(col)) for col in zip(*(valid[k] for k in front))]
    def regret(k):
        gaps = [(v-lo)/(hi-lo) for v,(lo,hi) in zip(valid[k],limits) if hi>lo]
        return max(gaps,default=0.),sum(gaps),k
    return sorted(front,key=regret)


def parents(out,records,axes,capacity,balanced=False):
    # Reserve family leaders before filling by Pareto layer and crowding.
    valid = scores(records,axes)
    groups = {k:records[k]['layout'] for k in valid}
    leaders = []
    for model in sorted({records[k]['model'] for k in valid}):
        family = {k:v for k,v in valid.items() if records[k]['model']==model}
        best = ordered_front(family,balanced)[0]
        leaders.append(groups[best])
    order = diversify(valid,groups,min(capacity,len(set(groups.values()))))
    return [read(out/(k+'.route')) for k in list(dict.fromkeys(leaders+order))[:capacity]]


def promote(records,axes,seed):
    valid = scores(records,axes)
    picked = {r['layout'] for r in records.values() if r['status']=='unresolved'}
    # All model families, all requested dimensions and their priority prefixes.
    for d in range(1,len(axes)+1):
        picked.update(records[k]['layout'] for k in shortlist({k:v[:d] for k,v in valid.items()},2))
    for model in {records[k]['model'] for k in valid}:
        group = {k:v for k,v in valid.items() if records[k]['model']==model}
        picked.update(records[k]['layout'] for k in prune(group))
    # Recheck the closest-to-feasible member of each distinct exclusion class.
    failed = {}
    for k,r in records.items():
        if r['status']=='outside_model_limits':
            group = r['model'],tuple(r['reasons'])
            failed.setdefault(group,[]).append(k)
    for keys in failed.values():
        k = max(keys,key=lambda k:records[k]['metrics']['headroom_A'])
        picked.add(records[k]['layout'])
    left = sorted({r['layout'] for r in records.values()}-picked)
    sampled = Random(seed).sample(left,min(len(left),int(len(left)**.5)))
    return dict(direct=sorted(picked.union(sampled)),sampled=sampled,deferred=sorted(set(left)-set(sampled)))


def unique(records):
    seen = {}
    for r in records:
        seen.setdefault((r['model'],r['stack'],r['copper']),r['name'])
    return list(seen.values())


def evolve(pool,out,h,models,initial,count,axes=AXES,balanced=False):
    seed_names = unique([read(out/(n+'.route')) for n in read(out/'gen0.json')['names']])
    retry(out,models,seed_names,False)
    records = collect(out,models,seed_names)
    leaders = parents(out,records,axes,min(count,16),balanced)
    children = generate(pool,out,h,models,count,initial,leaders) if count else []
    names = unique([read(out/(n+'.route')) for n in seed_names]+children)
    batch(pool,out,models,[n for n in names if n not in seed_names])
    retry(out,models,names,False)
    screened = collect(out,models,names)
    plan = promote(screened,axes,h['seed'])
    save(out/'screen.json',dict(axes=axes,balanced=balanced,records=screened,attempts=initial+count,names=names,
                               parents=[r['name'] for r in leaders],**plan))
    return plan


def materialize(out,key,r,model):
    import re
    path = out/(r['layout']+'.kicad_pcb')
    base = read(path.with_suffix('.route'))
    require(file_hash(path)==base['sha'],'stale route')
    d = replace(model['choice'],**r['choice'])
    p = assembly(model,d)
    require(r['bom']==digest(p),'changed assembly')
    if not model['choice'].integrated:
        dest = out/(key+'.kicad_pcb')
        require(key==identity(base['name'],d),'incorrect compensation')
        pattern = r'(\(property\s+"Reference"\s+"([^"]+)".*?\(property\s+"Value"\s+)"[^"]*"'
        text,n = re.subn(pattern,lambda match:match[1]+'"'+p[match[2]]['value']+'"',
                         path.read_text(encoding='utf8'),flags=re.S)
        require(n==len(p),'incorrect property count')
        dest.write_text(text,encoding='utf8')
        path = dest
    inspect(path,p,base['stack'])
    require(copper(path)==base['copper'],'export changed copper')
    check(path,model['choice'].integrated,base['kelvin'])
    return dict(board=path.name,sha=file_hash(path),controller=model['app']['controller']['mpn'])


def publish(out,models):
    screen = read(out/'screen.json')
    retry(out,models,screen['direct'],True)
    records = collect(out,models,screen['direct'],True)
    axes = screen['axes']
    valid = scores(records,axes)
    balanced = screen.get('balanced',False)
    front = ordered_front(valid,balanced)
    ranked = front+sorted(set(valid)-set(front),key=lambda k:(valid[k],k))
    result = dict(provider='buck16b',ranking='minimax_normalized_regret' if balanced else 'axis_priority',
                  front=front,ranked=ranked,records=records,axes=axes,release=False,
                  scope=SCOPE,status='verified_candidates' if front else 'search_exhausted',
                  deferred=screen['deferred'],ranges={a:[min(records[k]['metrics'][a] for k in front),
                        max(records[k]['metrics'][a] for k in front)] for a in axes} if front else {},
                  exports={k:materialize(out,k,records[k],models[records[k]['model']]) for k in front})
    save(out/'joint.json',result)
    return result


def response(out,result,selection=1):
    _,models = restore(out)
    choices = alternatives(result,selection)
    for item in choices:
        k = item['id']
        r = result['records'][k]
        b = result['exports'].get(k) or materialize(out,k,r,models[r['model']])
        require(file_hash(out/b['board'])==b['sha'],'changed export')
        item.update(**b,layout=r['layout'],choice=r['choice'],bom=r['bom'])
        if 'duty' in r:
            from profile17b import describe
            item['profile'] = describe(r['duty'])
        raw = read(out/(r['layout']+'.cold'))
        volts = [row['output_V'] for _,row in raw['rows']]
        rated = max(row['current_A'] for _,row in raw['rows'])
        watts = [row['output_V']*rated for _,row in raw['rows'] if row['current_A']==rated]
        item.update(output_range_V=[min(volts),max(volts)],highest_tested_load_A=rated,
                    power_at_highest_load_W=[min(watts),max(watts)],operating_points=len(volts))
    schedule = read(out/'screen.json')
    layouts = {r['layout'] for r in result['records'].values()}
    unresolved = Counter({r['layout']:r['error'] for r in result['records'].values()
                          if r['status']=='unresolved'}.values())
    coverage = dict(attempts=schedule['attempts'],screened_layouts=len(schedule['names']),
                    direct_layouts=len(layouts),unresolved_layouts=dict(unresolved),
                    eligible_layouts=len({result['records'][k]['layout'] for k in result['ranked']}))
    return dict(status=result['status'],ranking=result.get('ranking','axis_priority'),release=False,
                scope=SCOPE,choices=choices,coverage=coverage,axes=result['axes'],
                ranges=result['ranges'],front_count=len(result['front']),verified_count=len(result['ranked']),
                deferred_count=len(result['deferred']),conditions=next(iter(models.values()))['app']['problem']['conditions'],
                evidence=['input.json','quotes-template.json','screen.json','joint.json','*.route','*.failed','*.fast','*.cold'])


def search(folder,out,packet=None,*,budget=40,workers=3,seed=161621,axes=None,widths=None,quotes=None,pours='auto',light_load='M17c'):
    require(type(budget)==int and budget>0 and workers>0 and seed>=0,'invalid budget')
    balanced = axes is None
    if balanced:
        axes = AXES
    require(axes and len(set(axes))==len(axes) and set(axes)<=SUPPORTED,'unsupported buck objectives')
    require(('cost' in axes)==(quotes is not None),'cost objective and complete assembly prices required together')
    require(light_load in ('M17b','M17c'),'unsupported light load model')
    h,models = setup(folder,out,packet,quotes=quotes,pours=pours,widths=widths,seed=seed,light_load=light_load)
    require('operating_profile' in h['packet']['request'] or not set(CYCLE).intersection(axes),'cycle objectives require a profile')
    if 'operating_profile' in h['packet']['request']:
        axes = tuple(dict.fromkeys([*CYCLE,*axes]))
        balanced = False
    initial = min(budget,max(len(models),(2*budget+2)//3))
    with ProcessPoolExecutor(workers) as pool:
        seeds = generate(pool,out,h,models,initial)
        batch(pool,out,models,unique(seeds))
        plan = evolve(pool,out,h,models,initial,budget-initial,axes,balanced)
        batch(pool,out,models,plan['direct'],True)
    return publish(out,models)
