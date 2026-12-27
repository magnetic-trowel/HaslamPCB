# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Joint electrical and layout search for packaged nonisolated converter stages."""
from concurrent.futures import ProcessPoolExecutor
from collections import defaultdict,Counter
from pathlib import Path
from random import Random
from time import perf_counter
from math import isfinite
import re
import sys
from kit13 import read,save,digest
from pipeline15b import setup,diagnostics,file_hash,parts,network,require,filter_limits
from stage15 import WIDTHS,SPECS
from geometry16 import pilot,intent,route,GEOSException
from package15b import drives,terminals
from board15 import inspect,copper
from broad15b import extract,simulate
from switch15 import metrics
from pareto10 import prune,diversify
from place10 import BODY
from package15b import BODIES

DEFAULT = ('loss_W','ripple_V','max_C','headroom_A')
AXES = dict(loss_W='worst modeled loss',efficiency='minimum efficiency',max_C='maximum temperature',
            ripple_V='maximum output ripple',headroom_A='minimum current limit margin',
            startup_V='averaged startup peak overshoot',regulation_V='averaged startup end error',
            copper_W='worst broadband copper dissipation',
            emi_J='peak commutation loop energy proxy',area_mm2='component envelope proxy',
            signal_mm='total routed length outside modeled power nets, mm',
            internal_mm='sum of internal power link pad spans, mm',
            steps='straight-run width transitions',
            cost='user supplied assembly quote in common currency')
EXTERNAL = dict(noise_V='worst input-referred RMS pickup at clock and adjacent probes',
                phase_deg='minimum layout-adjusted averaged phase margin',
                clock_V='worst RMS pickup at clock',harmonics_V='RMS pickup through ninth harmonic',
                susceptibility_V_V='maximum near-clock transfer norm',aux_W='external divider and compensation loss')
INTERFERENCE = dict(ground_V='shared return RMS voltage',magnetic_V='loop induction RMS voltage',
                    electric_V='electric-only pickup',edge_shift_s='worst comparator edge displacement',
                    duty_span='phase-swept comparator duty span',clip_fraction='current command clipping fraction')
AXES.update(INTERFERENCE)
AXES.update(EXTERNAL)
from profile17b import AXES as CYCLE, evaluate as cycle
AXES.update(CYCLE)
MAXIMIZE = {'headroom_A','efficiency','phase_deg'}
_CACHE = {}
SCOPE = ('Rated and requested CCM loads, two stress factors, provisional support parts and averaged control. '
         'Envelope and commutation energy are proxies. No emissions, isolation or fabrication qualification.')


def signature(m):
    # Values may change. Every physical land, port, contact and device role must match.
    return digest([m['kind'],drives(m['kind']),terminals(m['kind']),
        {k:{a:v for a,v in p.items() if a!='value'} for k,p in parts(m).items()}])


def vector(values,axes):
    require(all(isfinite(values[k]) for k in axes),'nonfinite objective')
    return tuple((-1 if k in MAXIMIZE else 1)*values[k] for k in axes)


def envelope(r):
    sizes = {**BODY,**BODIES}
    from evolve16d import extent
    def span(axis):
        ends = [r['pos'][k][axis]+s*extent(sizes[p['package']],r.get('angles',{}).get(k,0))[axis]/2
                for k,p in parts(r['model']).items() for s in (-1,1)]
        return max(ends)-min(ends)
    return span(0)*span(1)


def measures(rows,model,area,control,price):
    totals = metrics(rows)
    totals.update(copper_W=max(x['copper_W'] for x in rows),area_mm2=area,regulation_V=control['start_end_error_V'],
                  startup_V=max(0.,control['start_peak_V']-model['vo']),
                  emi_J=max(.5*e['loop_H']*e['start'][0]**2 for r in rows for e in r['events']))
    if price is not None:
        totals['cost'] = price
    return totals


