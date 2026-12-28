# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the simulation plots of KEMET specification sheets: 640 x 480 pictures drawn by one program with one font.

`read(png)` finds the axes by their tick marks and labels (each character is one of the pixel patterns in GLYPHS; an unknown one is an
error, never a guess), and the curves by colour. Checked against the K-SIM data in the records of T491X476K035AT and C1206C106K3RACAUTO
(test_ksimplot.py).
"""
import re

import numpy as np

GLYPHS = {       # (height, width, pixels as one number, first pixel highest): character
    (10,7,0x1f62c70e1c3878931c):'0',
    (2,2,0xd):'.',
    (10,5,0x38421084211df):'1',
    (1,1,0x1):'.',
    (11,6,0x20c30c72d38f36ce1):'k',
    (10,10,0xe1f87e3f4bd2f73ccf33c0f02):'M',
    (2,3,0x3f):'-',
    (11,7,0x61f62c78f1e3c78db3c):'0',
    (10,9,0xfc80c04021d0fc1e0d8c7c):'G',
    (10,7,0x3f60c1f0302060a37c):'5',
    (2,2,0xf):'.',
    (10,6,0xfc10410c6318c3f):'2',
    (10,7,0x70e2cd9346fe18304):'4',
    (10,7,0x1f20c1f3b63c78db1c):'6',
    (8,11,0xfdddef18e31c638c718e21):'m',
    (10,7,0x1f62c699e62870f33c):'8',
    (8,11,0xb9d9cf18e21c4388710c21):'m',
    (11,6,0x18fa28e38e38e3dbc):'0',
    (11,7,0x23c0810204081021f3f):'1',
    (10,7,0x3f020418e02060e37c):'3',
    (2,2,0xb):'.',
    (11,6,0x8e08208208208fbf):'1',
    (11,7,0x1fbbe3c78f1f6fd83040):'p',
    (11,8,0xc6c6c6c6c6c6eeffc0c080):'µ',
    (8,7,0xfddb1e3c78f1e3):'n',
    (10,6,0xfc10c218610c208):'7',
    (10,7,0x1f62870f1bf0608338):'9',
    (10,4,0xc4444444ef):'1',
}
PREFIX = {'p':1e-12,'n':1e-9,'µ':1e-6,'m':1e-3,'k':1e3,'M':1e6,'G':1e9,'':1.}
DARK,LIGHT = np.array([41,60,130]),np.array([125,147,198])       # impedance (or the only curve), ESR
LEFT,RIGHT,TOP,BOTTOM = 80,560,35,430                            # the frame
HIDDEN = 4                                                       # pixels between the middles of the two lines, at most, where less than 3 pixels of the lower one show (3.8 found)
LEGEND = (84,223,362,427)                                        # x and y of the box that lightens what lies under it
DARK_UNDER,LIGHT_UNDER = np.array([126,137,179]),np.array([176,190,220])


def label(bitmap):
    """(value, middle x) of the numbers in a row of pixels: characters closer than 12 pixels belong together."""
    cols,out,start = bitmap.any(0),[],None
    chars = []
    for x in range(len(cols)+1):
        on = x<len(cols) and cols[x]
        if on and start is None:
            start = x
        if not on and start is not None:
            g = bitmap[:,start:x]
            rows = np.where(g.any(1))[0]
            g = g[rows[0]:rows[-1]+1]
            key = (*g.shape,int(''.join('1' if b else '0' for b in g.ravel()),2))
            if key not in GLYPHS:
                raise ValueError(f'unknown character {key}')
            chars.append((start,x,GLYPHS[key]))
            start = None
    for c in chars:
        if out and c[0]-out[-1][-1][1]<12:
            out[-1].append(c)
        else:
            out.append([c])
    res = []
    for word in out:
        text = ''.join(c for _,_,c in word)
        numbers = list(re.finditer(r'-?\d+(?:\.\d)?[pnµmkMG]?',text))         # each has one decimal: two that nearly touch are told apart
        if ''.join(m[0] for m in numbers)!=text:
            raise ValueError(f'label {text}')
        for m in numbers:
            unit = m[0][-1] if m[0][-1] in PREFIX else ''
            res.append((float(m[0][:len(m[0])-len(unit)])*PREFIX[unit],(word[m.start()][0]+word[m.end()-1][1]-1)/2))
    return res


def fit(ticks,labels,log,what):
    """Axis (a, b) with value = a + b pixel (of log10 when log) from the tick marks nearest to the labels."""
    pairs = []
    for v,p in labels:
        t = min(ticks,key=lambda q:abs(q-p))
        if abs(t-p)<=4:
            pairs.append((t,np.log10(v) if log else v))
        elif len(labels)<5:                                 # among many labels one may have lost its mark under a line that runs along the axis
            raise ValueError(f'{what}: no tick at the label {v:g}')
    if len(labels)-len(pairs)>1:
        raise ValueError(f'{what}: {len(labels)-len(pairs)} labels without a tick')
    if len(pairs)==1 and log:                               # one power of ten on the axis: the marks at 2, 3 ... and 9, 8 ... times it give the scale
        (p0,v0), = pairs
        if abs(v0-round(v0))>1e-9:
            raise ValueError(f'{what}: one label, not a power of ten')
        up = 1 if what[0]=='x' else -1
        marks = sorted(up*(t-p0) for t in ticks)
        away = [(d,np.log10(i+2)) for i,d in enumerate([d for d in marks if d>0][:9])]
        away += [(d,np.log10(9-i)-1) for i,d in enumerate([d for d in marks if d<0][::-1][:9])]
        if len(away)<2:                                      # with two marks the straight line through the label and both, below, is the test
            raise ValueError(f'{what}: one label and {len(away)} marks')
        pairs += [(p0+up*d,v0+q) for d,q in away]
    if len(pairs)<2:
        raise ValueError(f'{what}: fewer than two labels')
    p,v = np.array(pairs,float).T
    b,a = np.polyfit(p,v,1)
    if not log and np.abs((v-a)/b-p).max()>.8 and len(p)>=4:    # steps finer than the one decimal of the labels: -0.0, -0.1, -0.1, -0.2 stand for multiples of 0.05
        p,v = p[np.argsort(p)],v[np.argsort(p)]
        k = np.arange(len(p))*np.sign(v[-1]-v[0])
        steps = [(s,o) for s in (.01,.02,.025,.05) for o in range(round(v[0]/s)-9,round(v[0]/s)+10) if np.abs((o+k)*s-v).max()<.0501]
        if len(steps)==1 and np.ptp(np.diff(p))<=2:
            v = (steps[0][1]+k)*steps[0][0]
            b,a = np.polyfit(p,v,1)
    if np.abs((v-a)/b-p).max()>.8:
        raise ValueError(f'{what}: the labels are not on a {"logarithmic" if log else "linear"} axis')
    return a,b


def axes(im,logx,logy):
    grey = im.mean(2)
    band = grey[:,14:73]<140
    on,rows,start = band.any(1),[],None
    for y in range(28,441):
        if on[y] and start is None:
            start = y
        if not on[y] and start is not None:
            if y-start>=6:
                rows.append((start,y))
            start = None
    left = []
    for y0,y1 in rows:
        (v,_), = label(grey[y0:y1,14:73]<140)
        left.append((v,(y0+y1-1)/2))
    bottom = [(v,x+50) for v,x in label(grey[438:454,50:600]<140)]
    y = [fit(np.where(grey[28:437,c]<100)[0]+28,left,logy,'y axis') for c in ((77,563) if logy else (77,))]      # the ESR axis is drawn a pixel off
    return fit(np.where(grey[433,60:600]<100)[0]+60,bottom,logx,'x axis'),y


def centres(mask):
    """{column: middle row of the curve}, for columns with one unbroken run of its pixels."""
    out = {}
    for x in range(LEFT+1,RIGHT):
        y = np.where(mask[:,x])[0]
        if len(y) and y[-1]-y[0]<40+len(y):
            out[x] = (y[0]+y[-1])/2
    return out


def read(im,kind):
    """Curves of a plot (array height x width x 3): {'dark': (x, y), 'light': (x, y)} and the reading error of y, relative when logarithmic.

    kind is 'impedance' (both axes logarithmic, ESR light) or 'change' (both linear, one curve). The impedance line is drawn over the ESR
    line. Where that leaves less than 3 pixels of the ESR line, or the letters of the legend cover it, it has no points. 'hidden' lists the
    first kind: (x from, x to, factor) of each run, from the last to the next point of the ESR line; between them the ESR is at most |Z| and
    at least |Z| divided by the factor (HIDDEN pixels). 'dip' is None or, where the dip of |Z| at resonance is narrower than its line, the last
    x before and the first behind the columns that show both flanks at once: the |Z| read between them is none.
    """
    if im.shape[:2]!=(480,640):
        raise ValueError('not a plot of 640 x 480')
    im = im[...,:3].astype(int)
    log = kind=='impedance'
    (ax,bx),scale = axes(im,log,log)
    by = scale[0][1]
    frame = np.zeros(im.shape[:2],bool)
    frame[TOP-1:BOTTOM+2,LEFT:RIGHT+1] = True
    near = lambda c:(np.abs(im-c).max(2)<12)&frame
    to = lambda c,s:tuple(np.array(v) for v in zip(*((ax+bx*x,s[0]+s[1]*y) for x,y in sorted(c.items()))))
    if not log:
        only = centres(near(DARK))
        if len(only)<2:
            raise ValueError('no curve')
        return dict(dark=to(only,scale[0])),abs(by)
    x0,x1,y0,y1 = LEGEND
    over,pale = near(DARK),near(LIGHT)
    box = np.zeros_like(frame)
    box[y0:y1+1,x0:x1+1] = True
    for m,c in ((over,DARK_UNDER),(pale,LIGHT_UNDER)):
        m[378:412,92:118] = False                           # the two samples of the legend
        m |= (np.abs(im-c).max(2)<6)&box
    letter = box&(im.max(2)<175)
    dark,light = centres(over),centres(pale)
    for m,c in ((over,dark),(pale,light)):                  # a letter of the legend on the line or against it covers an unknown part of it
        for x in [x for x in c if x0<=x<=x1]:
            y = np.where(m[:,x])[0]
            if letter[max(y[0]-1,0):y[-1]+2,x].any():
                del c[x]
    edge = {x:np.where(pale[:,x])[0] for x in light}
    for x,y in edge.items():                                # partly under the impedance line: count from the free edge
        below,above = over[y[0]-2:y[0],x].any(),over[y[-1]+1:y[-1]+3,x].any()
        if not below and not above:
            continue
        if len(y)<3:                                        # too little, or only the softened edge of the impedance line
            del light[x]
            continue
        k = -1 if below else 0
        beside = [q for q in range(x-4,x+5) if q in edge and len(edge[q])>=3]
        slope = np.polyfit(beside,[edge[q][k] for q in beside],1)[0] if len(beside)>=4 else 0.
        full = 5*np.hypot(1,slope)                          # the line is 5 pixels wide
        if len(y)<full-.5 and below!=above:
            light[x] = y[k]+(1 if k==0 else -1)*(full-1)/2
    foot = {x:np.where(over[:,x])[0][[0,-1]] for x in dark}
    x0 = max(sorted(foot),key=lambda x:foot[x][1])          # a dip narrower than the line: all columns that reach its foot show both flanks
    same = [x for x in foot if abs(x-x0)<=6 and foot[x][1]>=foot[x0][1]-3 and np.ptp(foot[x])>10]
    lowest = max(sorted(dark),key=lambda x:dark[x])
    same += [lowest] if same and abs(lowest-x0)<=6 else []
    before,after = [x for x in foot if x<min(same,default=0)],[x for x in foot if x>max(same,default=RIGHT)]
    dip = (max(before),min(after)) if len(same)>1 and before and after else None
    hidden,at = [],sorted(light)
    for a,b in zip([None,*at],[*at,None]):
        a0,b0 = min(dark)-1 if a is None else a,max(dark)+1 if b is None else b
        gone = [x for x in range(a0+1,b0) if x in dark]
        ends = [x for x in (a,b) if x is not None and x in dark]
        if gone and ends and all(abs(light[x]-dark[x])<8 for x in ends):
            hidden.append((10**(ax+bx*a0),10**(ax+bx*b0),10**(HIDDEN*abs(by))))
    for c in (dark,light):
        if len(c)<2:
            raise ValueError('no curve')
        x,y = np.array(sorted(c.items())).T
        if (np.abs(np.diff(y))/np.diff(x)).max()>20:
            raise ValueError('a curve jumps')
    lift = lambda c,s:tuple(10**v for v in to(c,s))
    return dict(dark=lift(dark,scale[0]),light=lift(light,scale[1]),hidden=hidden,
                dip=dip and (10**(ax+bx*dip[0]),10**(ax+bx*dip[1]))),10**(1.5*abs(by))-1
