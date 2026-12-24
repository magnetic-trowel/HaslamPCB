#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Values of a part record whose printed column is not the one stored: a minimum kept as `typ`, a typical as `max`.

    python check_columns.py CACHE [--class controller] [--sheet FILE.pdf] [MPN | RECORD.json ...]

CACHE is searched for the data sheet by the SHA-256 the record names; --sheet gives the file for one record instead.
The generators check that a number is printed on its page, not where. This looks for the row of the param on the page of
its `loc`, by its numbers and by the words of its key and condition, and compares each number's place with the headings
MIN, TYP and MAX above it. It prints, for each hit, the key, the values stored, the columns found and the row.

A hit is a row to look at in the rendered page, not a verdict: the row may be another one with the same number. No hit is
no proof either: params without a row of their own (figures, running text, computed, model) are skipped, and the last
line says how many were compared. Exit status 1 with hits.
"""
import argparse
import hashlib
import html
import re
import subprocess
import sys
from collections import namedtuple
from pathlib import Path

import _haslam  # noqa: F401
from haslam.parts import library as partlib

Word = namedtuple('Word','x0 y0 x1 y1 text')
LIMITS = ('min','typ','max')
HEAD = dict(min=r'min(imum)?\.?|最小值?',typ=r'(typ(ical)?|nom(inal)?)\.?|典型值?',max=r'max(imum)?\.?|最大值?')
SKIP = {'model','computed','digitized','vendor-data','fit','text'}
NUMBER = re.compile(r'([-+±]?)(\d{1,3}(?:,\d{3})+|\d+)?(\.\d+)?(%|[a-zA-ZΩ°µμ/]{0,4})')
# words a sheet uses for the parts of a key
SAYS = dict(reference='feedback fb voltage reference vref vfb',en='en enable ce shdn shutdown',clock='switching frequency oscillator fsw fosc',uvlo='undervoltage uvlo lockout under',
            tsd='thermal shutdown overtemperature',tj='junction temperature',switch='resistance on rds switch mosfet fet',mohm='resistance on',rds='resistance on-state drain source rds',
            quiescent='quiescent supply current iq',shutdown='shutdown current',soft='soft-start soft start time tss',on='on-time on time',off='off-time off time',min='minimum',max='maximum',
            high='high high-side rising',low='low low-side falling',limit='limit current ilim',bias='bias leakage input',leakage='leakage',pg='power good pg',ovp='overvoltage over ovp',
            hysteresis='hysteresis',start='start start-up startup',delay='delay',gm='transconductance',ea='error amplifier',theta='thermal resistance',dropout='dropout',vin='input supply voltage',
            vout='output voltage',output='output voltage',vf='forward voltage',ir='reverse leakage current',cj='capacitance junction diode',vbr='breakdown voltage',vclamp='clamping voltage',
            vgs='gate threshold gate-source',th='threshold',qg='gate charge total',qgs='gate-source charge',qgd='gate-drain charge miller',qrr='reverse recovery charge',qoss='output charge',
            ciss='input capacitance',coss='output capacitance',crss='reverse transfer capacitance',hfe='current gain dc hfe',vce='collector-emitter saturation',vbe='base-emitter',ft='transition frequency',
            vz='zener voltage',zz='impedance',rg='gate resistance',dcr='resistance dc',isat='saturation current',irms='rated heat current',srf='self resonant frequency')


GENERIC = set('voltage current resistance time supply input output charge thermal on off minimum maximum capacitance high low'.split())


def words(pdf,page):
    """The words of a page with their places in points, y down."""
    out = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,text=True).stdout
    return [Word(*map(float,m.groups()[:4]),re.sub('[−–‐‑－]','-',html.unescape(m[5])))
            for m in re.finditer(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>',out)]


def lines(page):
    """Words grouped into lines by the middle of their height, left to right."""
    out = []
    for w in sorted(page,key=lambda w:(w.y0+w.y1,w.x0)):
        y = (w.y0+w.y1)/2
        if out and abs(y-out[-1][0])<.35*(w.y1-w.y0):
            out[-1][1].append(w)
        else:
            out.append((y,[w]))
    return [(y,sorted(l,key=lambda w:w.x0)) for y,l in out]


def number(word):
    """(value, sign) of a printed number, a short unit joined to it allowed; None for anything else."""
    m = NUMBER.fullmatch(word)
    if not m or not (m[2] or m[3]):
        return None
    return float((m[2] or '0').replace(',','')+(m[3] or '')),m[1]


def tokens(text):
    return set(re.findall(r'[a-z][a-z-]+|\d+(?:\.\d+)?',text.lower()))


def heading(line):
    """{limit: word} when the line holds two or three of the headings, each once."""
    found = {}
    for w in line:
        for k,pattern in HEAD.items():
            if re.fullmatch(pattern,w.text.strip('()'),re.I):
                if k in found:
                    return {}
                found[k] = w
    xs = [found[k].x0 for k in LIMITS if k in found]
    return found if len(xs)>1 and xs==sorted(xs) and max(xs)-min(xs)>12 else {}


def rows(page):
    """(numbers, words of the line, words of the lines around it, line as text) of each table row; numbers = [(value, sign, column)].
    A label or condition cell that spans rows stands on a line of its own, before or after the row."""
    table = 0
    head,out = {},[]
    for y,line in lines(page):
        plain = ' '.join(w.text for w in line)
        h = heading(line)
        if h or re.search(r'\bUNITS?\b|\bVALUE\b|单位',plain,re.I) and len(line)<12 or re.match(r'\d+(\.\d+)+\.? [A-Z]',plain):
            head = h                                # the next table, perhaps with columns of another kind
            table += 1
        elif head:
            out.append((table,cells_of(line,head),tokens(plain),plain))
    for i,(t,cells,text,plain) in enumerate(out):
        if cells:
            yield cells,text,set().union(*(r[2] for r in out[max(i-3,0):i+3] if r[0]==t))-text,plain


def cells_of(line,head):
    """[(value, sign, column)] of the numbers of a line that stand under a heading."""
    at = sorted((w.x0+w.x1)/2 for w in head.values())
    pitch = min(b-a for a,b in zip(at,at[1:]))
    cells = []
    for i,w in enumerate(line):
        n,left = number(w.text),line[i-1] if i else None
        if not n or left and w.x0-left.x1<4 and not re.fullmatch(r'[-—]+|±|[-+±]?[\d.]+%?',left.text):
            continue                                # inside running text
        if left and left.text=='-' and w.x0-left.x1<5 and n[1]=='':
            n = n[0],'-'
        off = {k:min(abs(w.x0-c.x0),abs(w.x1-c.x1),abs(w.x0+w.x1-c.x0-c.x1)/2) for k,c in head.items()}
        k = min(off,key=off.get)
        if off[k]<.6*pitch:
            cells.append((*n,k))
    return cells


def same(a,b):
    return any(abs(a*k-b)<=1e-4*max(abs(b),1e-12) for k in (1,1e3,1e-3,1e6,1e-6))


def columns(param,cells):
    """{limit: columns its number stands in} for a row that holds every number of the param, else None."""
    out = {}
    for k in LIMITS:
        if k not in param:
            continue
        v = param[k]
        at = {c for n,sign,c in cells if same(n,abs(v)) and not (v>0 and sign=='-' and any(param.get(q,0)<0 for q in LIMITS))
              and not (v<0 and sign not in ('-','±') and any(s=='-' for _,s,_ in cells))}
        if any(same(n,abs(v)) and sign=='±' for n,sign,_ in cells):
            at |= {'min','max'}
        if not at:
            return None
        out[k] = at
    return out


def fits(param,where,cells):
    if all(k in at for k,at in where.items()):
        return True
    # a magnitude taken from negative numbers, or negatives printed largest magnitude last
    turned = dict(min='max',max='min',typ='typ')
    return any(s=='-' for _,s,_ in cells) and all(turned[k] in at for k,at in where.items())


def pages_of(loc):
    out = []
    for m in re.finditer(r'\b(?:pp?\.|pages?) ?(\d+)(?: ?(?:-|to|and|,) ?(\d+))?',loc):
        a,b = int(m[1]),int(m[2] or m[1])
        out += range(a,b+1) if a<=b<a+8 else [a]
    return out


def names(mpn,row):
    """True when the row carries the part's own type number, whole or without its packing code."""
    squeeze = lambda t:re.sub(r'[^A-Z0-9]','',t.upper())
    return any(len(w)>=6 and squeeze(mpn).startswith(w) and re.search(r'\d',w) for w in map(squeeze,row.split()))


