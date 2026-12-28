# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""L against current, or the temperature rise against current, of a sheet that draws the curves of many values of one series in one panel, or one small panel per value.

A chart is declared as dict(page, labels=[inductances in µH], at=(x, y) a point inside the panel in page points, x=(kind, first, last), y=(kind, first, last)), kind 'lin' or
'log': the values at the edges of the grid's frame, read off the rendered page. `labels` are the inductances the sheet prints at the curves, or in the title of the panel. They
decide which part a curve belongs to: the curves in the order of their starting values are the labels in theirs. The starting value is only a check: a chart whose number of
curves is not that of its labels, or with a curve that starts nearer to another label than to its own, is refused. The horizontal axis is held against the table's currents.
heat=True: the curves are temperature rises; they all start at 0, and the higher inductance is the hotter part at any current.

The grid lines, or the tick marks, calibrate the axes (calibrated); rough=: how far the lines of an unevenly drawn grid lie from their places.

A panel printed as a picture is declared with picture=(number of the image on the page, (x0, y0, x1, y1) the frame, {label: (x, y) the end of its curve, or
(points on the way, where it runs beside another one, ..., its end)}), all in pixels.
"""
import heapq
import math
import subprocess
import tempfile
from pathlib import Path

import figpanels
import figvec
from bourns_figures import _at, _down, _sig, thin
from sheetfigs import _grids,_hue

XY = .006           # accuracy taken for a reading, fraction of the axis length


def _value(axis,t):
    kind,a,b = axis
    return a*(b/a)**t if kind=='log' else a+(b-a)*t


def _capsule(l,w):
    """The middle line of a piece of a curve that is drawn as the closed outline of a short thick line with round ends, or None."""
    if len(l)<20 or l[0]!=l[-1]:
        return None
    a = max(l,key=lambda p:math.dist(l[0],p))
    b = max(l,key=lambda p:math.dist(a,p))
    (ax,ay),(bx,by) = sorted((a,b))
    n = math.hypot(bx-ax,by-ay)
    if not n:
        return None
    ux,uy = (bx-ax)/n,(by-ay)/n
    off = [(x-ax)*uy-(y-ay)*ux for x,y in l]
    thick,mid = max(off)-min(off),(max(off)+min(off))/2
    if thick>1.5*w:
        return None
    ax,ay,bx,by = ax+mid*uy,ay-mid*ux,bx+mid*uy,by-mid*ux
    cut = min(thick/2,n/2)
    return [(ax+cut*ux,ay+cut*uy),(bx-cut*ux,by-cut*uy)]


def calibrated(axis,lines,lo,hi,where='',rough=.004):
    """(position of the first value, of the last) of a declared axis by the grid lines at the positions `lines`; lo, hi: the edges of the frame, which need not be grid lines.
    A frame that misses the declared ends by more than 2 % of the axis, and lines that do not fit the scale, are refused.
    rough: how far a grid line may lie from its place, fraction of the axis."""
    kind,a,b = axis
    spots = sorted((p-lo)/(hi-lo) for p in lines)
    spots = [s for n,s in enumerate(spots) if -.03<s<1.03 and (not n or s-spots[n-1]>.002)]
    if kind=='log':
        d = math.log10(b/a)
        marks = [(math.log10(m)+k-math.log10(a))/d for k in range(math.floor(math.log10(a))-1,math.ceil(math.log10(b))+1) for m in range(1,10)]
    else:
        steps = sorted(q-p for p,q in zip(spots,spots[1:]))
        n = round(1/steps[len(steps)//2]) if steps else 1
        marks = [i/n for i in range(-1,n+2)]
    marks = [m for m in marks if -.05<m<1.05]
    near = lambda u:min(marks,key=lambda m:abs(m-u))
    if len(spots)<4:
        raise ValueError(f'{where}{len(spots)} grid lines on the axis from {a:g} to {b:g}')
    grid = [i/500 for i in range(-10,11)]
    miss = lambda s,e:sum(min(abs(near(u)-u),2.5*rough) for x in spots for u in (s+x*(e-s),))
    s,e = min(((s,1+e) for s in grid for e in grid),key=lambda q:(round(miss(*q),6),abs(q[0])+abs(q[1]-1)))
    for _ in range(3):
        pairs = [(x,m) for x in spots for u in (s+x*(e-s),) for m in (near(u),) if abs(m-u)<rough]
        if len(pairs)<max(4,.8*len(spots)):
            raise ValueError(f'{where}the grid lines do not fit an axis from {a:g} to {b:g}')
        tens = [(x,m) for x,m in pairs if kind=='log' and abs((q:=math.log10(a)+m*d)-round(q))<1e-6]
        c,k = figpanels._scale(tens if len(tens)>2 else pairs)           # the lines of the decades are drawn with more care than those between them
        s,e = c,c+k
    off = max(abs(c+k*x-m) for x,m in pairs)
    if off>rough or max(abs(s),abs(e-1))>.02:
        raise ValueError(f'{where}the grid lines put the frame at {_value(axis,s):.4g} to {_value(axis,e):.4g}, declared {a:g} to {b:g}')
    return lo-s/(e-s)*(hi-lo),lo+(1-s)/(e-s)*(hi-lo)


def curves(pdf,chart,hue=None):
    """[[(current, inductance), ...]] of one declared chart, each from the left edge of the frame on. hue: only the strokes of this colour, as the dashes of one curve."""
    if 'picture' in chart:
        return pictured(pdf,chart)
    page = chart['page']
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode('utf-8','replace')
    paths = [(c,float(w or 0),l) for _,c,w,ls in figvec._paths(svg,rules=True,steps=16) for l in ls]
    ax,ay = chart['at']
    boxes = [(min(p[0] for p in l),min(p[1] for p in l),max(p[0] for p in l),max(p[1] for p in l)) for _,_,l in paths if figpanels._boxed(l)]
    frames = [f for f in _grids([l for _,_,l in paths])+[b for b in boxes if 40<b[2]-b[0]<450 and 20<b[3]-b[1]<450]+[tuple(p['frame']) for p in figpanels.panels(pdf,page)] if f[0]<ax<f[2] and f[1]<ay<f[3]]
    if not frames:
        raise ValueError(f'p. {page}: no frame at {ax}, {ay}')
    x0,y0,x1,y1 = f = max(frames,key=lambda f:(f[2]-f[0])*(f[3]-f[1]))
    own = [tuple(g(p[i] for p in l) for g in (min,max) for i in (0,1)) for _,_,l in paths]         # xmin, ymin, xmax, ymax
    own = [b for b in own if x0-3<b[0] and b[2]<x1+3 and y0-3<b[1] and b[3]<y1+3]
    W,H = x1-x0,y1-y0
    grid = lambda i,span:[(b[i]+b[i+2])/2 for b in own if b[i+2]-b[i]<1.5 and b[3-i]-b[1-i]>.5*span]+[v for b in own for v in (b[i],b[i+2]) if b[2]-b[0]>.9*W and b[3]-b[1]>.9*H]
    def ticks(i,edge):          # an axis without grid lines: the tick marks at its edge
        return [(b[i]+b[i+2])/2 for b in own if b[i+2]-b[i]<1. and 1<b[3-i]-b[1-i]<.1*(H if i==0 else W) and b[1-i]-1<edge<b[3-i]+1]
    vs,hs = grid(0,H),grid(1,W)
    vs,hs = vs if len(vs)>3 else vs+ticks(0,y1),hs if len(hs)>3 else hs+ticks(1,x0)
    x0,x1 = calibrated(chart['x'],vs,x0,x1,f'p. {page}: ',chart.get('rough',.004))
    y1,y0 = calibrated(chart['y'],hs,y1,y0,f'p. {page}: ',chart.get('rough',.004))
    W,H = x1-x0,y1-y0
    if hue:
        inside = lambda l:all(x0-3<x<x1+3 and y0-3+chart.get('legend',0.)*H<y<y1+3 for x,y in l)
        dashes = sorted(p for c,_,l in paths if _hue(c)==hue and inside(l) for p in l)
        if not dashes or dashes[0][0]-x0>.02*W:
            raise ValueError(f'p. {page}: no {hue} curve from the left edge')
        out = []
        for x,y in dashes:
            q = (_value(chart['x'],min(1.,max(0.,(x-x0)/W))),_value(chart['y'],(y1-y)/H))
            if not out or q[0]-out[-1][0]>.001*(chart['x'][2]-chart['x'][1]):         # dashes overlap by a hair
                out.append(q)
        return [[(0.,out[0][1])]+[p for p in out if p[0]>0]]
    if 'hot' in chart:
        paths = [p for p in paths if _hue(p[0])!=chart['hot'][0]]
    bent = [(c,w,l) for c,w,l in paths if len(l)>4 and not figpanels._boxed(l) and not _capsule(l,w) and (max(p[0] for p in l)-min(p[0] for p in l)>.02*W or abs(l[0][1]-l[-1][1])>(.0 if chart.get('heat') else .02)*H) and all(x0-3<p[0]<x1+3 and y0-3<p[1]<y1+3 for p in l)]
    bent = bent or [(c,w,m) for c,w,l in paths if (m:=_capsule(l,w)) and all(x0-3<p[0]<x1+3 and y0-3<p[1]<y1+3 for p in m)]
    if not bent:
        raise ValueError(f'p. {page}: no curves')
    wide = max(w for _,w,_ in bent)
    hues = {c for c,w,l in bent if w>.6*wide}
    # straight strokes as wide as the curves are pieces of them, unless they run along or across the whole frame
    bent += [(c,w,l) for c,w,l in paths if c in hues and w>.9*wide and len(l)<5 and .02*W<abs(l[-1][0]-l[0][0])<.97*W and all(x0-3<p[0]<x1+3 and y0-3<p[1]<y1+3 for p in l)]
    # a curve may be cut into many short pieces: those that begin where an accepted one ends
    rest = [(c,w,l) for c,w,l in paths if c in hues and w>.9*wide and all(x0-3<p[0]<x1+3 and y0-3<p[1]<y1+3 for p in l) and not any(l is m for _,_,m in bent) and not figpanels._boxed(l)]
    grown = True
    while grown:
        grown = [s for s in rest if any(s[0]==c and abs(s[1]-w)<.01*w and min(math.dist(p,q) for p in (s[2][0],s[2][-1]) for q in (l[0],l[-1]))<.05 for c,w,l in bent if w>.6*wide)]
        bent += grown
        rest = [s for s in rest if not any(s is g for g in grown)]
    groups = {}
    for c,w,l in bent:
        if w>.6*wide:
            groups.setdefault(c,[]).append(sorted(l) if l[0][0]>l[-1][0] else l)
    out = []
    for ls in groups.values():
        for l in figpanels.joined(ls,near=1.2):
            if l[0][0]-x0>.02*W:
                continue
            pts = []
            for x,y in l:
                q = (_value(chart['x'],min(1.,max(0.,(x-x0)/W))),_value(chart['y'],(y1-y)/H))
                if not pts or q[0]>pts[-1][0]:
                    pts.append(q)
            out.append([(0.,pts[0][1])]+[p for p in pts if p[0]>0])
    if chart.get('heat') and any(c[0][1]>.02*chart['y'][2] for c in out):
        raise ValueError(f"p. {page}: a temperature rise curve starts at {max(c[0][1] for c in out):.3g} °C")
    return out


def _cheapest(deep,start,end,box,down):
    """[(row, column)] from start to end, along the strokes where it can."""
    queue,seen = [(0.,start,None)],{}
    while queue:
        cost,p,came = heapq.heappop(queue)
        if p in seen:
            continue
        seen[p] = came
        if p==end:
            break
        for dy,dx in ((0,1),(down,1),(down,0),(-down,1)):
            q = (p[0]+dy,p[1]+dx)
            if q not in seen and box[0]<=q[1]<=box[2] and box[1]<=q[0]<=box[3]:
                heapq.heappush(queue,(cost+math.hypot(dy,dx)*(.05/deep[q] if deep[q] else 1.+3*abs(dy))+(9. if dy==-down else 0.),q,p))        # hardly ever back: not over to another curve and up again
    if end not in seen:
        raise ValueError(f'no way to the declared point {end[1]}, {end[0]}')
    path,p = [],end
    while p:
        path.append(p); p = seen[p]
    return path[::-1]


def pictured(pdf,chart):
    """As curves(), of a panel printed as a picture: grid lines are one pixel wide and the curves two or more, so an opening leaves the curves alone. A curve is the path of
    least cost along the strokes from the left edge to its declared end, which carries it over the gaps of a dashed line and through the crossings."""
    import numpy as np
    from PIL import Image
    from scipy import ndimage
    number,(x0,y0,x1,y1),ends = chart['picture']
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['pdfimages','-png','-f',str(chart['page']),'-l',str(chart['page']),str(pdf),d+'/i'],check=True)
        dark = np.asarray(Image.open(sorted(Path(d).glob('i-*.png'))[number]).convert('L'))<140
    deep = ndimage.distance_transform_edt(np.pad(ndimage.binary_opening(dark,np.ones((2,2))),1))[1:-1,1:-1]
    W,H = x1-x0,y1-y0
    down = -1 if chart.get('heat') else 1           # rows grow downward: an inductance falls, a temperature rises
    out = []
    for label,way in ends.items():
        way = way if isinstance(way[0],tuple) else (way,)
        if chart.get('heat'):
            starts = [(y1,x0)]
        else:
            row = y1-math.log(label/chart['y'][1])/math.log(chart['y'][2]/chart['y'][1])*H
            starts = [(y,x0+2) for y in range(y0,y1) if deep[y,x0+2] and abs(y-row)<.06*H]
            if not starts:
                raise ValueError(f"p. {chart['page']}: no stroke at {label:g} µH on the left edge")
            starts = [max(starts,key=lambda p:(deep[p],-abs(p[0]-row)))]
        path = starts[:1]
        for ex,ey in way:
            path += _cheapest(deep,path[-1],(ey,ex),(x0,y0-1,ex,y1+1),down)[1:]
        bare = sum(not deep[p] for p in path)/len(path)
        if bare>.35:
            raise ValueError(f"p. {chart['page']}: {bare:.0%} of the curve at {label:g} µH is not on a stroke")
        cols = {}
        for y,x in path:
            if deep[y,x] or (y,x) in (path[0],path[-1]):            # a gap of a dashed line is a straight line from dash to dash
                cols.setdefault(x,[]).append(y)
        pts = [(_value(chart['x'],(x-x0)/W),_value(chart['y'],(y1-sum(ys)/len(ys))/H)) for x,ys in sorted(cols.items())]
        out.append([(0.,pts[0][1])]+[p for p in pts if p[0]>0])
    return out


def assign(found,labels,parts,heat=False):
    """{name: curve}, and what stays without a part. The curves in the order of their starting values are the labels [µH] in theirs (heat: the higher the inductance, the lower the
    current for one temperature rise); the part is the one of {name: inductance} that has the value of the label."""
    if len(found)!=len(labels):
        return {},[f'{len(found)} curves, {len(labels)} labels']
    out,bad = {},[]
    if heat:
        common = .9*min(c[-1][1] for c in found)
        found = sorted(found,key=lambda c:-next(x for x,y in c if y>=common))
    else:
        found = sorted(found,key=lambda c:c[0][1])
        for c,label in zip(found,sorted(labels)):
            if min(labels,key=lambda v:abs(math.log(v/c[0][1])))!=label:
                return {},[f'the curve labelled {label:g} µH starts at {c[0][1]:.4g} µH, nearer to another label']
    for c,label in zip(found,sorted(labels)):
        names = [n for n,L in parts.items() if abs(L-label)<1e-6*label]
        if len(names)!=1:
            bad.append(f'{len(names)} parts of {label:g} µH')
        else:
            out[names[0]] = c
    return out,bad


def _accuracy(chart):
    """Fractions of the two axis lengths taken as the reading accuracy, and the words for it."""
    if 'picture' in chart:
        x0,y0,x1,y1 = chart['picture'][1]
        return 1/(x1-x0),1/(y1-y0),'picture, one pixel taken as the accuracy'
    xy = max(XY,chart.get('rough',0.))
    return xy,xy,f'vector path, {xy:.1%} of the length of each axis taken as the accuracy'


def attach(rec,curve,chart,drop,limit,which,hot=False):
    """Put one curve into the record. hot: the curve at the temperature chart['hot'] names, under its own key. drop: percent; limit: the table's saturation current for it, or None; which: 'typical', 'maximum' or 'minimum' column. Returns doubts to look at."""
    if chart.get('heat'):
        return _heat(rec,curve,chart,limit,drop)
    kind,a,b = chart['y']
    ux,uy,how = _accuracy(chart)
    flat = kind!='log'
    rel = abs(math.log(b/a))*uy if not flat else None
    ylim = (lambda y:uy*(b-a)) if flat else (lambda y:rel*y)
    top,(iend,lend) = curve[0][1],curve[-1]
    nominal,tol = rec['params']['inductance_uH']['typ'],rec['params']['inductance_tolerance_pct']
    xtop = curve[-1][0]
    digits = max(4,math.ceil(math.log10(top/ylim(top)))+1)          # a scale that does not start at 0 is read finer than four digits
    pts = [[_sig(x),_sig(y,digits)] for x,y in thin(curve,xtop,top,.002)]
    pts = figpanels.fill(pts,curve,ylim,lambda x,y:[_sig(x),_sig(y,digits)])
    figpanels.refuse_far(pts,curve,ylim,f"{rec['mpn']} L")
    sx = f"±{_sig(ux*(chart['x'][2]-chart['x'][1]),2):g} A" if chart['x'][0]!='log' else f"±{ux*math.log(chart['x'][2]/chart['x'][1]):.1%} of the current"
    sy = f'±{_sig(uy*(b-a),2):g} µH' if flat else f'±{rel:.1%} of the inductance'
    note = f'Curve ends at {iend:.4g} A, {lend:.4g} µH ({1-lend/top:.1%} below its own low-current value of {top:.4g} µH, which is {top/nominal-1:+.1%} from nominal).'
    if chart['x'][0]=='log':
        note += f" The figure's current axis is logarithmic and starts at {chart['x'][1]:g} A; the 0 A point repeats the value there."
    note += ''.join(f' {p} % below at {i:.3g} A.' for p,i in ((p,_down(curve,p/100)) for p in (10,20,30)) if i)
    doubts,amb = [],[]
    if not (tol['min']-6)/100<top/nominal-1<(tol['max']+6)/100:
        amb.append(dict(kind='figure',keys=['inductance_uH','inductance_vs_current'],says=f"The curve starts at {top:.4g} µH, {top/nominal-1:+.1%} from the table's {nominal:g} µH, outside its tolerance of {tol['min']:g}/{tol['max']:+g} %.",
                        used='both, as printed: params hold the table, curves the figure. Use the curve relative to its own low-current value.'))
    if limit and drop:
        at = _at(curve,limit)
        if at is None:
            note += f" The table's saturation current ({limit:g} A for {drop} %) is beyond the end of the curve."
        else:
            here = 1-at/top
            note += f" At the table's saturation current ({limit:g} A for {drop} %, {which} column) the curve is {here:.1%} down."
            if 'differs' in chart:
                note += ' '+chart['differs']
            elif abs(here-drop/100)>.06:
                amb.append(dict(kind='figure',keys=['isat_A','inductance_vs_current'],says=f"At the table's saturation current ({limit:g} A, defined at {drop} % drop) the plotted curve is {here:.1%} below its own low-current value.",
                                used='both, as printed: params hold the table, curves the figure. Neither is corrected.'))
            if here>drop/100+.12:
                doubts.append(f'{here:.0%} down at isat {limit:g} ({drop} %)')
    key,cond = ('inductance_vs_current',chart['cond']) if not hot else (f"inductance_vs_current_{chart['hot'][1]}C",f"{chart['hot'][1]} °C (legend of the panel); the sheet does not mark the curves typical")
    if hot:
        note,amb = note.replace(f', which is {top/nominal-1:+.1%} from nominal',''),[]
    rec['curves'][key] = dict(x='current_A',y='inductance_uH',points=pts,cond='DC bias; '+cond,src='ds',
        loc=f"p. {chart['page']}, {chart['title']}, {_which(chart,nominal)}{', '+chart['hot'][0]+' dashes' if hot else ''}",method='digitized',uncertainty=f"{sy} and {sx}: {how}",note=note)
    if amb:
        rec['ambiguities'] = rec.get('ambiguities',[])+amb
    return doubts


