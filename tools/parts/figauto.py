# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One figure of a data sheet, found by its caption and read by whichever way of figvec.py yields the expected number of curves.

read(pdf, page, caption, n) looks for the plot frame nearest to the caption (a regular expression), calibrates both
axes from the printed labels, powers printed as 10 and a raised digit included, and returns the figure with its n
curves. It raises ValueError instead of returning another number of curves: the caller knows from the rendered page
how many there are. Pieces of a curve are welded where one ends exactly where the next begins.
"""
import math
import re

import figcurves
import figvec

WAYS = (dict(),dict(dashes=True),dict(rules=True),dict(ribbons=True),dict(rules=True,ribbons=True))
RAISED = re.compile(r'[-–−]?\d{1,2}')


def labels(words):
    """[(x, y, value, left, right, power)] of the numbers printed on a page, a base 10 with a raised exponent as its power."""
    out,used = [],set()
    val = lambda t:float(t.replace('–','-').replace('−','-'))
    for k,(x,y,t,l,r) in enumerate(words):
        if t!='10' and not re.fullmatch(r'1?0[-–−]',t):
            continue
        best = None
        for j,(x2,y2,t2,l2,r2) in enumerate(words):
            if j!=k and -1.5<l2-r<5 and .7<y-y2<6:
                m = RAISED.fullmatch(t2)
                sign = '-' if t!='10' else ''
                if m:
                    best = (j,float(val(sign+t2)),r2)
                elif t2 in ('-','–','−'):
                    for i,(x3,y3,t3,l3,r3) in enumerate(words):
                        if re.fullmatch(r'\d{1,2}',t3) and -1<l3-r2<3 and abs(y3-y2)<1.5:
                            best = (j,-float(t3),r3)
                            used.add(i)
        if best:
            used |= {k,best[0]}
            out.append((x,y,10.**best[1],l,best[2],True))
    for k,(x,y,t,l,r) in enumerate(words):
        t = t.rstrip('%').replace(',','')
        if k not in used and re.fullmatch(r'[-–−]?\d+(?:\.\d+)?(?:E[-+–−]?\d+)?|[-–−]?\.\d+',t):
            out.append((x,y,val(t),l,r,False))
        elif k not in used and re.fullmatch(r'\d+(?:\.\d+)?[munpµμ]',t):           # 100m, 10µ: amperes with a prefix
            out.append((x,y,val(t[:-1])*{'m':1e-3,'n':1e-9,'p':1e-12}.get(t[-1],1e-6),l,r,False))
    return out


def weld(traces,near=.0025,fx=None,fy=None):
    """Polylines joined where the end of one is the start of another."""
    p = [list(t) for t in traces if len(t)>1]
    p = [q if q[0][0]<=q[-1][0] else q[::-1] for q in p]
    same = lambda a,b:abs(fx(a[0])-fx(b[0]))<near and abs(fy(a[1])-fy(b[1]))<near
    slope = lambda a,b:math.atan2(fy(b[1])-fy(a[1]),fx(b[0])-fx(a[0]))
    done = False
    while not done:
        done = True
        for i,a in enumerate(p):
            c = [j for j,b in enumerate(p) if j!=i and same(a[-1],b[0]) and fx(b[-1][0])>=fx(a[-1][0])-near]
            if c:
                j = min(c,key=lambda j:abs(slope(a[-2],a[-1])-slope(p[j][0],p[j][1])))
                p[i] = a+p[j][1:]
                del p[j]
                done = False
                break
    return p


def link(g,traces,span,off=.016):
    """Curves of a plot whose pieces end where curves run together: the two ends that continue each other best are joined
    first, by the distance from one end's tangent to the other and the turn between them. Yields the curves after each join."""
    fx,fy = figcurves.unit(g)
    p = [[(fx(x),fy(y),x,y) for x,y in sorted(t['points'])] for t in traces if len(t['points'])>1]
    p = {i:c for i,c in enumerate(p) if math.hypot(c[-1][0]-c[0][0],c[-1][1]-c[0][1])>.02}
    def tangent(c,end):
        a,k = (c[-1],reversed(c)) if end else (c[0],iter(c))
        b = next((q for q in k if math.hypot(q[0]-a[0],q[1]-a[1])>.03),c[0] if end else c[-1])
        ux,uy = (a[0]-b[0],a[1]-b[1]) if end else (b[0]-a[0],b[1]-a[1])
        n = math.hypot(ux,uy) or 1
        return ux/n,uy/n
    head,tail = {i:tangent(c,False) for i,c in p.items()},{i:tangent(c,True) for i,c in p.items()}
    def cost(i,j):
        (xa,ya),(xb,yb),(ux,uy),(vx,vy) = p[i][-1][:2],p[j][0][:2],tail[i],head[j]
        dx,dy = xb-xa,yb-ya
        along,beside = dx*ux+dy*uy,abs(dy*ux-dx*uy)
        turn = abs(ux*vy-uy*vx) if ux*vx+uy*vy>0 else 9
        return beside+.05*turn+.1*abs(along) if -.05<along<.12 and beside<off and turn<20*off else None
    joins = {(i,j):k for i in p for j in p if i!=j and (k:=cost(i,j)) is not None}
    while True:
        out = [_tidy([q[2:] for q in c]) for c in p.values()]
        yield [c for c in out if len(c)>1 and max(fx(c[-1][0])-fx(c[0][0]),abs(fy(c[-1][1])-fy(c[0][1])))>=span]
        if not joins:
            return
        i,j = min(joins,key=joins.get)
        p[i] = ([q for q in p[i] if q[0]<p[j][0][0]] or p[i][:1])+p.pop(j)
        tail[i],head[i] = tangent(p[i],True),tangent(p[i],False)
        joins = {k:v for k,v in joins.items() if not {i,j}&set(k)}
        joins |= {(a,b):k for m in p if m!=i for a,b in ((i,m),(m,i)) if (k:=cost(a,b)) is not None}


