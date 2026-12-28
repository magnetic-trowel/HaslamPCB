# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which parts the corpus boards name most, and which of them have a record here.

    python corpus_coverage.py CENSUS.jsonl [--class diode] [--top 60] [--missing] [--summary] [--parts DIR]

CENSUS.jsonl comes from tools/research/physics/corpus_part_census.py. A part counts once per project
(repository), so forks of a file or revisions in one repository do not multiply it. Values are free text,
compared as letters and digits only. A name is matched to a record in one of three ways:

- exact: the name starts with the record's stem (the MPN without packing codes), and no digit follows;
- family, by a library symbol's own name: KiCad calls the NCP1117ST33T3G `NCP1117-3.3_SOT223`; SYMBOL lists
  the spellings that are not the start of any MPN, with bare `7805` and its like, made by many, read as ST's;
- family: the record's stem starts with the name, which must itself look like a part number (`1N4007` for
  1N4007G, `SI2302` for Si2302DDS). The board did not say which variant it uses, so this is weaker.

The board's reference letter gives the class, so `mosfet` counts every transistor, bipolar ones included.
A capacitor with a value matches a record of the same capacitance and case size. --summary prints only,
per class, how many (project, part name) pairs have a record; --parts reads the records of another
checkout, for a before and after.
"""
import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library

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
    s = re.split(r'[,/#]| \(',mpn)[0]            # `MMBT3904 (Panjit)`: the maker of a type number several print
    s = re.sub(r'-(7|13|7-F|13-F|T1-GE3|LF-Z|Z|G1|E3|M3|E2|TR|T|E3-08)$','',s)
    s = re.sub(r'(TRPBF|NT1G|T1G|T3G|NTAG|LT1G|XNR|ATMA1|DDAR|DDCR|DRLR|DGKR|DSJR|DRVR|RNRR|RHLR|DSCR|RNMR|RWUR|RNWR|DBVR|PWPR|RGTR|DSGR|DGQR|DLAR|ARNSR|NXR|DQAR|DRTR|DPYR|DPLR|DYAR|DBZR|DCKR|DRYR|RVZR|MR6T1G|HMR6T1G|UPXV6T1G|MUTAG|ST5G|ADR2G|DR|KTR|AKTR|AKTTR)$','',s)
    s = re.sub(r'(TRG1|PDBVR|DCYR|(?<=\d)TR|(?<=\d)YM5(-TR)?|MR-G|M5G-N|ACPK|(?<=[A-Z]{2}\d{4}-\d\d)G(J5|B))$','',s)
    s = re.sub(r'^(LM1117|LP5907)(MPX|MFX)',r'\1',s)      # TI puts the package before the voltage
    return plain(s)


BIPOLAR = set()          # MPNs of the bipolar records read by main
PARTLIKE = re.compile(r'(?=.*[A-Z])[A-Z0-9]*\d{3}[A-Z0-9]*|[A-Z]{2,4}\d{2}[A-Z]?')


# What may follow a transistor's type number for it to be the same chip in the same package: BC847BS is a dual, BC847BW is SC-70
SAME = re.compile(r'(L|LT\d\w*|T[13]G?|G|TR\w*|TA\w*|TF\w*|TP|BU|RL\w*|ZL\w*|SOT23\w*|E6327\w*|[NP][NP][NP])?$')


def joined(name,mpn):
    """Whether the MPN goes on after that name with a separator: BC817 and BC817-25LT1G."""
    m = re.match(r'\W*'.join(map(re.escape,name)),mpn.upper())
    return bool(m) and not mpn[m.end():][:1].isalnum()


# symbol names of the KiCad libraries, in plain() form, and the start of the MPNs they stand for
SYMBOL = [(re.compile(a),b) for a,b in (
    (r'1N5819S4(?:SOD123)?',r'1N5819HW'),(r'1N5822SS34(?:SMA)?',r'SS34'),(r'M7(?:SMA|DO214AC)?',r'S1M'),(r'M4(?:SMA|DO214AC)?',r'S1G'),(r'PESD1CAN\w*',r'PESD1CAN'),(r'P?SM712\w*',r'CDSOT23SM712'),(r'AP(62\d0[01])TSOT\w*',r'AP\1'),(r'SP050(\d)\w*',r'SP050\1'),
    (r'BC337(16|25|40)?(?:TO92)?',r'BC337\1'),(r'NCP1117(\d\d)SOT223',r'NCP1117ST\1'),(r'AP1117(\d\d)(SOT223)?',r'AP1117E\1'),(r'LM78(\d\d)TO220',r'LM78\1CT'),(r'XC6206PXXXMR',r'XC6206P'),
    (r'AP2112(\d\d)',r'AP2112K\1'),(r'MCP1700(\d{4}E)SOT23',r'MCP1700T\1'),(r'MCP1702(\d{4}E)SOT23',r'MCP1702T\1'),
    (r'(MCP7383[12])(\d)(OT|MC)?',r'\1T\2'),(r'(L7[89]L\d\d)(?:SOT89|TO92|SO8)?',r'\1'),
    (r'AZ1117(?:C?H?)(\d\d)V?(?:TRG1)?(?:SOT2233)?',r'AZ1117CH\1'),(r'AZ1117E(?:H?)(\d\d)V?(?:TRG1)?',r'AZ1117EH\1'),(r'AZ1117(EH|CH)?',r'AZ1117\1'),(r'AP2112(?:K|RT9080)?(\d\d)[VK]?',r'AP2112K\1'),
    (r'LD1117(?:SOT223|S?TR)',r'LD1117S'),(r'L(7[89]\d\d)(?:TO220)?',r'L\1C'),(r'(7[89])(L|M)?(\d\d)(?:TV|T)?',lambda m:f'L{m[1]}{m[2] or ""}{m[3]}'+('' if m[2] else 'C')),(r'LM337TO220|LM337T?',r'LM337'),(r'LM1117MP(\d\d)(?:NOPB)?',r'LM1117MPX\1'),
    (r'TPS7A4700RGWT',r'TPS7A4700RGWR'),(r'SPX3819(\d\d)',r'SPX3819M5L\1'),(r'SPX5205M5L(\d)(\d)TR?',r'SPX5205M5L\1\2'),(r'TLV1117(\d\d)',r'TLV1117LV\1'),
    (r'MCP1700X330XXTT',r'MCP1700T3302ETT'),(r'XC6206P(\d\d)',r'XC6206P\1'),(r'XC6206PXXXMRREGULATORLINEAR',r'XC6206P'))]


def matches(name,records):
    """[(mpn, how)] of the records a plain name stands for; exact ones alone when there are any."""
    n = name.lstrip('#')
    exact = [m for s,m in records if len(s)>3 and n.startswith(s) and not n[len(s):][:1].isdigit() and (m not in BIPOLAR or SAME.match(n[len(s):]))]
    if exact:
        return [(m,'exact') for m in exact]
    for pattern,start in SYMBOL:
        t = pattern.fullmatch(n)
        if t:
            return [(m,'family') for s,m in records if s.startswith(start(t) if callable(start) else t.expand(start))]
    return [(m,'family') for s,m in records if len(n)>3 and PARTLIKE.fullmatch(n) and s.startswith(n) and not (n[-1].isdigit() and s[len(n):][:1].isdigit() and not joined(n,m))]


def main(argv=None):
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument('census',type=Path)
    a.add_argument('--class',dest='kind',choices=['capacitor','inductor','diode','mosfet','chip'])
    a.add_argument('--top',type=int,default=60)
    a.add_argument('--missing',action='store_true',help='only what has no record')
    a.add_argument('--summary',action='store_true',help='one line per class')
    a.add_argument('--parts',type=Path,default=library.ROOT)
    a = a.parse_args(argv)
    stems,sized = defaultdict(list),defaultdict(list)
    for path in sorted(a.parts.glob('*/*.json')):
        r = json.loads(path.read_text())
        if r['class']=='capacitor':
            c,size = r['params'].get('capacitance_uF',{}).get('typ'),SIZE.search(r['package']['name']) or CASE.search(r['package']['name'])
            if c and size:
                sized[f"{farads(f'{c*1e6:.0f}pF')} {size[1]}"].append(r['mpn'])
        if r['class']=='bjt':
            BIPOLAR.add(r['mpn'])
        # designers draw a protector as a diode (D) or as a chip (U)
        for kind in {'controller':['chip'],'regulator':['chip'],'bjt':['mosfet'],'protection':['diode','chip'],'zener':['diode'],'charger':['chip']}.get(r['class'],[r['class']]):
            stems[kind] += [(s,r['mpn']) for s in dict.fromkeys((stem(r['mpn']),plain(r['mpn'])))]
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
        have = {name:[(m,'value and case') for m in sized[name]] if kind=='capacitor' and name in sized else matches(name,stems[kind]) for _,_,name in rows}
        if a.summary:
            named = [(p,name) for p,_,name in rows if kind=='capacitor' and re.match(r'[\d.e-]+ [pnu]F ',name) and '?' not in name or kind!='capacitor' and PARTLIKE.fullmatch(name)]
            total = sum(p for p,_ in named)
            how = lambda *w:sum(p for p,name in named if have[name] and have[name][0][1] in w)
            print(f'{kind:10s} {len({m for _,name in named for m,_ in have[name]}):4d} records named; of {total} (project, part) pairs {how("exact","value and case")} exact, {how("family")} family: '
                  f'{(how("exact","value and case","family"))/max(total,1):.0%}')
            continue
        print(f'{kind}: {len(rows)} names\n{"projects":>8} {"boards":>7}  name -> record')
        shown = 0
        for p,b,name in rows:
            if a.missing and have[name]:
                continue
            print(f'{p:8d} {b:7d}  {name} -> {", ".join(m if how!="family" else m+" (family)" for m,how in have[name]) or "-"}')
            shown += 1
            if shown==a.top:
                break


if __name__=='__main__':
    sys.exit(main())
