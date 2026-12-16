# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent M6 audit of the raw unprojected and screened runs."""
from collections import Counter
from dataclasses import replace
from itertools import product
import numpy as np
from coupon6 import Fixture
from optimize6 import rank,read,Limits


def oracle(records,limits):
    """Recompute the finite front without the optimizer or its aggregates."""
    ids = {route+'-'+''.join(pop) for pop in product('0AB',repeat=4)
           for route in ('thin','wide')}
    if set(records)!=ids:
        raise ValueError("control ID set")
    direct = {}
    decisions = {}
    for key in sorted(ids):
        item = records[key]
        if key.endswith('-0000'):
            if item['status']!='invalid':
                raise ArithmeticError("missing empty bank rejection")
            decisions[key] = 'invalid'
            continue
        if item['status']!='solved':
            raise ArithmeticError((key,item['status']))
        values = []
        margins = []
        for line in ('11','13','15'):
            r = item['points'][line]['full']
            m = r['metrics']
            parts = r['capacitors']
            # Copper plus all device losses in this one period. No harness.
            values.append((m[2]+sum(m[-len(parts)-2:]),
                           max(r['temperature_C'].values()),m[1]/limits.victim_scale_V))
            margins += [(limits.peak_C-values[-1][1],limits.guard_C),
                        (limits.peak_A-m[6],limits.guard_A),
                        (limits.switch_V-m[3],limits.guard_V),
                        (limits.ripple_V-m[4],limits.guard_ripple_V)]
            for i,p in enumerate(parts):
                output = p['ref'] in ('C6','C7')
                caprating = limits.out_rms_A if output else (
                    limits.a_rms_A if p['C']>2e-6 else limits.b_rms_A)
                margins.append((caprating-m[7+i],limits.guard_A))
                z = np.abs(r['R_ohm'][2+i])
                vmax = (3.32 if output else float(line))
                vmax += (z[0]+(0 if output else .045))*(5+m[0])/float(line)+z[-1]*5/3.32
                vmax += (m[7+i]+limits.guard_A)/500000/p['C']
                margins.append(((limits.out_V if output else limits.in_V)-vmax,limits.guard_V))
        if any(m < -u for m,u in margins):
            decisions[key] = 'infeasible'
        elif any(m < u for m,u in margins):
            decisions[key] = 'unresolved'
        else:
            decisions[key] = 'feasible'
            direct[key] = [*np.max(values,axis=0),key.count('A')*5+key.count('B')*2]
    # Independent all-pairs comparison on the full matrix.
    if not direct:
        return [],direct,decisions
    a = np.array(list(direct.values()))
    delta = a[:,None,:]-a[None,:,:]
    lost = np.any(np.all(delta>=0,axis=2)&np.any(delta>0,axis=2),axis=1)
    return [k for k,drop in zip(direct,lost) if not drop],direct,decisions


def verify(records,limits=Limits()):
    result = rank(records,limits)
    exact,values,status = oracle(records,limits)
    if exact!=result['frontier']:
        raise ArithmeticError("audited Pareto set mismatch")
    states = result['full']['rows']
    if status!={k:v['status'] for k,v in states.items()}:
        raise ArithmeticError("independent constraint mismatch")
    for k,x in values.items():
        np.testing.assert_allclose(states[k]['objectives'],x,rtol=1e-12,atol=1e-14)
    return result


def scenarios(result):
    """Bound membership over every assignment of the three guarded cases.

    This sensitivity experiment never changes the actual eligibility flags.
    """
    keys = sorted(result['incomplete'])
    if keys!=['wide-0B0B','wide-0BB0','wide-BB00'] or result['status']!='provisional':
        raise ArithmeticError("unexpected M6.5a uncertainty set")
    fronts = []
    for flags in product((False,True),repeat=len(keys)):
        admitted = {k for k,on in zip(keys,flags) if on}
        pair = []
        for tier in ('full','screen'):
            rows = result[tier]['rows']
            if any(rows[k]['status']!='unresolved' for k in keys):
                raise ArithmeticError("expected guarded cases")
            ids = sorted(k for k,v in rows.items() if v['status']=='feasible' or k in admitted)
            x = np.array([rows[k]['objectives'] for k in ids])
            lost = (np.all(x[:,None]>=x[None,:],axis=2)&np.any(x[:,None]>x[None,:],axis=2)).any(1)
            pair.append({k for k,drop in zip(ids,lost) if not drop})
        if pair[0]!=pair[1]:
            raise ArithmeticError(("conditional front mismatch",flags))
        fronts.append(pair[0])
    if sorted(set.union(*fronts))!=result['review']:
        raise ArithmeticError("review queue omitted or added a conditional member")
    print('conditional sizes',list(map(len,fronts)),'intersection',len(set.intersection(*fronts)),
          'union',len(set.union(*fronts)))


