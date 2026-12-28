# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Taiyo Yuden BK chip beads from the 2009 catalogue chapter (data of October 2008).

    python partgen_taiyo_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead]

CACHE_DIR holds taiyo_bk.pdf with its address in taiyo_bk.pdf.url. The figures are vector drawings with all three curves in one colour, and on half of the
pages the titles and numbers are outlines, not text: FIGURES holds them as read from the pages. |Z| is the highest curve, X the one that peaks first.
A part is refused unless |Z| at 100 MHz lies inside the rated tolerance and |Z|^2 = R^2 + X^2 holds where all three curves are drawn.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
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

# per page of the file the figures in reading order: part, top of the impedance axis (ohm), "/4" for four decades from 1 MHz instead of three
FIGURES = {7:('0603','HS220 100, HS330 100/4, HS800 500, HS121 500, HS241 500, HS601 800, HM600 500, HM121 500, HM241 500, HM471 800, LL100 100/4, LL220 250/4,'
              ' LL330 300/4, LL470 500/4, LL560 500/4, LL800 1000/4, LL121 1000/4'),
           8:('1005','HW680 100, HW121 500, HW241 500, HW431 500, HW601 1000, HS100 100, HS330 100, HS680 100, HS800 250, HS121 500, HS241 500, HS431 1000,'
              ' HS601 1000, HS102 1200, HR601 1000'),
           9:('1005','HM121 500, HM241 1000, HM471 1000, HM601 1000, HM102 2000, LL100 200/4, LL220 200/4, LL330 500/4, LL470 500/4, LL680 500/4, LL121 1000,'
              ' LL181 2000, LL241 2500, LM182 2500'),
           10:('1608','HW121 500, HW241 1000, HW431 1000, HW601 1000, HS220 100, HS330 100, HS470 100, HS600 100, HS800 100, HS121 500, HS241 500, HS601 1000'),
           11:('1608','HS102 2000, HM121 500, HM241 500, HM471 1000, HM601 1000, HM102 2000, LL300 500/4, LL470 500/4, LL560 500/4, LL680 500/4, LL121 1500, LL181 2000'),
           12:('1608','LL241 3000, LL331 4000, LL431 10000, LL511 10000, LL681 20000, LM751 2000, LM152 2000, LM182 2000, LM252 5000, TS431 1000, TS601 1000, TS102 2000'),
           13:('2125','HS150 50, HS220 50, HS330 50, HS470 100, HS750 100, HS101 200, HS121 200, HS241 500, HS431 1000, HS601 1000, HS102 2000, HM121 500'),
           14:('2125','HM241 500, HM471 1000, HM601 1000, HM102 2000, LL560 500, LL121 1000, LL241 3000, LM751 2000, LM152 2000, LM182 3000, LM252 5000')}
# p. 3 External Dimensions: case, L, W, T with (minus, plus); p. 21 Recommended land dimensions for reflow-soldering: A (gap), B (length), C (width)
SIZES = {'0603':('0201 (0603 metric)',(.6,.03,.03),(.3,.03,.03),(.3,.03,.03),(.2,.3),(.2,.3),(.25,.4)),
         '1005':('0402 (1005 metric)',(1.,.05,.05),(.5,.05,.05),(.5,.05,.05),(.45,.55),(.4,.5),(.45,.55)),
         '1608':('0603 (1608 metric)',(1.6,.15,.15),(.8,.15,.15),(.8,.15,.15),(.6,.8),(.6,.8),(.6,.8)),
         '2125':('0805 (2012 metric)',(2.,.1,.3),(1.25,.2,.2),(.85,.2,.2),(.8,1.2),(.8,1.2),(.9,1.6))}
THICK = ('BK2125LM182','BK2125LM252')   # 1.25 mm, p. 6
MATERIAL = {'HS':'for digital wave forms, low reactance','HM':'for 100 MHz to 300 MHz','LL':'for 200 MHz to 500 MHz','LM':'for about 200 MHz','HW':'for wave forms, lowest reactance','TS':'low resistance, for supplies','HR':''}
CURVE = 'rgb(0%,62.399292%,90.19928%)'


