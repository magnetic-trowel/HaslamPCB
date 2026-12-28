# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Full records (class capacitor) for aluminium electrolytic, polymer and hybrid capacitors of many makers, from the series data sheet.

    python partgen_bulkcap.py CACHE_DIR SERIES|all [PART ...] [--out records/capacitor] [--list] [--rows]

SERIES is a key of bulkcap_series.SERIES, which describes one data sheet each: where the ratings stand, and what the ratings table does not
print (dissipation factor, leakage rule, endurance, ripple factors, sizes). CACHE_DIR holds the sheets under the `file` of the entry; the
modification day of a file is its day of retrieval. Without PART a spread of ratings is written (`choose`), not the whole table.
Safeguards: every row is taken from the page by pattern; every constant of an entry rests on the sentences or table rows in `expect`, looked up
in the text of the sheet; a line or cell that looks like a rating and did not match is printed. --rows prints the table as read.
A sheet without a text layer is read by eye instead: its entry holds the rows and, in `seen`, the checksum of the file they were read from.
Afterwards run equaltables.py on the parts written: it marks the values that repeat one figure of a table.
partgen_elcap.py is the older generator of the same class (Panasonic FK to KYOCERA AVX TAJ). Needs pdftotext (poppler).
"""
import argparse
import datetime
import functools
import hashlib
import html
import math
import re
import subprocess
import sys
from pathlib import Path

import _haslam  # noqa: F401
import figvec
from haslam.parts import library as partlib
from partgen_murata import sig

# (rated voltage, capacitance) wanted first; then the table is thinned evenly up to LEAST rows
WANTED = [(6.3,470),(6.3,1000),(10,220),(10,470),(16,100),(16,220),(16,470),(25,100),(25,220),(25,470),(25,1000),(35,100),(35,220),(35,470),(50,47),(50,100),(50,220),(63,100)]
LEAST = 9


@functools.lru_cache(maxsize=None)
def text(pdf,first,last,comma=False):
    """Text of the pages, one space between words, a line per line; thousands commas taken out, or decimal commas (comma=True) made points."""
    r = subprocess.run(['pdftotext','-layout','-f',str(first),'-l',str(last),str(pdf),'-'],check=True,capture_output=True)
    t = html.unescape(re.sub(r'[ \t　\xa0]+',' ',r.stdout.decode('utf-8').replace('\f','\n').replace('\u2126','\u03a9')))
    return re.sub(r' ?[×✕╳] ?','×',re.sub(r'(?<=\d),(?=\d)','.',t) if comma else re.sub(r'(?<=\d),(?=\d{3}(?!\d))','',t))


@functools.lru_cache(maxsize=None)
def words(pdf,page):
    """[x0, y0, x1, y1, word] of a page."""
    r = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8')
    return [(*map(float,m.groups()[:4]),html.unescape(m[5])) for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</word>',r)]


def glued(ws,gap):
    """Words of a sheet that spaces its letters apart ('6', '.', '3'), joined where less than `gap` points lie between them."""
    out = []
    for w in sorted(ws,key=lambda w:(round((w[1]+w[3])/2),w[0])):
        q = out[-1] if out else None
        if q and abs(q[1]+q[3]-w[1]-w[3])<2 and -1<w[0]-q[2]<gap:
            out[-1] = (q[0],q[1],w[2],q[3],q[4]+w[4])
        else:
            out.append(w)
    return out


def number(v):
    try:
        return float(v)
    except (TypeError,ValueError):
        return v


def code(c):
    """'4R7' -> 4.7, 'R47' -> 0.47, '101' -> 100 (uF)."""
    return float(c.replace('R','.')) if 'R' in c else float(c[:2])*10**int(c[2])


def line_rows(s,pdf):
    """Rows of a table that prints one part, or several side by side, on a line."""
    found,lost = [],[]
    for p in s['pages']:
        for line in text(pdf,p,p,s.get('comma',False)).splitlines():
            got = list(re.finditer(s['row'],line))
            n = len(re.findall(s['part'],line))
            if n>len(got):
                lost.append(f'p. {p}: {line.strip()}')
            for m in got:
                r = {k:number(v) if k not in ('pn','size','V_code','cap_code') else v for k,v in m.groupdict().items() if v is not None}
                try:
                    found.append(s['decode'](dict(r,page=p)))
                except ValueError as e:          # the part number does not say what the row says
                    lost.append(f'p. {p}: {e}')
    return [r for r in found if r],lost


def header(ws,heads,shape):
    """(y, [x centre]) of the first line of the page that holds the voltages in this order; shape: how one is printed, or the list of all."""
    for w in sorted(ws,key=lambda w:w[1]):
        line = sorted(q for q in ws if abs((q[1]+q[3]-w[1]-w[3])/2)<2.5)
        xs,want = [],[shape.format(v) for v in heads] if isinstance(shape,str) else list(shape)
        for q in line:
            if want and q[4]==want[0]:
                xs.append((q[0]+q[2])/2)
                want.pop(0)
        if not want:
            return (w[1]+w[3])/2,xs
    raise ValueError(f'no line with the voltages {heads}')


def matrix_rows(s,pdf):
    """Rows of a table with the capacitance down and the voltage across; a cell is a size (or a case code) and the numbers right of it.

    s['matrix']: one dict per table: page, heads (voltages from left to right), shape of a printed voltage, left (x where the cells begin, in
    points; the capacitances stand left of cap_right), end (y of the last row, in points), more (pairs of columns of one page: lo, hi in x);
    s['cell']: names of the numbers after the size; s['case']: pattern of the size. A cell belongs to the voltage whose heading stands nearest
    above its middle and to the capacitance nearest in height; where two are about as near, the cell is printed and left out."""
    found,lost = [],[]
    case = s.get('case',r'(?P<D>\d+(?:\.\d+)?)[×xX*](?P<L>\d+(?:\.\d+)?)')
    for t in s['matrix']:
        page = t['page']
        ws = [w for w in words(pdf,page) if t.get('lo',0)<=w[0]<t.get('hi',1e4) and w[1]>=t.get('top',0)]
        if 'glue' in s:
            ws = glued(ws,s['glue'])
        y0,xs = header(ws,t['heads'],t.get('shape','{:g}'))
        ws = [w for w in ws if y0+3<(w[1]+w[3])/2<t['end']]
        if t.get('by_size'):
            for r in size_rows(ws,xs,t,s,lost):
                found.append(s['decode'](r))
            continue
        caps = [((w[1]+w[3])/2,float(w[4].replace(',',''))) for w in ws if w[2]<=t['cap_right'] and re.fullmatch(r'[\d,]+(\.\d+)?',w[4])]
        lines = []
        for w in sorted((w for w in ws if w[0]>=t['left']),key=lambda w:((w[1]+w[3])/2,w[0])):
            y = (w[1]+w[3])/2
            if lines and abs(lines[-1][0]-y)<s.get('same_line',2.):
                lines[-1][1].append(w)
            else:
                lines.append((y,[w]))
        for y,row in lines:
            row = ' '.join(f'{w[4]}@{w[0]:.1f}:{w[2]:.1f}' for w in sorted(row,key=lambda w:w[0]))
            row = re.sub(r'(?<=\d)@[\d.:]+ ([×xX*])@[\d.:]+ (?=\d)','×',row)
            row = re.sub(r'(?<=\d[×xX])@[\d.:]+ (?=\d)','',row)
            row = re.sub(r'(?<=\d)@[\d.:]+ (?=[×xX*]\d)','',row)
            for part in re.split(rf' (?={case}@)'.replace('?P<D>','?:').replace('?P<L>','?:').replace('?P<size>','?:'),row):
                m = re.match(rf'{case}@(?P<x0>[\d.]+):(?P<x1>[\d.]+)(?P<nums>(?: \S+@[\d.:]+)*)$',part)
                nums = re.findall(r' ([\d.,]+)@[\d.]+:([\d.]+)',m['nums']) if m else []
                if not m or len(nums)!=len(s['cell']):
                    lost.append(f'p. {page} y {y:.0f}: {re.sub("@[0-9.:]+","",part)}')
                    continue
                mid = (float(m['x0'])+float(nums[-1][1]))/2
                V = min(zip(xs,t['heads']),key=lambda h:abs(h[0]-mid))[1]
                d = sorted((abs(cy-y),c) for cy,c in caps)
                if len(d)>1 and d[1][0]-d[0][0]<s.get('apart',1.5):
                    lost.append(f'p. {page} y {y:.0f}: {re.sub("@[0-9.:]+","",part)}: between {d[0][1]:g} and {d[1][1]:g} uF')
                    continue
                r = dict(page=page,V=float(V),cap=d[0][1],**{k:number(v) if k!='size' else v for k,v in m.groupdict().items() if k in ('D','L','size')},**{k:float(v.replace(',','')) for k,(v,_) in zip(s['cell'],nums)})
                found.append(s['decode'](r))
    return [r for r in found if r],lost


def size_rows(ws,xs,t,s,lost):
    """Rows of a table with the size down and the voltage across; a cell holds the numbers s['cell'], the capacitance among them. A number belongs
    to the voltage between whose neighbours' middles it stands (t['edges']: those borders, where the headings are not centred)."""
    sizes = [((w[1]+w[3])/2,float(m[1]),float(m[2])) for w in ws if w[2]<=t['cap_right'] and (m:=re.fullmatch(r'(\d+(?:\.\d+)?)[×xX*](\d+(?:\.\d+)?)L?',w[4]))]
    edges = t.get('edges') or [(a+b)/2 for a,b in zip(xs,xs[1:])]
    lines = {}
    for w in sorted((w for w in ws if w[0]>=t['left']),key=lambda w:w[0]):
        y = (w[1]+w[3])/2
        k = next((q for q in lines if abs(q-y)<s.get('same_line',2.)),y)
        lines.setdefault(k,{}).setdefault(t['heads'][sum((w[0]+w[2])/2>e for e in edges)],[]).append(w[4])
    for y,cells in lines.items():
        d = sorted((abs(cy-y),D,L) for cy,D,L in sizes)
        for V,v in cells.items():
            if len(v)!=len(s['cell']) or not all(re.fullmatch(r'[\d,]+(\.\d+)?',q) for q in v) or len(d)>1 and d[1][0]-d[0][0]<s.get('apart',1.5):
                lost.append(f"p. {t['page']} y {y:.0f}, {V:g} V: {' '.join(v)}")
                continue
            yield dict(page=t['page'],V=float(V),D=d[0][1],L=d[0][2],**{k:float(q.replace(',','')) for k,q in zip(s['cell'],v)})