def dominates(known,values,axes):
    v = vector(values,axes)
    return next((k for k,x in known.items() if all(a<=b for a,b in zip(x,v,strict=True)) and x!=v),None)


def solve(job):
    out,r,models,axes,known,quotes,audits = job
    name = r['name']
    path = out/(name+'.kicad_pcb')
    require(file_hash(path)==r['sha'] and copper(path)==r['copper'],'changed copper')
    sig = signature(r['model'])
    require(all(signature(m)==sig for m in models),'incompatible field reuse')
    t = perf_counter()
    records = {}
    local = r.get('relax') in (9,10)
    guided = local or r.get('relax')==8
    fast = guided or r.get('relax')==7
    coupled = fast or r.get('relax')==6
    revisions = {}
    if fast:
        from surface16k import incremental,compress,network_pair,stats
        start_stats = stats.copy()
    if guided:
        from field16l import adaptive_pair,trim
        from guide16l import sensitivities
    external = coupled or r.get('relax')==5
    pitch = r.get('promotion_mm',.30)
    offset = (pitch/2,pitch/2)
    shared = r.get('shared_field',False)
    token = (r['sha'],sig,r['stack'],r.get('relax'),None if shared else pitch)
    hit = external and token in _CACHE
    if guided and not hit:
        trim(_CACHE,(96 if r.get('intent',{}).get('fusion') else 12 if shared else 48)<<20)
    try:
        if hit:
            f,aux = _CACHE[token]
        elif 'strategy' in r:
            from recover16e import checked
            f = checked(path,r['model'],density=True,assembly=dict(kernel=incremental) if fast else None)
        else:
            f = extract(path,r['model'],True,repair_seams=True,density='requested' in r)
        if external and not hit:
            from noise16i import field
            if coupled:
                from interference16j import pickup
                if guided:
                    compress(f,6)
                    probe = pickup(path,f)
                    if shared:
                        from broad15b import prepare_heat
                        prepare_heat(f,12<<20)
                    # The probe now owns the full modal transfer. Subsequent
                    # heat and section queries need only the projected factors
                    # and their unchanged first five (DC) columns.
                    if 'heater' in f:
                        f['sources'] = f.pop('heater')
                    if 'refine_keys' in r:
                        # An electrical crossover on a cold worker will
                        # immediately request the promoted field.
                        aux = (*adaptive_pair(path,pitch,shift=offset,backend='cholesky' if shared else 'COLAMD'),probe)
                        f['elite'] = aux
                        f['elite_pitch'] = pitch
                    else:
                        aux = (*adaptive_pair(path,retain_field=local,backend='cholesky' if shared else 'COLAMD'),probe)
                elif fast:
                    compress(f)
                    aux = (*network_pair(path,reuse=True),pickup(path,f))
                else:
                    aux = (field(path,.18,adaptive=True),field(path,.135,adaptive=True),pickup(path,f))
            else:
                aux = field(path)
            if len(_CACHE)>=2:
                _CACHE.pop(next(iter(_CACHE)))
            _CACHE[token] = f,aux
            if guided:
                trim(_CACHE)
        if fast and 'refine_keys' in r:
            from interference16j import score
            if 'elite' not in f or shared and f.get('elite_pitch')!=pitch:
                f['elite_pitch'] = pitch
                f.pop('elite',None)
                pair = adaptive_pair(path,pitch,shift=offset,backend='cholesky' if shared else 'COLAMD') if guided else network_pair(path,.30)
                f['elite'] = (*pair,aux[2])
            aux = f['elite']
            for prior in r['refine_keys']:
                previous = read(out/(prior+'.json'))
                require(previous['layout']==name and signature(previous['model'])==sig,'incompatible promotion')
                args = previous['model'],previous['rows']
                first,_ = score(*args,aux[0],aux[2],64)
                new,external_rows = score(*args,aux[1],aux[2],128)
                revisions[prior] = dict(metrics=dict(previous['metrics'],**new),
                    radius={a:abs(new[a]-first[a]) for a in new},pitch_mm=pitch,external=external_rows)
                if local:
                    from bounds16m import widen
                    widen(path,revisions[prior],*args,aux,f)
                    if r.get('relax')==10:
                        revisions[prior]['uncertainty']['coarse'] = {k:first[k] for k in ('noise_V','phase_deg')}
                if guided:
                    revisions[prior]['intent'] = dict(previous['intent'],sensitivity=sensitivities(*args,aux[1],aux[2],external_rows))
        require(f['modes']==f['cycles'],'incomplete direct field')
    except (ValueError,ArithmeticError,MemoryError,GEOSException) as exc:
        return dict(status='unresolved_field',reason=str(exc),records={},seconds=perf_counter()-t)
    f['record_ports'] = True
    f['record_moment'] = r.get('relax',0)
    field_s = perf_counter()-t
    area = envelope(r)
    geometry = {}
    if r.get('settle') or set(axes).intersection(('steps','signal_mm','internal_mm')):
        from compact16f import indicators
        geometry = indicators(path,r)
    for m in models:
        trial_start = perf_counter()
        key = name+'-'+digest(m)[:12]
        price = quotes.get(digest(m),{}).get(r['stack'])
        data = dict(layout=name,model=m,compensation=network(m))
        f.pop('hot',None)
        if 'requested' in r:
            import numpy as np
            f['element_peak'] = np.zeros(f['faces'])
        try:
            rows = simulate(m,f,[1.25],True,retry_transition=True)
            partial = diagnostics(m,rows,refinement=2)
            values = measures(rows,m,area,partial,price)
            values.update(geometry)
            # Keep stepping stones available in a separate breeding pool.
            by = None if 'profile' in m or external or r.get('settle') and r['strategy'] in ('settle','relieve','bypass','flow','reinforce','shove','cluster') else dominates(known,values,axes)
            if by and key not in audits:
                data.update(status='dominated',by=by,bound=values,rows=rows)
            else:
                other = simulate(m,f,[1.],True,retry_transition=True)
                nominal = diagnostics(m,other,refinement=2)
                rows.extend(other)
                flags = sorted(set(partial['flags']+nominal['flags']))
                control = {k:max(partial[k],nominal[k]) for k in ('start_end_error_V','start_peak_V')}
                values = measures(rows,m,area,control,price)
                values.update(geometry)
                if external:
                    if coupled:
                        from interference16j import score
                        coarse,fine,probe = aux
                        base,_ = score(m,rows,coarse,probe,64)
                        adjusted,data['external'] = score(m,rows,fine,probe)
                        data['radius'] = {k:abs(adjusted[k]-base[k]) for k in adjusted}
                        data['return_ohm'] = probe[3]
                        if fast:
                            data['pitch_mm'] = pitch if 'refine_keys' in r else .48
                            data['updates'] = dict(stats-start_stats)
                            data['heat_modes'] = len(f.get('heater',f['sources']).model.tau)
                    else:
                        from noise16i import score
                        adjusted,data['external'] = score(m,rows,aux)
                    values.update(adjusted)
                    data['cache_hit'] = hit
                if 'profile' in m:
                    data['duty'] = cycle(m,f,rows,data.get('external'),direct=True)
                    values.update(data['duty']['metrics'])
                if by:
                    if dominates({by:known[by]},values,axes)!=by:
                        raise AssertionError('broken bound '+by+' -> '+key)
                data.update(status='outside_model_limits' if flags else 'verified',flags=flags,
                            metrics=values,rows=rows,intent=intent(m,rows),audit_of=by,
                            diagnostics=[partial,nominal])
                if r.get('intent',{}).get('fusion'):
                    peak = max(rows,key=lambda x:x['loss_W'])
                    trim(_CACHE)
                    data['resident_sha'] = [k[0] for k in _CACHE]
                    if 'ports' in r:
                        from fusion16u import loading
                        data['loading'] = loading(m,rows,f,r['ports'])
                    data['split'] = dict(peak['component_W'],edge_in_U1=peak['edge_W'],copper_W=peak['copper_W'])
                if local:
                    from bounds16m import widen
                    widen(path,data,m,rows,aux,f)
                    if r.get('relax')==10:
                        data['uncertainty']['coarse'] = {k:base[k] for k in ('noise_V','phase_deg')}
                if guided and data['status']=='verified':
                    data['adaptive_core'] = True
                    data['intent']['sensitivity'] = sensitivities(m,rows,fine,probe,data['external'])
                if 'hot' in f and data['status']=='verified':
                    from evolve16d import flux,tracks_of,load
                    board = load(path)
                    ts = tracks_of(board)
                    data['intent']['heat'] = flux(f,ts)
                    if r.get('relax',0)>=3:
                        from branch16g import estimate
                        data['intent'].update(estimate(ts,f,rows,parts(m),r,[(v.x,v.y,v.net) for v in board.vias]))
                    elif r.get('relax'):
                        from relax16f2 import sections
                        data['intent']['section_A'] = sections(ts,f,rows)
        except (ValueError,ArithmeticError,MemoryError) as exc:
            data.update(status='unresolved',reason=str(exc))
        if r.get('relax',0)>=3:
            data['trial_s'] = perf_counter()-trial_start
        save(out/(key+'.json'),data)
        records[key] = {k:v for k,v in data.items() if k not in ('diagnostics','rows','external')}
    return dict(status='extracted',records=records,revisions=revisions,field_s=field_s,faces=f['faces'],modes=f['modes'],retry=f.get('retry'),
                energy=f['energy'],seconds=perf_counter()-t)


