# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of an NTC thermistor that measures a temperature (class `ntc`).

    python -m haslam.parts.ntc MPN --t 60 [--v 3.3 --pull 10000]
    python -m haslam.parts.ntc MPN --ohm 3000

    resistance(record, t_C)           # ohm, from the table of the record or, without one, from its B value
    temperature(record, ohm)          # the other way
    spread_K(record, t_C)             # K: what the tolerances of resistance and B value make of the reading, added

Between two rows of the table ln R is linear in 1/T, which is what a B value says; outside the table the command stops. Without a table B holds best
between its own two temperatures, and the command says that it used it.
"""
import argparse
import math
import sys

from . import library as partlib
from . import refuse

ZERO = 273.15
inverse = lambda t_C:1/(t_C+ZERO)


def constant(record):
    """(kelvin, name of the B value): that with the wider span first."""
    for k in ('b25_85_K','b25_50_K'):
        if k in record['params']:
            return record['params'][k]['typ'],k
    raise ValueError(f"{record['mpn']}: the record gives neither a table nor a B value")


def table(record):
    c = record.get('curves',{}).get('resistance_vs_temperature')
    return c and [(t,r*1e3) for t,r in c['points']]


def resistance(record,t_C):
    for k in ('temperature_min_C','temperature_max_C'):
        refuse.within(record,'a temperature',t_C,k,'C')
    points = table(record)
    if not points:
        return record['params']['resistance_ohm']['typ']*math.exp(constant(record)[0]*(inverse(t_C)-inverse(25)))
    if not points[0][0]<=t_C<=points[-1][0]:
        raise ValueError(f"{record['mpn']}: {t_C:g} C is outside the table, {points[0][0]:g} to {points[-1][0]:g} C")
    (a,ra),(b,rb) = next((p,q) for p,q in zip(points,points[1:]) if t_C<=q[0])
    return ra*(rb/ra)**((inverse(t_C)-inverse(a))/(inverse(b)-inverse(a)))


def temperature(record,ohm):
    points = table(record)
    if not points:
        t = 1/(inverse(25)+math.log(ohm/record['params']['resistance_ohm']['typ'])/constant(record)[0])-ZERO
        resistance(record,t)                                    # refuses what is outside the operating range
        return t
    if not points[-1][1]<=ohm<=points[0][1]:
        raise ValueError(f"{record['mpn']}: {ohm:g} ohm is outside the table, {points[-1][1]:g} to {points[0][1]:g} ohm")
    (a,ra),(b,rb) = next((p,q) for p,q in zip(points,points[1:]) if ohm>=q[1])
    return 1/(inverse(a)+math.log(ohm/ra)/math.log(rb/ra)*(inverse(b)-inverse(a)))-ZERO


def slope(record,t_C):
    """Relative change of the resistance per kelvin at t_C."""
    lo,hi = max(t_C-1,-ZERO+1),t_C+1
    points = table(record)
    if points:
        lo,hi = max(lo,points[0][0]),min(hi,points[-1][0])
        return math.log(resistance(record,hi)/resistance(record,lo))/(hi-lo)
    return -constant(record)[0]*inverse(t_C)**2


def spread_K(record,t_C):
    """(low, high) of the reading minus the temperature, K, the worst signs added."""
    p = record['params']
    if 'resistance_tolerance_pct' not in p or 'b_tolerance_pct' not in p:
        raise ValueError(f"{record['mpn']}: the record lacks the tolerance of the resistance or of B")
    b = p[p['b_tolerance_pct']['cond']]['typ']
    curve = b*p['b_tolerance_pct']['max']/100*abs(inverse(t_C)-inverse(25))          # of ln R
    lo,hi = (math.log(1+p['resistance_tolerance_pct'][k]/100) for k in ('min','max'))
    s = abs(slope(record,t_C))
    return -(hi+curve)/s,-(lo-curve)/s                                              # more resistance reads as colder


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    which = ap.add_mutually_exclusive_group(required=True)
    which.add_argument('--t',type=float,help='its temperature, C')
    which.add_argument('--ohm',type=float,help='its resistance, ohm')
    ap.add_argument('--v',type=float,help='supply of a divider with the thermistor to ground, V')
    ap.add_argument('--pull',type=float,help='and the resistor to that supply, ohm')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'ntc'/partlib.filename(a.mpn))
    if (a.v is None)!=(a.pull is None) or min(x for x in (a.v,a.pull,a.ohm,1) if x is not None)<=0:
        raise ValueError('a resistance above 0, and --v with --pull, both above 0')
    t = a.t if a.ohm is None else temperature(r,a.ohm)
    ohm = resistance(r,t)
    print(f"{ohm:.5g} ohm at {t:.4g} C, {slope(r,t):+.2%} per K, from "+('the table' if table(r) else '{1} = {0:g} K'.format(*constant(r))))
    try:
        print('a nominal reading is off by {:+.2f} to {:+.2f} K from the tolerances'.format(*spread_K(r,t)))
    except ValueError as e:
        print(e)
    if a.v is not None:
        i = a.v/(a.pull+ohm)
        text = f'{i*ohm:.4g} V, {i*1e6:.3g} uA, {i*i*ohm*1e3:.3g} mW'
        if 'dissipation_mW_K' in r['params']:
            d = r['params']['dissipation_mW_K']
            text += f", warms itself by {i*i*ohm*1e3/d.get('typ',d.get('min')):.2g} K"
        print(text)


if __name__=='__main__':
    sys.exit(main())
