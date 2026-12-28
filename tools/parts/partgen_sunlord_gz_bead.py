# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Sunlord GZ chip beads from the catalogue pages of the series (revised 2024/6/19).

    python partgen_sunlord_gz_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead] [--overlay DIR]

CACHE_DIR holds the 12 pages as GZ.pdf with its address in GZ.pdf.url. The pages are bitmaps of 192 dpi without text, so the tables and the
tops of the figure axes below were read from the page by eye; the program finds the frames, follows R (blue), X (green) and |Z| (orange) by
colour with rasterfig.py and refuses a part unless |Z| at 100 MHz lies inside the rated tolerance and |Z|^2 = R^2 + X^2 holds where all three
are read. Two figures of p. 6 carry a title that belongs to another size (GZ0603D601TF, GZ0603D102TF under "GZ1005 TYPE"): not used.
--overlay draws what was read over each page: look at it.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import math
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

# p. 2 to 4: ohm at 100 MHz (None: 0 to 15), ohm DC, mA
TABLE = {2:"""GZ0603U241TF 240 0.80 200|GZ0603U601TF 600 1.50 100|GZ0603U102TF 1000 2.50 100|GZ1005D100TF - 0.05 500|GZ1005D310TF 31 0.20 300
GZ1005D600TF 60 0.30 200|GZ1005D800TF 80 0.35 200|GZ1005D121TF 120 0.40 200|GZ1005D221TF 220 0.45 150|GZ1005D301TF 300 0.50 100
GZ1005D152TF 1500 1.60 100|GZ1005E800TF 80 0.35 200|GZ1005E121TF 120 0.40 200|GZ1005E241TF 240 0.50 200|GZ1005E601TF 600 0.90 100
GZ1005U100TF - 0.05 500|GZ1005U300TF 30 0.20 300|GZ1005U700TF 70 0.30 200|GZ1005U121TF 120 0.40 200|GZ1005U221TF 220 0.50 100
GZ1005U301TF 300 0.60 100|GZ1005U601TF 600 0.90 100|GZ1005U102TF 1000 1.20 100""",
         3:"""GZ1608D110TF - 0.05 2000|GZ1608D300TF 30 0.05 2000|GZ1608D600TF 60 0.10 500|GZ1608D800TF 80 0.15 400|GZ1608D101TF 100 0.20 300
GZ1608D121TF 120 0.20 300|GZ1608D221TF 220 0.30 300|GZ1608D301TF 300 0.35 200|GZ1608D471TF 470 0.45 200|GZ1608D601TF 600 0.45 200
GZ1608D102TF 1000 0.60 200|GZ1608D152TF 1500 0.70 150|GZ1608D202TF 2000 1.20 100|GZ1608E121TF 120 0.20 300|GZ1608E181TF 180 0.30 300
GZ1608E601TF 600 0.45 200|GZ1608E102TF 1000 0.60 200|GZ1608U100TF - 0.05 2000|GZ1608U300TF 30 0.05 2000|GZ1608U600TF 60 0.10 500
GZ1608U121TF 120 0.20 300|GZ1608U221TF 220 0.30 300|GZ1608U301TF 300 0.35 200|GZ1608U471TF 470 0.40 200|GZ1608U601TF 600 0.50 200
GZ1608U102TF 1000 0.60 200|GZ2012D070TF - 0.04 2000|GZ2012D190TF 19 0.04 2000|GZ2012D300TF 30 0.05 1500|GZ2012D800TF 80 0.10 1000
GZ2012D121TF 120 0.15 800|GZ2012D181TF 180 0.18 700|GZ2012D221TF 220 0.20 600|GZ2012D301TF 300 0.20 500|GZ2012D601TF 600 0.30 500
GZ2012D102TF 1000 0.35 500|GZ2012D152TF 1500 0.40 500""",
         4:"""GZ2012D202TF 2000 0.50 500|GZ2012E800TF 80 0.10 1000|GZ2012E181TF 180 0.20 600|GZ2012E301TF 300 0.20 500|GZ2012E601TF 600 0.30 500
GZ2012E102TF 1000 0.35 500|GZ2012U100TF - 0.04 2200|GZ2012U170TF 17 0.04 2000|GZ2012U300TF 30 0.05 1500|GZ2012U700TF 70 0.10 1000
GZ2012U121TF 120 0.15 800|GZ2012U221TF 220 0.20 600|GZ2012U301TF 300 0.20 500|GZ2012U601TF 600 0.30 500|GZ2012U102TF 1000 0.40 500
GZ3216D310TF 31 0.05 2000|GZ3216D600TF 60 0.10 1000|GZ3216D301TF 300 0.20 600|GZ3216D121TFA99 120 0.10 1000|GZ3216D601TFA99 600 0.30 600
GZ3216U601TFA99 600 0.30 600"""}
# p. 6 to 12: the figures row by row, three in a row, as size, material and value code with the top of the impedance axis in ohm
FIGURES = {6:'0603U241 500 0603U601 1000 0603U102 1400|1005D100 30 1005D310 80 1005D600 120|1005D800 200 1005D121 240 1005D221 400|1005D301 500 1005D421 800 1005D501 800|- 0 1005D751 1200 - 0',
           7:'1005D152 2000 1005D182 2000 1005E800 160|1005E121 200 1005E241 400 1005E601 1000|1005U100 12 1005U300 50 1005U700 120|1005U121 200 1005U221 400 1005U301 400|1005U421 600 1005U601 800 1005U102 1200',
           8:'1608D110 15 1608D300 80 1608D600 120|1608D800 160 1608D101 200 1608D121 250|1608D221 400 1608D301 500 1608D471 800|1608D601 800 1608D751 1000 1608D102 1200|1608D152 2000 1608D182 2400 1608D202 2400|1608D222 2500 1608D252 2500 1608E121 240',
           9:'1608E181 300 1608E601 800 1608E102 1200|1608U100 15 1608U300 60 1608U600 80|1608U121 200 1608U221 300 1608U301 400|1608U471 600 1608U601 800 1608U102 1200|2012D070 15 2012D190 60 2012D300 60',
           10:'2012D800 160 2012D121 240 2012D181 400|2012D221 400 2012D301 500 2012D421 600|2012D501 600 2012D601 800 2012D751 1000|2012D102 1200 2012D152 2000 2012D202 2500|2012D252 3500 2012E800 160 2012E181 300|2012E301 500 2012E501 800 2012E601 800',
           11:'2012E102 1200 2012U100 20 2012U170 30|2012U300 60 2012U700 120 2012U121 160|2012U221 400 2012U301 400 2012U421 600|2012U601 800 2012U102 1500 - 0|3216D000 40 3216D310 80 3216D600 160',
           12:'3216D301 400 - 0 - 0|3216D100A99 30 3216D190A99 60 3216D800A99 160|3216D101A99 250 3216D121A99 250 3216D151A99 300|3216D221A99 400 3216D501A99 800 3216D601A99 800|3216D102A99 1600 3216D122A99 1600 3216U601A99 1000'}
