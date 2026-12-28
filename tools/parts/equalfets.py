# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""MOSFET records that carry the same figure: one piece of evidence, not several.

    python equalfets.py [--check] [MPN ...]          (all transistor records without names)

A die is sold in several cases, as a dual part and by several makers, and its figures are printed again. Two curves of one name are one
drawing when over their common range they lie on each other within the sum of the reading accuracies that both records state, the
common range is most of both, and scales and conditions agree. The curves of one figure agree together or not at all. One smooth curve
may agree by chance: two parts share drawings if two different figures agree, or one with many bends; more is asked if their capacitances
part. Within such a pair a further curve alike is the same drawing too when the sheets print another VGS, VDS or ID beside it; at most one of the
conditions belongs to it, and the notes of both curves say so. `same_as` speaks of the evidence only: conditions and values of a record are its own.
Every curve that belongs to such a group gets `same_as`: the MPN that
stands for the group, the one with the highest rated voltage, then the first by name. That record has no field, so
`curve.get('same_as', record['mpn'])` names the evidence of every curve once.
Run it after the generators, which drop the field; only the named records are written, the others are compared.
"""
import argparse
import re
import sys
from collections import defaultdict

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import library as partlib

MOST = .7                # of the length of each curve lies in the common range
APART = 2                # times the accuracy: curves further apart are different ones; between once and twice it cannot be told
ALONE = 9                # corners, all curves alike together, that one figure needs to show that it is the same drawing; see enough()
BESIDE = 5               # the same where two figures are alike
DIES = 15                # the same where the capacitances part: two dies, of which the maker prints some figures twice
CAPACITANCES = 'ciss_vs_vds','capacitance_vs_vds','crss_vs_vds'
FLOOR = .0005            # of the frame: a stated accuracy of 0.0 % is one below the last printed digit
NUMBER = r'([\d.]+)'
PLUS = r'(?:±|\+/-) ?'


def scales(c):
    """Whether x and y are logarithmic. Where the record does not say so, only a current over more than three decades is taken for it."""
    u = re.sub(r'\(linear\) or [^;]*\(log\)','',c['uncertainty'])
    if re.search(r'(linear|logarithmic) y',u):
        return 'logarithmic x' in u,'logarithmic y' in u
    if c['y'].endswith('_pF'):
        return 'log axes' in u or 'log plot frame' in u,bool(re.search(r'\blog\b',u))
    y = [v for _,v in c['points'] if v>0]
    return False,c['y'].endswith('_A') and bool(y) and max(y)>1000*min(y)


def accuracy(c,width,height,log,top):
    """The reading accuracy that the record states, as a part of the frame; None if it states none that can be used."""
    u = c['uncertainty']
    v = [float(x) for x in re.findall(NUMBER+r' ?% of (?:the )?(?:frame|full scale|axis span)',u)]
    if v:
        return max(FLOOR,max(v)/100)
    v = [float(x)/100 for x in re.findall(PLUS+NUMBER+r' ?%',u)]
    if v:                                          # of the value
        return np.log1p(max(v))/height if log else max(v)*top/height
    v = re.search(PLUS+NUMBER+r' (mV|V|mΩ|pF|nC|in ratio|\()',u)
    if not v:
        return None
    value = float(v[1])*(1e-3 if v[2]=='mV' else 1)
    if v[2]=='nC' or v[2] in ('V','mV') and c['x'].endswith('_V'):
        return value/width
    return None if log else value/height


def conditions(c):
    """{quantity: the one value stated for the figure}"""
    out = {}
    for k in ('VGS','V(?:DS|DD)','ID'):
        v = {float(x)*(1e-3 if m else 1) for x,m in re.findall(k+r' ?=? ?-?'+NUMBER+r' (m?)[VA]\b',c['cond'])}
        if len(v)==1:
            out[k] = v.pop()
    return out


def corners(p,tol):
    """How many points a line needs that stays within tol of the polyline p."""
    keep,todo = 2,[(0,len(p)-1)]
    while todo:
        a,b = todo.pop()
        if b-a<2:
            continue
        d = distance(p[a+1:b],p[[a,b]],np.ones(2))
        k = int(np.argmax(d))
        if d[k]>tol:
            keep += 1
            todo += [(a,a+1+k),(a+1+k,b)]
    return keep


def distance(p,line,tol):
    """Distance of the points p from the polyline, in units of tol (x, y)."""
    a,d = line[:-1]/tol,np.diff(line,axis=0)/tol
    p = p/tol
    t = np.clip(((p[:,None]-a)*d).sum(2)/np.maximum((d*d).sum(1),1e-30),0,1)
    return np.sqrt((((p[:,None]-a)-t[...,None]*d)**2).sum(2).min(1))


class Curve:
    """A curve in linear units of its frame's axes: points, samples along its length, the accuracy (x, y)."""

    def __init__(self,mpn,name,c,frame,share):
        self.mpn,self.name,self.loc,self.log,self.cond = mpn,name,c['loc'],scales(c),conditions(c)
        self.frame,self.tol = frame,share*frame
        self.p = drawn(c['points'],self.log)
        q = self.p/frame
        s = np.r_[0,np.cumsum(np.hypot(*np.diff(q,axis=0).T))]
        at = np.unique(np.r_[s,np.linspace(0,s[-1],60)])
        self.s = np.stack([np.interp(at,s,self.p[:,i]) for i in (0,1)],1)
        self.w = np.gradient(at) if len(at)>1 else np.ones(1)
        self.box = np.array([self.p.min(0),self.p.max(0)])
        self.corners = corners(q,share) if s[-1] else 1


