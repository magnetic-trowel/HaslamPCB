# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board records of processors, modules and programmable logic from declared data-sheet rows.

    python partgen_board.py CACHE [NAME ...] [--show] [--census CENSUS.jsonl]

The entries are in partgen_board_mcu.py; CACHE holds chips/<sheet>.pdf with the address it came from in <sheet>.pdf.url;
a sheet name that ends in .html is a web page of the maker, one page long.
An entry: R(name, mpn, maker, class, match, sheet, revision, rows, says, used, notes=())

    name        file name of the record; `revision` has to be printed in the sheet (spaces apart)
    rows        one fact per line:  key | page | min/typ/max | factor | place | condition | proof
                `"` in page or place repeats the row above. factor: 1e-3 for a value printed in mA. `proof` is the part of the page's
                text, blanks collapsed, that holds the row: it must be printed on that page and contain every number of the row, so
                the row can be read again from the entry alone. ` ... ` in it skips at most 200 characters. `120*1e-6` is a value per MHz
                printed in uA, at 120 MHz. A place that starts with `Table N` must name a table printed on that page or on one of the
                three before it (tables that continue).
                A key that starts with `+` adds its value to that of the row above (two blocks that run at the same time); the fact is
                then marked as computed and its condition names both.
                A condition with board.CHIP_MAX (greatest power of the chip) marks a maximum that is no running state.
    sheet, revision   `a+b` for two documents; page `2:78` is page 78 of the second
    says, used  the ambiguity about the operating state behind the supply current

The value is repeated at the end of the condition as the sheet prints it. Every refusal is printed and no such record is written.
"""
import argparse
import datetime
import hashlib
import html
import json
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import _haslam  # noqa: F401
from haslam.excite.beliefs import match_rank
from haslam.parts import board,library

UNIT = {('A','1'):'A',('A','1e-3'):'mA',('A','1e-6'):'uA',('V','1'):'V',('V','1e-3'):'mV',('kHz','1e3'):'MHz',('kHz','1'):'kHz',('ns','1'):'ns',
        ('C','1'):'C',('W','1'):'K/W'}
SUPPLY = ('supply_A','supply_min_A','supply_max_A')


@lru_cache(maxsize=None)
def pages(pdf):
    """The text of each page with its blanks collapsed."""
    if pdf.suffix=='.html':
        return [squeeze(html.unescape(re.sub(r'<[^>]+>',' ',pdf.read_text(errors='replace'))))]
    t = subprocess.run(['pdftotext','-layout',str(pdf),'-'],capture_output=True,text=True,check=True).stdout
    return [squeeze(p) for p in t.split('\f')]


def squeeze(t):
    return re.sub(r'\s+',' ',t.replace('−','-').replace('–','-').replace('µ','u').replace('μ','u')).strip()


def holds(text,proof):
    """True when the text prints the proof."""
    return bool(re.search('.{0,200}?'.join(re.escape(squeeze(p)) for p in proof.split(' ... ')),text))


def prints(proof,value):
    """True when the number stands in the proof by itself."""
    return bool(re.search(rf'(?<![\d.]){re.escape(value.lstrip("-"))}(?!\d|\.\d)',squeeze(proof)))


def rows(text,books,name):
    """({key: fact}, [problems]) of an entry's declared rows; `books` are the page texts of each of its documents."""
    out,bad,page,place = {},[],'',''
    for line in filter(None,map(str.strip,text.split('\n'))):
        key,p,values,factor,at,cond,proof = [x.strip() for x in line.split('|',6)]
        page,place = page if p=='"' else p,place if at=='"' else at
        doc,_,p = page.rpartition(':')
        book,p,src = books[int(doc or 1)-1],int(p),'ds'+doc
        fact = {k:v for k,v in zip(('min','typ','max'),values.split('/')) if v}
        if not 1<=p<=len(book) or not holds(book[p-1],proof):
            bad.append(f'{name} {key}: p. {page} does not print "{proof}"')
        bad += [f'{name} {key}: {v} is not in "{proof}"' for v in fact.values() if not prints(proof,v)]
        table = re.match(r'Table [\d-]+(?:\.\d+)?',place)
        if table and not any(re.search(re.escape(table[0])+r'(?!\d)',t) for t in book[max(0,p-4):p]):
            bad.append(f'{name} {key}: no "{table[0]}" on p. {page} or the three before it')
        times,_,factor = factor.rpartition('*')
        unit = UNIT.get((key.split('_')[-1],factor)) or bad.append(f'{name} {key}: no unit for factor {factor}')
        factor = float(times or 1)*float(factor)
        said = cond+(': ' if cond else '')+', '.join(f'{k} {v} {unit}{"/MHz" if times else ""}' for k,v in fact.items())
        fact = {k:float(f'{float(v)*factor:.12g}') for k,v in fact.items()}
        if not key.startswith('+'):
            out[key] = dict(fact,cond=said,src=src,loc=f'p. {p}, {place}')
            if board.CHIP_MAX in cond:
                out[key]['type'] = board.CHIP_MAX
            continue
        whole = out[key[1:]]
        if fact.keys()!=whole.keys()&{'min','typ','max'}:
            bad.append(f'{name} {key}: other kinds of value than the row above')
            continue
        cond = whole['cond'] if whole.get('method') else 'computed, the sum of '+whole['cond']
        loc = f'p. {p}, {place}'+f' of {src}'*(src!=whole['src'])
        whole.update({k:float(f'{whole[k]+v:.12g}') for k,v in fact.items()},cond=f'{cond} + {said}',method='computed',
                     loc=whole['loc'] if loc in whole['loc'] else f"{whole['loc']}; {loc}")
    return out,bad


