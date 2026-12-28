# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class ferrite_bead) for Laird chip ferrite beads (HI, HR, HZ, LF, LI, MI) from the catalogue "EMI Filtering & RF Inductors".

    python partgen_laird_bead.py CACHE_DIR [PART ...] [--out records/ferrite_bead] [--overlay DIR] [--jobs N]

CACHE_DIR holds the catalogue as laird.pdf with its address in laird.pdf.url. Without PART every row of the ratings tables (p. 5 to 8) that has a
figure is written; where the figure cannot be read or contradicts the
table by more than 25 %, only with --tables, with the table values and a gap that says so. The figures (p. 9 to 26) are bitmaps of |Z| against frequency at up to six direct currents, with printed axis labels and a
legend in the page text: rasterfig.py reads them by colour. Curves whose hue is the same (red and pink, blue and violet) are told apart by the
order of |Z| below resonance, which falls with the current; black curves cannot be told from the grid and are left out. |Z| without bias must
agree with the four table values; a biased curve is kept only if it is read without a hole around 100 MHz and lies in the order of the currents.
--overlay draws what was read over each figure: look at it.
The library holds a choice of the values (chosen.py): a run renews the records that are there. To bring back another part of the table, name it on the command line; another --out folder gets all.
"""
import argparse
import datetime
import hashlib
import math
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image,ImageDraw

import _haslam  # noqa: F401
import chosen
import figcurves
import figvec
import rasterfig
from haslam.parts import bead
from haslam.parts import library as partlib
from partgen_murata import TWO_ENDS
from partgen_tdk_bead import at,pages,sig

NAME = r'(?:HI|HR|HZ|LF|LI|MI)\d{4}[A-Z]\w{3}R-10'
KIND = {'HI':'high current','HR':'high bias retention','HZ':'high impedance','LF':'low frequency','LI':'low current','MI':'mid current'}      # p. 4
CASE = {'0201':'0201 (0603 metric)','0402':'0402 (1005 metric)','0603':'0603 (1608 metric)','0805':'0805 (2012 metric)','1206':'1206 (3216 metric)','1210':'1210 (3225 metric)',
        '1612':'1612 (4030 metric)','1806':'1806 (4516 metric)','1812':'1812 (4532 metric)','2220':'2220 (5650 metric)','3312':'3312 (8530 metric)'}
DPI,PT = 300,300/72
READ = .015                         # of the axis: reading error of a bitmap curve
FLOOR = .05                         # of the axis: a curve lower than this is not read


def number(v):
    return f'{v:g}'.replace('.','p')


def ratings(text):
    """{part: [(page, use, {25/100/500/1000: ohm}, peak ohm, peak MHz, DC ohm, A)]} of the tables on p. 5 to 8; a part may stand in two of them."""
    out,use = {},''
    n = r'([\d,.]+)'
    for page in range(5,9):
        for line in text[page-1].splitlines():
            m = re.search(r'FOR (SIGNAL|POWER) LINE|(4 LINES CHIP BEAD ARRAY)|(LOW FREQUENCY EMI)',line)
            if m:
                use = {'SIGNAL':'signal lines','POWER':'power lines'}.get(m[1],'low frequency' if m[3] else 'array')
            p = re.search(rf'\s({NAME})\s+(.*)',line)
            if not p:
                continue
            v = lambda t:float(t.replace(',',''))
            m = re.fullmatch(rf'{n}\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}\s*',p[2])
            if m:
                g = [v(t) for t in m.groups()]
                out.setdefault(p[1],[]).append((page,use,dict(zip((25,100,500,1000),g)),g[4],g[5],g[6],g[7]/1e3))
                continue
            m = re.fullmatch(rf'{n} @ {n} MHz\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}\s+{n}\s*',p[2])
            if m:
                g = [v(t) for t in m.groups()]
                out.setdefault(p[1],[]).append((page,use,{g[1]:g[0],100:g[2],500:g[3]},g[4],g[5],g[6],g[7]/1e3))
            else:
                print('row not matched:',line.strip())
    return out


def sizes(text):
    """{EIA size: (A, B, C, D) mm} of p. 30."""
    return {m[1]:tuple(float(m[k]) for k in (2,3,4,5)) for m in re.finditer(r'\d{4} \((\d{4})\)\s+([\d.]+) \([\d.]+\)\s+([\d.]+) \([\d.]+\)\s+([\d.]+) \([\d.]+\)\s+([\d.]+) \([\d.]+\)',text[29])}


def read_page(pdf,page,overlay=None,only=None):
    """{part: (page, axis top, {A: [(MHz, ohm)]}, [currents of the legend])}, and the printed remarks."""
    words = [w for w in figvec._words(str(pdf),page)]
    names = [(x,y,t) for x,y,t,_,_ in words if re.fullmatch(NAME,t) and (not only or t in only)]
    if not names:
        return {}
    a = rasterfig.render(pdf,page,DPI)
    boxes = rasterfig.pictures(pdf,page)
    im = Image.fromarray(a.astype('uint8'))
    draw = ImageDraw.Draw(im)
    out = {}
    for x,y,name in names:
        try:
            out[name] = figure(a,words,page,x,y,draw,boxes)
        except ValueError as e:
            print(f'{name}: figure on p. {page} not read: {e}')
            out[name] = page,None,{},[],{}
    if overlay:
        im.crop((100,430,2150,2950)).save(Path(overlay)/f'laird-{page:02d}.png')
    return out


def figure(a,words,page,x,y,draw,boxes):
    left = [(float(t),yy,r) for _,yy,t,l,r in words if re.fullmatch(r'\d+',t) and y<yy<y+125 and x-105<r<x-50]
    edge = max({round(q[2]) for q in left},key=lambda r:sum(abs(q[2]-r)<1.5 for q in left))
    left = [q for q in left if abs(q[2]-edge)<1.5]
    top,low = max(left),min(left)
    below = [(float(t),xx) for xx,yy,t,_,_ in words if t in ('1','10','100','1000','3000','10000') and low[1]-2<yy<low[1]+14 and max(edge,x-110)<xx<x+125]
    lo,hi = min(below),max(below)
    if low[0]!=0 or lo[0]!=1 or len(below)<4:
        raise ValueError(f'axes {low[0]:g} to {top[0]:g} ohm, {[b[0] for b in below]} MHz')
    centre = (lo[1]+hi[1])/2,(top[1]+low[1])/2
    near = [q for q in boxes if q[0]<centre[0]<q[2] and q[1]<centre[1]<q[3]]
    if len(near)!=1:
        raise ValueError(f'{len(near)} pictures')
    box = rasterfig.grid_box(a,[v*PT for v in near[0]],rasterfig.log_ticks(lo[0],hi[0]),45)
    fitx,fity = rasterfig.grid_fit(a,box,rasterfig.log_ticks(lo[0],hi[0]),[v/top[0] for v,_,_ in left])
    if fitx<.7 or fity<.7:
        raise ValueError(f'the grid does not fit the labels ({fitx:.2f}, {fity:.2f})')
    height,wide = box[3]-box[1],box[2]-box[0]
    off = [abs((box[3]-yy*PT)/height-v/top[0]) for v,yy,_ in left]
    offx = [abs((xx*PT-box[0])/wide-math.log(v)/math.log(hi[0])) for v,xx in below]
    if max(off)>.07 or max(offx)>.06 or max(off)-min(off)>.05:
        raise ValueError(f'labels off the frame by {max(off):.3f}, {max(offx):.3f}')
    legend = []
    for (x0,y0,t,l,_),(x1,y1,u,_,r) in zip(words,words[1:]):
        if re.fullmatch(r'[\d.,]+',t) and re.fullmatch(r'(?i)m?a(mps?)?',u) and abs(y0-y1)<1 and x-90<x0<x+110 and top[1]-3<y0<low[1]:
            legend.append((float(t.replace(',',''))*(1e-3 if u.lower()=='ma' else 1.),l,y0,r))
    if not legend or min(legend)[0]!=0 or len({q[0] for q in legend})!=len(legend):
        raise ValueError(f'legend {[q[0] for q in legend]}')
    colours = {}
    for amps,l,yy,_ in legend:                          # the short line before each entry
        seg = a[int(yy*PT)-3:int(yy*PT)+4,int((l-11)*PT):int((l-1)*PT)].reshape(-1,3)
        s = rasterfig.chroma(seg)[2]
        k = np.argsort(s)[-20:]
        colours[round(amps,6)] = tuple(seg[k].mean(0)) if s[k].mean()>30 else (20.,20.,20.)
    hide = [((min(q[1] for q in legend)-14)*PT,(min(q[2] for q in legend)-8)*PT,(max(q[3] for q in legend)+4)*PT,(max(q[2] for q in legend)+8)*PT)]
    curve,alone = {},False
    for g in rasterfig.hue_groups(colours):
        got = []
        for _ in g:
            p = rasterfig.follow(a,box,tuple(np.mean([colours[k] for k in g],0)),[c for k,c in colours.items() if k not in g],skip=hide,taken=got,least=22.)
            if len(p)<.15*wide:
                break
            got.append(p)
        if len(got)<len(g):
            print(f'  p. {page}: {len(got)} of the curves {g} A found')
            if len(got)!=1 or g[0]!=0:                  # which of them it is cannot be said
                continue
            alone = True                                # taken for the one without bias if no other lies above it
        smooth = [rasterfig.unkinked(rasterfig.smooth(p,.02)) for p in got]
        spans = [(p[0][0],p[-1][0]) for p in smooth]
        if len(got)>1 and any(min(a[1],b[1])-max(a[0],b[0])<.5*min(b[1]-b[0],a[1]-a[0]) for a,b in zip(spans,spans[1:])):
            print(f'  p. {page}: pieces, not curves, of {g} A')            # they may be two parts of one curve
            continue
        grid = np.linspace(.2,.7,26)
        if any(np.median(np.abs(np.interp(grid,*zip(*p))-np.interp(grid,*zip(*q))))<.012 for i,p in enumerate(smooth) for q in smooth[:i]):
            print(f'  p. {page}: one curve read twice, of {g} A')
            continue
        smooth.sort(key=lambda p:-np.interp(np.linspace(.35,.65,9),*zip(*p)).sum())
        for amps,p in zip(sorted(g),smooth):
            curve[amps] = [(hi[0]**f,v*top[0]) for f,v in p]
    level = {k:np.interp(np.linspace(.3,.6,13),[math.log(f)/math.log(hi[0]) for f,_ in p],[v for _,v in p]).mean() for k,p in curve.items()}
    if alone and level[0.]<max(level.values())-.005*top[0]:
        print(f'  p. {page}: the only curve of its hue is not the one without bias')
        del curve[0.]
    for amps,p in curve.items():
        draw.line([(box[0]+math.log(f)/math.log(hi[0])*wide,box[3]-v/top[0]*height) for f,v in p],fill=(0,0,0) if amps==0 else (255,140,0),width=1)
        k = min(range(len(p)),key=lambda i:abs(p[i][0]-100*1.25**sorted(curve).index(amps)))
        draw.text((box[0]+math.log(p[k][0])/math.log(hi[0])*wide-12,box[3]-p[k][1]/top[0]*height-10),f'{amps:g}',fill=(0,0,0),font_size=20,stroke_width=3,stroke_fill=(255,255,120))
    draw.rectangle(box,outline=(255,0,255))
    return page,top[0],curve,sorted(colours),colours


class Unread(ValueError):
    """The figure of a part cannot be read with certainty, or it contradicts the table."""


def around(pts,lo=70.,hi=140.):
    """The curve is read without a hole wider than 6 % in frequency from lo to hi."""
    f = [p[0] for p in pts]
    return f[0]<=lo and f[-1]>=hi and max(b/a for a,b in zip(f,f[1:]) if b>lo and a<hi)<1.12


def stretch(pts,floor):
    """The part above `floor`, cut at a hole of more than 25 % in frequency: the piece that holds the maximum."""
    pts = [p for p in pts]
    k = max(range(len(pts)),key=lambda i:pts[i][1])
    a = b = k
    while a>0 and pts[a-1][1]>=floor and pts[a][0]/pts[a-1][0]<1.25:
        a -= 1
    while b<len(pts)-1 and pts[b+1][1]>=floor and pts[b+1][0]/pts[b][0]<1.25:
        b += 1
    return pts[a:b+1]


def record(part,rows,fig,pdf,size):
    page,use,z,peak,fpeak,dcr,amps = rows[0]
    fpage,top,curve,legend,_ = fig
    raw = pdf.read_bytes()
    src = [dict(id='sheet',kind='datasheet',url=Path(str(pdf)+'.url').read_text().strip(),retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(raw).hexdigest(),
                revision='Laird Technologies catalogue "EMI Filtering & RF Inductors", SIP-CAT-EMI FILTERING RF 0413, 68 pages (April 2013)')]
    loc,floc = f'p. {page} table for {use}, row {part}',f'p. {fpage} figure {part}'
    P,C,notes,amb = {},{},[],[]
    for f,v in sorted(z.items()):
        P[f"impedance_{'1GHz' if f==1000 else f'{f:g}MHz'}_ohm"] = dict(typ=v,cond=f'{f:g} MHz, typical, no DC bias, temperature not stated; the sheet gives no tolerance',src='sheet',loc=loc)
    P['impedance_peak_ohm'] = dict(typ=peak,cond=f'largest |Z|, at {fpeak:g} MHz',src='sheet',loc=loc)
    P['srf_MHz'] = dict(typ=fpeak,cond=f'frequency of the largest |Z|, {peak:g} ohm',src='sheet',loc=loc)
    P['dcr_mohm'] = dict(max=sig(dcr*1e3),cond='DC, temperature not stated',src='sheet',loc=loc)
    P['rated_current_A'] = dict(max=amps,cond='DC, continuous; "most current ratings are based upon a 40 °C temperature rise" (p. 4 note); the catalogue gives no derating with ambient temperature',src='sheet',loc=loc)
    P['temperature_min_C'] = dict(min=-40.,cond='operating temperature, where no other is defined for the part',src='sheet',loc='p. 4 Test conditions')
    P['temperature_max_C'] = dict(max=125.,cond='operating temperature, where no other is defined for the part',src='sheet',loc='p. 4 Test conditions')
    for other in rows[1:]:
        if other[2:]!=rows[0][2:]:
            show = lambda r:', '.join(f'{v:g} ohm at {f:g} MHz' for f,v in r[2].items())+f', peak {r[3]:g} ohm at {r[4]:g} MHz, {r[5]:g} ohm DC, {r[6]:g} A'
            amb.append(dict(kind='document',keys=['impedance_100MHz_ohm'],says=f'The catalogue lists the part twice. p. {page} ({use}): {show(rows[0])}. p. {other[0]} ({other[1]}): {show(other)}.',used=f'p. {page}'))
    gaps,bias,lost,before = [],[],[],len(amb)
    try:
        none = curve.get(0.)
        if none is None:
            raise Unread('the curve without bias could not be read from it with certainty')
        off = {f:at(none,f*.9999) for f in z if at(none,f*.9999) is not None}
        look = 100 if 100 in off else max((f for f in off if f<100),default=None)
        if look is None:
            raise Unread('the curve without bias is read at no frequency of the table')
        bad = {f:(round(off[f],1),z[f]) for f in off if abs(off[f]-z[f])>max(.1*z[f],3*READ*top)}
        if abs(off[look]/z[look]-1)>.25 and abs(off[look]-z[look])>3*READ*top:
            raise Unread(f'what was read as the curve without bias has {off[look]:.3g} ohm at {look:g} MHz where the table has {z[look]:g}')
        if bad:
            notes.append('Figure and table differ: '+', '.join(f'{a:g} against {b:g} ohm at {f:g} MHz' for f,(a,b) in sorted(bad.items()))+". Both are Laird's.")
            amb.append(dict(kind='figure',keys=['impedance_100MHz_ohm','impedance_vs_frequency'],says=notes[-1],used='both: table in params, figure in curves'))
        unc = f'+-{sig(READ*top,2):g} ohm ({READ:.1%} of the axis)'
        said = 'temperature not stated'
        def put(key,pts,cond,what):
            floor = min(FLOOR*top,.9*max(v for _,v in pts))
            pts = stretch(pts,floor)
            C[key] = dict(x='frequency_MHz',y='impedance_ohm',points=figcurves.thin_for_readers(pts,READ*top),cond=f'{cond}, {said}; parts of the curve below {sig(floor,2):g} ohm not read; straight lines between the points, over f or log f, keep the uncertainty',
                          src='sheet',loc=f'{floc}, curve {what}',method='digitized',uncertainty=unc)
        put('impedance_vs_frequency',none,'no DC bias','0 A')
        high = max(C['impedance_vs_frequency']['points'],key=lambda p:p[1])
        ends = C['impedance_vs_frequency']['points'][0][0],C['impedance_vs_frequency']['points'][-1][0]
        if not ends[0]<=fpeak<=ends[1]:
            notes.append(f'The curve could be read from {ends[0]:g} MHz to {ends[1]:g} MHz only; the largest |Z| of the table, {peak:g} ohm, lies at {fpeak:g} MHz.')
        elif abs(high[1]/peak-1)>.1 and abs(high[1]-peak)>3*READ*top:
            amb.append(dict(kind='figure',keys=['impedance_peak_ohm','impedance_vs_frequency'],says=f'The table gives a largest |Z| of {peak:g} ohm at {fpeak:g} MHz, the figure {high[1]:g} ohm at {high[0]:g} MHz.',used='both: table in params, figure in curves'))
        bias,last,lost = ([[0.,sig(off[100],3)]],off[100],[]) if 100 in off else ([],0.,[])
        for i in legend[1:]:
            p = curve.get(i)
            v = at(p,100.) if p else None
            if v is None or not around(p) or v>last+READ*top or v<0:
                lost.append(i)
                continue
            last = v
            bias.append([i,sig(max(v,0.),3)])
            if v>=FLOOR*top or max(q[1] for q in p)>.15*top:
                put(f'impedance_vs_frequency_dc{number(i)}A',p,f'{i:g} A DC',f'{i:g} A')
        if len(bias)>1:
            C['impedance_vs_dc_bias'] = dict(x='dc_bias_A',y='impedance_ohm',points=bias,cond=f'100 MHz, {said}',src='sheet',loc=f'{floc}, curves read at 100 MHz',method='digitized',uncertainty=unc)
        else:
            gaps.append(dict(key='impedance_vs_dc_bias',reason=f'the figure on p. {fpage} has curves under DC current, but '+('none could be read with certainty from the bitmap' if 100 in off else 'the curve without bias is hidden under the others at 100 MHz')))
        if lost:
            notes.append('Curves of the figure not recorded because they could not be told apart or read around 100 MHz: '+', '.join(f'{i:g} A' for i in lost)+'.')
        if len(bias)>1 and max(b[0] for b in bias)<amps*.999:
            notes.append(f'The recorded bias data end at {max(b[0] for b in bias):g} A, below the rated {amps:g} A.')
    except Unread as e:                                 # the ratings stand without the figure
        C,bias,lost,notes = {},[],[],[]
        del amb[before:]
        gaps = [dict(key=k,reason=f'the catalogue has a bitmap figure on p. {fpage}, but {e}; only the table is used') for k in ('impedance_vs_frequency','impedance_vs_dc_bias')]
    for key in ('resistance_vs_frequency','reactance_vs_frequency'):
        gaps.append(dict(key=key,reason='the catalogue draws |Z| only'))
    A,B,H,D = size[part[2:6]]
    package = dict(name=CASE[part[2:6]],body_mm=[A,B,H],pins=dict(TWO_ENDS),src='sheet',loc=f'p. 30 Dimension, row ({part[2:6]}): A, B, C nominal, terminal length D {D:g} mm; "dimension (height) may vary with current and impedance rating requirements". The catalogue has no land pattern for chip beads')
    rec = dict(schema=partlib.SCHEMA,mpn=part,manufacturer='Laird',**{'class':'ferrite_bead'},status='research record',
               summary=f'Laird {part[:2]} {KIND[part[:2]]} chip ferrite bead, {z[100]:g} ohm at 100 MHz, {amps:g} A, {sig(dcr*1e3):g} mohm maximum, {CASE[part[2:6]]}',
               family=f'Laird {part[:2]} {KIND[part[:2]]} multilayer chip ferrite bead',sources=src,package=package,params=P,curves=C,gaps=gaps,notes=notes+['Generated by partgen_laird_bead.py.'])
    if amb:
        rec['ambiguities'] = amb
    return rec,max(0,len(bias)-1),lost


def job(args):
    return read_page(*args)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'ferrite_bead'))
    ap.add_argument('--tables',action='store_true',help='also write parts of which only the table can be used')
    ap.add_argument('--overlay')
    ap.add_argument('--jobs',type=int,default=4)
    a = ap.parse_args(argv)
    pdf = Path(a.cache)/'laird.pdf'
    text = pages(pdf)
    rows,size = ratings(text),sizes(text)
    figs = {}
    with ProcessPoolExecutor(a.jobs) as pool:
        for got in pool.map(job,[(pdf,p,a.overlay,a.parts) for p in range(9,27)]):
            for k,v in got.items():
                if k in figs:
                    print(k,'has two figures')
                figs[k] = v
    print(f'{len(rows)} parts in the tables, {len(figs)} figures; without a figure: {sorted(set(rows)-set(figs))}; without a row: {sorted(set(figs)-set(rows))}')
    failed = 0
    for part in a.parts or sorted(set(rows)&set(figs)):
        try:
            rec,n,lost = record(part,rows[part],figs[part],pdf,size)
            if not rec['curves'] and not a.tables:
                print(f"{part}: left out: {rec['gaps'][0]['reason']}")
                continue
            off = [i for i in bead.biased(rec) if i and bead.circuit(rec,i).error()>.1] if rec['curves'] else []
            if off:                                     # not the shape of a bead: the trace left its curve
                print(f'{part}: read again without {off} A')
                fig = figs[part]
                rec,n,lost = record(part,rows[part],fig[:2]+({k:v for k,v in fig[2].items() if k not in off},)+fig[3:],pdf,size)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
            fit = {i:bead.circuit(rec,i).error() for i in bead.biased(rec)} if 'impedance_vs_frequency' in rec['curves'] else {}
        except (ValueError,KeyError,IndexError) as e:
            failed += 1
            print(f'{part}: FAILED {type(e).__name__} {e}')
            continue
        chosen.write(a.out,rec,a.parts)
        print(f"{part}: {n} bias currents"+(f', without {lost}' if lost else '')+', circuit error '+', '.join(f'{i:g} A {e:.0%}' for i,e in fit.items())+(f"; {rec['notes'][0]}" if rec['notes'][0].startswith('Figure') else '')+(f"; {rec['gaps'][0]['reason']}" if not rec['curves'] else ''))
    return 1 if chosen.absent(a.parts) or failed else 0


if __name__=='__main__':
    sys.exit(main())