def check(record,sheets):
    """(hits, params compared); sheets maps a source id to a function page -> words. A hit is (key, param, columns, page, row)."""
    hits,compared,known = [],0,{}
    for key,p in record['params'].items():
        pages = pages_of(p.get('loc',''))
        if p.get('method') in SKIP or p['src'] not in sheets:
            continue
        pages = pages or range(3,16)                 # a loc that names the table only
        want = set().union(*(tokens(SAYS.get(t,t)) for t in key.split('_')[:-1]))
        cond = tokens(p.get('cond',''))
        found = []
        for page in pages:
            if (p['src'],page) not in known:
                known[p['src'],page] = list(rows(sheets[p['src']](page)))
            for cells,text,around,shown in known[p['src'],page]:
                where = columns(p,cells)
                if where:
                    score = sum(1 if w in GENERIC else 2 for w in want&text)+sum(.5 if w in GENERIC else 1 for w in want&around)+.7*len(cond&text)
                    score += 2*(score>=1 and names(record['mpn'],shown))
                    found.append((score,fits(p,where,cells),where,page,shown))
        best = max((f[0] for f in found),default=0)
        if best<2:
            continue
        compared += 1
        near = [f for f in found if f[0]>=best-.1]
        if not any(f[1] for f in near):
            hits.append((key,p,*near[0][2:]))
    return hits,compared


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('part',nargs='*')
    ap.add_argument('--class',dest='cls')
    ap.add_argument('--sheet',type=Path)
    a = ap.parse_args(argv)
    records = [partlib.load(p) for p in a.part if p.endswith('.json')]
    names = {p for p in a.part if not p.endswith('.json')}
    if names or a.cls:
        records += [r for r in map(partlib.load,partlib.records()) if (r['mpn'] in names or not names) and a.cls in (None,r['class'])]
    files = {} if a.sheet else {hashlib.sha256(p.read_bytes()).hexdigest():p for p in sorted(a.cache.rglob('*.pdf'))}
    bad = total = missing = 0
    for r in records:
        sheets = {}
        for s in r['sources']:
            pdf = a.sheet or files.get(s['sha256'])
            if pdf and s['kind']=='datasheet':
                sheets[s['id']] = lambda page,pdf=pdf:words(pdf,page)
        missing += not sheets
        hits,n = check(r,sheets)
        total += n
        for key,p,where,page,shown in hits:
            bad += 1
            stored = '/'.join(f'{p[k]:g}' if k in p else '' for k in LIMITS)
            printed = ', '.join(f'{p[k]:g} under {" or ".join(sorted(at,key=LIMITS.index)).upper()}' for k,at in where.items())
            print(f"{r['mpn']} {key}: stored {stored}; printed {printed} | p. {page}: {shown[:150]}")
    print(f'{len(records)} records, {total} params compared, {bad} to look at, {missing} records without a cached data sheet')
    return bool(bad)


if __name__=='__main__':
    sys.exit(main())
