# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Isolated error-amplifier exercise. Ideal peak commands and pulse skipping.
Constant-current load steps are a diagnostic separate from steady time weights.
"""
from math import exp,expm1,pi
from flyback18 import point,pulse
from catalog13 import require


def transient(job,d,v,ctr,zero_Hz,*,step_s=.003,energy=False,gain_scale=1.):
    m,r = job['model'],job['request']
    w = d['winding']
    n,L,leak = w['ratio'],w['L_H'],w['leak_H']
    clock,clamp = d['clock_Hz'],d['clamp_V']
    vo = r['vout_V']
    low = min(x['power_W'] for x in r['profile'])
    high = r['rated_W']
    cap = m['capacitors']['output_uF']*1e-6
    fb,c,diode = m['feedback'],m['controller'],m['diode']
    rp,ron = w['rp'],c['ron_ohm']
    rs = n*n*(w['rs']+diode['rd_ohm'])
    def reached(t):
        return -v*expm1(-t*(rp+ron)/(L+leak))/(rp+ron)
    floor = max(c['min_peak_A'],reached(c['min_on_ns']*1e-9))
    ceiling = min(c['max_peak_A'],m['core']['B_limit_T']/w['flux_T_A'],reached(c['max_duty']/clock))
    start = point(m,d,v,vo,low)
    command = start['peak_A']*start['frequency_Hz']/clock
    # Alternative control variable is requested pulse energy divided by
    # a fixed reference peak. No measurement or advance knowledge of load.
    ref = point(m,d,v,vo,high)['peak_A']
    if energy:
        command *= start['peak_A']/ref
    maximum = ceiling**2/ref if energy else ceiling
    # The receiver pole and one-clock decision delay are explicit.
    gain = ctr*fb['gain_A_V']*gain_scale
    integral = command
    lag = exp(-2*pi*fb['pole_Hz']/clock)
    error = density = 0.
    voltage = vo
    length = round(step_s*clock)
    require(length>1 and floor<=ceiling,'unavailable controller range')
    skipped = limited = 0
    worst_peak = worst_sec = 0.
    values = []
    for i in range(3*length):
        power = high if length<=i<2*length else low
        density += min(1.,command*ref/floor**2 if energy else command/floor)
        charge = 0.
        saturated = False
        if density>=1:
            density -= 1
            peak = min(ceiling,max(floor,(command*ref)**.5 if energy else command))
            def fire(ip):
                return pulse(ip,v,n*(voltage+diode['forward_V']),clamp,rp,rs,ron,L,leak,10)
            event = fire(peak)
            if sum(event[:3])*clock>=1:
                # Reset-aware current limiting. A cycle cannot start on
                # top of a conducting secondary.
                left,right = floor,peak
                for _ in range(24):
                    mid = (left+right)/2
                    if sum(fire(mid)[:3])*clock>=1:
                        right = mid
                    else:
                        left = mid
                peak = left
                event = fire(peak)
                require(sum(event[:3])*clock<1,'minimum pulse cannot reset')
                limited += 1
                saturated = True
            charge = n*event[7]
            worst_peak = max(worst_peak,peak)
            worst_sec = max(worst_sec,n*event[9])
        else:
            skipped += 1
        desired = integral+gain*error
        if not (error>0 and (saturated or desired>maximum) or error<0 and desired<0):
            integral += 2*pi*zero_Hz*gain*error/clock
        command = max(0.,min(maximum,desired))
        error = lag*error+(1-lag)*(vo-voltage)
        voltage += (charge-(power/vo+fb['sense_mA']*.001)/clock)/cap
        require(0<voltage and n*(voltage+diode['forward_V'])<clamp,'lost regulation or clamp headroom')
        values.append(voltage)
    tail = max(1,length//10)
    steady = [abs(sum(values[j-tail:j])/tail-vo) for j in (2*length,3*length)]
    return dict(vin_V=v,ctr=ctr,zero_Hz=zero_Hz,step_s=step_s,energy=energy,gain_scale=gain_scale,min_V=min(values),max_V=max(values),
                tail_error_V=max(steady),skipped=skipped,reset_limited=limited,cycles=len(values),
                peak_A=worst_peak,rectifier_peak_A=worst_sec,
                within_peak_limits=worst_sec<=diode['peak_A'])


def diagnose(job,d):
    """Keep the controller diagnostic outside the layout objectives."""
    fb = job['model']['feedback']
    cases = []
    for zero in (fb['pole_Hz']/100,fb['pole_Hz']/50,fb['pole_Hz']/20):
        for v in job['request']['vin_V']:
            for ctr in (fb['ctr_low'],fb['ctr_high']):
                try:
                    cases.append(transient(job,d,v,ctr,zero))
                except (ArithmeticError,ValueError) as exc:
                    cases.append(dict(vin_V=v,ctr=ctr,zero_Hz=zero,unresolved=str(exc)))
    return dict(cases=cases,scope='Diagnostic PI family, current steps, stiff input. Excludes PCB impedance, '
                'ESR ripple, nonlinear isolator dynamics, startup, faults and device delays.')


def optimize(job,d):
    from pareto10 import prune
    from itertools import product
    settings = []
    scores = {}
    fb = job['model']['feedback']
    ref = job['request']['vout_V']
    for energy,scale,division in product((False,True),(1.,2.,4.,8.,16.),(100,50,20)):
        zero = fb['pole_Hz']/division
        cases = []
        for v,ctr in product(job['request']['vin_V'],(fb['ctr_low'],fb['ctr_high'])):
            try:
                cases.append(transient(job,d,v,ctr,zero,energy=energy,gain_scale=scale))
            except (ArithmeticError,ValueError) as exc:
                cases.append(dict(vin_V=v,ctr=ctr,unresolved=str(exc)))
        i = len(settings)
        settings.append(dict(control='energy' if energy else 'peak',gain=fb['gain_A_V']*scale,
                             zero_Hz=zero,cases=cases))
        if all(x.get('within_peak_limits') for x in cases):
            scores[i] = [max(ref-x['min_V'] for x in cases),max(x['max_V']-ref for x in cases),
                         max(x['tail_error_V'] for x in cases)]
            settings[i]['metrics'] = scores[i]
    front = sorted(prune(scores),key=lambda k:(max(scores[k]),sum(scores[k]),k))
    leader = settings[front[0]] if front else None
    return dict(front=front,settings=settings,recommended=leader,
                criteria=['sag_V','overshoot_V','tail_error_V'],eligible=len(scores),
                scope='Isolated PI receiver surrogate at two line and two CTR endpoints. '
                '3 ms per load step. Stiff supply and nominal capacitance, no board drops, '
                'nonlinear isolation delay, ESR ripple, startup or fault model.')
