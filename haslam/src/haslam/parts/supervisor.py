# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a record of a supply-voltage supervisor or reset chip (class `supervisor`): does it reset, and when does it let go?

    python -m haslam.parts.supervisor MPN --rail 3.3 --tol 3 [--dip 0.4 --us 20] [--ta 60]
    python -m haslam.parts.supervisor MPN --rail 12 --tol 5 --r1 100000 --r2 4990 [--rtol 1]        # adjustable: the divider at its sense pin

    threshold(record, ta)             # (lowest, highest) falling threshold of any part, V
    release(record, ta)               # (lowest, highest, how) voltage where the reset time-out starts, V
    timeout(record, ta)               # the time-out {min, typ, max, cond} that holds at ta, or None
    trips(record, bottom, us, ta)     # (answer, why) for a supply that falls to `bottom` for `us` microseconds, or for good (None). answer: 'resets', 'stays'
                                      # (no reset), 'depends' (between the limits of the parts) or 'undecided' (the sheet does not settle it)

The supply stands at rail x (1 - tol) and dips from there. Without --ta the limits hold over the whole ambient range of the record; a sheet that prints them at 25 C
alone is used at --ta 25 only. The depth of a dip counts from the threshold of the part, which lies anywhere between its limits. Dip durations are typical
values in every data sheet: nothing here guarantees that a short dip is ignored. A dip that a part ignores says nothing about a longer or deeper one, and a dip
that resets nothing about a shorter or shallower one: outside the printed curve, or beside a single printed point, the answer is that the sheet does not decide it.
"""
import argparse
import sys

from . import library as partlib
from . import refuse


def _span(p):
    v = [p[k] for k in ('min','typ','max') if k in p]
    return min(v),max(v)


def threshold(record,ta=None):
    p = record['params']
    if ta is not None:
        refuse.ambient(record,ta)
    if ta==25 and 'threshold_25C_V' in p:
        return _span(p['threshold_25C_V'])
    if 'threshold_V' not in p:
        raise ValueError(f"{record['mpn']}: the record gives the threshold at 25 C only, ask with --ta 25")
    top = p.get('threshold_to_C',{}).get('max')
    if 'threshold_hot_V' in p and (ta is None or ta>top):
        return _span(p['threshold_hot_V'])
    if ta is not None and top is not None and ta>top:
        raise ValueError(f"{record['mpn']}: the record gives no threshold above {top:g} C")
    return _span(p['threshold_V'])


def release(record,ta=None):
    p,(lo,hi) = record['params'],threshold(record,ta)
    for key,scale in ('hysteresis_mV',lambda v,h:v+h/1e3),('hysteresis_pct',lambda v,h:v*(1+h/100)):
        if key in p:
            a,b = _span(p[key])
            typical = [side for side,k in (('lower','min'),('upper','max')) if k not in p[key]]
            says = '' if not typical else ', a typical value' if len(typical)==2 else f', a typical value at the {typical[0]} end'
            return scale(lo,a),scale(hi,b),'with the hysteresis'+says
    return lo,hi,'without the hysteresis, which the record does not give'


def timeout(record,ta=None):
    p = record['params']
    if 'reset_timeout_hot_ms' in p and (ta is None or ta>p['reset_timeout_to_C']['max']):
        return p['reset_timeout_hot_ms']
    return p.get('reset_timeout_ms')


def needed_us(record,depths):
    """(shortest, longest) dip in us that just resets a part, over the depths (from, to) in the unit of the curve."""
    c = record['curves']['glitch_vs_overdrive']
    x = [a for a,_ in c['points']]
    if depths[0]<x[0] or depths[1]>x[-1]:
        unit = c['x'].split('_')[1].replace('pct','%')
        raise ValueError(f"{record['mpn']}: {depths[0]:.4g} to {depths[1]:.4g} {unit} below the threshold is outside the printed curve, {x[0]:.4g} to {x[-1]:.4g} {unit}")
    y = [partlib.interpolate(record,'glitch_vs_overdrive',d) for d in depths]+[b for a,b in c['points'] if depths[0]<a<depths[1]]
    return min(y),max(y)


def trips(record,bottom,us=None,ta=None):
    p,(lo,hi) = record['params'],threshold(record,ta)
    if bottom>=hi:
        return 'stays',f'{bottom:.4g} V is not below the highest threshold, {hi:.4g} V'
    if bottom>=lo:
        return 'depends',f'{bottom:.4g} V lies between the lowest and the highest threshold, {lo:.4g} and {hi:.4g} V'
    if us is None:
        return 'resets',f'{bottom:.4g} V is below the lowest threshold, {lo:.4g} V'
    depth = {'mV':((lo-bottom)*1e3,(hi-bottom)*1e3),'pct':((1-bottom/lo)*100,(1-bottom/hi)*100)}
    said = []
    if 'glitch_vs_overdrive' in record.get('curves',{}):
        try:
            a,b = needed_us(record,depth[record['curves']['glitch_vs_overdrive']['x'].split('_')[1]])
        except ValueError as e:
            said.append(str(e).split(': ',1)[1])
    if 'glitch_vs_overdrive' in record.get('curves',{}) and not said:
        says = f'a dip this deep needs {a:.3g} to {b:.3g} us to reset it (typical curve)' if b>a else f'a dip this deep needs {a:.3g} us to reset it (typical curve)'
        return 'resets' if us>b else 'stays' if us<a else 'depends',says
    for key,limit in ('glitch','gives no reset'),('reset_pulse','resets it'):
        unit = next((u for u in depth if f'{key}_at_{u}' in p),None)
        if unit is None:
            continue
        at,time = p[f'{key}_at_{unit}']['typ'],p[key+'_us']
        t = time.get('typ',time.get('min'))
        text = f"printed: {t:g} us at {at:g} {unit.replace('pct','%')} below the threshold {limit}{' (typical)' if 'typ' in time else ''}"
        if key=='reset_pulse' and us>=t and depth[unit][0]>=at:
            return 'resets',text+'; this dip is as deep and as long, or more'
        if key=='glitch' and us<=t and depth[unit][1]<=at:
            return 'stays',text+'; this dip is no deeper and no longer'
        said.append(text)
    return 'undecided','; '.join(said) or 'the record gives no dip duration'


def divider(record,r1,r2,rtol=0.):
    """(lowest, highest) factor from the sense pin to the rail, and the largest error of the sense current in V at the rail."""
    if 'threshold_setting' not in record.get('equations',{}):
        raise ValueError(f"{record['mpn']}: a fixed threshold, no divider")
    t = rtol/100
    i = record['params'].get('sense_current_nA',{})
    return (1+r1*(1-t)/(r2*(1+t)),1+r1*(1+t)/(r2*(1-t))),max(map(abs,_span(i)))*1e-9*r1 if i else None


def scaled(record,factors,error):
    """The record as seen at the rail, with every voltage of the threshold widened by the divider."""
    p = dict(record['params'])
    for key in 'threshold_V','threshold_25C_V','threshold_hot_V':
        if key in p:
            lo,hi = _span(p[key])
            p[key] = dict(min=lo*factors[0]-error,max=hi*factors[1]+error)
    if 'hysteresis_mV' in p:
        lo,hi = _span(p['hysteresis_mV'])
        p['hysteresis_mV'] = dict(min=lo*factors[0],max=hi*factors[1]) if 'max' in p['hysteresis_mV'] else dict(typ=hi*factors[1])
    if any(k.endswith('_at_mV') for k in p) or record.get('curves',{}).get('glitch_vs_overdrive',{}).get('x')=='overdrive_mV':
        raise ValueError(f"{record['mpn']}: its dip data are in mV at the sense pin, which a divider changes")
    return dict(record,params=p)


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--rail',type=float,required=True,help='nominal supply voltage, V')
    ap.add_argument('--tol',type=float,required=True,help='its tolerance, %%, as set by the regulator, its load and ripple')
    ap.add_argument('--dip',type=float,help='a dip below the lowest steady voltage, V')
    ap.add_argument('--us',type=float,help='and its duration, us')
    ap.add_argument('--ta',type=float,help='ambient temperature, C; without it the whole range')
    ap.add_argument('--r1',type=float,help='adjustable: resistor from the rail to the sense pin, ohm')
    ap.add_argument('--r2',type=float,help='and from the sense pin to ground, ohm')
    ap.add_argument('--rtol',type=float,default=0.,help='and their tolerance, %%')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'supervisor'/partlib.filename(a.mpn))
    if (a.dip is None)!=(a.us is None) or (a.r1 is None)!=(a.r2 is None):
        raise ValueError('--dip with --us, and --r1 with --r2')
    if a.rail<=0 or not 0<=a.tol<100 or not 0<=a.rtol<100 or min(x for x in (a.dip,a.us,a.r1,a.r2,1) if x is not None)<=0:
        raise ValueError('voltages, durations and resistors above 0, tolerances from 0 to below 100 %')
    if a.r1 is not None:
        factors,error = divider(r,a.r1,a.r2,a.rtol)
        r = scaled(r,factors,error or 0.)
        if error is None:
            print('the record gives no sense current: its error at the divider is left out')
    elif 'threshold_setting' in r.get('equations',{}):
        raise ValueError(f"{a.mpn}: adjustable, give its divider with --r1 and --r2")
    if 'SENSE' in r['package']['pins'].values():
        refuse.within(r,'the voltage at its sense pin',a.rail*(1+a.tol/100)/(factors[0] if a.r1 is not None else 1),'sense_V','V')
    else:
        for v in a.rail,a.rail*(1+a.tol/100):
            refuse.within(r,'a supply',v,'vin_V','V')
    steady = a.rail*(1-a.tol/100)
    lo,hi = threshold(r,a.ta)
    print(f"threshold {lo:.4g} to {hi:.4g} V, "+('over the whole ambient range' if a.ta is None else f'at {a.ta:g} C'))
    word = dict(resets='RESETS',stays='no reset',depends='DEPENDS ON THE PART',undecided='NOT DECIDED BY THE DATA SHEET')
    print('lowest steady rail {:.4g} V: {}, {}'.format(steady,*(lambda v:(word[v[0]],v[1]))(trips(r,steady,None,a.ta))))
    if a.dip is not None:
        bottom = steady-a.dip
        if bottom<0:
            raise ValueError(f'a dip of {a.dip:g} V from {steady:.4g} V ends below ground')
        print('dip to {:.4g} V for {:g} us: {}, {}'.format(bottom,a.us,*(lambda v:(word[v[0]],v[1]))(trips(r,bottom,a.us,a.ta))))
        valid = r['params'].get('valid_output_V',{})
        if valid and a.r1 is None and 'SENSE' not in r['package']['pins'].values() and bottom<max(_span(valid)):
            print(f'its output is not defined below {max(_span(valid)):g} V of supply')
    first,last,how = release(r,a.ta)
    t = timeout(r,a.ta)
    after = 'after '+'/'.join(f'{t[k]:g}' for k in ('min','typ','max') if k in t)+' ms ('+'/'.join(k for k in ('min','typ','max') if k in t)+f"; {t['cond']})" if t else 'after a time the record does not give'
    print(f"released at {first:.4g} to {last:.4g} V, {how}, {after}; the lowest steady rail "+
          ('is above that' if steady>last else 'MAY NOT RELEASE IT' if steady>first else 'DOES NOT RELEASE IT'))
    if s := r['params'].get('startup_delay_us'):
        print('at power-up after '+'/'.join(f'{s[k]:g}' for k in ('min','typ','max') if k in s)+f" us ({s['cond']})")


if __name__=='__main__':
    sys.exit(main())
