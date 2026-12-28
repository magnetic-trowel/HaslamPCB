# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read curves off a datasheet figure whose lines are vector paths in the PDF.

    python figvec.py FILE.pdf PAGE        list the page's figures: axes, traces, legend

figures(pdf, page) finds each plot by its grid, calibrates both axes (linear or log) by snapping the
printed tick labels to grid lines, and returns the other stroked paths as traces in axis units with
their colour. A figure whose labels do not fit a straight or logarithmic scale within FIT_TOL of the
axis is returned with an 'error' and no traces: nothing is guessed. Needs pdftocairo and pdftotext.
"""
import html
import math
import re
import subprocess
import sys
from collections import defaultdict
from functools import lru_cache

FIT_TOL = 0.004     # largest label-to-grid residual accepted, fraction of the axis
RIBBON = 1.7                  # widest stroke, in points, that a filled outline is taken for
NUM = re.compile(r'[-–−]?\d+(?:\.\d+)?(?:E[-+–−]?\d+)?|[-–−]?\.\d+')


@lru_cache(maxsize=16)
def _tool(*command):
    """Output of a poppler tool, kept: one page is read in several ways."""
    return subprocess.run([*command],check=True,capture_output=True).stdout.decode()


def outline(d,steps=8):
    """The corners of one piece of a path's d (without its M): straight lines, and Beziers drawn out in chords. Their control points lie off the line and are no corners."""
    out = []
    for op,nums in re.findall(r'([LC]?)([^LCZ]*)',d):
        v = [float(t) for t in re.findall(r'-?[\d.]+',nums)]
        p = list(zip(v[::2],v[1::2]))
        if op!='C':
            out += p
            continue
        for b,c,e in zip(p[::3],p[1::3],p[2::3]):
            a = out[-1]
            for t in (k/steps for k in range(1,steps+1)):
                w = (1-t)**3,3*t*(1-t)**2,3*t*t*(1-t),t**3
                out.append(tuple(sum(f*q[i] for f,q in zip(w,(a,b,c,e))) for i in (0,1)))
    return out


def _paths(svg,rules=False,ribbons=False,steps=8):
    """Stroked paths in page points: (group, colour, width, [polyline]).

    rules adds the filled paths that are nothing but thin boxes: grid lines drawn as filled rectangles.

    ribbons adds the filled paths that are long and thin, as centre lines (_ribbon): curves drawn as
    the filled outline of their stroke. ribbons = 'centre' reads them without their square ends.

    steps is the number of chords a Bezier piece is drawn out in.

    The group is the origin of the path's transform: one figure keeps its origin,
    while grid and traces may be drawn under different scales."""
    body = re.sub(r'<defs>.*?</defs>','',svg,flags=re.S)
    for tag in re.findall(r'<path\b[^>]*>',body,re.S):
        style = dict(re.findall(r'([\w-]+)\s*:\s*([^;"]+)',' '.join(re.findall(r'style="([^"]*)"',tag))))
        style.update(re.findall(r'\s(stroke|stroke-width|fill)="([^"]*)"',tag))
        filled = style.get('stroke','none')=='none'
        if filled and not ((rules or ribbons) and style.get('fill','none')!='none' and re.search(r'\sd="',tag)):
            continue
        m = re.search(r'transform="matrix\(([^)]*)\)"',tag)
        a,b,c,d,e,f = (float(x) for x in re.split(r'[ ,]+',m[1].strip())) if m else (1,0,0,1,0,0)
        toks = re.findall(r'[MLCHVZ]|-?\d*\.?\d+(?:e-?\d+)?',re.search(r'\sd="([^"]*)"',tag)[1])
        lines,cur,i = [],[],0
        def num(n):
            nonlocal i
            v = [float(t) for t in toks[i:i+n]]
            i += n
            return v
        op = None
        while i<len(toks):
            if toks[i].isalpha():
                op = toks[i]
                i += 1
                if op=='Z':
                    if cur:
                        cur.append(cur[0])
                    continue
            if op=='M':
                if len(cur)>1:
                    lines.append(cur)
                cur = [tuple(num(2))]
                op = 'L'
            elif op=='L':
                cur.append(tuple(num(2)))
            elif op=='C':
                p0 = cur[-1]
                x1,y1,x2,y2,x3,y3 = num(6)
                for k in range(1,steps+1):
                    t = k/steps
                    u = 1-t
                    cur.append((u**3*p0[0]+3*u*u*t*x1+3*u*t*t*x2+t**3*x3,u**3*p0[1]+3*u*u*t*y1+3*u*t*t*y2+t**3*y3))
            else:
                raise ValueError('path operator '+str(op))
        if len(cur)>1:
            lines.append(cur)
        pts = [[(a*x+c*y+e,b*x+d*y+f) for x,y in l] for l in lines]
        if filled and ribbons:
            if style['fill'].strip() in ('white','#fff','#ffffff') or style['fill'].count('100%')==3:
                continue
            thin = lambda l:_thin(l if l[0]==l[-1] else [*l,l[0]]) if rules else l      # a grid line keeps its direction; a fill closes every outline
            pts = [q for l in pts if (q := thin(l) if len(thin(l))==2 else _ribbon(l,ribbons=='centre'))]
            style['stroke'],style['stroke-width'] = style['fill'],str(RIBBON)
        elif filled:
            pts = [_thin(l if l[0]==l[-1] else [*l,l[0]]) for l in pts]      # a fill closes every outline
            if any(len(l)!=2 for l in pts):
                continue
            style['stroke'] = style['fill']
        if pts:
            yield (round(e,1),round(f,1)),style['stroke'].strip(),float(style.get('stroke-width','1'))*math.sqrt(abs(a*d-b*c)),pts


