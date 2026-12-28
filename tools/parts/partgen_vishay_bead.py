# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) of the Vishay ILHB high-current chip beads from the series sheet, whose figures are vector charts in one colour.

    python partgen_vishay_bead.py CACHE_DIR [--out records/ferrite_bead]

CACHE_DIR holds ILHB.pdf with its address in ILHB.pdf.url. CHARTS lists the figures in the order of the pages with the ends of their axes as printed; the decades are checked
against the ticks under the frame. The three lines are named by their course: |Z| is the largest everywhere, and of the others X is the one with the lower peak.
from_figure then tests that |Z| is sqrt(R^2+X^2) and that the figure meets the table.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it with --part MPN; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import math
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
import chosen
import figvec
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_chilisin_bead import from_figure
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import at,sig

# page: case size, ohm, lowest frequency in MHz, top of the axis in ohm; left to right, then down. Every axis ends at 10 000 MHz.
CHARTS = {2:[('0603',60,1,90),('0603',120,1,180),('0805',30,1,40),('0805',60,1,90),('0805',90,1,120),('0805',120,.1,200),('0805',250,1,300),('0805',600,1,600)],
          3:[('1206',50,1,70),('1206',75,1,100),('1206',120,1,160),('1206',500,1,600),('1206',600,1,600),('1806',60,1,100),('1812',120,1,200),('1812',600,1,700)],
          4:[('1812',1300,1,1800)]}
SIZES = {'0603':('0603 (1608 metric)',(1.6,.15),(.8,.15),(.8,.15)),'0805':('0805 (2012 metric)',(2.,.2),(1.25,.2),(.9,.2)),'1206':('1206 (3216 metric)',(3.2,.2),(1.6,.2),(1.1,.2)),
         '1806':('1806 (4516 metric)',(4.5,.25),(1.6,.2),(1.6,.2)),'1812':('1812 (4532 metric)',(4.5,.25),(3.2,.25),(1.5,.25))}


def table(page):
    """[(case size, ohm, MHz, ohm of the wire, A)]: the rows of the table; the size stands beside the middle row of its group, so the groups are counted off in GROUPS."""
    got = [tuple(float(v) for v in m) for m in re.findall(r'(?:^|\s)(\d+)\s+(50|60|100)\s+(0\.\d+)\s+(\d000|\d500)(?=\s|$)',page,re.M)]
    groups = (('0603',2),('0805',6),('1206',5),('1806',1),('1812',3))
    sizes = [s for s,n in groups for _ in range(n)]
    if len(got)!=len(sizes):
        raise ValueError(f'{len(got)} rows in the table')
    return {(s,int(z)):(mhz,sig(r*1e3),ma/1e3) for s,(z,mhz,r,ma) in zip(sizes,got,strict=True)}


