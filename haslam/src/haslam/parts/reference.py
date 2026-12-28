# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a voltage reference record (class `reference`): output with its divider, error budget, bias resistor, stability with a load capacitor.

    python -m haslam.parts.reference MPN [--r1 10000 --r2 10000] [--ta -40 85] [--swing 1] [--vin 4.5 5.5] [--load 0 2] [--cload 1 --current 5]

    output(record, r1, r2)                    # cathode voltage of an adjustable shunt with its divider
    budget(record, ta, swing, vin, iout)      # error by cause in percent of the output, sum and root of the sum of squares
    bias(record, vin, iout, vout)             # lowest and highest resistor between the supply and a shunt reference
    stable(record, cload_uF, i_mA, vka)       # True, False or None where the sheet does not say

ta, vin and iout are (lowest, highest); currents in mA, resistors in ohm. Maxima are used where the sheet has them, the typical value is named
in `assumed` otherwise. Nothing is guessed: a cause without a figure in the record is listed in `missing`.
A temperature outside the grade, an input or a load outside the record and a cathode current above its maximum are refused.
"""
import argparse
import math
import re
import sys

from . import library as partlib
from . import refuse
from .charger import typ

STABLE = {'vka_vref':None,'vka5V':5.,'vka10V':10.,'vka15V':15.}   # curves stable_current_vs_load_<key>: cathode voltage, None = at Vref


def shunt(record):
    return 'CATHODE' in record['package']['pins'].values()


def adjustable(record):
    return shunt(record) and bool({'REF','FB'} & set(record['package']['pins'].values()))


def top(record,key,assumed):
    """The largest magnitude the record gives for key."""
    v = record['params'].get(key)
    if v is None:
        return None
    ends = [abs(v[k]) for k in ('min','max') if k in v]
    if not ends:
        assumed.append(f'{key}: typical value')
    return max(ends or [abs(v['typ'])])


def output(record,r1,r2):
    """VKA = VREF (1 + R1/R2) + IREF R1, with VREF falling as the cathode rises (reference_vs_cathode_mV_V, from 10 V on _high_)."""
    if not adjustable(record):
        raise ValueError(f"{record['mpn']}: a fixed reference")
    ref,i = typ(record,'reference_V'),typ(record,'reference_input_uA')*1e-6
    low = typ(record,'reference_vs_cathode_mV_V')*1e-3
    high = typ(record,'reference_vs_cathode_high_mV_V')
    high = low if high is None else high*1e-3
    v = ref
    for _ in range(60):
        v = (ref+low*(min(v,10.)-ref)+high*max(v-10.,0.))*(1+r1/r2)+i*r1
    lim = typ(record,'cathode_max_V') if 'max' not in record['params']['cathode_max_V'] else record['params']['cathode_max_V']['max']
    if v>lim:
        raise ValueError(f"{record['mpn']}: {v:.2f} V is above the {lim:g} V of the cathode")
    return v


def grade(record):
    """(lowest, highest) temperature of the grade: the range its drift is specified over."""
    P = record['params']
    m = re.search(r'(-?\d+) to (-?\d+) C',P.get('tempco_ppm_C',P.get('reference_deviation_mV',{})).get('cond',''))
    return m and (float(m[1]),float(m[2]))


def allowed(record,ta,vin=None,iout=None):
    g = grade(record)
    if g and (min(ta)<g[0] or max(ta)>g[1]):
        raise ValueError(f"{record['mpn']}: {min(ta):g} to {max(ta):g} C is refused, the grade is specified from {g[0]:g} to {g[1]:g} C")
    if shunt(record):
        return
    for v in vin or ():
        refuse.within(record,'an input',v,'vin_V','V')
        refuse.within(record,'an input',v,'vin_abs_max_V','V')
    for i in iout or ():
        refuse.within(record,'a load',i,'iout_max_mA','mA')


def budget(record,ta=(25.,25.),swing=0.,vin=None,iout=None,r1=0.,r2=None):
    """Error by cause in percent of the output. swing: change of the cathode current, mA; vin, iout: ranges of a series reference."""
    allowed(record,ta,vin,iout)
    P,assumed,missing,part = record['params'],[],[],{}
    ref = typ(record,'reference_V')
    gain = 1+r1/r2 if r2 else 1.
    vout = output(record,r1,r2) if r2 else ref
    part['initial'] = top(record,'tolerance_pct',assumed)
    span = ta[1]-ta[0]
    if span:
        if 'tempco_ppm_C' in P:
            part['temperature'] = top(record,'tempco_ppm_C',assumed)*span*1e-4
        else:
            part['temperature'] = 100e-3*top(record,'reference_deviation_mV',assumed)/ref
            assumed.append('temperature: '+P['reference_deviation_mV']['cond'])
    if shunt(record):
        z = top(record,'dynamic_impedance_ohm',assumed)
        if swing and z is None:
            missing.append('dynamic_impedance_ohm')
        elif swing:
            part['cathode current'] = 100e-3*z*swing/ref                  # the divider multiplies impedance and voltage alike
        if r2:
            i = top(record,'reference_input_uA',assumed)-typ(record,'reference_input_uA')
            part['reference input current'] = 100e-6*i*r1/vout
            slope = top(record,'reference_vs_cathode_mV_V',assumed)-abs(typ(record,'reference_vs_cathode_mV_V'))
            part['cathode voltage'] = 100e-3*slope*(min(vout,10.)-ref)*gain/vout
    else:
        for name,key,ends in (('input voltage','line_regulation_ppm_V',vin),('load current','load_regulation_ppm_mA',iout)):
            if ends:
                k = top(record,key,assumed)
                if k is None:
                    missing.append(key)
                else:
                    part[name] = k*(ends[1]-ends[0])*1e-4
    return dict(output_V=vout,parts_pct=part,sum_pct=sum(part.values()),rss_pct=math.sqrt(sum(x*x for x in part.values())),assumed=assumed,missing=missing)


def limits(record):
    """(smallest, largest) cathode current in mA."""
    lo,hi = record['params'].get('cathode_min_mA',{}),record['params'].get('cathode_max_mA',{})
    if not lo or not hi:
        raise ValueError(f"{record['mpn']}: no range of the cathode current in the record")
    return lo.get('max',lo.get('typ',lo.get('min'))),hi.get('max',hi.get('typ'))


def bias(record,vin,iout=(0.,0.),vout=None,ta=25.):
    """Resistor from the supply (vin lowest, highest) that keeps a shunt reference between its cathode current limits, in ohm."""
    if not shunt(record):
        raise ValueError(f"{record['mpn']}: a series reference needs no resistor")
    allowed(record,(ta,ta))
    v = vout or typ(record,'reference_V')
    lo,hi = limits(record)
    if vin[0]<=v:
        raise ValueError(f'the supply falls to {vin[0]:g} V, the reference needs more than {v:g} V')
    r = (vin[1]-v)/(hi+iout[0])*1e3,(vin[0]-v)/(lo+iout[1])*1e3
    if r[0]>r[1]:
        raise ValueError(f"{record['mpn']}: no resistor keeps the cathode between {lo:g} and {hi:g} mA")
    theta = typ(record,'theta_ja_K_W')
    i = (vin[1]-v)/r[1]*1e3-iout[0]
    return dict(lowest_ohm=r[0],highest_ohm=r[1],loss_W=v*i*1e-3,tj_C=None if theta is None else ta+theta*v*i*1e-3,
                too_hot=theta is not None and bool(refuse.hot(record,ta+theta*v*i*1e-3)))     # both at the highest resistor


def stable(record,cload_uF,i_mA=None,vka=None):
    """(True | False | None, why) with cload_uF at the output. The curves are typical limits: ask for margin in a design."""
    if i_mA is not None and shunt(record):
        refuse.within(record,'a cathode current',i_mA,'cathode_max_mA','mA')
    P,C = record['params'],record.get('curves',{})
    if 'load_capacitance_uF' in P:
        v = P['load_capacitance_uF']
        lo,hi = v.get('min',0.),v.get('max',math.inf)
        return lo<=cload_uF<=hi,f"stable from {lo:g} uF"+(f' to {hi:g} uF' if hi<math.inf else ' on')
    ref = typ(record,'reference_V')
    have = sorted((ref if v is None else v,f'stable_current_vs_load_{k}') for k,v in STABLE.items() if f'stable_current_vs_load_{k}' in C)
    if not have or i_mA is None:
        return None,'no stability data in the record' if not have else 'needs the cathode current'
    vka = vka or ref
    below,above = [h for h in have if h[0]<=vka*1.0001],[h for h in have if h[0]>=vka*.9999]
    worst,why = True,[]
    for v,name in {h for h in below[-1:]+above[:1]}:                      # the cathode voltages on either side
        pts = C[name]['points']
        if not pts[0][0]<cload_uF<pts[-1][0]:
            why.append(f'{cload_uF:g} uF is outside the unstable region at {v:g} V')
            continue
        if any(a<cload_uF<b for a,b in C[name].get('undrawn',[])):          # the limit is above the frame of the figure
            why.append(f'more than the {max(q[1] for q in pts):.3g} mA of the figure needed at {v:g} V')
            worst = False
            continue
        need = partlib.interpolate(record,name,cload_uF)
        why.append(f'{need:.3g} mA needed at {v:g} V')
        worst = worst and i_mA>need
    return worst,'; '.join(sorted(why))


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    for k in ('r1','r2','swing','cload','current'):
        ap.add_argument('--'+k,type=float,default=0. if k in ('r1','swing') else None)
    for k in ('ta','vin','load'):
        ap.add_argument('--'+k,type=float,nargs=2)
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'reference'/partlib.filename(a.mpn))
    b = budget(r,a.ta or (25.,25.),a.swing,a.vin,a.load,a.r1,a.r2)
    print(f"output {b['output_V']:.4f} V; error "+', '.join(f'{k} {v:.3f} %' for k,v in b['parts_pct'].items())+f"; sum {b['sum_pct']:.3f} %, root of squares {b['rss_pct']:.3f} %",
          *(f'assumed: {x}' for x in b['assumed']),*(f'not in the record: {x}' for x in b['missing']),sep='; ')
    if shunt(r) and a.vin:
        x = bias(r,a.vin,a.load or (0.,0.),b['output_V'],max(a.ta or (25.,)))
        print(f"resistor {x['lowest_ohm']:.0f} to {x['highest_ohm']:.0f} ohm; at the highest {x['loss_W']*1e3:.1f} mW in the reference"+('' if x['tj_C'] is None else f", TJ {x['tj_C']:.0f} C{refuse.hot(r,x['tj_C'])}"))
    if a.cload is not None:
        ok,why = stable(r,a.cload,a.current,b['output_V'])
        print({True:'stable',False:'NOT stable',None:'stability unknown'}[ok]+': '+why)


if __name__=='__main__':
    sys.exit(main())
