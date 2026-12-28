# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Use an ESD or surge protector record (class `protection`) in a simulation.

    python -m haslam.parts.protection MPN [--amps 5]         # clamping voltage at that pulse current, and a SPICE subcircuit

    clamp_V(record, amps)       # line to reference, read from vclamp_vs_ipp, never extrapolated
    subckt(record)              # (SPICE text, [what was assumed]); one port per package pin, in pin order

The subcircuit is built from the record's topology: a diode with breakdown for each clamp, plain diodes for the
steering pairs; a part that clamps both ways gets its second breakdown from vclamp_negative_vs_ipp where the record
has one (SM712: +12 V, -7 V) and is symmetric otherwise. Breakdown voltage and series resistance reproduce the first and the last
point of vclamp_vs_ipp. Where that straight line would miss the breakdown voltage or the leakage of the table, or the middle of the curve, the clamp breaks
down where the table says and a behavioural source (pwl, ngspice) takes it through every clamping point above. The result is typical where that curve is typical and a limit where the curve holds maxima (read its `cond`).
Capacitance follows cj_vs_vr where there is one, through its first and last point. In a part that clamps both ways the
two junctions share the voltage by their leakage, so each has the saturation current that its forward voltage and the
leakage of the record allow. Not modelled: snapback (the clamp follows the curve after the
snapback, the trigger voltage is ignored), leakage beyond that, package inductance, self-heating, and the difference between
the maker's pulse shape and the one simulated.
"""
import argparse
import math
import re
import sys

from . import library as partlib
from .spicediode import Q_K,ZERO_C

VT = (25+ZERO_C)/Q_K
SILICON = (.8,.01)              # forward voltage at 10 mA when the sheet gives none
SMALLEST = 1e-20                # A, saturation current; ngspice raises anything below 1e-28 A
GRADING = (1/3,.6)              # M and VJ of ST's and ProTek's published models of such diodes
STEEPEST = .9                   # largest M that is fitted: SPICE accepts less than 1
SHARPEST = .1                   # smallest emission coefficient of a breakdown: ngspice fails on steeper ones beside a steering diode
NO_CAPACITANCE = 'no capacitance: the record has none because the sheet publishes none, and CJO = 0 stands for unknown, not for 0 pF; do not judge the load on a signal by this model'
RELTOL = 1e-3                   # ngspice's default relative tolerance
BENT = .03                      # a straight line that misses a point of its curve by more is replaced or its error stated
RECOMBINATION = 2.              # emission coefficient of a junction whose current is all recombination and generation: the upper limit


def clamp_V(record,amps):
    return partlib.interpolate(record,'vclamp_vs_ipp',amps)


def _line(points,drops):
    """(voltage at the first point, resistance) of a clamp with that many junction drops in series."""
    (i1,v1),(i2,v2) = points[0],points[-1]
    return v1,max((v2-v1-drops*VT*math.log(i2/i1))/(i2-i1),0.)


def _bent(name,points,rs,drops,assumed):
    """Whether the line of _line misses a point of its curve by more than BENT; states the error in `assumed` if given."""
    i1,v1 = points[0]
    off,i,v = max((((v1+rs*(i-i1)+drops*VT*math.log(i/i1))/v-1,i,v) for i,v in points),key=lambda q:abs(q[0]))
    if abs(off)<=BENT:
        return False
    if assumed is not None:
        assumed.append(f'{name}: a straight line through the ends of its curve, {off:+.1%} at {i:g} A, where the curve has {v:g} V')
    return True


def supply_pin(record):
    """The pin on which the sheet measures the breakdown voltage if that is the supply of steering diodes, else None."""
    return record['topology'].get('supply') if re.search('VCC|VBUS|pin 5',record['params'].get('vbr_V',{}).get('cond','')) else None


def _knee(record,points,rs,n,drop,assumed):
    """None where the straight line `rs` through the ends of the clamping curve follows it and keeps to the breakdown voltage and the
    leakage of the table. Otherwise (BV, IBV, scale, table) of a clamp that breaks down where the table says and then follows the curve;
    if only the middle of the line is off, it breaks down where the line does, which the table allows.

    n is the emission coefficient of the diode in series, drop(i, scale) its voltage; `scale` lowers the NBV of the clamp, and the N
    of a series diode that only blocks, where the published points leave less room than their logarithms take. `table` holds [A, V], the
    voltage beside the junctions, over the current.
    """
    p,(i1,v1) = record['params'],points[0]
    vbr,ib = p.get('vbr_V',{}),p.get('vbr_at_mA',{}).get('typ',0.)*1e-3
    ir = p.get('ir_uA',{})
    leak = ir.get('max',ir.get('typ',math.inf))*1e-6
    if not ib or not vbr:
        _bent('clamping voltage',points,rs,1+n,assumed)
        return None
    beside = drop(ib,1.) if supply_pin(record) else 0.
    at = lambda i,i1=i1,v1=v1:v1-rs*(i1-i)-(1+n)*VT*math.log(i1/i)
    least,most = vbr.get('min',0.),vbr.get('max',math.inf)
    fits = .999*least+beside<=at(ib)<=1.001*most+beside and (leak>=ib or at(leak)>=p['vrwm_V']['max'])
    if fits and not _bent('',points,rs,1+n,None):
        return None
    whole = points
    points = [q for q in points if q[0]>ib] or points[-1:]          # one at the test current restates the breakdown voltage
    which = 'typ' if 'typ' in vbr else 'min' if at(ib)<least+beside or 'max' not in vbr else 'max'
    if not fits and 'min' in vbr and min(v for _,v in points)<=vbr[which]+beside:
        which = 'min'                   # of what the table allows, the value that leaves the most of the clamping curve above it
    vb = at(ib) if fits else vbr[which]+beside
    logs = lambda i,scale:scale*VT*math.log(i/ib)+drop(i,scale)-drop(ib,scale)
    # Newton steps in the breakdown exponential are one emission voltage each; when that is below ngspice's relative tolerance it stops short of the solution
    sharp = min(max(SHARPEST,1.3*RELTOL*vb/VT),1.)
    above = [q for q in points if q[1]-vb>logs(q[0],sharp)]
    if fits and above!=points:          # it bends below its own beginning: no table can follow that
        _bent('clamping voltage',whole,rs,1+n,assumed)
        return None
    if not above:
        raise ValueError(f"{record['mpn']}: the whole clamping curve lies below the breakdown voltage")
    # the logarithms that `scale` lowers take at most half of what the fixed ones leave of the voltage from the breakdown up to
    # the clamping point and down to the leakage at VRWM
    scale = 1.
    for i,room in ((above[0][0],above[0][1]-vb),(min(leak,ib),vb-beside-p['vrwm_V']['max'])):
        full,fixed = abs(logs(i,1.)),abs(logs(i,0.))
        if full-fixed>(room-fixed)/2:
            scale = min(scale,max((room-fixed)/2/(full-fixed),SHARPEST))
    table = [[0.,0.]]
    for i,v in above:
        table.append([i,max(v-vb-logs(i,scale),table[-1][1])])
    (ia,ra),(iz,rz) = table[-2:]
    table.append([10*iz,rz+(rz-ra)/(iz-ia)*9*iz])           # the last slope goes on
    text = f"breaks down at {vb-beside:.4g} V and {ib*1e3:g} mA, {'where the line through the ends of the clamping curve begins, within the limits of the table' if fits else 'the '+dict(typ='typical value',min='minimum',max='maximum')[which]+' of the table'}, then follows the clamping curve point by point (behavioural source, pwl of ngspice)"
    if above[0] is not points[0]:
        (i1,v1),(i,_) = points[0],above[0]
        model = vb+logs(i1,scale)+table[1][1]*i1/i
        text += f'. The curve lies below the breakdown voltage and the drop of the junctions up to {points[len(points)-len(above)-1][0]:g} A, as the part snaps back, which the model does not: below {i:g} A it clamps too high, by {model-v1:.2g} V at {i1:g} A'
    assumed.append(text)
    return vb-drop(ib,scale),ib,scale,table


def other_way(record):
    """The record of a part that clamps both ways as its pins look the other way round: the limits printed for that way, where there are any."""
    p = record['params']
    return {**record,'params':p|{k:p[f"{k.rsplit('_',1)[0]}_negative_{k.rsplit('_',1)[1]}"] for k in ('vbr_V','vrwm_V','ir_uA') if f"{k.rsplit('_',1)[0]}_negative_{k.rsplit('_',1)[1]}" in p}}


def _beside(k,a,b,table):
    """Two lines of a subcircuit: the voltage of `table` between the nodes a and b, over the current from a to b."""
    return [f'V{k} {a} s{k} 0',f'B{k} s{k} {b} V=pwl(i(V{k}),'+','.join(f'{x:.6g}' for q in table for x in q)+')']


def _forward(record,assumed):
    """(IS, N, RS) of the diode that conducts when a line goes below the reference."""
    c = record['curves'].get('vclamp_negative_vs_ipp')
    if c:
        i1,n = c['points'][0][0],1.
        for _ in range(20):             # N above 1 where the drop is so high that IS would fall below what ngspice accepts
            v1,rs = _line(c['points'],n)
            vj = max(v1-rs*i1,.3)
            n = max(vj/(VT*math.log(i1/SMALLEST)),1.)
        _bent('forward voltage',c['points'],rs,n,assumed)
        return i1/math.expm1(vj/(n*VT)),n,rs
    p = record['params'].get('vf_V')
    if p:
        v = p['typ'] if 'typ' in p else (p['min']+p['max'])/2 if 'min' in p and 'max' in p else p.get('max',p.get('min'))
        if 'typ' not in p and 'min' in p and 'max' in p:
            assumed.append(f'forward voltage {v:g} V, the middle of the limits')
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


def _leaking(record,fwd,n):
    """(IS, N) of a junction with the same drop at 10 mA whose reverse current is the leakage of the record, as far as N <= 2 allows."""
    amps = SILICON[1]
    drop = n*VT*math.log(amps/fwd+1)
    ir = record['params'].get('ir_uA',{})
    leak = ir.get('max',ir.get('typ',math.inf))*1e-6
    n = max(n,min(RECOMBINATION,drop/(VT*math.log(amps/leak+1)) if leak<amps else RECOMBINATION))
    return amps/math.expm1(drop/(n*VT)),n


def _share(v,fwd,n,bv=math.inf,ibv=0.):
    """Forward voltage of the one junction of two in series against each other at v volts; the other blocks v less that."""
    exp = lambda x:math.exp(min(x,99.))
    lo,hi = 0.,v
    for _ in range(60):
        x = (lo+hi)/2
        back = -fwd*math.expm1(-(v-x)/(n*VT))+(ibv*exp((v-x-bv)/VT) if ibv else 0.)
        lo,hi = (x,hi) if fwd*(exp(x/(n*VT))-1)<back else (lo,x)
    return x


def _elastance(v,m,vj):
    """CJO/C of a junction at v volts in reverse; forward of VJ/2 the straight line that SPICE takes (FC = 0.5)."""
    return (1+v/vj)**m if v>-vj/2 else .5**(1+m)/(1-.5*(1+m)-m*v/vj)


def capacitance_points(record):
    """The points of cj_vs_vr from 0 V up to the breakdown voltage; above it the junction conducts and has no capacitance to speak of."""
    vbr = record['params'].get('vbr_V',{})
    end = vbr.get('typ',vbr.get('max',math.inf))
    return [q for q in record['curves'].get('cj_vs_vr',{}).get('points',[]) if 0<=q[0]<end]


def _capacitance(record,both,assumed,share=lambda v:0.):
    """(CJO, VJ, M) of one junction, or of each of two in series, from the line capacitance."""
    m,vj = GRADING
    k = lambda v,m:_elastance(v-share(v),m,vj)+(_elastance(-share(v),m,vj) if both else 0)
    points = capacitance_points(record)
    lost = [q for q in record['curves'].get('cj_vs_vr',{}).get('points',[]) if points and q[0]>points[-1][0]]
    if lost:
        assumed.append(f'the capacitance curve is used up to {points[-1][0]:g} V: its point at {lost[-1][0]:g} V lies above the breakdown voltage')
    if len(points)>1 and points[-1][0]>2*points[0][0]:
        # through both ends; c = CJO/k for one junction and CJO/(k+k') for two in series, k = (1+V/VJ)^M
        (v0,c0),(v1,c1) = points[0],points[-1]
        lo,hi = 0.,STEEPEST
        for _ in range(50):
            m = (lo+hi)/2
            lo,hi = (m,hi) if k(v1,m)/k(v0,m)<c0/c1 else (lo,m)
        got = c0*k(v0,m)/k(v1,m)
        if abs(got/c1-1)>.01:
            assumed.append(f"capacitance {'constant' if m<.01 else f'with the steepest grading, M = {m:.2g}'}: {got:.3g} pF at {v1:g} V where the curve has {c1:g} pF ({got/c1-1:+.1%})")
        return c0*k(v0,m)*1e-12,vj,m
    p = record['params'].get('cj_pF')
    if not p:
        assumed.append(NO_CAPACITANCE)
        return 0.,vj,m
    c = p.get('typ',p.get('max'))
    v = record['params'].get('cj_at_V',{}).get('typ',0.)
    if v:
        assumed.append(f'grading M = {m:.3g}, VJ = {vj:g} V')
    return c*k(v,m)*1e-12,vj,m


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
        knee = _knee(record,points,rs,n,lambda i,scale:n*VT*math.log(i/fwd+1),assumed)
        # all of the line capacitance on the lower diode: it does not depend on what the supply pin is tied to
        p = record['params'].get('cj_pF',{})
        c = p.get('typ',p.get('max',0.))*1e-12
        if not c:
            assumed.append(NO_CAPACITANCE)
        rail = max(rs-rf,0.)
        up = min(rf,rs)
        card('low',IS=fwd,N=n,RS=rf,CJO=c,M=0,TT=0)
        card('high',IS=fwd,N=n,RS=up)
        if knee:                # the upper diode has its resistance in the table
            (bv,ib,scale,table) = knee
            cards.pop()
            card('high',IS=fwd,N=n)
            table.insert(0,[-table[-1][0],-table[-1][0]*rf])
            card('clamp',IS=fwd,N=n,BV=bv,IBV=ib,NBV=scale)
        else:
            card('clamp',IS=fwd,N=n,RS=rail,BV=v1-vf1-(up+rail)*i1,IBV=i1)
    elif 'avalanche' in kinds:
        # two branches, because the breakdown and the forward path differ in resistance: the clamp in series with a
        # diode that blocks forward current, and beside them the forward diode with all of the capacitance
        v1,rs = _line(points,1+n)
        knee = _knee(record,points,rs,n,lambda i,scale:scale*n*VT*math.log(i/fwd+1),assumed)
        c,vj,m = _capacitance(record,False,assumed)
        if knee:
            (bv,ib,scale,table) = knee
            card('clamp',IS=fwd,N=n,BV=bv,IBV=ib,NBV=scale)
            card('block',IS=fwd,N=scale*n)
        else:
            card('clamp',IS=fwd,N=n,RS=rs,BV=v1-vf1-rs*i1,IBV=i1)
            card('block',IS=fwd,N=n)
        card('forward',IS=fwd,N=n,RS=rf,CJO=c,VJ=vj,M=m)
    else:
        fwd,n = _leaking(record,fwd,n)
        assumed.append(f'each junction leaks {fwd*1e9:.2g} nA (N = {n:.3g}), from its forward voltage and the leakage of the record')
        v1,rs = _line(points,1+n)
        bv,ib,scale = v1-rs*i1-n*VT*math.log(i1/fwd+1),i1,1.
        knee = _knee(record,points,rs,n,lambda i,scale:n*VT*math.log(i/fwd+1),assumed)
        if knee:
            (bv,ib,scale,table) = knee
        if knee and not behind:
            table[:0],rs = [[-i,-v] for i,v in table[:0:-1]],0.
        c,vj,m = _capacitance(record,True,assumed,lambda v:_share(v,fwd,n) if behind else _share(v,fwd,n,bv,ib))
        if behind:              # the two ways differ in resistance: one branch each, and the capacitance beside them
            (i2,_),(v2,rs2) = behind['points'][0],_line(behind['points'],1+n)
            said = []
            knee2 = _knee(other_way(record),behind['points'],rs2,n,lambda i,scale:n*VT*math.log(i/fwd+1),said)
            assumed += [f'the other way: {x}' for x in said]
            (bv2,ib2,scale2,table2) = knee2 or (v2-rs2*i2-n*VT*math.log(i2/fwd+1),i2,1.,None)
            for way in filter(None,(knee,knee2)):       # the breakdown voltage is that at the test current: nothing beside it up to there
                way[3].insert(1,[way[1],0.])
            card('clamp',IS=fwd,N=n,RS=0. if knee else rs,BV=bv,IBV=ib,NBV=scale)
            card('back',IS=fwd,N=n,RS=0. if knee2 else rs2,BV=bv2,IBV=ib2,NBV=scale2)
            card('block',IS=fwd,N=n)
            card('junction',IS=fwd,N=n,CJO=c,VJ=vj,M=m)
        else:
            card('clamp',IS=fwd,N=n,RS=rs/2,BV=bv,IBV=ib,NBV=scale,CJO=c,VJ=vj,M=m)
    for k,(kind,a,b) in enumerate(top['elements'],1):
        if kind=='avalanche':
            if 'steering' in kinds:
                body += [f'D{k} p{b} {f"q{k}" if knee else f"p{a}"} clamp',*(_beside(k,f'p{a}',f'q{k}',table) if knee else ())]
            else:
                body += [f'D{k}a p{a} m{k} block',f'D{k}b p{b} {"q" if knee else "m"}{k} clamp',f'D{k}c p{b} p{a} forward',*(_beside(k,f'm{k}',f'q{k}',table) if knee else ())]
        elif kind=='steering':
            body.append(f"D{k} p{a} p{b} {'low' if a==top['reference'] else 'high'}")
        else:
            if behind:
                body += [f'D{k}a p{a} m{k} block',f'D{k}b p{b} {"q" if knee else "m"}{k} clamp',*(_beside(k,f'm{k}',f'q{k}',table) if knee else ()),
                    f'D{k}c p{b} n{k} block',f'D{k}d p{a} {"r" if knee2 else "n"}{k} back',*(_beside(f'{k}r',f'n{k}',f'r{k}',table2) if knee2 else ()),f'D{k}e j{k} p{a} junction',f'D{k}f j{k} p{b} junction']
            else:
                body += [f'D{k}a m{k} p{a} clamp',f'D{k}b {"q" if knee else "m"}{k} p{b} clamp',*(_beside(k,f'm{k}',f'q{k}',table) if knee else ())]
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
