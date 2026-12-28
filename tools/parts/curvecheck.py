# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Digitized curves of diodes, Zener diodes and protection parts that cannot be one line of the figure each.

    python curvecheck.py [MPN ...]          (all records of the three classes without names; read only)

Curves of a figure that cross or run close are told apart by hand or by nearness, and two mistakes are left behind: a curve that
steps onto its neighbour (`jump`), and two curves that touch and part again with a bend each, which are two straight lines that cross
(`exchanged`). `faults(record)` lists both as (curve, kind, where, size); the size is in volts for forward curves, a fraction for the others.
A find is a reason to look at the page, not a proof: the makers draw such curves too, and then the generator's entry declares it under
`drawn`, which the generator writes into the note of the curve ("As drawn: ..."). Such a find is not listed again without --all.
"""
import argparse
import math
import re
import sys

import numpy as np

DRAWN = 'As drawn: '           # starts, in the note of a curve, the reason why a find is right as printed
STEP = dict(vf=.01,ir=.18,cj=.05,vz=.01,zz=.1)              # smallest step: volts; else a fraction
NEAR = dict(vf=.03,ir=.35,cj=.12)               # curves closer than this may have been exchanged
SHORT = dict(vf=.15,ir=.06,cj=.15,vz=.5,zz=.15)             # a step is no longer than this: a factor e of current, a part of the voltage range, a factor e of voltage; a slower change between distant points is not found
KINK = dict(vf=.02,ir=.25,cj=.15)               # and must bend by this much more than exchanged, over a third of a decade


def lines(record,kind):
    """{temperature: (x, y)}: log x, and y in volts (forward) or its logarithm."""
    out = {}
    for k,c in record.get('curves',{}).items():
        m = re.fullmatch({'vf':r'vf_vs_if(?:_(m?[\dp]+)C)?','ir':r'ir_vs_vr(?:_(m?[\dp]+)C)?','cj':r'cj_vs_vr()','vz':r'vz_vs_iz()','zz':r'zz_vs_iz()'}[kind],k)
        if not m or c['method']!='digitized':
            continue
        p = np.array([q for q in c['points'] if q[0]>(0 if kind=='vf' else -.5) and (kind=='vf' or q[1]>0)],float)
        if len(p)>1:
            x = np.log(p[:,0]) if kind in ('vf','vz','zz') else p[:,0]/p[-1,0] if kind=='ir' else np.log(p[:,0]+.7)
            out[k] = x,p[:,1] if kind=='vf' else np.log(p[:,1]),p[:,0]
    return out


def jumps(x,y,least,longest,ratio=2.5):
    """[(index, size)] of segments no longer than `longest` that are steeper than both neighbours by a step of at least `least`."""
    s,d = np.diff(y)/np.diff(x),np.diff(x)
    out = []
    for i in range(1,len(s)-1):
        side = max(s[i-1],s[i+1],key=lambda v:v*np.sign(s[i]))
        size = (s[i]-side)*d[i]*np.sign(s[i])
        if size>least and d[i]<longest and abs(s[i])>ratio*abs(side):
            out.append((i+1,float(size)))
    return out


def exchanged(a,b,near,kink,w):
    """(x, bend saved, largest distance beyond) where two curves come close and exchanging their ends straightens both, or None."""
    lo,hi = max(a[0][0],b[0][0]),min(a[0][-1],b[0][-1])
    if hi-lo<2.5*w:
        return None
    at = lambda c,t:np.interp(t,c[0],c[1])
    best = None
    for t in np.linspace(lo+w,hi-w,80):
        if abs(at(a,t)-at(b,t))>near:
            continue
        ends = np.linspace(t-w,t,8),np.linspace(t,t+w,8)
        sa,sb = ([np.polyfit(e-t,at(c,e),1)[0]*w for e in ends] for c in (a,b))
        own,new = abs(sa[1]-sa[0])+abs(sb[1]-sb[0]),abs(sb[1]-sa[0])+abs(sa[1]-sb[0])
        if own-new>kink and new<.55*own and (best is None or own-new>best[1]):
            rest = np.linspace(t,hi,40)
            best = t,own-new,float(np.abs(at(a,rest)-at(b,rest)).max())
    return best


def faults(record):
    out = []
    for kind in STEP:
        of = lines(record,kind)
        for k,(x,y,raw) in of.items():
            out += [(k,'jump',f'{raw[i-1]:.4g} to {raw[i]:.4g}',size) for i,size in jumps(x,y,STEP[kind],SHORT[kind],1.4 if kind=='vf' else 2.5)]
            back = np.diff(y)*(-1 if kind in ('cj','zz') else 1)
            if len(back) and -back.min()>STEP[kind] and (kind!='cj' or record.get('class')!='protection'):       # a steering or bidirectional part has more capacitance towards the rail
                i = int(back.argmin())
                out.append((k,'turns back',f'{raw[i]:.4g} to {raw[i+1]:.4g}',float(-back.min())))
        names = list(of)
        for i,a in enumerate(names):
            for b in names[i+1:] if kind in NEAR else ():
                got = exchanged(of[a],of[b],NEAR[kind],KINK[kind],.77 if kind=='vf' else .12)
                if got:
                    out.append((f'{a} / {b}','exchanged',f'about {math.exp(got[0]) if kind=="vf" else got[0]:.3g}',got[2]))
    return out


def explained(record,find):
    """Whether the note of every curve of a find (its name, or 'one / other') says that the sheet draws it like that."""
    return all(DRAWN in record['curves'][k].get('note','') for k in find.split(' / '))


def main(argv=None):
    import _haslam  # noqa: F401
    from haslam.parts import library as partlib
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--all',action='store_true',help='also the finds that the record explains')
    a = ap.parse_args(argv)
    for r in partlib.records().values():
        if r['class'] in ('diode','zener','protection') and (not a.parts or r['mpn'] in a.parts):
            for k,what,where,size in faults(r):
                if a.all or not explained(r,k):
                    print(f"{r['class']} {r['mpn']}: {k} {what} at {where}, {size:.3g}"+(', explained in the record' if explained(r,k) else ''))


if __name__=='__main__':
    sys.exit(main())
