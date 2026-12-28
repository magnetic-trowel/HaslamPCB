# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Sunlord UPZ power beads from the specification of the series.

    python partgen_sunlord_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead]

CACHE_DIR holds the specification as UPZ.pdf with its address in UPZ.pdf.url. Without PART every row of its Appendix A is written. The
figures draw |Z| in blue and R in red out of thousands of small filled shapes, whose centres are the curve; X is drawn in black like the
grid and is not read. |Z| must not lie under R, and |Z| at 100 MHz must lie inside the rated tolerance.
"""
import argparse
import datetime
import hashlib
import math
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import _haslam  # noqa: F401
import figcurves
import figvec
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import FLOOR,READ,at,pages,sig

# case, L (min, typ, max), W, T, and the ranges of A (gap), B (pad length) and C (pad width) of Table 4-1
TYPES = {'1005':('0402 (1005 metric)',(.85,1.,1.15),(.35,.5,.65),(.35,.5,.65),(.45,.55),(.4,.5),(.45,.55)),
         '1608':('0603 (1608 metric)',(1.5,1.65,1.8),(.65,.8,.95),(.65,.8,.95),(.6,.8),(.6,.8),(.6,.8)),
         '2012':('0805 (2012 metric)',(1.9,2.,2.3),(1.05,1.25,1.45),(.65,.85,1.05),(.8,1.2),(.8,1.2),(.9,1.6))}
PRINTED = ('1.0±0.15 0.5±0.15 0.5±0.15 0.25±0.1','1.65±0.15 0.8±0.15 0.8±0.15 0.3±0.2','2.0 (+0.3, -0.1) 1.25±0.2 0.85±0.2 0.5±0.3',
           '0.45~0.55 0.40~0.50 0.45~0.55','0.60~0.80 0.60~0.80 0.60~0.80','0.80~1.20 0.80~1.20 0.90~1.60','-55℃ ~ +125℃','raises just 20℃','In operating temperatures exceeding +85℃, derating')
NAME = r'UPZ\d{4}[A-Z]\d{3}-(?:\dR\d|R\d\d)TF'
# A at 85 C: A at 125 C, the lines of the derating chart on p. 4. A rating between two lines takes the lower end of the two.
DERATED = {6.:1.,4.:1.,3.:1.,2.5:1.,2.:1.,1.7:1.,1.5:.8,1.2:.8,1.:.8}
STEP = .4                           # points of paper between readings


def ratings(text):
    out = {}
    for page,t in enumerate(text,1):
        for line in t.splitlines():
            m = re.match(rf'\s*({NAME})\s+(?:([\d.]+)±25%|0~([\d.]+))\s+100\s+([\d.]+)\s+(\d+)\s*(?:\[?[\d.]+±[\d.]+\]?)?\s*$',line)
            if m:
                out[m[1]] = page,float(m[2]) if m[2] else None,float(m[3]) if m[3] else None,float(m[4]),float(m[5])/1e3
            elif re.match(rf'\s*{NAME}\s+\d',line):
                print('row not matched:',line.strip())
    return out


def figures(pdf,npages):
    """{part: (page, axis top, frame, {'Z','R': [(MHz, ohm)]})}"""
    out = {}
    for page in range(1,npages+1):
        words = list(figvec._words(str(pdf),page))
        names = [(x,y,t) for x,y,t,_,_ in words if re.fullmatch(NAME,t)]
        if not names:
            continue
        svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
        body = re.sub(r'<defs>.*?</defs>','',svg,flags=re.S)
        boxes = []
        for tag in re.findall(r'<path\b[^>]*stroke:rgb\(0%,0%,0%\)[^>]*>',body):
            for _,_,_,ls in figvec._paths(tag):
                p = [q for l in ls for q in l]
                x0,x1,y0,y1 = min(q[0] for q in p),max(q[0] for q in p),min(q[1] for q in p),max(q[1] for q in p)
                if x1-x0>90 and y1-y0>60:
                    boxes.append((x0,y0,x1,y1))
        ink = {k:[[q for part in re.search(r' d="([^"]*)"',tag)[1].split('M')[1:] for q in figvec.outline(part)] for tag in re.findall(rf'<path\b[^>]*fill:rgb\({c}\)[^>]* d="[^"]*"[^>]*>',body)]
               for k,c in (('Z','0%,0%,100%'),('R','100%,0%,0%'))}
        for x,y,name in names:
            box = [b for b in boxes if b[0]<x<b[2] and 0<b[1]-y<16]
            if not box:
                continue
            x0,y0,x1,_ = box[0]
            y1 = max(b[3] for b in box)
            ticks = {float(t):yy for xx,yy,t,_,r in words if re.fullmatch(r'\d+',t) and x0-24<xx and r<x0+1 and y0-6<yy<y1+6}
            under = {float(t):xx for xx,yy,t,_,_ in words if re.fullmatch(r'1|10|100|1000|3000',t) and y1<yy<y1+16 and x0-8<xx<x1+10}
            top = max(ticks)
            # the axis runs from 1 to 3000 MHz and from 0 to the top label over the frame; the printed labels must agree
            for v,yy in ticks.items():
                if abs((y1-yy)/(y1-y0)-v/top)>.03:
                    raise ValueError(f'{name}: label {v:g} is not on a linear axis up to {top:g}')
            if len(under)<4 or any(abs((xx-x0)/(x1-x0)-math.log(v)/math.log(3000))>.03 for v,xx in under.items()):
                raise ValueError(f'{name}: frequency axis {under}')
            got = {}
            for k,shapes in ink.items():
                column = defaultdict(list)
                for s in shapes:
                    if all(x0-2<=a<=x1+2 and y0-2<=b<=y1+2 for a,b in s):
                        for (a,b),(c,d) in zip(s,s[1:]+s[:1]):          # a long dash is one box: walk along its edges
                            n = max(1,math.ceil(abs(c-a)/STEP))
                            for i in range(n):
                                column[round((a+(c-a)*i/n)/STEP)].append((a+(c-a)*i/n,b+(d-b)*i/n))
                pts = []
                for c in sorted(column):
                    a,b = [q[0] for q in column[c]],[q[1] for q in column[c]]
                    pts.append((sum(a)/len(a),(min(b)+max(b))/2))
                got[k] = [(3000**((a-x0)/(x1-x0)),top*(y1-b)/(y1-y0)) for a,b in pts]
            if name in out:
                raise ValueError(f'{name}: two figures')
            out[name] = page,top,(x0,y0,x1,y1),got
    return out


def record(part,row,fig,pdf,text):
    page,z,most,dcr,amps = row
    fpage,top,_,curve = fig
    case,L,W,T,A,B,Cw = TYPES[part[3:7]]
    raw = pdf.read_bytes()
    spec = re.search(r'SPEC No\.:\s*(\w+)',text[0])[1]
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(raw).hexdigest(),
                revision=f'Sunlord specification of the UPZ series, SPEC No. {spec}, revision 01, 12 pages')]
    loc,floc = f'p. {page} Appendix A, row {part}',f'p. {fpage} "Impedance frequency characteristics", figure {part}'
    P,C,notes = {},{},[]
    if z is None:
        P['impedance_100MHz_ohm'] = dict(min=0.,max=most,cond='100 MHz, ambient 20±15 °C (p. 4 section 5.1); the sheet gives only this range',src='sheet',loc=loc)
    else:
        P['impedance_100MHz_ohm'] = dict(min=sig(.75*z),typ=z,max=sig(1.25*z),cond='100 MHz, ambient 20±15 °C (p. 4 section 5.1)',src='sheet',loc=loc)
    P['dcr_mohm'] = dict(max=dcr,cond='DC, ambient 20±15 °C (p. 4 section 5.1)',src='sheet',loc=loc)
    P['rated_current_A'] = dict(max=amps,cond='DC, current that heats the chip surface by 20 °C'+('; up to 85 °C, derated above (rated_current_125C_A)' if amps>=1 else '; the sheet derates only beads of 1 A and more'),src='sheet',loc=loc+'; definition p. 4 section 5.3.3')
    if amps>=1:
        lines = [a for a in DERATED if a==amps] or [min(a for a in DERATED if a>amps),max(a for a in DERATED if a<amps)]
        P['rated_current_125C_A'] = dict(max=min(DERATED[a] for a in lines),cond='DC, operating temperature 125 °C; straight line from the rated current at 85 °C'+('' if len(lines)==1 else f'; the chart has no line for {amps:g} A, value of the lines for {lines[1]:g} and {lines[0]:g} A'),
                                         src='sheet',loc='p. 4 section 5.3.3 e, derating chart, right end of the lines',method='digitized',uncertainty='+-0.05 A')
    P['temperature_min_C'] = dict(min=-55.,cond='operating temperature',src='sheet',loc='p. 3 section 3')
    P['temperature_max_C'] = dict(max=125.,cond='operating temperature',src='sheet',loc='p. 3 section 3')
    Z,R = curve['Z'],curve['R']
    for k,c in curve.items():
        if len(c)<60 or max(b[0]/a[0] for a,b in zip(c,c[1:]))>1.35:
            raise ValueError(f'curve {k} has holes')
    low = max((at(R,f)-at(Z,f))/top for f in (1.2**i for i in range(1,44)) if at(R,f) is not None and at(Z,f) is not None)
    if low>.03:
        raise ValueError(f'R lies above |Z| by {low:.1%} of the axis')
    z100 = at(Z,100.)
    if not P['impedance_100MHz_ohm']['min']*.98<=z100<=P['impedance_100MHz_ohm']['max']*1.02:
        raise ValueError(f'the figure gives {z100:.3g} ohm at 100 MHz, the table {z or most:g}')
    if z and abs(z100/z-1)>.1:
        notes.append(f"The |Z| curve gives {sig(z100,3):g} ohm at 100 MHz, the table {z:g} ohm: both are Sunlord's, the difference is inside the tolerance.")
    floor = min(FLOOR*top,.9*z100)
    unc = f'+-{sig(2*READ*top,2):g} ohm ({2*READ:.0%} of the axis)'
    for key,k,pts in (('impedance','Z',Z),('resistance','R',R)):
        high = [i for i,(_,v) in enumerate(pts) if v>=floor]
        pts = pts[high[0]:high[-1]+1]
        points = figcurves.thin_for_readers(pts,2*READ*top)
        C[key+'_vs_frequency'] = dict(x='frequency_MHz',y=key+'_ohm',points=points,cond=f'ambient 20±15 °C (p. 4 section 5.1), DC bias not stated; parts of the curve below {sig(floor,2):g} ohm not read; straight lines between the points, over f or log f, keep the uncertainty',src='sheet',loc=floc+f', curve {k}',
                                      method='digitized',uncertainty=unc)
    peak = max(Z,key=lambda p:p[1])
    if peak[0]<.9*Z[-1][0]:
        P['srf_MHz'] = dict(typ=sig(peak[0],3),cond=f'frequency of the largest |Z|, {sig(peak[1],3):g} ohm',src='sheet',loc=floc+', maximum of curve Z',method='digitized',uncertainty='+-10 % (flat maximum)')
    P['impedance_1GHz_ohm'] = dict(typ=sig(at(Z,1000.),3),cond='1 GHz, ambient 20±15 °C (p. 4 section 5.1)',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=unc)
    for n,(a,b,c) in (('length',L),('width',W),('thickness',T)):
        P[f'body_{n}_mm'] = dict(min=a,typ=b,max=c,cond='',src='sheet',loc=f'p. 3 Table 4-1, type {part[3:7]}')
    gap,pad,wide = (sig(sum(v)/2) for v in (A,B,Cw))
    x = sig((gap+pad)/2)
    package = dict(name=case,body_mm=[L[1],W[1],T[2]],pins=dict(TWO_ENDS),lands_mm=[[1,-x,0,pad,wide],[2,x,0,pad,wide]],src='sheet',
                   loc=f'p. 3 Fig. 4-2 and Table 4-1, middle of the ranges: gap A {A[0]:g} to {A[1]:g}, pad length B {B[0]:g} to {B[1]:g}, pad width C {Cw[0]:g} to {Cw[1]:g} mm; body height: the maximum')
    said = f'{z:g} ohm at 100 MHz' if z else f'0 to {most:g} ohm at 100 MHz'
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Sunlord',**{'class':'ferrite_bead'},status='research record',
               summary=f'Sunlord UPZ chip ferrite bead for large currents, {said}, {amps:g} A, {dcr:g} mohm maximum, {case}',
               family=f'Sunlord UPZ multilayer chip ferrite bead, material {part[7]}',sources=src,package=package,params=P,curves=C,
               gaps=[dict(key='impedance_vs_dc_bias',reason='the specification has no curve or value under DC current'),
                     dict(key='reactance_vs_frequency',reason='the figure draws X in black over the black grid; not read. Its size follows from |Z| and R')],notes=notes+['Generated by partgen_sunlord_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%} at its low end.')
    return rec,low,err


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/'UPZ.pdf'
    text = pages(pdf)
    flat = re.sub(r'\s+',' ',' '.join(text))
    for e in PRINTED:
        if e not in flat and re.sub(r'\s','',e) not in re.sub(r'\s','',flat):
            print(f'not found in the text, seen on the page only: "{e}"')
    rows,figs = ratings(text),figures(pdf,len([t for t in text if t.strip()]))
    print(f'{len(rows)} rows, {len(figs)} figures; without a row: {sorted(set(figs)-set(rows))}; without a figure: {sorted(set(rows)-set(figs))}')
    failed = 0
    for part in a.parts or rows:
        try:
            rec,low,err = record(part,rows[part],figs[part],pdf,text)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        partlib.write(Path(a.out)/partlib.filename(part),rec)
        print(f'{part}: R at most {low:.1%} of the axis above |Z|, circuit error {err:.0%}')
    return 1 if failed else 0


if __name__=='__main__':
    sys.exit(main())