def drawn(points,log):
    p = np.array(points,float)
    for i in (0,1):
        if log[i]:
            p = p[p[:,i]>0]
            p[:,i] = np.log(p[:,i])
    return p


def curves(rec):
    """The digitized curves of a record. The frame is what all lines of a figure span: no more of its axes is on record."""
    figure = defaultdict(list)
    for name,c in rec.get('curves',{}).items():
        if c.get('method')=='digitized' and len(c['points'])>1:
            figure[c['loc'],c['x'],re.sub(r'^\w+_pF','pF',c['y']),scales(c)].append((name,c))
    out = {}
    for (*_,log),cs in figure.items():
        p = np.concatenate([drawn(c['points'],log) for _,c in cs])
        if len(p)<2 or min(np.ptp(p,axis=0))<=0:
            continue
        frame = np.ptp(p,axis=0)
        top = max(abs(y) for _,c in cs for _,y in c['points'])
        for name,c in cs:
            share = accuracy(c,*frame,log[1],top)
            if share is not None and len(drawn(c['points'],log))>1:
                out[name] = Curve(rec['mpn'],name,c,frame,share)
    return out


def near(cs):
    """Pairs of curves of one name whose boxes overlap for the most part and that agree at some places of the common range: a quick choice."""
    lo,hi,tol = (np.array([f(c) for c in cs]) for f in (lambda c:c.box[0],lambda c:c.box[1],lambda c:c.tol))
    ok = np.ones((len(cs),len(cs)),bool)
    for i in (0,1):
        e = tol[:,None,i]+tol[None,:,i]
        common = np.minimum(hi[:,None,i],hi[None,:,i])-np.maximum(lo[:,None,i],lo[None,:,i])
        ok &= common>=-e
    # length in the box is at most the sides of the box: the common box must hold MOST of each
    sides = lambda i:np.minimum(hi[:,None,i],hi[None,:,i])-np.maximum(lo[:,None,i],lo[None,:,i])+2*(tol[:,None,i]+tol[None,:,i])
    a,b = sides(0),sides(1)
    fx,fy = (np.array([c.frame[i] for c in cs]) for i in (0,1))
    length = np.array([c.w.sum() for c in cs])
    ok &= (a/fx[:,None]+b/fy[:,None]>=MOST*length[:,None]) & (a/fx+b/fy>=MOST*length)
    grid = np.unique(np.quantile(np.concatenate([c.p[:,0] for c in cs]),np.linspace(0,1,40)))
    low,high = np.full((len(cs),len(grid)),-np.inf),np.full((len(cs),len(grid)),np.inf)
    for n,c in enumerate(cs):                      # the band in which the line runs within 3 accuracies of x
        x = np.maximum.accumulate(c.p[:,0])
        e = 3*c.tol[0]
        inside = (grid-e>=x[0])&(grid+e<=x[-1])
        for k in np.flatnonzero(inside):
            y = np.r_[np.interp([grid[k]-e,grid[k]+e],x,c.p[:,1]),c.p[(x>=grid[k]-e)&(x<=grid[k]+e),1]]
            low[n,k],high[n,k] = y.min()-3*c.tol[1],y.max()+3*c.tol[1]
    for k in range(len(grid)):
        ok &= (low[:,None,k]<=high[None,:,k])&(low[None,:,k]<=high[:,None,k])
    return [(cs[i],cs[j]) for i,j in zip(*np.nonzero(np.triu(ok,1)))]


