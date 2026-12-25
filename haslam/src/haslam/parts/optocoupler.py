# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use an optocoupler record (class `optocoupler`): transfer ratio, the resistors around it, the pole of isolated feedback, a logic input drive.

    python -m haslam.parts.optocoupler MPN [--current 1] [--ta -40 85] [--feedback 12 2.5 0.5] [--pullup 5 4700] [--crossover 2000]
                                           [--drive 3.3 0.4 --resistor 330 --tol 5]

    ctr(record, i_mA, ta)                     # range of the transfer ratio at an input current and over temperature, percent
    feedback(record, vout, vka, ic_mA, ta)    # largest resistor before the diode that still pulls ic_mA out of the transistor
    saturated(record, i_mA, vcc, r_ohm, ta)   # does the transistor pull the resistor to its saturation voltage
    lag(record, f_Hz)                         # phase lag of the published pole at f_Hz, degrees
    drive(record, vdrive, r_ohm, vol, tol)    # diode current of a logic type against its threshold and its rating

The published range is of new parts: the ageing of the diode is in no record, and every result says so in `not_covered`. Currents in mA, resistors
in ohm. The grade is guaranteed at one diode current and 25 C (`guaranteed`); elsewhere the curves of one typical part scale it, as an estimate, and
without them the point is refused, as is a current, a voltage or a temperature outside the record.
"""
import argparse
import math
import re
import sys

from . import library as partlib
from . import refuse
from .charger import typ

AGEING = 'ageing of the diode'


def ends(record,key,low='min',high='max'):
    v = record['params'][key]
    return v.get(low,v.get('typ',v.get(high))),v.get(high,v.get('typ',v.get(low)))


def relative(record,curve,x,at):
    """The curve at x over its value at `at`; None without the curve or outside of it. A digitized end may miss a printed one by 2 % of it."""
    c = record.get('curves',{}).get(curve)
    if c is None:
        return None
    lo,hi = c['points'][0][0],c['points'][-1][0]
    if not all(lo-.02*abs(lo)<=v<=hi+.02*abs(hi) for v in (x,at)):
        return None
    x,at = (min(max(v,lo),hi) for v in (x,at))
    return partlib.interpolate(record,curve,x)/partlib.interpolate(record,curve,at)


def ctr(record,i_mA=None,ta=(25.,25.)):
    """Range in percent. It is the guarantee of the grade (guaranteed=True) at ctr_at_mA and 25 C, or over the temperatures of ctr_hot_pct.
    Elsewhere the curves of one typical part scale it and nothing is guaranteed; without the curve the point is refused."""
    P = record['params']
    if 'ctr_pct' not in P:
        raise ValueError(f"{record['mpn']}: a logic output has a threshold current, no transfer ratio")
    at = typ(record,'ctr_at_mA')
    i = i_mA or at
    refuse.within(record,'a diode current',i,'input_abs_max_mA','mA')
    for t in ta:
        refuse.ambient(record,t)
    here,room = math.isclose(i,at),tuple(ta)==(25.,25.)
    hot = P.get('ctr_hot_pct')
    span = hot and re.search(r'(-?\d+) to (-?\d+) C',hot['cond'])
    if here and not room and span and float(span[1])<=min(ta) and max(ta)<=float(span[2]):
        return dict(min_pct=hot.get('min'),max_pct=hot.get('max'),guaranteed=True,not_covered=[AGEING])
    v = P['ctr_pct']
    said = f"{record['mpn']}: the range of {v.get('min',0):g} to {v['max']:g} %" if 'max' in v else f"{record['mpn']}: the ratio of at least {v['min']:g} %"
    k = 1. if here else relative(record,'ctr_vs_current',i,at)
    if k is None:
        raise ValueError(f'{said} is guaranteed at {at:g} mA only, and the record has no curve that reaches {i:g} mA')
    scale = [1.,1.]
    if not room:
        c = record.get('curves',{}).get('ctr_vs_temperature')
        s = [relative(record,'ctr_vs_temperature',x,25.) for x in [ta[0],ta[1]]+[x for x,_ in (c['points'] if c else []) if ta[0]<x<ta[1]]]
        if None in s:
            raise ValueError(f'{said} is guaranteed at 25 C only, and the record has no curve from {ta[0]:g} to {ta[1]:g} C')
        scale = [min(s),max(s)]
    lo,hi = v.get('min'),v.get('max')
    return dict(min_pct=None if lo is None else lo*k*scale[0],max_pct=None if hi is None else hi*k*scale[1],guaranteed=here and room,not_covered=[AGEING])


def feedback(record,vout,vka,ic_mA,ta=(25.,25.),bias_mA=0.):
    """Largest resistor between the output and the diode, with a shunt reference (lowest cathode voltage vka) below the diode, for a collector
    current of ic_mA. bias_mA: current of the reference that flows past the diode through the same resistor. It lets the diode have ctr_at_mA,
    where the grade guarantees its ratio; a larger one, for the current the curve asks for, is `estimated_ohm` (None without the curve)."""
    refuse.within(record,'a collector current',ic_mA,'collector_max_mA','mA')
    at = typ(record,'ctr_at_mA')
    x = ctr(record,None,ta)
    if x['min_pct'] is None:
        raise ValueError(f"{record['mpn']}: no lowest transfer ratio in the record")
    if ic_mA>at*x['min_pct']/100:
        raise ValueError(f"{record['mpn']}: {ic_mA:g} mA is refused, {at:g} mA in the diode give at least {at*x['min_pct']/100:.3g} mA")
    vf = ends(record,'input_vf_V')[1]
    head = vout-vf-vka
    if head<=0:
        raise ValueError(f'{vout:g} V leaves no voltage for the resistor above {vf:g} V of the diode and {vka:g} V of the reference')
    i = at
    try:
        for _ in range(80):                                                    # the ratio depends on the current it asks for
            j = 100*ic_mA/ctr(record,i,ta)['min_pct']
            if math.isclose(i,j,rel_tol=1e-9):
                break
            i = math.sqrt(i*j)
    except ValueError:                                                         # no curve that reaches so far
        i = None
    return dict(highest_ohm=head/(at+bias_mA)*1e3,input_mA=at,ctr_pct=x['min_pct'],guaranteed=x['guaranteed'],
                estimated_ohm=None if i is None else head/(i+bias_mA)*1e3,estimated_mA=i,not_covered=x['not_covered'])


def saturated(record,i_mA,vcc,r_ohm,ta=(25.,25.)):
    """Current the resistor needs and the least the transistor sinks. Below its saturation voltage the ratio falls: the margin should be 2 or more."""
    refuse.within(record,'a collector supply',vcc,'vceo_V','V')
    v = ctr(record,i_mA,ta)
    low = ends(record,'vce_sat_V')[1]
    need = (vcc-low)/r_ohm*1e3
    refuse.within(record,'a collector current',need,'collector_max_mA','mA')
    have = None if v['min_pct'] is None else i_mA*v['min_pct']/100
    return dict(need_mA=need,least_mA=have,margin=None if have is None else have/need,guaranteed=v['guaranteed'],not_covered=v['not_covered'])


def lag(record,f_Hz):
    """Degrees of one pole at the cut-off frequency of the sheet: that of its load resistor. A larger resistor lowers it, more collector current raises it."""
    fc = typ(record,'bandwidth_kHz')
    if fc is None:
        return None
    return math.degrees(math.atan(f_Hz/(fc*1e3)))


def drive(record,vdrive,r_ohm,vol=0.,tol_pct=0.):
    """Diode current over the spread of the forward voltage and the resistor, for a logic type."""
    if 'input_threshold_mA' not in record['params']:
        raise ValueError(f"{record['mpn']}: no threshold current in the record")
    vlo,vhi = ends(record,'input_vf_V')
    lo,hi = ((vdrive-vol-v)/(r_ohm*(1+s*tol_pct/100))*1e3 for v,s in ((vhi,1),(vlo,-1)))
    refuse.within(record,'a diode current',hi,'input_abs_max_mA','mA')
    on = ends(record,'input_threshold_mA')[1]
    return dict(least_mA=lo,most_mA=hi,threshold_mA=on,margin=lo/on,ok=lo>on,not_covered=[AGEING])


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    for k in ('current','crossover','resistor','tol'):
        ap.add_argument('--'+k,type=float)
    ap.add_argument('--ta',type=float,nargs=2,default=(25.,25.))
    ap.add_argument('--feedback',type=float,nargs=3,metavar=('VOUT','VKA','IC_MA'))
    ap.add_argument('--pullup',type=float,nargs=2,metavar=('VCC','OHM'))
    ap.add_argument('--drive',type=float,nargs=2,metavar=('V','VOL'))
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'optocoupler'/partlib.filename(a.mpn))
    said = set()

    def tell(line,x):
        print(line+('' if x.get('guaranteed',True) else ' (NOT guaranteed: the grade scaled by the curves of a typical part)'))
        said.update('not covered: '+m for m in x['not_covered'])
    say = lambda v,f='.0f':'?' if v is None else format(v,f)
    if 'ctr_pct' in r['params']:
        x = ctr(r,a.current,a.ta)
        tell(f"transfer ratio {say(x['min_pct'])} to {say(x['max_pct'])} % at {a.current or typ(r,'ctr_at_mA'):g} mA, {a.ta[0]:g} to {a.ta[1]:g} C",x)
    if a.feedback:
        x = feedback(r,*a.feedback,ta=a.ta)
        tell(f"diode resistor at most {x['highest_ohm']:.0f} ohm: {x['input_mA']:.2f} mA at {x['ctr_pct']:.0f} %",x)
        if x['estimated_ohm']:
            print(f"by the curve of a typical part {x['estimated_ohm']:.0f} ohm would do: {x['estimated_mA']:.2f} mA, NOT guaranteed")
    if a.pullup:
        x = saturated(r,a.current or typ(r,'ctr_at_mA'),*a.pullup,ta=a.ta)
        tell(f"the resistor needs {x['need_mA']:.2f} mA, the transistor sinks at least {say(x['least_mA'],'.2f')} mA: margin {say(x['margin'],'.1f')}",x)
    if a.crossover:
        v = lag(r,a.crossover)
        print('phase lag unknown: the record has no bandwidth' if v is None else f"phase lag {v:.1f} degrees at {a.crossover:g} Hz ({r['params']['bandwidth_kHz']['cond']})")
    if a.drive:
        if not a.resistor:
            ap.error('--drive needs --resistor')
        x = drive(r,a.drive[0],a.resistor,a.drive[1],a.tol or 0.)
        tell(f"diode {x['least_mA']:.2f} to {x['most_mA']:.2f} mA, threshold {x['threshold_mA']:g} mA: margin {x['margin']:.2f}, {'ok' if x['ok'] else 'NOT ok'}",x)
    for s in sorted(said):
        print(s)


if __name__=='__main__':
    sys.exit(main())