# p. 1: length, width, thickness (min, typ, max); GZ3216 without A99 is thinner (p. 4)
TYPES = {'0603':('0201 (0603 metric)',(.55,.6,.65),(.25,.3,.35),(.25,.3,.35)),'1005':('0402 (1005 metric)',(.85,1.,1.15),(.35,.5,.65),(.35,.5,.65)),
         '1608':('0603 (1608 metric)',(1.45,1.6,1.75),(.65,.8,.95),(.65,.8,.95)),'2012':('0805 (2012 metric)',(1.9,2.,2.3),(1.05,1.25,1.45),(.65,.85,1.05)),
         '3216':('1206 (3216 metric)',(3.,3.2,3.4),(1.4,1.6,1.8),(.9,1.1,1.3))}
THIN = (.65,.85,1.05)
DERATED = (2.2,2.,1.5)              # A up to 85 C: the lines of the chart on p. 5, which all end at 1 A at 125 C
INK = {'R':(30,110,190),'X':(45,175,90),'Z':(245,175,55)}
DPI = 192
READ = .008                         # of the axis: a line is 3 elements wide and the axis 203 high


def rows():
    out = {}
    for page,t in TABLE.items():
        for line in t.replace('\n','|').split('|'):
            part,z,dcr,ma = line.split()
            out[part] = page,None if z=='-' else float(z),float(dcr),float(ma)/1e3
    return out