def charts(pdf,page):
    """{(case size, ohm): (top of the axis, curves Z, R and X)} of a page."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    lines = [(w,l) for _,_,w,ls in figvec._paths(svg) for l in ls]
    box = lambda l:(min(p[0] for p in l),min(p[1] for p in l),max(p[0] for p in l),max(p[1] for p in l))
    rules = sorted({(round(min(l[0][0],l[1][0]),1),round(l[0][1],1),round(max(l[0][0],l[1][0]),1)) for _,c in lines if len(c) in (2,5) for l in zip(c,c[1:]) if abs(l[0][1]-l[1][1])<.01 and 160<abs(l[0][0]-l[1][0])<210},key=lambda r:r[1])
    curves = [l for _,l in lines if len(l)>5]
    words = figvec._words(str(pdf),page)
    out,frames = {},[]
    for x0,y1,x1 in rules:                                  # the lowest rule has the number 0 beside it, the highest the end of the axis
        if any(0<x0-x<14 and abs(y-y1)<4 and t=='0' for x,y,t,_,_ in words):
            y0 = min(r[1] for r in rules if abs(r[0]-x0)<2 and 0<=y1-r[1]<115)
            frames.append((x0,y0,x1,y1))
    frames.sort(key=lambda f:(round(f[1]/60),f[0]))
    if len(frames)!=len(CHARTS[page]):
        raise ValueError(f'p. {page}: {len(frames)} frames: {frames}')
    for (x0,y0,x1,y1),(size,ohm,low,top) in zip(frames,CHARTS[page],strict=True):
        title = [w for w in words if w[2]==f'ILHB-{size}' and x0<w[0]<x1 and 0<y0-w[1]<20]
        if len(title)!=1 or str(ohm) not in [w[2] for w in words if abs(w[1]-title[0][1])<2 and 0<w[0]-title[0][0]<60]:
            raise ValueError(f'p. {page}: the figure of {size} {ohm} ohm has another title')
        if not any(t==str(top) and abs(y-y0)<4 and 0<x0-x<14 for x,y,t,_,_ in words):
            raise ValueError(f'{size} {ohm} ohm: the axis does not end at {top}')
        n = 4-math.log10(low)
        ticks = [l[0][0] for _,l in lines if len(l)==2 and abs(l[0][0]-l[1][0])<.01 and abs(l[0][1]-l[1][1])<4 and abs(max(l[0][1],l[1][1])-y1)<4 and x0-1<l[0][0]<x1+1]
        for d in range(1,int(n)):
            for m in (1,2,5):
                x = x0+(x1-x0)*(d-1+math.log10(m))/n
                if ticks and min(abs(t-x) for t in ticks)>.6:
                    raise ValueError(f'{size} {ohm} ohm: no tick at {m*low*10**(d-1):g} MHz')
        own = [sorted(l) for l in curves if x0-1<box(l)[0] and box(l)[2]<x1+1 and y0-1<box(l)[1]<y1]
        own = [l[:next((i for i,q in enumerate(l) if q[1]>y1+1),len(l))] for l in own]       # one X goes on below zero, outside the frame, where the sheet does not show it
        own.sort()
        joined = []
        for l in own:
            last = next((j for j in joined if math.dist(j[-1],l[0])<.3),None)
            if last:
                last += l[1:]
            else:
                joined.append(list(l))
        if len(joined)!=3:
            raise ValueError(f'{size} {ohm} ohm: {len(joined)} curves')
        lines3 = [[(low*10**(n*(x-x0)/(x1-x0)),top*(y1-y)/(y1-y0)) for x,y in l] for l in joined]
        f = [1.1**i for i in range(-10,90)]
        f = [q for q in f if all(at(c,q) is not None for c in lines3)]
        lines3.sort(key=lambda c:-sum(at(c,q) for q in f))
        Z = lines3[0]
        X,R = sorted(lines3[1:],key=lambda c:max(p[1] for p in c))
        out[size,ohm] = page,top,dict(Z=Z,R=R,X=X)
    return out


def record(size,ohm,row,fig,src):
    mhz,dcr,amps = row
    page,top,curve = fig
    zeros = len(str(ohm))-2
    code = f'{str(ohm)[:2]}{zeros}'
    part = f'ILHB{size}ER{code}V'
    loc,floc = f'p. 1 Standard Electrical Specifications, ILHB-{size}, {ohm} ohm',f'p. {page} figure ILHB-{size} {ohm} ohm'
    said = 'temperature not stated'
    lim = dict(min=sig(.75*ohm),typ=float(ohm),max=sig(1.25*ohm),cond=f'{mhz:g} MHz, {said}',src='sheet',loc=loc)
    P = {'impedance_100MHz_ohm':lim}
    if mhz!=100:
        P = {'impedance_100MHz_ohm':dict(typ=sig(at(curve['Z'],100.),3),cond=f'100 MHz, {said}; the table rates this part at {mhz:g} MHz only',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=f'+-{sig(.01*top,2):g} ohm (1 % of the axis)'),
             f'impedance_{mhz:g}MHz_ohm':lim}
    P['dcr_mohm'] = dict(max=dcr,cond=f'DC, {said}',src='sheet',loc=loc)
    P['rated_current_A'] = dict(max=amps,cond='DC; the sheet does not say what the rating is based on',src='sheet',loc=loc)
    for k,a in (('min',-55.),('max',125.)):
        P[f'temperature_{k}_C'] = {k:a,'cond':'operating temperature','src':'sheet','loc':'p. 1 Environmental Specifications'}
    C,srf,notes,off,zf = from_figure(curve,top,mhz,lim,floc)
    if srf:
        P['srf_MHz'] = srf
    case,L,W,T = SIZES[size]
    for n,(a,t) in (('length',L),('width',W),('thickness',T)):
        P[f'body_{n}_mm'] = dict(min=sig(a-t),typ=a,max=sig(a+t),cond='',src='sheet',loc=f'p. 1 Dimensions, size {size}')
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Vishay',**{'class':'ferrite_bead'},status='research record',
               summary=f'Vishay ILHB high-current multilayer ferrite bead, {ohm:g} ohm at {mhz:g} MHz, {amps:g} A, {dcr:g} mohm maximum, {case}',family='Vishay ILHB high-current multilayer ferrite bead',
               variants=[f'{part}: ER is the package code (p. 1), V stands for ±25 %'],sources=src,
               package=dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[1])],pins=dict(TWO_ENDS),src='sheet',loc=f'p. 1 Dimensions, size {size}; body height: the maximum'),
               params=P,curves=C,gaps=[dict(key='lands_mm',reason='the sheet recommends no land pattern'),dict(key='impedance_vs_dc_bias',reason='the sheet has no curve or value under DC current')],
               notes=notes+['Generated by partgen_vishay_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%}.')
    return rec,off,err,zf


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('--part',action='append',default=[],help='also write this part into the library')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/'ILHB.pdf'
    pages = subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f')
    for s in ('Revision: 06-Dec-16','Document Number: 34102','Operating Temperature: -55 °C to +125 °C'):
        if s not in pages[0]:
            raise ValueError(f'not in the sheet: {s}')
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f'Vishay Dale ILHB data sheet, document 34102, revision 06-Dec-16 ({sum(bool(p.strip()) for p in pages)} pages)')]
    rows = table(pages[0])
    figs = {}
    for page in CHARTS:
        figs.update(charts(pdf,page))
    if set(rows)!=set(figs):
        raise ValueError(f'rows and figures differ: {set(rows)^set(figs)}')
    failed = 0
    for key,row in rows.items():
        try:
            rec,off,err,zf = record(*key,row,figs[key],src)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError) as e:
            failed += 1
            print(f'{key}: FAILED {type(e).__name__} {e}')
            continue
        chosen.write(a.out,rec,a.part)
        print(f'{rec["mpn"]}: {row}, figure {zf:.4g} ohm, |Z| against R and X {off:.1%}, circuit error {err:.0%}')
    return 1 if chosen.absent(a.part) or failed else 0


if __name__=='__main__':
    sys.exit(main())
