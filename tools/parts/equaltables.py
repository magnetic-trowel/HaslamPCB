# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Aluminium capacitors whose ESR, impedance or ripple current repeats one figure of a ratings table: one piece of evidence, not several.

    python equaltables.py [--check] [--links] [MPN ...]          (all aluminium capacitors of the library without names)

A ratings table prints one ESR and one ripple current per can size, for several capacitances and voltages, and makers print each other's tables.
`mark` writes two fields into a param: `same_as`, the MPN that stands for the parts of one series with the same can and the same value, and
`shared_as`, the MPN that stands for the same can and value over all series that share the table. The part that stands for a group does not have the field, so
    p.get('same_as', mpn)                             names the evidence within one series,
    p.get('shared_as', p.get('same_as', mpn))         names it over all makers,
and a fit counts each name once. Two series share a table (`linked`) when the values agree in nearly all sizes and voltages both have; ESR or
impedance, impedance in the cold and ripple current are judged apart. --links prints the linked series with the counts.
Run it after the generators, which write records without the fields; only the named records are written, the others are compared.
"""
import argparse
import re
import sys
from collections import defaultdict
from itertools import combinations

import _haslam  # noqa: F401
from haslam.parts import library as partlib

FIGURE = re.compile(r'(?:(?:esr|impedance)_100kHz(?P<cold>_m\d+C)?_mohm|ripple_current_(?P<f>\d+k?Hz)_\d+C_A)$')
LENGTH = .1               # relative: makers give one can as 5 x 11 and 5 x 11.5 mm
VALUES,SHARE = 3,.75          # different equal values two series need, and the part of the compared sizes and voltages that agrees


def kind(key):
    """What a param is compared as, None for the others. ESR and impedance at 100 kHz are one kind, and so are ripple currents at any ambient
    temperature: makers print the table of a 105 °C series again for 125 °C."""
    m = FIGURE.match(key)
    return m and ('ripple '+m['f'] if m['f'] else 'ohm'+(m['cold'] or ''))


def can(record):
    """('can', diameter, length), or (case, '', height) of a chip. Radial and surface-mount versions of one can share tables too."""
    name = record['package']['name']
    m = re.search(r'([\d.]+) x (?:L )?([\d.]+) mm',name)
    return ('can',float(m[1]),float(m[2])) if m else (name[:4],'',float(record['package']['body_mm'][2]))


def value(p):
    return p.get('max',p.get('typ'))


def equal(a,b):
    return abs(a-b)<=.005*max(a,b)


def close(a,b):
    return a[:2]==b[:2] and abs(a[2]-b[2])<=LENGTH*max(a[2],b[2])


def figures(records):
    """{kind: {(maker, series, technology): [(MPN, key, can, rated voltage, value)]}}"""
    out = defaultdict(lambda:defaultdict(list))
    for m,r in sorted(records.items()):
        for k,p in r['params'].items():
            if kind(k) and value(p):
                out[kind(k)][r['manufacturer'],r['family'],r['technology']].append((m,k,can(r),r['params']['rated_V']['max'],value(p)))
    return out


def agreement(a,b):
    """(cells that agree, cells compared, different values that agree) of two series; a cell is one can at one rated voltage."""
    cells = defaultdict(lambda:[set(),set()])
    for x in a:
        for y in b:
            if x[3]==y[3] and close(x[2],y[2]):
                for i,z in enumerate((x,y)):
                    cells[x[2],x[3]][i].add(z[4])
    same = [{p for p in s for q in t if equal(p,q)} for s,t in cells.values()]
    return sum(map(bool,same)),len(cells),len(set().union(*same))


def linked(a,b):
    n,cells,values = agreement(a,b)
    return values>=VALUES and n>=SHARE*cells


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


def groups(records):
    """{(MPN, key): (same_as, shared_as)}, None where the part stands for itself or the field would repeat the other."""
    out = {}
    for series in figures(records).values():
        tables = []                     # (series, can, value, rows) of every group within one series
        for name,rows in series.items():
            for g in merged(rows,lambda x,y:x[1]==y[1] and x[2]==y[2] and equal(x[4],y[4])):
                tables.append((name,g[0][2],g[0][4],sorted(g)))
        links = {frozenset(ab) for ab in combinations(series,2) if ab[0][2]==ab[1][2] and linked(*(series[n] for n in ab))}
        by = defaultdict(list)
        for t in tables:
            by[t[1][:2]].append(t)
        for part in by.values():
            for g in merged(part,lambda x,y:frozenset((x[0],y[0])) in links and close(x[1],y[1]) and equal(x[2],y[2])):
                head = min(t[3][0][0] for t in g)
                for t in g:
                    own = t[3][0][0]
                    for m,k,*_ in t[3]:
                        out[m,k] = (own if m!=own else None,head if head not in (m,own) else None)
    return out


def mark(records,only=None):
    """Write `same_as` and `shared_as` into the params of the records {MPN: record} named in `only` (all without it)."""
    found = groups(records)
    for m in records if only is None else only:
        for k,p in records[m]['params'].items():
            if kind(k):
                for field,head in zip(('same_as','shared_as'),found.get((m,k),(None,None))):
                    p.pop(field,None)
                    if head:
                        p[field] = head


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('parts',nargs='*')
    ap.add_argument('--check',action='store_true',help='write nothing, name the records that would change')
    ap.add_argument('--links',action='store_true',help='print the series that share a table, write nothing')
    a = ap.parse_args(argv)
    paths,records = {},{}
    for path in sorted((partlib.ROOT/'capacitor').glob('*.json')):
        r = partlib.load(path)
        if str(r.get('technology')).startswith('aluminium') and r.get('status')!='board record':
            paths[r['mpn']],records[r['mpn']] = path,r
    if a.links:
        for what,series in figures(records).items():
            for x,y in combinations(series,2):
                if x[2]==y[2] and linked(series[x],series[y]):
                    n,cells,values = agreement(series[x],series[y])
                    print(f'{what}: {x[1]} = {y[1]} ({n} of {cells} sizes and voltages, {values} values)')
        return 0
    unknown = [m for m in a.parts if m not in records]
    if unknown:
        ap.error('no aluminium capacitor of the library: '+', '.join(unknown[:5]))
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