def frames(a):
    """[(left, top, right, bottom)] of the plots on a page: found by the grid lines that run from side to side."""
    dark = 255-a.mean(2)
    out = []
    grey = dark>45
    run = np.zeros(grey.shape,int)                      # length of the dark run that ends here, along the row
    for i in range(1,grey.shape[1]):
        run[:,i] = np.where(grey[:,i],run[:,i-1]+1,0)
    for y,x in zip(*np.where((run>=299)&(run<=312))):   # the lines of a plot from side to side
        if x+1<grey.shape[1] and grey[y,x+1]:
            continue
        x0 = x-run[y,x]+1
        for b in out:
            if abs(b[0]-x0)<4 and abs(b[2]-x)<4 and y-b[1]<215:
                b[3] = max(b[3],y)
                break
        else:
            out.append([int(x0),int(y),int(x),int(y)])
    return sorted((tuple(b) for b in out if 195<b[3]-b[1]<212),key=lambda b:(round(b[1]/40),b[0]))


def page_curves(pdf,page,overlay=None):
    a = rasterfig.render(pdf,page,DPI).astype(float)
    got = frames(a)
    want = [r.split() for r in FIGURES[page].split('|')]
    names = [[(r[i],float(r[i+1])) for i in (0,2,4)] for r in want]
    levels = sorted({round(b[1]/40) for b in got})
    lines = [[b for b in got if round(b[1]/40)==k] for k in levels]
    im = Image.fromarray(a.astype('uint8'))
    draw = ImageDraw.Draw(im)
    if len(lines)!=len(names):
        raise ValueError(f'p. {page}: {[len(l) for l in lines]} frames, {len(names)} rows of figures')
    out = {}
    lefts = sorted(b[0] for b in got)
    first = lefts[0]
    for l,n in zip(lines,names):
        for b in l:
            code,top = n[round((b[0]-first)/428)]
            if code=='-':
                continue
            box = b[0]+.5,b[1]+.5,b[2]-.5,b[3]-.5
            hide = [(b[0]+2,b[1]+2,b[0]+103,b[1]+17)]
            curve = {}
            for k,c in INK.items():
                curve[k] = []
                pieces = []
                for _ in range(4):                      # a steep flank or a line on top may cut the curve in pieces
                    p = rasterfig.follow(a,box,c,[v for q,v in INK.items() if q!=k],least=45.,skip=hide,jump=.12,gap=8,taken=pieces)
                    if len(p)<12:
                        break
                    pieces.append(p)
                    if all(p[0][0]>q[-1][0] or p[-1][0]<q[0][0] for q in pieces[:-1]):
                        curve[k] += [(3000**f,top*v) for f,v in (rasterfig.smooth(p,.008) if len(p)>8 else p)]
                curve[k].sort()
                draw.line([(box[0]+math.log(f)/math.log(3000)*(box[2]-box[0]),box[3]-v/top*(box[3]-box[1])) for f,v in curve[k]],fill=(0,0,0),width=1)
            draw.text((b[0]+8,b[1]+22),f'{code} {top:g}',fill=(255,0,0))
            draw.rectangle(b,outline=(255,0,255))
            part = f'GZ{code[:8]}TF{code[8:]}'
            out[part] = page,top,curve
    if overlay:
        im.save(Path(overlay)/f'gz-{page:02d}.png')
    return out


