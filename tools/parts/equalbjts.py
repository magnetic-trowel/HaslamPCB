# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bipolar transistors whose sheets draw the same curve: one piece of evidence, not several.

    python equalbjts.py [--check] [MPN ...]          (all transistors of the makers in bjt_sheets.py without names)

A sheet draws one figure for all gain groups and cases of a type, and a maker uses the figure again in the sheet of another case. `mark`
writes `same_as` into each equal curve: the MPN that stands for the group, the one with the highest collector to emitter voltage, then the
first by name. That record has no field, so `curve.get('same_as', record['mpn'])` names the evidence and a fit counts each name once. Two
curves are equal when they have one name and one condition and agree within 1 % at 12 places over a common range that is at least half of the
longer one; between two makers two such curves are needed, as one of a few points agrees by chance. Run it after the generators, which drop
the field; the records of the other generator are compared and may stand for a group, but are not written.
"""
import argparse
import sys
from collections import defaultdict

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import library as partlib

TOLERANCE,FEW = .01,5


def line(curve):
    """(name of the axes and condition, log x, y) of a curve; a voltage across a junction starts at 0."""
    p = np.array(sorted(curve['points']))
    return (curve['x'],curve['y'],curve['cond']),np.log(np.maximum(p[:,0],1e-2 if curve['x'].endswith('_V') else 1e-9)),p[:,1]


def equal(a,b):
    (na,xa,ya),(nb,xb,yb) = a,b
    lo,hi = max(xa[0],xb[0]),min(xa[-1],xb[-1])
    if na!=nb or min(len(xa),len(xb))<FEW or hi-lo<max(np.log(2),.5*max(np.ptp(xa),np.ptp(xb))):
        return False
    x = np.linspace(lo,hi,12)
    p,q = np.interp(x,xa,ya),np.interp(x,xb,yb)
    return bool((np.abs(p-q)<=TOLERANCE*np.maximum(np.abs(p),np.abs(q))).all())


def groups(records):
    """{(MPN, curve): MPN that stands for it} for the curves that repeat another."""
    by = defaultdict(list)
    for m,r in records.items():
        for k,c in r.get('curves',{}).items():
            by[k].append((m,line(c)))
    same = defaultdict(set)
    for k,v in by.items():
        for i,(m,a) in enumerate(v):
            for n,b in v[i+1:]:
                if equal(a,b):
                    same[m,n].add(k)
    joined = defaultdict(lambda:defaultdict(set))
    for (m,n),keys in same.items():
        if records[m]['manufacturer']==records[n]['manufacturer'] or len(keys)>1:
            for k in keys:
                joined[k][m].add(n)
                joined[k][n].add(m)
    volts = lambda m:max(records[m]['params'][k]['max'] for k in ('vceo_max_V','vces_max_V') if k in records[m]['params'])
    out = {}
    for k,near in joined.items():
        left = set(near)
        while left:
            group,edge = set(),{min(left)}
            while edge:
                group |= edge
                edge = {n for m in edge for n in near[m]}-group
            left -= group
            head = min(group,key=lambda m:(-volts(m),m))
            out.update({(m,k):head for m in group if m!=head})
    return out


def mark(records,only=None):
    found = groups(records)
    for m in records if only is None else only:
        for k,c in records[m].get('curves',{}).items():
            c.pop('same_as',None)
            if (m,k) in found:
                c['same_as'] = found[m,k]


def main(argv=None):
    from bjt_sheets import SHEETS
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--check',action='store_true',help='write nothing, name the records that would change')
    a = ap.parse_args(argv)
    paths = {p:partlib.load(p) for p in sorted((partlib.ROOT/'bjt').glob('*.json'))}
    records = {r['mpn']:r for r in paths.values()}
    only = a.parts or [m for s in SHEETS for m in s['parts'] if m in records]
    before = {m:repr(records[m]) for m in only}
    mark(records,only)
    changed = [p for p,r in paths.items() if r['mpn'] in before and repr(r)!=before[r['mpn']]]
    for p in changed:
        if not a.check:
            partlib.write(p,paths[p])
    print(len(changed),'would change' if a.check else 'written',*([paths[p]['mpn'] for p in changed] if a.check else []))
    return bool(a.check and changed)


if __name__=='__main__':
    sys.exit(main())
