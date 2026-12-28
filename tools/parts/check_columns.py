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
            ciss='input capacitance',coss='output capacitance',crss='reverse transfer capacitance',hfe='current gain dc hfe',vce='collector-emitter saturation',ft='transition frequency ft gain-bandwidth current-gain bandwidth',vi='input voltage',iceo='cut-off collector-emitter iceo',ices='cut-off collector-emitter ices',nf='noise figure',t='turn-on turn-off time',cob='output capacitance ccb',cib='input capacitance ceb emitter',vbe='base-emitter be',storage='storage',fall='fall',rise='rise',icbo='icbo cut-off collector-base',iebo='iebo cut-off emitter-base',
            vz='zener voltage',zz='impedance',rg='gate resistance',dcr='resistance dc',isat='saturation current',irms='rated heat current',srf='self resonant frequency')


# the unit printed after the numbers of a row, by the last part of the key; a row with another kind of unit is another quantity's
KIND = dict(V='V',mV='V',A='A',mA='A',uA='A',nA='A',MHz='Hz',kHz='Hz',GHz='Hz',pF='F',nF='F',ns='s',us='s',ms='s',nC='C',W='W',mW='W',kohm='ohm',mohm='ohm',ohm='ohm',ratio='',dB='dB')
UNIT = re.compile(r'(?:[kMGmnpuµμ]?(V|A|Hz|F|s|C|W|Ω|ohm|OHM)|(dB))')
GAIN = re.compile(r'\bh ?fe\b|\bfe ?\(|current gain(?!.?bandwidth)',re.I)
RATED = 'vceo_max_V','vces_max_V','vcbo_max_V','vebo_max_V'
GENERIC = set('voltage current resistance time supply input output charge thermal on off minimum maximum capacitance high low'.split())


def words(pdf,page):
    """The words of a page with their places in points, y down."""
    out = subprocess.run(['pdftotext','-bbox','-f',str(page),'-l',str(page),str(pdf),'-'],capture_output=True,text=True).stdout
    return joined(plain([q for w in [Word(*map(float,m.groups()[:4]),symbols(html.unescape(m[5])))
            for m in re.finditer(r'<word xMin="([\d.-]+)" yMin="([\d.-]+)" xMax="([\d.-]+)" yMax="([\d.-]+)">(.*?)</word>',out)] for q in split(w)]))


def split(w):
    """A word that holds tabs (Central's tables: `10 <tab> 60`): its parts, the first where it begins, the last where it ends."""
    t = w.text.split()
    if '\t' not in w.text or not t:
        return [w._replace(text=w.text.strip())]
    size = [.55*len(x)*(w.y1-w.y0) for x in t]
    at = [w.x0+(w.x1-w.x0-size[-1])*i/max(len(t)-1,1) for i in range(len(t))]
    return [Word(a,w.y0,a+s,w.y1,x) for a,s,x in zip(at,size,t)]


def symbols(text):
    """Characters of the Symbol font in their private place (U+F020..) as plain ones."""
    return ''.join(chr(ord(c)-0xf000) if 0xf020<=ord(c)<0xf07f else c for c in text)


def plain(page):
    """The words, those of a font whose characters come out 29 places too low (Micro Commercial's) read back; "Collector" shows it."""
    if not any('&ROOHFWRU' in w.text for w in page):
        return [w._replace(text=re.sub('[−–‐‑－\x00-\x08\x0e-\x1f]','-',w.text)) for w in page]          # a minus sign without a code of its own
    return [w._replace(text=''.join(chr(ord(c)+29) if ord(c)<0x63 else c for c in w.text)) if not re.fullmatch('min|typ|max|units?',w.text,re.I) else w for w in page]