def hidden(R,Z,top):
    """R with the readings of |Z| where R lies under the line of |Z| (both ends of the hole meet it)."""
    out = [R[0]]
    for p in R[1:]:
        a = out[-1]
        if p[0]/a[0]>1.06 and all(at(Z,q[0]) is not None and abs(at(Z,q[0])-q[1])<.03*top for q in (a,p)):
            out += [q for q in Z if a[0]<q[0]<p[0]]
        out.append(p)
    return out


def record(part,row,fig,pdf):
    page,z,dcr,amps = row
    fpage,top,curve = fig
    case,L,W,T = TYPES[part[2:6]]
    if part[2:6]=='3216' and not part.endswith('A99'):
        T = THIN
    raw = pdf.read_bytes()
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(raw).hexdigest(),
                revision='Sunlord catalogue "Multilayer Chip Ferrite Bead - GZ Series", 12 pages, revised 2024/6/19')]
    loc,floc = f'p. {page} Specifications, row {part}',f'p. {fpage} figure {part}'
    said = 'temperature not stated'
    P,C,notes = {},{},[]
    if z is None:
        P['impedance_100MHz_ohm'] = dict(min=0.,max=15.,cond=f'100 MHz, {said}; the sheet gives only this range',src='sheet',loc=loc)
    else:
        P['impedance_100MHz_ohm'] = dict(min=sig(.75*z),typ=z,max=sig(1.25*z),cond=f'100 MHz, {said}',src='sheet',loc=loc)
    P['dcr_mohm'] = dict(max=sig(dcr*1e3),cond=f'DC, {said}',src='sheet',loc=loc)
    P['rated_current_A'] = dict(max=amps,cond='DC; the sheet does not say which temperature rise it stands for'+('; up to 85 °C, to be derated above (p. 5)' if amps>=1 else '; the sheet derates only beads of 1 A and more (p. 5)'),src='sheet',loc=loc)
    if amps in DERATED:
        P['rated_current_125C_A'] = dict(max=1.,cond=f'DC, operating temperature 125 °C; straight line from {amps:g} A at 85 °C',src='sheet',loc='p. 5 Rated Current, derating chart, right end of the line',method='digitized',uncertainty='+-0.05 A')
    elif amps==1:
        notes.append('The text on p. 5 asks for derating above 85 °C from 1 A on, but its chart has lines for 1.5, 2 and 2.2 A only, which end at 1 A at 125 °C.')
    P['temperature_max_C'] = dict(max=125.,cond='operating temperature, end of the lines of the derating chart; the catalogue pages state no operating range',src='sheet',loc='p. 5 Rated Current, chart')
    Z,R,X = (curve[k] for k in 'ZRX')
    if min(len(Z),len(R))<60 or len(X)<25:
        raise ValueError(f'readings {len(Z)} {len(R)} {len(X)}')
    R = hidden(R,Z,top)
    if Z[0][0]>1.3 or Z[-1][0]<2300 or max(b[0]/a[0] for a,b in zip(Z,Z[1:]))>1.12:
        raise ValueError(f'|Z| has holes: {Z[0][0]:.3g} to {Z[-1][0]:.4g} MHz')
    off = []                                            # one element of paper in frequency is allowed, for the steep flanks
    for f in (1.1**i for i in range(1,80)):
        v = [[at(c,f*q) for q in (3000**(-1/306),1.,3000**(1/306))] for c in (Z,R,X)]
        if all(q is not None for c in v for q in c):
            off.append(max(0.,min(math.hypot(a,b) for a in v[1] for b in v[2])-max(v[0]),min(v[0])-max(math.hypot(a,b) for a in v[1] for b in v[2]))/top)
    if len(off)<8 or max(off)>.03:
        raise ValueError(f'|Z| is not sqrt(R^2+X^2): {max(off):.1%} of the axis, median {np.median(off):.1%}, {len(off)} readings')
    z100,lim = at(Z,100.),P['impedance_100MHz_ohm']
    if not lim['min']<=z100<=lim['max']:
        raise ValueError(f'the figure gives {z100:.3g} ohm at 100 MHz, the table {z}')
    if z and abs(z100/z-1)>.1:
        notes.append(f"The |Z| curve gives {sig(z100,3):g} ohm at 100 MHz, the table {z:g} ohm: both are Sunlord's, the difference is inside the tolerance.")
    floor = min(FLOOR*top,.9*z100)
    unc = f'+-{sig(2*READ*top,2):g} ohm ({2*READ:.1%} of the axis)'
    for key,k,pts in (('impedance','Z',Z),('resistance','R',R),('reactance','X',X)):
        high = [i for i,(_,v) in enumerate(pts) if v>=floor]
        pts = pts[high[0]:high[-1]+1]
        extra = '; under the line of |Z| near resonance, where the two agree' if k=='R' else '; where it lies under the line of |Z| at low frequency it is not read' if k=='X' else ''
        C[key+'_vs_frequency'] = dict(x='frequency_MHz',y=key+'_ohm',points=figcurves.thin_for_readers(pts,READ*top),
                                      cond=f'{said}, DC bias not stated; parts of the curve below {sig(floor,2):g} ohm not read{extra}; straight lines between the points, over f or log f, keep the uncertainty',
                                      src='sheet',loc=floc+f', curve {k}',method='digitized',uncertainty=unc)
    peak = max(Z,key=lambda p:p[1])
    if peak[0]<.8*Z[-1][0]:
        P['srf_MHz'] = dict(typ=sig(peak[0],3),cond=f'frequency of the largest |Z|, {sig(peak[1],3):g} ohm',src='sheet',loc=floc+', maximum of curve Z',method='digitized',uncertainty='+-10 % (flat maximum)')
    P['impedance_1GHz_ohm'] = dict(typ=sig(at(Z,1000.),3),cond=f'1 GHz, {said}',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=unc)
    for n,(a,b,c) in (('length',L),('width',W),('thickness',T)):
        P[f'body_{n}_mm'] = dict(min=a,typ=b,max=c,cond='',src='sheet',loc=f'p. 1 Shape and Dimensions, GZ{part[2:6]}' if n!='thickness' else f'p. {page} Specifications, thickness T')
    package = dict(name=case,body_mm=[L[1],W[1],T[2]],pins=dict(TWO_ENDS),src='sheet',loc=f'p. 1 Shape and Dimensions, GZ{part[2:6]}; body height: the maximum. The catalogue pages have no land pattern')
    what = f'{z:g} ohm at 100 MHz' if z else '0 to 15 ohm at 100 MHz'
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Sunlord',**{'class':'ferrite_bead'},status='research record',
               summary=f'Sunlord GZ chip ferrite bead for general use, material {part[6]}, {what}, {amps:g} A, {sig(dcr*1e3):g} mohm maximum, {case}',
               family=f'Sunlord GZ multilayer chip ferrite bead, material {part[6]}',sources=src,package=package,params=P,curves=C,
               gaps=[dict(key='impedance_vs_dc_bias',reason='the catalogue pages have no curve or value under DC current')],notes=notes+['Generated by partgen_sunlord_gz_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%} at its low end.')
    return rec,max(off),err


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    ap.add_argument('--overlay')
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/'GZ.pdf'
    table,figs = rows(),{}
    for page in FIGURES:
        figs.update(page_curves(pdf,page,a.overlay))
    print(f'{len(table)} rows, {len(figs)} figures; without a figure: {sorted(set(table)-set(figs))}')
    failed = 0
    for part in a.parts or table:
        try:
            rec,off,err = record(part,table[part],figs[part],pdf)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        chosen.write(a.out,rec,a.parts)
        print(f'{part}: |Z| against R and X {off:.1%} of the axis at most, circuit error {err:.0%}')
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