def _tidy(p):
    out = [p[0]]
    for q in p[1:]:
        if q[0]>out[-1][0]+1e-9*max(1,abs(q[0])):
            out.append(q)
    return out


def _read(pdf,page,at,ends,way,span,widths,cut=None,frame=None):
    """Every reading of the figure one way of figvec offers: (figure, curves)."""
    key = {(page,*at):ends}
    def figs(**k):
        for g in figvec.figures(str(pdf),page,tol=.006,crossing=True,ends=key,**way,**k):
            if g['frame'][0]<at[0]<g['frame'][2] and g['frame'][1]<at[1]<g['frame'][3] and 'limits' in g:
                if not frame or max(abs(a-b) for a,b in zip(g['frame'],frame))<4:
                    yield g
    for g in figs():
        if cut:             # the curves below this ordinate only: above it they run into each other
            g = {**g,'traces':[{**t,'points':q} for t in g['traces'] if len(q:=[v for v in t['points'] if v[1]<=cut])>1]}
        yield g,figcurves.curves(g,span)
        if way.get('ribbons'):
            for reach in (.04,.08):
                yield g,figcurves.chains(g,gap=reach,lap=.03,span=span)
            fx,fy = figcurves.unit(g)       # without the level shafts of arrows, which else join the curve they point at
            size = lambda t,k,f:max(f(q[k]) for q in t['points'])-min(f(q[k]) for q in t['points'])
            rest = [t for t in g['traces'] if size(t,1,fy)>.015 or size(t,0,fx)<.12]
            if len(rest)<len(g['traces']):
                for reach,off in ((.02,.004),(.04,.006),(.04,.012),(.08,.008)):
                    yield g,figcurves.chains({**g,'traces':rest},gap=reach,lap=.03,span=span,off=off)
            if len(rest)<400:
                for off in (.008,.016,.03):
                    for c in link(g,rest,span,off):
                        yield g,c
    for w in () if way.get('ribbons') else widths:
        for g in figs(strokes=w):
            fx,fy = figcurves.unit(g)
            keep = []
            for t in g['traces']:
                q = [(x,y) for x,y in t['points'] if (g['x']!='log' or x>0) and (g['y']!='log' or y>0)]
                edge = [min(abs(fx(x)),abs(fx(x)-1),abs(fy(y)),abs(fy(y)-1))<.003 for x,y in q]
                if len(q)>1 and not all(edge) and not (len(q)<=8 and q[0]==q[-1]):
                    keep.append(q)
            if len(keep)>1500:
                continue
            joined = [_tidy(q) for q in weld(keep,fx=fx,fy=fy)] if len(keep)<250 else []
            yield g,[q for q in joined if len(q)>1 and max(fx(q[-1][0])-fx(q[0][0]),abs(fy(q[-1][1])-fy(q[0][1])))>=span]
            for reach in (.04,.08):
                yield g,figcurves.chains({**g,'traces':[dict(points=q) for q in keep]},gap=reach,lap=.03,span=span)


