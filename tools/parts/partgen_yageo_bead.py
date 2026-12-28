# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Yageo (Pulse, Chilisin) BBBK, BBFY, BBGK, BBPY, BBSY, BBUP and ABUP chip beads from the series sheets.

    python partgen_yageo_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead] [--overlay DIR]

CACHE_DIR holds one sheet per series and size (SHEETS) with its address in <name>.pdf.url. The tables are text; the figures, the drawings and
the land tables are pictures. The order of the figures and the tops of their axes were read from the pages by eye (FIGURES); the program finds
the frame in each picture, checks its grid against the axes and follows |Z| (red), R (navy) and X (magenta) by colour with rasterfig.py. A part
is refused unless |Z| at 100 MHz lies inside the rated tolerance and |Z|^2 = R^2 + X^2 holds. --overlay draws what was read: look at it.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
"""
import argparse
import base64
import datetime
import hashlib
import io
import math
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

import _haslam  # noqa: F401
import chosen
import figcurves
import rasterfig
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import FLOOR,at,sig

# sheet: series, size, value code and top of the impedance axis (ohm) of each figure in reading order; "=" a second print of the figure before
SHEETS = {
    'BBBK1608':('BBBK','160808','100 16 110 18 300 50 310 45 600 90 800 120 101 180 121 200 221 400 301 450 471 700 601 800 102 1200 152 2000 182 2000 202 2500 222 2500 252 3000 272 4000'),
    'BBBK2012':('BBBK','201209','600 100 800 120 121 180 221 300 301 450 431 600 471 600 601 700 102 1000 122 1200 152 1800 202 2500 222 2500 252 3500 272 3500'),
    'BBFY1005':('BBFY','100505','121 200 221 350'),
    'BBGK1608':('BBGK','160808','100 18 110 18 300 50 400 70 500 80 600 90 700 120 800 140 101 180 121 200 151 250 181 300 201 350 221 350 301 450 331 500 471 600 601 800 102 1200 152 2000'),
    'BBPY1005':('BBPY','100505','100 16 250 45 300 50 320 50 400 70 500 80 600 120 680 110 700 110 = 0 800 140 101 160 121 180 = 0 151 220 181 260 221 350 601 800 102 1200'),
    'BBPY1608':('BBPY','160808','100 18 110 18 190 30 220 35 250 35 260 35 300 50 330 50 400 70 470 70 500 90 600 100 680 120 700 120 750 140 800 140 101 160 121 200 151 250 181 300 201 350 221 350 241 400 301 450 331 500 471 600 601 800 102 1200 122 1400 152 1600'),
    'BBPY2012':('BBPY','201209','100 18 110 18 170 25 300 50 500 100 600 90 700 100 800 120 101 160 121 180 221 300 301 450 331 400 471 600 601 700 102 1200 152 2000'),
    'BBPY3216':('BBPY','321611','100 20 110 25 300 50 320 50 330 50 400 60 500 80 600 100 700 120 800 120 101 140 121 180 151 200 201 300 221 300 301 350 331 400 391 450 401 450 471 500 501 500 601 800 102 1200 122 1600 152 1600'),
    'BBSY0603':('BBSY','060303','100 16 600 140 121 200 241 500'),
    'BBSY1005':('BBSY','100505','100 18 110 18 150 30 190 35 220 45 300 45 320 50 330 60 400 80 470 60 500 80 600 90 700 100 750 140 800 140 900 200 101 200 121 200 151 250 181 300 221 400 241 450 301 500 331 500 471 900 481 1000 601 1000 102 2000 182 3000 222 3000'),
    'BBUP1005':('BBUP','100505','300 60 330 60 600 100 800 120 121 200 181 300 221 350 331 500 471 600'),
    'BBUP1608':('BBUP','160808','100 14 300 50 600 90 700 100 101 160 121 200 181 250 221 300'),
    'BBUP2012':('BBUP','201209','150 25 220 40 300 50 310 45 500 70 600 90 800 100 101 140 121 140 201 350 221 300 301 350 331 400'),
    'ABUP':('ABUP','160808','300 50 101 160 121 200 181 250 221 250'),
}
THREE = {'BBSY00100505150Y00'}      # the frequency axis ends at 1 GHz, the others at 10 GHz
SWAPPED = {'BBSY00060303121Y00'}    # its legend gives |Z| in navy and R in red
# case, body A, B, C with tolerance, land table A (gap), B (overall), C (width) in mm; the same on every sheet of a size
SIZES = {'060303':('0201 (0603 metric)',(.6,.03),(.3,.03),(.3,.03),(.2,.3),(.75,1.05),(.3,.3)),'100505':('0402 (1005 metric)',(1.,.1),(.5,.1),(.5,.1),(.4,.4),(1.2,1.4),(.5,.5)),
         '160808':('0603 (1608 metric)',(1.6,.15),(.8,.15),(.8,.15),(.7,.8),(1.8,2.),(.6,.8)),'201209':('0805 (2012 metric)',(2.,.2),(1.25,.2),(.9,.2),(1.,1.2),(2.6,4.),(1.,1.4)),
         '321611':('1206 (3216 metric)',(3.2,.2),(1.6,.2),(1.1,.2),(2.,2.4),(4.2,5.2),(1.3,1.9))}
DERATED = (6.,3.,2.,1.)             # A: the lines of the derating chart, which all end at 1 A at 125 °C
INK = {'Z':(200,40,45),'R':(35,35,95),'X':(205,60,205)}
READ = .006                         # of the axis: a third of a picture element of about 230


def pages(pdf):
    return subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f')


def rows(text,series,size):
    """{part with tolerance Y: (page, ohm at 100 MHz, ohm at 1 GHz or None, test MHz, ohm DC, A)}."""
    out = {}
    for page,t in enumerate(text,1):
        for m in re.finditer(rf'^ *({series}00{size}(\d{{3}}))[^\w\s]?Y?(00|HP)\s+(\d+)\s+(?:(\d+)\s+)?(\d+)(?: MHz,200 mV|/1000)\s+([\d.]+)\s+(\d+)\s*$',t,re.M):
            out[m[1]+'Y'+m[3]] = page,float(m[4]),float(m[5]) if m[5] else None,float(m[6]),float(m[7]),float(m[8])/1e3
    return out


def pictures(pdf,page):
    """The figures of a page in reading order, in their own elements."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    data = {m[1]:m[2] for m in re.finditer(r'<image id="([^"]+)"[^>]*?xlink:href="data:image/[a-z]+;base64,([^"]*)"',svg)}
    got = []
    for m in re.finditer(r'<use xlink:href="#([^"]+)" transform="matrix\(([^)]*)\)"',svg):
        x,y = (float(v) for v in m[2].split(',')[4:])
        im = Image.open(io.BytesIO(base64.b64decode(data[m[1]]))).convert('RGB') if m[1] in data else None
        if im and im.width>450 and 250<im.height<420:
            got.append((y,x,im))
    got.sort(key=lambda t:t[:2])
    lines = []
    for t in got:
        if lines and t[0]-lines[-1][-1][0]<20:
            lines[-1].append(t)
        else:
            lines.append([t])
    return [t[2] for l in lines for t in sorted(l,key=lambda t:t[1])]


