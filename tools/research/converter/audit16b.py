# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind comparison of two operating-point solvers on the same saved buck copper."""
from itertools import combinations,product
from collections import Counter
import csv
import numpy as np
from audit14b import brute
from buck16b import AXES,read,save,restore,require,file_hash


def summary(values):
    a = list(values)
    return dict(count=len(a),max=float(max(a)),median=float(np.median(a)),
                p95=float(np.percentile(a,95))) if a else None


def evaluate(data,model):
    if 'error' in data:
        return None,[]
    rows = data['rows']
    app = model['app']
    from replay13 import decode,Inputs
    expected = {(i,c.label,p.vin_V,p.current_A) for i,build in enumerate(app['builds'])
                for c in decode(build,Inputs())[1] for p in app['cases']}
    index = {(i,r['card'],r['vin'],r['current_A']):r for i,r in rows}
    require(len(index)==len(rows)==len(expected) and expected==index.keys(),'missing or repeated scenario')
    # Reconstruct the measured output from amplifier KCL. Each voltage is
    # evaluated at the converged duty, local copper temperature and load.
    for (i,_,v,amps),row in index.items():
        R = np.array(data['fields'][str(i)]['sense'])*(1+.00393*(row['cu_C']-20))
        p = next(x for x in app['cases'] if x.vin_V==v and x.current_A==amps)
        ref = p.output_V/(1+p.upper_ohm/p.lower_ohm)
        # Solve for the divider current from the upper side instead.
        current = (row['output_V']-ref-(R[0,:2]+R[1,:2]) @ [amps*row['duty'],amps])/(
                   p.upper_ohm+R[0,2]+R[1,2])
        local,top,bottom = R @ [amps*row['duty'],amps,current]
        row['feedback_KCL_V'] = abs(bottom+current*p.lower_ohm-ref-local)
        require(row['feedback_KCL_V']<1e-8,'inconsistent sense drop')
    if any(r['reasons'] for r in index.values()):
        return index,[]
    d = model['choice']
    if d.integrated:
        return index,['']
    good = []
    for series,shunt in product((820,1000,1200),(68,100)):
        key = '-'.join([*d.key.split('-')[:-3],str(series),str(shunt),d.sense])
        loops = [r['loops'][key] for r in index.values()]
        if all(x['crossings']==1 and x['phase_deg']>0 and
               (x['gain_dB'] is None or x['gain_dB']>0) for x in loops):
            good.append(f'-{series}-{shunt}')
    return index,good


def extrema(index,target):
    return tuple(max(abs(r['output_V']-target) if k=='regulation_V' else
                     -r[k] if k=='headroom_A' else r[k] for r in index.values()) for k in AXES)


def direction(a,b,pairs):
    counts = {k:Counter() for k in AXES}
    for x,y in pairs:
        for j,k in enumerate(AXES):
            diff = b[x][j]-b[y][j]
            pred = a[x][j]-a[y][j]
            counts[k]['ties' if not diff else 'correct' if diff*pred>0 else 'reversed_or_tied'] += 1
    return counts


def fronts(approx,exact):
    result = {}
    for d in range(2,len(AXES)+1):
        x,y = set(brute(approx,d)),set(brute(exact,d))
        result[str(d)] = dict(control=sorted(y),recovered=len(x&y),missed=sorted(y-x),extra=sorted(x-y))
    return result