def export(out,key):
    # Change only the component values on the verified layout. Reimport
    # and check every pad, trace, drill, fill, stack and connectivity.
    data = read(out/(key+'.json'))
    r = read(out/(data['layout']+'.route'))
    source = out/(r['name']+'.kicad_pcb')
    require(file_hash(source)==r['sha'] and signature(r['model'])==signature(data['model']),'stale layout')
    p = parts(data['model'])
    pattern = r'(\(property\s+"Reference"\s+"([^"]+)".*?\(property\s+"Value"\s+)"[^"]*"'
    text,count = re.subn(pattern,lambda match:match[1]+'"'+p[match[2]]['value']+'"',
                        source.read_text(encoding='utf8'),flags=re.S)
    require(count==len(p),'component property count')
    dest = out/(key+'.kicad_pcb')
    dest.write_text(text,encoding='utf8')
    expected = p
    if 'angles' in r:
        from evolve16d import check_angles,load
        from board15 import roundtrip_parts
        board = load(dest)
        check_angles(board,r['angles'])
        expected = roundtrip_parts(board,p)
    inspect(dest,expected,r['stack'])
    require(copper(dest)==r['copper'],'materialization altered copper')
    return dict(board=dest.name,sha=file_hash(dest),copper=r['copper'],parts=p,release=False)