def frame(a,decades,top):
    """(left, top, right, bottom) of the grid, the rows of its lines, and how well vertical lines lie at the ticks. The horizontal lines have
    to divide the axis into equal steps of 1, 2, 4 or 5 times a power of ten."""
    dark = a.mean(2)<222
    run,best = np.zeros(dark.shape,int),[]
    for i in range(1,dark.shape[1]):
        run[:,i] = np.where(dark[:,i],run[:,i-1]+1,0)
    for y in range(dark.shape[0]):
        x = int(run[y].argmax())
        if run[y,x]>380:
            best.append((y,x-run[y,x]+1,x))
    if not best:
        raise ValueError('no frame')
    left,right = float(np.median([b[1] for b in best])),float(np.median([b[2] for b in best]))
    v = 255-a[:,int(left)+3:int(right)-3].mean(2).mean(1)
    rows = [q for q in rasterfig.peaks(np.clip(v-np.median(v),0,None),15.) if any(abs(q-b[0])<2 for b in best)]
    y0,y1 = rows[0],rows[-1]
    n = next((n for n in range(2,21) if all(abs(q-y0-round((q-y0)/(y1-y0)*n)*(y1-y0)/n)<1.6 for q in rows) and len(rows)>=.75*(n+1)),None)
    step = top/n if n else 0
    fit = rasterfig.grid_fit(a,(left,y0,right,y1),rasterfig.log_ticks(1,10**decades),[0,1])[0]
    if fit<.85 or not n or min(abs(step/10**math.floor(math.log10(step)+1e-9)-s) for s in (1,2,4,5))>1e-6:
        raise ValueError(f'axes: grid fit {fit:.2f}, {n} steps up to {top:g}, lines {[round(q) for q in rows]}')
    return (left,y0,right,y1),[y0+k*(y1-y0)/n for k in range(n+1)]


