# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Whole curves from figvec.py figures: pieces joined, repeats dropped, x ascending.

A data sheet often draws one curve as several strokes, or strokes part of it twice. `curves` works in
fractions of the frame (logarithmic where the axis is), so the same tolerances hold for every figure.
"""
import math

NEAR = 0.006         # two pen positions that count as one, fraction of the frame


def unit(fig):
    """Axis value to fraction of the frame, for x and for y."""
    x0,x1,y0,y1 = fig['limits']
    f = lambda kind:math.log10 if kind=='log' else (lambda v:v)
    def scale(kind,a,b):
        g = f(kind)
        return lambda v:(g(v)-g(a))/(g(b)-g(a))
    return scale(fig['x'],x0,x1),scale(fig['y'],y0,y1)


def value(points,x):
    """Linear interpolation; None outside the curve."""
    if not points[0][0]<=x<=points[-1][0]:
        return None
    for (a,b),(c,d) in zip(points,points[1:]):
        if a<=x<=c:
            return d if c==a else b+(d-b)*(x-a)/(c-a)


def crossing(points,y):
    """The first x at which the curve passes y, or None."""
    for (a,b),(c,d) in zip(points,points[1:]):
        if b!=d and min(b,d)<=y<=max(b,d):
            return a+(c-a)*(y-b)/(d-b)


def curves(fig,span=0.25):
    """The figure's curves that cover at least `span` of either axis, each [(x, y)] with x ascending."""
    if 'limits' not in fig:
        raise ValueError(f"{fig['title'][:60]}: {fig.get('error')}")
    fx,fy = unit(fig)
    x0,x1,y0,y1 = fig['limits']
    small = lambda a,b:abs(fx(a[0])-fx(b[0]))<NEAR and abs(fy(a[1])-fy(b[1]))<NEAR
    pieces = []
    for t in fig['traces']:
        p = [(x,y) for x,y in t['points'] if (fig['x']!='log' or x>0) and (fig['y']!='log' or y>0)]
        edge = [min(abs(fx(x)),abs(fx(x)-1),abs(fy(y)),abs(fy(y)-1))<0.003 for x,y in p]
        if len(p)<2 or (all(edge) and len(p)<12):          # the frame or a grid line
            continue
        if len(p)<=8 and p[0]==p[-1]:
            continue                                       # a box behind a label
        if p[0][0]>p[-1][0]:
            p = p[::-1]
        pieces.append(p)
    def inside(p,q):
        """p only repeats a stretch of q."""
        for x,y in p:
            v = value(q,x)
            if v is None or abs(fy(v)-fy(y))>2*NEAR:
                return False
        return True
    pieces.sort(key=lambda p:-len(p))
    kept = []
    for p in pieces:
        if not any(inside(p,q) for q in kept):
            kept.append(p)
    joined = True
    while joined:
        joined = False
        for i,p in enumerate(kept):
            ends = [j for j,q in enumerate(kept) if j!=i and small(p[-1],q[0])]
            if len(ends)==1 and sum(small(kept[ends[0]][0],r[-1]) for r in kept)==1:
                q = kept[ends[0]]
                kept = [r for j,r in enumerate(kept) if j not in (i,ends[0])]+[p+q[1:]]
                joined = True
                break
    out = []
    for p in kept:
        xs,ys = [fx(x) for x,_ in p],[fy(y) for _,y in p]
        if max(max(xs)-min(xs),max(ys)-min(ys))<span:
            continue
        q = [p[0]]
        for a in p[1:]:
            if a[0]>q[-1][0]+1e-9*max(1,abs(a[0])):
                q.append(a)
        out.append(q)
    return out


def chains(fig,gap=0.04,off=0.008,span=0.25,lap=0.004):
    """Curves drawn as separate dashes (figures(..., strokes=width)): each dash continues the curve whose
    last direction points at it, over at most `gap` of the frame along the curve and `off` beside it.
    lap = how far a dash may start before the end of the one it continues (dashes with round caps overlap)."""
    fx,fy = unit(fig)
    dashes = sorted(sorted((fx(x),fy(y),x,y) for x,y in t['points']) for t in fig['traces'])
    out = []
    for d in dashes:
        best = None
        for c in out:
            (xa,ya),(xb,yb) = c[max(0,len(c)-3)][:2],c[-1][:2]
            n = math.hypot(xb-xa,yb-ya)
            if not n:
                continue
            ux,uy = (xb-xa)/n,(yb-ya)/n
            along,beside = (d[0][0]-xb)*ux+(d[0][1]-yb)*uy,abs((d[0][1]-yb)*ux-(d[0][0]-xb)*uy)
            if -lap<=along<=gap and beside<=off and (best is None or along+4*beside<best[0]):
                best = (along+4*beside,c)
        if best:
            best[1].extend(p for p in d if p[0]>best[1][-1][0])
        else:
            out.append(list(d))
    return [[p[2:] for p in c] for c in out if max(c[-1][0]-c[0][0],abs(c[-1][1]-c[0][1]))>=span]


