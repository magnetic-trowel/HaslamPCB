# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a load switch record (class `load_switch`): drop, loss, junction temperature, inrush, short circuit.

    python -m haslam.parts.load_switch MPN --vin 5 --iout 1.5 [--ta 25] [--theta 60] [--cout 47] [--vbias 5]

    rds_on(record, vin, tj)              # ohm and what was assumed
    operate(record, vin, iout, ...)      # drop, loss, junction temperature, margin to the current limit
    inrush(record, cout, vin)            # current into the output capacitor at the published rise time
    short(record, vin, ta, theta)        # power in the switch while the limit holds a short circuit

Typical values, worst case with worst=True. The resistance follows rds_on_vs_vin and the shape of rds_on_vs_temperature; without the
second it rises linearly to rds_on_hot_mohm. Nothing is extrapolated in voltage. `assumed` lists what the record did not give.
One channel of a dual switch, at the VBIAS the record names. An input, bias, current or ambient outside the record is refused; a junction above its limit
is computed and flagged (`too_hot`). vin in V, iout in A, theta in K/W, cout in uF.
"""
import argparse
import re
import sys

from . import library as partlib
from . import refuse
from .charger import typ


UNITS = dict(vin='input, V',iout='load current of one channel, A',ta='ambient temperature, C',theta='junction to ambient of the board, K/W',cout='output capacitor, uF',vbias='supply of the bias pin, V')


def curve(record,name,x):
    """(value, clipped) of a curve at x, held at its ends."""
    pts = record['curves'][name]['points']
    at = min(max(x,pts[0][0]),pts[-1][0])
    return partlib.interpolate(record,name,at),at!=x


def hot(record):
    """(temperature, ratio of the maximum there to the maximum at 25 C) from rds_on_hot_mohm; None without it."""
    P = record['params']
    h,r = P.get('rds_on_hot_mohm'),P.get('rds_on_mohm',{})
    m = h and re.search(r'(\d+) C\b(?!.*\d C\b)',h['cond'])
    if not m or not (r.get('max') or r.get('typ')):
        return None
    top = h.get('max',h.get('typ'))
    return float(m[1]),top/(r['max'] if 'max' in h and 'max' in r else r.get('typ',r.get('max')))


def rds_on(record,vin=None,tj=25.,worst=False):
    P,C,assumed = record['params'],record.get('curves',{}),[]
    if 'rds_on_mohm' not in P:
        raise ValueError(f"{record['mpn']}: a controller, the resistance is that of the external transistor")
    r = typ(record,'rds_on_mohm')
    at = typ(record,'vin_at_V')
    if vin is not None and 'rds_on_vs_vin' in C:
        here,out = curve(record,'rds_on_vs_vin',vin)
        ref = curve(record,'rds_on_vs_vin',at)[0] if at is not None else here
        r *= here/ref
        if out:
            assumed.append(f'rds_on_vs_vin does not reach {vin:g} V: its end value')
    elif vin is not None and at is not None and vin!=at:
        assumed.append(f'the resistance at {at:g} V holds at {vin:g} V')
    if worst and not P['rds_on_mohm'].get('max'):
        assumed.append('NOT a maximum: the record has the typical resistance only')
    elif worst:
        r *= P['rds_on_mohm']['max']/typ(record,'rds_on_mohm')
    if tj!=25:
        h = hot(record)
        if 'rds_on_vs_temperature' in C:
            pts = C['rds_on_vs_temperature']['points']
            k = curve(record,'rds_on_vs_temperature',tj)[0]/curve(record,'rds_on_vs_temperature',25.)[0]
            if tj>pts[-1][0]:                                             # carry the last slope on to a hotter junction
                (a,b),(c,d) = pts[-2:]
                k *= 1+(d-b)/(c-a)*(tj-c)/d
                assumed.append(f'rds_on_vs_temperature ends at {c:g} C: its last slope goes on')
        elif h:
            k = 1+(h[1]-1)*(tj-25)/(h[0]-25)
            assumed.append('the resistance rises linearly to rds_on_hot_mohm')
        else:
            k = 1.
            assumed.append('no temperature dependence in the record')
        r *= k
    return r*1e-3,assumed


def operate(record,vin,iout,ta=25.,theta=None,worst=False,vbias=None):
    """The switch in steady state; the junction temperature and the resistance are found together."""
    P = record['params']
    refuse.within(record,'an input',vin,'vin_V','V')
    refuse.within(record,'an input',vin,'vin_abs_max_V','V')
    refuse.ambient(record,ta)
    top_A = P.get('iout_max_A',{}).get('max',typ(record,'iout_max_A'))
    if top_A is not None and iout>top_A:
        raise ValueError(f"{record['mpn']}: a current of {iout:g} A is refused, the record allows at most {top_A:g} A (iout_max_A)")
    c = P.get('current_limit_A',{})
    hold = c.get('max',c.get('typ'))
    if hold is not None and iout>hold and 'current_limit_setting' not in record.get('equations',{}):      # a set limit holds at the resistor of cond only
        raise ValueError(f"{record['mpn']}: a current of {iout:g} A is refused, the current limit holds it at {hold:g} A (current_limit_A)")
    theta,assumed = theta if theta is not None else typ(record,'theta_ja_K_W'),[]
    if 'vbias_V' in P:
        if vbias is None:
            assumed.append(f'VBIAS not given: it must be at least the input of {vin:g} V')
        else:
            refuse.within(record,'a bias',vbias,'vbias_V','V')
            if vin>vbias:
                raise ValueError(f"{record['mpn']}: an input of {vin:g} V is refused, above the bias of {vbias:g} V")
    elif vbias is not None:
        raise ValueError(f"{record['mpn']}: the part has no bias pin")
    if theta is None:
        assumed.append('no theta_ja_K_W in the record: the junction is at the ambient temperature')
    tj = ta
    for _ in range(200):
        r,why = rds_on(record,vin,tj,worst)
        loss = r*iout**2
        new = ta+(theta or 0.)*loss
        if new>400:
            raise ValueError(f"{record['mpn']}: thermal runaway at {iout:g} A")
        if abs(new-tj)<1e-6:
            break
        tj = new
    top = refuse.tj_limit(record)
    i = P.get('current_limit_A',{})
    limit = i.get('min',i.get('typ',i.get('max')))
    rated = P.get('iout_max_A',{}).get('max',typ(record,'iout_max_A'))
    return dict(ohm=r,drop_V=r*iout,loss_W=loss,tj_C=tj,tj_margin_C=None if top is None else top-tj,too_hot=bool(refuse.hot(record,tj)),
                limit_margin_A=None if limit is None else limit-iout,rating_margin_A=None if rated is None else rated-iout,assumed=assumed+why)


def inrush(record,cout_uF,vin):
    """Current into cout_uF while the output rises at the published rate (rise_time_us as 10 to 90 %, at the input its condition names)."""
    t = typ(record,'rise_time_us')
    if t is None:
        raise ValueError(f"{record['mpn']}: no rise time in the record")
    m = re.search(r'(?:VIN |^|, )(\d+(?:\.\d+)?) V\b',record['params']['rise_time_us']['cond'])
    at = float(m[1]) if m else vin
    assumed = [] if at==vin else [f'the slew rate at {at:g} V holds at {vin:g} V']
    return dict(slew_V_us=.8*at/t,inrush_A=cout_uF*.8*at/t,rise_us=vin*t/at/.8,assumed=assumed)


def short(record,vin,ta=25.,theta=None):
    """Power in the switch that holds a short circuit; the thermal shutdown cycles it where tj_C lies beyond tsd_C."""
    i = typ(record,'current_short_A') or typ(record,'current_limit_A')
    if i is None:
        raise ValueError(f"{record['mpn']}: no current limit in the record")
    theta = theta if theta is not None else typ(record,'theta_ja_K_W')
    return dict(current_A=i,loss_W=i*vin,tj_C=None if theta is None else ta+theta*i*vin)


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    for k,d in (('vin',None),('iout',None),('ta',25.),('theta',None),('cout',None),('vbias',None)):
        ap.add_argument('--'+k,type=float,default=d,required=k in ('vin','iout'),help=UNITS[k])
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'load_switch'/partlib.filename(a.mpn))
    n = int(typ(r,'channels_count') or 1)
    if n>1:
        print(f'one of {n} channels, the other without load')
    for name,worst in (('typical',False),('maximum',True)):
        o = operate(r,a.vin,a.iout,a.ta,a.theta,worst,a.vbias)
        if worst and 'max' not in r['params']['rds_on_mohm']:
            name = 'maximum unknown, typical resistance'
        print(f"{name}: {o['ohm']*1e3:.1f} mOhm, {o['drop_V']*1e3:.0f} mV, {o['loss_W']*1e3:.0f} mW, TJ {o['tj_C']:.0f} C{refuse.hot(r,o['tj_C'])}",
              *([f"{abs(o['limit_margin_A']):.2f} A {'below' if o['limit_margin_A']>=0 else 'ABOVE'} the lowest current limit ({r['params']['current_limit_A']['cond']})"] if o['limit_margin_A'] is not None else []),*(f'assumed: {x}' for x in o['assumed']),sep='; ')
    if a.cout and typ(r,'rise_time_us'):
        i = inrush(r,a.cout,a.vin)
        print(f"inrush {i['inrush_A']:.2f} A into {a.cout:g} uF over {i['rise_us']:.0f} us",*i['assumed'],sep='; ')
    if 'current_limit_A' in r['params']:
        s = short(r,a.vin,a.ta,a.theta)
        print(f"short circuit: {s['current_A']:.2f} A, {s['loss_W']:.1f} W in the switch")


if __name__=='__main__':
    sys.exit(main())