def alternatives(result,selection=1):
    ids = result['front']
    if selection=='all':
        ids = result['ranked']
    elif selection!='front':
        require(type(selection)==int and selection>0,'expected positive count, front or all')
        ids = result['ranked'][:selection]
    best = result['records'][ids[0]]['metrics'] if ids else {}
    return [dict(id=k,metrics=result['records'][k]['metrics'],
                 delta={a:result['records'][k]['metrics'][a]-best[a] for a in result['axes']}) for k in ids]

def prepare(options,ledger):
    families = defaultdict(list)
    for m in options:
        key = digest(m)
        if filter_limits(m):
            ledger[key] = dict(status='incompatible',reason=filter_limits(m))
            continue
        try:
            data = pilot(m)
            ledger[key] = dict(status='pilot',**data)
        except (ValueError,ArithmeticError) as exc:
            # Retain uncertain circuits for direct verification using ideal
            # CCM transport and both bridge edges as placement guidance.
            i = m['io']*max(1.,m['vo']/min(m['lines']))
            events = [dict(a=a,b=b,start=[i]) for a,b in [(1,0),(1,1),(0 if m['kind']=='four' else 1,1)]]
            rows = [dict(events=events,port_A2=[i*i,m['io']**2,i*i,i*i,i*i])]
            ledger[key] = dict(status='uncertain_pilot',reason=str(exc),intent=intent(m,rows))
        families[signature(m)].append(m)
    return families