def rows(pdf):
    """{part: (page, ohm, mohm, tolerance % or None, A)}: the text lays one table row on one line, or three rows on up to nine lines."""
    out = {}
    for page in (5,6):
        text = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
        words = [(float(a),(float(b)+float(c))/2,t) for a,b,c,t in re.findall(r'xMin="([\d.]+)" yMin="([\d.]+)" xMax="[\d.]+" yMax="([\d.]+)">([^<]*)<',text)]
        for x,y,t in words:
            if t!='B' and t!='BK':
                continue
            line = [(a,s) for a,b,s in sorted(words) if abs(b-y)<4.6 and a>=x-1]
            name = ''.join(s for a,s in line if a<x+75)
            rest = [s for a,s in line if a>x+150]
            m = re.match(r'RoHS (\d+) (?:100 )?(\d\.\d+)(?: ?± ?(30)%)? (\d+)\b',' '.join(rest))
            if not re.fullmatch(r'BK\d{4}[HLT][A-Z]\d{3}',name) or not m or name in out:
                raise ValueError(f'p. {page}: row {name} {rest}')
            out[name] = page,float(m[1]),sig(float(m[2])*1e3),float(m[3]) if m[3] else None,float(m[4])/1e3
    return out


def frames(lines):
    """Stacks of at least five equally long horizontal lines, in reading order."""
    stacks = []
    for a,b,v in sorted(lines,key=lambda l:l[2]):
        for s in stacks:
            if abs(s[0]-a)<1.5 and abs(s[1]-b)<1.5 and v-s[3]<32:
                s[3] = v
                s[4] += v-s[5]>.5
                s[5] = v
                break
        else:
            stacks.append([a,b,v,v,1,v])
    stacks = [s for s in stacks if s[4]>=5 and s[1]-s[0]>70 and s[3]-s[2]>50]
    stacks.sort(key=lambda s:s[2])
    out,band = [],[]
    for s in stacks:
        if band and s[2]-band[0][2]>20:
            out += sorted(band)
            band = []
        band.append(s)
    return [(s[0],s[2],s[1],s[3]) for s in out+sorted(band)]


def chains(lines):
    """Polylines that continue each other from left to right, joined."""
    rest,out = sorted((l if l[0][0]<=l[-1][0] else l[::-1] for l in lines),key=lambda l:l[0][0]),[]
    while rest:
        now = list(rest.pop(0))
        while (i := next((i for i,l in enumerate(rest) if abs(now[-1][0]-l[0][0])<.15 and abs(now[-1][1]-l[0][1])<.15),None)) is not None:
            now += rest.pop(i)[1:]
        out.append(now)
    return out


