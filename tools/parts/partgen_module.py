# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board records of complete power modules (DC-DC and AC-DC converters used as one part) and of programmable logic.

    python partgen_module.py CACHE [FILE or MPN ...] [--show] [--census CENSUS.jsonl]

The sheets are declared in module_sheets.py with module_sheets_more.py and module_sheets_named.py, fpga_sheets.py and cpld_sheets.py. CACHE holds modules/<file>.pdf with its address in <file>.pdf.url; a
name that ends in .html is a web page of the maker, one page long.

A sheet: dict(maker, docs, series, summary, parts, ...):
    docs        [(file, revision[, kind])]; the revision has to be printed. Document 1 is `ds`, the next `ds2`
    kind        record class: 'controller' (a converter), 'ic' (fpga_sheets, cpld_sheets)
    table       [(page, place, template[, conditions])]: the selection table. The template is the text of one row, blanks collapsed, with fields
                in braces: {mpn}, the names of FIELDS, {x} a number and {any} a text to skip, {note} footnote marks. The row of every part is searched on that page, its numbers are taken from
                the page itself; a part without a row, or with two different rows, is refused. A field ending in `?` may be a dash or absent.
                The fields of STATED name the column heading: {q.typ}, {rip.max}, {eff.open} where the heading names none (the condition then says so)
    rows        shared facts, one per line:  key | page | min/typ/max | factor | place | condition | proof[ | type]
                `proof` is the part of the page's text, blanks collapsed, that holds the row; every number must stand in it. ` ... `
                skips at most 200 characters, ` && ` joins texts of any order; `"` in page or place repeats the row above; page `2:7` is page 7 of the second document,
                `39,41` two pages read as one. A number may be `=0.71*256+12.5%*...` (computed, method 'computed'; every number of the formula
                must stand in the proof) or `~1.72+-0.02` (read by eye from a figure with its reading error, method 'digitized'; nothing checks it).
                A number without a slash is refused: the slot is the column it is printed in. For the facts of COLUMNS the heading over the number (or the
                word beside it) is looked up on the page and has to agree. A number under no heading takes `?` (`/65?/`; the condition says so), one whose heading was
                read by eye because the look-up errs takes `!`
    parts       {MPN: rows of this part alone, or ''}
    match       pattern, by default the MPN with nothing of a longer part number after it (END); a suffix that the sheet gives to packing or bent pins is added by name; {0} stands for the MPN or, with `code` (a regular expression), {0}, {1} ... for what its groups find in it
    package     (name, [L, W, H], {pin: function}, page, place, proof): proof as above, holds the three numbers of the body
    gaps, notes as in every record