def cut_test(path,model):
    """Remove each land from fabricated polygons. No router track labels needed."""
    import shapely as sh
    from fab11 import shape_board
    from replay13 import decode,Inputs
    from kelvin16b import groups
    count = 0
    for build in model['app']['builds']:
        process = decode(build,Inputs())[0]
        _,cu,pads,holes,_,_ = shape_board(path,process)
        for target,leaves in groups(model['choice'].integrated).items():
            net,land = pads[target]
            front = cu[net,'F.Cu']
            back = cu.get((net,'B.Cu'),sh.Polygon())
            # A power terminal must exist on the far side of every cut.
            others = [pad for pin,(n,pad) in pads.items() if n==net and pin!=target and pin not in leaves]
            require(others and all(pads[x][0]==net for x in leaves),'invalid test pins')
            for cut in (False,True):
                top = list(sh.get_parts(front.difference(land) if cut else front))
                pieces = top+list(sh.get_parts(back))
                graph = [set() for _ in pieces]
                for n,x,y,_ in holes:
                    if n!=net:
                        continue
                    nodes = {i for i,g in enumerate(pieces) if g.covers(sh.Point(x,y))}
                    require(len(nodes)==2,'missing via connection')
                    for i in nodes:
                        graph[i].update(nodes)
                for pin in leaves:
                    seen = {i for i,g in enumerate(top) if g.intersects(pads[pin][1])}
                    require(seen,'missing sense terminal')
                    todo = list(seen)
                    while todo:
                        adjacent = graph[todo.pop()]-seen
                        todo.extend(adjacent)
                        seen.update(adjacent)
                    active = [top[i] for i in seen if i<len(top)]
                    require(any(g.intersects(land) for g in active),'sense open at land '+target)
                    hits = [any(g.intersects(p) for g in active) for p in others]
                    require(not any(hits) if cut else all(hits),'power bypass or open '+target)
                    count += int(cut)
    return count


def verify_cuts(out,n,model,r):
    dest = out/(n+'.cuts')
    from kit13 import digest
    stamp = digest([r['sha'],model['app']['builds'],model['choice'].integrated])
    if dest.exists():
        record = read(dest)
        require(record['stamp']==stamp,'stale isolation check')
        return record['checks']
    checks = cut_test(out/(n+'.kicad_pcb'),model)
    save(dest,dict(stamp=stamp,checks=checks))
    return checks