def differ(a,b):
    """The conditions stated for both curves that are not the same: [quantity]"""
    return [k for k in a.keys()&b.keys() if b[k] and abs(a[k]/b[k]-1)>.01]


def alike(a,b,stated=True):
    """True: two curves lie on each other over a common range that is most of both. False: they part in the common range. None: it cannot be told, because
    the common range is short, the distance is near the accuracy, or the scales or (if `stated`) the conditions differ."""
    if a.log!=b.log or stated and differ(a.cond,b.cond):
        return None
    tol = a.tol+b.tol
    most,far = True,0
    for c,d in ((a,b),(b,a)):
        inside = np.all((c.s>=d.box[0]-tol)&(c.s<=d.box[1]+tol),axis=1)
        if inside.any():
            far = max(far,distance(c.s[inside],d.p,tol).max())
        most &= c.w[inside].sum()>=MOST*c.w.sum()
    return False if far>APART else True if most and far<=1 else None


def matches(records):
    """{(mpn, mpn): ([[(curve, curve), ...] for each figure], [(curve, curve)])} of the pairs that share drawings: the figures of two records that
    are alike in every curve that can be compared, and the curves alike for which the sheets state other conditions, which prove nothing."""
    named,of = defaultdict(list),{}
    for r in records:
        of[r['mpn']] = curves(r)
        for name,c in of[r['mpn']].items():
            named[name].append(c)
    found = defaultdict(dict)
    for name,cs in named.items():
        for a,b in near(cs):
            if alike(a,b):
                found[a.mpn,b.mpn][name] = a,b
    out = {}
    for (m,n),pairs in found.items():
        apart = {k for k in of[m].keys()&of[n].keys()-pairs.keys() if alike(of[m][k],of[n][k]) is False}
        figures = defaultdict(list)
        for a,b in pairs.values():
            figures[a.loc].append((a,b))
        good = [f for loc,f in figures.items() if not any(of[m][k].loc==loc for k in apart)]
        if good and enough(good,any(k in apart for k in CAPACITANCES)):
            other = []
            parted = {of[m][k].loc for k in of[m].keys()&of[n].keys() if alike(of[m][k],of[n][k],False) is False}
            for k in of[m].keys()&of[n].keys()-pairs.keys():
                a,b = of[m][k],of[n][k]
                if differ(a.cond,b.cond) and a.loc not in parted and alike(a,b,False):
                    other.append((a,b))
            out[m,n] = good,other
    return out


def structure(a,b):
    """Corners that both curves need beyond a straight line, drawn within the sum of their accuracies."""
    share = float(max((a.tol+b.tol)/np.maximum(a.frame,b.frame)))
    return min(corners(c.p/c.frame,share) for c in (a,b))-2


