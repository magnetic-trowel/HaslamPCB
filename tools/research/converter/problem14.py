# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compile reviewed buck templates for a specific rail. No numerical dependencies."""
from copy import deepcopy
from dataclasses import dataclass,asdict
from math import isclose
from kit13 import digest
from catalog13 import compile_card,curve,require


@dataclass(frozen=True)
class Point:
    vin_V: float
    output_V: float
    current_A: float
    upper_ohm: float
    lower_ohm: float
    ambient_C: float
    source_ohm: float
    source_H: float


@dataclass(frozen=True)
class Problem:
    source: str
    load: str
    return_ref: str
    lines: tuple
    command_V: float
    rated_A: float
    conditions: tuple
    ambient_C: float = 25
    source_ohm: float = .045
    source_H: float = 5e-9
    mode: str = 'synchronous CCM'
    objectives: tuple = ('loss_W','ripple_V','max_C','headroom_A')

    @classmethod
    def parse(cls,request):
        req = {k:x['value'] for k,x in request['requirements'].items()}
        require(req.get('topology') in ('buck','single_nonisolated_synchronous_buck'),'unsupported topology')
        require('vin_V' in req and 'vout_nominal_V' in req,'missing rail')
        lo,hi = req['vin_V']
        vo = req['vout_nominal_V']
        require(0<vo<lo<=hi,'buck requires positive output below minimum input')
        rated = req.get('current_out_A',req.get('power_out_W',0)/vo)
        require(rated>0,'positive rated load required')
        cases = set()
        for row in request['scenarios'].values():
            current = row.get('current_A',row.get('power_W',0)/vo)
            if current==0 and any('standby_A' in x and x.get('vin_V',row['vin_V'])==row['vin_V'] for x in request.get('operating_profile',())):
                cases.add((row['vin_V'],rated))
                continue
            require(0<current and (current<=rated or isclose(current,rated)),'load outside full-load envelope')
            if not isclose(current,rated) and any(isclose(current*vo,x['power_W']) and
                    x.get('vin_V',row['vin_V'])==row['vin_V'] for x in request.get('operating_profile',())):
                cases.add((row['vin_V'],rated))
                continue
            cases.add((row['vin_V'],rated if isclose(current,rated) else current))
        mid = (lo+hi)/2
        cases.update((v,rated) for v in (lo,mid,hi))
        source,target = (next(k for k,v in request['ports'].items() if v['direction']==side)
                         for side in ('input','output'))
        return cls(source,target,request['ports'][source]['return_ref'],(lo,hi),vo,rated,
                   tuple(sorted(cases,key=lambda x:(abs(x[0]-mid),x))))


# E96 significands. Keep exact legacy networks when they already realize the command.
E96 = (100,102,105,107,110,113,115,118,121,124,127,130,133,137,140,143,147,150,154,158,
       162,165,169,174,178,182,187,191,196,200,205,210,215,221,226,232,237,243,249,255,
       261,267,274,280,287,294,301,309,316,324,332,340,348,357,365,374,383,392,402,412,
       422,432,442,453,464,475,487,499,511,523,536,549,562,576,590,604,619,634,649,665,
       681,698,715,732,750,768,787,806,825,845,866,887,909,931,953,976)
OHMS = tuple(x*d for d in (1,10,100,1000) for x in E96)


def resistor(p,r):
    p.update(ohm=r,value=f'{r:g}R')


def divider(p,ic,ref,vo):
    from bisect import bisect_left
    top = ['R1','R2'] if ic else ['R1']
    bottom = p['R3' if ic else 'R2']
    lower = bottom['ohm']
    target = (vo/ref-1)*lower
    require(target>0,'divider requires output above reference')
    if not isclose(sum(p[k]['ohm'] for k in top),target):
        if ic:
            def pairs():
                for a in OHMS:
                    j = bisect_left(OHMS,target-a)
                    for b in OHMS[max(0,j-1):j+1]:
                        if a>=b:
                            yield abs(a+b-target),b,a
            _,b,a = min(pairs())
            resistor(p['R1'],a)
            resistor(p['R2'],b)
        else:
            # Preserve the known compensation network's lower resistor.
            resistor(p['R1'],min(OHMS,key=lambda x:abs(x-target)))
    upper = sum(p[k]['ohm'] for k in top)
    return upper,lower,ref*(1+upper/lower)


