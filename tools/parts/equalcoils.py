# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inductors and ferrite beads whose sheets carry the same table or the same curve: one piece of evidence, not several.

    python equalcoils.py [--check] [--links] [MPN ...]          (all records of the two classes without names)

Makers of small coils and beads print each other's ratings tables, and one maker prints one chip under several series and tolerances.
`mark` writes the fields of equaltables.py and equalcurves.py: into a param `same_as`, the MPN that stands for the parts of one maker with the
same case, nominal value and table row, and `shared_as`, the MPN that stands for the same value over all makers that share the table; into a curve
`same_as`, which may name a part of another maker. The record that stands for a group (first by name) does not have the field, so
    p.get('shared_as', p.get('same_as', mpn))         names the evidence of a param,
    c.get('same_as', mpn)                             that of a curve,
and a fit counts each name once. A note names the part of the other maker. The numbers of a marked record are still those of its own sheet.

Two series of different makers and the same case share a column (resistance, resonance, Q, rated current) when it agrees at SHARE of the nominal
values both have, with at least VALUES different numbers, and share their table when that holds for two columns: one column of round numbers
agrees by chance. Within a maker every column both parts have must agree, two at least. Curves are equal when they stay within their reading
errors over half of the longer one (errors in percent: at every point, so that a common nominal value is not enough); between makers only where the tables are shared or two curves of the parts agree.
Run it after the generators, which write records without the fields; only the named records are written, the others are compared. --links prints the series.
"""
import argparse
import re
import sys
from collections import defaultdict
from itertools import combinations

import numpy as np

import _haslam  # noqa: F401
from chosen import value
from haslam.parts import library as partlib

COLUMNS = {'dcr_mohm':'resistance','srf_MHz':'resonance','quality_factor_ratio':'Q','irms_A':'rated current','rated_current_A':'rated current'}
SHARE,CELLS,VALUES = .75,4,3
NOTE = 'Equal to the table of another maker: '


def columns(record):
    """{column: (key, {field: number})} of what a table prints; values read off curves are left out."""
    out = {}
    for k,c in COLUMNS.items():
        p = record.get('params',{}).get(k)
        if p and c not in out and p.get('method','table')=='table':
            out[c] = k,{f:p[f] for f in ('min','typ','max') if f in p and not (k=='srf_MHz' and f=='typ' and 'SimSurfing' in p.get('cond',''))}
    return out


def equal(a,b):
    """Whether two cells hold the same number; a least value is not a typical one."""
    both = a[1].keys()&b[1].keys()
    return bool(both) and all(abs(a[1][f]-b[1][f])<=.005*max(abs(a[1][f]),abs(b[1][f])) for f in both)


def merged(nodes,alike):
    """The groups of `nodes` that `alike` joins, also through others."""
    left,out = list(nodes),[]
    while left:
        group = [left.pop(0)]
        for g in group:                             # grows while it is read
            near = [q for q in left if alike(g,q)]
            group += near
            left = [q for q in left if q not in near]
        out.append(group)
    return out


class Part:
    def __init__(self,record):
        self.r,self.mpn,self.maker = record,record['mpn'],record['manufacturer'].split()[0]
        self.nominal = float(f'{value(record):.4g}')
        self.place = record['class'],record['package']['name'].split()[0]
        self.series = self.maker,record.get('family',''),*self.place
        self.cells = columns(record)

    def twin(self,other):
        """One row of one maker, printed again for another series or tolerance."""
        both = self.cells.keys()&other.cells.keys()
        return self.maker==other.maker and len(both)>1 and all(equal(self.cells[c],other.cells[c]) for c in both)


def usable(record):
    if record.get('status')=='board record' or not record.get('package',{}).get('name') or not record.get('family'):
        return False
    try:
        return value(record)>0
    except (KeyError,ValueError):
        return False


def links(parts):
    """{frozenset of two series: {column: (nominal values that agree, compared)}} of the tables makers share."""
    by = defaultdict(lambda:defaultdict(list))
    for p in parts:
        by[p.series][p.nominal].append(p)
    out = {}
    for a,b in combinations(sorted(by),2):
        if a[0]==b[0] or a[2:]!=b[2:]:
            continue
        both = by[a].keys()&by[b].keys()
        found = {}
        if len(both)<CELLS:
            continue
        for c in dict.fromkeys(COLUMNS.values()):
            n,seen,numbers = 0,0,set()
            for v in both:
                pairs = [(p.cells[c],q.cells[c]) for p in by[a][v] for q in by[b][v] if c in p.cells and c in q.cells]
                seen += bool(pairs)
                hit = next((p for p,q in pairs if equal(p,q)),None)
                if hit:
                    n += 1
                    numbers.add(tuple(sorted(hit[1].items())))
            if n>=max(CELLS,SHARE*seen) and len(numbers)>=VALUES:
                found[c] = n,seen
        if len(found)>1:
            out[frozenset((a,b))] = found
    return out


def error(curve):
    """Reading error of a curve: (share of the value, absolute)."""
    m = re.match(r'\+-([\d.e-]+) ?(%?)',curve.get('uncertainty',''))
    return (0.,0.) if not m else (float(m[1])/100,0.) if m[2] else (0.,float(m[1]))


def alike(a,b):
    """Whether two curves of one name are the same line."""
    if (a['x'],a['y'])!=(b['x'],b['y']):
        return False
    if a['points']==b['points']:
        return len(a['points'])>1
    if 'digitized' not in (a.get('method'),b.get('method')) or min(len(a['points']),len(b['points']))<5:
        return False
    (xa,ya),(xb,yb) = (np.array(c['points'],float).T for c in (a,b))
    if min(xa[0],xb[0])>0:
        xa,xb = np.log(xa),np.log(xb)
    lo,hi = max(xa[0],xb[0]),min(xa[-1],xb[-1])
    if hi-lo<.5*max(np.ptp(xa),np.ptp(xb)):
        return False
    x = np.linspace(lo,hi,80)
    u,v = np.interp(x,xa,ya),np.interp(x,xb,yb)
    (ra,da),(rb,db) = error(a),error(b)
    if ra+rb:                                           # every value counts: equal nominal values alone make the plateau agree
        return bool((np.abs(u-v)<=da+db+(ra+rb)*np.maximum(np.abs(u),np.abs(v))).all()) and np.ptp(u)>5*(da+db)
    return bool(np.quantile(np.abs(u-v),.95)<=da+db) and np.ptp(u)>5*(da+db)


def groups(records):
    """({(MPN, key): (same_as, shared_as)}, {(MPN, curve): same_as}, links) over {MPN: record}."""
    parts = [Part(r) for _,r in sorted(records.items()) if usable(r)]
    linked = links(parts)
    rows,lines = {},{}
    by = defaultdict(list)
    for p in parts:
        by[p.place,p.nominal].append(p)
    for group in by.values():
        sets = merged(group,lambda p,q:p.twin(q))
        own = {p.mpn:min(q.mpn for q in g) for g in sets for p in g}
        for c in dict.fromkeys(COLUMNS.values()):
            for g in merged([p for p in group if c in p.cells],
                            lambda p,q:own[p.mpn]==own[q.mpn] or c in linked.get(frozenset((p.series,q.series)),()) and equal(p.cells[c],q.cells[c])):
                head = min(p.mpn for p in g)
                for p in g:
                    o = own[p.mpn] if c in next(q for q in group if q.mpn==own[p.mpn]).cells else p.mpn
                    rows[p.mpn,p.cells[c][0]] = o if o!=p.mpn else None,head if head not in (p.mpn,o) else None
        curves = {p.mpn:p.r.get('curves',{}) for p in group}
        common = {}
        for p,q in combinations(group,2):
            names = {n for n in curves[p.mpn].keys()&curves[q.mpn].keys() if alike(curves[p.mpn][n],curves[q.mpn][n])}
            if p.maker==q.maker or len(names)>1 or frozenset((p.series,q.series)) in linked:
                common[frozenset((p.mpn,q.mpn))] = names
        for n in {n for c in curves.values() for n in c}:
            for g in merged([p.mpn for p in group if n in curves[p.mpn]],lambda a,b:n in common.get(frozenset((a,b)),())):
                lines.update({(m,n):min(g) if m!=min(g) else None for m in g})
    return rows,lines,linked


def mark(records,only=None):
    """Write the fields and the note into the records {MPN: record} named in `only` (all without it)."""
    rows,lines,_ = groups(records)
    for m in records if only is None else only:
        r = records[m]
        far = defaultdict(list)
        for k,p in r.get('params',{}).items():
            if k in COLUMNS:
                for field,head in zip(('same_as','shared_as'),rows.get((m,k),(None,None))):
                    p.pop(field,None)
                    if head:
                        p[field] = head
                if 'shared_as' in p:
                    far[p['shared_as']].append(k)
        for n,c in r.get('curves',{}).items():
            c.pop('same_as',None)
            if lines.get((m,n)):
                c['same_as'] = lines[m,n]
                if records[c['same_as']]['manufacturer'].split()[0]!=r['manufacturer'].split()[0]:
                    far[c['same_as']].append(n)
        notes = [n for n in r.get('notes',[]) if not n.startswith(NOTE)]
        if far:
            said = '; '.join(f"{', '.join(ks)} as {h} ({records[h]['manufacturer']})" for h,ks in sorted(far.items()))
            notes.insert(max(len(notes)-1,0),f'{NOTE}{said}. One of them took it over, or both sell one chip: it is one piece of evidence (shared_as, same_as).')
        if notes or 'notes' in r:
            r['notes'] = notes


def load():
    paths,records = {},{}
    for kind in ('inductor','ferrite_bead'):
        for path in sorted((partlib.ROOT/kind).glob('*.json')):
            r = partlib.load(path)
            paths[r['mpn']],records[r['mpn']] = path,r
    return paths,records


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--check',action='store_true',help='write nothing, name the records that would change')
    ap.add_argument('--links',action='store_true',help='print the series that share a table, write nothing')
    a = ap.parse_args(argv)
    paths,records = load()
    if a.links:
        for pair,found in sorted(groups(records)[2].items(),key=lambda x:sorted(x[0])):
            x,y = sorted(pair)
            print(f'{x[1]} = {y[1]} ({x[3]}): '+', '.join(f'{c} {n} of {seen}' for c,(n,seen) in found.items()))
        return 0
    unknown = [m for m in a.parts if m not in records]
    if unknown:
        ap.error('no inductor or bead of the library: '+', '.join(unknown[:5]))
    only = a.parts or list(records)
    mark(records,only)
    changed = [m for m in only if partlib.load(paths[m])!=records[m]]
    for m in changed:
        if a.check:
            print(m)
        else:
            partlib.write(paths[m],records[m])
    print(f'{len(changed)} of {len(only)} records '+('would change' if a.check else 'written'))
    return 1 if a.check and changed else 0


if __name__=='__main__':
    sys.exit(main())