def page_curves(pdf,page):
    size,names = FIGURES[page]
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    lines,curves = [],[]
    for _,col,_,ls in figvec._paths(svg):
        for l in ls:
            if col==CURVE:
                curves.append(l)
            elif col!=CURVE:                            # single lines and the long sides of the frames
                lines += [(min(p[0],q[0]),max(p[0],q[0]),p[1]) for p,q in zip(l,l[1:]) if abs(p[1]-q[1])<.1 and abs(p[0]-q[0])>70]
    boxes,names = frames(lines),names.split(', ')
    if len(boxes)!=len(names):
        raise ValueError(f'p. {page}: {len(boxes)} frames for {len(names)} figures: {[tuple(round(v) for v in b) for b in boxes]}')
    words = [(x,y,t) for x,y,t,_,_ in figvec._words(str(pdf),page)]
    out,failed,holes,low = {},{},{},{}
    for (x0,y0,x1,y1),name in zip(boxes,names):
        part,top,decades = re.fullmatch(r'(\w+) (\d+)(/4)?',name).groups()
        part,top,hi = f'BK{size}{part}',float(top),1e4 if decades else 1e3
        title = ''.join(t for x,y,t in sorted(words) if x0<x<x1 and y0-22<y<y0-2 and re.match(r'BK|[HLT][A-Z]\d',t))
        first = [float(t) for x,y,t in words if x0-25<x<x0 and abs(y-y0)<4 and t.isdigit()]
        last = [float(t) for x,y,t in words if abs(x-x1)<8 and y1<y<y1+12 and t.isdigit()]
        if title and title!=part or first and first!=[top] or last and last!=[hi]:
            failed[part] = f'title {title!r}, scale {first} {last}'
            continue
        mine = []
        for l in chains([l for l in curves if all(x0-3<p[0]<x1+3 and y0-3<p[1]<y1+5 for p in l)]):
            pts = []
            for x,y in (l if l[0][0]<=l[-1][0] else l[::-1]):
                f = hi**((x-x0)/(x1-x0))
                if (not pts or f>pts[-1][0]*1.0005) and f>=.97:
                    pts.append((min(max(f,1.),hi),min(max(top*(y1-y)/(y1-y0),0.),top)))
            if len(l)>7:
                mine.append(pts)
        if len(mine)==4:                                # R is left out where it lies on the line of |Z|: two pieces with a hole between
            z = max(mine,key=lambda c:c[-1][0]/c[0][0]*max(v for _,v in c))
            rest = sorted((c for c in mine if c is not z),key=lambda c:c[0][0])
            near = lambda p:at(z,p[0]) is not None and abs(at(z,p[0])-p[1])<.02*top
            pair = [(c,d) for i,c in enumerate(rest) for d in rest[i+1:] if c[-1][0]<d[0][0] and near(c[-1]) and near(d[0])]
            if len(pair)==1:
                c,d = pair[0]
                mine = [z,c+[p for p in z if c[-1][0]*1.001<p[0]<d[0][0]/1.001]+d]+[e for e in rest if e is not c and e is not d]
                holes[part] = c[-1][0],d[0][0]
        if len(mine)!=3:
            failed[part] = f'{len(mine)} curves'
            continue
        mine.sort(key=lambda c:-max(v for _,v in c))
        lo,up = max(c[0][0] for c in mine),min(c[-1][0] for c in mine)
        mid = [lo*(up/lo)**(i/20) for i in range(1,20)]
        mine.sort(key=lambda c:-sum(at(c,f) for f in mid))
        z,(x,r) = mine[0],sorted(mine[1:],key=lambda c:max(c,key=lambda p:p[1])[0])
        if part in holes and r not in mine[1:]:
            raise ValueError(part)
        if z[0][0]>max(3.,x[0][0]) and abs(at(x,z[0][0])-z[0][1])<.02*top:
            low[part] = z[0][0]                         # the common line of |Z| and X is drawn once
            z = [p for p in x if p[0]<z[0][0]/1.001]+z
        out[part] = page,top,dict(Z=z,R=r,X=x),holes.get(part),low.get(part)
    return out,failed


