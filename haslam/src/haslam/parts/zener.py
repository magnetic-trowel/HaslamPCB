# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a Zener diode record (class `zener`) in a simulation.

    python -m haslam.parts.zener MPN [--ma 2] [--tj 85]     # Zener voltage at that current and temperature, and a SPICE subcircuit

    vz_V(record, ma, tj)        # typical; from vz_vs_iz, never extrapolated, plus the temperature coefficient
    subckt(record)              # (SPICE text, [what was assumed]); pins: cathode anode

The breakdown branch has the dynamic impedance zz = NBV*VT/I + RS. The two constants are fitted to zz_vs_iz where the
record has it, which gives typical behaviour; otherwise they pass through the two table maxima zz_ohm and zzk_ohm,
which gives the softest knee the maker allows. The voltage is the nominal one at the test current. A second diode
carries the forward current and the capacitance. Not modelled: leakage below the knee, tolerance, self-heating.
"""
import argparse
import math
import sys

from . import library as partlib
from .protection import GRADING,SMALLEST,VT


def tempco_mV_K(record):
    p = record['params'].get('tempco_mV_K')
    return None if p is None else p['typ'] if 'typ' in p else (p['min']+p['max'])/2


def vz_V(record,ma,tj=25.):
    v = partlib.interpolate(record,'vz_vs_iz',ma,logx=True)
    if tj!=25:
        tc = tempco_mV_K(record)
        if tc is None:
            raise ValueError(f"{record['mpn']}: no temperature coefficient")
        v += tc*1e-3*(tj-25)
    return v


def impedance(record):
    """(NBV*VT in volts, RS in ohms, typical?) of zz = NBV*VT/I + RS."""
    c = record.get('curves',{}).get('zz_vs_iz')
    p = record['params']
    if c:
        pts = [(i*1e-3,z) for i,z in c['points']]
        # least squares on the relative error, RS not below zero
        a = [(1/(i*z),1/z) for i,z in pts]
        sxx,sxy,syy = sum(x*x for x,_ in a),sum(x*y for x,y in a),sum(y*y for _,y in a)
        sx,sy = sum(x for x,_ in a),sum(y for _,y in a)
        det = sxx*syy-sxy*sxy
        v,r = (sx*syy-sy*sxy)/det,(sy*sxx-sx*sxy)/det
        if r<0:
            v,r = sx/sxx,0.
        if v<0:
            v,r = 0.,sy/syy
        return v,r,True
    i1,z1,i2,z2 = p['vz_at_mA']['typ']*1e-3,p['zz_ohm']['max'],p['zzk_at_mA']['typ']*1e-3,p['zzk_ohm']['max']
    v = min(max((z2-z1)/(1/i2-1/i1),0.),z1*i1)
    return v,z1-v/i1,False


def subckt(record):
    p,curves,assumed = record['params'],record.get('curves',{}),[]
    v,rs,typical = impedance(record)
    if not typical:
        assumed.append('impedance from the table maxima, not typical')
    if v<.2*VT:
        assumed.append('the impedance does not fall with current: the junction part is set to 0.2*VT')
        v = .2*VT
    it = p['vz_at_mA']['typ']*1e-3
    card = dict(IS=SMALLEST,N=1,BV=p['vz_V']['typ']-rs*it,IBV=it,NBV=v/VT,RS=rs,CJO=0)
    tc = tempco_mV_K(record)
    if tc is None:
        assumed.append('no temperature coefficient')
    else:
        card['TCV'] = -tc*1e-3
    c = curves.get('vf_vs_if')
    if c:
        (i1,v1),(i2,v2) = [next(q for q in c['points'] if q[0]>=i) for i in (2,10)]
        n = max((v2-v1)/(VT*math.log(i2/i1)),1.)
        i3,v3 = c['points'][-1]
        fwd = dict(IS=i2*1e-3/math.expm1(v2/(n*VT)),N=n,RS=max((v3-v2-n*VT*math.log(i3/i2))/((i3-i2)*1e-3),0.))
    else:
        assumed.append('forward drop at the table maximum')
        fwd = dict(IS=p['vf_at_mA']['max' if 'max' in p['vf_at_mA'] else 'typ']*1e-3/math.expm1(p['vf_V']['max']/VT),N=1,RS=0)
    c = curves.get('cj_vs_vr')
    m,vj = GRADING
    if c:
        (_,c0),(vr,c1) = c['points'][0],c['points'][-1]
        fwd.update(CJO=c0*1e-12,VJ=vj,M=min(max(math.log(c0/c1)/math.log(1+vr/vj),0.),.9))
    elif 'cj_pF' in p:
        fwd.update(CJO=p['cj_pF'].get('typ',p['cj_pF'].get('max'))*1e-12,VJ=vj,M=m)
        assumed.append(f'grading M = {m:.3g}, VJ = {vj:g} V')
    else:
        assumed.append('no capacitance')
    name = ''.join(x if x.isalnum() else '_' for x in record['mpn'])
    line = lambda tag,k:f'.model {tag} D '+' '.join(f'{a}={x:.6g}' for a,x in k.items())
    return '\n'.join(['* '+record['summary'],*('* assumed: '+x for x in assumed),f'.subckt {name} cathode anode',
        'Dz anode cathode brk','Df anode cathode fwd',line('brk',card),line('fwd',fwd),'.ends'])+'\n',assumed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('mpn')
    ap.add_argument('--ma',type=float)
    ap.add_argument('--tj',type=float,default=25.)
    a = ap.parse_args(argv)
    r = partlib.load(partlib.ROOT/'zener'/partlib.filename(a.mpn))
    if a.ma:
        print(f'* {vz_V(r,a.ma,a.tj):.4g} V at {a.ma:g} mA, TJ {a.tj:g} C, typical')
    print(subckt(r)[0],end='')


if __name__=='__main__':
    sys.exit(main())
