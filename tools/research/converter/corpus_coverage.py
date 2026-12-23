# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which parts the corpus boards name most, and which of them have a record here.

    python corpus_coverage.py CENSUS.jsonl [--class diode] [--top 60] [--missing]

CENSUS.jsonl comes from tools/research/physics/corpus_part_census.py. A part counts once per project
(repository), so forks of a file or revisions in one repository do not multiply it. Values are free
text: a string names a part when, letters and digits only, it starts with the part's stem (STEMS, or the
MPN up to its packing suffix). Capacitors and inductors mostly carry only a value; for those the table
is value and case size.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import partlib

CLASS = {'C':'capacitor','CP':'capacitor','L':'inductor','D':'diode','CR':'diode','Z':'diode','ZD':'diode','Q':'mosfet','T':'mosfet','M':'mosfet'}
SIZE = re.compile(r'(?<!\d)(01005|0201|0402|0603|0805|1206|1210|1812|2220|2512)(?!\d)')
CASE = re.compile(r'(CP_Elec_[\d.x]+|EIA-\d{4}-\d{2}|SOD-?\d+\w*|SM[ABC]\b|SOT-?23(?:-\d)?|SOIC-8|TO-\d+)',re.I)
# a value that names a kind of part or a function, not a part
GENERIC = re.compile(r'^(d|led.*|.*_led|diode|zener|schottky|d_\w+|q_\w+|[npNP](mos|fet|pn|np).*|mosfet.*|dnp|dnf|nc|~|c|l|cp?_\w+|u|ic|jumper.*|testpoint.*|.*conn.*|\W*|red|green|blue|white|yellow|orange|rgb|amber|tvs|esd|inductor|ferrite.*)$',re.I)


def plain(s):
    return re.sub(r'[^A-Z0-9]','',s.upper())


def farads(s):
    m = re.match(r'\s*(\d+(?:[.,]\d+)?)\s*([pnuµμm])(\d*)\s*F?',s) or re.match(r'\s*(\d+(?:[.,]\d+)?)\s*([PNU])(\d*)\s*F?(?![A-Z])',s)
    if not m:
        return None
    v = float(m[1].replace(',','.')+('.'+m[3] if m[3] and '.' not in m[1] else ''))
    v *= {'p':1e-12,'n':1e-9,'u':1e-6,'µ':1e-6,'μ':1e-6,'m':1e-3}[m[2].lower()]
    return f'{v*1e6:g} uF' if v>=0.99e-7 else f'{v*1e9:g} nF' if v>=.99e-9 else f'{v*1e12:g} pF'


def stem(mpn):
    """The MPN without what a design usually leaves off: packing, finish and reel codes."""
    s = re.split(r'[,/#]',mpn)[0]
    s = re.sub(r'-(7|13|7-F|13-F|T1-GE3|LF-Z|Z|G1|E3|M3|E2|TR|T|E3-08)$','',s)
    s = re.sub(r'(TRPBF|NT1G|T1G|T3G|NTAG|LT1G|XNR|ATMA1|DDAR|DDCR|DRLR|DGKR|DSJR|DRVR|RNRR|RHLR|DSCR|RNMR|RWUR|RNWR|DBVR|PWPR|RGTR|DSGR|DGQR|DLAR|ARNSR|NXR|ADR2G|DR|KTR|AKTR|AKTTR)$','',s)
    return plain(s)


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('census',type=Path)
    a.add_argument('--class',dest='kind',choices=['capacitor','inductor','diode','mosfet','chip'])
    a.add_argument('--top',type=int,default=60)
    a.add_argument('--missing',action='store_true',help='only what has no record')
    a = a.parse_args(argv)
    stems = defaultdict(list)
    for path in sorted((Path(__file__).parent/'parts').glob('*/*.json')):
        r = json.loads(path.read_text())
        stems['chip' if r['class']=='controller' else r['class']].append((stem(r['mpn']),r['mpn']))
    projects,boards = defaultdict(set),defaultdict(set)
    names = defaultdict(lambda:defaultdict(int))
    for line in a.census.open():
        b = json.loads(line)
        for prefix,value,lib,nums,n in b['parts']:
            kind = CLASS.get(prefix,'chip')
            if prefix in ('FB','LD','DC'):
                continue
            c = farads(value) if kind=='capacitor' else None
            size = SIZE.search(lib) or CASE.search(lib)
            if kind=='capacitor' and c:
                keys = {(kind,f'{c} {size[1] if size else "?"}')}
            else:
                keys = {(kind,plain(value))} if value and not GENERIC.match(value) else set()
            keys |= {(kind,'#'+plain(x)) for x in nums} if kind in ('capacitor','inductor') else set()
            for k in keys:
                projects[k].add(b['repo'])
                boards[k].add(b['id'])
                names[k][value]+=n
    for kind in ([a.kind] if a.kind else ['chip','mosfet','diode','inductor','capacitor']):
        rows = sorted(((len(projects[k]),len(boards[k]),k[1]) for k in projects if k[0]==kind),reverse=True)
        print(f'{kind}: {len(rows)} names\n{"projects":>8} {"boards":>7}  name -> record')
        shown = 0
        for p,b,name in rows:
            have = [m for s,m in stems[kind] if len(s)>3 and name.lstrip('#').startswith(s)]
            if a.missing and have:
                continue
            print(f'{p:8d} {b:7d}  {name} -> {", ".join(have) or "-"}')
            shown += 1
            if shown==a.top:
                break


if __name__=='__main__':
    sys.exit(main())