def audit(out):
    h,models = restore(out)
    schedule = read(out/'screen.json')
    report = read(out/'joint.json')
    require(set(schedule['direct']).isdisjoint(schedule['deferred']) and
            set(schedule['names'])==set(schedule['direct']+schedule['deferred']),'incomplete schedule')
    require(tuple(schedule['axes'])==AXES,'expected default objectives')
    names = schedule['names']
    fast,cold,approx,exact,records = {},{},{},{},{}
    fields,stages,classes = Counter(),Counter(),Counter()
    retries = {}
    paired_seconds = []
    model_errors = {}
    errors = {k:[] for k in (*AXES[:-1],'output_V','efficiency','copper_W')}
    probes,residuals,load_drifts,diagnostics = [],[],[],[]
    failures = Counter()
    timing = Counter()
    cuts = 0
    for n in names:
        r = records[n] = read(out/(n+'.route'))
        require(file_hash(out/(n+'.kicad_pcb'))==r['sha'],'layout changed')
        model = models[r['model']]
        cuts += verify_cuts(out,n,model,r)
        timing['routing_success_s'] += r['route_s']
        target = model['app']['command_V']
        x,y = (read(out/(n+'.'+suffix)) for suffix in ('fast','cold'))
        require(x['stamp']==y['stamp'],'different applications')
        if 'first_error' in x or 'first_error' in y:
            retries[n] = [x.get('first_error'),y.get('first_error')]
        timing['fast_s'] += x['seconds']
        timing['full_s'] += y['seconds']
        if n in schedule['direct']:
            timing['recheck_s'] += y['seconds']
        stages[r['model']] += 1
        classes[model['choice'].stage] += 1
        a,va = evaluate(x,model)
        b,vb = evaluate(y,model)
        if va:
            fast[n] = extrema(a,target)
            approx.update({n+suffix:fast[n] for suffix in va})
        if vb:
            cold[n] = extrema(b,target)
            exact.update({n+suffix:cold[n] for suffix in vb})
        if a is None or b is None:
            failures[str((x.get('error'),y.get('error')))] += 1
            continue
        paired_seconds.append(y['seconds']/x['seconds'])
        for i,item in y['fields'].items():
            require(item['cycles']==item['modes'],'incomplete reference')
            fields['cycles'] += item['cycles']
            fields['reduced'] += x['fields'][i]['modes']
            probes.append(float(np.max(np.abs(np.array(item['sense'])-x['fields'][i]['sense']))))
        for k,row in b.items():
            for axis in errors:
                error = abs(a[k][axis]-row[axis])
                require(np.isfinite(error),'nonfinite corner comparison')
                errors[axis].append(error)
                family = model_errors.setdefault(model['choice'].stage,Counter())
                family[axis] = max(family[axis],error)
            residuals.append(row['feedback_KCL_V'])
            full = (k[0],k[1],k[2],model['app']['problem']['rated_A'])
            if full in a and k!=full:
                load_drifts.append((row,b[full],a[k],a[full]))
        diagnostics.append((n,len(a)))
    selected = {k:tuple((-1 if axis=='headroom_A' else 1)*r['metrics'][axis] for axis in AXES)
                for k,r in report['records'].items() if r['status']=='eligible'}
    require(selected=={k:v for k,v in exact.items() if k.split('-')[0] in schedule['direct']},
            'direct aggregation or eligibility mismatch')
    require(set(report['front'])==set(report['exports']),'incomplete exports')
    for entry in report['exports'].values():
        require(file_hash(out/entry['board'])==entry['sha'],'stale exported copper')
    common = sorted(fast.keys()&cold.keys())
    changes = [(n,records[n]['parent']) for n in common if records[n]['parent'] in common]
    load = {}
    for axis in errors:
        counts = Counter()
        for lo,hi,l,h in load_drifts:
            d = hi[axis]-lo[axis]
            counts['ties' if not d else 'correct' if d*(h[axis]-l[axis])>0 else 'reversed_or_tied'] += 1
        load[axis] = counts
    with (out/'ledger.csv').open('w',newline='') as stream:
        w = csv.writer(stream,lineterminator='\n')
        w.writerow(['name','model','parent','stack','width','copper','sense_mm','promoted',
                   *[p+k for p in ('reduced_','cold_') for k in AXES]])
        for n,r in records.items():
            w.writerow([n,r['model'],r['parent'],r['stack'],r['width'],r['copper'],sum(r['sense_mm'].values()),
                        n in schedule['direct'],*[v if j!=3 or v is None else -v for values in (fast,cold)
                                                for j,v in enumerate(values.get(n,[None]*len(AXES)))]])
    timing['routing_failed_s'] = sum(read(p)['seconds'] for p in out.glob('*.failed'))
    results = dict(isolation_checks=cuts,attempts=schedule['attempts'],unique_copper=len({x['copper'] for x in records.values()}),
        placements=len({str(sorted(x['pos'].items())) for x in records.values()}),
        models=stages,families=classes,stacks=Counter(x['stack'] for x in records.values()),
        widths=sorted({x['width'] for x in records.values()}),pours=sum(bool(x['radius'] or x['half'] and
                     not models[x['model']]['choice'].integrated) for x in records.values()),
        cases=sum(n for _,n in diagnostics),matched=len(diagnostics),failures=failures,
        eligible_by_stage=Counter(models[records[n]['model']]['choice'].stage for n in cold),
        eligible=len(cold),eligible_assignments=len(exact),common=len(common),fields=fields,
        false_positive=sorted(set(fast)-set(cold)),false_negative=sorted(set(cold)-set(fast)),
        retries=retries,paired_speedup=summary(paired_seconds),max_by_stage=model_errors,
        corner_errors={k:summary(v) for k,v in errors.items()},
        output_error_V=summary(v[-1] for v in cold.values()),
        transfer_ohm=summary(probes),feedback_residual_V=summary(residuals),
        directions=direction(fast,cold,combinations(common,2)),changes=direction(fast,cold,changes),
        load_changes=load,promoted=len(schedule['direct']),times=timing,
        fast_fronts=fronts(fast,cold),verified_fronts=fronts(selected,exact),
        assignment_fronts=fronts(approx,exact),
        selected_layouts=fronts({n:cold[n] for n in schedule['direct'] if n in cold},cold),
        published_missed=sorted(set(brute(exact,5))-set(report['front'])),
        published_extra=sorted(set(report['front'])-set(brute(exact,5))))
    save(out/'audit.json',results)
    require(not results['false_positive'] and not results['false_negative'],'eligibility mismatch')
    require(not results['published_missed'] and not results['published_extra'],'published frontier mismatch')
    for key in ('fast_fronts','verified_fronts','selected_layouts','assignment_fronts'):
        require(all(not f['missed'] and not f['extra'] for f in results[key].values()),key+' mismatch')
    return results
