# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) from series sheets whose figures are vector drawings in three colours: Chilisin and Tai-Tech.

    python partgen_chilisin_bead.py CACHE_DIR [PART ...] [--sheets NAME,NAME] [--out records/ferrite_bead]

CACHE_DIR holds the files named in SHEETS with their addresses in NAME.pdf.url. A figure is found by the part number above it: its frame is the
stack of equally spaced horizontal lines below the title, its scales are the printed numbers, its curves are the coloured lines inside. A part is
refused unless |Z| at the rated frequency lies inside the rated tolerance and |Z|^2 = R^2 + X^2 holds where all three curves are drawn. Rows without a
figure and figures without a row are printed.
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
from partgen_tdk_bead import FLOOR,at,sig

READ = .01                          # of the axis: the curves are drawn in steps of about 0.6 pt on 75 pt
CHILISIN = {'rgb(100%,0%,0%)':'Z','rgb(0%,0%,50.196838%)':'R','rgb(0%,19.999695%,39.607239%)':'R','rgb(100%,0%,100%)':'X'}
TAITECH = {'rgb(0%,0%,100%)':'Z','rgb(100%,0%,0%)':'R','rgb(100%,0%,100%)':'X'}
ROW_CH = r'^\s*([A-Z]{3}\d{6}T-\d{3}Y-N)\s+(\d+)(?:±(\d+)%)?\s+(\d+)\s+([\d.]+)\s+(\d+)\s*$'
ROW_HF = r'^\s*(HFY\d{6}T-\d{3}Y-N)\s+(\d+)\s+(100)\s+(\d+)\s+(1000)\s+([\d.]+)\s+(\d+)\s*$'
ROW_TT = r'^\s*([FH]CM?B?\d{4}[A-Z]F-\d{3}T\d\d)\s+(?:(\d\.\d\d)±0\.15\s+)?(\d+)±(\d+)%\s+(\d+)\s+([\d.]+)\s+(\d+)\s*$'
SHEETS = {'chilisin_pby':('Chilisin',CHILISIN,'"SMD Multilayer Ferrite Chip Beads", PBY series'),
          'chilisin_pby_2012':('Chilisin',CHILISIN,'"SMD Multilayer Ferrite Chip Beads", PBY series'),
          'chilisin_upb':('Chilisin',CHILISIN,'"SMD Multilayer Ferrite Chip Beads", UPB series'),
          'chilisin_sb':('Chilisin',CHILISIN,'"SMD Multilayer Ferrite Chip Beads", SBY/SBK series'),
          'chilisin_nbq':('Chilisin',CHILISIN,'"SMD Multilayer Ferrite Chip Beads", NBQ series'),
          'chilisin_hfy':('Chilisin',CHILISIN,'"SMD Multilayer Ferrite Chip Beads", HFY series'),
          'taitech_fcm1608':('Tai-Tech',TAITECH,'"Ferrite Chip Bead (Lead Free)", FCM1608-Series'),
          'taitech_hcb1608':('Tai-Tech',TAITECH,'"High Current Ferrite Chip Bead (Lead Free)", HCB1608-Series')}
# p. 1 of every Chilisin sheet: case, length, width, thickness (mm, tolerance), pattern A (gap), B (overall), C (width) as ranges
SIZES = {'060303':('0201 (0603 metric)',(.6,.03),(.3,.03),(.3,.03),(.2,.3),(.75,1.05),(.3,.3)),
         '100505':('0402 (1005 metric)',(1.,.1),(.5,.1),(.5,.1),(.4,.4),(1.2,1.4),(.5,.5)),
         '160805':('0603 (1608 metric)',(1.6,.15),(.8,.15),(.5,.15),(.7,.8),(1.8,2.),(.6,.8)),
         '160808':('0603 (1608 metric)',(1.6,.15),(.8,.15),(.8,.15),(.7,.8),(1.8,2.),(.6,.8)),
         '201209':('0805 (2012 metric)',(2.,.2),(1.25,.2),(.9,.2),(1.,1.2),(2.6,4.),(1.,1.2)),
         '321611':('1206 (3216 metric)',(3.2,.2),(1.6,.2),(1.1,.2),(2.,2.),(4.2,5.2),(1.2,1.2))}


def text_of(pdf):
    return subprocess.run(['pdftotext','-layout',str(pdf),'-'],check=True,capture_output=True).stdout.decode().split('\f')


