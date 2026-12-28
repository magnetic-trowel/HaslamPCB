# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""L against current and temperature rise against current of type sheets that print one small vector panel per part number (Sumida, Laird).

    python sheetfigs.py FILE.pdf        list what is read

Each panel is titled `7. CD75NP-330KC`. L stands on the left axis (red at the first temperature of the legend, green at the second), the temperature rise on the
right axis (blue). The legend is read from the page: a sheet whose legend strokes have other colours is refused. Labels run evenly from 0 to the last value between
the edges of the frame (bourns_figures.even_axis). `fixed` names the colours of a sheet that prints no legend, looked at on the rendered page.
"""
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import figpanels
import figvec
from bourns_figures import _at, _down, _sig, even_axis, thin


def _hue(c):
    v = [float(x) for x in re.findall(r'[\d.]+(?=%)',c)]
    if len(v)!=3 or max(v)-min(v)<30:
        return None
    return ('red','green','blue')[v.index(max(v))]


def _grids(lines):
    """Frames (x0, y0, x1, y1) of the grids drawn as straight lines: horizontals of one extent and verticals of one extent that close a rectangle."""
    H,V = {},{}
    for l in lines:
        (xa,xb),(ya,yb) = ((min(v),max(v)) for v in zip(*l))
        if yb-ya<.6 and xb-xa>40:
            H.setdefault((round(xa/1.5),round(xb/1.5)),[]).append((ya,xa,xb))
        elif xb-xa<.6 and yb-ya>40:
            V.setdefault((round(ya/1.5),round(yb/1.5)),[]).append((xa,ya,yb))
    out = {}
    for hs in H.values():
        for vs in V.values():
            x0,x1,y0,y1 = hs[0][1],hs[0][2],vs[0][1],vs[0][2]
            if all(any(abs(h[0]-y)<1.6 for h in hs) for y in (y0,y1)) and all(any(abs(v[0]-x)<1.6 for v in vs) for x in (x0,x1)):
                out[tuple(round(v/4) for v in (x0,y0,x1,y1))] = (x0,y0,x1,y1)
    return list(out.values())


def _legend(words,strokes):
    """{colour: temperature in °C, or 'T'} from the legend strokes above the first panel and the words right of them."""
    out = {}
    for x,y,t,left,_ in words:
        m = re.fullmatch(r'L?[(（](\d+)(?:℃?[)）])?',t)
        is_rise = re.fullmatch(r'[△ΔT]+',t)
        if not (m or is_rise) or y>200:
            continue
        near = [(left-x1,h) for h,x0,x1,yy in strokes if abs(yy-y)<6 and 0<left-x1<45]
        if near:
            h = min(near)[1]
            what = int(m[1]) if m else 'T'
            if out.setdefault(h,what)!=what:
                raise ValueError(f'legend: {h} is {out[h]} and {what}')
    return out


def _curve(strokes,frame,xtop,ytop,rise=False):
    """[(x, y)] of the longest stroke, from the left edge on. rise: a temperature rise is 0 without current, so its line may begin a little later, if it begins low."""
    x0,y0,x1,y1 = frame
    parts = figpanels.joined([figvec._clip(l,x0-.8,y0-.8,x1+.8,y1+.8) for l in strokes],near=1.2)
    best = max(parts,key=lambda c:c[-1][0]-c[0][0])
    rest = [c for c in parts if c is not best and c[-1][0]-c[0][0]>.05*(x1-x0)]
    if rest:
        raise ValueError(f'{len(rest)+1} pieces of one curve')
    out = []
    for x,y in best:
        q = (max(0.,(x-x0)/(x1-x0)*xtop),max(0.,(y1-y)/(y1-y0)*ytop))
        if not out or q[0]>out[-1][0]:
            out.append(q)
    if len(out)<3 or out[0][0]>(.06 if rise and out[0][1]<.05*ytop else .02)*xtop:
        raise ValueError(f'curve starts at {out[0][0]:.3g} A')
    return [(0.,out[0][1])]+out[1:]


def _axis(labels,lo,hi):
    """(last value, largest distance of a label from its even place, message) of an axis that runs from 0 at lo to its last label at hi. Labels rounded to
    their printed decimals (0.24 as 0.2) pass, a label elsewhere does not."""
    if len({t for _,t in labels})<3:
        raise ValueError(f'{len(labels)} axis labels')
    try:
        return even_axis(labels,None,lo,hi)
    except ValueError as e:
        top = max(float(t) for _,t in labels)
        for p,t in labels:
            even = (p-lo)/(hi-lo)*top
            if abs(even-float(t))>.51*10**-len(t.partition('.')[2])+.02*top:
                raise ValueError(f'{e}; label {t} stands at {even:.4g} of {top:g}')
        ends = [p for p,t in labels if float(t)==top]
        if min(abs(p-hi) for p in ends)>.03*abs(hi-lo):
            raise ValueError(f'last label {top:g} is not at the edge')
        return top,.02,''


def _whole(words):
    """Digits that touch are one number: a sheet that spaces its labels by hand comes out as "1", "2" for 12."""
    out = []
    for w in words:
        x,y,t,l,r = w
        if out and t.isdigit() and out[-1][2].isdigit() and abs(out[-1][1]-y)<.2 and abs(l-out[-1][4])<.05:
            _,_,t0,l0,_ = out.pop()
            w = ((l0+r)/2,y,t0+t,l0,r)
        out.append(w)
    return out


def read(pdf,names,fixed=None):
    """{name: dict(page, title, legend, L={temperature: points}, T=points or None, xtop, ytop, ttop)} and what could not be read, for the part names given."""
    out,bad = {},[]
    count = int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],check=True,capture_output=True,text=True).stdout)[1])
    legend = {}
    for page in range(1,count+1):
        words = _whole([(x,y,t.replace('Ø','0').replace('－','-'),l,r) for x,y,t,l,r in figvec._words(str(pdf),page)])
        for i,(x,y,t,l,r) in reversed(list(enumerate(words))):          # "24.NAME" is a number and a name
            m = re.fullmatch(r'(\d+\.)(\D\S+)',t)
            if m and m[2] in names:
                words[i:i+1] = [(l-3,y,m[1],l-6,l-1),(x,y,m[2],l,r)]
        titles = [(x,y,t,l) for x,y,t,l,_ in words if t in names]
        heads = titles if fixed else [w for w in titles if any(re.fullmatch(r'\d+\.',u[2]) and abs(u[1]-w[1])<3 and 0<w[3]-u[4]<12 for u in words)]
        if not heads:
            continue
        svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
        paths = [(_hue(c),l,float(w or 0)) for _,c,w,ls in figvec._paths(svg,steps=16) for l in ls]
        drawn = [(h,l) for h,l,_ in paths]
        first = min(w[1] for w in heads)
        here = _legend(words,[(h,min(p[0] for p in l),max(p[0] for p in l),l[0][1]) for h,l in drawn if h and l[0][1]<first and abs(l[0][1]-l[-1][1])<1])
        legend = fixed or here or legend
        temps = {h:t for h,t in legend.items() if t!='T'}
        rise = next((h for h,t in legend.items() if t=='T'),None)
        main = 'red' if 'red' in temps else next(iter(temps),None)
        if not temps or not rise:
            bad.append(f'p. {page}: legend {legend}'); continue
        frames = [p['frame'] for p in figpanels.panels(pdf,page)]
        grids = _grids([l for h,l,_ in paths if not h])
        for x,y,name,left in heads:
            under_title = lambda f:f[0]-12<x<f[2]+25 and -4<f[1]-y<48 and f[2]-f[0]<200 and f[3]-f[1]<160
            try:
                near = [f for f in {tuple(f) for f in frames} if under_title(f)] or [f for f in grids if under_title(f)]
                if len(near)!=1:
                    raise ValueError(f'{len(near)} frames under the title')
                x0,y0,x1,y1 = f = near[0]
                under = [(a,t) for a,b,t,_,_ in words if x0-10<a<x1+10 and y1+1<b<y1+24 and re.fullmatch(r'[\d.]+',t)]
                level = {}
                for a,b,t,_,_ in words:
                    if x0-10<a<x1+10 and y1+1<b<y1+24 and re.fullmatch(r'\d+(\.\d+)?',t):
                        level.setdefault(round(b/3),[]).append((a,t))
                under = max(level.values(),key=len,default=[])
                # the 0 of the left axis stands left of the frame, the 0 of the right axis right of it
                under = [(a,t) for a,t in under if not (a>x1+3 and t=='0')]
                xtop,xoff,xsaid = _axis(under,x0,x1)
                ytop,yoff,ysaid = _axis([(b,t) for a,b,t,l,r in words if y0-7<b<y1+7 and x0-32<l and r<x0+1.5 and re.fullmatch(r'\d+(\.\d+)?',t)],y1,y0)
                mine = {}
                wide = {}
                for h,l,w in paths:
                    if h and x0-1.5<l[0][0]<x1+1.5 and y0-3<l[0][1]<y1+3:
                        wide[h] = max(w,wide.get(h,0))
                for h,l,w in paths:
                    if h and w>.6*wide.get(h,0) and len(l)>1 and all(x0-1.5<p[0]<x1+1.5 and y0-3<p[1]<y1+3 for p in (l if len(l)<3 else l[:3])):
                        mine.setdefault(h,[]).append(l)
                got = dict(page=page,title=name,legend=dict(legend),xtop=xtop,ytop=ytop,said=[s for s in (xsaid,ysaid) if s],L={},T=None,frame=f,off=max(xoff,yoff))
                for h,t in temps.items():
                    if h in mine:
                        got['L'][t] = _curve(mine[h],f,xtop,ytop)
                if temps[main] not in got['L']:
                    raise ValueError(f'no {main} curve')
                got['t0'] = temps[main]
                if rise in mine:
                    try:
                        ttop,toff,tsaid = _axis([(b,t) for a,b,t,l,r in words if y0-7<b<y1+7 and x1-1<l<x1+22 and re.fullmatch(r'\d+(\.\d+)?',t)],y1,y0)
                        got.update(T=_curve(mine[rise],f,xtop,ttop,rise=True),ttop=ttop)
                        if tsaid:
                            got['said'].append(tsaid)
                    except ValueError as e:
                        bad.append(f'p. {page} {name}: temperature rise: {e}')
                if got['said']:
                    raise ValueError(f"axis labels {got['said']}")
                if name in out:
                    raise ValueError('second panel')
                out[name] = got
            except ValueError as e:
                bad.append(f'p. {page} {name}: {e}')
    return out,bad


def _line(labels,lo,hi):
    """Value at the edge hi of an axis with 0 at lo whose grid runs on past its last label: a straight line through the labels. One label may be a stray of the next panel."""
    labels = [(p,float(t)) for p,t in labels]
    for left in [None]+(labels if len(labels)>4 else []):
        use = [v for v in labels if v is not left]
        if len({v for _,v in use})<3:
            continue
        n,sp,sv = len(use),sum(p for p,_ in use),sum(v for _,v in use)
        slope = (n*sum(p*v for p,v in use)-sp*sv)/(n*sum(p*p for p,_ in use)-sp*sp)
        base = (sv-slope*sp)/n
        edge,top = slope*hi+base,max(v for _,v in use)
        if abs(slope*lo+base)<.02*abs(edge) and max(abs(slope*p+base-v) for p,v in use)<.02*top and .97*top<edge<1.6*top:
            return edge
    return None


def _edge(labels,lo,hi):
    """Value of the axis at the frame edge hi: even labels up to the edge (_axis), else a straight line through the labels (_line)."""
    try:
        top,_,said = _axis(labels,lo,hi)
        if not said:
            return top
    except ValueError as e:
        said = e
    edge = _line(labels,lo,hi)
    if edge is None:
        raise ValueError(said)
    return edge


def _pictures(svg):
    """Boxes (x0,y0,x1,y1) of the pictures that a page of pdftocairo's SVG shows."""
    root,boxes = ET.fromstring(svg),set()
    named = {e.get('id'):e for e in root.iter() if e.get('id')}
    def walk(e,m,depth):
        tag,t = e.tag.split('}')[-1],re.match(r'matrix\((.*)\)',e.get('transform') or '')
        if t:
            a,(b,c) = m,([float(v) for v in t[1].split(',')][i:i+3] for i in (0,3))
            b,c,d,f,g,h = *b,*c
            m = (a[0]*b+a[2]*c,a[1]*b+a[3]*c,a[0]*d+a[2]*f,a[1]*d+a[3]*f,a[0]*g+a[2]*h+a[4],a[1]*g+a[3]*h+a[5])
        if tag=='image':
            w,h = float(e.get('width')),float(e.get('height'))
            boxes.add((m[4],m[5],m[4]+m[0]*w+m[2]*h,m[5]+m[1]*w+m[3]*h))
        elif tag=='use':
            to = named.get((e.get('{http://www.w3.org/1999/xlink}href') or '')[1:])
            if to is not None and depth<12:
                walk(to,m,depth+1)
        elif tag not in ('defs','mask','clipPath','pattern'):
            for c in e:
                walk(c,m,depth)
    walk(root,(1.,0.,0.,1.,0.,0.),0)
    return sorted(boxes)


