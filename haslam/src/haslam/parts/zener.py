# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a Zener diode record (class `zener`) in a simulation.

    python -m haslam.parts.zener MPN [--ma 2] [--tj 85]     # Zener voltage at that current and temperature, and a SPICE subcircuit

    vz_V(record, ma, tj)        # typical; from vz_vs_iz, never extrapolated, plus the temperature coefficient
                                # ValueError names what the record lacks
    subckt(record)              # (SPICE text, [what was assumed]); pins: cathode anode
                                # ValueError `no simulation model can be built` names what the record lacks; the command prints it and returns 1

The voltage is the nominal one at the test current. A vz_vs_iz curve read from a figure shows one sample of the type, so
it is scaled to pass through that point; the command says by how much. A record without the curve has a typical voltage at the test current only.

The breakdown branch has the dynamic impedance zz = NBV*VT/I + RS, and the subcircuit says what it is based on. The two
constants are fitted to zz_vs_iz where the record has it, else to a digitized vz_vs_iz from 1/50 of the test current up, if
its voltage changes by clearly more than a reading is good for (above about 6 V it does not); both give typical behaviour.
Next comes the printed typical value at 1 mA with the table maximum at the test current, and last the two table maxima
zz_ohm and zzk_ohm, which give the softest knee the maker allows. No result is above a table maximum. A second diode carries
the forward current and the capacitance. Not modelled: leakage below the knee, tolerance, self-heating.
"""
import argparse
import math
import re
import sys

from . import library as partlib
from .protection import GRADING,SMALLEST,STEEPEST,VT

SLOPE_ERROR = .25              # a slope read from a figure counts as typical where both ends off by the reading error change it by less than this
SHARPEST = .02                  # smallest NBV: the breakdown of ngspice needs some; 0.5 mV per factor e of current


def why(record,key):
    """The record's own reason for not having `key`."""
    return next((g['reason'] for g in record.get('gaps',()) if g['key']==key),'the record gives no reason')


def tempco_mV_K(record,ma=None):
    """Typical, or the middle of the limits; at `ma` from tempco_vs_iz where that curve reaches. None if the sheet does not say."""
    c = record.get('curves',{}).get('tempco_vs_iz')
    if c and ma and c['points'][0][0]<=ma<=c['points'][-1][0]:
        return partlib.interpolate(record,'tempco_vs_iz',ma,logx=True)
    p = record['params'].get('tempco_mV_K',{})
    return p['typ'] if 'typ' in p else (p['min']+p['max'])/2 if 'min' in p and 'max' in p else None


def vz_V(record,ma,tj=25.):
    p,c = record['params'],record.get('curves',{}).get('vz_vs_iz')
    it,v = p['vz_at_mA']['typ'],p['vz_V']['typ']
    if c:
        read = partlib.interpolate(record,'vz_vs_iz',ma,logx=True)
        v = read*scaled(record)[0] if c['method']=='digitized' else read
    elif not math.isclose(ma,it):
        raise ValueError(f"{record['mpn']}: typical voltage known at {it:g} mA only, not at {ma:g} mA; no vz_vs_iz: {why(record,'vz_vs_iz')}")
    if tj!=25:
        tc = tempco_mV_K(record,ma)
        if tc is None:
            limit = p.get('tempco_mV_K')
            raise ValueError(f"{record['mpn']}: no typical temperature coefficient; "+(f"the sheet gives {limit} only" if limit else f"no tempco_mV_K: {why(record,'tempco_mV_K')}"))
        v += tc*1e-3*(tj-25)
    return v


def relative_fit(rows):
    """(a, b), neither below zero, of y = a*f+b*g by least squares over rows (f, g, y)."""
    sxx,sxy,syy = (sum(r[i]*r[j] for r in rows) for i,j in ((0,0),(0,1),(1,1)))
    sx,sy = (sum(r[i]*r[2] for r in rows) for i in (0,1))
    det = sxx*syy-sxy*sxy
    a,b = (sx*syy-sy*sxy)/det,(sy*sxx-sx*sxy)/det
    return (sx/sxx,0.) if b<0 else (0.,sy/syy) if a<0 else (a,b)


