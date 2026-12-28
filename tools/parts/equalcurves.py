# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ceramic capacitors of one maker, case and capacitance that carry the same curve: one piece of evidence, not several.

    python equalcurves.py [--check] [MPN ...]          (all records of the library without names)

Makers serve one curve for several tolerances, grades and even ratings. `mark` compares the bias, impedance and temperature curves of the
library and writes into each equal curve `same_as`: the MPN that stands for the group, the one with the highest rated voltage (first by
name). That record has no field, so `curve.get('same_as', record['mpn'])` names the evidence of every curve and a fit counts each name once.
A record that shows the curve of a part of higher rating or another dielectric gets an entry in `ambiguities`, as does one whose bias curve
contradicts the order of the ratings. Run it after the generators; only the named records are written, the others are compared.
"""
import argparse
import re
import sys
from collections import defaultdict

import numpy as np

import _haslam  # noqa: F401
from haslam.parts import library as partlib

KINDS = {'bias':('capacitance_vs_dc_bias',),'impedance':('impedance_vs_frequency','esr_vs_frequency'),'temperature':('capacitance_vs_temperature',)}
SAME = 'The maker serves the same curve for '
ORDER = 'Out of order with the ratings: '
KEEPS = .1               # of the nominal capacitance: how much more a part of lower rating must keep to be called out of order


def dielectric(record):
    m = re.search(r'\b(C0G|NP0|U2J|X\d[A-Z])\b',record.get('family','')+' '+record.get('summary',''))
    return {'NP0':'C0G'}.get(m[1],m[1]) if m else '?'


def rated(record):
    return record['params']['rated_V']['max']


def points(record,name):
    return np.array(record['curves'][name]['points'],float).T


def reading(record,name):
    """The reading error a curve states, as a plain number (0 for the maker's own numbers)."""
    m = re.match(r'\+-([\d.e-]+)',record['curves'][name].get('uncertainty',''))
    return float(m[1]) if m else 0.


def change(record,name):
    """x, change in percent and its reading error in points of a bias or temperature curve."""
    x,y = points(record,name)
    if record['curves'][name]['y']=='capacitance_uF':
        c = record['params']['capacitance_uF']['typ']
        return x,100*(y/c-1),100*reading(record,name)/c
    return x,y,reading(record,name)


def equal(a,b,kind):
    """Whether two records show one curve within their reading errors. Flat change curves (class 1) say nothing: never equal."""
    names = KINDS[kind]
    if any(n not in r['curves'] for r in (a,b) for n in names):
        return False
    if kind=='impedance':
        for n in names:
            (xa,ya),(xb,yb) = points(a,n),points(b,n)
            lo,hi = max(xa[0],xb[0]),min(xa[-1],xb[-1])
            if hi<30*lo:
                return False
            x = np.linspace(np.log(lo),np.log(hi),150)
            d = np.abs(np.interp(x,np.log(xa),np.log(ya))-np.interp(x,np.log(xb),np.log(yb)))
            if np.quantile(d,.96)>.02+.9*(reading(a,n)+reading(b,n))/100 or d.max()>.5:      # a narrow dip may fall between the points
                return False
        return True
    if a['curves'][names[0]]['y']!=b['curves'][names[0]]['y']:
        return False
    (xa,ya,ea),(xb,yb,eb) = change(a,names[0]),change(b,names[0])
    lo,hi = max(xa[0],xb[0]),min(xa[-1],xb[-1])
    if hi-lo<.35*max(np.ptp(xa),np.ptp(xb)):
        return False
    x = np.linspace(lo,hi,60)
    ya,yb = np.interp(x,xa,ya),np.interp(x,xb,yb)
    tol = (.35 if kind=='bias' else .1)+.7*(ea+eb)
    return bool(np.abs(ya).max()>(3 if kind=='bias' else 5)*tol and np.abs(ya-yb).max()<tol)


def groups(records):
    """{(MPN, kind): MPN that stands for its group} over the records {MPN: record}; only groups of two and more."""
    alike,out = defaultdict(list),{}
    for m,r in sorted(records.items()):
        alike[r['manufacturer'],r['package']['name'][:4],float(f"{r['params']['capacitance_uF']['typ']:.4g}")].append(m)
    for ms in alike.values():
        for kind in KINDS:
            left = list(ms)
            while left:
                group = [left.pop(0)]
                for m in group:                             # grows while it is read
                    near = [q for q in left if equal(records[m],records[q],kind)]
                    group += near
                    left = [q for q in left if q not in near]
                if len(group)>1:
                    head = min(group,key=lambda m:(-rated(records[m]),m))
                    out.update({(m,kind):head for m in group})
    return out


def mark(records,only=None):
    """Write `same_as` and the ambiguities into the records {MPN: record} named in `only` (all without it)."""
    heads = groups(records)
    name = lambda r:f"{r['mpn']} ({dielectric(r)}, {rated(r):g} V)"
    for m in records if only is None else only:
        r = records[m]
        doubts = [a for a in r.get('ambiguities',[]) if not a['says'].startswith((SAME,ORDER))]
        other = defaultdict(list)
        for kind,curves in KINDS.items():
            head = heads.get((m,kind),m)
            for c in curves:
                if c in r['curves']:
                    r['curves'][c].pop('same_as',None)
                    if head!=m:
                        r['curves'][c]['same_as'] = head
            if head!=m and (rated(records[head]),dielectric(records[head]))!=(rated(r),dielectric(r)):
                other[head] += curves
        for head,curves in other.items():
            doubts.append(dict(kind='figure',keys=curves,says=f"{SAME}{name(records[head])}, of the same case and capacitance.",
                               used=f'the curve as served for this part ({dielectric(r)}, {rated(r):g} V); it may be that of the other part, or both may be one chip'))
        key = 'capacitance_vs_dc_bias'
        for q,s in sorted(records.items()):
            if q==m or key not in r['curves'] or key not in s['curves'] or rated(r)==rated(s) or dielectric(r)!=dielectric(s) or heads.get((m,'bias'),m)==heads.get((q,'bias'),q) or \
               any(r[k]!=s[k] for k in ('manufacturer',)) or r['package']['name'][:4]!=s['package']['name'][:4] or abs(r['params']['capacitance_uF']['typ']/s['params']['capacitance_uF']['typ']-1)>1e-3:
                continue
            low,high = sorted((r,s),key=rated)
            v = min(points(low,key)[0][-1],points(high,key)[0][-1])
            keep = [float(np.interp(v,*points(p,key))/p['params']['capacitance_uF']['typ']) for p in (low,high)]
            if keep[0]>keep[1]+KEEPS:
                doubts.append(dict(kind='figure',keys=[key],says=f"{ORDER}at {v:.3g} V {name(low)} keeps {100*keep[0]:.0f} % of its nominal capacitance, {name(high)} of the same case and capacitance {100*keep[1]:.0f} %.",
                                   used='the curve as served for this part; the two are different chips, or one of the curves is wrong'))
        r.pop('ambiguities',None)
        if doubts:
            r['ambiguities'] = doubts
        partlib.annotate(r)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--check',action='store_true',help='write nothing, name the records that would change')
    a = ap.parse_args(argv)
    paths,records = {},{}
    for path in sorted((partlib.ROOT/'capacitor').glob('*.json')):
        r = partlib.load(path)
        if 'technology' not in r and r.get('curves') and r.get('status')!='board record':
            paths[r['mpn']],records[r['mpn']] = path,r
    only = [m for m in a.parts if m in records] or (None if not a.parts else [])
    mark(records,only)
    changed = [m for m in (records if only is None else only) if partlib.load(paths[m])!=records[m]]
    for m in changed:
        heads = {c['same_as'] for c in records[m]['curves'].values() if 'same_as' in c}
        print(f"{m}: "+(f"same as {', '.join(sorted(heads))}" if heads else 'own curves'))
        if not a.check:
            partlib.write(paths[m],records[m])
    return 1 if a.check and changed else 0


if __name__=='__main__':
    sys.exit(main())