def plan(problem,c,db,lib,*,option_index=0):
    app = compile_card(c,db['networks'][c['family']],lib,db['components'])
    c = app['controller'] = deepcopy(c)
    p = app['parts']
    ic = c['family']=='integrated'
    lo,hi = problem.lines
    require(c['recommended_V'][0]<=lo and hi<=c['recommended_V'][1],'recommended input range')
    require(ic or hi<=15,'discrete Qoss model ends at 15 V')
    require(not ic or problem.rated_A<=c['rated_A'],'continuous output current rating')
    require(ic or lo-.0264>=c['recommended_V'][0],'startup bias drop')
    upper,lower,vo = divider(p,ic,c['feedback_V'][1],problem.command_V)
    if isclose(vo,problem.command_V,rel_tol=1e-14):
        vo = problem.command_V
    require(vo<lo and (not ic or c['output_V'][0]<=vo<=c['output_V'][1]),'unrealizable output')
    cap_in,cap_out = (db['components'][p[k]['mpn']] for k in ('C1','C6'))
    curve(cap_in['bias_V_fraction'],hi)
    cout = curve(cap_out['bias_V_fraction'],vo)*cap_out['nominal_uF']
    top = p['R7']['ohm']
    def en(r):
        return lo*r/(top+r), (hi+c['en_pullup_uA']*1e-6*top)*r/(top+r)
    def ok(r):
        a,b = en(r)
        return c['en_V'][0]<=a and b<=c['en_V'][1]
    bottom = p['R8']['ohm']
    if not ok(bottom):
        candidates = [r for r in OHMS if ok(r)]
        require(candidates,'no enable divider')
        bottom = min(candidates,key=lambda x:abs(x-bottom))
        resistor(p['R8'],bottom)
    app['enabled_typical_max_line_V'] = en(bottom)[1]
    cases = [Point(v,vo,i,upper,lower,problem.ambient_C,problem.source_ohm,problem.source_H) for v,i in problem.conditions]
    options = c.get('power_stages',[dict(clock_kHz=c['clock_kHz'],inductor=p['L1']['mpn'])])
    trials = []
    for option in options:
        mag = db['components'][option['inductor']]
        freq = option['clock_kHz']
        reasons = set()
        for x in cases:
            i = x.current_A
            drop = curve_drop(mag,i)
            L = mag['nominal_uH']*1e-6*(1-drop)
            duty = vo/x.vin_V
            peak = i+vo*(1-duty)/(2*L*.8*freq[0]*1000)
            valley = i-vo*(1-duty)/(2*L*1.2*freq[-1]*1000)
            if peak>mag['typical_drop_fraction_by_A'][-1][0]:
                reasons.add('magnetic coverage')
            if 2*i<=vo*(1-duty)/(L*.8*freq[0]*1000):
                reasons.add('CCM boundary')
            if ic:
                if peak>=c['high_min_A'] or valley>=c['low_min_A']:
                    reasons.add('current limit')
                if min(duty/c['pulse_ns'][0],(1-duty)/c['pulse_ns'][1])<freq[-1]*1e-6:
                    reasons.add('pulse width')
            else:
                # DC alone is a lower bound on replica peak. Check the
                # actual filtered ripple during the switching solve.
                if i>=(.99*p['R11']['ohm']*9.5e-6-.005)/(.001*mag['dcr_mohm'][1]):
                    reasons.add('sense trip')
        trials.append(dict(option=option,reasons=sorted(reasons)))
    good = [t['option'] for t in trials if not t['reasons']]
    require(good,'no supported CCM stage '+str([t['reasons'] for t in trials]))
    require(0<=option_index<len(good),'unavailable stage')
    selected = good[option_index]
    mag = db['components'][selected['inductor']]
    c['clock_kHz'] = selected['clock_kHz']
    if ic:
        rt = c['pinout']['RT']
        p['U1']['pins'][rt] = selected['rt']
        if selected['rt']:
            p['U1'].pop('open_pins',None)
        require(p['L1']['package']==mag['package'],'magnetic package')
        p['L1'].update(mpn=selected['inductor'],value=mag['nominal'],H=mag['nominal_uH']*1e-6,
                       dcr_ohm=mag['dcr_mohm'][0]*.001)
        # Only apply published LC guidance at its named setpoint.
        limits = c.get('output_bank_minima',[])
        bound = next((r['uF'] for r in limits if r['clock_kHz']==c['clock_kHz'][1]
                      and isclose(vo,r['output_V'])),None)
        if bound is None and not isclose(vo,lib['domain']['vout_nominal_V']):
            c.pop('min_effective_uF',None)
        elif bound is not None:
            c['min_effective_uF'] = bound
    if c.get('min_effective_uF'):
        require(cout*sum(q['mpn']==p['C6']['mpn'] and set(q['pins'].values())=={'OUT','GND'} for q in p.values())>=c['min_effective_uF'],
                'insufficient nominal effective output capacitance')
    app.update(selected=selected,cases=cases,magnet=mag,trials=trials,command_V=problem.command_V,
               output_V=vo,problem=asdict(problem))
    return app


def curve_drop(mag,current):
    points = mag['typical_drop_fraction_by_A']
    require(0<current<=points[-1][0],'outside magnetic characterization')
    for (a,b),(c,d) in zip(points,points[1:]):
        if current<=c:
            return b+(current-a)*(d-b)/(c-a)


def graph(app,nets,revision):
    c = app['controller']
    return dict(problem=app['problem'],conditions=[asdict(x) for x in app['cases']],
                switches=app['switches'],events=['high','dead','low','dead'],
                stack=app['stack'],setting=app['selected'],
                coverage={'steady_CCM':True,'transient':False,'hardware':False,
                          'stability':'unresolved' if c['family']=='integrated' else 'averaged Type III'},

                terminals=nets,clock_kHz=c['clock_kHz'],trials=app['trials'],
                contacts=[k for k in app['parts'] if k[0] in 'QLUC' and app['parts'][k]['mpn']],
                scenario_sha256=digest([revision,app['problem'],app['parts'],c,app['stack'],app['builds']]))