def _words(pdf,page):
    """Words with their centre and left and right edges, in the drawing's coordinates: pdftotext
    measures from the media box, pdftocairo from the crop box."""
    run = _tool
    box = {k:[float(v) for v in vs.split()] for k,vs in re.findall(r'(MediaBox|CropBox):(.*)',run('pdfinfo','-box','-f',str(page),'-l',str(page),pdf))}
    dx,dy = box['CropBox'][0]-box['MediaBox'][0],box['MediaBox'][3]-box['CropBox'][3]
    out = run('pdftotext','-bbox','-f',str(page),'-l',str(page),pdf,'-')
    found = []
    for m in re.finditer(r'<word xMin="([^"]*)" yMin="([^"]*)" xMax="([^"]*)" yMax="([^"]*)">(.*?)</word>',out):
        x0,y0,x1,y1 = (float(v) for v in m.groups()[:4])
        x0,x1,y,t = x0-dx,x1-dx,(y0+y1)/2-dy,html.unescape(m[5])
        if t=='000' and found and re.fullmatch(r'\d{1,3}',found[-1][2]) and abs(found[-1][1]-y)<0.5 and 0<x0-found[-1][4]<3:
            x0,t = found[-1][3],found.pop()[2]+t        # "10 000" is one number
        elif re.fullmatch(r'\d+(?:\.\d+)?',t) and found and found[-1][2] in ('-','–','−') and abs(found[-1][1]-y)<0.5 and 0<x0-found[-1][4]<3 \
                and not (len(found)>1 and re.search(r'\w$',found[-2][2]) and abs(found[-2][1]-y)<0.5 and 0<found[-1][3]-found[-2][4]<4):
            x0,t = found[-1][3],'-'+t                   # "- 50" is a negative number, "1 - 5" a range
            found.pop()
        found.append(((x0+x1)/2,y,t,x0,x1))
    return found


def _straight(l):
    xs,ys = [p[0] for p in l],[p[1] for p in l]
    slack = 0.5 if len(l)==2 and math.dist(*l)>100 else 0.05       # some sheets draw their grid tilted
    if max(ys)-min(ys)<slack and max(xs)-min(xs)>1:
        return 'h'
    if max(xs)-min(xs)<slack and max(ys)-min(ys)>1:
        return 'v'


def _thin(l):
    """A line drawn as a thin closed box, as its centre line; anything else unchanged."""
    if len(l)!=5 or l[0]!=l[-1]:
        return l
    (x0,x1),(y0,y1) = ((min(v),max(v)) for v in zip(*l))
    if y1-y0<1.2 and x1-x0>8*(y1-y0):
        return [(x0,(y0+y1)/2),(x1,(y0+y1)/2)]
    if x1-x0<1.2 and y1-y0>8*(x1-x0):
        return [((x0+x1)/2,y0),((x0+x1)/2,y1)]
    return l