def record(part,row,fig,pdf):
    rpage,z,dcr,spread,amps = row
    page,top,curve,hole,low = fig
    code = part+'-T'
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision='Taiyo Yuden 2009 catalogue, "Multilayer Ferrite Chip Beads, BK Series" (information as of October 2008), printed pages 218 to 256; page numbers here are those of the file')]
    loc,floc = f'p. {rpage} Part Numbers, row {part}',f'p. {page} figure {part}'
    said,gaps = 'temperature not stated',[]
    lim = dict(min=sig(.75*z),typ=z,max=sig(1.25*z),cond=f'100 MHz, {said}',src='sheet',loc=loc)
    P = {'impedance_100MHz_ohm':lim,'dcr_mohm':dict(max=dcr,cond=f'DC, {said}',src='sheet',loc=loc)}
    if spread:
        P['dcr_mohm'] = dict(min=sig(dcr*.7),typ=dcr,max=sig(dcr*1.3),cond=f'DC, {said}; the sheet gives a value ±30 %',src='sheet',loc=loc)
    P['rated_current_A'] = dict(max=amps,cond='DC; temperature of the element rises by at most 20 °C, board and ambient temperature not stated',src='sheet',loc=loc+'; meaning: p. 17 Definition of rated current')
    for k,a in (('min',-55.),('max',125.)):
        P[f'temperature_{k}_C'] = {k:a,'cond':'operating temperature','src':'sheet','loc':'p. 2 Operating Temp.'}
    C,srf,notes,off,z100 = from_figure(curve,top,100.,lim,floc)
    if srf:
        P['srf_MHz'] = srf
    if low:
        C['impedance_vs_frequency']['note'] = f'Below {sig(low,3):g} MHz the figure draws |Z| and X as one line: the points there are those of X.'
    if hole:
        C['resistance_vs_frequency']['note'] = f'Between {sig(hole[0],3):g} MHz and {sig(hole[1],3):g} MHz the figure leaves R out, because it lies on the line of |Z|: the points there are those of |Z|.'
    if X0 := curve['X'][0][0]*(curve['X'][0][0]>3):
        C['reactance_vs_frequency']['note'] += f' The drawing of X starts at {sig(X0,3):g} MHz, where it leaves the line of |Z|.'
    size = part[2:6]
    case,L,W,T,gap,along,across = SIZES[size]
    if part in THICK:
        T = 1.25,.2,.2
    body = f'p. 3 External Dimensions, BK{size}'+(f'; thickness p. {rpage}' if size=='2125' else '')
    for n,(a,lo,hi) in (('length',L),('width',W),('thickness',T)):
        P[f'body_{n}_mm'] = dict(min=sig(a-lo),typ=a,max=sig(a+hi),cond='',src='sheet',loc=body)
    a,b,c = (sig(sum(v)/2) for v in (gap,along,across))
    package = dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[2])],pins=dict(TWO_ENDS),lands_mm=[[1,-sig((a+b)/2),0,b,c],[2,sig((a+b)/2),0,b,c]],src='sheet',
                   loc=f'{body}; p. 21 land dimensions for reflow-soldering, type {size}: gap A {gap[0]:g} to {gap[1]:g}, length B {along[0]:g} to {along[1]:g}, width C {across[0]:g} to {across[1]:g} mm (middle of the ranges); body height: the maximum')
    gaps.append(dict(key='impedance_vs_dc_bias',reason='the catalogue has no curve or value under DC current'))
    kind = part[6:8]
    use = f' ({MATERIAL[kind]})' if MATERIAL[kind] else ''
    rec = dict(schema=partlib.SCHEMA,mpn=code,manufacturer='Taiyo Yuden',**{'class':'ferrite_bead'},status='research record',
               summary=f'Taiyo Yuden BK {kind} multilayer chip ferrite bead{use}, {z:g} ohm at 100 MHz, {amps:g} A, {dcr:g} mohm {"typical" if spread else "maximum"}, {case}',
               family=f'Taiyo Yuden BK {kind} multilayer chip ferrite bead',variants=[f'{part}: the table leaves out the packing code -T (tape)'],sources=src,package=package,params=P,curves=C,gaps=gaps,
               notes=notes+['The catalogue is of 2009: ask the maker whether the part is still made.','Generated by partgen_taiyo_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%}.')
    return rec,off,err,z100


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/'taiyo_bk.pdf'
    table,figs,wrong = rows(pdf),{},{}
    for page in FIGURES:
        got,bad = page_curves(pdf,page)
        figs.update(got)
        wrong.update(bad)
    print(f'{len(table)} rows, {len(figs)} figures; without a partner: {sorted(set(table)^set(figs)-set(wrong))}; figures not read: {wrong}')
    failed = 0
    for part in [p.removesuffix('-T') for p in a.parts] or table:      # the table leaves out the packing code
        if part not in figs:
            continue
        try:
            rec,off,err,z100 = record(part,table[part],figs[part],pdf)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        chosen.write(a.out,rec,a.parts,part)
        print(f'{part}: figure {z100:.4g} ohm, table {table[part][1]:g}, |Z| against R and X {off:.1%}, circuit error {err:.0%}')
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
