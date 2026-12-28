# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Bourns MH high-current chip beads from the series data sheet (REV. 12/18).

    python partgen_bourns_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead]

CACHE_DIR holds bourns_mh.pdf with its address in bourns_mh.pdf.url. The figures are vector drawings; grid and curves lie under different
transforms, so figvec gives the frames and the curves are taken from the page by place and shade (|Z| darkest, X lightest). A part is
refused unless |Z| at 100 MHz lies inside the rated tolerance and |Z|^2 = R^2 + X^2 holds where all three curves are drawn.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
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
import figcurves
import figvec
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import FLOOR,READ,at,sig

# figures in reading order with the top of the impedance axis; "log": three decades below the top
FIGURES = {1:'3261-601Y 800 2029-070Y log 2029-100Y log',
           2:'2029-300Y log 2029-400Y 100 2029-600Y 120 2029-800Y 200 2029-101Y 300 2029-121Y 300 2029-151Y 400 2029-221Y 600 2029-301Y 600',
           3:'2029-401Y 800 2029-471Y 800 2029-601Y 800 1608-100Y 30 1608-300Y log 1608-600Y 160 1608-800Y 160 1608-101Y 400 1608-121Y 300',
           4:'1608-151Y 300 1608-181Y 400 1608-221Y 400 1608-301Y 400 1608-471Y 800 1608-601Y 800'}
EXTRA = {3:(71.,210.,201.9,340.5)}      # MH2029-401Y: its grid is split over two transforms; the ends of its lines
# p. 5: case, A, B, C (mm, tolerance), G, H, I
SIZES = {'3261':('1206 (3216 metric)',(3.2,.2),(1.6,.2),(1.1,.2),2.,1.4,1.1),'2029':('0805 (2012 metric)',(2.,.2),(1.2,.2),(.9,.2),1.,1.,1.),
         '1608':('0603 (1608 metric)',(1.6,.15),(.8,.2),(.8,.2),.7,.7,.7)}
LOG_READ = .035                     # relative: 0.5 % of three decades