def joined(page):
    """The words, those of a letter-spaced page (Panjit's: every letter a word of its own) put together where the gap is narrower than a space."""
    if len(page)<50 or sum(len(w.text)==1 for w in page)<.6*len(page):
        return page
    out = []
    for w in page:
        a = out[-1] if out else None
        if a and abs(a.y0-w.y0)<.5 and abs(a.y1-w.y1)<.5 and -3<w.x0-a.x1<.2*(w.y1-w.y0) and not (a.text.isalpha() and w.text.isdigit()):
            out[-1] = Word(a.x0,a.y0,w.x1,a.y1,a.text+w.text)
        else:
            out.append(w)
    return out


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
    """[(limit, word)] when the line holds two or three of the headings, each once or as a set for each of two parts; [] for any other line."""
    found,i = [],0
    while i<len(line):
        for n in (1,2,3):                           # also in pieces: `MA X .`
            part = line[i:i+n]
            if len(part)==n and all(b.x0-a.x1<6 for a,b in zip(part,part[1:])):
                k = [k for k,pattern in HEAD.items() if re.fullmatch(pattern,''.join(w.text for w in part).strip('()*'),re.I)]
                if k:
                    found.append((k[0],Word(part[0].x0,part[0].y0,part[-1].x1,part[0].y1,'')))
                    i += n-1
                    break
        i += 1
    names = [k for k,_ in found]
    one = names[:len(set(names))]
    whole = len(one)>1 and names==one*(len(names)//len(one)) and one==[k for k in LIMITS if k in one]
    return found if whole and found[len(one)-1][1].x0-found[0][1].x0>12 else []


def rows(page):
    """(numbers, words of the line, words of the lines around it, line as text, unit) of each table row; numbers = [(value, sign, column)].
    A label or condition cell that spans rows stands on a line of its own, before or after the row."""
    table = 0
    head,out,unit = [],[],None
    for y,line in lines(page):
        plain = ' '.join(w.text for w in line)
        h = heading(line)
        if h or re.search(r'\bUNITS?\b|\bVALUE\b|单位',plain,re.I) and len(line)<12 and not any(number(w.text) for w in line) or re.match(r'[1-9]\d*(\.\d+)+\.? [A-Z][A-Za-z]{3}',plain):
            unit = next(((w.x0+w.x1)/2 for w in line if re.fullmatch(r'units?|单位',w.text,re.I)),None)
            head = head+h if h and head and h[0][1].x0>head[-1][1].x1+30 else h        # beside it (a table of dimensions), or the next table, perhaps with columns of another kind
            table += 1
        elif head:
            out.append((table,cells_of(line,head),tokens(plain),plain,unit_of(line,head,unit)))
    for i,(t,cells,text,plain,unit) in enumerate(out):
        if cells:
            yield cells,text,set().union(*(r[2] for r in out[max(i-3,0):i+3] if r[0]==t))-text,plain,unit


def unit_of(line,head,at):
    """The kind of unit ('V', 'Hz', ..) a row prints: under the heading UNIT at the place `at`, else right after its last number under a
    heading; None when no unit stands there."""
    cells = cells_of(line,head,True)
    if cells:
        after = [w for w in line if abs((w.x0+w.x1)/2-at)<20] if at else [w for w in line[cells[-1]+1:] if w.text!='-'][:1]
        for m in filter(None,(UNIT.fullmatch(w.text) for w in after)):
            return {'Ω':'ohm','OHM':'ohm'}.get(m[1] or m[2],m[1] or m[2])


def cells_of(line,head,where=False):
    """[(value, sign, column)] of the numbers of a line that stand under a heading; with `where` their places in the line."""
    at = sorted((w.x0+w.x1)/2 for _,w in head)
    pitch = min(b-a for a,b in zip(at,at[1:]))
    cells = []
    for i,w in enumerate(line):
        n,left = number(w.text),line[i-1] if i else None
        if not n or left and w.x0-left.x1<4 and not re.fullmatch(r'[-—]+|±|[-+±]?[\d.]+%?',left.text):
            continue                                # inside running text
        if left and left.text=='-' and w.x0-left.x1<5 and n[1]=='':
            n = n[0],'-'
        off,k = min((min(abs(w.x0-c.x0),abs(w.x1-c.x1),abs(w.x0+w.x1-c.x0-c.x1)/2),k) for k,c in head)
        if off<.6*pitch:
            cells.append(i if where else (*n,k))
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
            for cells,text,around,shown,unit in known[p['src'],page]:
                if unit is not None and not key.endswith('_ratio') and unit!=KIND.get(key.rsplit('_',1)[-1],unit) or GAIN.search(shown) and not key.startswith(('hfe','match','ft')):
                    continue
                where = columns(p,cells)
                if where and key in RATED and re.search(r'break|BV|BR',shown,re.I):
                    where = {k:at|{'max'}&{'max' for c in at if c=='min'} for k,at in where.items()}     # the rating is the smallest breakdown voltage
                if where and key.startswith(('vi_on','vi_off')):
                    where = {k:at|{'min','max'} if at&{'min','max'} else at for k,at in where.items()}      # stored as the guarantee: off at or below, on at or above
                if where:
                    score = sum(1 if w in GENERIC else 2 for w in want&text)+sum(.5 if w in GENERIC else 1 for w in want&around)+.7*len(cond&text)
                    score += 2*(score>=1 and names(record['mpn'],shown))
                    found.append((score,fits(p,where,cells),where,page,shown))
        best = max((f[0] for f in found),default=0)
        if best<2:                                  # too little to call a wrong one, but the number stands in no other column of the page
            compared += bool(found) and all(f[1] for f in found)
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