def rows(pages,maker):
    """{part: (page, ohm, tolerance %, MHz, mohm, A, thickness or ohm at 1 GHz)} and the part numbers of table lines that do not read."""
    out,odd = {},[]
    for i,page in enumerate(pages,1):
        for line in page.splitlines():
            if maker=='Chilisin':
                m = re.match(ROW_CH,line)
                if m:
                    out[m[1]] = i,float(m[2]),float(m[3] or 25),float(m[4]),sig(float(m[5])*1e3),float(m[6])/1e3,None
                elif (m := re.match(ROW_HF,line)):
                    if '(Ω±25%)' not in page or '(Ω±40%)' not in page:
                        raise ValueError('heading of the HFY table')
                    out[m[1]] = i,float(m[2]),25.,100.,sig(float(m[6])*1e3),float(m[7])/1e3,float(m[4])
            else:
                m = re.match(ROW_TT,line)
                if m:
                    out[m[1]] = i,float(m[3]),float(m[4]),float(m[5]),sig(float(m[6])*1e3),float(m[7])/1e3,float(m[2]) if m[2] else None
            if not m and re.match(r'\s*[A-Z]{3}\d{4,6}[A-Z]+-\S+\s+[\d.]+(±|\s)',line):
                odd.append(line.strip())
    return out,odd


def frame(title,lines):
    """(x0, y0, x1, y1, steps) of the stack of equally spaced horizontal lines whose first lies next below the title."""
    x,y = title
    stacks = {}
    for a,b,v in lines:
        if a<x<b and y<v:
            stacks.setdefault((round(a/3),round(b/3)),[]).append((v,a,b))
    best = None
    for s in stacks.values():
        s.sort()
        if best is None or s[0][0]<best[0][0]-.5 or s[0][0]<best[0][0]+.5 and len(s)>len(best):
            best = s
    ys = [best[0][0]]
    for v,_,_ in best[1:]:
        if v-ys[-1]<.3:
            continue
        if len(ys)>1 and abs((v-ys[-1])/(ys[1]-ys[0])-1)>.15:
            break
        ys.append(v)
    if len(ys)<3 or ys[0]-y>25:
        raise ValueError(f'no frame below the title at {x:.0f}, {y:.0f}')
    return best[0][1],ys[0],best[0][2],ys[-1],len(ys)-1


def scales(box,words):
    """(first MHz, last MHz, top ohm) from the printed numbers; every number must sit where these put it."""
    x0,y0,x1,y1,n = box
    num = [(x,y,float(t)) for x,y,t in words if re.fullmatch(r'\d+(\.\d+)?',t)]
    fx = sorted((x,v) for x,y,v in num if y1+2<y<y1+14 and x0-6<x<x1+8 and v in (1.,10.,100.,1000.,10000.))
    fy = [(y,v) for x,y,v in num if x0-20<x<x0 and y0-4<y<y1+4]
    if len(fx)<3 or len(fy)<3:
        raise ValueError(f'scales not read: {fx}, {fy}')
    lo,hi = fx[0][1],fx[-1][1]
    if abs(fx[0][0]-x0)>5:                              # the first number is missing in some figures
        lo /= 10**round((fx[0][0]-x0)/(fx[-1][0]-fx[0][0])*math.log10(hi/lo))
    y,v = min(fy)
    top = v*n/(n-round((y-y0)/(y1-y0)*n))               # the highest number may stand one line below the top
    for x,v in fx:
        if abs(x-x0-(x1-x0)*math.log(v/lo)/math.log(hi/lo))>.05*(x1-x0):
            raise ValueError(f'{v:g} MHz sits at {x:.0f}')
    for y,v in fy:
        if abs(y1-(y1-y0)*v/top-y)>.04*(y1-y0):
            raise ValueError(f'{v:g} ohm sits at {y:.0f}')
    return lo,hi,top