def schedule(families,pilots,records,layouts,axes,n,start,seed,widths,pours,stacks):
    rng = Random(seed+start)
    signatures = sorted(families)
    valid = {k:vector(v['metrics'],axes) for k,v in records.items() if v['status']=='verified'}
    # diversify returns group identifiers. Keep the circuit identifier
    # that won each physical layout so a mutation inherits its currents.
    parents = []
    used = set()
    while valid and len(parents)<n:
        for k in diversify(valid,{k:k for k in valid},min(n,len(valid))):
            group = records[k]['layout']
            if group not in used:
                used.add(group)
                parents.append(k)
                if len(parents)==n:
                    break
        valid = {k:v for k,v in valid.items() if records[k]['layout'] not in used}
    coverage = defaultdict(int)
    for item in layouts.values():
        coverage[signature(item['model']),bool(item['pour'])] += 1
    for j in range(n):
        index = start+j
        # Alternate fresh starts with recombination. Cycle new starts
        # across compatible package/port groups, even after a weak round.
        parent = None
        if parents and j%2==0:
            chosen = records[parents[(j//2)%len(parents)]]
            parent = layouts[chosen['layout']]
            sig = signature(chosen['model'])
            m = chosen['model']
            demand = chosen['intent']
            if rng.randrange(2):
                neighbors = [x for x in families[sig] if sum(x[a]!=m[a] for a in ('L','fs','C'))==1]
                if neighbors:
                    m = rng.choice(neighbors)
                    demand = pilots[digest(m)]['intent']
        else:
            slot = start+(j//2 if parents else j)
            sig = signatures[slot%len(signatures)]
            options = families[sig]
            m = options[(slot//len(signatures))%len(options)]
            demand = pilots[digest(m)]['intent']
        stack = stacks[(j//len(signatures)+j+start)%len(stacks)]
        width = widths[(index+seed)%len(widths)]
        if parent:
            stack = rng.choice(stacks) if rng.randrange(2) else parent['stack']
            width = rng.choice(widths)
        pour = pours=='on' or (pours=='auto' and (index//len(signatures)+index%len(signatures))%2==1)
        # Avoid aliasing parent/fresh parity with a package's pour choice.
        if pours=='auto' and m['kind']=='four':
            # Explore two spreading candidates for each track-only control.
            pour = coverage[sig,True]<=2*coverage[sig,False]
        elif pours=='auto' and coverage[sig,pour]>coverage[sig,not pour]:
            pour = not pour
        coverage[sig,pour] += 1
        yield (f'g{index:05}',m,demand,seed+index*101,parent,stack,width,pour)


def search(spec,out,*,budget=12,batch=6,workers=3,seed=160017,axes=None,variants=3,
           widths=None,pours='auto',stacks=('standard','heavy','thin'),eligible=None,
           extra_lines=(),quotes=None,audit_rate=.1,packet=None,improve=False,protected=(),portfolio=False,settle=False,seconds=None,relax=0,evaluation='legacy',sites=None):
    if axes is None:
        axes = DEFAULT
        if relax>=5:
            from noise16i import AXES as external_axes
            axes = external_axes
    require('profile' in spec or not set(CYCLE).intersection(axes),'cycle objectives require a profile')
    if 'profile' in spec:
        axes = tuple(dict.fromkeys([*CYCLE,*axes]))
    require(relax>=6 or not set(INTERFERENCE).intersection(axes),'interference axes require relax 6')
    require(relax>=5 or not set(EXTERNAL).intersection(axes),'external axes require relax 5')
    require(relax in (0,1,2,3,4,5,6,7,8,9,10),'unknown relaxation mode')
    if evaluation in ('unified','adaptive_host','fusion','portfolio'):
        require(sites and relax==10 and all(s.get('cases') for s in sites),'host cases and local field backend required')
    if sites is not None or evaluation=='modules':
        from module16q import validate
        require(evaluation in ('unified','adaptive_host','fusion','portfolio') or evaluation=='modules' and relax in (8,9),'host sites require modules level 8 or 9')
        validate(sites)
    require(evaluation in ('legacy','unified','adaptive_host','fusion','portfolio') or evaluation in ('starts','adaptive') and relax==9 or
            evaluation in ('hybrid','modules') and relax in (8,9),
            'starts and adaptive require level 9, hybrid requires 8 or 9')
    settle = settle or bool(relax)
    portfolio = portfolio or settle
    improve = improve or portfolio
    require(all(type(x)==int and x>0 for x in (budget,batch,workers,variants)),'positive budgets required')
    require(isinstance(axes,(list,tuple)) and axes and len(axes)==len(set(axes)) and set(axes)<=AXES.keys(),'unsupported objective')
    require(stacks and set(stacks)<={'thin','standard','heavy'} and 0<=audit_rate<=1,'stack or audit rate')
    quotes = {} if quotes is None else quotes
    require(isinstance(quotes,dict) and all(isinstance(q,dict) for q in quotes.values()),'invalid quotes')
    require(not quotes or 'cost' in axes,'cost axis required for quotes')
    start = perf_counter()
    h = setup(out,spec,budget,seed,eligible,extra_lines,widths,pours,packet,negative_controls=True)
    pilots = {}
    families = prepare(h['options'],pilots)
    require(families,'no compatible package models')
    if protected:
        from board15 import nets_for
        available = {n for family in families.values() for n in nets_for(parts(family[0]))}
        require(improve and set(protected)<=available,'unknown protected net or local search disabled')
    if 'cost' in axes:
        for models in families.values():
            for m in models:
                for stack in stacks:
                    q = quotes.get(digest(m),{}).get(stack)
                    require(type(q) in (int,float) and isfinite(q) and q>=0,'missing or invalid assembly quote')
    save(out/'pilots.json',pilots)
    records,layouts,ledger,known = {},{},{},{}
    counts = defaultdict(int)
    seen = set()
    policy = dict(evaluation=evaluation,axes=axes,stacks=stacks,batch=batch,workers=workers,variants=variants,
                  audit_rate=audit_rate,quotes=quotes,definitions=AXES)
    if improve:
        policy.update(improve=True,protected=sorted(protected),portfolio=portfolio,settle=settle)
    if relax:
        policy.update(relax=relax)
    if relax==3:
        import adaptive16g as adaptive
        bank = adaptive.archive(records,ledger,axes)
    if sites:
        policy['sites'] = sites
    save(out/'policy.json',policy)
    rng = Random(seed)
    if relax>=4:
        from stream16h import stream
        stream(out,families,pilots,records,layouts,ledger,known,counts,axes,budget,workers,
               variants,seed,h['routing']['widths'] or WIDTHS,pours,stacks,protected,quotes,rng,
               audit_rate,start,seconds,level=relax,evaluation=evaluation,sites=sites)
        result = finish(out,known,axes,records,pilots,counts,start)
        if sites:
            from module16q import banks
            result['site_fronts'] = banks(records,layouts,axes)
            save(out/'joint.json',result)
        return result
    with ProcessPoolExecutor(workers) as pool:
        for offset in range(0,budget,batch):
            if offset and seconds is not None and perf_counter()-start>=seconds:
                break
            jobs = list(schedule(families,pilots,records,layouts,axes,min(batch,budget-offset),offset,
                                 seed,h['routing']['widths'] or WIDTHS,pours,stacks))
            pending = []
            strategies = {}
            if portfolio:
                from portfolio16e import schedule_portfolio,propose
                sizes = h['routing']['widths'] or WIDTHS
                if relax==3:
                    selected = adaptive.schedule(jobs,records,axes,layouts,ledger,protected,sizes,bank)
                else:
                    selected = schedule_portfolio(jobs,records,axes,layouts,ledger,protected,pours,settle,relax,sizes)
                jobs = [task[0] for task in selected]
                strategies = {task[0][0]:task[1] for task in selected}
                routed = pool.map(propose,[(out,*task) for task in selected])
            elif improve:
                from evolve16d import select,improve_route
                selected = select(jobs,records,axes,layouts,protected)
                jobs = [task[0] for task in selected]
                routed = pool.map(improve_route,[(out,*task) for task in selected])
            else:
                routed = pool.map(route,[(out,*j) for j in jobs])
            for job,r in zip(jobs,routed,strict=True):
                name,m,_,_,parent,stack,width,pour = job
                item = ledger[name] = dict(model=digest(m),stack=stack,width=width,pour=pour,
                                            parent=parent and parent['name'])
                if portfolio:
                    item['strategy'] = strategies[name]
                if not r:
                    item.update(status='routing_failure',**read(out/(name+'.failed')))
                    continue
                if settle:
                    r['settle'] = True
                    if relax:
                        r['relax'] = relax
                        save(out/(name+'.route'),r)
                sig = signature(m)
                item.update(copper=r['copper'],route_s=r['route_s'],style=r['style'],sha=r['sha'])
                if improve:
                    item.update(parent=r['parent'],mutation=r.get('mutation'),requested=r['requested'])
                identity = (sig,stack,r['copper'],digest(r.get('angles',{})))
                if identity in seen:
                    item.update(status='duplicate_layout')
                    continue
                seen.add(identity)
                layouts[name] = r
                def rank(x):
                    k = digest(x)
                    p = pilots[k]
                    return counts[k],not p.get('positive_margin',False),p.get('cycle_loss_W',float('inf')),max(
                        (v['loss_W'] for v in p.get('rows',[])),default=float('inf'))
                ordered = [m]+sorted([x for x in families[sig] if x!=m],key=rank)
                take = variants
                if relax==3:
                    ordered,take = adaptive.crossovers(ordered,records,ledger,bank,axes,variants,counts,pilots)
                sample = ordered[:take]
                item['budget_stops'] = [digest(x) for x in ordered[take:]]
                for x in sample:
                    counts[digest(x)] += 1
                audits = {name+'-'+digest(x)[:12] for x in sample if rng.random()<audit_rate}
                pending.append((out,r,sample,axes,known.copy(),quotes,audits))
            for task,solved in zip(pending,pool.map(solve,pending),strict=True):
                group = solved.pop('records')
                ledger[task[1]['name']].update(solved)
                if improve:
                    task[1]['solve_s'] = solved['seconds']
                records.update(group)
                for k,x in group.items():
                    if x['status']=='verified':
                        known[k] = vector(x['metrics'],axes)
            if relax==3:
                bank = adaptive.archive(records,ledger,axes)
                counts_by_action,worker_s,credit = adaptive.rates(records,ledger,axes,bank)
                save(out/f'bank-{len(ledger):04}.json',dict(bank,trials=counts_by_action,
                     worker_s=worker_s,credit=credit))
            if portfolio:
                save(out/f'round-{len(ledger):04}.json',dict(seconds=perf_counter()-start,front=sorted(prune(known)),
                    strategies=dict(Counter(x['strategy'] for x in ledger.values()))))
            save(out/'ledger.json',ledger)
            print(out.name,len(ledger),len(known),flush=True,file=sys.stderr)
    return finish(out,known,axes,records,pilots,counts,start)


def finish(out,known,axes,records,pilots,counts,start):
    from adaptive16g import radii
    front = sorted(prune(known,radii(records,known,axes)),key=lambda k:(known[k],k))
    ranked = front+sorted(set(known)-set(front),key=lambda k:(known[k],k))
    result = dict(front=front,ranked=ranked,axes=axes,records=records,scope=SCOPE,release=False,
                  status='verified_candidates' if front else 'search_exhausted',
                  untested_models=[k for k,v in pilots.items() if v['status']!='incompatible' and not counts[k]],
                  exports={k:export(out,k) for k in front})
    if any('coarse' in records[k].get('uncertainty',{}) for k in front):
        from islands16n import reserve
        result['paired_reserve'] = reserve(records,front,axes)
    result['recommendation'] = alternatives(result)
    result['ranges'] = {axis:[min(records[k]['metrics'][axis] for k in front),
                              max(records[k]['metrics'][axis] for k in front)] for axis in axes} if front else {}
    result['seconds'] = perf_counter()-start
    save(out/'joint.json',result)
    return result


def response(out,result,selection=1):
    choices = alternatives(result,selection)
    for item in choices:
        k = item['id']
        row = result['records'][k]
        saved = result['exports'].get(k) or export(out,k)
        require(saved['board']==k+'.kicad_pcb' and file_hash(out/saved['board'])==saved['sha'],'stale export')
        item.update(layout=row['layout'],controller=row['model']['card']['mpn'],
                    board=saved['board'],sha=saved['sha'])
        if 'duty' in row:
            from profile17b import describe
            item['profile'] = describe(row['duty'])
    assumptions = read(out/'input.json')['assumptions']
    if any('cache_hit' in x for x in result['records'].values()):
        assumptions = dict(assumptions,external_control=dict(
            coupling='Two-sheet electrostatic approximation, 0.125 mm, er 4.2, AC-grounded unmodeled nets',
            noise_V='RMS equivalent differential input. Replay first harmonic at fs and fs +/- target crossover.',
            phase_deg='Minimum averaged unity-gain margin below Nyquist. No sampled-data guarantee.',
            loss='Adds divider and compensation losses after electrothermal iteration. No internal gate charge.',
            unknown='Magnetic pickup, package, common ground impedance, controller PSRR and nonlinear response',
            verification='Refine close decisions and correlate with hardware. See per-case external arrays.'))
    if any('radius' in x for x in result['records'].values()):
        assumptions['external_control'].update(
            coupling='Local core refinement, exterior air, lower divider return FEM and modal magnetic pickup',
            timing='Idealized current ramp, clipping and phase sweep. No measured internal comparator model.',
            uncertainty='Retain overlapping mesh and comparator intervals. Empirical, not certified bounds.',
            unknown='Package closure, upper sense loop, controller rejection, nonlinear feedback and blanking')
    if any('pitch_mm' in x for x in result['records'].values()):
        assumptions['external_control'].update(coupling='Polygon-integrated boundary flux, two core slabs and graded air',
            heating='Projected broadband Joule heating. Confirm close decisions with all diffusion modes.',
            refinement='0.48 mm exploration, 0.30 mm promotions or 0.24 mm for overlapping host-policy ranks. Test additional pitches for mesh aliasing.')
    return dict(status=result['status'],scope=result['scope'],release=False,
                site_fronts=result.get('site_fronts',{}),axes=result['axes'],front_count=len(result['front']),verified_count=len(result['ranked']),
                ranges=result['ranges'],choices=choices,
                coverage=dict(evaluated=len(result['records']),untested_models=len(result['untested_models']),
                              direct_cases='stressed and nominal for verified candidates'),
                assumptions=assumptions,
                evidence=['joint.json','ledger.json','pilots.json','policy.json','input.json']+
                         (['packet.json'] if (out/'packet.json').exists() else []))


if __name__=='__main__':
    folder,rail,budget,batch,workers = sys.argv[1:6]
    spec = dict(SPECS['boost'],topology='auto') if rail=='auto' else SPECS[rail]
    search(spec,Path(folder),budget=int(budget),batch=int(batch),workers=int(workers))