def stack_rows(s,pdf):
    """Rows of a table that prints the voltage once, in a tall cell beside the block of rows it holds for.

    s['stack']: one dict per panel: page, lo and hi (x of the panel), cap (x where the capacitances begin; the voltages stand left of it), top
    and end (y); s['cell']: names of the numbers after capacitance and size. A new block begins where the capacitance falls; there must be as
    many blocks as voltages, and each voltage must stand beside its own block."""
    found,lost = [],[]
    for t in s['stack']:
        ws = [w for w in words(pdf,t['page']) if t['lo']<=w[0]<t['hi'] and t['top']<(w[1]+w[3])/2<t['end']]
        volts = sorted(((w[1]+w[3])/2,float(w[4])) for w in ws if w[0]<t['cap'] and re.fullmatch(r'\d+(\.\d+)?',w[4]))
        lines = []
        for w in sorted((w for w in ws if w[0]>=t['cap']),key=lambda w:(w[1]+w[3])/2):
            y = (w[1]+w[3])/2
            if lines and y-lines[-1][0]<s.get('same_line',3.):
                lines[-1][1].append(w)
            else:
                lines.append((y,[w]))
        blocks = []
        for y,row in lines:
            row = re.sub(r' ?× ?','×',' '.join(w[4] for w in sorted(row)).replace(',',''))
            m = re.fullmatch(r'(\d+(?:\.\d+)?) (\d+(?:\.\d+)?)×(\d+(?:\.\d+)?)((?: \d+(?:\.\d+)?)+)',row)
            if not m or len(m[4].split())!=len(s['cell']):
                lost.append(f"p. {t['page']} y {y:.0f}: {row}")
                continue
            r = dict(page=t['page'],cap=float(m[1]),D=float(m[2]),L=float(m[3]),**dict(zip(s['cell'],map(float,m[4].split()))))
            if not blocks or r['cap']<blocks[-1][-1][1]['cap']:
                blocks.append([])
            blocks[-1].append((y,r))
        if len(blocks)!=len(volts) or any(not b[0][0]-3<y<b[-1][0]+3 for (y,_),b in zip(volts,blocks)):
            raise ValueError(f"p. {t['page']}: voltages {volts} do not stand beside {[(b[0][0],b[-1][0]) for b in blocks]}")
        found += [s['decode'](dict(r,V=V)) for (_,V),b in zip(volts,blocks) for _,r in b]
    return found,lost