def page_curves(pdf,page,colours,parts,below=False):
    """{part: (page, box scales, {'Z','R','X': points})} and what failed; below: a curve may leave the frame through its bottom, where it is cut off."""
    words = [(x,y,t) for x,y,t,_,_ in figvec._words(str(pdf),page)]
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    lines,curves = [],[]
    for _,col,_,ls in figvec._paths(svg):
        for l in ls:
            if figvec._straight(l)=='h' and abs(l[0][0]-l[-1][0])>60:
                lines.append((min(p[0] for p in l),max(p[0] for p in l),l[0][1]))
            elif col in colours:
                curves.append((colours[col],l))
    out,failed = {},{}
    for x,y,t in words:
        found = [p for p in parts if t==p]
        if not found or not any(a<x<b and 0<v-y<25 for a,b,v in lines):
            continue
        try:
            x0,y0,x1,y1,_ = box = frame((x,y),lines)
            if y0-y>25:
                continue
            lo,hi,top = scales(box,words)
            curve = {}
            for k in 'ZRX':
                mine = [l if l[0][0]<=l[-1][0] else l[::-1] for c,l in curves if c==k and all(x0-3<p[0]<x1+3 and y0-3<p[1] and (below or p[1]<y1+3) for p in l) and l[0][1]<y1+3]
                pts = []
                for px,py in (p for l in sorted(mine,key=lambda l:l[0][0]) for p in l):
                    if below and py>y1+1 and len(pts)>8:
                        break                           # past its zero crossing
                    f = lo*(hi/lo)**((px-x0)/(x1-x0))
                    if (not pts or f>pts[-1][0]*1.0005) and f>=lo*.97:
                        pts.append((min(max(f,lo),hi),min(max(top*(y1-py)/(y1-y0),0.),top)))
                if len(pts)<8:
                    raise ValueError(f'curve {k} has {len(pts)} points')
                curve[k] = pts
            if t in out:
                raise ValueError('two figures')
            out[t] = page,top,curve
        except (ValueError,TypeError) as e:
            failed[t] = str(e)
    return out,failed


def captions(pdf,page,parts):
    """{part: (mohm, A)} from the line "RDC<0.05 Ω Rated Current :1000 mA" below each figure."""
    words = [(x,y,t) for x,y,t,_,_ in figvec._words(str(pdf),page)]
    out = {}
    for x,y,t in words:
        if t not in parts:
            continue
        low = sorted((yy,xx) for xx,yy,tt in words if tt.startswith('RDC<') and abs(xx-x)<70 and 60<yy-y<135)
        if low:
            line = ''.join(tt for xx,yy,tt in sorted(w for w in words if abs(w[1]-low[0][0])<2 and low[0][1]-20<w[0]<low[0][1]+112))
            m = re.match(r'RDC<([\d.]+)\D{0,3}RatedCurrent:?(\d+)mA',line)
            if m:
                out[t] = sig(float(m[1])*1e3),float(m[2])/1e3
    return out


def from_figure(curve,top,mhz,lim,floc):
    """(curves, srf_MHz or None, notes, largest misfit, ohm at mhz) from the three curves, after the two tests of the module text."""
    Z,R,X = (curve[k] for k in 'ZRX')
    z,unc,notes = lim['typ'],f'+-{sig(READ*top,2):g} ohm (1 % of the axis)',[]
    off = []
    for f in (1.03**i for i in range(1,312)):             # one drawing step in frequency is allowed, for the steep flanks
        v = [[at(c,f*q) for q in (1/1.05,1.,1.05)] for c in (Z,R,X)]
        if all(q is not None for c in v for q in c):
            m = [math.hypot(a,b) for a in v[1] for b in v[2]]
            off.append(max(0.,min(m)-max(v[0]),min(v[0])-max(m))/top)
    if len(off)<8 or max(off)>.05:
        raise ValueError(f'|Z| is not sqrt(R^2+X^2): {max(off,default=9):.1%}, {len(off)} readings')
    zf = at(Z,mhz)
    if not lim['min']-READ*top<=zf<=lim['max']+READ*top:
        raise ValueError(f'the figure gives {zf:.3g} ohm at {mhz:g} MHz, the table {z:g}')
    if abs(zf/z-1)>.1:
        notes.append(f'The |Z| curve gives {sig(zf,3):g} ohm at {mhz:g} MHz, the table {z:g} ohm: both are from the sheet, the difference is inside the tolerance.')
    floor = min(max(FLOOR,1.5*READ)*top,.9*zf)
    C = {}
    for key,k,pts in (('impedance','Z',Z),('resistance','R',R),('reactance','X',X)):
        high = [i for i,(_,v) in enumerate(pts) if v>=floor]
        C[key+'_vs_frequency'] = dict(x='frequency_MHz',y=key+'_ohm',points=figcurves.thin_for_readers(pts[high[0]:high[-1]+1],.5*READ*top),
                                      cond=f'temperature and DC bias not stated; parts of the curve below {sig(floor,2):g} ohm not read',src='sheet',loc=floc+f', curve {k}',method='digitized',uncertainty=unc)
    C['reactance_vs_frequency']['note'] = 'The figure shows positive (inductive) reactance only; above the zero crossing the size follows from |Z| and R.'
    srf,peak = None,max(Z,key=lambda p:p[1])
    if peak[0]<.8*Z[-1][0]:
        srf = dict(typ=sig(peak[0],3),cond=f'frequency of the largest |Z|, {sig(peak[1],3):g} ohm',src='sheet',loc=floc+', maximum of curve Z',method='digitized',uncertainty='+-10 % (flat maximum)')
    return C,srf,notes,max(off),zf