def _ribbon(l,centre=False):
    """The centre line of a closed outline that is long and thin, whatever its direction; None for any other shape.

    The two ends are the pair of vertices furthest apart; the two edges between them are averaged at equal
    fractions of their length. That pair is two diagonal corners, so the line starts and ends half a width
    beside the middle: nothing on a long curve, a zigzag where a curve is a chain of short pieces. centre = True
    draws a piece of four corners between the middles of its short sides, and leaves out the square ends of any
    other (one width along either side) and the slivers that fill the joints."""
    ring = [p for k,p in enumerate(l) if k==0 or p!=l[k-1]]
    if len(ring)<4 or math.dist(ring[0],ring[-1])>RIBBON:
        return None
    if ring[0]==ring[-1]:
        ring.pop()
    n = len(ring)
    if n<3:
        return None
    area = abs(sum(ring[k-1][0]*ring[k][1]-ring[k][0]*ring[k-1][1] for k in range(n)))/2
    half = sum(math.dist(ring[k-1],ring[k]) for k in range(n))/2
    if centre and n==4:                            # one straight piece: from the middle of one short side to that of the other
        a,b,c,d = ring if math.dist(ring[0],ring[1])+math.dist(ring[2],ring[3])<math.dist(ring[1],ring[2])+math.dist(ring[3],ring[0]) else [*ring[1:],ring[0]]
        (x0,y0),(x1,y1) = [[(u+v)/2 for u,v in zip(*q)] for q in ((a,b),(c,d))]
        long = math.dist((x0,y0),(x1,y1))
        steps = max(1,round(long/2))
        return [(x0+(x1-x0)*k/steps,y0+(y1-y0)*k/steps) for k in range(steps+1)] if long>1.2*area/max(long,1e-9) and area<=RIBBON*long else None
    if area>RIBBON*half or area*3>half*half or centre and n==3:
        return None
    walk = lambda a,b:[ring[(a+k)%n] for k in range((b-a)%n+1)]
    steps = max(1,round(half/2))
    end = (half-math.sqrt(max(0,half*half-4*area)))/2/half if centre else 0          # the width of a box of this area and girth, as a fraction of a side
    if end>.25:
        return None

    def edges(a,b):
        """The two edges between the ends a and b, each at steps+1 equal fractions of its length."""
        for side in (walk(a,b),walk(b,a)[::-1]):
            run,at,j = [0.],[],1
            for p,q in zip(side,side[1:]):
                run.append(run[-1]+math.dist(p,q))
            for k in range(steps+1):
                want = run[-1]*(end+(1-2*end)*k/steps)
                while j<len(run)-1 and run[j]<want-1e-9:
                    j += 1
                t = (want-run[j-1])/(run[j]-run[j-1]) if run[j]>run[j-1] else 0
                at.append([side[j-1][i]+t*(side[j][i]-side[j-1][i]) for i in (0,1)])
            yield at
    apart = lambda pair:max(math.dist(p,q) for p,q in zip(*pair))
    a,b = max(((i,j) for i in range(n) for j in range(i)),key=lambda ij:math.dist(ring[ij[0]],ring[ij[1]]))
    best = list(edges(a,b))
    if apart(best)>3*RIBBON:                    # the line turns back at an end (below the axis, where the sheet clips it): the vertices furthest apart are not its ends
        run = [0.]
        for k in range(n):
            run.append(run[-1]+math.dist(ring[k],ring[(k+1)%n]))
        across = lambda i:min(range(n),key=lambda j:abs((run[j]-run[i])%run[n]-half))
        best = min([best,*(list(edges(i,across(i))) for i in range(n))],key=apart)
    return [tuple((u+v)/2 for u,v in zip(p,q)) for p,q in zip(*best)]


