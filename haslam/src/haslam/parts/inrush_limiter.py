# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of an NTC inrush current limiter (class `inrush_limiter`).

    python -m haslam.parts.inrush_limiter MPN --v 230 --uf 220 --i 1.5 --ta 50

    peak(record, v_V)                 # A (nominal, with the least cold resistance) when the mains is switched on at its crest, thermistor at 25 C
    capacitance(record, v_V)          # uF that it may charge at this mains voltage, as printed for the next higher one
    allowed(record, ta_C)             # (A, basis): continuous current in air of this temperature, by the derating the sheet prints
    loss(record, i_A)                 # (W, exact): by the measured hot resistance, or the loss at imax_A, which no lower current reaches

The peak counts the thermistor alone: wiring, rectifier and the ESR of the capacitor lower it. A limiter that is still hot from the last run lets far more
through; time_constant_s says how fast it cools.
"""
import argparse
import math
import re
import sys

from . import library as partlib
from . import refuse


def peak(record,v_V):
    p = record['params']
    cold = p['resistance_ohm']['typ']
    return tuple(math.sqrt(2)*v_V/r for r in (cold,cold*(1+p.get('resistance_tolerance_pct',{'min':0})['min']/100)))


def capacitance(record,v_V):
    """The printed value at the next higher voltage: energy alone does not scale it (a TDK P27 takes half of C V^2 at 280 V of what it takes at 240 V)."""
    p = record['params']
    if 'cload_max_uF' not in p:
        raise ValueError(f"{record['mpn']}: the record gives no largest capacitance")
    printed = record.get('curves',{}).get('cload_vs_voltage',{}).get('points') or [[p['cload_at_V']['typ'],p['cload_max_uF']['max']]]
    if v_V>printed[-1][0]:
        raise ValueError(f"{record['mpn']}: the largest capacitance is given up to {printed[-1][0]:g} V, not at {v_V:g} V")
    return next(c for v,c in printed if v>=v_V)


def allowed(record,ta_C):
    """imax_A holds up to the air temperature its cond names; above that only by imax_vs_temperature."""
    for key in ('temperature_min_C','temperature_max_C'):
        refuse.within(record,'an ambient temperature',ta_C,key,'C')
    p,c = record['params']['imax_A'],record.get('curves',{}).get('imax_vs_temperature')
    if c:
        if ta_C>c['points'][-1][0]:
            raise ValueError(f"{record['mpn']}: the derating of the record ends at {c['points'][-1][0]:g} C")
        return partlib.interpolate(record,'imax_vs_temperature',max(ta_C,c['points'][0][0])),f"derated for {ta_C:g} C" if ta_C>c['points'][0][0] else p['cond']
    top = re.search(r'(-?\d+) C$',p['cond'])
    if not top or ta_C>float(top[1]):
        raise ValueError(f"{record['mpn']}: imax_A holds for {p['cond']}; the record has no derating for {ta_C:g} C")
    return p['max'],p['cond']


def loss(record,i_A):
    p,points = record['params'],record.get('curves',{}).get('resistance_vs_current',{}).get('points')
    if points and points[0][0]<=i_A<=points[-1][0]:
        return i_A**2*partlib.interpolate(record,'resistance_vs_current',i_A,logx=True,logy=True),True
    return p['imax_A']['max']**2*p['r_hot_ohm']['typ'],i_A==p['imax_A']['max']


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--v',type=float,required=True,help='mains voltage, V r.m.s.')
    ap.add_argument('--uf',type=float,help='capacitance behind the rectifier, uF')
    ap.add_argument('--i',type=float,help='continuous current, A r.m.s.')
    ap.add_argument('--ta',type=float,help='temperature of the air, C; without it the current limit is that of the condition of imax_A')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'inrush_limiter'/partlib.filename(a.mpn))
    if min(x for x in (a.v,a.uf,a.i,1) if x is not None)<=0:
        raise ValueError('a voltage, capacitance and current above 0')
    print('at most {:.3g} A at switch-on, {:.3g} A with the least resistance, from 25 C'.format(*peak(r,a.v)))
    if a.uf is not None:
        may = capacitance(r,a.v)
        print(f"{a.uf:g} uF of {may:.4g} uF at {a.v:g} V{'' if a.uf<=may else ' ABOVE THE LIMIT'}")
    if a.i is not None:
        p = r['params']
        watt,exact = loss(r,a.i)
        may,why = (p['imax_A']['max'],p['imax_A']['cond']) if a.ta is None else allowed(r,a.ta)
        print(f"{a.i:g} A of {may:.3g} A ({why}){'' if a.i<=may else ' ABOVE THE LIMIT'}")
        if a.i<=may:
            d = p.get('dissipation_mW_K',{})
            d = d.get('typ',d.get('min'))
            print(('' if exact else 'at most ')+f'{watt:.3g} W'+(f', about {watt*1e3/d:.0f} K above the air' if d else ''))


if __name__=='__main__':
    sys.exit(main())