def record(part,row,fig,caption,name,pdf,pages):
    maker,_,title = SHEETS[name]
    rpage,z,tol,mhz,dcr,amps,thick = row
    page,top,curve = fig
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),
                sha256=hashlib.sha256(pdf.read_bytes()).hexdigest(),revision=f"{maker} {title}, {len([p for p in pages if p.strip()])} pages, no revision printed (file of {created(pdf)})")]
    loc,floc = f'p. {rpage} table, row {part}',f'p. {page} figure {part}'
    said,notes,gaps,unclear = 'temperature not stated',[],[],[]
    lim = dict(min=sig((1-tol/100)*z),typ=z,max=sig((1+tol/100)*z),cond=f'{mhz:g} MHz, {said}',src='sheet',loc=loc)
    unc = f'+-{sig(READ*top,2):g} ohm (1 % of the axis)'
    Z,P = curve['Z'],{}
    if mhz==100:
        P['impedance_100MHz_ohm'] = lim
    else:
        P['impedance_100MHz_ohm'] = dict(typ=sig(at(Z,100.),3),cond=f'100 MHz, {said}; the table rates this part at {mhz:g} MHz only',src='sheet',loc=floc+', curve Z',method='digitized',uncertainty=unc)
        P[f'impedance_{mhz:g}MHz_ohm'] = lim
    if maker=='Chilisin' and thick:
        P['impedance_1GHz_ohm'] = dict(min=sig(.6*thick),typ=thick,max=sig(1.4*thick),cond=f'1 GHz, {said}',src='sheet',loc=loc)
    P['dcr_mohm'] = dict(max=dcr,cond=f'DC, {said}',src='sheet',loc=loc)
    if maker=='Chilisin':
        text = re.sub(r'\s+','',pages[rpage-1])
        if 'thetemperatureriseshallnotbemorethan30℃' not in text or '－55℃～125℃(Includingself-temperaturerise)' not in text:
            raise ValueError('the notes under the table differ')
        P['rated_current_A'] = dict(max=amps,cond='DC; temperature rise at most 30 °C, board and ambient temperature not stated',src='sheet',loc=loc+' and note Rate Current')
        where = f'p. {rpage} note Operating temperature range'
    else:
        if 'Rated current: based on temperature rise test' not in '\n'.join(pages):
            raise ValueError('the note on the rated current differs')
        P['rated_current_A'] = dict(max=amps,cond='DC; "based on temperature rise test", the rise is not stated',src='sheet',loc=loc)
        where = 'p. 1 chapter 1' if '-55~+125℃(Including self-temperature rise)' in pages[0] else None
    if where:
        for k,a in (('min',-55.),('max',125.)):
            P[f'temperature_{k}_C'] = {k:a,'cond':'operating temperature, including self-heating','src':'sheet','loc':where}
    else:
        gaps.append(dict(key='temperature_max_C',reason='the sheet states no operating temperature'))
    if caption and caption!=(dcr,amps):
        keys = [k for k,x,y in (('dcr_mohm',caption[0],dcr),('rated_current_A',caption[1],amps)) if x!=y]
        unclear.append(dict(kind='document',keys=keys,says=f'the table on p. {rpage} gives {dcr:g} mohm and {amps:g} A, the line under the figure on p. {page} {caption[0]:g} mohm and {caption[1]:g} A',used='the table values'))
    C,srf,more,off,zf = from_figure(curve,top,mhz,lim,floc)
    notes += more
    if srf:
        P['srf_MHz'] = srf
    if maker=='Chilisin':
        size = part[3:9]
        case,L,W,T,gap,over,across = SIZES[size]
        a,b,c = (sum(v)/2 for v in (gap,over,across))
        said = ', '.join(f'{n} {v[0]:g}'+(f' to {v[1]:g}' if v[1]!=v[0] else '') for n,v in (('gap A',gap),('overall B',over),('width C',across)))
        body = f'p. 1 Shape and Dimensions, type {size}'
        package = dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[1])],pins=dict(TWO_ENDS),lands_mm=[[1,-sig((a+b)/4),0,sig((b-a)/2),sig(c)],[2,sig((a+b)/4),0,sig((b-a)/2),sig(c)]],src='sheet',
                       loc=f'{body}; Recommended Pattern: {said} mm (middle of the ranges); body height: the maximum')
        series,kind = part[:3],'multilayer chip ferrite bead'
        gaps.append(dict(key='rated_current_vs_temperature',reason='the sheet gives no derating of the rated current'))
    else:
        case,L,W,T = '0603 (1608 metric)',(1.6,.15),(.8,.15),(thick or .8,.15)
        body = 'p. 1 chapter 2 Dimensions'
        package = dict(name=case,body_mm=[L[0],W[0],sig(T[0]+T[1])],pins=dict(TWO_ENDS),src='sheet',loc=body+'; body height: the maximum')
        gaps.append(dict(key='lands_mm',reason='the sheet recommends no land pattern'))
        series,kind = part[:3],'high-current multilayer chip ferrite bead' if part[:3]=='HCB' else 'multilayer chip ferrite bead'
    for n,(a,t) in (('length',L),('width',W),('thickness',T)):
        P[f'body_{n}_mm'] = dict(min=sig(a-t),typ=a,max=sig(a+t),cond='',src='sheet',loc=body)
    gaps.append(dict(key='impedance_vs_dc_bias',reason='the sheet has no curve or value under DC current'))
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer=maker,**{'class':'ferrite_bead'},status='research record',
               summary=f'{maker} {series} {kind}, {z:g} ohm at {mhz:g} MHz, {amps:g} A, {dcr:g} mohm maximum, {case}',family=f'{maker} {series} {kind}',
               sources=src,package=package,params=P,curves=C,gaps=gaps,**(dict(ambiguities=unclear) if unclear else {}),notes=notes+['Generated by partgen_chilisin_bead.py.'])
    err = bead.circuit(rec).error()
    if err>.25:
        rec['notes'].insert(0,f'The fitted circuit (haslam.parts.bead) misses the |Z| curve by up to {err:.0%}.')
    return rec,off,err,zf


