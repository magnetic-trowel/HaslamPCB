# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of a light-emitting diode (class `led`): the load of an LED driver.

    python -m haslam.parts.led MPN --ma 10 [--t 60] [--colour red]          forward voltage, dynamic resistance, power, junction temperature
    python -m haslam.parts.led MPN --v 5 --r 330 [--t 60] [--colour red]    the same at the current through a series resistor
    python -m haslam.parts.led MPN --spice [--colour red]                   a SPICE subcircuit

    forward(record, i_A, t_C, colour)       # (V, basis)
    resistance(record, i_A, colour)         # ohm: slope of the typical curve
    limited(record, v_V, r_ohm, t_C, colour)  # A through a resistor from a supply
    allowed(record, t_C, colour)            # mA that the derating curve allows at an ambient temperature; up to 25 C the rating will do; None where the record says nothing

The forward voltage is that of a typical part at 25 C (or at vf_at_C, where a power LED is sorted hot), moved by the temperature coefficient where the record has one, and never read beyond the ends of
the curve. The table of the record says how far a part may lie from it (vf_V). The subcircuit fits VF = n.VT.ln(1 + I/IS) + I.RS to the curve, prints its largest
error and has no breakdown: the reverse voltage of an LED is a limit, not a clamp.
"""
import argparse
from math import exp,log
import sys

from . import library as partlib
from . import refuse

VT25 = 298.15/11604.518
nominal = lambda p:p.get('typ',p.get('max',p.get('min')))


def chip(record,colour=None):
    """The colour asked for, or that of a record of one chip."""
    if colour is None and len(record['chips'])>1 or colour is not None and colour not in record['chips']:
        raise ValueError(f"{record['mpn']}: name one of its colours: {', '.join(record['chips'])}")
    return colour or next(iter(record['chips']))


def fact(record,part,key,colour):
    """A param or curve of one chip: under its colour, else the one that holds for each chip; None when absent."""
    have = record.get(part,{})
    return have.get(f'{colour}_{key}',have.get(key))


def curve(record,colour):
    c = fact(record,'curves','vf_vs_if',colour)
    if c is None:
        raise ValueError(f"{record['mpn']}: the record gives no curve of forward voltage")
    return c['points']


def warm(record,colour):
    """C at which the forward voltage of the record holds: 25, or the junction temperature vf_at_C of a power LED that is sorted hot."""
    return nominal(fact(record,'params','vf_at_C',colour) or {'typ':25.})


def forward(record,i_A,t_C=25.,colour=None):
    colour = chip(record,colour)
    points = curve(record,colour)
    if not points[0][0]<=i_A<=points[-1][0]:
        raise ValueError(f"{record['mpn']}: {i_A*1e3:g} mA is outside its curve, {points[0][0]*1e3:g} to {points[-1][0]*1e3:g} mA")
    v = partlib.interpolate({'curves':{'c':{'points':points}}},'c',i_A,logx=True)
    slope,at = fact(record,'params','vf_tempco_mV_K',colour),warm(record,colour)
    if slope:
        return v+nominal(slope)*1e-3*(t_C-at),f'typical curve and {nominal(slope):g} mV/K'
    return v,f'typical curve at {at:g} C'+('' if t_C==at else ', no temperature coefficient in the record')


def resistance(record,i_A,colour=None):
    """dV/dI over a fifth to either side of the current, within the curve. A figure is read to about half a percent of its height: a slope is no better than that."""
    points = curve(record,chip(record,colour))
    lo,hi = max(points[0][0],i_A/1.2),min(points[-1][0],i_A*1.2)
    return (forward(record,hi,25,colour)[0]-forward(record,lo,25,colour)[0])/(hi-lo)


def limited(record,v_V,r_ohm,t_C=25.,colour=None):
    if r_ohm<0:
        raise ValueError(f'a resistance of {r_ohm:g} ohm is refused')
    points = curve(record,chip(record,colour))
    lo,hi = points[0][0],points[-1][0]
    rest = lambda i:v_V-i*r_ohm-forward(record,i,t_C,colour)[0]
    if rest(lo)<0:
        raise ValueError(f"{record['mpn']}: {v_V:g} V drives less than the {lo*1e3:g} mA where its curve starts")
    if rest(hi)>0:
        raise ValueError(f"{record['mpn']}: {v_V:g} V and {r_ohm:g} ohm drive more than the {hi*1e3:g} mA where its curve ends")
    for _ in range(60):
        mid = (lo+hi)/2
        lo,hi = (mid,hi) if rest(mid)>0 else (lo,mid)
    return lo


def allowed(record,t_C,colour=None):
    colour = chip(record,colour)
    rated,c = fact(record,'params','if_max_mA',colour),fact(record,'curves','if_max_vs_temperature',colour)
    if c is None:                                                                       # the rating is one at 25 C: it says nothing about a warmer place
        return nominal(rated) if rated and t_C<=25 else None
    points = c['points']
    if t_C>points[-1][0]:                                                               # the figure ends here: that is no statement about what lies beyond
        return None
    drawn = partlib.interpolate({'curves':{'c':c}},'c',max(t_C,points[0][0]))
    return min(nominal(rated),drawn) if rated else drawn


def fit(points):
    """(IS A, N, RS ohm, largest error V) of a diode with a series resistor, least squares over 40 currents of equal ratio."""
    a,b = points[0][0],points[-1][0]
    rows = []
    for k in range(40):
        i = min(b,a*(b/a)**(k/39))
        rows.append((i,partlib.interpolate({'curves':{'c':{'points':points}}},'c',i,logx=True)))
    def solve(terms):
        """Weights of the terms by the normal equations."""
        n = len(terms)
        m = [[sum(f(i)*g(i) for i,_ in rows) for g in terms]+[sum(f(i)*v for i,v in rows)] for f in terms]
        for p in range(n):
            q = max(range(p,n),key=lambda r:abs(m[r][p]))
            m[p],m[q] = m[q],m[p]
            for r in range(n):
                if r!=p:
                    w = m[r][p]/m[p][p]
                    m[r] = [x-w*y for x,y in zip(m[r],m[p])]
        return [m[p][n]/m[p][p] for p in range(n)]
    one = lambda i:1.
    const,slope,rs = solve([one,log,lambda i:i])
    if rs<0:                                                                            # a curve without a bend: no series resistance to be seen
        (const,slope),rs = solve([one,log]),0.
    if slope<=0:                                                                        # a straight line: a voltage and a resistor
        slope = VT25
        const,rs = solve([one,lambda i:i])
        const -= slope*log(b)
    start = exp(-const/slope)
    model = lambda i:slope*log(1+i/start)+i*rs
    return start,slope/VT25,rs,max(abs(model(i)-v) for i,v in rows)


def spice(record,colour=None):
    colour = chip(record,colour)
    points = curve(record,colour)
    start,n,rs,error = fit(points)
    shift = max(0.,n*VT25*log(1e-20/start))                                             # ngspice raises a saturation current below 1e-28 A: a source takes that part
    start *= exp(shift/(n*VT25))
    cj,tc = (fact(record,'params',k,colour) for k in ('cj_pF','vf_tempco_mV_K'))
    name = ''.join(x if x.isalnum() else '_' for x in record['mpn'])+(f'_{colour}' if len(record['chips'])>1 else '')
    return '\n'.join([f"* {record['mpn']}, {colour}: typical part, fitted from {points[0][0]*1e3:g} to {points[-1][0]*1e3:g} mA, largest error {error*1e3:.0f} mV",
                      '* no breakdown; '+(f'capacitance {nominal(cj):g} pF ({cj["cond"]}), held constant' if cj else 'no capacitance in the record')
                      +('' if tc else '; no temperature coefficient in the record'),
                      f'.subckt {name} a k',
                      f'Bt a x V = {shift:.5g}{nominal(tc)*1e-3 if tc else 0:+g}*(temper-{warm(record,colour):g})',
                      'D1 x k led temp=25',
                      *([f'C1 a k {nominal(cj):g}p'] if cj else []),
                      f'.model led D(IS={start:.5g} N={n:.5g} RS={rs:.5g} TNOM=25)',
                      '.ends'])


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--colour',help='chip of a part with several')
    ap.add_argument('--ma',type=float,help='current, mA')
    ap.add_argument('--v',type=float,help='supply, V, with --r')
    ap.add_argument('--r',type=float,help='series resistor, ohm')
    ap.add_argument('--t',type=float,default=25.,help='ambient temperature, C')
    ap.add_argument('--spice',action='store_true')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'led'/partlib.filename(a.mpn))
    colour = chip(r,a.colour)
    if a.spice:
        print(spice(r,colour))
        return 0
    if (a.ma is None)==(a.v is None) or (a.v is None)!=(a.r is None):
        raise ValueError('either --ma, or --v with --r')
    p = r['params']
    for key in ('temperature_min_C','temperature_max_C'):
        refuse.within(r,'an ambient temperature',a.t,key,'C')
    i = limited(r,a.v,a.r,a.t,colour) if a.ma is None else a.ma*1e-3
    v,basis = forward(r,i,a.t,colour)
    may,rated,line = allowed(r,a.t,colour),fact(r,'params','if_max_mA',colour),fact(r,'curves','if_max_vs_temperature',colour)
    table = fact(r,'params','vf_V',colour)
    at = fact(r,'params','vf_at_mA',colour)
    print(f"{colour}: {i*1e3:.3g} mA, {v:.3g} V ({basis}), {resistance(r,i,colour):.3g} ohm dynamic, {i*v*1e3:.3g} mW")
    if table and at:
        print('table: '+'/'.join(f'{k} {table[k]:g}' for k in ('min','typ','max') if k in table)+f" V at {nominal(at):g} mA")
    if may is None:
        says = f'the current allowed at {a.t:g} C is not given in the record'
        if rated and line is None:
            says += f": the rating of {nominal(rated):g} mA is for 25 C{'' if rated['cond']=='25 C' else ' at most ('+rated['cond']+')'}, and the record holds no derating line"
        if rated and i*1e3>nominal(rated)*1.0001:
            says += '; the current is ABOVE THE RATING'
        print(says)
    else:
        print(f'{may:.3g} mA allowed at {a.t:g} C'+('' if i*1e3<=may*1.0001 else ' ABOVE THE RATING')+(f" ({line['cond']})" if line else ''))
    power = fact(r,'params','pd_W',colour)
    if power and i*v>nominal(power)*1.0001:
        print(f'{i*v*1e3:.3g} mW are ABOVE THE RATING of {nominal(power)*1e3:g} mW ({power["cond"]})')
    theta = fact(r,'params','theta_ja_K_W',colour)
    if theta:
        tj = a.t+i*v*nominal(theta)
        print(f'junction {tj:.0f} C{refuse.hot(r,tj)} with {nominal(theta):g} K/W ({theta["cond"]})')
    return 0


if __name__=='__main__':
    sys.exit(main())
