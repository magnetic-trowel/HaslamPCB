# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Coloured curves over a grid, read from a picture (data sheets whose figures are bitmaps, not drawings).

`grid_box` finds the frame as the outermost grid lines near where the printed axis labels say it is, and checks both axes by their grid lines. `follow` reads one curve by its colour, column by column, so that grid lines and other curves under it do not pull the reading:
a colour is compared by its hue after the grey part of a pixel is taken away. Positions are picture elements, y downwards.
"""
import math
import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image


def render(pdf,page,dpi):
    """A page as an array [row, column, rgb] of floats 0 to 255."""
    with tempfile.TemporaryDirectory() as t:
        subprocess.run(['pdftoppm','-r',str(dpi),'-png','-singlefile','-f',str(page),'-l',str(page),str(pdf),t+'/p'],check=True,capture_output=True)
        return np.array(Image.open(Path(t)/'p.png').convert('RGB')).astype(float)


def peaks(v,least):
    """Centres of the maxima of a profile that stand at least `least` above the valleys beside them."""
    out,rising,low,top,at = [],True,0.,-1e9,0          # the profile is taken to start and end in a valley
    v = np.concatenate([v,[0.]])
    for i,h in enumerate(v):
        if rising:
            if h>top:
                top,at = h,i
            elif h<top-least and top>=low+least:
                near = np.arange(max(0,at-3),min(len(v),at+4))
                w = np.clip(v[near]-(top-least),0,None)
                out.append(float((near*w).sum()/w.sum()))
                rising,low = False,h
        elif h<low:
            low = h
        elif h>low+least:
            rising,top,at = True,h,i
    return out


def lines(v,lo,hi,base,share,least):
    """[(position, height)] of the grid lines in profile v between lo and hi, those that stand out by `share` of the strongest there."""
    s = max(0,int(lo))
    w = v[s:int(hi)+1]-base
    if not len(w) or w.max()<=least:
        return []
    return [(q+s,float(w[max(0,int(round(q))-1):int(round(q))+2].max())) for q in peaks(np.clip(w,0,None),max(least,share*w.max()))]


def pictures(pdf,page):
    """(left, top, right, bottom) in points of every bitmap on a page."""
    svg = subprocess.run(['pdftocairo','-svg','-f',str(page),'-l',str(page),str(pdf),'-'],check=True,capture_output=True).stdout.decode()
    size = {m[1]:(float(m[2]),float(m[3])) for m in re.finditer(r'<image id="([^"]+)"[^>]*? width="([\d.]+)" height="([\d.]+)"',svg)}
    out = []
    for m in re.finditer(r'<use xlink:href="#([^"]+)" transform="matrix\(([^)]*)\)"',svg):
        if m[1] in size:
            (w,h),(sx,b,c,sy,x,y) = size[m[1]],(float(v) for v in m[2].split(','))
            if not b and not c:
                out.append((x,y,x+sx*w,y+sy*h))
    return out


def grid_box(a,picture,xs,inner,outer=6,share=.15,least=14.):
    """(left, top, right, bottom) of the grid in a bitmap whose edges are given: lines from `outer` elements outside each edge to `inner` inside.
    Top and bottom are the outermost lines; left and right are the pair of lines that puts the fractions xs of a logarithmic scale on the darkest
    columns, the wider pair where two do equally well."""
    x0,y0,x1,y1 = picture
    dark = 255-a.mean(2)
    col = np.median(dark[int(y0+inner):int(y1-inner)],0)
    row = np.median(dark[:,int(x0+inner):int(x1-inner)],1)
    w = np.max([np.roll(col,k) for k in (-1,0,1)],0)
    w,xs = np.minimum(w,np.percentile(w[int(x0+inner):int(x1-inner)],85)),np.array(xs)
    ends = []
    for v,lo,hi in ((col,x0,x1),(row,y0,y1)):
        base = np.percentile(v[int(lo+inner):int(hi-inner)],15)
        A,B = lines(v,lo-outer,lo+inner,base,share,least),lines(v,hi-inner,hi+outer,base,share,least)
        if not A or not B:
            raise ValueError(f'no frame line near {lo:.0f} or {hi:.0f}')
        ends.append(([q[0] for q in A],[q[0] for q in B]))
    fit = lambda p,q:float(w[np.clip(np.round(p+xs*(q-p)).astype(int),0,len(w)-1)].mean())
    pairs = [(fit(p,q),q-p,p,q) for p in ends[0][0] for q in ends[0][1]]
    top = max(pairs)[0]
    _,_,left,right = max((q for q in pairs if q[0]>=.95*top),key=lambda q:q[1])
    return left,ends[1][0][0],right,ends[1][1][-1]


def grid_fit(a,box,xs,ys):
    """How well grid lines lie at the fractions xs and ys (from the bottom) of the frame: the darkness there over the best that a small shift or
    stretch gives, for x and for y. 1 is perfect; below about .7 the axis is not what the labels say, or the frame is not the frame."""
    x0,y0,x1,y1 = box
    dark = 255-a.mean(2)
    out = []
    for v,p,q,at in ((np.median(dark[int(y0)+4:int(y1)-4],0),x0,x1,np.array(xs)),(np.median(dark[:,int(x0)+4:int(x1)-4],1),y0,y1,1-np.array(ys))):
        w = np.max([np.roll(v,k) for k in (-1,0,1)],0)-np.percentile(v[int(p):int(q)],15)
        dense = lambda p,q:float(w[np.clip(np.round(p+at*(q-p)).astype(int),0,len(w)-1)].mean())
        out.append(dense(p,q)/max(1e-9,max(dense(p+i,q+j) for i in range(-9,10,3) for j in range(-9,10,3))))
    return out


def log_ticks(lo,hi):
    """Fractions of a logarithmic axis from lo to hi at which its grid has lines."""
    v = [d*10.**k for k in range(math.floor(math.log10(lo)),math.ceil(math.log10(hi))+1) for d in range(1,10)]
    return [math.log(x/lo)/math.log(hi/lo) for x in v if lo*.9999<=x<=hi*1.0001]


def chroma(a):
    """The colour of each element without its grey part, as a 2-vector, and its size."""
    r,g,b = a[...,0],a[...,1],a[...,2]
    u,v = r-(g+b)/2,(g-b)*math.sqrt(3)/2
    return u,v,np.hypot(u,v)


def follow(a,box,colour,others=(),least=30.,near=.93,jump=.04,bend=8.,skip=(),taken=(),gap=60):
    """[(x, y)] in fractions of the frame (y upwards) of the curve of that colour.

    colour, others: rgb of this curve and of the other ones; an element belongs to the nearest hue (and, for equal hues, brightness).
    least = smallest colour strength, near = cosine of the hue that still counts, jump = largest step from column to column as a share of the
    height, bend = cost of an element off the direction so far, skip = boxes (left, top, right, bottom) in elements that hide the curve (the legend),
    taken = curves of the same hue already read, whose elements are left out, gap = most columns without ink inside the curve.
    """
    x0,y0,x1,y1 = box
    c0,c1,r0,r1 = int(math.ceil(x0))+1,int(x1)-1,int(math.ceil(y0))-2,int(y1)+3
    p = a[r0:r1,c0:c1]
    u,v,s = chroma(p)
    cu,cv,cs = (float(k[0]) for k in chroma(np.array([colour],float)))
    cos = (u*cu+v*cv)/np.maximum(s*cs,1e-9)
    mine = (cos>near)&(s>least)
    for o in others:
        ou,ov,os_ = (float(k[0]) for k in chroma(np.array([o],float)))
        if os_<20:
            continue
        ocos = (u*ou+v*ov)/np.maximum(s*os_,1e-9)
        same = cu*ou+cv*ov>.97*cs*os_
        mine &= (np.hypot(u-cu,v-cv)<=np.hypot(u-ou,v-ov)) if same else (cos>=ocos)
    for l,t,r,b in skip:
        mine[max(0,int(t)-r0):max(0,int(b)-r0),max(0,int(l)-c0):max(0,int(r)-c0)] = False
    h = y1-y0
    for t in taken:                                     # the ink of a curve read before: the whole run it lies in
        f,v = np.array(t).T
        for i in range(max(0,int(f[0]*(x1-x0)+x0-c0)),min(mine.shape[1],int(f[-1]*(x1-x0)+x0-c0)+2)):
            j = int(round(y1-float(np.interp((i+c0-x0)/(x1-x0),f,v))*h-r0))
            if 0<=j<mine.shape[0]:
                lo,hi = max(0,j-2),min(mine.shape[0]-1,j+2)
                while lo>0 and j-lo<9 and mine[lo-1,i]:
                    lo -= 1
                while hi<mine.shape[0]-1 and hi-j<9 and mine[hi+1,i]:
                    hi += 1
                mine[max(0,lo-1):hi+2,i] = False
    cand = []
    for i in range(mine.shape[1]):
        w = np.where(mine[:,i],s[:,i],0)
        runs,j = [],0
        while j<len(w):
            if w[j]>0:
                k = j
                while k<len(w) and w[k]>0:
                    k += 1
                t = w[j:k]
                runs.append((float((np.arange(j,k)*t).sum()/t.sum()),float(t.sum()),k-j))
                j = k
            else:
                j += 1
        cand.append(runs)
    # best path: strong runs that continue the direction of the last ones; columns without a run cost a little
    miss = 40.
    states = []                                         # per column [(row, total, previous, slope)]
    for i,runs in enumerate(cand):
        now = []
        for q,w,n in runs:
            top,prev,slope = -miss*min(i,60),None,0.
            for d in range(1,min(i,gap)+1):
                for m,(q2,total,_,s2) in enumerate(states[i-d]):
                    off = abs(q-q2-s2*d)
                    if off>4+.6*d or abs(q-q2)>jump*h*d+4:
                        continue
                    t = total-miss*(d-1)-bend*off/math.sqrt(d)
                    if t>top:
                        top,prev,slope = t,(i-d,m),(s2*3+(q-q2)/d)/4
            now.append((q,top+min(w,400.),prev,slope))
        states.append(now)
    ends = [(t[1]-miss*min(len(states)-1-i,60),i,m) for i,l in enumerate(states) for m,t in enumerate(l)]
    if not ends:
        return []
    _,i,m = max(ends)
    path = []
    while True:
        q,_,prev,_ = states[i][m]
        path.append(((i+c0-x0)/(x1-x0),(y1-(q+r0))/h))
        if prev is None:
            break
        i,m = prev
    return path[::-1]


def hue_groups(colours):
    """Keys of {key: rgb} whose hues cannot be told apart in a picture, as lists in the order given; greys and black are left out. Nearly equal
    hues count as one only when they are also about equally bright, so blue and navy are one group and blue and sky blue are two."""
    out = []
    for k,c in colours.items():
        u,v,s = (float(q[0]) for q in chroma(np.array([c],float)))
        if s<30:
            continue
        for g in out:
            cos = (u*g[0]+v*g[1])/s
            if cos>.94 or cos>.84 and abs(float(np.mean(c))-g[3])<65:
                g[2].append(k)
                break
        else:
            out.append((u/s,v/s,[k],float(np.mean(c))))
    return [g[2] for g in out]


def smooth(path,width):
    """Local straight-line fits over +-width of the frame: a reading at every column that has neighbours on both sides or is an end."""
    x,y = np.array(path).T
    out = []
    for c in x:
        near = np.abs(x-c)<=width
        if near.sum()<4:
            out.append((float(c),float(y[near].mean())))
            continue
        for _ in range(2):
            k = np.polyfit(x[near]-c,y[near],2 if near.sum()>6 else 1)
            off = np.abs(np.polyval(k,x-c)-y)
            keep = near&(off<=max(.004,2.5*np.median(off[near])))
            if keep.sum()<4:
                break
            near = keep
        out.append((float(c),float(k[-1])))
    return out


def unkinked(path,span=.03,bend=.08):
    """The longest piece of a smoothed path without a kink: at each point the straight lines over `span` of the frame before and after it must
    meet the point within `bend` of the height of each other's prediction half a span on."""
    x,y = np.array(path).T
    cut = [0]
    for i in range(1,len(x)):
        l,r = (x>=x[i]-span)&(x<x[i]),(x>x[i])&(x<=x[i]+span)
        if x[i]-x[i-1]>span:
            cut.append(i)
        elif l.sum()>4 and r.sum()>4:
            a,b = np.polyfit(x[l]-x[i],y[l],1),np.polyfit(x[r]-x[i],y[r],1)
            if abs(a[1]-b[1])>bend/2:
                cut.append(i)
    cut.append(len(x))
    a,b = max(zip(cut,cut[1:]),key=lambda p:p[1]-p[0])
    return path[a:b]


def widest_gap(path):
    return max((b[0]-a[0] for a,b in zip(path,path[1:])),default=1.)
