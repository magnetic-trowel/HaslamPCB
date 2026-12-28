# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Axis ends of vector figures without grid lines, read from the printed axis numbers.

    python figends.py FILE.pdf PAGES

figvec.figures fits an axis to its grid lines. Sheets that draw ticks only, or a sparse grid, need the values at the ends of the frame
(`ends`). They are taken from the numbers beside the frame: at least four must lie on one line (or on one line of their logarithms), and
the value at each end of the frame must itself be a printed number, so nothing is extrapolated. The output is the `ends` option of
partgen_fet.add_curves; what does not meet this is left out and the figure stays unread.
"""
import itertools
import math
import re

import fettable
import figvec


def scale(labels,lo,hi):
    """('linear' or 'log', value at lo, value at hi) or None. labels: [(position, value)]"""
    best = None
    for kind,fn in (('linear',lambda v:v),('log',lambda v:math.log10(v) if v>0 else None)):
        pts = [(p,fn(v),v) for p,v in labels if fn(v) is not None]
        for a,b in itertools.combinations(pts,2):
            if abs(a[0]-b[0])<.3*(hi-lo) or a[1]==b[1]:
                continue
            k = (b[1]-a[1])/(b[0]-a[0])
            at = lambda p:a[1]+k*(p-a[0])
            on = [q for q in pts if abs(at(q[0])-q[1])<.02*abs(k*(hi-lo))]
            if len({q[2] for q in on})<max(4,.8*len(pts)):
                continue
            err = sum(abs(at(q[0])-q[1]) for q in on)/len(on)/abs(k*(hi-lo))
            ends = [min(on,key=lambda q:abs(at(e)-q[1])) for e in (lo,hi)]
            if any(abs(at(e)-q[1])>.025*abs(k*(hi-lo)) for e,q in zip((lo,hi),ends)) or ends[0][2]==ends[1][2]:
                continue
            if best is None or (len(on),-err)>best[0]:
                best = (len(on),-err),(kind,ends[0][2],ends[1][2])
    return best and best[1]


def tenfold(labels,lo,hi):
    """('log!', value at lo, value at hi) from at least three powers of ten on one logarithmic line, a power at each end of the frame."""
    if len({v for _,v in labels})<3:
        return None
    pts = sorted(labels)
    k = (math.log10(pts[-1][1])-math.log10(pts[0][1]))/(pts[-1][0]-pts[0][0])
    off = [abs(math.log10(pts[0][1])+k*(p-pts[0][0])-math.log10(v)) for p,v in pts]
    if not k or max(off)>.15:
        return None
    at = lambda e:min(pts,key=lambda q:abs(q[0]-e))
    a,b = at(lo),at(hi)
    if a[1]==b[1] or max(abs(a[0]-lo),abs(b[0]-hi))>.09*(hi-lo) or abs(abs(math.log10(b[1]/a[1]))-abs(k)*(hi-lo))>.2:
        return None
    return 'log!',a[1],b[1]


def powers(words):
    """[(x, y, value)] of the powers of ten in fettable words: 10 or -10 with a small raised integer behind it; a lone 1 or 10 counts too."""
    out = []
    for w in words:
        if w[4].lstrip('-') not in ('10','1'):
            continue
        h = w[3]-w[1]
        up = next((v[4] for v in words if v is not w and re.fullmatch(r'-?\d',v[4]) and -1.5<v[0]-w[2]<4 and v[1]<w[1]+.35*h and v[3]>w[1]-.3*h and v[3]<w[3]-.05*h),None) if w[4].lstrip('-')=='10' else '0'
        if any(v is not w and v[4].lstrip('-')=='10' and w[4].lstrip('-')=='1' and -1.5<w[0]-v[2]<4 and w[1]<v[1]+.35*h for v in words):
            continue                               # this 1 is the raised digit of a 10
        n = int(up) if up is not None else 1
        out.append(((w[0]+w[2])/2,(w[1]+w[3])/2,10.**n))
    return out


def ends(pdf,pages,raised=False,**options):
    out = {}
    for page in pages:
        words = list(figvec._words(str(pdf),page))
        tens = powers(fettable.words(str(pdf),page)) if raised else []
        for g in figvec.figures(str(pdf),page,**options):
            if 'limits' in g:
                continue
            x0,y0,x1,y1 = g['frame']
            number = lambda t:float(t.replace('–','-').replace('−','-'))
            lx = []
            for depth in (12,18,24):
                lx = lx or [(x,number(t)) for x,y,t,_,_ in words if figvec.NUM.fullmatch(t) and x0-8<x<x1+8 and y1<y<y1+depth]
            ly = [(y,number(t)) for x,y,t,_,r in words if figvec.NUM.fullmatch(t) and y0-8<y<y1+8 and x0-32<x and r<x0+1]
            a,b = scale(lx,x0,x1),scale(ly,y0,y1)
            lx = [(x,v) for x,y,v in tens if x0-8<x<x1+12 and y1+4<=y<y1+18]
            ly = [(y,v) for x,y,v in tens if y0-8<y<y1+4 and x0-32<x<x0+1]
            a,b = a or tenfold(lx,x0,x1),b or tenfold(ly,y0,y1)
            if a and b:
                out[page,round((x0+x1)/2,1),round((y0+y1)/2,1)] = a,(b[0],b[2],b[1])
    return out


if __name__=='__main__':
    import sys
    print(ends(sys.argv[1],[int(p) for p in sys.argv[2].split(',')]))
