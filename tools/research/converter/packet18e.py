# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""First-pulse reachability and two limiting allocations of measured residual energy."""
from math import exp,cos,sin,sqrt,atan2,log
from scipy.optimize import brentq


def trip(v,o,i,r,L,target,C=10e-6,esr=.006):
    # Vc(0)=o, iL(0)=0. During high-side conduction the load draws constant i.
    a = (r+esr)/(2*L)
    delta = 1/(L*C)-a*a
    slope = (v-o+esr*i)/L
    if delta>0:
        w = sqrt(delta)
        b = (slope-a*i)/w
        def current(t):
            return i+exp(-a*t)*(b*sin(w*t)-i*cos(w*t))
        tmax = atan2(slope,a*b-i*w)/w
    elif delta==0:
        b = slope-a*i
        if b<=0:
            return dict(trip_s=None,headroom_A=i-target,crest_s=None)
        def current(t):
            return i+exp(-a*t)*(b*t-i)
        tmax = slope/(a*b)
    else:
        w = sqrt(-delta)
        slow,fast = -1/(L*C*(a+w)),-a-w
        b = (slope+i*fast)/(2*w)
        if b<=0:
            return dict(trip_s=None,headroom_A=i-target,crest_s=None)
        def current(t):
            return i+b*exp(slow*t)-(b+i)*exp(fast*t)
        tmax = log((b+i)*fast/(b*slow))/(2*w)
    margin = current(tmax)-target
    t = brentq(lambda t:current(t)-target,0,tmax,xtol=1e-15) if margin>=0 else None
    return dict(trip_s=t,headroom_A=margin,crest_s=tmax)


def minimum_capacitance(d,ref,target):
    """Required effective output capacitance for first-pulse reset over the modeled states."""
    def margin(u):
        return min(trip(r['v'],r['o'],r['amps']+ref/180000,r['rh'],r['inductance_H'],
                        target,C=u*1e-6)['headroom_A'] for r in d['states'])
    if any((r['v']-r['o']+.006*(r['amps']+ref/180000))/(r['rh']+.006)<=target
           for r in d['states']):
        return None
    hi = 10.
    for _ in range(48):
        if margin(hi)>=0:
            return brentq(margin,1e-6,hi)
        hi *= 2
    raise ValueError('cannot bracket capacitance')


def split(residual,rate,reference,base_rate,eta,amp):
    # Fixed charge per wake vs one wake per event. At the reference both
    # explain exactly the same data. A 50:50 partition is diagnostic only.
    event = residual*rate/base_rate
    wake_rate = min(rate,base_rate)
    wake = residual*wake_rate/base_rate
    readback = 1.8*amp*(1/(eta-.0441)-1)
    upper = max(0.,readback-reference)*max(rate/base_rate,1.)
    return dict(event_only_W=event,wake_only_W=wake,wake_rate_Hz=wake_rate,
                event_J=.5*residual/base_rate,wake_J=.5*residual/base_rate,
                mixed_W=.5*(event+wake),upper_W=upper)
