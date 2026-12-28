# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use an IGBT record (class `igbt`): conduction and switching loss of one switch and its diode in a hard-switched leg.

    python -m haslam.parts.igbt MPN --i 20 --v 400 --f 20 (kHz) [--duty 0.5] [--tc 100]

    loss(record, i_A, v_V, f_kHz, duty)     # W by cause at a constant inductor current

The switch carries the current for `duty` of the period, the diode of the other switch of the leg (of the same type) for the rest. Hot values
are used where the sheet prints them, else those at 25 C, and the result says which. Switching energy comes from its curve over the current
where the record has one that reaches, else from the table value in proportion to the current; it is taken in proportion to the voltage, which
is an estimate away from switching_at_V. eon_mJ holds the loss that the recovering diode causes in the switch; the loss in the diode itself is added
where the sheet prints it (diode_erec_mJ at diode_vf_at_A), else named as missing. The drop is never read beyond its curve or table current.
"""
import argparse
import re
import sys

from . import library as partlib
from . import refuse


def hottest(names,key):
    """(name, C) of a fact or curve at the highest temperature the record holds: vce_sat_175C_V before vce_sat_V."""
    head,_,unit = key.rpartition('_')
    best = (key,25) if key in names else (None,None)
    for n in names:
        for form in (rf'{head}_(\d+)C_{unit}',rf'{key}_(\d+)C'):
            m = re.fullmatch(form,n)
            if m and int(m[1])>(best[1] or 0):
                best = n,int(m[1])
    return best


def _value(p):
    return p.get('typ',p.get('max',p.get('min')))


def _hot(record,name,key,v,t):
    """(value, C, basis) of a curve read as v at t C, moved by the table to its highest temperature where the table goes further."""
    p,tp = hottest(record['params'],key)
    if p and tp>t and key in record['params']:
        return v*_value(record['params'][p])/_value(record['params'][key]),tp,f'curve at {t} C, moved to {tp} C by the ratio of the table values'
    return v,t,f'curve at {t} C'


def drop(record,i_A,curve='vce_sat_vs_ic',key='vce_sat_V',at='vce_sat_at_A'):
    """(V, C, basis) across the switch, or across the diode with its names. Up to the current of the table, its value stands for a missing curve."""
    name,t = hottest(record.get('curves',{}),curve)
    if name and i_A<=record['curves'][name]['points'][-1][0]:
        return _hot(record,name,key,partlib.interpolate(record,name,max(i_A,record['curves'][name]['points'][0][0])),t)
    p,tp = hottest(record['params'],key)
    top = record['params'].get(at)
    if p and top and i_A<=top['typ']:
        return _value(record['params'][p]),tp,f'table value at {tp} C'
    raise refuse.beyond(record,key,i_A,name,at)


def energy(record,i_A,key,at='switching_at_A'):
    """(mJ at the test voltage, C, basis) of eon_mJ or eoff_mJ, or with its test current of diode_erec_mJ."""
    name,t = hottest(record.get('curves',{}),key[:-3]+'_vs_ic')
    beside = ''
    if name:
        q = record['curves'][name]['points']
        if q[0][0]<=i_A<=q[-1][0]:
            return _hot(record,name,key,partlib.interpolate(record,name,i_A),t)
        beside = f', an estimate: {name} runs from {q[0][0]:g} to {q[-1][0]:g} A'
    p,t = hottest(record['params'],key)
    if not p or at not in record['params']:
        why = next((g['reason'] for g in record.get('gaps',[]) if g['key']==key),'')
        raise ValueError(f"{record['mpn']}: the record gives no {key}{': '+why if why else ''}")
    test = record['params'][at]['typ']
    return _value(record['params'][p])*i_A/test,t,f'table value at {t} C and {test:g} A in proportion to the current'+beside


def diode(record,i_A,v_V,f_kHz,duty,out):
    """Add to out the loss of the diode and the state of its current rating; what the record lacks goes into out['missing']."""
    p = record['params']
    for key in ('if_max_A','if_25C_A'):
        if key in p:
            if i_A>p[key]['max']:
                out['warnings'].append(f"{i_A:g} A in the diode is ABOVE ITS RATING of {p[key]['max']:g} A ({key}: {p[key]['cond']})")
            elif key=='if_25C_A':
                out['missing'].append(f"a rating of the diode with a warm case: it is given for {p[key]['max']:g} A ({p[key]['cond']}) only")
            break
    else:
        out['missing'].append('a current rating of the diode')
    try:
        vf,_,why = drop(record,i_A,'diode_vf_vs_if','diode_vf_V','diode_vf_at_A')
        out['diode_W'] = vf*i_A*(1-duty)
        out['basis'].append(f'diode VF: {why}')
    except ValueError as e:
        out['missing'].append(f"the conduction loss of the diode ({str(e).removeprefix(record['mpn']+': ')})")
    if not f_kHz:
        return
    name,_ = hottest(p,'diode_erec_mJ')
    if not name:
        out['missing'].append('the recovery loss inside the diode (no diode_erec_mJ)')
        return
    e,_,why = energy(record,i_A,'diode_erec_mJ','diode_vf_at_A')
    volt = re.search(r'([\d.]+) V\b',p[name]['cond'])
    out['diode_erec_W'] = e*f_kHz*(v_V/float(volt[1]) if volt else 1)
    out['basis'].append(f"diode recovery: {why}{'' if volt else ', not scaled to the supply, as the sheet names no voltage'}")
    if 'diode_W' in out:
        out['diode_W'] += out['diode_erec_W']


def loss(record,i_A,v_V,f_kHz,duty=.5):
    """W of one switch and of the diode it commutates with, at a constant current i_A and a supply v_V.

    basis says where each value came from, missing which losses or ratings the record cannot give (they are in no sum), warnings what is above a rating.
    diode_W is absent when its conduction loss is unknown, diode_erec_W when its recovery loss is."""
    refuse.within(record,'a collector current',i_A,'ic_max_A','A')
    refuse.within(record,'a supply',v_V,'vces_max_V','V')
    if not 0<=duty<=1 or i_A<=0 or f_kHz<0:
        raise ValueError('duty from 0 to 1, a current above 0 and a frequency not below 0')
    v,t,why = drop(record,i_A)
    out = dict(conduction_W=v*i_A*duty,vce_V=v,basis=[f'VCE(sat): {why}'],missing=[],warnings=[])
    if f_kHz:
        scale = v_V/record['params']['switching_at_V']['typ'] if 'switching_at_V' in record['params'] else None
        for key in ('eon_mJ','eoff_mJ'):
            e,t,why = energy(record,i_A,key)
            if scale is None:
                raise ValueError(f"{record['mpn']}: the record does not say at which voltage {key} holds")
            out[key[:-3]+'_W'] = e*scale*f_kHz
            out['basis'].append(f'{key[:-3].capitalize()}: {why}')
    else:
        out.update(eon_W=0.,eoff_W=0.)
    out['switch_W'] = out['conduction_W']+out['eon_W']+out['eoff_W']
    if 'diode_vf_V' in record['params']:
        diode(record,i_A,v_V,f_kHz,duty,out)
    return out


@refuse.command
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--i',type=float,required=True,help='current while the switch or the diode conducts, A')
    ap.add_argument('--v',type=float,required=True,help='supply of the leg, V')
    ap.add_argument('--f',type=float,required=True,help='switching frequency, kHz')
    ap.add_argument('--duty',type=float,default=.5)
    ap.add_argument('--tc',type=float,default=100.,help='case temperature, C')
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'igbt'/partlib.filename(a.mpn))
    refuse.ambient(r,a.tc)
    x = loss(r,a.i,a.v,a.f,a.duty)
    inside = 'diode_vf_V' in r['params']
    print(f"switch {x['switch_W']:.1f} W: conduction {x['conduction_W']:.1f}, turn-on with diode recovery {x['eon_W']:.1f}, turn-off {x['eoff_W']:.1f}"
          +(f"; diode {x['diode_W']:.1f} W, recovery {x['diode_erec_W']:.1f}" if {'diode_W','diode_erec_W'}<=set(x) else f"; diode conduction {x['diode_W']:.1f} W" if 'diode_W' in x else '; diode loss unknown' if inside else '; no diode inside'))
    for watt,key,name in ((x['switch_W'],'theta_jc_K_W','switch'),(x.get('diode_W'),'diode_theta_jc_K_W','diode')):
        if watt is not None and key in r['params']:
            tj = a.tc+watt*_value(r['params'][key])
            least = ' or more' if name=='diode' and a.f and 'diode_erec_W' not in x else ''
            print(f'junction of the {name} {tj:.0f} C{least}{refuse.hot(r,tj)}')
    for line in x['warnings']:
        print(line)
    for line in x['missing']:
        print(f'not in the record: {line}')
    print('; '.join(x['basis']))
    v = r['params'].get('switching_at_V',{}).get('typ')
    if a.f and v and a.v!=v:
        print(f'switching energy scaled from {v:g} V in proportion to the voltage: an estimate')


if __name__=='__main__':
    sys.exit(main())
