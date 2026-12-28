# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The points of a digitized curve that a record keeps, and which temperature a diode curve belongs to.

`fewer` keeps as many points as it takes for two readers of the record to stay on the drawn line: one that
interpolates in the values, as library.interpolate does, and one that interpolates along the axes as they are drawn
(in the logarithm of a logarithmic axis). Both stay within the accuracy of the reading, figcurves.accuracy.
"""
import functools
import itertools
import math
import re

import numpy as np

import figcurves

DIODE = re.compile(r'body_diode(_model)?_(m?)(\d+)C')


def rising(points):
    out = []
    for p in points:
        if not out or p[0]>out[-1][0]:
            out.append(p)
    return out


def error(kept,line,fig):
    """Largest distance of the two readings between the kept points from the drawn line: in values, over figcurves.slack; along the
    axes, over the accuracy. Both at most 1 where the points suffice."""
    fx,fy = figcurves.unit(fig)
    axis = lambda ps:[(fx(x),fy(y)) for x,y in ps]
    tol,e = figcurves.slack(fig,1),figcurves.accuracy(fig)[1]
    worst = [0.,0.]
    for n,(ps,qs,t) in enumerate(((kept,line,tol),(axis(kept),axis(line),lambda y:e))):
        k = 0
        for x,y in qs:
            while k<len(ps)-2 and ps[k+1][0]<x:
                k += 1
            (a,b),(c,d) = ps[k],ps[k+1]
            worst[n] = max(worst[n],abs(b+(d-b)*(x-a)/(c-a)-y)/(t(y) or 1e-30))
    return worst


def fewer(points,fig):
    """(points to keep, accuracy as a fraction of the frame height) of a curve of the figure, x ascending."""
    points = rising([p for p in points if (fig['x']!='log' or p[0]>0) and (fig['y']!='log' or p[1]>0)])
    line = rising(figcurves.dense(points,fig))
    fx,fy = figcurves.unit(fig)
    axis = [(fx(x),fy(y)) for x,y in line]
    e = figcurves.accuracy(fig)[1]
    tol = figcurves.slack(fig,1)
    for share in (1.,.7,.5,.3,.1,0.):
        a = {p[0] for p in figcurves.chords(line,lambda y:share*tol(y))}
        b = {p[0] for p in figcurves.chords(axis,lambda y:share*e)}
        kept = [p for p,q in zip(line,axis) if p[0] in a or q[0] in b]
        if max(error(kept,line,fig))<=1:
            return kept,e
    raise ValueError('the curve cannot be read back from its points')


def said(e):
    """The words of `uncertainty` for the points `fewer` keeps."""
    return f"read to {e:.1%} of the frame height (half the line's own width, or the fit of the axis labels if that is worse); straight lines between the points, in the values or along the axes as drawn, stay within that"


def scatter(points,g):
    """How far the points of a curve stand beside the line through their two neighbours, as a fraction of the frame: the largest of 95 % of them."""
    from math import hypot,log10
    a,b,c,d = g['limits']
    u = lambda v,lo,hi,kind:(log10(v/lo)/log10(hi/lo) if v>0 else 0) if kind=='log' else (v-lo)/(hi-lo)
    at = [(u(x,a,b,g['x']),u(y,c,d,g['y'])) for x,y in points]
    off = sorted(abs((q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0]))/hypot(r[0]-p[0],r[1]-p[1]) for p,q,r in zip(at,at[1:],at[2:]) if p!=r)
    return off[int(.95*(len(off)-1))] if off else 0.


def flat_part(c):
    """(first, last charge) of the flat part of a gate-charge curve [(charge, voltage)]: the middle one of the three straight lines that fit
    the curve best, if it is the flattest of them; None if there is none. Less than a twentieth of the charge is a step of the drawing."""
    c = np.array(c,float)
    q = np.linspace(c[0][0],c[-1][0],121)
    v = np.interp(q,c[:,0],c[:,1])

    @functools.cache
    def line(i,j):                    # (sum of the squared distances, slope)
        x,y = q[i:j+1]-q[i:j+1].mean(),v[i:j+1]-v[i:j+1].mean()
        b = (x*y).sum()/(x*x).sum()
        return ((y-b*x)**2).sum(),b
    best = None
    for i in range(2,len(q)-4):
        for j in range(i+6,len(q)-2):
            a,b,d = line(0,i),line(i,j),line(j,len(q)-1)
            if b[1]<min(a[1],d[1])/2 and (best is None or a[0]+b[0]+d[0]<best[0]):
                best = a[0]+b[0]+d[0],float(q[i]),float(q[j])
    return best and best[1:]


def hotter(a,b,near):
    """-1 if forward curve a [(voltage, current)] is the hotter one: at the lowest current where the two are apart it lies at the lower voltage."""
    from diode_order import parted
    turned = lambda c:rising([(i,v) for v,i in c if i>0])
    return parted(turned(a),turned(b),near)


def lifted(c,fig,celsius):
    """A forward curve [(voltage, current)] on a linear current axis without the stretch where the line lies on the axis: there it shows its own
    width, not a current. A diode takes at most 2 ln(10) kT/q for a decade (ideality 2), so a line that starts within its own width of zero and
    rises by less than half of it over a longer stretch is no reading."""
    half = figcurves.accuracy(fig)[1]*(fig['limits'][3]-fig['limits'][2])
    if c[0][1]>2*half:
        return c
    n = next((n for n,p in enumerate(c) if p[1]>c[0][1]+half),0)
    return c[n:] if n and c[n][0]-c[0][0]>2*math.log(10)*8.617e-5*(273.15+celsius) else c


def by_heat(curves,fig):
    """Forward curves [(voltage, current)] of one figure, the hottest first. At high current the order may turn round, so it is read at the foot."""
    x0,x1 = fig['limits'][:2]
    near = figcurves.accuracy(fig)[0]*(x1-x0)
    lines = [(figcurves.dense(c,fig),c) for c in curves]
    for (a,_),(b,_) in itertools.combinations(lines,2):
        if not hotter(a,b,near):
            raise ValueError('two diode curves lie on each other: their temperatures cannot be told')
    return [c for _,c in sorted(lines,key=functools.cmp_to_key(lambda p,q:hotter(p[0],q[0],near)))]


def misplaced(curves,near=.005):
    """Pairs of a record's body-diode curves in the wrong order: at low current the forward voltage falls as the temperature rises.
    A GaN transistor has no such diode: its channel conducts, the curves may cross anywhere, and the record says so in `cond`."""
    of = {}
    for k,c in curves.items():
        m = DIODE.fullmatch(k)
        if m and not m[1] and 'no body diode' not in c.get('cond',''):
            of[int(m[3])*(-1 if m[2] else 1)] = c['points']
    return [f'body_diode: {t} C lies above {u} C at low current' for t,u in itertools.combinations(sorted(of,reverse=True),2) if hotter(of[t],of[u],near)>0]