Printed: facts of MODULE_FACTS that neither a row nor a gap names (refused), and with --census the board texts each pattern takes.
"""
import argparse
import datetime
import hashlib
import html
import json
import math
import re
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

import _haslam  # noqa: F401
from haslam.excite.beliefs import match_rank
from haslam.parts import board,library

UNIT = {('A','1e-3'):'mA',('A','1e-6'):'uA',('uA','1e3'):'mA',('uF','1e-3'):'nF',('kHz','1e3'):'MHz',('W','1e-3'):'mW',('kV','1e-3'):'V'}
# table field -> (key, min typ or max, factor)
FIELDS = {'vl':('vin_min_V','min',1),'vh':('vin_max_V','max',1),'acl':('vin_ac_min_V','min',1),'ach':('vin_ac_max_V','max',1),'vn':('vin_nominal_V','typ',1),'vo':('vout_V','typ',1),'vneg':('vout_negative_V','typ',1),
          'a':('iout_max_A','max',1),'ma':('iout_max_A','max',1e-3),'mamin':('iout_min_A','min',1e-3),'eff':('efficiency_full_load_pct','typ',1),
          'effmin':('efficiency_full_load_pct','min',1),'effmx':('efficiency_full_load_pct','max',1),'effl':('efficiency_vin_min_pct','typ',1),'effh':('efficiency_vin_max_pct','typ',1),
          'cout':('cout_max_uF','max',1),'q':('quiescent_uA','typ',1e3),'iin':('input_full_load_A','typ',1e-3),
          'rip':('ripple_mV','typ',1),'w':('pout_max_W','max',1)}
COND = {'vin_min_V':'input voltage range','vin_max_V':'input voltage range','vin_ac_min_V':'input voltage range, RMS','vin_ac_max_V':'input voltage range, RMS','vin_nominal_V':'nominal input','vout_V':'nominal output','vout_negative_V':'magnitude of the second, negative output',
        'iout_max_A':'rated output current','iout_min_A':'least load for the stated performance','efficiency_full_load_pct':'full load',
        'efficiency_vin_min_pct':'full load, lowest input voltage','efficiency_vin_max_pct':'full load, highest input voltage','cout_max_uF':'largest capacitive load',
        'quiescent_uA':'no load','input_full_load_A':'full load','ripple_mV':'peak to peak, 20 MHz bandwidth','pout_max_W':'rated output power'}
MODULE_FACTS = ('vin_max_V','vout_V','iout_max_A','clock_kHz','quiescent_uA','ripple_mV','cout_max_uF','ambient_max_C')
# facts of which a sheet prints a typical value, a maximum or both: their column is looked up on the page
COLUMNS = re.compile('(quiescent|ripple|inrush|input_full_load|no_load|clock|isolation_capacitance)_')
STATED = ('q','rip','iin','eff')
OPEN = '; the sheet does not say whether typical or maximum'
LIMIT = {'min':r'min(?:imum|\.)?','typ':r'(?:typ(?:ical|\.)?|nom(?:inal|\.)?)','max':r'max(?:imum|\.)?'}
# after a part number: no digit, no letter and no suffix with a letter (another version), but a distributor's -ND
END = '(?![A-Z\\d]|[-/][A-MO-Z])'
# what the general note of a sheet says about the input of its efficiencies
NOMINAL = re.compile(r'(?i)(?:nominal (?:input )?(?:voltage|input)|nom\. ?Vin)[^.]{0,60}(?:full load|rated output)|(?:full load|rated output)[^.]{0,40}nominal input|input currents? measured at nominal')
NUMBER = r"[\d.,'’‘]*\d"


def squeeze(t):
    for a,b in (('−','-'),('–','-'),('‐','-'),('‑','-'),('—','-'),('µ','u'),('μ','u'),(' ',' '),('\xa0',' ')):
        t = t.replace(a,b)
    return re.sub(r'\s+',' ',t).strip()


@lru_cache(maxsize=None)
def pages(path):
    """The text of each page with its blanks collapsed."""
    if path.suffix=='.html':
        return [squeeze(html.unescape(re.sub(r'<script.*?</script>|<[^>]+>',' ',path.read_text(errors='replace'),flags=re.S)))]
    t = subprocess.run(['pdftotext','-layout',str(path),'-'],capture_output=True,text=True,check=True).stdout
    return [squeeze(p) for p in t.split('\f')]


@lru_cache(maxsize=None)
def layout(path):
    """The lines of each page with their blanks: where a number stands tells its column."""
    if path.suffix=='.html':
        return [[]]
    t = subprocess.run(['pdftotext','-layout',str(path),'-'],capture_output=True,text=True,check=True).stdout
    return [[re.sub(r"(?<=\d)[,'\u2019\u2018](?=\d{3})",'',l) for l in p.expandtabs(4).split('\n')] for p in t.split('\f')]


def headings(line):
    """{limit: middle of its word} of a line of column headings."""
    if re.search(r'\d',re.sub(r'\(\d\)','',line)):
        return {}
    out = {}
    for k,word in LIMIT.items():
        for m in re.finditer(rf'(?i)(?<![a-z]){word}(?![a-z])',line):
            out.setdefault(k,[]).append((m.start()+m.end())/2)
    return out


def column(lines,value,proof):
    """The limits (min, typ, max) that the page names for a number: the word beside it, else the heading over it. Of several places with the
    number, those count whose surroundings hold most words of the proof."""
    number = re.compile(rf'(?<![\d.]){re.escape(value.lstrip("+-"))}(?!\d|\.\d)')
    text = {w.lower() for w in re.findall(r'[^\W\d_]{3,}|\d[\d.]*',proof)}-{value}
    found,head,single = {},{},{}
    for i,l in enumerate(lines):
        h = headings(l)
        if len(h)>1:
            head,single = h,{}
            continue
        for k,x in h.items():
            single.setdefault(k,[]).extend(x)
        for m in number.finditer(l):
            near = ' '.join(lines[max(0,i-2):i+3]).lower()
            score = sum(w in l.lower() for w in text)*2+sum(w in near for w in text)
            before,after = l[max(0,m.start()-10):m.start()],l[m.end():m.end()+24]
            hits = {k for k,w in LIMIT.items() if k!='typ' and re.search(rf'(?i)(?<![a-z]){w}\W{{0,3}}$',before) or
                    re.search(rf'(?i)^\W{{0,4}}[a-zµμ%°/-]{{0,8}}\W{{0,4}}{w}(?![a-z])',after)}
            x = (m.start()+m.end())/2
            for heads,reach in ((head,9),(single,7)):
                if not hits and heads:
                    d,k = min((abs(y-x),k) for k,ys in heads.items() for y in ys)
                    hits = {k} if d<reach else set()
            found.setdefault(score,[]).append(hits)
    return set().union(*found[max(found)]) if found else set()


def holds(text,proof):
    if ' && ' in proof:
        return all(holds(text,p) for p in proof.split(' && '))
    return bool(re.search('.{0,200}?'.join(re.escape(squeeze(p)) for p in proof.split(' ... ')),text))


def prints(proof,value):
    """True when the number stands in the proof by itself; 1'000 and 1,000 are 1000."""
    return bool(re.search(rf'(?<![\d.]){re.escape(value.lstrip("-"))}(?!\d|\.\d)',re.sub(r"(?<=\d)[,'’‘](?=\d{3})",'',squeeze(proof))))


