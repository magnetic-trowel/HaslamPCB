# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Diodes and Zener diodes whose sheets carry the same curve or the same table: one piece of evidence, not several.

    python equaldiodes.py [--check] [MPN ...]          (all records of the two classes without names)

A chip is sold in many cases and under many numbers, a figure is drawn once for a series, and makers take over each other's figures and
the registered tables. `mark` writes `same_as` into each equal curve and into each value of an equal table: the MPN that stands for the
group. That record has no field, so `x.get('same_as', record['mpn'])` names the evidence of every curve or value x and a fit counts each
name once per curve or value. The convention is that of the ceramic capacitors.

One equal curve is enough within a sheet and between sheets of one maker where it has at least five points; between makers two are
needed, or one and an equal table, as a leakage line of a few points agrees by chance. More than half of the temperatures that both sheets draw must agree. A table counts as equal when every row
of forward voltage and leakage (Zener: voltage, impedance, leakage) and its test condition has the same numbers: three rows within a
sheet, six between sheets, or three together with an equal curve. Curves computed from another curve go with it.
The record that stands for a group is that of the highest rated voltage, then the first by name. Run it after the generators; only the named
records are written, the others are compared.
"""
import argparse
import re
import sys
from collections import defaultdict

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import library as partlib

TOLERANCE = dict(vf=.008,ir=.1,cj=.03,zz=.05,vz=.004)     # relative, by the first letters of the curve; what two readings of one line differ by
ROWS = dict(diode=re.compile(r'(vf|ir)_(?!.*(knee|fit))'),zener=re.compile(r'(vz_V|vz_at|zzk?_|ir_)'))
FEW = 5                 # points: a curve of fewer agrees by chance


def sheet(record):
    return record['sources'][0].get('sha256') or record['sources'][0]['url']


def table(record):
    return {k:tuple(p.get(n) for n in ('min','typ','max')) for k,p in record['params'].items() if ROWS[record['class']].match(k) and 'method' not in p}


def equal(a,b,name):
    """Whether two curves of one name are the same line: at 12 places over their common range, which must be half of the longer one."""
    if (a['x'],a['y'])!=(b['x'],b['y']) or (a['method']=='computed')!=(b['method']=='computed'):
        return False
    p,q = ([[max(x,1e-2),y] for x,y in c['points'] if y>0] for c in (a,b))
    if len(p)<2 or len(q)<2:
        return False
    (xa,ya),(xb,yb) = np.log(np.array(p).T),np.log(np.array(q).T)
    lo,hi = max(xa[0],xb[0]),min(xa[-1],xb[-1])
    if hi-lo<max(np.log(3),.5*max(np.ptp(xa),np.ptp(xb))):
        return False
    x = np.linspace(lo,hi,12)
    return bool(np.abs(np.interp(x,xa,ya)-np.interp(x,xb,yb)).max()<TOLERANCE[name[:2]])


def shared(a,b):
    """What two records have in common: a set of curve names, and of parameter names if the table is the same."""
    ca,cb = a.get('curves',{}),b.get('curves',{})
    both = {k for k in ca if k in cb and k[:2] in TOLERANCE and equal(ca[k],cb[k],k)}
    read = {k for k in both if ca[k]['method']!='computed'}
    ta,tb = table(a),table(b)
    rows = set(ta) if ta==tb and len(ta)>=3 else set()
    if sheet(a)==sheet(b):
        return both|rows if read else rows
    of = lambda ks,kind:sum(k[:2]==kind for k in ks)
    read = {k for k in read if 2*of(read,k[:2])>of(set(ca)&set(cb),k[:2])}        # one temperature of four agrees by chance
    both = {k for k in both if k in read or ca[k]['method']=='computed'}
    few = {k for k in read if min(len(ca[k]['points']),len(cb[k]['points']))<FEW}
    enough = len(read)+bool(rows)>=2 or a['manufacturer']==b['manufacturer'] and read-few
    return (both if enough else set())|(rows if len(rows)>=6 or read and rows else set())


def rated(record):
    p = record['params'].get('vrrm_V',{})
    return p.get('max',p.get('min',0.))


def groups(records):
    """{(MPN, curve or parameter): MPN that stands for its group}, over groups of two and more."""
    near = defaultdict(set)
    ms = sorted(records)
    for i,m in enumerate(ms):
        for q in ms[i+1:]:
            if records[m]['class']==records[q]['class']:
                for k in shared(records[m],records[q]):
                    near[m,k].add(q)
                    near[q,k].add(m)
    out = {}
    for (m,k) in list(near):
        if (m,k) not in out:
            group = [m]
            for one in group:                               # grows while it is read
                group += [q for q in sorted(near[one,k]) if q not in group]
            head = min(group,key=lambda q:(-rated(records[q]),q))
            out.update({(q,k):head for q in group})
    return out


def mark(records,only=None):
    """Write `same_as` into the records {MPN: record} named in `only` (all without it)."""
    heads = groups(records)
    for m in records if only is None else only:
        for k,x in [*records[m]['params'].items(),*records[m].get('curves',{}).items()]:
            x.pop('same_as',None)
            if heads.get((m,k),m)!=m:
                x['same_as'] = heads[m,k]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--check',action='store_true',help='write nothing, name the records that would change')
    a = ap.parse_args(argv)
    paths,records = {},{}
    for path in sorted(p for c in ROWS for p in (partlib.ROOT/c).glob('*.json')):
        r = partlib.load(path)
        if r.get('status')!='board record' and 'params' in r:
            paths[r['mpn']],records[r['mpn']] = path,r
    only = [m for m in a.parts if m in records] or (None if not a.parts else [])
    mark(records,only)
    changed = [m for m in (records if only is None else only) if partlib.load(paths[m])!=records[m]]
    for m in changed:
        of = defaultdict(list)
        for k,x in [*records[m]['params'].items(),*records[m].get('curves',{}).items()]:
            if 'same_as' in x:
                of[x['same_as']].append(k)
        print(f'{m}: '+('; '.join(f"{', '.join(ks)} as {h}" for h,ks in of.items()) or 'own curves and table'))
        if not a.check:
            partlib.write(paths[m],records[m])
    return 1 if a.check and changed else 0


if __name__=='__main__':
    sys.exit(main())
