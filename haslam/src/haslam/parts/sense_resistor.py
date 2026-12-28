# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of a current-sense resistor (class `sense_resistor`).

    python -m haslam.parts.sense_resistor MPN --i 20 [--t 85] [--didt 50]

    allowed(record, t_C)              # W at the air or terminal temperature t_C, by the straight derating of the sheet
    error(record, t_C, i_A)           # {'tolerance_pct', 'drift_pct', 'emf_pct'}: (low, high) of the reading, against the value at 25 C

t_C is the temperature of the place that the rating is given for: the air (`ambient`) or the terminals (`terminal`). The error takes the resistor at
t_C, so what it warms itself comes on top. Its thermal voltage counts for each kelvin between the two ends (--dt), which a symmetric layout keeps near 0.
"""
import argparse
import sys

from . import library as partlib
from . import refuse


def place(record):
    """Where the temperature of the power rating is taken: ambient or terminal."""
    return record['params']['power_at_C']['cond'].split(',')[0].split()[0]


def allowed(record,t_C):
    p = record['params']
    refuse.within(record,'a temperature',t_C,'temperature_max_C','C')
    refuse.within(record,'a temperature',t_C,'temperature_min_C','C')
    full,at = p['pd_W']['max'],p['power_at_C']['max']
    if t_C<=at:
        return full
    if 'power_zero_C' not in p:
        raise ValueError(f"{record['mpn']}: the record gives no power above {at:g} C")
    zero = p['power_zero_C']['max']
    return max(full*(zero-t_C)/(zero-at),0.)


def error(record,t_C,i_A,dt_K=0.):
    """Percent of the reading, (low, high) by cause; a cause the record does not hold is left out."""
    p,out = record['params'],{}
    if 'resistance_tolerance_pct' in p:
        out['tolerance_pct'] = p['resistance_tolerance_pct']['min'],p['resistance_tolerance_pct']['max']
    if 'tempco_ppm_C' in p:
        out['drift_pct'] = tuple(sorted(p['tempco_ppm_C'][k]*(t_C-25)*1e-4 for k in ('min','max')))
    if dt_K and 'emf_uV_C' in p:
        v = abs(p['emf_uV_C'].get('max',p['emf_uV_C'].get('typ'))*dt_K)/(i_A*p['resistance_mohm']['typ']*1e3)*100
        out['emf_pct'] = -v,v
    return out


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--i',type=float,required=True,help='current, A (r.m.s. for the power)')
    ap.add_argument('--t',type=float,default=25.,help='temperature of the air or the terminals, C')
    ap.add_argument('--dt',type=float,default=0.,help='kelvin between the two ends')
    ap.add_argument('--didt',type=float,help='slope of the current, A/us')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'sense_resistor'/partlib.filename(a.mpn))
    if a.i<=0:
        raise ValueError('a current above 0')
    mohm = r['params']['resistance_mohm']['typ']
    watt,may = a.i**2*mohm/1e3,allowed(r,a.t)
    print(f"{a.i*mohm:.4g} mV, {watt:.3g} W of {may:.3g} W at {a.t:g} C {place(r)}{'' if watt<=may else ' ABOVE THE LIMIT'}")
    causes = error(r,a.t,a.i,a.dt)
    print('error '+', '.join(f'{k[:-4]} {lo:+.2f} to {hi:+.2f} %' for k,(lo,hi) in causes.items())
          +f"; together {sum(x for x,_ in causes.values()):+.2f} to {sum(x for _,x in causes.values()):+.2f} %")
    if a.didt is not None:
        nh = r['params'].get('esl_nH')
        if not nh:
            raise ValueError(f"{r['mpn']}: the record gives no inductance")
        mv = a.didt*nh.get('max',nh.get('typ'))
        print(f"{mv:.3g} mV across {nh.get('max',nh.get('typ')):g} nH at {a.didt:g} A/us, {mv/(a.i*mohm):.1%} of the signal")


if __name__=='__main__':
    sys.exit(main())