def read_apart(pdf,names,alias=None):
    """As read(), for a sheet that prints L and the temperature rise in panels of their own under the part's name, in one colour and without a legend (Panasonic PCC).
    The rise panel holds two curves: the test board that heats more goes to T, the other to T2. alias: {title as printed: part name} for a misprinted title.
    Returns the panels, the refusals, and {part name: how many of its panels are pictures}."""
    out,bad,pictures = {},[],{}
    count = int(re.search(r'Pages:\s+(\d+)',subprocess.run(['pdfinfo',str(pdf)],check=True,capture_output=True,text=True).stdout)[1])
    for page in range(1,count+1):
        words = [(x,y,t.translate({0xFF3B:None,0xFF3D:None}),l,r) for x,y,t,l,r in figvec._words(str(pdf),page)]
        heads = [(x,y,(alias or {}).get(t,t)) for x,y,t,_,_ in words if (alias or {}).get(t,t) in names]
        if not heads:
            continue
        svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
        paths = [(_hue(c),l) for _,c,w,ls in figvec._paths(svg,steps=16) for l in ls]
        outlines = []
        shown = [b for b in _pictures(svg) if 60<b[2]-b[0]<200 and 40<b[3]-b[1]<160]
        frames = [p['frame'] for p in figpanels.panels(pdf,page)]+_grids([l for h,l in paths if not h])
        for x,y,name in heads:
            near = {}
            for f in frames:
                if f[0]-12<x<f[2]+25 and 0<f[1]-y<24 and 60<f[2]-f[0]<200 and 40<f[3]-f[1]<160:
                    near.setdefault(tuple(round(v/5) for v in f),f)
            if not near:                # a picture, or the row of the table
                # a picture may begin above the title
                pictures[name] = pictures.get(name,0)+any(b[0]-12<x<b[2]+12 and -15<b[1]-y<24 for b in shown)
                continue
            try:
                x0,y0,x1,y1 = f = min(near.values(),key=lambda f:abs(x-(f[0]+f[2])/2))
                level = {}
                for a,b,t,_,_ in words:
                    if x0-10<a<x1+10 and y1+1<b<y1+24 and re.fullmatch(r'\d+(\.\d+)?',t):
                        level.setdefault(round(b/3),[]).append((a,t))
                xtop = _edge(max(level.values(),key=len,default=[]),x0,x1)
                ytop = _edge([(b,t) for a,b,t,l,r in words if y0-7<b<y1+7 and x0-32<l and r<x0+1.5 and re.fullmatch(r'\d+(\.\d+)?',t)],y1,y0)
                mine = [l for h,l in paths if h=='blue' and len(l)>1 and all(x0-7<a<x1+7 and y0-8<b<y1+3 for a,b in l)]      # a curve may run over the edge: _curve cuts it there
                mine = figpanels.joined(mine,near=.1)            # a curve may be cut into strokes that touch
                whole = [l for l in mine if abs(l[-1][0]-l[0][0])>.4*(x1-x0)]
                filled = False
                if not whole or y1-max(b for a,b in whole[0])<.1*(y1-y0) and len(whole)==len(mine)==1:           # curves, or the dashes of one, drawn as the filled outline of their stroke
                    outlines = outlines or [(_hue(c),l) for _,c,w,ls in figvec._paths(svg,ribbons=True,steps=16) for l in ls if len(l)>1]
                    filled = True
                    mine = figpanels.joined([l for h,l in outlines if h=='blue' and all(x0-7<a<x1+7 and y0-8<b<y1+3 for a,b in l)],near=.1)
                    whole = [l for l in mine if abs(l[-1][0]-l[0][0])>.4*(x1-x0)]
                if not whole:
                    raise ValueError('no curve')
                got = out.setdefault(name,dict(title=name,legend={'blue':None},L={},T=None,said=[],t0=None))
                if y1-max(b for a,b in whole[0])>.1*(y1-y0):
                    if len(mine)!=1 or None in got['L']:
                        raise ValueError(f'{len(mine)} strokes in the inductance panel')
                    got['L'][None] = _curve(mine,f,xtop,ytop)
                    got.update(page=page,xtop=xtop,ytop=ytop)
                else:
                    short = [l for l in mine if l not in whole]
                    # the middle line of a short thick outline runs from corner to corner: only its middle is on the curve
                    pieces = [(sum(q[0] for q in l)/len(l),sum(q[1] for q in l)/len(l)) for l in short] if filled else [q for l in short for q in l]
                    curves = [_curve([l],f,xtop,ytop,rise=True) for l in whole]
                    if pieces:          # the dashes of one curve
                        curves.append(_curve([sorted(pieces)],f,xtop,ytop,rise=True))
                    if len(curves)!=2 or got['T']:
                        raise ValueError(f'{len(curves)} temperature rise curves')
                    common = .6*min(c[-1][0] for c in curves)
                    curves.sort(key=lambda c:-_at(c,common))
                    got.update(T=curves[0],T2=curves[1],tpage=page,xttop=xtop,ttop=ytop)
            except ValueError as e:
                bad.append(f'p. {page} {name}: {e}')
    for name in [n for n,g in out.items() if not g['L']]:
        bad.append(f'{name}: no inductance panel'); out[name].update(page=out[name].get('tpage'),xtop=0.,ytop=0.)
    return {n:g for n,g in out.items() if g['L'] or g['T']},bad,pictures