def enough(figures,dies):
    """Whether the figures alike of two records show that they share drawings and not just resemble each other.
    Counted over the library of 2026-12, where no drawing can be shared: 280 000 pairs of parts of makers with their own dies whose on-resistances
    differ by a third, 598 000 pairs rated for voltages 1.7 times apart, 348 000 pairs of an N-channel with a P-channel part. One figure alike by chance reaches
    7 corners; two figures are alike in one pair, whose capacitances part. The one pair that is taken, DMG1012UW-7 and DMG1013T-7 with 13 corners,
    does share a drawing: the maker prints one capacitance figure for both."""
    total = sum(structure(a,b) for f in figures for a,b in f)
    return total>=(DIES if dies else BESIDE if len({f[0][1].loc for f in figures})>1 else ALONE)


def groups(records):
    """{(mpn, curve name): the MPN that stands for the group}, for groups of two and more."""
    order = {r['mpn']:(-r['params'].get('vds_max_V',{}).get('max',0),r['mpn']) for r in records}
    head = {}

    def top(k):
        while head.get(k,k)!=k:
            k = head[k]
        return k

    for figures,other in matches(records).values():
        for a,b in (p for f in (*figures,other) for p in f):
            x,y = sorted((top((c.mpn,c.name)) for c in (a,b)),key=lambda k:order[k[0]])
            head[y] = head[x] = x
    return {k:top(k)[0] for k in head if top(k)!=k}


OTHER = re.compile(r'(; )?the sheets? of [^;]* prints? the same drawing; at most one of these conditions belongs to it$')


def notes(records,found):
    """{(mpn, curve name): the sentence about other conditions printed beside the same drawing}"""
    cond = {(r['mpn'],k):conditions(c) for r in records for k,c in r.get('curves',{}).items()}
    unit = {'VGS':'V','V(?:DS|DD)':'V','ID':'A'}
    others = defaultdict(list)
    for (mpn,name),h in sorted(found.items()):
        a,b = cond[mpn,name],cond[h,name]
        for k in (k for k in unit if k in differ(a,b)):
            label = 'VDS' if k.startswith('V(') else k
            others[mpn,name].append((h,f'{label} {b[k]:g} {unit[k]}'))
            others[h,name].append((mpn,f'{label} {a[k]:g} {unit[k]}'))
    out = {}
    for key,v in others.items():
        by = defaultdict(list)
        for mpn,text in v:
            by[mpn].append(text)
        said = ', '.join(f"{m} (for {' and '.join(t)})" for m,t in by.items())
        out[key] = f"the sheet{'s' if len(by)>1 else ''} of {said} print{'' if len(by)>1 else 's'} the same drawing; at most one of these conditions belongs to it"
    return out


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('part',nargs='*')
    a.add_argument('--check',action='store_true')
    a = a.parse_args(argv)
    records = {p:partlib.load(p) for p in sorted((partlib.ROOT/'mosfet').glob('*.json'))}
    found = groups(list(records.values()))
    said = notes(records.values(),found)
    for path,r in records.items():
        if a.part and r['mpn'] not in a.part:
            continue
        mine = {k:found.get((r['mpn'],k)) for k in r.get('curves',{})}
        if any(mine.values()):
            print(r['mpn'],', '.join(f'{k} = {h}' for k,h in mine.items() if h))
        before = [(c.get('same_as'),c.get('note')) for c in r.get('curves',{}).values()]
        for k,c in r.get('curves',{}).items():
            text = '; '.join(x for x in (OTHER.sub('',c.get('note','')),said.get((r['mpn'],k))) if x)
            if text!=c.get('note',''):
                r['ambiguities'] = [x for x in r.get('ambiguities',[]) if x['says']!=f"{k}: {c.get('note')}"]       # write() copies the note there anew
                c.pop('note',None)
                c.update({'note':text} if text else {})
        if not a.check and before!=[(mine[k],c.get('note')) for k,c in r.get('curves',{}).items()]:
            for k,c in r['curves'].items():
                c.pop('same_as',None)
                if mine[k]:
                    c['same_as'] = mine[k]
            partlib.write(path,r)


if __name__=='__main__':
    sys.exit(main())