def scaled(record):
    """What makes the vz_vs_iz curve read from a figure pass through the nominal voltage: (factor, what it reads at the test current); None without such a curve."""
    c = record.get('curves',{}).get('vz_vs_iz')
    if not c or c['method']!='digitized':
        return None
    read = partlib.interpolate(record,'vz_vs_iz',record['params']['vz_at_mA']['typ'],logx=True)
    return record['params']['vz_V']['typ']/read,read


def reading_error(curve):
    """Volts by which a point of the curve may be off, from its `uncertainty`."""
    return float(re.match(r'about ([\d.]+) V',curve['uncertainty'])[1])


def maxima(record):
    """[(mA, ohm, key)] of the impedance limits that the table prints."""
    p = record['params']
    at = dict(zz_ohm=p['vz_at_mA']['typ'],zzk_ohm=p.get('zzk_at_mA',{}).get('typ'),zz_10mA_ohm=10.,zz_20mA_ohm=20.)
    return [(i,p[k]['max'],k) for k,i in at.items() if i and 'max' in p.get(k,{})]


def _knee(record):
    """(NBV*VT, RS) from the digitized vz_vs_iz, or None where its voltage changes too little for what a reading is good for."""
    c = record.get('curves',{}).get('vz_vs_iz')
    if not c or c['method']!='digitized':
        return None
    pts = [(math.log(i),i*1e-3,v) for i,v in c['points'] if i>=record['params']['vz_at_mA']['typ']/50]
    if len(pts)<3 or 2*reading_error(c)>SLOPE_ERROR*(pts[-1][2]-pts[0][2]):
        return None
    mean = [sum(q)/len(pts) for q in zip(*pts)]             # V-V0 = NBV*VT*ln(I/I0) + RS*(I-I0) around the mean point
    return relative_fit([[a-b for a,b in zip(q,mean)] for q in pts])


def _through(i1,z1,i2,z2):
    """(NBV*VT, RS) through z1 at i1 and z2 at the smaller current i2 (mA), neither below zero."""
    v = min(max((z2-z1)/(1/i2-1/i1),0.),z1*i1)
    return v*1e-3,z1-v/i1


def impedance(record):
    """(NBV*VT in volts, RS in ohms, basis) of zz = NBV*VT/I + RS; the basis is text and begins with `typical` or `maximum`."""
    c,p = record.get('curves',{}),record['params']
    it,top,printed = p['vz_at_mA']['typ'],p['zz_ohm']['max'],p.get('zz_1mA_ohm',{}).get('typ')
    knee = _knee(record)
    if 'zz_vs_iz' in c:                                     # on the relative error
        (v,rs),basis = relative_fit([(1/(i*1e-3*z),1/z,1.) for i,z in c['zz_vs_iz']['points']]),'typical, fitted to zz_vs_iz'
    elif knee:
        (v,rs),basis = knee,'typical, the slope of vz_vs_iz'
        if printed and abs((v*1e3+rs)/printed-1)>SLOPE_ERROR:
            basis += f'; this gives {v*1e3+rs:.3g} ohm at 1 mA where another figure of the sheet has {printed:g} ohm (zz_1mA_ohm)'
    elif printed:
        # the impedance falls with current: at the test current it is at most the smaller of the two values
        v,rs = _through(it,min(top,printed),1.,printed)
        basis = f'typical at 1 mA, {printed:g} ohm as printed; '+(f'maximum at {it:g} mA, {top:g} ohm in the table' if top<printed else 'taken as constant above, where the sheet has a higher maximum only')
    else:
        for key in ('zzk_ohm','zzk_at_mA'):
            if key not in p:
                raise ValueError(f"{record['mpn']}: no simulation model can be built from this record; the impedance over current needs zz_vs_iz, a vz_vs_iz that shows it, or {key}: {why(record,key)}")
        v,rs = _through(it,top,p['zzk_at_mA']['typ'],p['zzk_ohm']['max'])
        basis = 'maximum, from the limits of the table; the typical impedance is lower'
    if 'vz_vs_iz' in c and c['vz_vs_iz']['method']=='digitized' and not knee:
        basis += f"; vz_vs_iz is read to {reading_error(c['vz_vs_iz']):g} V, too coarse for its slope"
    if v<SHARPEST*VT:
        v,rs = SHARPEST*VT,max(rs-SHARPEST*VT/(it*1e-3),0.)
    i,limit,key = min(maxima(record),key=lambda q:q[1]/(v/q[0]*1e3+rs))
    over = (v/i*1e3+rs)/limit
    if over>1:
        v,rs = v/over,rs/over
        if over>1.005:
            basis += f'; lowered by {1-1/over:.0%} to the {limit:g} ohm maximum at {i:g} mA ({key})'
    return v,rs,basis