XY = .008            # accuracy taken for a reading, fraction of the axis: the grid lines stand up to about this far from their even places


def attach(rec,fig,drop,limits,rise):
    """Put the curves of one part into its record. drop: percent that the sheet's current rating refers to; limits: the table's saturation current (typical, else rated) or None;
    rise: the K of its heating current. Returns doubts to look at."""
    P,C = rec['params'],rec['curves']
    nominal,tol = P['inductance_uH']['typ'],P['inductance_tolerance_pct']
    doubts,amb = [],[]
    where = f"p. {fig['page']}, panel {fig['title']}, "
    hue = {t:h for h,t in fig['legend'].items()}
    unc = f"±{_sig(XY*fig['ytop'],2):g} µH and ±{_sig(XY*fig['xtop'],2):g} A: vector path, axes running evenly between the frame edges, {XY:.1%} of each axis taken as the accuracy"
    limit = lambda y:XY*fig['ytop']
    for t,L in fig['L'].items():
        top,(iend,lend) = L[0][1],L[-1]
        pts = [[_sig(x),_sig(y)] for x,y in thin(L,fig['xtop'],fig['ytop'],.002)]
        pts = figpanels.fill(pts,L,limit,lambda x,y:[_sig(x),_sig(y)])
        figpanels.refuse_far(pts,L,limit,f"{rec['mpn']} L at {t} C")
        name = 'inductance_vs_current' if t==fig['t0'] else f'inductance_vs_current_{t}C'
        note = f"Curve ends at {iend:.4g} A, {lend:.4g} µH ({1-lend/top:.1%} below its own 0 A value of {top:.4g} µH"+(f", which is {top/nominal-1:+.1%} from nominal)." if t==fig['t0'] else ').')
        note += ''.join(f' {p} % below at {i:.3g} A.' for p,i in ((p,_down(L,p/100)) for p in (10,20,30)) if i)
        C[name] = dict(x='current_A',y='inductance_uH',points=pts,cond=(f'DC bias, {t} °C (legend of the page)' if t else 'DC bias; the figure states no temperature')+'; the sheet does not mark the curve typical',src='ds',
                       loc=where+f'{hue[t]} curve, left axis',method='digitized',uncertainty=unc,note=note)
        if t==fig['t0']:
            if not .72<top/nominal<1.32:
                doubts.append(f'curve starts at {top:.4g} uH, nominal {nominal:g}')
            if not (tol['min']-6)/100<top/nominal-1<(tol['max']+6)/100:
                amb.append(dict(kind='figure',keys=['inductance_uH','inductance_vs_current'],says=f"The curve starts at {top:.4g} µH, {top/nominal-1:+.1%} from the table's {nominal:g} µH, outside its tolerance of {tol['min']:g}/{tol['max']:+g} %.",
                                used='both, as printed: params hold the table, curves the figure. Use the curve relative to its own 0 A value.'))
            i = _down(L,drop/100)
            if limits:
                here = _at(L,limits)
                here = 1-here/top if here is not None else None
                if here is None:
                    C[name]['note'] += f" The table's saturation current ({limits:g} A for {drop} %) is beyond the end of the curve."
                else:
                    C[name]['note'] += f" At the table's saturation current ({limits:g} A for {drop} %) the curve is {here:.1%} down."
                    if abs(here-drop/100)>.06:
                        amb.append(dict(kind='figure',keys=['isat_A','inductance_vs_current'],says=f"At the table's saturation current ({limits:g} A, defined at {drop} % drop) the plotted curve is {here:.1%} below its own 0 A value.",
                                        used='both, as printed: params hold the table, curves the figure. Neither is corrected.'))
                        if abs(here-drop/100)>.2:
                            doubts.append(f'{here:.0%} down at isat {limits:g} ({drop} %)')
            elif i:
                P[f'isat_{drop}pct_figure_A'] = dict(typ=_sig(i,3),src='ds',loc=C[name]['loc'],method='digitized',cond=f"where the plotted curve is {drop} % below its own 0 A value, {t or 'unstated'} °C; the drop of the sheet's current rating, which gives no saturation current of its own",note=f"±{_sig(XY*fig['xtop'],2):g} A reading accuracy")
    for T,suffix,heating in ((fig['T'],'','irms_A'),(fig.get('T2'),fig.get('suffix2'),fig.get('irms2'))):
        if not T:
            continue
        xt,named = fig.get('xttop',fig['xtop']),'temperature_rise_vs_current'+suffix
        lim = lambda y:XY*fig['ttop']
        pts = [[_sig(x),_sig(y,3)] for x,y in thin(T,xt,fig['ttop'],.003)]
        pts[0][1] = 0.
        raw = [(0.,0.)]+T[1:]
        pts = figpanels.fill(pts,raw,lim,lambda x,y:[_sig(x),_sig(y,3)])
        figpanels.refuse_far(pts,raw,lim,f"{rec['mpn']} temperature rise")
        C[named] = dict(x='current_A',y='temperature_rise_K',points=pts,cond=fig.get('board'+suffix,'DC; ambient and test board of the figure not stated'),src='ds',loc=f"p. {fig['tpage']}, temperature rise panel {fig['title']}" if 'tpage' in fig else where+f"{hue['T']} curve, right axis",method='digitized',
            uncertainty=f"±{_sig(XY*fig['ttop'],2):g} °C and ±{_sig(XY*xt,2):g} A: vector path, axes running evenly between the frame edges",note=f'Curve ends at {T[-1][0]:.4g} A, {T[-1][1]:.3g} °C. The 0 A point is definitional.')
        heat = P.get(heating,{}).get('typ')
        if heat:
            at = _at(T,heat)
            if at is not None:
                C[named]['note'] += f" At the table's heating current ({heat:g} A for {rise} °C) the curve shows {at:.3g} °C."
                if abs(at-rise)>.2*rise:
                    amb.append(dict(kind='figure',keys=[heating,named],says=f"At the table's heating current ({heat:g} A, defined at {rise} °C rise) the plotted temperature rise is {at:.3g} °C.",used='both, as printed: params hold the table, curves the figure. Neither is corrected.'))
                    if abs(at-rise)>.6*rise:
                        doubts.append(f'{at:.3g} K at {heating} {heat:g} ({rise} K)')
        else:
            i = next((a+(c-a)*(rise-b)/(d-b) for (a,b),(c,d) in zip(T,T[1:]) if b<=rise<d),None)
            if i:
                P[f'irms_{rise}K_figure_A'] = dict(typ=_sig(i,3),src='ds',loc=C[named]['loc'],method='digitized',cond=f"where the plotted temperature rise is {rise} °C; the rise of the sheet's current rating, which gives no heating current of its own",note=f"±{_sig(XY*xt,2):g} A reading accuracy")
    rated = P.get('rated_current_A',{}).get('typ')
    if rated:
        i = [P[k]['typ'] for k in (f'isat_{drop}pct_figure_A',f'irms_{rise}K_figure_A') if k in P]
        if len(i)==2 and not .75<rated/min(i)<1.15:
            amb.append(dict(kind='figure',keys=['rated_current_A']+[k for k in (f'isat_{drop}pct_figure_A',f'irms_{rise}K_figure_A')],says=f"The table rates the part at {rated:g} A, the lower of the saturation and the heating current; the figure puts them at {i[0]:g} A and {i[1]:g} A.",used='both, as printed: the table value in rated_current_A, the readings under their own names.'))
            if not .5<rated/min(i)<1.6:
                doubts.append(f'rated {rated:g} against {i}')
    if amb:
        rec['ambiguities'] = rec.get('ambiguities',[])+amb
    return doubts


def main(argv):
    text = subprocess.run(['pdftotext','-layout',argv[1],'-'],check=True,capture_output=True).stdout.decode('utf-8','replace').replace('Ø','0').replace('－','-')
    names = set(re.findall(r'\b[A-Z0-9]+(?:NP)?-\w+(?:-\w+)?',text))
    got,bad = read(argv[1],names)
    for n,g in got.items():
        print(n,f"p{g['page']} x {g['xtop']:g} y {g['ytop']:g} T {g.get('ttop')}",{t:(round(l[0][1],3),tuple(round(v,3) for v in l[-1])) for t,l in g['L'].items()},'rise end',g['T'] and tuple(round(v,3) for v in g['T'][-1]))
    print(*bad,sep='\n')


if __name__=='__main__':
    main(sys.argv)