def build(entry,cache):
    """(record, [problems]) of one entry."""
    name,mpn,maker,kind,match,sheet,revision,text,says,used,notes = entry
    docs = [Path(cache)/'chips'/(d if d.endswith('.html') else d+'.pdf') for d in sheet.split('+')]
    editions = revision.split('+')
    books = [pages(d) for d in docs]
    params,bad = rows(text,books,name)
    sources = []
    for n,(doc,book,edition) in enumerate(zip(docs,books,editions,strict=True),1):
        if not any(squeeze(edition) in p for p in book):
            bad.append(f'{name}: the sheet does not print "{edition}"')
        sources.append(dict(id='ds' if n==1 else f'ds{n}',kind='web' if doc.suffix=='.html' else 'datasheet',
                            url=re.sub(r'\?productCode=.*','',Path(str(doc)+'.url').read_text().strip()),revision=edition,
                            retrieved=datetime.date.fromtimestamp(doc.stat().st_mtime).isoformat(),sha256=hashlib.sha256(doc.read_bytes()).hexdigest()))
    rec = {'schema':library.SCHEMA,'mpn':mpn,'manufacturer':maker,'class':kind,'status':'board record','match':match,'sources':sources,'params':params}
    if says:
        rec['ambiguities'] = [dict(kind='condition',keys=[k for k in SUPPLY if k in params],says=says,used=used)]
    if notes:
        rec['notes'] = list(notes)
    return rec,bad


def main():
    from partgen_board_mcu import ENTRIES
    ap = argparse.ArgumentParser()
    ap.add_argument('cache')
    ap.add_argument('names',nargs='*')
    ap.add_argument('--show',action='store_true')
    ap.add_argument('--census',help='also list the texts of the corpus boards that each pattern matches')
    a = ap.parse_args()
    texts = {}
    if a.census:
        for l in open(a.census):
            b = json.loads(l)
            for ref,value,lib,*_ in b['parts']:
                if ref not in ('C','L','R','D','Q','J','TP','SW','Y','F','H','FB','CP'):
                    texts.setdefault(value,set()).add(b['repo'])
    fail = 0
    for entry in ENTRIES:
        if a.names and entry[0] not in a.names:
            continue
        path = board.ROOT/(entry[0]+'.json')
        rec,bad = build(entry,a.cache)
        bad += library.check(rec,path)
        amps = board.facts(rec).get('I_supply_A',())
        print('REFUSED' if bad else 'ok',entry[0],*(f'{x:.4g}' for x in amps),'A',*(f'\n    {x}' for x in bad))
        if a.show:
            print(json.dumps(rec['params'],indent=1))
        if a.census:
            hits = sorted(((len(r),t) for t,r in texts.items() if match_rank(rec['match'],t,t)),reverse=True)
            print('    census:',', '.join(f'{t} {n}' for n,t in hits[:25]))
        if bad:
            fail += 1
        else:
            library.write(path,rec)
    return fail>0


if __name__=='__main__':
    sys.exit(main())
