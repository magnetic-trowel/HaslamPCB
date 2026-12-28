# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which values of a long series the library holds, and how a generator respects that.

A catalogue series of beads or small inductors has 30 to 70 values that differ in little but the value. The library holds a choice of them; the generators read the whole table.
write() is what they end in: into the library it renews the records that are there and adds only those named on the command line; into any other folder it writes all.
A name that no record answers to is an error (absent). So

    python partgen_X.py CACHE_DIR --out /some/folder            the whole table
    python partgen_X.py CACHE_DIR --part MPN --part MPN         puts these parts into the library
    python partgen_X.py CACHE_DIR MPN MPN                       the same for the generators that take part numbers

    python chosen.py CENSUS RECORD.json [...] [--delete]        makes the choice among the records given

Kept of each series and case size (families with several sizes: a coarser step): the parts the census names, the smallest and largest value, about one value per E6 step (E3), the
smallest and largest value of each body height, and every value whose rated current lies more than 35 % outside those of the kept values next to it. Where a value is made with
several ratings, the parts with the lowest and the highest are kept. A group of no more than SMALL parts stays whole.
"""
import argparse
import collections
import json
import math
import re
import sys
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib

SMALL,JUMP = 8,1.35
SEEN = set()                # the names the generator has met in this run


def write(out,rec,named=(),*other):
    """Writes the record if it is there already, named, or bound for another folder. `other`: further names of the part, as the table prints it."""
    path,names = Path(out)/partlib.filename(rec['mpn']),{rec['mpn'],*other}
    SEEN.update(names)
    if path.parent.resolve().parent==partlib.ROOT.resolve() and not path.exists() and not names&set(named):
        return False
    partlib.write(path,rec)
    return True


def absent(named):
    """The names given on the command line for which no record came out, said aloud."""
    lost = [n for n in named if n not in SEEN]
    if lost:
        print('NOT WRITTEN, no record came out under this name: '+', '.join(lost),file=sys.stderr)
    return lost


def plain(s):
    return re.sub(r'[^A-Z0-9]','',s.upper())


def value(rec):
    """Nominal ohm of a bead, nH of an inductor."""
    if rec['class']=='inductor':
        return rec['params']['inductance_uH']['typ']*1e3
    given = [(k,q) for k,q in rec['params'].items() if re.fullmatch(r'impedance_\d+[MG]Hz_ohm',k)]
    q = min(given,key=lambda g:('max' not in g[1],g[0]!='impedance_100MHz_ohm'))[1]      # the frequency at which the table gives a tolerance, else 100 MHz
    return q['typ'] if 'typ' in q else (q['min']+q['max'])/2


def rating(rec):
    P = rec['params']
    q = P.get('irms_A') or P.get('rated_current_A') or P.get('isat_A') or {}
    return q.get('max',q.get('typ'))


def stem(rec):
    """The part number up to the end of its value code: what a design names whatever the tolerance and packing."""
    name,v = plain(rec['mpn']),value(rec)
    unit = 1e3 if rec['class']=='inductor' else 1.                 # R stands for a point in uH or in ohm, N for one in nH
    ends = []
    for m in re.finditer(r'(?=(\d+[NR]\d*|[NR]\d+|0\d0|\d{3,4}))',name):
        c = m[1]
        for n in {len(c),3} if c.isdigit() else range(2,len(c)+1):
            t,said = c[:n],[]
            if t.isdigit():
                said = [float(t[:-1])*10**int(t[-1])*(1. if unit==1. else k) for k in ((1.,) if unit==1. else (1.,1e3))]
                if t[0]=='0':
                    said += [float(t[1])]
            elif 0<len(re.sub(r'\D','',t).lstrip('0'))<=3:
                said = [float(re.sub('[NR]','.',t))*(unit if 'R' in t else 1.)]
            for x in said:
                off = abs(math.log(x/v)) if x>0 else 9.
                if off<math.log(1.35) and m.start()+n>5:             # catalogues round: 12.3 nH is called 12N
                    ends.append((round(off,3),-m.start()-n))
    return name[:-min(ends)[1]] if ends else name


def choose(records,names):
    """The part numbers to keep. `names`: part names of boards, in plain() form."""
    groups,sizes = collections.defaultdict(list),collections.defaultdict(set)
    for r in records:
        key = r['class'],r['family'],r['package']['name']
        groups[key].append(r)
        sizes[key[:2]].add(key[2])
    keep = set()
    for key,all_ in groups.items():
        if len(all_)<=SMALL:
            keep |= {r['mpn'] for r in all_}
            continue
        by = collections.defaultdict(list)
        for r in all_:
            by[value(r)].append(r)
        vs = sorted(by)
        picked = {vs[0],vs[-1]}
        heights = collections.defaultdict(list)
        for r in all_:
            heights[r['package']['body_mm'][2]].append(r)
        for h in heights.values():
            low,high = min(map(value,h)),max(map(value,h))
            picked |= {low,high}
            for v in {low,high}:                                  # the part of this height, where the value is made in several
                rs = [r for r in h if value(r)==v]
                if not any(r['mpn'] in keep for r in rs):
                    keep.add(min(rs,key=lambda r:(rating(r) or 0,r['mpn']))['mpn'])
        step = 3 if len(sizes[key[:2]])>2 else 6
        for i in range(math.ceil(step*math.log10(vs[0])),math.floor(step*math.log10(vs[-1]))+1):
            near = min(vs,key=lambda v:abs(math.log10(v)-i/step))
            if abs(math.log10(near)-i/step)<.5/step and not any(abs(math.log10(near/p))<.4/step for p in picked):
                picked.add(near)
        amps = {v:[rating(r) for r in by[v] if rating(r)] for v in vs}
        for v in vs:
            if v not in picked and amps[v]:
                beside = amps[max(p for p in picked if p<v)]+amps[min(p for p in picked if p>v)]
                if beside and not min(beside)/JUMP<=max(amps[v])<=max(beside)*JUMP:
                    picked.add(v)
        for v in picked:
            rs = sorted(by[v],key=lambda r:(rating(r) or 0,r['mpn']))
            keep |= {rs[0]['mpn'],rs[-1]['mpn']} if rating(rs[0])!=rating(rs[-1]) else {rs[0]['mpn']}
        for r in all_:
            s = stem(r)
            if any(n.startswith(s) and not n[len(s):][:1].isdigit() for n in names):
                keep.add(r['mpn'])
    return keep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('census',type=Path)
    ap.add_argument('records',nargs='+',type=Path)
    ap.add_argument('--delete',action='store_true',help='remove the files of the records not chosen')
    a = ap.parse_args(argv)
    names = {plain(str(t)) for line in a.census.read_text().splitlines() for p in json.loads(line)['parts'] for t in [p[1],p[2],*p[3]]}
    recs = {p:json.loads(p.read_text()) for p in a.records}
    keep = choose(recs.values(),{n for n in names if len(n)>5})
    count = collections.defaultdict(lambda:[0,0])
    for p,r in recs.items():
        n = count[r['class'],r['manufacturer'],r['family'],r['package']['name']]
        n[0] += 1
        n[1] += r['mpn'] in keep
        if a.delete and r['mpn'] not in keep:
            p.unlink()
    for k,(n,m) in sorted(count.items()):
        print(f'{n:4d} -> {m:3d}  '+' | '.join(k))
    print(f'{len(recs)} -> {len(keep)}')


if __name__=='__main__':
    sys.exit(main())