def black_ink(a,box,rows,colours):
    """The picture with nothing but the dark strokes that are neither grid lines nor of the colours given, in blue: the curve printed almost black."""
    x0,y0,x1,y1 = box
    dark = 255-a.mean(2)
    u,v,s = rasterfig.chroma(a)
    off = np.zeros(dark.shape,bool)
    for c in colours:
        cu,cv,cs = (float(k[0]) for k in rasterfig.chroma(np.array([c],float)))
        off |= (s>38)&((u*cu+v*cv)/np.maximum(s*cs,1e-9)>.8)
    for ax in (0,1):
        off = off|np.roll(off,1,ax)|np.roll(off,-1,ax)
    for q in rows:                                      # a line is one element wide or shared by two
        off[int(math.floor(q)):int(math.ceil(q))+1] = True
    col = np.median(dark[int(y0)+3:int(y1)-3],0)
    off |= (col>30)[None]|(np.median(dark[:,int(x0)+3:int(x1)-3],1)>30)[:,None]
    ink = np.where(off,0,np.clip(dark-55,0,None))
    ink[:,:int(x0)+2] = ink[:,int(x1)-1:] = 0
    ink[:int(y0)] = ink[int(y1)+1:] = 0
    return np.stack([255-ink,255-ink,np.full(ink.shape,255.)],2)


def read(im,part,top):
    a = np.asarray(im).astype(float)
    decades = 3 if part in THREE else 4
    box,rows = frame(a,decades,top)
    red,navy = 'RZ' if part in SWAPPED else 'ZR'
    ink = {red:INK['Z'],'X':INK['X']}
    curve = {}
    for k in (red,'X',navy):
        if k==navy:
            pic,colour,others,strong = black_ink(a,box,rows,ink.values()),(0,0,255),[],25.
        else:
            pic,colour,others,strong = a,ink[k],[v for q,v in ink.items() if q!=k],30.
        got,pieces = [],[]
        for _ in range(6):                              # a grid line under the curve or another curve on top may cut it
            p = rasterfig.follow(pic,box,colour,others,least=strong,near=.86,jump=.2,gap=14,taken=pieces)
            if len(p)<10:
                break
            pieces.append(p)
            clear = all(p[0][0]>q[-1][0] or p[-1][0]<q[0][0] for q in pieces[:-1])
            near = min((min(abs(p[0][0]-q[-1][0]),abs(q[0][0]-p[-1][0])),abs(p[0][1]-q[-1][1]) if p[0][0]>q[-1][0] else abs(q[0][1]-p[-1][1])) for q in pieces[:-1]) if pieces[1:] else (0,0)
            if clear and near[1]<.3:                    # else it is another curve in a blend of colours
                got += [(10**(decades*f),top*v) for f,v in rasterfig.smooth(p,.008)]
        curve[k] = sorted(got)
    curve['R'] = [p for p in curve['R'] if curve['Z'] and p[0]<1.05*curve['Z'][-1][0]]
    return top,box,curve,decades