def created(pdf):
    t = subprocess.run(['pdfinfo','-isodates',str(pdf)],check=True,capture_output=True).stdout.decode('utf-8','replace')
    return re.search(r'CreationDate:\s+(\d{4}-\d\d)',t)[1]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--sheets',default=','.join(SHEETS))
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    a = ap.parse_args(argv)
    failed,done = 0,set()
    for name in a.sheets.split(','):
        pdf = Path(a.cache)/f'{name}.pdf'
        pages = text_of(pdf)
        maker,colours,_ = SHEETS[name]
        table,odd = rows(pages,maker)
        figs,wrong,under = {},{},{}
        for i in range(1,len(pages)):
            got,bad = page_curves(pdf,i,colours,table)
            figs.update(got)
            wrong.update(bad)
            under.update(captions(pdf,i,table) if maker=='Chilisin' else {})
        print(f'{name}: {len(table)} rows, {len(figs)} figures, {len(under)} captions; lines not read: {odd}; rows without a figure: {sorted(set(table)-set(figs)-set(wrong))}; figures not read: {wrong}')
        for part in table:
            if a.parts and part not in a.parts or part not in figs or part in done:       # the older edition of a sheet serves only what the newer one lacks
                continue
            try:
                rec,off,err,z100 = record(part,table[part],figs[part],under.get(part),name,pdf,pages)
                bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
                if bad:
                    raise ValueError('; '.join(bad))
            except (ValueError,KeyError,IndexError,TypeError) as e:
                failed += 1
                print(f'{part}: FAILED {type(e).__name__} {e}')
                continue
            chosen.write(a.out,rec,a.parts)
            done.add(part)
            print(f'{part}: figure {z100:.4g} ohm, |Z| against R and X {off:.1%}, circuit error {err:.0%}'+(f'; {rec["ambiguities"]}' if rec.get('ambiguities') else ''))
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
