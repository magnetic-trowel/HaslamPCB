# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the many small panels of an inductor data sheet (L against current, L against frequency), drawn as vector paths.

    python figpanels.py FILE.pdf PAGE        list the page's panels: axes, fit, curves, words inside

figvec.py finds a figure by long grid lines and wants every label close to its line. Coilcraft and Bourns draw a panel's grid as lines, as
a table of small boxes, or both, and move the first and last label of an axis inwards. Here a panel is any set of touching straight lines
and boxes; its axes are calibrated in `fit`:
  - the labels between the ends give the scale; each label is then moved to the grid line nearest to where that scale puts it, and the
    scale is fitted again to the grid lines alone, so the reading does not depend on where a label is printed;
  - a first or last label beside the frame's edge counts as standing on the edge;
  - a panel is refused when a label has no grid line within SNAP of the axis length, or when the grid lines of the labels do not fit one
    linear or logarithmic scale within TOL.
A panel whose labels are not text (outlines) is read with declared axis ends, checked against the grid by `declared`.
Curves are the strokes that are not straight, and level straight ones as thick as those; Bezier pieces are drawn out in STEPS steps.
"""
import math
import re
import subprocess
import sys

import figvec

TOL = 0.004          # largest distance, fraction of the axis, between a label's grid line and the fitted scale
SNAP = 0.012         # how far a label may be printed from its grid line, fraction of the axis
STEPS = 48           # chords per Bezier piece
NUM = re.compile(r'\d+(?:[.,]\d+)?|[.,]\d+')


def _merge(values,near=0.35):
    """Positions of drawn lines, those closer than near points taken together."""
    out = []
    for v in sorted(values):
        if out and v-out[-1][-1]<near:
            out[-1].append(v)
        else:
            out.append([v])
    return [sum(g)/len(g) for g in out]


def _boxed(l):
    return len(l)==5 and l[0]==l[-1] and all(abs(a[0]-b[0])<.05 or abs(a[1]-b[1])<.05 for a,b in zip(l,l[1:]))


def panels(pdf,page,ribbons=False):
    """ribbons: curves drawn as the filled outline of their stroke are read too.

    [{frame, vs, hs (positions of the grid lines, frame edges included), curves [(colour, width, [(x, y)])], words}] in page points, y down."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    words = figvec._words(str(pdf),page)
    straight,bent,flat = [],[],[]
    for _,colour,width,lines in figvec._paths(svg,rules=True,steps=STEPS):
        for l in lines:
            l = figvec._thin(l)
            if _boxed(l):
                (x0,x1),(y0,y1) = ((min(v),max(v)) for v in zip(*l))
                straight.append((x0,y0,x1,y1,True))
            elif figvec._straight(l):
                (x0,x1),(y0,y1) = ((min(v),max(v)) for v in zip(*l))
                straight.append((x0,y0,x1,y1,False))
                flat.append((colour,width,l))
            else:
                (bent if len(l)>2 else flat).append((colour,width,l))
    if ribbons:
        have = {(round(l[0][0],1),round(l[0][1],1)) for _,_,l in bent}
        for _,colour,width,lines in figvec._paths(svg,ribbons=True,steps=STEPS):
            bent += [(colour,width,l) for l in lines if not figvec._straight(l) and len(l)>4 and (round(l[0][0],1),round(l[0][1],1)) not in have]
    # sets of touching lines and boxes
    parent = list(range(len(straight)))
    def root(i):
        while parent[i]!=i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    order = sorted(range(len(straight)),key=lambda i:straight[i][0])
    for n,i in enumerate(order):
        a = straight[i]
        for j in order[n+1:]:
            b = straight[j]
            if b[0]>a[2]+.6:
                break
            if b[1]<=a[3]+.6 and a[1]<=b[3]+.6:
                parent[root(i)] = root(j)
    sets = {}
    for i in range(len(straight)):
        sets.setdefault(root(i),[]).append(straight[i])
    out = []
    for own in sets.values():
        x0,y0,x1,y1 = min(b[0] for b in own),min(b[1] for b in own),max(b[2] for b in own),max(b[3] for b in own)
        # tick marks and stray strokes may stand out of the frame: the frame is what the tall and the wide lines span
        tall = [b for b in own if b[3]-b[1]>.6*(y1-y0)]
        wide = [b for b in own if b[2]-b[0]>.6*(x1-x0)]
        if tall and wide:
            x0,x1 = min(b[0] for b in wide),max(b[2] for b in wide)
            y0,y1 = min(b[1] for b in tall),max(b[3] for b in tall)
        w,h = x1-x0,y1-y0
        if w<60 or h<40:
            continue
        inside = [b for b in own if b[2]-b[0]>.004*w or b[3]-b[1]>.004*h]
        vs = _merge([v for b in inside if b[3]-b[1]>.02*h for v in ((b[0],b[2]) if b[4] else (b[0],)) if x0-.5<=v<=x1+.5]+[x0,x1])
        hs = _merge([v for b in inside if b[2]-b[0]>.02*w for v in ((b[1],b[3]) if b[4] else (b[1],)) if y0-.5<=v<=y1+.5]+[y0,y1])
        if len(vs)<4 or len(hs)<4:
            continue
        curves = []
        for colour,width,l in bent:
            q = figvec._clip(figvec._centre(l),x0-.4,y0-.4,x1+.4,y1+.4)
            if len(q)>2 and max(p[0] for p in q)-min(p[0] for p in q)>.02*w:
                curves.append((colour,round(width,2),q))
        # an inductance that does not change is drawn as one straight stroke: told from the grid by its width, that of the other curves
        if curves:
            widest,grid = max(w for _,w,_ in curves),sorted(w for _,w,(a,*_,b) in flat if x0-1<min(a[0],b[0]) and max(a[0],b[0])<x1+1 and y0-1<min(a[1],b[1]) and max(a[1],b[1])<y1+1)
            for colour,width,l in flat:
                q = figvec._clip(l,x0-.4,y0-.4,x1+.4,y1+.4)
                if grid and width>max(.8*widest,1.6*grid[len(grid)//2]) and len(q)==2 and abs(q[1][0]-q[0][0])>max(.1*w,10*abs(q[1][1]-q[0][1])) and y0+1<q[0][1]<y1-1:
                    (a,b),(c,d) = q
                    curves.append((colour,round(width,2),[(a+(c-a)*i/STEPS,b+(d-b)*i/STEPS) for i in range(STEPS+1)]))
        out.append(dict(frame=(x0,y0,x1,y1),vs=vs,hs=hs,curves=curves,
                        words=[(x,y,t) for x,y,t,_,_ in words if x0<x<x1 and y0<y<y1],
                        below=[(x,t) for x,y,t,_,_ in words if x0-9<x<x1+9 and y1<y<y1+13],
                        left=[(y,t) for x,y,t,_,r in words if y0-6<y<y1+6 and x0-28<x and r<x0+1.5],
                        above=' '.join(t for x,y,t,_,_ in words if x0-20<x<x1+20 and y0-22<y<y0)))
    # a table border around panels touches nothing of theirs; a panel inside another keeps its own curves only
    return sorted(out,key=lambda p:(round(p['frame'][1]/30),p['frame'][0]))


def _scale(pairs):
    """Least squares v = a + k*p."""
    n = len(pairs)
    mp,mv = sum(p for p,_ in pairs)/n,sum(v for _,v in pairs)/n
    den = sum((p-mp)**2 for p,_ in pairs)
    k = sum((p-mp)*(v-mv) for p,v in pairs)/den if den else 0
    return mv-k*mp,k


def fit(labels,grid,lo,hi):
    """labels [(position, text)]; lo and hi the frame's edges -> dict(kind, to (position -> value), res, off, ends) or a reason (str)."""
    span = hi-lo
    got = [(p,float(re.sub(r'^([1-9]\d*),(?=\d{3}$)',r'\1',t).replace(',','.'))) for p,t in labels if NUM.fullmatch(t)]
    if len({v for _,v in got})!=len(got) or len(got)<3:
        return f'labels {[t for _,t in labels]}'
    pos = lambda p:lo if p-lo<.045*span else hi if hi-p<.045*span else p
    best = None
    for kind,f,g in (('linear',lambda v:v,lambda u:u),('log',math.log10,lambda u:10**u)):
        if kind=='log' and min(v for _,v in got)<=0:
            continue
        pts = [(pos(p),f(v)) for p,v in got]
        mid = [q for q in pts if lo<q[0]<hi]
        for use in (pts,mid):
            if len(use)<2:
                continue
            a,k = _scale(use)
            if not k:
                continue
            want = [(q,(q[1]-a)/k) for q in use]
            off = max(abs(q[0]-w) for q,w in want)/span
            if off>SNAP:
                continue
            snapped = [(min(grid,key=lambda x:abs(x-w)),q[1]) for q,w in want]
            miss = max(abs(s[0]-w) for s,(_,w) in zip(snapped,want))/span
            a,k = _scale(snapped)
            res = max(abs(s[0]-(s[1]-a)/k) for s in snapped)/span
            if miss>SNAP or res>TOL or len({s[0] for s in snapped})<len(snapped):
                continue
            if best is None or (len(use),-res)>best[0]:
                best = (len(use),-res),dict(kind=kind,to=(lambda p,a=a,k=k,g=g:g(a+k*p)),at=(lambda v,a=a,k=k,f=f:(f(v)-a)/k),res=res,off=off,
                                            labels=len(use),ends=(g(a+k*lo),g(a+k*hi)),fit=(g,a,k))
    return best[1] if best else f'labels {got} fit no scale on grid {[round((x-lo)/span,3) for x in grid]}'


def declared(first,last,step,grid,lo,hi,kind='linear',tol=TOL):
    """The axis of a panel whose labels are drawn as outlines: its two end values and the step between labels, read off the page image.
    Every label must have a grid line; tol may be raised for a panel whose grid is visibly drawn unevenly between its true ends."""
    span = hi-lo
    f,g = (math.log10,lambda u:10**u) if kind=='log' else (lambda v:v,lambda u:u)
    k = (f(last)-f(first))/span
    a = f(first)-k*lo
    values = [first+i*step for i in range(round((last-first)/step)+1)] if kind=='linear' else [first*10**i for i in range(round(f(last)-f(first))+1)]
    res = max(min(abs(x-(f(v)-a)/k) for x in grid) for v in values)/span
    if res>tol:
        return f'declared axis {first}..{last} step {step}: a label is {res:.1%} of the axis from the nearest grid line'
    return dict(kind=kind,to=(lambda p:g(a+k*p)),at=(lambda v:(f(v)-a)/k),res=res,off=None,labels=len(values),ends=(first,last),fit=(g,a,k))


def calibrate(panel,axes=None):
    """(x axis, y axis) of a panel; ValueError when one cannot be fitted. axes = ((first, last, step[, kind[, tol]]), (first, last, step ...)) declares them."""
    x0,y0,x1,y1 = panel['frame']
    if axes:
        ax = declared(*axes[0][:3],panel['vs'],x0,x1,*axes[0][3:])
        ay = declared(*axes[1][:3],[y0+y1-y for y in panel['hs']],y0,y1,*axes[1][3:])
        if isinstance(ay,dict):
            up,at = ay['to'],ay['at']
            ay.update(to=lambda p:up(y0+y1-p),at=lambda v:y0+y1-at(v))
    else:
        ax = fit(panel['below'],panel['vs'],x0,x1)
        ay = fit(panel['left'],panel['hs'],y0,y1)
    for name,a in (('x',ax),('y',ay)):
        if isinstance(a,str):
            raise ValueError(f'{name} axis: {a}')
    return ax,ay


def dense(points,logx=False,logy=False):
    """The same drawn curve with more points, put in along the straight lines of its own axes: at most 1/60 decade apart on a logarithmic x axis."""
    out = [points[0]]
    for (a,b),(c,d) in zip(points,points[1:]):
        n = math.ceil(60*math.log10(c/a)) if logx and a>0 else 1
        for i in range(1,n):
            t = i/n
            out.append((a*(c/a)**t,b*(d/b)**t if logy and b>0 and d>0 else b+t*(d-b)))
        out.append((c,d))
    return out


def sparse(points,limit):
    """Fewer points, so that straight lines between them in plain x and y stay within limit(y) of every point left out."""
    keep,todo = {0,len(points)-1},[(0,len(points)-1)]
    while todo:
        a,b = todo.pop()
        if b-a<2:
            continue
        (xa,ya),(xb,yb) = points[a],points[b]
        off = lambda k:abs(ya+(yb-ya)*(points[k][0]-xa)/(xb-xa)-points[k][1])/limit(points[k][1])
        k = max(range(a+1,b),key=off)
        if off(k)>1:
            keep.add(k)
            todo += [(a,k),(k,b)]
    return [points[k] for k in sorted(keep)]


def _off(p,q,x,y,limit):
    """Distance of a drawn point from the straight line p-q, in plain x or in log x, whichever is worse, over limit(y)."""
    (a,b),(c,d) = p,q
    ts = [(x-a)/(c-a)]+([math.log(x/a)/math.log(c/a)] if a>0 else [])
    return max(abs(b+(d-b)*t-y) for t in ts)/limit(y)


def _fine(raw):
    """The drawn curve with more points along its straight strokes, at most 1/60 decade apart."""
    out = [raw[0]]
    for (a,b),(c,d) in zip(raw,raw[1:]):
        n = math.ceil(60*math.log10(c/a)) if a>0 else 20
        out += [(a+(c-a)*i/n,b+(d-b)*i/n) for i in range(1,n)]+[(c,d)]
    return out


def fill(points,raw,limit,put=lambda x,y:[x,y]):
    """The stored points and as many more of the drawn curve as it takes to read it both by straight lines in x and by straight lines in log x
    within limit(y), the accuracy of the reading (a tenth is kept for rounding). A piece that starts at x = 0 can be read in plain x only."""
    fine = _fine(raw)
    def between(p,q):
        inside = [(x,y) for x,y in fine if p[0]<x<q[0]]
        if not inside:
            return []
        far = [_off(p,q,x,y,limit) for x,y in inside]
        k = max(range(len(far)),key=far.__getitem__)
        new = put(*inside[k])
        if far[k]<=.9 or not p[0]<new[0]<q[0]:
            return []
        return between(p,new)+[new]+between(new,q)
    out = [points[0]]
    for p,q in zip(points,points[1:]):
        out += between(p,q)+[q]
    return out


def refuse_far(points,raw,limit,what):
    """ValueError when straight lines between the stored points, in x or in log x, leave the drawn curve by more than the uncertainty the record states, limit(y)."""
    i,worst = 0,(0,None)
    for x,y in _fine(raw):
        if not points[0][0]<=x<=points[-1][0]:
            continue
        while points[i+1][0]<x:
            i += 1
        worst = max(worst,(_off(points[i],points[i+1],x,y,limit),x),key=lambda w:w[0])
    if worst[0]>1:
        raise ValueError(f'{what}: the stored points are {worst[0]:.2g} times the stated uncertainty off the drawn curve at {worst[1]:.4g}')


def joined(strokes,near=2.):
    """Strokes of one curve (page points) put end to end, x ascending. Returns a list of curves."""
    left = [s if s[0][0]<=s[-1][0] else s[::-1] for s in strokes]
    left.sort(key=lambda s:s[0][0])
    out = []
    for s in left:
        for c in out:
            if math.dist(c[-1],s[0])<near:
                c.extend(s[1:])
                break
        else:
            out.append(list(s))
    return out


def main(argv):
    for p in panels(argv[1],int(argv[2])):
        x0,y0,x1,y1 = p['frame']
        print('==',*(round(v) for v in p['frame']),'|',p['above'],'|',' '.join(w[2] for w in p['words']))
        try:
            ax,ay = calibrate(p)
        except ValueError as e:
            print('   ',str(e)[:400])
            print('    v',[round((v-x0)/(x1-x0),3) for v in p['vs']][:60])
            print('    h',[round((y1-v)/(y1-y0),3) for v in p['hs']][:60],'left',p['left'],'below',p['below'])
            ax = None
        if ax:
            print(f"    x {ax['kind']} {ax['ends'][0]:.4g}..{ax['ends'][1]:.4g} res {ax['res']:.2%} off {ax['off']:.2%} n {ax['labels']}; "
                  f"y {ay['kind']} {ay['ends'][1]:.4g}..{ay['ends'][0]:.4g} res {ay['res']:.2%} off {ay['off']:.2%} n {ay['labels']}")
        for colour,width,l in p['curves']:
            f = (lambda q:(round(ax['to'](q[0]),4),round(ay['to'](q[1]),4))) if ax else (lambda q:(round((q[0]-x0)/(x1-x0),3),round((y1-q[1])/(y1-y0),3)))
            print('    curve',colour[:30],width,len(l),f(l[0]),f(l[-1]))


if __name__=='__main__':
    main(sys.argv)