def frames(pdf,page):
    """Plot frames of a page: (frame, way that found it, grid), each frame once."""
    out = []
    for way in WAYS:
        for g in figvec.figures(str(pdf),page,tol=.006,crossing=True,**{k:v for k,v in way.items() if k!='ribbons'}):
            x0,y0,x1,y1 = g['frame']
            if not any(max(abs(a-b) for a,b in zip(g['frame'],h))<3 for h,_ in out):
                out.append((g['frame'],way))
    return out


def axis(lab,lo,hi):
    """('linear'|'log', value at lo, value at hi) fitted to labels [(position, value, power)], or None."""
    got = figvec._axis([(p,v) for p,v,_ in lab],[p for p,_,_ in lab],lo,hi)
    if not got or got[2]>.012:
        # labels off their lines, or too few lines: a fit through the labels alone
        best = None
        pts = sorted({v:p for p,v,_ in lab}.items())
        for kind,fn,inv in (('linear',lambda v:v,lambda u:u),('log',math.log10,lambda u:10**u)):
            q = [(p,fn(v)) for v,p in pts if kind=='linear' or v>0]
            if len(q)<3:
                continue
            m,u = sum(a for a,_ in q)/len(q),sum(b for _,b in q)/len(q)
            k = sum((a-m)*(b-u) for a,b in q)/(sum((a-m)**2 for a,_ in q) or 1)
            if not k:
                continue
            res = max(abs(u+k*(a-m)-b) for a,b in q)/abs(k*(hi-lo))
            if best is None or res<best[0]:
                best = (res,kind,inv(u+k*(lo-m)),inv(u+k*(hi-m)))
        return None if not best or best[0]>.015 else best[1:]
    return got[1],got[0](lo),got[0](hi)


def nice(kind,v,span):
    """A fitted axis end as the round number it is, if it lies within 1 % of the axis of one."""
    if kind=='log':
        u = math.log10(v)
        for digits,near in (((1,),.02),((2,5),.008),((3,4,6,7,8,9),.004)):
            for m in digits:
                e = round(u-math.log10(m))
                if abs(u-e-math.log10(m))<near*span:
                    return float(f'{m}e{e}')
        return v
    step = 10**math.floor(math.log10(abs(span)))
    for part,near in ((1,.012),(2,.012),(4,.008),(5,.008),(10,.005),(20,.003)):
        s = step/part
        if abs(v/s-round(v/s))*s<near*abs(span):
            return round(v/s,0)*s
    return v