def thin_for_readers(points,tol,digits=3):
    """Points (f, y) of a curve drawn over log f, so few that a reader linear in f, one linear in log f and one linear in log f and
    log y all stay within `tol` (the reading accuracy, in the unit of y) of the drawn line.

    The line between two points of the drawing is straight in log f: a long one gets points of its own, or a reader linear in f
    would leave it. f is rounded to 4 digits, y to `digits`.
    """
    line = []
    for (a,b),(c,d) in zip(points,points[1:]):
        n = max(1,math.ceil(math.log(c/a)/math.log(1.02))) if c>a else 1
        line += [(a*(c/a)**(i/n),b+(d-b)*i/n) for i in range(n)]
    line = sorted({float(f'{f:.4g}'):y for f,y in line+[points[-1]]}.items())
    f,y = [p[0] for p in line],[p[1] for p in line]
    y_out = [float(f'{v:.{digits}g}') for v in y]
    return [[f[k],y_out[k]] for k in fill(f,y,y_out,[0,len(f)-1],[tol]*len(f))]


def fill(f,y,y_out,keep,tol):
    """Indices to keep, those given and as many more as the three readers of thin_for_readers need to find y[k] within tol[k] from
    the rounded y_out of the kept ones."""
    keep = set(keep)
    order = sorted(keep)
    todo = list(zip(order,order[1:]))
    while todo:
        a,b = todo.pop()
        worst,at = 1.,None
        for k in range(a+1,b):
            for g in (lambda v:v,math.log):
                t = (g(f[k])-g(f[a]))/(g(f[b])-g(f[a]))
                reads = [y_out[a]+t*(y_out[b]-y_out[a])]
                if g is math.log and y_out[a]>0 and y_out[b]>0:
                    reads.append(y_out[a]**(1-t)*y_out[b]**t)
                for v in reads:
                    if abs(v-y[k])/tol[k]>worst:
                        worst,at = abs(v-y[k])/tol[k],k
        if at is not None:
            keep.add(at)
            todo += [(a,at),(at,b)]
    return sorted(keep)


def within(points,share,least=0,floor=0.,xd=6,yd=4):
    """As many of a maker's own numbers (f, y) as the three readers of thin_for_readers need to stay within `share` of each of them
    (or within `floor` times the largest). The largest is kept: a resonance is narrow, and points evenly spaced in log f miss it.
    At least about `least` points spaced evenly in log f stay besides, for those who fit all points with one weight. f is rounded to xd digits, y to yd."""
    f,y = [float(p[0]) for p in points],[float(p[1]) for p in points]
    size = [abs(v) for v in y]
    top = max(size)
    out = [float(f'{v:.{yd}g}') for v in y]
    seeds = {0,size.index(top),len(f)-1}
    if least:
        seeds |= {min(range(len(f)),key=lambda k:abs(math.log(f[k]/f[0])-i/(least-1)*math.log(f[-1]/f[0]))) for i in range(least)}
    keep = fill(f,y,out,seeds,[max(.95*share*v,floor*top,1e-12) for v in size])
    return [[float(f'{f[k]:.{xd}g}'),out[k]] for k in keep]


def thin(points,fig,tol=0.002,most=60):
    """Fewer points of the same curve: no dropped point lies further than tol of the frame from the line
    between its neighbours; tol grows until at most `most` remain. Returns (points, tolerance used)."""
    fx,fy = unit(fig)
    while True:
        keep = {0,len(points)-1}
        todo = [(0,len(points)-1)]
        while todo:
            a,b = todo.pop()
            if b-a<2:
                continue
            (xa,ya),(xb,yb) = points[a],points[b]
            def off(k):
                x,y = points[k]
                v = ya+(yb-ya)*(x-xa)/(xb-xa)
                return abs(fy(v)-fy(y)) if fig['y']!='log' or v>0 else 1.
            k = max(range(a+1,b),key=off)
            if off(k)>tol:
                keep.add(k)
                todo += [(a,k),(k,b)]
        if len(keep)<=most:
            return [points[k] for k in sorted(keep)],tol
        tol *= 1.4


CLEAR = .9          # a maximum is a peak if the curve falls below this share of it on both sides


def first_peak(points):
    """Index of the first maximum with clearly lower points on both sides, None where the curve has none (also: where it ends too early)."""
    y = [p[1] for p in points]
    for i in range(1,len(y)-1):
        if y[i-1]<=y[i]>y[i+1]:
            sides = 0
            for part in (y[i-1::-1],y[i+1:]):
                for v in part:
                    if v>y[i]:
                        break
                    if v<CLEAR*y[i]:
                        sides += 1
                        break
            if sides==2:
                return i