def audit(records):
    result = verify(records)
    raw = result['screen']
    exact = set(result['frontier'])
    provisional = set(raw['front'])
    print('decisions',Counter(r['status'] for r in result['full']['rows'].values()))
    print('full front',len(exact),sorted(exact))
    print('raw missed',sorted(exact-provisional),'raw extra',sorted(provisional-exact))
    scenarios(result)
    errors,temps,times = [],[],[]
    for route in ('thin','wide'):
        a = Fixture(route)
        for name,row in records.items():
            if not name.startswith(route) or row['status']!='solved':
                continue
            a.configure(name.split('-')[1])
            args = a.assembly[0]
            modes = len(args[0])-len(args[2])
            for point in row['points'].values():
                s,b = point['screen'],point['full']
                if b['modes']!=modes or s['modes']>=modes:
                    raise ArithmeticError("full control required")
                d = abs(np.array(s['metrics'])/b['metrics']-1)
                errors.append((float(max(d)),name,b['vin'],int(np.argmax(d))))
                temps.append(max(abs(s['temperature_C'][k]-t) for k,t in b['temperature_C'].items()))
                times.append([s['seconds'],b['seconds']])
    times = np.asarray(times)
    print('worst relative',max(errors),'max K',max(temps))
    print('median seconds',np.median(times,axis=0),'sum seconds',times.sum(axis=0))
    differences = [k for k,r in raw['rows'].items()
                   if r['status']!=result['full']['rows'][k]['status']]
    print('feasibility differences',differences)
    if exact!=provisional or differences:
        raise ArithmeticError("raw screen changed the M6 decisions")
    if len(times)!=480 or max(errors)[0]>=.01 or max(temps)>=.02 or np.min(times)<=0:
        raise ArithmeticError("control discrepancy")
    for limit in (0.,.0095,.011):
        test = verify(records,replace(Limits(),ripple_V=limit))
        print('ripple',limit,'front',len(test['frontier']),test['status'])
        if not limit and test['frontier']:
            raise ArithmeticError("fallback to infeasible candidate")
    return result


def cold(records,keys):
    """Whole thermal iteration from ambient without screen or mixing."""
    for key,vin in keys:
        route,pop = key.split('-')
        engine = Fixture(route)
        engine.configure(pop)
        ref = records[key]['points'][str(vin)]['full']
        screen = engine.point(float(vin),'screen')
        a = engine.point(float(vin),'full',plain=True)
        err = max(abs(np.array(a['metrics'])/ref['metrics']-1))
        delta = max(abs(a['temperature_C'][k]-t) for k,t in ref['temperature_C'].items())
        screen_err = max(abs(np.array(screen['metrics'])/a['metrics']-1))
        print('independent cold',key,vin,'screen/full seconds',screen['seconds'],a['seconds'],
              'iterations',a['iterations'],'screen relative',screen_err,
              'warm relative and K',err,delta,flush=True)
        if err>.0001 or delta>.005 or screen_err>=.01:
            raise ArithmeticError("direct warm start discrepancy")


if __name__=='__main__':
    import sys
    records = read(sys.argv[1])
    audit(records)
    if '--cold' in sys.argv:
        # Exclude import and JIT overhead from both cold thermal solves.
        warmup = Fixture('thin')
        warmup.configure('A000')
        warmup.point(11.,'screen')
        cold(records,[('thin-000A',11),('wide-AB0B',13),('wide-BBBB',15)])