def subckt(record):
    p,curves,assumed = record['params'],record.get('curves',{}),[]
    v,rs,basis = impedance(record)
    assumed.append('impedance '+basis)
    it = p['vz_at_mA']['typ']*1e-3
    card = dict(IS=SMALLEST,N=1,BV=p['vz_V']['typ']-rs*it,IBV=it,NBV=v/VT,RS=rs,CJO=0)
    tc = tempco_mV_K(record,p['vz_at_mA']['typ'])
    if tc is None and 'tempco_mV_K' in p:
        (side,tc), = [(k,x) for k,x in p['tempco_mV_K'].items() if k in ('min','max')]
        assumed.append(f'temperature coefficient {tc:g} mV/K, the {side} of the table; the sheet gives no other limit')
    if tc is None:
        assumed.append('no temperature coefficient')
    else:
        card['TCV'] = -tc*1e-3
    c = curves.get('vf_vs_if')
    if c:
        i1,v1 = next(q for q in c['points'] if q[0]>=2)
        i2,v2 = next(q for q in c['points'] if q[0]>=max(10,2*i1))              # a curve may start at 10 mA
        n = max((v2-v1)/(VT*math.log(i2/i1)),1.)
        i3,v3 = c['points'][-1]
        fwd = dict(IS=i2*1e-3/math.expm1(v2/(n*VT)),N=n,RS=max((v3-v2-n*VT*math.log(i3/i2))/((i3-i2)*1e-3),0.))
    else:
        for key in ('vf_V','vf_at_mA'):
            if key not in p:
                raise ValueError(f"{record['mpn']}: no simulation model can be built from this record; the forward drop needs vf_vs_if or {key}: {why(record,key)}")
        assumed.append('forward drop at the table maximum')
        fwd = dict(IS=p['vf_at_mA']['max' if 'max' in p['vf_at_mA'] else 'typ']*1e-3/math.expm1(p['vf_V']['max']/VT),N=1,RS=0)
    c = curves.get('cj_vs_vr')
    m,vj = GRADING
    if c:
        (v0,c0),(v1,c1) = c['points'][0],c['points'][-1]
        m = min(max(math.log(c0/c1)/math.log((vj+v1)/(vj+v0)),0.),STEEPEST)
        got = c0*((vj+v0)/(vj+v1))**m
        if abs(got/c1-1)>.01:
            assumed.append(f'capacitance with M = {m:.2g}, the end of its range: {got:.3g} pF at {v1:g} V where the curve has {c1:g} pF ({got/c1-1:+.1%})')
        fwd.update(CJO=c0*(1+v0/vj)**m*1e-12,VJ=vj,M=m)
    elif 'cj_pF' in p:
        if 'typ' not in p['cj_pF']:
            assumed.append('capacitance at the table maximum')
        at = p.get('cj_at_V',{}).get('typ',0.)
        fwd.update(CJO=p['cj_pF'].get('typ',p['cj_pF'].get('max'))*(1+at/vj)**m*1e-12,VJ=vj,M=m)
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
        try:
            print(f'* {vz_V(r,a.ma,a.tj):.4g} V at {a.ma:g} mA, TJ {a.tj:g} C, typical')
        except ValueError as e:
            print(f'* {e}')
    if scaled(r) and abs(scaled(r)[0]-1)>5e-5:
        k,read = scaled(r)
        print(f"* vz_vs_iz scaled by {k-1:+.2%}: the figure reads {read:.4g} V at {r['params']['vz_at_mA']['typ']:g} mA (to {reading_error(r['curves']['vz_vs_iz']):g} V), the nominal voltage is {r['params']['vz_V']['typ']:g} V")
    try:
        print(subckt(r)[0],end='')
    except ValueError as e:
        print(f'* {e}')
        return 1
    return 0


if __name__=='__main__':
    sys.exit(main())