def _centre(l):
    """The centre line of a curve drawn as the outline of its stroke (out along one
    edge, back along the other); any other polyline unchanged."""
    if len(l)<20 or l[0]!=l[-1]:
        return l
    x = [p[0] for p in l]
    lo,hi = x.index(min(x)),x.index(max(x))
    ring = l[:-1]
    n = len(ring)
    walk = lambda a,b:[ring[(a+k)%n] for k in range((b-a)%n+1)]
    sides = [sorted(walk(lo%n,hi%n)),sorted(walk(hi%n,lo%n))]
    xs = sorted({round(p[0],2) for p in sides[0]+sides[1]})
    def at(side,v):
        k = next((k for k,p in enumerate(side) if p[0]>=v),len(side)-1)
        (a,b),(c,d) = side[max(k-1,0)],side[k]
        return d if c==a else b+(d-b)*min(1,max(0,(v-a)/(c-a)))
    both = [(v,at(sides[0],v),at(sides[1],v)) for v in xs]
    gaps = sorted(abs(p-q) for _,p,q in both)
    if gaps[len(gaps)//2]>2.5:
        return l                # a real closed shape, not a stroke
    return [(v,(p+q)/2) for v,p,q in both]


def _clip(l,x0,y0,x1,y1):
    """The part of a polyline inside the frame, ending on the frame where the line crosses it."""
    ins = lambda p:x0<=p[0]<=x1 and y0<=p[1]<=y1
    out = []
    for k,p in enumerate(l):
        if k and ins(p)!=ins(l[k-1]):
            (a,b),(c,d) = (l[k-1],p) if ins(l[k-1]) else (p,l[k-1])
            t = min([1]+[(e-u)/(v-u) for u,v,lo,hi in ((a,c,x0,x1),(b,d,y0,y1)) if v!=u for e in (hi if v>u else lo,)])
            out.append((a+t*(c-a),b+t*(d-b)))
        if ins(p):
            out.append(p)
    return out


def _axis(labels,grid,lo,hi):
    """labels [(position, value)] -> (map position to value, 'linear' or 'log', residual) or None.

    A printed label sits only roughly beside its grid line, and on a log axis the 9 line is close
    enough to the 10 line to be taken for it. So each label keeps every line within reach, and a log
    scale is accepted only if the grid lines themselves fall on 1..9 times a power of ten.
    """
    near = {}
    for pos,val in labels:
        c = [g for g in grid if abs(g-pos)<0.02*(hi-lo)]
        if c and val not in near:
            near[val] = sorted(c,key=lambda g:abs(g-pos))
    if len(near)<3:
        return None
    best = None
    for kind,fn,inv in (('linear',lambda v:v,lambda u:u),('log',math.log10,lambda u:10**u)):
        if kind=='log' and min(near)<=0:
            continue
        first,last = min(near),max(near)
        for ga in near[first]:
            for gb in near[last]:
                if ga==gb:
                    continue
                k = (fn(last)-fn(first))/(gb-ga)
                pts = [(min(gs,key=lambda g:abs(fn(first)+k*(g-ga)-fn(v))),v) for v,gs in near.items()]
                n = len(pts)
                mx,mu = sum(p for p,_ in pts)/n,sum(fn(v) for _,v in pts)/n
                den = sum((p-mx)**2 for p,_ in pts)
                k = sum((p-mx)*(fn(v)-mu) for p,v in pts)/den if den else 0
                if not k:
                    continue
                span = abs(k*(hi-lo))
                res = max(abs(mu+k*(p-mx)-fn(v)) for p,v in pts)/span
                if kind=='log':
                    off = []
                    for g in grid:
                        u = (mu+k*(g-mx))%1
                        off.append(min(abs(u-math.log10(m)) for m in range(1,11))/span)
                    res = max(res,sorted(off)[int(0.9*(len(off)-1))])
                if best is None or res<best[2]-1e-9:
                    best = (lambda p,k=k,mx=mx,mu=mu,inv=inv:inv(mu+k*(p-mx)),kind,res)
    return best


def _by_crossing(items,vertices=False):
    """Group lines by the grid they belong to, for a sheet that gives every line its own transform.

    Straight lines that cross or touch form one grid; every other path joins the grid it overlaps most
    (a curve may run on past the frame, where the sheet clips it). vertices = True counts the path's points inside
    each grid instead, for curves that run on across the figure above."""
    box = lambda l:(min(p[0] for p in l),min(p[1] for p in l),max(p[0] for p in l),max(p[1] for p in l))
    grids,rest = [],[]              # grids: [boxes, items]
    for it in items:
        b = box(it[2])
        if not _straight(it[2]) or max(b[2]-b[0],b[3]-b[1])<20:
            rest.append((b,it))
            continue
        hit = [g for g in grids if any(b[0]<=c[2]+0.5 and c[0]<=b[2]+0.5 and b[1]<=c[3]+0.5 and c[1]<=b[3]+0.5 for c in g[0])]
        new = [[b],[it]]
        for g in hit:
            new = [new[0]+g[0],new[1]+g[1]]
            grids.remove(g)
        grids.append(new)
    grids = [(own,[f(b[k] for b in boxes) for k,f in enumerate((min,min,max,max))]) for boxes,own in grids if _has_grid(own)]
    for b,it in rest:
        if vertices:
            held = [(sum(e[0]-1<x<e[2]+1 and e[1]-1<y<e[3]+1 for x,y in it[2]),-(e[2]-e[0])*(e[3]-e[1]),k) for k,(_,e) in enumerate(grids)]
            if held and max(held)[0]:
                grids[max(held)[2]][0].append(it)
            continue
        share = [(min(b[2],e[2])-max(b[0],e[0])+1,min(b[3],e[3])-max(b[1],e[1])+1,own,(e[2]-e[0])*(e[3]-e[1])) for own,e in grids]
        share = [(w*h,own,area) for w,h,own,area in share if w>0 and h>0]
        if share:                       # a table border around the figure holds the curve as well: the smaller grid is the figure
            most = max(v[0] for v in share)
            min((v for v in share if v[0]>.97*most),key=lambda v:v[2])[1].append(it)
    return dict(enumerate(own for own,_ in grids))


def _undash(items,gap=4.):
    """Join straight horizontal or vertical strokes that continue each other over at most gap: a dashed grid."""
    rest,rows = [],defaultdict(list)
    for col,w,l in items:
        kind = _straight(l)
        if not kind:
            rest.append((col,w,l))
            continue
        k = kind=='v'
        along = [p[k] for p in l]
        rows[kind,round(l[0][not k]*4)].append((min(along),max(along),l[0][not k],col,w))
    for (kind,_),row in rows.items():
        run = None
        for a,b,at,col,w in sorted(row)+[(math.inf,)*2+(0,None,0)]:
            if run and a-run[1]<=gap:
                run[1] = max(run[1],b)
                continue
            if run:
                p,q = (run[2],run[0]),(run[2],run[1])
                rest.append((run[3],run[4],[p,q] if kind=='v' else [p[::-1],q[::-1]]))
            run = [a,b,at,col,w]
    return rest


def _has_grid(items):
    kinds = [_straight(l) for _,_,l in items]
    return kinds.count('h')>=3 and kinds.count('v')>=3


def _declared(ends,labels,grid,lo,hi):
    """An axis whose end values the caller read off the figure, in the form _axis returns, or None when
    the printed labels or a logarithmic grid contradict it. The residual is that of the median grid line."""
    kind,a,b = ends
    loose,kind = kind.endswith('!'),kind.rstrip('!')       # 'log!': powers printed as 10 and a raised digit
    fn,inv = (math.log10,lambda u:10**u) if kind=='log' else (lambda v:v,lambda u:u)
    k = (fn(b)-fn(a))/(hi-lo)
    to = lambda p:inv(fn(a)+k*(p-lo))
    off = sorted(abs(lo+(fn(v)-fn(a))/k-p)/(hi-lo) for p,v in labels if kind!='log' or v>0)
    if not loose and (len(off)>2 and off[len(off)//2]>0.03 or len(off)<3 and kind!='log'):
        return None
    if kind=='log':
        lines = sorted(min(abs((fn(a)+k*(g-lo))%1-math.log10(m)) for m in (1,1.5,*range(2,11)))/abs(fn(b)-fn(a)) for g in grid)
        tens = [lo+(e-fn(a))/k for e in range(math.ceil(min(fn(a),fn(b))-1e-9),math.floor(max(fn(a),fn(b))+1e-9)+1)]
        drawn = len(tens)>2 and all(min(abs(g-t) for g in grid)<0.006*(hi-lo) for t in tens)
        if lines[len(lines)//2]>0.006 and not drawn:
            return None
    return to,kind,lines[len(lines)//2] if kind=='log' else 0.


def figures(pdf,page,tol=FIT_TOL,crossing=False,ends=None,strokes=None,rules=False,ribbons=False,dashes=False):
    """The page's figures in reading order: title (the caption below), frame in page points, limits
    (axis values at the frame's left, right, bottom and top), traces and legend. tol accepts a sheet
    whose grid is drawn less exactly; the residual found is returned with each figure. crossing groups
    lines by the grid they touch from the start, for a sheet that draws a whole page under one transform; crossing = 'vertices'
    gives a curve to the grid that holds most of its points, for curves that run on across the figure above.
    ends = {caption regex or (page, x, y) inside the frame, in points: ((kind, left, right), (kind, bottom, top))} declares the axis ends of a figure
    whose labels sit too far off their grid lines to be fitted; labels and grid still have to agree.
    strokes = width returns every other stroke at least that wide as it is, however short, for a sheet
    that draws a curve as separate dashes (figcurves.chains joins them).
    rules = True takes thin filled rectangles for grid lines. ribbons = True returns only the curves drawn as
    filled outlines, piece by piece (figcurves.chains joins them). dashes = True joins the pieces of a dashed grid first."""
    if ribbons:
        strokes = RIBBON
    svg = _tool('pdftocairo','-svg','-f',str(page),'-l',str(page),pdf,'-')
    words = list(_words(pdf,page))
    groups = defaultdict(list)
    for g,col,w,ls in _paths(svg,rules,ribbons):
        groups[g].extend((col,w,_thin(l)) for l in ls)
    if dashes:
        groups = {0:_undash([it for i in groups.values() for it in i])}
        crossing = True
    if crossing or not any(_has_grid(i) for i in groups.values()):
        groups = _by_crossing([it for i in groups.values() for it in i],crossing=='vertices')
    out = []
    for g,items in groups.items():
        hs = [l for _,_,l in items if _straight(l)=='h']
        vs = [l for _,_,l in items if _straight(l)=='v']
        if not _has_grid(items):
            continue
        # the frame: the extent shared by the longest grid lines
        width = max(abs(l[-1][0]-l[0][0]) for l in hs)
        height = max(abs(l[-1][1]-l[0][1]) for l in vs)
        gh = [l for l in hs if abs(l[-1][0]-l[0][0])>0.97*width]
        gv = [l for l in vs if abs(l[-1][1]-l[0][1])>0.97*height]
        if not gh or not gv:            # only closed flat shapes, no grid line
            continue
        x0,x1 = min(min(p[0] for p in l) for l in gh),max(max(p[0] for p in l) for l in gh)
        y0,y1 = min(min(p[1] for p in l) for l in gv),max(max(p[1] for p in l) for l in gv)
        if x1-x0<40 or y1-y0<40:
            continue
        gx = sorted({round(l[0][0],2) for l in vs if abs(l[-1][1]-l[0][1])>0.3*height}|{x0,x1})
        gy = sorted({round(l[0][1],2) for l in hs if abs(l[-1][0]-l[0][0])>0.3*width}|{y0,y1})
        val = lambda t:float(t.rstrip('%').replace('–','-').replace('−','-'))
        lx = [(x,val(t)) for x,y,t,_,_ in words if NUM.fullmatch(t.rstrip('%')) and x0-6<x<x1+6 and y1<y<y1+12]
        lx = lx or [(x,val(t)) for x,y,t,_,_ in words if NUM.fullmatch(t.rstrip('%')) and x0-6<x<x1+6 and y1<y<y1+18]
        ly = [(y,val(t)) for x,y,t,_,r in words if NUM.fullmatch(t.rstrip('%')) and y0-6<y<y1+6 and x0-26<x and r<x0+1]
        title = ' '.join(t for x,y,t,_,_ in words if x0-30<x<x1+30 and y1+30<y<y1+62)
        fig = dict(title=title,frame=(x0,y0,x1,y1),traces=[],legend=[])
        ax,ay = _axis(lx,gx,x0,x1),_axis(ly,gy,y0,y1)
        said = next((e for r,e in (ends or {}).items() if (r[0]==page and x0<r[1]<x1 and y0<r[2]<y1 if isinstance(r,tuple) else re.search(r,title))),None)
        if said:
            ax = _declared(said[0],lx,gx,x0,x1)
            ay = _declared((said[1][0],said[1][2],said[1][1]),ly,gy,y0,y1)
        if not ax or not ay or not said and max(ax[2],ay[2])>tol:
            fig['error'] = f'axes: x {ax and ax[1:]}, y {ay and ay[1:]}, labels {len(lx)}, {len(ly)}'
            out.append(fig)
            continue
        fig.update(x=ax[1],y=ay[1],residual=max(ax[2],ay[2]),limits=(ax[0](x0),ax[0](x1),ay[0](y1),ay[0](y0)))
        for col,w,l in items:
            if strokes:
                q = _clip(l,x0-.3,y0-.3,x1+.3,y1+.3) if (w==RIBBON if ribbons else w>=strokes) else []
                if len(q)>1 and not (_straight(l) and max(abs(l[-1][0]-l[0][0])/(x1-x0),abs(l[-1][1]-l[0][1])/(y1-y0))>.2):
                    fig['traces'].append(dict(colour=col,width=round(w,2),points=[(ax[0](x),ay[0](y)) for x,y in q]))
                continue
            if _straight(l):
                n = abs(l[-1][0]-l[0][0])
                if _straight(l)=='h' and 3<n<0.2*(x1-x0):
                    y,right = l[0][1],max(p[0] for p in l)
                    near = sorted((x,t) for x,yy,t,left,_ in words if abs(yy-y)<4.2 and right<left+1<right+75)
                    if near:
                        fig['legend'].append((col,' '.join(t for _,t in near)))
                    continue
                if n<0.9*(x1-x0) or len(l)<3:
                    continue
            if max(p[0] for p in l)-min(p[0] for p in l)<0.03*(x1-x0) and max(p[1] for p in l)-min(p[1] for p in l)<0.03*(y1-y0):
                continue
            if len(l)==5 and l[0]==l[-1] and all(abs(a[0]-b[0])<0.05 or abs(a[1]-b[1])<0.05 for a,b in zip(l,l[1:])):
                continue        # the frame or a legend box
            l = _centre(l)
            eps = 0.3
            pts = [(ax[0](x),ay[0](y)) for x,y in _clip(l,x0-eps,y0-eps,x1+eps,y1+eps)]
            if len(pts)>2:
                fig['traces'].append(dict(colour=col,width=round(w,2),points=pts))
        out.append(fig)
    return sorted(out,key=lambda f:(round(f['frame'][1]/40),f['frame'][0]))


GATE = re.compile(r'V\s*_?\s*\(?GS|gate.{0,12}(?:source|drive|voltage)',re.I)
DRAIN = re.compile(r'\b[I|l]\s*_?\s*\(?DS?\b|drain.{0,10}current|\bAmp(?:ere)?s?\b|[(\[/,]\s*A\s*[)\]]?(?!\w)',re.I)


def quantity(title):
    """What a printed axis title of an on-resistance figure names: 'gate voltage', 'drain current', or None where it says neither or both."""
    v,i = GATE.search(title),DRAIN.search(title)
    return 'gate voltage' if v and not i else 'drain current' if i and not v else None


def x_title(pdf,page,frame):
    """The words printed under the numbers of a figure's horizontal axis, nearest line first ('' where the text layer has none)."""
    x0,_,x1,y1 = frame
    rows = {}
    for x,y,t,_,_ in sorted(_words(pdf,page)):
        if x0-10<x<x1+10 and y1<y<y1+30 and not NUM.fullmatch(t.rstrip('%')):
            rows.setdefault(next((k for k in rows if abs(k-y)<4),y),[]).append(t)
    return next((t for _,ws in sorted(rows.items()) if quantity(t := ' '.join(ws))),' '.join(t for _,ws in sorted(rows.items()) for t in ws))


def sample(points,xs,logx=False,logy=False):
    """The trace at the given x (inside its range), as [x, y] rows; x must be monotonic along the trace."""
    pts = sorted(set(points))
    fx = math.log10 if logx else (lambda v:v)
    out = []
    for x in xs:
        if not pts[0][0]-1e-9<=x<=pts[-1][0]+1e-9:
            continue
        j = next((k for k in range(1,len(pts)) if pts[k][0]>=x),len(pts)-1)
        (a,b),(c,d) = pts[j-1],pts[j]
        t = 0 if c==a else (fx(x)-fx(a))/(fx(c)-fx(a)) if a>0 or not logx else (x-a)/(c-a)
        out.append([x,10**(math.log10(b)+t*(math.log10(d)-math.log10(b))) if logy else b+t*(d-b)])
    return out


def main(argv):
    for f in figures(argv[1],int(argv[2]),crossing='--crossing' in argv):
        print('==',f['title'][:110],'|',f.get('error') or f"x {f['x']}, y {f['y']}, axis residual {f['residual']:.2%}")
        for c,t in f['legend']:
            print('   legend',c,t)
        for t in f['traces']:
            p = t['points']
            print(f"   trace {t['colour']} w{t['width']} n={len(p)} ({p[0][0]:.4g}, {p[0][1]:.4g}) .. ({p[-1][0]:.4g}, {p[-1][1]:.4g})")


if __name__=='__main__':
    main(sys.argv)
