# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read the picture "Inductance" of KEMET specification sheets and take the series inductance from it.

The picture draws Im Z/w where Z is inductive, both axes logarithmic: the reactance itself, which |Z| does not show where the ESR covers it.
`read(im)` gives the curve; `inductance(f,l)` fits L and C as capesl.py does for polarized parts (Im Z/w = L - 1/(w^2 C) over 2 to 10 times
the frequency where the curve begins, the zero of Im Z) and reads the value at 100 MHz.
The inductance axis often has one label only. Its scale then comes from the minor ticks: they stand at the logarithms of 1 to 9, which
fixes the length of a decade. A picture with neither two labels nor ticks that fit is an error.
"""
import numpy as np

import capesl
import ksimplot

STEPS = np.log10(np.arange(1,10))
TOP,BOTTOM = 28,437                 # rows that may hold a tick mark


def _runs(on,offset,least=1):
    """Middles and ends of the runs of true values."""
    edge = np.flatnonzero(np.diff(np.r_[0,on.astype(int),0]))
    return [(a+offset,b+offset) for a,b in zip(edge[::2],edge[1::2]) if b-a>=least]


def decade(ticks,at):
    """Pixels per decade such that every tick is `at` plus a logarithm of 1 to 9, and every such place above the lowest tick has a tick
    (below the lowest decade the program draws none)."""
    best = []
    for d in np.arange(60,2500,.5):
        want = np.array([at-d*(n+s) for n in range(-8,9) for s in STEPS])
        want = want[(want>=ksimplot.TOP-3)&(want<ticks.max()+2)]
        off = np.abs(ticks[:,None]-want).min(1)
        inside = want[want>=ksimplot.TOP+2]                 # one on the frame itself may be drawn or not
        if off.max()<=1.5 and np.abs(inside[:,None]-ticks).min(1).max()<=1.5:
            best.append((off.mean(),d))
    if not best or len(ticks)<2:
        raise ValueError(f'its axis shows too few tick marks ({len(ticks)}) to fix the scale')
    good = [d for s,d in best if s<=min(best)[0]+.15]
    if max(good)/min(good)>1.03:
        raise ValueError('the tick marks of its axis allow more than one scale')
    return min(best)[1]


def read(im):
    """f (Hz), Im Z/w (H) and its relative reading error."""
    if im.shape[:2]!=(480,640):
        raise ValueError('not a plot of 640 x 480')
    im = im[...,:3].astype(int)
    grey = im.mean(2)
    ticks = np.array([(a+b-1)/2 for a,b in _runs(grey[TOP:BOTTOM,77]<100,TOP)])
    left = [(v,(a+b-1)/2) for a,b in _runs((grey[TOP:441,14:73]<140).any(1),TOP,6) for v,_ in ksimplot.label(grey[a:b,14:73]<140)]
    bottom = [(v,x+60) for v,x in ksimplot.label(grey[438:454,60:600]<140)]
    ax,bx = ksimplot.fit(np.where(grey[433,60:600]<100)[0]+60,bottom,True,'x axis')
    if len(left)>1:
        ay,by = ksimplot.fit(ticks,left,True,'inductance axis')
    elif left:
        v,p = left[0]
        p = min(ticks,key=lambda t:abs(t-p))
        by = -1/decade(ticks,p)
        ay = np.log10(v)-by*p
    else:
        raise ValueError('its axis has no label')
    frame = np.zeros(im.shape[:2],bool)
    frame[ksimplot.TOP-1:ksimplot.BOTTOM+2,ksimplot.LEFT:ksimplot.RIGHT+1] = True
    line = ksimplot.centres((np.abs(im-ksimplot.DARK).max(2)<12)&frame)
    x,y = np.array(sorted(line.items())).T
    return 10**(ax+bx*x),10**(ay+by*y),10**(1.5*abs(by))-1


def inductance(f,l):
    """L (nH) above the resonance, and None or the reason why the curve does not give it; L is None then."""
    w = 2*np.pi*f
    curves = dict(impedance_vs_frequency=dict(points=np.c_[f,1e3*w*l]),esr_vs_frequency=dict(points=np.c_[f,1e-9*w]))
    try:
        s = capesl.solve(curves,0,True)
    except (ValueError,np.linalg.LinAlgError):
        return None,'too few points above the resonance'
    if s['C']<=0:
        return None,'the inductance in the picture falls from the resonance on, so no single series inductance describes it'
    net = s['L']-1/((2*np.pi*s['f'])**2*s['C'])
    seen = np.interp(np.log(s['f']),np.log(f),l)
    if np.abs(net/seen-1).max()>capesl.LIMIT or s['L']<l[f>s['srf']*10].max()*(1-capesl.LIMIT):
        return None,f'a series inductance and capacitance do not describe the picture within {100*capesl.LIMIT:.0f} %'
    return s['L']*1e9,None


def at_100MHz(f,l,farad):
    """L (nH) at 100 MHz: Im Z/w of the picture plus 1/(w^2 C)."""
    return float(np.interp(np.log(1e8),np.log(f),l)+1/((2*np.pi*1e8)**2*farad))*1e9