def scaled(v,factor):
    return float(f'{float(v)*float(factor):.12g}')


def computed(formula):
    """The value of a sum of products, `%` for hundredths: '0.71*256+0.014*12.5%'."""
    if not re.fullmatch(r'[\d.%]+([*+][\d.%]+)*',formula):
        raise ValueError(formula)
    return sum(math.prod(float(x.rstrip('%'))*(.01 if x.endswith('%') else 1) for x in term.split('*')) for term in formula.split('+'))


def words(key,values,factor):
    unit = UNIT.get((key.split('_')[-1],f'{float(factor):.0e}'.replace('e-0','e-').replace('e+0','e')))
    return ': '+', '.join(f'{k} {v} {unit}' for k,v in values.items()) if unit else ''


class Sheet:
    def __init__(self,cache,name,spec):
        self.name,self.spec,self.bad = name,spec,[]
        self.paths = [Path(cache)/'modules'/(f if f.endswith('.html') else f+'.pdf') for f,*_ in spec['docs']]
        self.books = [pages(p) for p in self.paths]
        for book,(f,rev,*_) in zip(self.books,spec['docs'],strict=True):
            if not any(squeeze(rev) in p for p in book):
                self.bad.append(f'{f}: does not print "{rev}"')

    def page(self,at):
        doc,_,p = str(at).rpartition(':')
        doc = int(doc or 1)
        return ' '.join(self.books[doc-1][int(x)-1] for x in p.split(',')),'ds' if doc==1 else f'ds{doc}',p.replace(',',', ')

    def misplaced(self,key,at,limit,value,mark,proof):
        """What is wrong with the column of a number, or ''."""
        doc,_,p = str(at).rpartition(':')
        named = column([l for x in p.split(',') for l in layout(self.paths[int(doc or 1)-1])[int(x)-1]],value,proof)
        inproof = {k for k,w in LIMIT.items() if re.search(rf'(?i)(?<![a-z]){w}(?![a-z])',proof)}
        if not COLUMNS.match(key) or mark=='!' or limit in named or not named and (mark=='?' or limit!='typ' or inproof=={'typ'}):
            return ''
        return f'{key}: {value} is given as {limit}, the page names '+(' or '.join(sorted(named)) or 'no column')+f' ("{proof[:80]}")'

    def sources(self,used):
        out = []
        for n,(path,(_,rev,*kind)) in enumerate(zip(self.paths,self.spec['docs'],strict=True),1):
            i = 'ds' if n==1 else f'ds{n}'
            if i in used:
                out.append(dict(id=i,kind=kind[0] if kind else 'web' if path.suffix=='.html' else 'datasheet',url=Path(str(path)+'.url').read_text().strip(),revision=rev,
                                retrieved=datetime.date.fromtimestamp(path.stat().st_mtime).isoformat(),sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        return out

    def rows(self,text):
        out,bad,at,place = {},[],'',''
        for line in filter(None,map(str.strip,text.split('\n'))):
            cells = [x.strip() for x in line.split('|')]
            if len(cells) not in (7,8):
                bad.append(f'{len(cells)} cells: {line}')
                continue
            key,p,values,factor,pl,cond,proof = cells[:7]
            at,place = at if p=='"' else p,place if pl=='"' else pl
            body,src,p = self.page(at)
            fact = {k:v for k,v in zip(('min','typ','max'),values.split('/')) if v}
            if '/' not in values:
                bad.append(f'{key}: {values} names no column')
            marks = {k:v[-1] for k,v in fact.items() if v[-1] in '?!'}
            fact = {k:v.rstrip('?!') for k,v in fact.items()}
            bad += filter(None,(self.misplaced(key,at,k,v,marks.get(k),proof) for k,v in fact.items() if v[0] not in '=~'))
            if '?' in marks.values():
                cond += OPEN
            if not holds(body,proof):
                bad.append(f'{key}: p. {at} does not print "{proof}"')
            how = {}
            for k,v in fact.items():
                numbers = [v]
                if v[0]=='=':
                    numbers = re.findall(r'[\d.]+',v)
                    fact[k] = f'{computed(v[1:]):.4g}'
                    how = {'method':'computed'}
                    cond += f'; {k} = '+v[1:].replace('*',' x ').replace('+',' + ')
                elif v[0]=='~':
                    fact[k],error = v[1:].split('+-')
                    how = {'method':'digitized','uncertainty':f'read by eye from the figure, +-{error}'}
                    numbers = []
                bad += [f'{key}: {x} is not in "{proof}"' for x in numbers if not prints(proof,x)]
            out[key] = dict({k:scaled(v,factor) for k,v in fact.items()},cond=cond+words(key,fact,factor),src=src,loc=f'p. {p}, {place}',**how)
            if len(cells)==8:
                out[key]['type'] = cells[7]
        return out,bad

    def tables(self,mpn):
        out,bad = {},[]
        table = self.spec.get('table',[])
        for at,place,template,*cond in table(mpn) if callable(table) else table:
            body,src,p = self.page(at)
            if 'drop' in self.spec:
                body = squeeze(re.sub(self.spec['drop'],' ',body))
            stated = dict(re.findall(r'\{(\w+)\.(\w+!?)\}',template))
            template = re.sub(r'\{(\w+)\.\w+!?\}',r'{\1}',template)
            names = re.findall(r'\{(\w+)\??\}',template)
            bad += [f'{{{k}}} names no column' for k in names if k in STATED and k not in stated]
            bad += [f'condition for {{{k}}}, which the template does not read' for d in cond for k in d if k not in names]
            rx = r'(?<![\w.-])'+''.join(re.escape(squeeze(mpn)).replace(r'\ ',' ?') if x=='{mpn}' else r'.{0,40}?' if x=='{any}' else r'[\d,* ]*?' if x=='{note}' else rf'({NUMBER}|-|N/A)' if x.endswith('?}') else
                         rf'({NUMBER})' if x[0]=='{' else re.escape(x).replace(r'\ \-\ ',' ?- ?') for x in re.split(r'(\{\w+\??\})',squeeze(template)) if x)+r"(?![\d.]*\d)"
            hits = {m.groups() for m in re.finditer(rx,body)}
            if len(hits)!=1:
                bad.append(f'p. {at}: {len(hits)} rows for "{template}"')
                continue
            nominal = 'full load, nominal input' if any(NOMINAL.search(t) for t in self.books[0]) else 'full load; the sheet does not state the input voltage'
            for n,v in zip([n for n in names if n not in ('mpn','any','note')],hits.pop(),strict=True):
                if n=='x' or v in ('-','N/A'):
                    continue
                key,limit,factor = FIELDS[n]
                v = re.sub(r"(?<=\d)[,'’‘](?=\d{3})",'',v)
                note = ''
                if n in stated:
                    limit,mark = stated[n].rstrip('!'),'!' if stated[n][-1]=='!' else ''
                    if limit=='open':
                        limit,mark,note = 'typ','?',OPEN
                    bad += filter(None,[self.misplaced(key,at,limit,v,mark,mpn)])
                f = out.setdefault(key,dict(cond=(cond[0] if cond else {}).get(n,nominal if n.startswith('eff') and COND[key]=='full load' else COND[key])+note,src=src,loc=f'p. {p}, {place}'))
                if note not in f['cond']:
                    f['cond'] += note
                f[limit] = scaled(v,factor)
                if factor!=1:
                    f['cond'] += words(key,{limit:v},factor)
        return out,bad

    def pattern(self,mpn):
        s = self.spec
        if 'code' not in s and '{' not in s.get('match','{'):
            return s['match']
        found = re.fullmatch(s.get('code','(.*)'),mpn)
        return s.get('match','(?i){0}'+END).format(*(re.escape(x or '').replace('\\ ','.?').replace('\\-','-') for x in found.groups()))

    def record(self,mpn,own):
        s = self.spec
        params,bad = self.tables(mpn)
        for text in (s.get('rows',''),own):
            more,wrong = self.rows(text)
            params |= more
            bad += wrong
        params = {k:{n:v[n] for n in ('min','typ','max','cond','src','loc','type','method','uncertainty') if n in v} for k,v in params.items()}
        pins = (s['package'](mpn) if callable(s['package']) else s['package'])[2] if 'package' in s else {}
        if {'VOUT+','VOUT-','COM'}<=set(pins.values()) and 'vout_V' in params:
            # a common pin between two outputs: the second is as far below it as the first is above, unless its row says otherwise ({vneg})
            params.setdefault('vout_negative_V',{**params['vout_V'],'cond':COND['vout_negative_V']})
        used = {p['src'] for p in params.values()}
        rec = {'schema':library.SCHEMA,'mpn':mpn,'manufacturer':s['maker'],'class':s.get('kind','controller'),'status':'board record',
               'match':self.pattern(mpn),
               'summary':s['summary'],'family':s['series'],'sources':[],'params':params}
        if 'package' in s:
            name,size,pins,at,place,proof = s['package'](mpn) if callable(s['package']) else s['package']
            body,src,p = self.page(at)
            if not holds(body,proof):
                bad.append(f'package: p. {at} does not print "{proof}"')
            bad += [f'package: {x} is not in "{proof}"' for x in size if not prints(proof,f'{x:g}') and not prints(proof,f'{x:.1f}') and not prints(proof,f'{x:.2f}')]
            rec['package'] = {'name':name,'body_mm':sorted(size[:2],reverse=True)+size[2:],'pins':pins,'src':src,'loc':f'p. {p}, {place}'}
            used.add(src)
        rec['sources'] = self.sources(used)
        gaps = dict(s.get('gaps',{}))
        if s.get('kind','controller')=='controller':
            bad += [f'{k}: neither a row nor a gap' for k in MODULE_FACTS if k not in params and k not in gaps and (k!='vin_max_V' or 'vin_ac_max_V' not in params)]
        gaps = {k:v for k,v in gaps.items() if k not in params}
        if gaps:
            rec['gaps'] = [dict(key=k,reason=v) for k,v in gaps.items()]
        if s.get('ambiguities'):
            rec['ambiguities'] = [{k:v for k,v in a.items() if k!='parts'} for a in s['ambiguities'] if all(k in params for k in a['keys']) and mpn in a.get('parts',[mpn])]
            rec = {k:v for k,v in rec.items() if v or k!='ambiguities'}
        if s.get('notes'):
            rec['notes'] = list(s['notes'])
        return rec,bad


def recorded(name,mpn,series):
    """Whether a run without part numbers writes this part of the sheet."""
    return name not in series or any(re.search(rf'(?<![A-Z0-9]){x}(?![A-Z0-9])|^[A-Z]+{x}$',mpn) for x in series[name].split())


def main():
    import cpld_sheets
    import fpga_sheets
    import module_sheets
    import module_sheets_named  # noqa: F401
    from module_sheets_more import RECORDED
    ap = argparse.ArgumentParser()
    ap.add_argument('cache')
    ap.add_argument('names',nargs='*')
    ap.add_argument('--show',action='store_true')
    ap.add_argument('--census',help='also list the texts of the corpus boards that each pattern matches')
    a = ap.parse_args()
    texts = {}
    for l in open(a.census) if a.census else ():
        b = json.loads(l)
        for ref,value,lib,*_ in b['parts']:
            if ref not in ('C','L','R','D','Q','J','TP','SW','Y','F','H','FB','CP'):
                texts.setdefault(value,set()).add(b['repo'])
    fail = done = 0
    for name,spec in (module_sheets.SHEETS|fpga_sheets.SHEETS|cpld_sheets.SHEETS).items():
        if a.names and name not in a.names and not set(a.names)&set(spec['parts']):
            continue
        sheet = Sheet(a.cache,name,spec)
        if sheet.bad:
            print('REFUSED sheet',name,sheet.bad)
        for mpn,own in spec['parts'].items():
            if mpn not in a.names and (a.names and name not in a.names or not recorded(name,mpn,RECORDED)):
                continue
            path = board.ROOT/(re.sub(r'[^a-z0-9.]+','-',mpn.lower()).strip('-')+'.json')
            rec,bad = sheet.record(mpn,own)
            bad += library.check(rec,path)+['the pattern misses the part']*(not match_rank(rec['match'],mpn,mpn))
            f = {} if bad else board.facts(rec)
            print('REFUSED' if bad or sheet.bad else 'ok',mpn,rec['match'],f,*(f'\n    {x}' for x in bad))
            if a.show:
                print(json.dumps(rec['params'],indent=1))
            if a.census:
                hits = sorted(((len(r),t) for t,r in texts.items() if match_rank(rec['match'],t,t)),reverse=True)
                print('    census:',', '.join(f'{t} {n}' for n,t in hits[:25])) if hits else None
            if bad or sheet.bad:
                fail += 1
            else:
                library.write(path,rec)
                done += 1
    print(done,'written,',fail,'refused')
    return fail>0


if __name__=='__main__':
    sys.exit(main())