def _which(chart,nominal):
    return f"{chart['called']}: {nominal:g} µH" if 'called' in chart else (f'the curve labelled {nominal:g} µH' if len(chart['labels'])>1 or 'picture' in chart else 'the panel under the name of the part')


def _heat(rec,curve,chart,limit,rise):
    """The temperature rise of one curve; limit: the table's heating current for `rise` °C, or None."""
    top,xtop = chart['y'][2],curve[-1][0]
    ux,uy,how = _accuracy(chart)
    raw = [(0.,0.)]+[(x,max(y,0.)) for x,y in curve if x>0]
    lim = lambda y:uy*top
    pts = [[_sig(x),_sig(y,3)] for x,y in thin(raw,xtop,top,.003)]
    pts = figpanels.fill(pts,raw,lim,lambda x,y:[_sig(x),_sig(y,3)])
    figpanels.refuse_far(pts,raw,lim,f"{rec['mpn']} temperature rise")
    note = f'Curve ends at {curve[-1][0]:.4g} A, {curve[-1][1]:.3g} °C. The 0 A point is definitional.'
    amb,doubts = [],[]
    at = _at(raw,limit) if limit and rise else None
    if at is not None:
        note += f" At the table's heating current ({limit:g} A for {rise} °C) the curve shows {at:.3g} °C."
        if abs(at-rise)>.2*rise:
            amb.append(dict(kind='figure',keys=['irms_A','temperature_rise_vs_current'],says=f"At the table's heating current ({limit:g} A, defined at {rise} °C rise) the plotted temperature rise is {at:.3g} °C.",
                            used='both, as printed: params hold the table, curves the figure. Neither is corrected.'))
        if abs(at-rise)>.6*rise:
            doubts.append(f'{at:.3g} K at irms {limit:g} ({rise} K)')
    rec['curves']['temperature_rise_vs_current'] = dict(x='current_A',y='temperature_rise_K',points=pts,cond=chart['cond'],src='ds',loc=f"p. {chart['page']}, {chart['title']}, {_which(chart,rec['params']['inductance_uH']['typ'])}",
        method='digitized',uncertainty=f"±{_sig(uy*top,2):g} °C and ±{_sig(ux*chart['x'][2],2):g} A: {how}",note=note)
    if amb:
        rec['ambiguities'] = rec.get('ambiguities',[])+amb
    return doubts