def patched(curve,top,x0hz=1.):
    """Curves with their holes closed: where R and |Z| lie on one another by the one on top, else from the other two by |Z|^2 = R^2 + X^2."""
    out = {}
    Z,R,X = (curve[k] for k in 'ZRX')
    for k,own in (('Z',Z),('R',R),('X',X)):
        pts = list(own)
        for a,b in zip(own,own[1:]):
            if b[0]/a[0]>1.12:
                other = {'Z':R,'R':Z}.get(k)
                under = other and all(at(other,q[0]) is not None and abs(at(other,q[0])-q[1])<.035*top for q in (a,b))
                if under:                               # near the peak, where R and |Z| lie on one another
                    pts += [q for q in other if a[0]<q[0]<b[0]]
                    continue
                for f in (a[0]*(b[0]/a[0])**(i/8) for i in range(1,8)):
                    z,r,x = at(Z,f),at(R,f),at(X,f)
                    v = math.hypot(r,x) if k=='Z' and r is not None and x is not None else None
                    if k=='R' and z is not None and x is not None and z>1.02*x:
                        v = math.sqrt(z*z-x*x)
                    if v is not None:
                        pts.append((f,v))
        out[k] = sorted(pts)
    return out


def record(part,sheet,row,fig,figpage,text,pdf):
    page,z,z1g,test,dcr,amps = row
    top,_,curve,decades = fig
    series,size,_ = SHEETS[sheet]
    case,L,W,T,A,B,G = SIZES[size]
    raw = pdf.read_bytes()
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(raw).hexdigest(),
                revision=f'Yageo Group "{series}00{size} Series Specification", {len([t for t in text if t.strip()])} pages, no revision printed')]
    loc,floc = f'p. {page} Electrical Characteristics, row {part[:15]}',f'p. {figpage} Graph, figure {part}'
    said,notes = 'temperature not stated',[]
    key = 'impedance_100MHz_ohm'
    P = {}
    if test==100:
        P[key] = dict(min=sig(.75*z),typ=z,max=sig(1.25*z),cond=f'100 MHz, 200 mV, {said}; tolerance code Y' if z1g is None else f'100 MHz, {said}; tolerance code Y',src='sheet',loc=loc)
    else:
        P[f'impedance_{test:g}MHz_ohm'] = dict(min=sig(.75*z),typ=z,max=sig(1.25*z),cond=f'{test:g} MHz, 200 mV, {said}; tolerance code Y',src='sheet',loc=loc)
    if z1g:
        P['impedance_1GHz_ohm'] = dict(min=sig(.6*z1g),typ=z1g,max=sig(1.4*z1g),cond=f'1 GHz, {said}',src='sheet',loc=loc)
    P['dcr_mohm'] = dict(max=sig(dcr*1e3),cond=f'DC, {said}',src='sheet',loc=loc)
    derated = series in ('BBPY','BBUP','ABUP') and amps>1
    P['rated_current_A'] = dict(max=amps,cond='DC; temperature rise at most 30 °C, board not stated'+('; up to 85 °C, derated above' if derated else ''),src='sheet',loc=loc+'; note 2')
    if derated and amps in DERATED:
        P['rated_current_125C_A'] = dict(max=1.,cond=f'DC, operating temperature 125 °C; straight line from {amps:g} A at 85 °C',src='sheet',loc=f'p. {page} derating chart, line {amps:g} A',method='digitized',uncertainty='+-0.05 A')
    elif derated:
        notes.append('The derating chart has lines for 6, 3, 2 and 1 A only; they are flat up to 85 °C and all end at 1 A at 125 °C.')
    for k,v in (('min',-55.),('max',125.)):
        P[f'temperature_{k}_C'] = {k:v,'cond':'operating temperature'+(', self-heating included' if re.search(r'1\.Operating[^\n]*self',text[page-1]) else ''),'src':'sheet','loc':f'p. {page} note 1'}
    raw_curve = curve
    if min(len(curve[k]) for k in 'ZRX')<40:
        raise ValueError(f"readings {[len(curve[k]) for k in 'ZRX']}")
    off = []
    q1 = 10**(decades/440)                              # one element in frequency is allowed, for the steep flanks
    for f in (1.1**i for i in range(1,80)):
        v = [[at(c,f*q) for q in (1/q1,1.,q1)] for c in (raw_curve[k] for k in 'ZRX')]
        if all(q is not None for c in v for q in c):
            m = [math.hypot(a,b) for a in v[1] for b in v[2]]
            off.append(max(0.,min(m)-max(v[0]),min(v[0])-max(m))/top)
    if len(off)<8 or max(off)>.04:
        raise ValueError(f'|Z| is not sqrt(R^2+X^2): {max(off,default=9):.1%} of the axis, median {np.median(off):.1%}, {len(off)} readings')
    curve = patched(curve,top)
    Z,R,X = (curve[k] for k in 'ZRX')
    for k in 'ZR':
        hole = max(((b[0]/a[0],a[0]) for a,b in zip(curve[k],curve[k][1:]) if a[1]>.06*top),default=(1,0))
        if hole[0]>1.25:
            raise ValueError(f'{k} has a hole at {hole[1]:.3g} MHz, {hole[0]:.2f} wide')
    if R[-1][0]<.4*Z[-1][0]:
        raise ValueError(f'R is read up to {R[-1][0]:.3g} MHz only, |Z| up to {Z[-1][0]:.3g} MHz')
    zt,lim = at(Z,test),P[key if test==100 else f'impedance_{test:g}MHz_ohm']
    if zt is None or not lim['min']<=zt<=lim['max']:
        raise ValueError(f'the figure gives {zt} ohm at {test:g} MHz, the table {z:g}')
    if abs(zt/z-1)>.1:
        notes.append(f"The |Z| curve gives {sig(zt,3):g} ohm at {test:g} MHz, the table {z:g} ohm: both are Yageo's, the difference is inside the tolerance.")
    z100 = at(Z,100.)
    unc = f'+-{sig(2*READ*top,2):g} ohm ({2*READ:.1%} of the axis)'
    if test!=100:
        P[key] = dict(typ=sig(z100,3),cond=f'100 MHz, {said}; the sheet rates this part at {test:g} MHz',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=unc)
    floor = min(FLOOR*top,.9*z100)
    C = {}
    for name,k,pts in (('impedance','Z',Z),('resistance','R',R),('reactance','X',X)):
        high = [i for i,(_,v) in enumerate(pts) if v>=floor]
        pts = pts[high[0]:high[-1]+1]
        C[name+'_vs_frequency'] = dict(x='frequency_MHz',y=name+'_ohm',points=figcurves.thin_for_readers(pts,READ*top),
                                       cond=f'{said}, DC bias not stated; parts of the curve below {sig(floor,2):g} ohm not read'+('; where another curve covers it, |Z| near the peak and sqrt(|Z|^2-X^2) elsewhere' if k=='R' and len(R)>len(raw_curve['R']) else '; where another curve covers it, R near the peak and sqrt(R^2+X^2) elsewhere' if k=='Z' and len(Z)>len(raw_curve['Z']) else ''),
                                       src='sheet',loc=floc+f', curve {k}',method='digitized',uncertainty=unc)
    peak = max(Z,key=lambda p:p[1])
    if peak[0]<.8*Z[-1][0]:
        P['srf_MHz'] = dict(typ=sig(peak[0],3),cond=f'frequency of the largest |Z|, {sig(peak[1],3):g} ohm',src='sheet',loc=floc+', maximum of curve Z',method='digitized',uncertainty='+-10 % (flat maximum)')
    if z1g is None and Z[-1][0]>=1000:
        P['impedance_1GHz_ohm'] = dict(typ=sig(at(Z,1000.),3),cond=f'1 GHz, {said}',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=unc)
    for n,(v,t),letter in (('length',L,'A'),('width',W,'B'),('thickness',T,'C')):
        P[f'body_{n}_mm'] = dict(min=sig(v-t),typ=v,max=sig(v+t),cond='',src='sheet',loc=f'p. {page} Configuration and Dimensions, {letter}')
    land = next(i for i,t in enumerate(text,1) if 'Recommended Land' in t)
    a,b,c = (sum(v)/2 for v in (A,B,G))
    rng = lambda v:f'{v[0]:g} to {v[1]:g}' if v[0]!=v[1] else f'{v[0]:g}'
    package = dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[1])],pins=dict(TWO_ENDS),lands_mm=[[1,-sig((a+b)/4),0,sig((b-a)/2),sig(c)],[2,sig((a+b)/4),0,sig((b-a)/2),sig(c)]],src='sheet',
                   loc=f'p. {page} Configuration and Dimensions; p. {land} Recommended Land Pattern: gap A {rng(A)}, overall B {rng(B)}, width C {rng(G)} mm, mid values; body height: the maximum')
    grade = 'AEC-Q200 ' if series=='ABUP' else ''
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Yageo',**{'class':'ferrite_bead'},status='research record',
               summary=f'Yageo {series} {grade}chip ferrite bead, {z:g} ohm at {test:g} MHz, {amps:g} A, {sig(dcr*1e3):g} mohm maximum, {case}',
               family=f'Yageo {series} multilayer chip ferrite bead'+(' (AEC-Q200)' if grade else ''),
               variants=[part[:15]+'T'+part[16:]+' (tolerance ±30 %)'] if z1g is None else [],sources=src,package=package,params=P,curves=C,
               gaps=[dict(key='impedance_vs_dc_bias',reason='the sheet has no curve or value under DC current')],notes=notes+['Generated by partgen_yageo_bead.py.'])
    if not rec['variants']:
        del rec['variants']
    err = bead.circuit(rec).error()
    if err>.25:                                         # every good reading of these sheets fits within 12 %
        raise ValueError(f'the fitted circuit misses the curve by {err:.0%}: a curve is taken for another')
    return rec,max(off),err,zt


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    ap.add_argument('--overlay')
    a = ap.parse_args(argv)
    failed = 0
    for sheet,(series,size,said) in SHEETS.items():
        pdf = Path(a.cache)/(sheet+'.pdf')
        if a.parts and not any(p.startswith(f'{series}00{size}') for p in a.parts):
            continue
        text = pages(pdf)
        table = rows(text,series,size)
        first = next(i for i,t in enumerate(text,1) if re.search(r'^\s*\d+\s*Graph',t,re.M))
        ims = [(p,im) for p in range(first,len(text)+1) if text[p-1].strip() for im in pictures(pdf,p)]
        names = said.split()
        codes = [(names[i],float(names[i+1])) for i in range(0,len(names),2)]
        if len(ims)!=len(codes):
            raise SystemExit(f'{sheet}: {len(ims)} figures, {len(codes)} expected')
        tail = 'HP' if series=='BBFY' else '00'
        figs = {f'{series}00{size}{c}Y{tail}':(p,im,top) for (c,top),(p,im) in zip(codes,ims) if c!='='}
        print(f'{sheet}: {len(table)} rows, {len(figs)} figures; without a partner: {sorted(set(table)^set(figs))}')
        shown = []
        for part in table:
            if a.parts and part not in a.parts or part not in figs:
                continue
            p,im,top = figs[part]
            try:
                fig = read(im,part,top)
                if a.overlay:
                    x0,y0,x1,y1 = fig[1]
                    big = Image.blend(im,Image.new('RGB',im.size,'white'),.6).resize((im.width*2,im.height*2))
                    draw = ImageDraw.Draw(big)
                    for k,c in (('Z',(0,130,0)),('R',(230,90,0)),('X',(0,90,255))):
                        for f,v in fig[2][k]:
                            x,y = 2*(x0+math.log10(f)/fig[3]*(x1-x0))+1,2*(y1-v/top*(y1-y0))+1
                            draw.ellipse((x-1.5,y-1.5,x+1.5,y+1.5),fill=c)
                    draw.rectangle([2*x0,2*y0,2*x1,2*y1],outline=(0,200,200))
                    draw.text((8,8),f'{part[8:]} top {top:g}',fill=(255,0,0))
                    shown.append(big)
                rec,off,err,zt = record(part,sheet,table[part],fig,p,text,pdf)
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError) as e:
                failed += 1
                print(f'{part}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.parts)
            print(f'{part}: figure {zt:.4g} ohm, table {table[part][1]:g}; |Z| against R and X {off:.1%} of the axis, circuit error {err:.0%}')
        if shown:
            w,h = max(i.width for i in shown),max(i.height for i in shown)
            sheetim = Image.new('RGB',(4*w,h*math.ceil(len(shown)/4)),'white')
            for i,im in enumerate(shown):
                sheetim.paste(im,(i%4*w,i//4*h))
            sheetim.save(Path(a.overlay)/f'yageo-{sheet}.png')
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
