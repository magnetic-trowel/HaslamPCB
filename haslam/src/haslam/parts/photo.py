# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of a photodiode or a phototransistor (classes `photodiode` and `phototransistor`) under a light, with a load resistor.

    python -m haslam.parts.photo MPN (--lux 200 | --irradiance 0.5 [--nm 850]) [--supply 3.3 --load 10000] [--t 25]

    light_current(record, lux=, irradiance=, nm=)   # {min, typ, max} in uA: the current of the record in proportion to the light
    sensitivity(record, nm)                         # relative to the current of the record at its own wavelength, from sensitivity_vs_wavelength
    dark_current(record, t_C)                       # {typ, max} in nA; the largest value stands for its own temperature only
    dissipation(currents_A, supply_V, load_ohm)     # W, the largest in the part over a range of currents through the load
    capacitance(record, bias_V)                     # pF between the terminals; cj_vs_vr of a photodiode, else the value without bias

--lux is light of the lamp the record names, mostly illuminant A at 2856 K: under a white LED or in daylight a silicon part without a filter gives much less
current at the same illuminance, because most of what it sees of illuminant A is infrared. The supply drives the part through the load. The corner frequency is that of the
capacitance and the load alone; a phototransistor is slower than that.
"""
import argparse
from math import pi
import sys

from . import library as partlib
from . import refuse

nominal = lambda p:p.get('typ',p.get('max',p.get('min')))


def need(record,part,key):
    if key not in record.get(part,{}):
        raise ValueError(f"{record['mpn']}: the record gives no {key}")
    return record[part][key]


def sensitivity(record,nm):
    at = nominal(need(record,'params','photocurrent_at_nm'))
    if nm==at:
        return 1.
    need(record,'curves','sensitivity_vs_wavelength')
    read = lambda x:partlib.interpolate(record,'sensitivity_vs_wavelength',x)
    return read(nm)/read(at)


def light_current(record,*,lux=None,irradiance=None,nm=None):
    if (lux is None)==(irradiance is None):
        raise ValueError('one of illuminance and irradiance')
    if lux is not None:
        p,at,factor = need(record,'params','photocurrent_visible_uA'),need(record,'params','photocurrent_visible_at_lx'),lux
    else:
        p,at = need(record,'params','photocurrent_uA'),need(record,'params','photocurrent_at_mW_cm2')
        factor = irradiance*(1 if nm is None else sensitivity(record,nm))
    if not factor>=0:
        raise ValueError('a negative light is refused')
    return {n:p[n]*factor/nominal(at) for n in ('min','typ','max') if n in p}


def dissipation(currents_A,supply_V,load_ohm):
    """W in the part, the largest over the currents from the least to the greatest: half the supply across the load is the worst of all."""
    lo,hi = min(currents_A),max(currents_A)
    i = min(max(supply_V/2/load_ohm,lo),hi)
    return i*(supply_V-i*load_ohm)


def dark_current(record,t_C=25.):
    p = need(record,'params','dark_current_nA')
    if t_C==25:
        return {n:p[n] for n in ('typ','max') if n in p}
    refuse.within(record,'an ambient temperature',t_C,'temperature_min_C','C')
    refuse.within(record,'an ambient temperature',t_C,'temperature_max_C','C')
    need(record,'curves','dark_current_vs_temperature')
    return {'typ':partlib.interpolate(record,'dark_current_vs_temperature',t_C,logy=True)}


def capacitance(record,bias_V=0.):
    if record['class']=='phototransistor':
        return nominal(need(record,'params','cce_pF'))
    points = record.get('curves',{}).get('cj_vs_vr',{}).get('points')
    if not points or bias_V<points[0][0]:
        return nominal(need(record,'params','cj_pF'))                     # falls with the bias: too large, not too small
    return partlib.interpolate(record,'cj_vs_vr',min(bias_V,points[-1][0]),logx=points[0][0]>0)


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--lux',type=float,help='illuminance of the lamp the record names')
    ap.add_argument('--irradiance',type=float,help='mW/cm2')
    ap.add_argument('--nm',type=float,help='wavelength of the irradiance, default that of the record')
    ap.add_argument('--supply',type=float,help='V over the part and the load in series')
    ap.add_argument('--load',type=float,help='ohm')
    ap.add_argument('--t',type=float,default=25.,help='ambient temperature of the dark current, C')
    a = ap.parse_args(argv)
    r = next((partlib.load(p) for k in partlib.PHOTO_PINS if (p := partlib.ROOT/k/partlib.filename(a.mpn)).exists()),None)
    if r is None:
        raise ValueError(f'no such record: {a.mpn}')
    if a.nm is not None and a.irradiance is None:
        raise ValueError('a wavelength belongs to an irradiance')
    if (a.supply is None)!=(a.load is None):
        raise ValueError('a load and a supply belong together')
    diode = r['class']=='photodiode'
    if a.supply is not None:
        if not a.load>0 or not a.supply>0:
            raise ValueError('a load and a supply above zero')
        refuse.within(r,'a supply',a.supply,'vr_max_V' if diode else 'vceo_V','V')
    light,dark = light_current(r,lux=a.lux,irradiance=a.irradiance,nm=a.nm),dark_current(r,a.t)
    form = 'photocurrent_uA' if a.lux is None else 'photocurrent_visible_uA'
    show = lambda p,unit:', '.join(f'{n} {p[n]:.3g}' for n in ('min','typ','max') if n in p)+' '+unit
    print(f"light current {show(light,'uA')} ({r['params'][form]['cond']}; in proportion to the light)")
    print(f"dark current {show(dark,'nA')} at {a.t:g} C")
    if a.supply is not None:
        floor = 0. if diode else nominal(need(r,'params','vce_sat_V'))
        most = max(a.supply-floor,0.)/a.load*1e6                          # uA at which nothing but the floor is left across the part
        full = [n for n in light if light[n]>=most]
        print(f"across {a.load:g} ohm {show({n:min(i,most)*1e-6*a.load for n,i in light.items()},'V')} of {a.supply:g} V"+(f"; SATURATED at {', '.join(full)}" if full else ''))
        if not diode:
            largest = max(min(i,most) for i in light.values())*1e-3
            refuse.within(r,'a collector current',largest,'collector_max_mA','mA')
        heat,rated = dissipation([min(i,most)*1e-6 for i in light.values()],a.supply,a.load),r['params'].get('pd_W')
        if rated and heat>nominal(rated)*1.0001:
            print(f"{heat*1e3:.3g} mW are ABOVE THE RATING of {nominal(rated)*1e3:g} mW ({rated['cond']})")
        bias = max(a.supply-min(nominal(light),most)*1e-6*a.load,0.)
        if not diode and 'cce_pF' not in r['params']:
            print('corner frequency not given: the record has no cce_pF')
            return 0
        c = capacitance(r,bias)
        print(f"corner frequency {'' if diode else 'below '}{1/(2*pi*a.load*c*1e-12)/1e3:.3g} kHz with {c:.3g} pF{f' at {bias:.2g} V' if diode else ''} and the load alone")
    return 0


if __name__=='__main__':
    sys.exit(main())