@functools.lru_cache(maxsize=None)
def rules(pdf,page):
    """Ruled lines of a page: horizontal (y, x0, x1) and vertical (x, y0, y1)."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    h,v = [],[]
    for _,_,_,ls in figvec._paths(svg,rules=True):
        for l in map(figvec._thin,ls):
            k = figvec._straight(l)
            x,y = [p[0] for p in l],[p[1] for p in l]
            if k=='h':
                h.append((sum(y)/len(y),min(x),max(x)))
            elif k=='v':
                v.append((sum(x)/len(x),min(y),max(y)))
    return h,v


def cell(pdf,page,x,y,t):
    """Lines of words, [(y, text)], in the ruled cell of the page around the point; a cell that spans several rows is one cell."""
    h,v = rules(pdf,page)
    up = max((q for q,a,b in h if q<y and a-1<x<b+1),default=0.)
    down = min((q for q,a,b in h if q>y and a-1<x<b+1),default=1e4)
    left = max((q for q,a,b in v if q<x and a-1<y<b+1),default=0.)
    right = min((q for q,a,b in v if q>x and a-1<y<b+1),default=1e4)
    out = []
    for w in sorted((w for w in words(pdf,page) if left-.5<(w[0]+w[2])/2<right+.5 and up-.5<(w[1]+w[3])/2<down+.5),key=lambda w:(w[1]+w[3])/2):
        yy = (w[1]+w[3])/2
        if out and yy-out[-1][0]<2.5:
            out[-1][1].append(w)
        else:
            out.append((yy,[w]))
    return [(yy,re.sub(r'(?<=\d) ?[×xX*✕╳] ?(?=\d)','×',re.sub(r'(?<=\d),(?=\d{3}(?!\d))','',' '.join(q[4] for q in sorted(ws)).replace(t.get('times','×'),'×')))) for yy,ws in out]


def ruled_rows(s,pdf):
    """Rows of a table with ruled cells, some of them merged over several rows.

    s['ruled']: one dict per panel: page, top and end (y in points), cols (name -> x inside the column), V for a table with the voltage
    across, times, what the text layer holds for the sign × where it is another character, and stop, a word of the line below the table. Every line of print of the panel is a
    height at which all columns are read: a cell with one line holds for all rows it spans, a cell with several lines gives the line at that
    height. A size, or a capacitance beside a size, that ends up in no rating is printed."""
    found,lost = [],[]
    for t in s['ruled']:
        page,xs,seen,used = t['page'],t['cols'],set(),set()
        lines,end = [],min((w[1] for w in words(pdf,page) if w[4]==t.get('stop')),default=t['end'])
        for y in sorted((w[1]+w[3])/2 for w in words(pdf,page) if any(w[0]-1<x<w[2]+1 for x in xs.values())):
            if t['top']<y<end and (not lines or y-lines[-1]>1.):
                lines.append(y)
        for y in lines:
            r,at = dict(page=page,**({'V':t['V']} if 'V' in t else {})),[]
            for k,x in xs.items():
                c = cell(pdf,page,x,y,t)
                v = c[0] if len(c)==1 else next((q for q in c if abs(q[0]-y)<2.5),None)
                if v is None:
                    break
                at.append((k,round(v[0],1),v[1]))
                r[k] = number(v[1].strip('()')) if k not in ('pn','size','V') else v[1]
            else:
                m = re.fullmatch(r'\(?(\d+(?:\.\d+)?)×(\d+(?:\.\d+)?)L?\)?',r.pop('size'))
                if not m or tuple(at) in seen or any(isinstance(v,str) and k not in ('pn','V') for k,v in r.items()):
                    continue
                seen.add(tuple(at))
                used |= set(at)
                try:
                    found.append(s['decode'](dict(r,D=float(m[1]),L=float(m[2]))))
                except ValueError as e:
                    lost.append(f'p. {page} y {y:.0f}: {e}')
        for k in ('size','cap'):
            for y in lines:
                for yy,v in cell(pdf,page,xs[k],y,t):
                    if (k,round(yy,1),v) not in used and re.search(r'\d',v) and t['top']<yy<end and (k=='size' or any(re.search(r'\d',q[1]) for q in cell(pdf,page,xs['size'],y,t))):
                        used.add((k,round(yy,1),v))
                        lost.append(f"p. {page} y {yy:.0f}{' '+format(t['V'],'g')+' V' if 'V' in t else ''}: {k} {v}")
    return [r for r in found if r],lost


def seen_rows(s,pdf):
    """Rows of a sheet whose pages are drawings without text, as read by eye: s['by_eye'] = {page: '16 100 6.3x5.8 0.16 45 950; ...'}, voltage,
    capacitance, size and the numbers s['cell']. s['seen'] is the SHA-256 of the file they were read from; another file is refused."""
    if hashlib.sha256(Path(pdf).read_bytes()).hexdigest()!=s['seen']:
        raise ValueError(f'{pdf} is not the file the rows were read from')
    out = []
    for page,table in s['by_eye'].items():
        for row in table.split(';'):
            V,cap,size,*v = row.split()
            D,L = map(float,size.split('x'))
            out.append(s['decode'](dict(page=page,V=float(V),cap=float(cap),D=D,L=L,**dict(zip(s['cell'],map(float,v),strict=True)))))
    return out,[]


def rows(s,cache):
    return (seen_rows if 'seen' in s else matrix_rows if 'matrix' in s else stack_rows if 'stack' in s else ruled_rows if 'ruled' in s else line_rows)(s,Path(cache)/s['file'])


@functools.lru_cache(maxsize=None)
def traces(pdf,page,at,limits):
    """[(f in Hz, Z in ohm)] of each impedance curve of the figure around the point `at` of the page, highest at the right end first (of two that meet there, the one that begins higher).
    limits: (left, right, bottom, top) of the two logarithmic axes. A curve drawn as a branch is completed with the curve it leaves,
    a curve drawn in two pieces with its first piece."""
    a,b,lo,hi = limits
    ends = {(page,*at):(('log!',a,b),('log!',lo,hi))}
    fig = [f for f in figvec.figures(str(pdf),page,ends=ends,strokes=.8,crossing=True) if f['frame'][0]<at[0]<f['frame'][2] and f['frame'][1]<at[1]<f['frame'][3]]
    if len(fig)!=1 or 'error' in fig[0]:
        raise ValueError(f'p. {page}: no figure around {at}')
    out = [sorted(set(q['points'])) for q in fig[0]['traces']]
    out = [q for q in out if q[-1][0]>5*q[0][0] and q[-1][1]<q[0][1]]          # not a piece of the frame or of the grid
    whole = [q for q in out if q[0][1]>.95*hi or q[0][0]<1.05*a]
    done = []
    for q in (q for q in out if q not in whole):
        f = q[0][0]
        def gap(w):          # a straight piece ends a little before or after its bow begins: compare 1/(2 pi f Z) there
            g = min(f,w[-1][0])
            return abs(math.log(figvec.sample(w,[g],True,True)[0][1]*g/(q[0][1]*f)))
        stem = min((w for w in whole if w[-1][0]>.7*f and w not in done),key=gap)
        if gap(stem)>.05:
            raise ValueError(f'p. {page}: a curve begins at {q[0]} on no other curve')
        q[:0] = [p for p in stem if p[0]<f]
        if stem[-1][0]<1.3*f:
            done.append(stem)
    out = [q for q in out if q not in done]
    return sorted(out,key=lambda q:(-round(math.log(q[-1][1]),2),-q[0][1]))


def impedance(s,r,pdf):
    """The curve of typical impedance over frequency of this rating, or None. s['z_figs']: (page, name, point inside the frame, limits of the
    axes, [(uF, V, D, L)] from the highest curve at the right end to the lowest). Below the corner the curve has to agree with the capacitance."""
    for page,name,at,limits,parts in s.get('z_figs',()):
        if (r['cap'],r['V'],r['D'],r['L']) in parts:
            got = traces(pdf,page,at,limits)
            if len(got)!=len(parts):
                raise ValueError(f'{name}: {len(got)} curves for {len(parts)} parts')
            q = got[parts.index((r['cap'],r['V'],r['D'],r['L']))]
            a,b = max(q[0][0],limits[0]),min(q[-1][0],limits[1])
            n = round(8*math.log10(b/a))
            pts = figvec.sample(q,[a*(b/a)**(i/n) for i in range(n+1)],True,True)
            f,z = min(pts,key=lambda p:abs(math.log(p[0]/100)))
            if not .75<z*2*math.pi*f*r['cap']*1e-6<1.25:
                raise ValueError(f'{name}: {z:g} ohm at {f:g} Hz is not {r["cap"]:g} uF')
            return dict(x='frequency_Hz',y='impedance_mohm',points=[[sig(x),sig(1e3*y)] for x,y in pts],cond='20 °C, typical',src='sheet',loc=f'p. {page} {name}',method='digitized',uncertainty='+-3 % (half the drawn line)')
    return None


def drawn(s,r):
    return any((r['cap'],r['V'],r['D'],r['L']) in f[4] for f in s.get('z_figs',()))


def choose(s,found):
    """Ratings with a curve of their own, the ratings boards use most, one size each, then rows spread evenly over the rest."""
    found = [r for r in found if r['V']<=100 and s.get('keep',lambda r:True)(r)]
    out = [r for r in found if drawn(s,r)]
    for V,c in s.get('wanted',WANTED):
        r = next((r for r in found if r['V']==V and r['cap']==c),None)
        if r and r not in out:
            out.append(r)
    rest = sorted((r for r in found if r not in out and r['cap']<=1000),key=lambda r:(r['V'],r['cap'])) or [r for r in found if r not in out]
    n = min(s.get('least',LEAST)-len(out),len(rest))
    out += [rest[int((i+.5)*len(rest)/n)] for i in range(n)]
    return sorted(out,key=lambda r:(r['V'],r['cap'],r['pn']))


def of(v,r):
    return v(r) if callable(v) else v


def hz(f):
    return f'{f}Hz' if f<1000 else f'{f//1000}kHz'


def lands(package,s,r):
    """The land pattern of the sheet, s['land']: gap, length and width of the two lands; otherwise why there is none, s['no_land']."""
    land = of(s.get('land'),r)
    if land:
        a,b,c = land
        package['lands_mm'] = [[1,-sig((a+b)/2),0,b,c],[2,sig((a+b)/2),0,b,c]]
        package['loc'] += f"lands from {s['land_loc']}: gap {a:g}, length {b:g}, width {c:g} mm; pin numbers are those of this record"
    else:
        package['loc'] += s.get('no_land','no land pattern on this sheet')+', pin numbers are those of this record'


def record(s,r,cache):
    pdf = Path(cache)/s['file']
    flat = re.sub(r'\s+',' ',text(pdf,s.get('first',1),s.get('last',30),s.get('comma',False)))
    for e in s.get('expect',()):
        if e not in flat:
            raise ValueError(f'the sheet does not say "{e}"')
    raw = pdf.read_bytes()
    rev = re.search(s['revision'],flat) if s.get('revision') else None
    if s.get('revision') and not rev:
        raise ValueError('no revision found')
    day = lambda p:datetime.date.fromtimestamp(p.stat().st_mtime).isoformat()
    sources = [dict(id='sheet',kind='datasheet',url=s['url'],retrieved=day(pdf),sha256=hashlib.sha256(raw).hexdigest(),
                    revision=s.get('doc') or f"{s['maker']} {s['name']} series data sheet, "+(rev[0].strip() if rev else 'without a date'))]
    for more in s.get('more',()):
        q = Path(cache)/more['file']
        if (g:=more.get('expect')) and g not in re.sub(r'\s+',' ',text(q,1,30)):
            raise ValueError(f"{more['file']} does not say \"{g}\"")
        sources.append(dict(id=more['id'],kind='datasheet',url=more['url'],retrieved=day(q),sha256=hashlib.sha256(q.read_bytes()).hexdigest(),revision=more['revision']))
    cap,V,D,L,tol = r['cap'],r['V'],r['D'],r['L'],s.get('tol',20)
    spec,dims = s.get('spec','p. 1 "Specifications"'),of(s.get('dims','p. 1 "Dimensions"'),r)
    row = f"p. {r['page']} {s.get('table','ratings table')}, "+(f"row {r['shown']}" if 'shown' in r else f"{V:g} V, {cap:g} uF, {D:g} x {L:g} mm")
    P,gaps,notes = {},[],[]
    def put(k,cond,loc=row,method=None,**v):
        P[k] = dict(**{a:b if isinstance(b,int) and k.endswith('_count') else float(b) for a,b in v.items() if b is not None},cond=cond,src='sheet',loc=loc,**({'method':method} if method else {}))
    small = s.get('small') or f"{s.get('small_Hz',120)} Hz, 20 °C"
    put('capacitance_uF',small+'; limits computed as nominal x (1 +- tolerance)',method='computed',min=sig(cap*(1-tol/100)),typ=cap,max=sig(cap*(1+tol/100)))
    put('capacitance_tolerance_pct',small,spec,min=-tol,max=tol)
    put('rated_V',of(s.get('rated_cond','rated voltage'),r),max=V)
    if 'derated' in s:
        put('category_V',s['derated_cond'],max=s['derated'][V])
    if 'surge' in s:
        x = of(s['surge'],r)
        put('surge_V',s['surge_cond'],s.get('surge_loc',spec) or row,s.get('surge_method'),max=x)
    lo,hi = of(s['temp'],r)
    put('temperature_min_C','category temperature',spec,min=lo)
    put('temperature_max_C','category temperature',spec,max=hi)
    if 'tan' in r:
        put('dissipation_factor_fraction',small,max=r['tan'])
    else:
        t = of(s['tan'],r)
        if cap<=s.get('tan_top',1e9):
            put('dissipation_factor_fraction',small+(f', value for {V:g} V' if s.get('tan_by_V',True) else ''),spec,max=t)
        else:
            gaps.append(dict(key='dissipation_factor_fraction',reason=f"the sheet gives {t:g} for {V:g} V and the rule \"{s['tan_rule']}\", which leaves the value at {cap:g} uF open"))
    said = s.get('limit','')           # said of a column that does not say max.
    if 'esr' in r:
        put('esr_100kHz_mohm',s.get('esr_cond','100 kHz, 20 °C')+said,max=sig(r['esr']*s.get('esr_unit',1)))
        if 'esr_cold' in r:
            put(*s['cold'],max=sig(r['esr_cold']*s.get('esr_unit',1)))
    elif 'z' in r:
        put('impedance_100kHz_mohm',s.get('z_cond','100 kHz, 20 °C')+said,max=sig(r['z']*s.get('esr_unit',1e3)))
        if 'z_cold' in r:
            put(*s['cold'],max=sig(r['z_cold']*s.get('esr_unit',1e3)))
        if s['tech']!='aluminium electrolytic':
            gaps.append(dict(key='esr_100kHz_mohm',reason='the sheet limits the impedance at 100 kHz instead, which is not below the ESR'))
    else:
        gaps.append(dict(key='esr_100kHz_mohm',reason=s['no_esr']))
    if 'esr120' in r:
        put('esr_120Hz_mohm','120 Hz, 20 °C'+said,max=sig(r['esr120']*s.get('esr120_unit',1e3)))
    f = s.get('ripple_Hz',100000)
    put(f"ripple_current_{hz(f)}_{s['at']}C_A",f"{hz(f).replace('Hz',' Hz').replace('k Hz',' kHz')}, {s['at']} °C, rms"+s.get('ripple_note',''),max=sig(r['ripple']/s.get('ripple_unit',1e3)))
    for k,(f2,t2) in s.get('more_ripple',{}).items():
        if k in r:
            put(f'ripple_current_{hz(f2)}_{t2}C_A',f"{hz(f2).replace('Hz',' Hz').replace('k Hz',' kHz')}, {t2} °C, rms",max=sig(r[k]/s.get('ripple_unit',1e3)))
    for t2,k in s.get('ripple_at',{}).items():         # other temperatures, as a factor on the rated current
        put(f"ripple_current_{hz(f)}_{t2}C_A",f"{hz(f).replace('Hz',' Hz').replace('k Hz',' kHz')}, {t2} °C, rms: {k:g} x the current at {s['at']} °C",s['ripple_at_loc'],'computed',max=sig(k*r['ripple']/s.get('ripple_unit',1e3)))
    if 'esl' in s:
        put('esl_nH',*s['esl_said'],typ=of(s['esl'],r))
    if 'lc' in r:
        put('leakage_current_uA',s['leak_rule'],max=r['lc'])
    else:
        cv,least = of(s['leak'],r)
        put('leakage_current_uA',of(s['leak_rule'],r),spec,'computed',max=sig(max(cv*cap*V,least)))
    hours = r.get('life') or of(s['life'],r)
    put('endurance_s',f"{hours:g} h, {s['life_cond']}",row if 'life' in r else s.get('life_loc',spec),min=hours*3600.)
    fac = of(s.get('factors'),r)
    if fac:
        for f,k in fac.items():
            put(f'ripple_factor_{hz(f)}_fraction','factor on the rated ripple current',s.get('factors_loc','p. 1 frequency multipliers of the ripple current'),typ=k)
    ratio = of(s.get('ratio'),r)
    if ratio:
        for t,k in ratio.items():
            put(f'impedance_ratio_m{t}C_ratio',f"Z(-{t} °C)/Z(+20 °C) at {s.get('ratio_at','120 Hz')}",spec,max=k)
    pins = {'1':'anode (+)','2':'cathode (-)'}
    if s['mount']=='chip':
        W,H = r['W'],r['H']
        for key,v,t in (('length',L,s['chip_tol'][0]),('width',W,s['chip_tol'][1]),('thickness',H,s['chip_tol'][2])):
            less,more = t if isinstance(t,tuple) else (t,t)
            put(f'body_{key}_mm','',dims,min=sig(v-less),typ=v,max=sig(v+more))
        pins['1'] += s.get('mark','')
        package = dict(name=f"{s['chip']} chip, height {H:g} mm",body_mm=[L,W,P['body_thickness_mm']['max']],pins=pins,src='sheet',loc=f"{dims}: {s['terminals']}; body height: the maximum; ")
        lands(package,s,r)
    elif s['mount']=='radial':
        pitch,dp = of(s['pitch'],r),s.get('pitch_tol',.5)
        up,dD = of(s['longer'],r),of(s['wider'],r)
        if pitch:
            put('lead_pitch_mm','straight leads',dims,typ=pitch,**({} if dp is None else dict(min=sig(pitch-dp),max=sig(pitch+dp))))
        else:
            gaps.append(dict(key='lead_pitch_mm',reason=s['no_pitch']))
        put('body_height_mm','length without the leads',f'{dims} and {row}',typ=L,max=sig(L+up))
        how = f"; diameter nominal, +{dD:g} mm at most; body height: the maximum, length +{up:g} mm"+s.get('anode','')
        if not s.get('anode'):
            how += '; pin numbers are those of this record'
        package = dict(name=f'radial can {D:g} x {L:g} mm'+(f', {pitch:g} mm pitch' if pitch else ''),body_mm=[D,D,sig(L+up)],pins=pins,src='sheet',loc=f'{dims} and {row}{how}')
    else:
        seat,below,above = of(s['can'],r)
        put('body_height_mm','',dims,min=sig(L-below) if below is not None else None,typ=L,max=sig(L+above))
        pins['2'] += s.get('mark','')
        package = dict(name=f'SMD can {D:g} x {L:g} mm',**({'body_mm':[seat,seat,sig(L+above)]} if seat else {}),pins=pins,src='sheet',
                       loc=f'{dims}: seat; body height: the maximum; ' if seat else f'{dims}, which gives the can but not the size of the plastic base; ')
        lands(package,s,r)
    notes += [of(n,r) for n in s.get('notes',()) if of(n,r)]
    if s.get('aged') and s['aged'][0] in r:
        notes.append(f"{s['aged'][1]}: at most {s['aged'][2].format(r[s['aged'][0]])} ({row}).")
    curve = impedance(s,r,pdf)
    if curve and 'impedance_100kHz_mohm' in P and curve['points'][-1][1]>1.03*P['impedance_100kHz_mohm']['max']:
        raise ValueError(f"typical impedance {curve['points'][-1][1]:g} mohm above the limit {P['impedance_100kHz_mohm']['max']:g}")
    notes.append('Generated by partgen_bulkcap.py'+('.' if curve else '; '+s.get('curves','the sheet gives no curve of impedance or ESR over frequency for this part.')))
    main = max((k for k in P if k.startswith('ripple_current_')),key=lambda k:P[k]['max'])
    ohm = [f"{P[k]['max']:g} mohm {n} at 100 kHz, " for k,n in (('esr_100kHz_mohm','ESR'),('impedance_100kHz_mohm','impedance')) if k in P]
    _,_,fr,t,_ = main.split('_')
    family = f"{s['maker']} {s['name']} {s['kind']}"
    return dict(schema=partlib.SCHEMA,mpn=r['pn'],manufacturer=s.get('manufacturer',s['maker']),**{'class':'capacitor'},technology=s['tech'],status='research record',
                summary=f"{family}, {cap:g} uF +-{tol} % {V:g} V, {package['name']}, {''.join(ohm)}{P[main]['max']:g} A ripple at {fr}, {t[:-1]} °C, {hours:g} h",
                family=family,**({'variants':r['variants']} if r.get('variants') else {}),sources=sources,package=package,params=P,**({'curves':{'impedance_vs_frequency':curve}} if curve else {}),**({'gaps':gaps} if gaps else {}),notes=notes)


def run(key,s,a):
    found,lost = rows(s,a.cache)
    for line in lost:
        print(f'{key}: NOT MATCHED {line}')
    twice = {r['pn'] for r in found if sum(q['pn']==r['pn'] for q in found)>1}
    if twice:
        print(f'{key}: same part number twice {sorted(twice)}')
    if a.rows:
        for r in found:
            print(key,' '.join(f'{k}={v:g}' if isinstance(v,float) else f'{k}={v}' for k,v in r.items() if k!='variants'))
        return 0
    take = [r for r in found if r['pn'] in a.parts] if a.parts else found if 'seen' in s else choose(s,[r for r in found if r['pn'] not in twice])
    failed = n = 0
    for r in take:
        try:
            rec = record(s,r,a.cache)
            bad = partlib.check(partlib.annotate(rec))+partlib.missing(rec)
            if bad:
                raise ValueError('; '.join(bad))
        except (ValueError,KeyError,IndexError,TypeError,AttributeError) as e:
            failed += 1
            print(f"{r['pn']}: FAILED {type(e).__name__} {e}")
            continue
        n += 1
        if a.list:
            print(rec['summary'],'|',rec['mpn'])
        else:
            partlib.write(Path(a.out)/partlib.filename(rec['mpn']),rec)
    print(f'{key}: {len(found)} rows read, {n} records, {len(lost)} lines not matched, {failed} failed')
    return failed


def main(argv=None):
    from bulkcap_series import SERIES
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('cache')
    ap.add_argument('series',choices=[*SERIES,'all'])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--out',default=str(partlib.ROOT/'capacitor'))
    ap.add_argument('--list',action='store_true')
    ap.add_argument('--rows',action='store_true')
    a = ap.parse_args(argv)
    return 1 if sum(run(k,s,a) for k,s in SERIES.items() if a.series in (k,'all')) else 0


if __name__=='__main__':
    sys.exit(main())
