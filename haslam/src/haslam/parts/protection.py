# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use an ESD or surge protector record (class `protection`) in a simulation.

    python -m haslam.parts.protection MPN [--amps 5]         # clamping voltage at that pulse current, and a SPICE subcircuit

    clamp_V(record, amps)       # line to reference, read from vclamp_vs_ipp, never extrapolated
    subckt(record)              # (SPICE text, [what was assumed]); one port per package pin, in pin order

The subcircuit is built from the record's topology: a diode with breakdown for each clamp, plain diodes for the
steering pairs; a part that clamps both ways gets its second breakdown from vclamp_negative_vs_ipp where the record
has one (SM712: +12 V, -7 V) and is symmetric otherwise. Breakdown voltage and series resistance reproduce the first and the last point of vclamp_vs_ipp, so
the result is typical where that curve is typical and a limit where the curve holds maxima (read its `cond`).
Capacitance follows cj_vs_vr where there is one. Not modelled: snapback (the clamp follows the curve after the
snapback, the trigger voltage is ignored), leakage, package inductance, self-heating, and the difference between
the maker's pulse shape and the one simulated.
"""
import argparse
import math
import sys

from . import library as partlib
from .spicediode import Q_K,ZERO_C

VT = (25+ZERO_C)/Q_K
SILICON = (.8,.01)              # forward voltage at 10 mA when the sheet gives none
SMALLEST = 1e-20                # A, saturation current; ngspice raises anything below 1e-28 A
GRADING = (1/3,.6)              # M and VJ of ST's and ProTek's published models of such diodes


def clamp_V(record,amps):
    return partlib.interpolate(record,'vclamp_vs_ipp',amps)


def _line(points,drops):
    """(voltage at the first point, resistance) of a clamp with that many junction drops in series."""
    (i1,v1),(i2,v2) = points[0],points[-1]
    return v1,max((v2-v1-drops*VT*math.log(i2/i1))/(i2-i1),0.)


def _forward(record,assumed):
    """(IS, N, RS) of the diode that conducts when a line goes below the reference."""
    c = record['curves'].get('vclamp_negative_vs_ipp')
    if c:
        i1,n = c['points'][0][0],1.
        for _ in range(20):             # N above 1 where the drop is so high that IS would fall below what ngspice accepts
            v1,rs = _line(c['points'],n)
            vj = max(v1-rs*i1,.3)
            n = max(vj/(VT*math.log(i1/SMALLEST)),1.)
        return i1/math.expm1(vj/(n*VT)),n,rs
    p = record['params'].get('vf_V')
    if p:
        v = p.get('typ',p.get('max',p.get('min')))
        amps = record['params'].get('vf_at_A',{}).get('typ')
        if amps is None:
            assumed.append(f'the forward voltage is at {SILICON[1]*1e3:g} mA')
            amps = SILICON[1]
        if amps<.1:
            return amps/math.expm1(v/VT),1.,0.
        # one value at high current is mostly resistance: a silicon junction takes the rest
        assumed.append(f'junction voltage {SILICON[0]:g} V at {SILICON[1]*1e3:g} mA, resistance from the forward voltage at {amps:g} A')
        fwd = SILICON[1]/math.expm1(SILICON[0]/VT)
        return fwd,1.,max((v-VT*math.log(amps/fwd+1))/amps,0.)
    assumed.append(f'forward voltage {SILICON[0]:g} V at {SILICON[1]*1e3:g} mA, no resistance')
    return SILICON[1]/math.expm1(SILICON[0]/VT),1.,0.


def _capacitance(record,both,assumed):
    """(CJO, VJ, M) of one junction, or of each of two in series, from the line capacitance."""
    m,vj = GRADING
    points = record['curves'].get('cj_vs_vr',{}).get('points',[])
    points = [q for q in points if q[0]>=0]
    if len(points)>1 and points[0][0]<.3:
        c0 = points[0][1]
        cjo = 2*c0 if both else c0
        v,c = points[-1]
        alone = 1/(1/c-1/cjo) if both else c
        m = max(math.log(cjo/alone)/math.log(1+v/vj),0.)
        return cjo*1e-12,vj,min(m,.9)
    p = record['params'].get('cj_pF')
    if not p:
        assumed.append('no capacitance')
        return 0.,vj,m
    c = p.get('typ',p.get('max'))
    v = record['params'].get('cj_at_V',{}).get('typ',0.)
    if v:
        assumed.append(f'grading M = {m:.3g}, VJ = {vj:g} V')
    if not both:
        return c*(1+v/vj)**m*1e-12,vj,m
    k = (1+v/vj)**m                     # 1/c = 1/CJO + k/CJO
    return c*(1+k)*1e-12,vj,m


def subckt(record):
    top,assumed = record['topology'],[]
    points = [q for q in record['curves'].get('vclamp_vs_ipp',{}).get('points',[]) if q[0]>0]
    if len(points)<2:
        raise ValueError(f"{record['mpn']}: no clamping curve")
    i1 = points[0][0]
    kinds = {e[0] for e in top['elements']}
    # for a part that clamps both ways vclamp_negative_vs_ipp is a second breakdown, not a forward drop
    behind = record['curves'].get('vclamp_negative_vs_ipp') if 'bidirectional' in kinds else None
    fwd,n,rf = _forward({**record,'curves':{}} if behind else record,assumed)
    vf1 = n*VT*math.log(i1/fwd+1)
    name = ''.join(c if c.isalnum() else '_' for c in record['mpn'])
    cards,body = [],[]
    def card(tag,**k):
        cards.append(f'.model {tag} D '+' '.join(f'{a.upper()}={v:.6g}' for a,v in k.items()))
    if 'steering' in kinds:
        v1,rs = _line(points,1+n)
        # all of the line capacitance on the lower diode: it does not depend on what the supply pin is tied to
        p = record['params'].get('cj_pF',{})
        c = p.get('typ',p.get('max',0.))*1e-12
        if not c:
            assumed.append('no capacitance')
        rail = max(rs-rf,0.)
        up = min(rf,rs)
        card('low',IS=fwd,N=n,RS=rf,CJO=c,M=0,TT=0)
        card('high',IS=fwd,N=n,RS=up)
        card('clamp',IS=fwd,N=n,RS=rail,BV=v1-vf1-(up+rail)*i1,IBV=i1)
    elif 'avalanche' in kinds:
        # two branches, because the breakdown and the forward path differ in resistance: the clamp in series with a
        # diode that blocks forward current, and beside them the forward diode with all of the capacitance
        v1,rs = _line(points,1+n)
        c,vj,m = _capacitance(record,False,assumed)
        card('clamp',IS=fwd,N=n,RS=rs,BV=v1-vf1-rs*i1,IBV=i1)
        card('block',IS=fwd,N=n)
        card('forward',IS=fwd,N=n,RS=rf,CJO=c,VJ=vj,M=m)
    else:
        v1,rs = _line(points,1+n)
        c,vj,m = _capacitance(record,True,assumed)
        if behind:              # the two ways differ in resistance: one branch each, and the capacitance beside them
            (i2,_),(v2,rs2) = behind['points'][0],_line(behind['points'],1+n)
            card('clamp',IS=fwd,N=n,RS=rs,BV=v1-rs*i1-vf1,IBV=i1)
            card('back',IS=fwd,N=n,RS=rs2,BV=v2-rs2*i2-n*VT*math.log(i2/fwd+1),IBV=i2)
            card('block',IS=fwd,N=n)
            card('junction',IS=fwd,N=n,CJO=c,VJ=vj,M=m)
        else:
            card('clamp',IS=fwd,N=n,RS=rs/2,BV=v1-rs*i1-vf1,IBV=i1,CJO=c,VJ=vj,M=m)
    for k,(kind,a,b) in enumerate(top['elements'],1):
        if kind=='avalanche':
            if 'steering' in kinds:
                body.append(f'D{k} p{b} p{a} clamp')
            else:
                body += [f'D{k}a p{a} m{k} block',f'D{k}b p{b} m{k} clamp',f'D{k}c p{b} p{a} forward']
        elif kind=='steering':
            body.append(f"D{k} p{a} p{b} {'low' if a==top['reference'] else 'high'}")
        else:
            if behind:
                body += [f'D{k}a p{a} m{k} block',f'D{k}b p{b} m{k} clamp',f'D{k}c p{b} n{k} block',f'D{k}d p{a} n{k} back',f'D{k}e j{k} p{a} junction',f'D{k}f j{k} p{b} junction']
            else:
                body += [f'D{k}a m{k} p{a} clamp',f'D{k}b m{k} p{b} clamp']
    pins = record['package']['pins']
    used = sorted({x for e in top['elements'] for x in e[1:]})
    say = [f"* {record['mpn']}, built by protection.py from the part record; clamp: {record['curves']['vclamp_vs_ipp']['cond']}"]
    say += [f'* assumed: {x}' for x in assumed]
    for k in pins:                              # a second pin of a line or of ground is the same metal
        twin = next((u for u in used if pins[u]==pins[k] and pins[k]!='not connected'),None)
        if k not in used and twin:
            body.append(f'R{k} p{k} p{twin} 1m')
    open_pins = [k for k in pins if pins[k]=='not connected']
    if open_pins:
        say.append('* not connected inside: '+', '.join(open_pins))
    return '\n'.join(say+[f'.subckt {name} '+' '.join('p'+k for k in pins),*body,*cards,f'.ends {name}'])+'\n',assumed


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('mpn')
    a.add_argument('--amps',type=float)
    a = a.parse_args(argv)
    record = partlib.load(partlib.ROOT/'protection'/partlib.filename(a.mpn))
    if a.amps is not None:
        print(f"* {clamp_V(record,a.amps):.4g} V at {a.amps:g} A ({record['curves']['vclamp_vs_ipp']['cond']})")
    print(subckt(record)[0],end='')


if __name__=='__main__':
    sys.exit(main())