def locate(pdf,page,caption,given=False):
    """(frame, axis ends) of the plot nearest to the caption. caption: a regular expression matched against the words of a
    line (given: the axis ends are known, the labels need not read; ^^ before it: the caption stands above its plot), or (x, y), a point inside the frame in page points."""
    words = figvec._words(str(pdf),page)
    fr = frames(pdf,page)
    top = not isinstance(caption,tuple) and caption.startswith('^^')          # the caption stands above the plot
    if isinstance(caption,tuple):
        hit = [f for f,_ in fr if f[0]<caption[0]<f[2] and f[1]<caption[1]<f[3]]
        if not hit:
            raise ValueError(f'p. {page} {caption}: no frame there, frames {[tuple(round(v) for v in f) for f,_ in fr]}')
        frame = min(hit,key=lambda f:(f[2]-f[0])*(f[3]-f[1]))
    else:
        lines = {}
        for w in words:
            lines.setdefault(round(w[1]/3),[]).append(w)
        spots = []
        for _,row in sorted(lines.items()):
            row = sorted(row,key=lambda w:w[3])
            text,at = '',[]
            for w in row:
                at += [w]*(len(w[2])+1)
                text += w[2]+' '
            for m in re.finditer(caption.removeprefix('^^'),text):
                spots.append((at[m.start()][3],at[m.end()-1][4],at[m.start()][1]))
        if len(spots)!=1:
            raise ValueError(f'p. {page} caption {caption!r} found {len(spots)} times')
        a,b,y = spots[0]
        usable = [f for f,_ in fr if min(b,f[2]+30)-max(a,f[0]-50)>.3*min(b-a,f[2]-f[0])]
        usable = [f for f in usable if (f[1]>y-3 if top else f[3]<y+3)]
        if not usable:
            raise ValueError(f'p. {page} {caption!r}: no frame with readable axes near it; frames {[tuple(round(v) for v in f) for f,_ in fr]}')
        near = lambda f:abs(f[1]-y) if top else abs(y-f[3])
        frame = min([f for f in usable if fits(words,f)] or usable,key=near)
        first = min([f for f in usable if f[2]-f[0]>80 and f[3]-f[1]>80] or [frame],key=near)         # never the axes of a plot further off
        if near(first)<near(frame)-3:
            frame = first
        if near(frame)>150 or not given and not fits(words,frame):
            raise ValueError(f'p. {page} {caption!r}: axes of the nearest frame {[round(v) for v in frame]} do not read')
    return frame,*beside(words,frame)


def fits(words,frame):
    x0,y0,x1,y1 = frame
    below,left = beside(words,frame)
    return axis(below,x0,x1) and axis(left,y1,y0)


def beside(words,frame):
    """Labels under and left of a frame: [(position, value, power)] each."""
    x0,y0,x1,y1 = frame
    lab = labels(words)
    below = [(x,v,p) for x,y,v,l,r,p in lab if x0-8<x<x1+10 and y1+1.5<y<y1+18]
    if below:
        row = min(y for x,y,v,l,r,p in lab if x0-8<x<x1+10 and y1+1.5<y<y1+18)
        below = [(x,v,p) for x,y,v,l,r,p in lab if x0-8<x<x1+10 and row-2<y<row+4.5]
    left = [(y,v,p,r) for x,y,v,l,r,p in lab if y0-7<y<y1+5 and x0-32<l and r<x0+2]
    if left:
        edge = max(r for *_,r in left)
        left = [(y,v,p) for y,v,p,r in left if r>edge-14]
    return below,left