def rows(pdf):
    text = subprocess.run(['pdftotext','-layout','-f','1','-l','1',str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    return {m[1]:tuple(float(v) for v in m.groups()[1:]) for m in re.finditer(r'(MH\d{4}-\d{3}Y)\s+(\d+) ±25 %\s+(\d+)\s+(\d\.\d)',text)}


def page_curves(pdf,page):
    names = FIGURES[page].split()
    boxes = [f['frame'] for f in figvec.figures(str(pdf),page,tol=.013)]
    if page in EXTRA:
        boxes.insert(0,EXTRA[page])
    if len(boxes)*2!=len(names):
        raise ValueError(f'p. {page}: {len(boxes)} frames for {len(names)//2} figures')
    words = [(x,y,t) for x,y,t,_,_ in figvec._words(str(pdf),page)]
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    lines = [(float(col[4:].split('%')[0]),l) for _,col,_,ls in figvec._paths(svg) for l in ls if len(l)>7 and not figvec._straight(l)]
    out = {}
    for (x0,y0,x1,y1),name,top in zip(boxes,names[::2],names[1::2]):
        title = ''.join(t for x,y,t in sorted(w for w in words if x0-10<w[0]<x1+10 and y0-19<w[1]<y0-7))
        if name.replace('-','') not in title.replace('-',''):
            raise ValueError(f'p. {page}: the figure of {name} is titled {title!r}')
        log = top=='log'
        top = 100. if log else float(top)
        if not any(abs(y-y0)<4 and t==f'{top:g}' for x,y,t in words if x0-30<x<x0):
            raise ValueError(f'{name}: no label {top:g} at the top of the axis')
        mine = sorted((shade,l) for shade,l in lines if all(x0-3<x<x1+3 and y0-3<y<y1+3 for x,y in l))
        if len(mine)!=3:
            raise ValueError(f'{name}: {len(mine)} curves')
        curve = {}
        for k,(_,l) in zip('ZRX',mine):
            pts = []
            for x,y in (l if l[0][0]<l[-1][0] else l[::-1]):
                f = 1000**((x-x0)/(x1-x0))
                u = (y1-y)/(y1-y0)
                if 0<=u<=1 and .97<f<1035 and (not pts or f>pts[-1][0]*1.0005):
                    pts.append((min(max(f,1.),1000.),1e-3*top*1000**u if log else top*u))
            curve[k] = pts
        out['MH'+name] = page,top,log,curve
    return out


def record(part,row,fig,pdf):
    z,dcr,amps = row
    page,top,log,curve = fig
    size = part[2:6]
    case,L,W,T,gap,across,along = SIZES[size]
    raw = pdf.read_bytes()
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(raw).hexdigest(),revision='Bourns "MH Series High Current Chip Ferrite Beads", REV. 12/18')]
    loc,floc = f'p. 1 Electrical Specifications, row {part}',f'p. {page} figure {part}'
    said,notes = 'temperature not stated',[]
    P = {'impedance_100MHz_ohm':dict(min=sig(.75*z),typ=z,max=sig(1.25*z),cond=f'100 MHz, {said}',src='sheet',loc=loc),
         'dcr_mohm':dict(max=dcr,cond=f'DC, {said}',src='sheet',loc=loc),
         'rated_current_A':dict(max=amps,cond='DC; temperature rise at most 40 °C, board and ambient temperature not stated',src='sheet',loc=loc+'; meaning: General Specifications, Rated Current')}
    for k,a in (('min',-55.),('max',125.)):
        P[f'temperature_{k}_C'] = {k:a,'cond':'operating temperature','src':'sheet','loc':'p. 1 General Specifications'}
    Z,R,X = (curve[k] for k in 'ZRX')
    off = []
    for f in (1.1**i for i in range(1,72)):             # half a line width in frequency is allowed, for the steep flanks
        v = [[at(c,f*q) for q in (1/1.05,1.,1.05)] for c in (Z,R,X)]
        if all(q is not None for c in v for q in c):
            m = [math.hypot(a,b) for a in v[1] for b in v[2]]
            off.append(max(0.,min(m)-max(v[0]),min(v[0])-max(m))/(v[0][1] if log else top))
    if len(off)<8 or max(off)>(.15 if log else .05):
        raise ValueError(f'|Z| is not sqrt(R^2+X^2): {max(off,default=9):.1%}, {len(off)} readings')
    z100,lim = at(Z,100.),P['impedance_100MHz_ohm']
    if not lim['min']<=z100<=lim['max']:
        raise ValueError(f'the figure gives {z100:.3g} ohm at 100 MHz, the table {z:g}')
    if abs(z100/z-1)>.1:
        notes.append(f"The |Z| curve gives {sig(z100,3):g} ohm at 100 MHz, the table {z:g} ohm: both are Bourns', the difference is inside the tolerance.")
    unc = f'+-{LOG_READ:.1%} of the value (0.5 % of a logarithmic axis of three decades)' if log else f'+-{sig(READ*top,2):g} ohm (0.5 % of the axis)'
    floor = .15 if log else min(FLOOR*top,.9*z100)
    C = {}
    for key,k,pts in (('impedance','Z',Z),('resistance','R',R),('reactance','X',X)):
        high = [i for i,(_,v) in enumerate(pts) if v>=floor]
        pts = pts[high[0]:high[-1]+1]
        if log:
            f0,f1 = pts[0][0],pts[-1][0]
            n = max(8,round(12*math.log10(f1/f0)))
            pts = [(f0*(f1/f0)**(i/n),0) for i in range(n+1)]
            pts = [[sig(f),sig(at(curve[k],min(max(f,curve[k][0][0]),curve[k][-1][0])),3)] for f,_ in pts]
        else:
            pts = figcurves.thin_for_readers(pts,READ*top)
        extra = '; the drawing starts where X leaves the line of |Z|' if k=='X' and log and X[0][0]>3 else ''
        C[key+'_vs_frequency'] = dict(x='frequency_MHz',y=key+'_ohm',points=pts,cond=f'temperature and DC bias not stated; parts of the curve below {sig(floor,2):g} ohm not read{extra}',
                                      src='sheet',loc=floc+f', curve {k}',method='digitized',uncertainty=unc)
    C['reactance_vs_frequency']['note'] = 'The figure shows positive (inductive) reactance only; above the zero crossing the size follows from |Z| and R.'
    peak = max(Z,key=lambda p:p[1])
    if peak[0]<800:
        P['srf_MHz'] = dict(typ=sig(peak[0],3),cond=f'frequency of the largest |Z|, {sig(peak[1],3):g} ohm',src='sheet',loc=floc+', maximum of curve Z',method='digitized',uncertainty='+-10 % (flat maximum)')
    for n,(a,t),letter in (('length',L,'A'),('width',W,'B'),('thickness',T,'C')):
        P[f'body_{n}_mm'] = dict(min=sig(a-t),typ=a,max=sig(a+t),cond='',src='sheet',loc=f'p. 5 Product Dimensions, {size}, {letter}')
    c = sig((gap+along)/2)
    package = dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[1])],pins=dict(TWO_ENDS),lands_mm=[[1,-c,0,along,across],[2,c,0,along,across]],src='sheet',
                   loc=f'p. 5 Product Dimensions, {size}; Recommended Land Pattern: gap G {gap:g}, land length I {along:g}, land width H {across:g} mm; body height: the maximum')
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Bourns',**{'class':'ferrite_bead'},status='research record',
               summary=f'Bourns MH high-current chip ferrite bead, {z:g} ohm at 100 MHz, {amps:g} A, {dcr:g} mohm maximum, {case}',
               family='Bourns MH high-current multilayer chip ferrite bead',variants=[f'Bourns calls the size {size}'],sources=src,package=package,params=P,curves=C,
               gaps=[dict(key='impedance_vs_dc_bias',reason='the sheet has no curve or value under DC current')],notes=notes+['Generated by partgen_bourns_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%}.')
    return rec,max(off),err,z100


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/'bourns_mh.pdf'
    table,figs = rows(pdf),{}
    for page in FIGURES:
        figs.update(page_curves(pdf,page))
    print(f'{len(table)} rows, {len(figs)} figures; without a partner: {sorted(set(table)^set(figs))}')
    failed = 0
    for part in a.parts or table:
        try:
            rec,off,err,z100 = record(part,table[part],figs[part],pdf)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        chosen.write(a.out,rec,a.parts)
        print(f'{part}: figure {z100:.4g} ohm at 100 MHz, |Z| against R and X {off:.1%}, circuit error {err:.0%}')
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