def read(pdf,page,caption,n,ends=None,span=.25,cut=None,even=.45,held=False):
    """(figure, curves): the plot at `caption` with its n curves, each [(x, y)] with x ascending. ends as in figvec.figures.
    even: the shortest curve is at least this part of the longest. held: only readings in the frame that stands at the caption, not
    in a larger one around it such as the cell of a table."""
    frame,below,left = locate(pdf,page,caption,bool(ends))
    x0,y0,x1,y1 = frame
    at = ((x0+x1)/2,(y0+y1)/2)
    if not ends:
        ax,ay = axis(below,x0,x1),axis(left,y1,y0)
        ends = []
        for kind,a,b in (ax,ay):
            s = math.log10(b/a) if kind=='log' else b-a
            ends.append((kind+'!',nice(kind,a,abs(s)),nice(kind,b,abs(s))))
        ends = tuple(ends)
    svg = figvec._tool('pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-')
    widths = [w-.01 for w in sorted({round(w,2) for _,_,w,_ in figvec._paths(svg)},reverse=True) if w>.2][:7]
    best,seen = None,set()
    usual = figvec.RIBBON
    for wide in (usual,2.8):            # a fat curve drawn as a filled outline: only when nothing else reads the plot
        if best:
            break
        figvec.RIBBON = wide
        try:
            for way in WAYS if wide==usual else [w for w in WAYS if w.get('ribbons')]:
                for g,c in _read(pdf,page,at,ends,way,span,widths,cut,frame if held else None):
                    seen.add(len(c))
                    c = [_tidy(q) for q in c]
                    fx,fy = figcurves.unit(g)
                    if len(c)>n:            # without the level shafts of arrows from labels to curves
                        c = [q for q in c if max(fy(y) for _,y in q)-min(fy(y) for _,y in q)>.012 or fx(q[-1][0])-fx(q[0][0])>.6]
                    if len(c)!=n:
                        continue
                    each = [fx(q[-1][0])-fx(q[0][0])+abs(fy(q[-1][1])-fy(q[0][1])) for q in c]
                    if min(each)<even*max(each):         # pieces of curves, the right number by chance
                        continue
                    size = sum(each)
                    if best is None or size>best[0]*1.01:
                        best = (size,g,c)
        finally:
            figvec.RIBBON = usual
    if not best:
        raise ValueError(f'p. {page} {caption}: {n} curves expected, the ways of reading give {sorted(seen)}; axes {ends}')
    return best[1:]


def tiled(pdf,page,caption,ends,n):
    """(figure, curves) of a plot whose curves are filled outlines cut into tiles, one curve after the other in the file: their
    middles are read tile by tile, so curves that run into each other stay apart. ends: the plot's axis ends."""
    x0,y0,x1,y1 = frame = locate(pdf,page,caption,True)[0]
    (kx,a,b),(ky,c,d) = [(k.rstrip('!'),u,v) for k,u,v in ends]
    at = lambda kind,u,v:(lambda q:u*(v/u)**q) if kind=='log' else (lambda q:u+(v-u)*q)
    fx,fy = at(kx,a,b),at(ky,c,d)
    svg = figvec._tool('pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-')
    span = lambda p,i:(min(q[i] for s in p for q in s),max(q[i] for s in p for q in s))
    runs,was = [],None
    for m in re.finditer(r'<path style=" *stroke:none;fill-rule:\w+;fill:rgb\(([\d.]+)%[^"]*" d="([^"]*)"/>',svg[svg.find('</defs>'):]):
        if float(m[1])>40:
            continue
        parts = [figvec.outline(s) for s in m[2].split('M')[1:]]
        p = [q for s in parts for q in s]
        X,Y = zip(*p)
        if min(X)<x0-3 or max(X)>x1+3 or min(Y)<y0-3 or max(Y)>y1+3:
            continue
        near = lambda r:any(abs(u-s)<1.5 and abs(v-t)<1.5 for z in r for u,v in z for s,t in p)
        now = (min(X)+max(X))/2,(min(Y)+max(Y))/2
        step = was and (now[0]-was[0],now[1]-was[1])
        back = len(runs[-1])>1 and step[0]*way[0]+step[1]*way[1]<0 if runs else False        # the next curve, drawn from where this one ends
        was = now
        if runs:                                         # a whole curve in one piece starts beside the one before it
            old = [span(runs[-1][-1],i) for i in (0,1)]
            lap = [min(o[1],max(Q))-max(o[0],min(Q)) for o,Q in zip(old,(X,Y))]
            back = back or all(l>.4*max(1,min(o[1]-o[0],max(Q)-min(Q))) for l,o,Q in zip(lap,old,(X,Y))) and max(lap)>.2*(x1-x0)
        if runs and near(runs[-1][-1]) and not back:
            runs[-1].append(parts)
            way = step
        elif max(max(X)-min(X),max(Y)-min(Y))>4:
            runs.append([parts])
    size = lambda r,i:max(span(p,i)[1] for p in r)-min(span(p,i)[0] for p in r)
    long = lambda r:size(r,0)/(x1-x0)+size(r,1)/(y1-y0)
    runs = [r for r in runs if long(r)>.45*max(map(long,runs))] if n>1 else runs                   # without arrows of several pieces
    if n==1:                                             # one curve, its pieces in any order
        runs = [sum((r for r in runs if size(r,0)>.1*(x1-x0) or size(r,1)>.1*(y1-y0)),[])]
    curves,thick = [],[]
    for r in runs:
        if len(r)<4 and size(r,1)<.03*(y1-y0) or size(r,0)<.25*(x1-x0) and size(r,1)<.5*(y1-y0):
            continue                                     # a letter or an arrow
        i = 1 if size(r,1)>size(r,0) else 0              # scan across the way the curve runs
        mid = {}
        for p in r:
            lo,hi = span(p,i)
            for k in range(1,40):
                s = lo+(hi-lo)*k/40
                cut = [u[1-i]+(v[1-i]-u[1-i])*(s-u[i])/(v[i]-u[i]) for z in p for u,v in zip(z,z[1:]+z[:1]) if (u[i]-s)*(v[i]-s)<0]
                if len(cut)>1 and lo+.8<s<hi-.8:
                    mid[s] = (min(cut)+max(cut))/2
                    thick.append(max(cut)-min(cut))
        line = []
        for x,y in sorted((m,s) if i else (s,m) for s,m in mid.items()):
            if x0<=x<=x1 and y0<=y<=y1 and (not line or x>line[-1][0]+.02):
                line.append((x,y))
        curves.append(_tidy([(fx((x-x0)/(x1-x0)),fy((y1-y)/(y1-y0))) for x,y in line]))
    if len(curves)!=n:
        raise ValueError(f'p. {page} {caption}: {n} curves expected, the tiles give {len(curves)}')
    return dict(x=kx,y=ky,limits=(a,b,c,d),frame=frame,title='',traces=[dict(width=w) for w in thick]),curves


def boxed(pdf,page,box,ends,n,width,ribbons=False):
    """(figure, curves) of a plot no way of figvec finds, its grid lines being bent or broken: `box` is its frame in page points,
    `ends` its axis ends, and every stroke of `width` points and more inside is a piece of a curve; ribbons: also the curves drawn as filled outlines."""
    x0,y0,x1,y1 = box
    (kx,a,b),(ky,c,d) = [(k.rstrip('!'),u,v) for k,u,v in ends]
    at = lambda kind,u,v:(lambda q:u*(v/u)**q) if kind=='log' else (lambda q:u+(v-u)*q)
    fx,fy = at(kx,a,b),at(ky,c,d)
    g = dict(x=kx,y=ky,limits=(a,b,c,d),frame=box,title='',traces=[])
    svg = figvec._tool('pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-')
    for _,_,w,lines in figvec._paths(svg,ribbons=ribbons):
        for l in lines if w>=width else ():
            q = figvec._clip(l,x0-.3,y0-.3,x1+.3,y1+.3)
            rim = any(all(abs(p[a]-e)<.5 for p in q) for a,e in ((0,x0),(0,x1),(1,y0),(1,y1)))       # the frame itself
            rim = rim or len(q)>4 and all(any(abs(p[a]-e)<.5 for a,e in ((0,x0),(0,x1),(1,y0),(1,y1))) for p in q)       # drawn as one rectangle
            if len(q)>1 and not rim:
                g['traces'].append(dict(width=w,points=[(fx((x-x0)/(x1-x0)),fy((y1-y)/(y1-y0))) for x,y in q]))
    seen = set()
    for reach in (.02,.04,.08):
        c = figcurves.chains(g,gap=reach,lap=.03,span=.25)
        seen.add(len(c))
        if len(c)==n:
            return g,c
    raise ValueError(f'p. {page} box {box}: {n} curves expected, chains give {sorted(seen)}')
