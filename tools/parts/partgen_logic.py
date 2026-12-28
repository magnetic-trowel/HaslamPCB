# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board records of logic chips: gates, flip-flops, registers, decoders, bus switches, level shifters, I2C expanders and switches, driver arrays.

    partgen_logic.py CACHE MPN... | all [--show]       write the records of partgen_logic_series.py; --show prints the line each row was found on
    partgen_logic.py --propose FILE.pdf [TYPE]         print the rows of a sheet as an entry, to be read against the sheet and corrected

An entry of partgen_logic_series.SHEETS:

    @ file in the cache without .pdf | MPN | match | maker | what the part is [| function or class]
    name|page|min/typ/max|factor|condition[|flags]       numbers as printed; each must stand under a heading of its own kind (coltable.rows)
    ! kind | keys | what the sources say | what is used    an ambiguity
    # a note
    % the revision printed on a scanned first page
    = maker[; maker]                                      other makers sell the same type number: the variant ambiguity

Flags: ^ the row has no min, typ and max headings, or the sheet prints the number under another one: the condition says which, and only the
numbers are looked for, on one line of the page. ^^ the numbers stand on several lines of the page. ~ the table is a picture, or its text mixes
the columns: the numbers were read by hand from the page and nothing checks them here.

A CMOS part takes its supply current from the clock and the load of its outputs, which the sheet does not know: supply_A is left out, and
quiescent_uA (leakage), power_dissipation_capacitance_pF (I = C V f), input_capacitance_pF, the output levels at a load current and the
delay state what the sheet does. A part with two supplies gives the sum as quiescent_uA where the sheet prints it, else quiescent_uA is
the current of VCCA and quiescent_b_uA that of VCCB. supply_A is given where a sheet states an operating or a static bipolar supply current.
"""
import argparse
import datetime
import hashlib
import re
import sys
from pathlib import Path

import coltable
import _haslam  # noqa: F401
from haslam.parts import library as partlib
from partgen_fet import page_count,sig,text

BOARD = partlib.ROOT.parent/'board'
KINDS = ('min','typ','max')
# VCC at which the levels and the delay of a family are read
LEVELS = {'LVC':3,'LVCH':3,'LVCC':3,'AVC':3,'AXC':3,'ALVC':3,'AUP':3,'LVT':3,'LVTH':3,'LCX':3,'AUC':1.65,'CBTLV':3,'LVX':3}
DELAY = {'AHC':5,'AHCT':5,'LV':5,'ACT':5,'AC':5,'ABT':5,'BCT':5,'F':5,'VHC':5,'VHCT':5,'LVC':3.3,'LVCH':3.3,'LVCC':3.3,'AVC':3.3,'AXC':3.3,'ALVC':3.3,'AUP':3.3,'LVT':3.3,'LVTH':3.3,'LCX':3.3,'AUC':1.8}


SPAN = {3.3:r'3(\.0)? ?V to 3\.6 ?V',5:r'4\.5 ?V to 5\.5 ?V'}          # the supply column of a delay row that names a range


# ---- the entries

def entries(source):
    """{MPN: dict(file, mpn, match, maker, what, kind, rows, ambiguities, notes)} of the text of partgen_logic_series.py."""
    out,e = {},None
    for line in source.splitlines():
        if line.startswith('@'):
            f = [x.strip() for x in line[1:].split(' | ')]
            e = dict(zip(('file','mpn','match','maker','what','kind'),f+['logic']*(6-len(f))),rows=[],ambiguities=[],notes=[])
            if e['mpn'] in out:
                raise ValueError(f"{e['mpn']} stands twice")
            out[e['mpn']] = e
        elif line.startswith('!'):
            e['ambiguities'].append(dict(zip(('kind','keys','says','used'),(x.strip() for x in line[1:].split(' | ')))))
            e['ambiguities'][-1]['keys'] = e['ambiguities'][-1]['keys'].split()
        elif line.startswith('='):
            e['ambiguities'].append(dict(kind='variant',keys=[r[0] for r in e['rows'] if re.search('supply_(min_|max_)?A$|quiescent',r[0])] or [e['rows'][0][0]],
                                         says=f"{line[1:].strip().replace('; ',' and ')} also sells a part under this type number, with its own data sheet and figures.",
                                         used=f"the sheet of {e['maker']}"))
        elif line.startswith('%'):
            e['revision'] = line[1:].strip()
        elif line.startswith('#'):
            e['notes'].append(line[1:].strip())
        elif line.strip():
            e['rows'].append(line.split('|'))
    return out


def path_of(mpn):
    return BOARD/(re.sub(r'[^a-z0-9]+','-',mpn.lower())+'.json')


def bare(v):
    return v.lstrip('±+-')


def standing(pdf,page,values,flags):
    """(title of the table, line) where the values {kind: number} stand; None when they do not."""
    if '~' in flags:
        return '','read by hand from the page'
    rs = coltable.rows(str(pdf),page)
    if '^^' in flags:
        whole = ' '.join(r['whole'] for r in rs)
        return ('','several lines') if all(re.search(rf'(?<![\d.]){re.escape(bare(v))}(?!\d|\.\d)',whole) for v in values.values()) else None
    for r in rs:
        if '^' in flags:
            if re.search('.*?'.join(rf'(?<![\d.]){re.escape(bare(v))}(?!\d|\.\d)' for v in values.values()),r['whole']):
                return r['title'],r['whole']
        elif any(all(bare(g.get(k,''))==bare(v) for k,v in values.items()) for g in r['groups']):
            return r['title'],r['whole']
    return None


def source(pdf,printed=None):
    """The data sheet as a source: its address, revision as printed and hash."""
    url = Path(str(pdf)+'.url')
    url = (url if url.exists() else pdf.with_suffix('.url')).read_text().split()[0].replace('http://','https://')
    out = dict(id='ds',kind='datasheet',url=url,revision=printed or revision(pdf),
               retrieved=datetime.date.fromtimestamp(pdf.stat().st_mtime).isoformat(),sha256=hashlib.sha256(pdf.read_bytes()).hexdigest())
    if 'lcsc' in str(pdf):
        out['note'] = f"copy of the maker's sheet kept by LCSC under {pdf.stem}"
    return out


MONTH = r'(?:January|February|March|April|May|June|July|August|September|October|November|December|JANUARY|FEBRUARY|MARCH|APRIL|MAY|JUNE|JULY|AUGUST|SEPTEMBER|OCTOBER|NOVEMBER|DECEMBER)'


def revision(pdf):
    for page in (1,2):
        t = re.sub(r'\s+',' ',coltable.plain(text(pdf,page)))
        for rx in (rf'S[A-Z]{{3}}[A-Z0-9]{{3,5}} ?- ?{MONTH},? \d{{4}}(?: ?- ?REVISED {MONTH},? \d{{4}})?',rf'S[A-Z]{{3}}\d{{3}}[A-Z]*\b.{{0,60}}?[Rr]evised {MONTH},? \d{{4}}',
                   rf'Rev\. ?[\d.]+ ?- ?\d{{1,2}} {MONTH} \d{{4}}',rf'{MONTH},? \d{{4}} ?- ?Rev(?:\. ?\w+| \d\w*)',r'Document number: ?DS\d+ Rev\. ?\w+ ?- ?\w+',rf'S[A-Z]{{3}}\d{{3}}[A-Z]*',r'(?:19|20)\d\d [A-Z][a-z]{2} \d\d'):
            if m := re.search(rx,t):
                return m[0]
    raise ValueError(f'{pdf}: no revision found')


def record(e,cache,show=False):
    pdf = cache/(e['file']+'.pdf')
    params = {}
    for name,page,values,factor,cond,*flags in e['rows']:
        v = {k:x for k,x in zip(KINDS,values.split('/')) if x}
        hit = standing(pdf,int(page),v,flags[0] if flags else '')
        if not hit:
            raise ValueError(f'{name}: {values} does not stand so on p. {page}')
        if name in params:
            raise ValueError(f'{name} stands twice')
        if show:
            print(f"{e['mpn'][:16]:17}{name[:26]:27}{values:16}{cond[:50]:51}<",hit[1][:140])
        title = re.sub(r'^[\d.]+ |^Table \d+\. ?','',hit[0]).strip().lower()
        title = next((t for t in ('absolute maximum ratings','limiting values','recommended operating conditions','electrical characteristics','static characteristics','switching characteristics',
                                  'dynamic characteristics','operating characteristics') if title.startswith(t[:14])),'')
        x = {k:sig(float(n.replace('±','').replace('+',''))*float(factor or 1),6) for k,n in v.items()}
        params[name] = {**x,'cond':cond,'src':'ds','loc':f'p. {page}'+(f', {title}' if title else ', read by hand from the page' if '~' in ''.join(flags) else '')}
    kind,_,function = e['kind'].partition(':') if ':' in e['kind'] else ('ic','',e['kind'])
    rec = dict(schema='haslam.part/1',mpn=e['mpn'],manufacturer=e['maker'],**{'class':kind},function=function,status='board record',match=e['match'],
               summary=f"{e['mpn']}: {e['what']}.",sources=[source(pdf,e.get('revision'))],params=params,ambiguities=e['ambiguities'],notes=e['notes'])
    return {k:v for k,v in rec.items() if v}


# ---- a first draft of an entry, read from the sheet

SUB = re.compile(r'\b([VITCRQ]) (CC[ABIO]?|DD|OH|OL|IH|IL|EN|SS|EE|GND|on|off|pd|PD|[A-Z])\b(?!\))')
UNIT = re.compile(r'\s((?<!\d )V|mA|µA|uA|nA|pF|pf|ns|Ω|MHz|W)$')


def clean(t):
    t = SUB.sub(r'\1\2',re.sub(r'\s+',' ',t))
    t = re.sub(r'(?<=\d)(?=(V|mA|µA|MHz|pF|ns)\b)',' ',t)
    t = re.sub(r'\s*\(\d\)|\[\d\]','',t).replace('µA','uA').replace('Ω','ohm')
    t = re.sub(r'( -)+(?= |$)','',t)
    return re.sub(r'\s+([,;])',r'\1',UNIT.sub('',t)).strip(' ,;')


def supplied(t):
    """A condition whose last cell is the supply column: `6 V` becomes `VCC = 6 V`."""
    m = re.search(r'(?:^|(?<= ))((?:\d[\d.]* V to )?\d[\d.]* V)$',t)
    return t if not m or t[:m.start()].rstrip().endswith(('=','to','<','>')) else (t[:m.start()].rstrip(' ,')+', VCC = '+m[1]).lstrip(', ')


def temperature(head):
    if re.search(r'(?<![\d.])\+?25 ?°C',head):
        return '25 C'
    m = re.search(r'-(40|55) ?°?C? ?(?:to|TO|To) ?\+?(85|125|105) ?°?C',head)
    return f'-{m[1]} to {m[2]} C' if m else ''


def family(name):
    m = re.match(r'(?:SN|CD|MC|NLV|MM|DM)?(?:74|54)([A-Z]+)',name.upper())
    return m[1] if m else ''


def close(a,b):
    try:
        return abs(float(a)-b)<.01
    except ValueError:
        return False


class Draft:
    def __init__(self,pdf,kind=None):
        """All rows of the sheet's first 16 pages; `kind` keeps the parts of tables under a line that is that type number."""
        self.rows,types,now = [],set(re.findall(r'\b74[A-Z]+\d\w*',text(pdf,1))),None
        for p in range(1,min(page_count(pdf),16)+1):
            for r in coltable.rows(str(pdf),p):
                word = r['whole'].replace(' ','')
                if word in types and len(types)>1:
                    now = word
                if '74' not in r['title'] and re.search(r'(?i)military|[-,:] ?(SN)?54\w*( \(continued\))?$',r['title']):        # the tables of the SN54 part
                    continue
                if kind and now and now!=kind and r['groups'] and not re.search('(?i)limit|absol|recomm',r['title']):
                    continue
                if kind and any(t in g.get('head','') for g in r['groups'] for t in types):
                    r = dict(r,groups=[g for g in r['groups'] if kind in g['head']] or r['groups'])
                self.rows.append(r)
        self.out = []

    def table(self,*words):
        return [r for r in self.rows if re.search('|'.join(words),r['title'].lower())]

    def near(self,r,rx,reach):
        c = [(abs(q['y']-r['y']),m[1]) for q in self.rows if q['page']==r['page'] and abs(q['y']-r['y'])<=reach for m in re.finditer(rx,q['text'])]
        return min(c)[1] if c else ''

    def heading(self,r,rx):
        for q in reversed([q for q in self.rows if q['page']==r['page'] and q['y']<r['y']]):
            if m := re.search(rx,q['whole']):
                return m[1]
            if coltable.TITLE.match(q['whole']):
                break
        return ''

    def put(self,name,r,g,cond,factor=1):
        v = '/'.join(g.get(k,'').lstrip('±+') for k in KINDS).rstrip('/')
        if v and not any(o[0]==name for o in self.out):
            t = temperature(g['head'])
            if name.startswith('quiescent') and re.search(r'\d ?mA$',r['whole'].strip()):
                factor = 1e3
            self.out.append((name,r['page'],v,factor,cond+(f', {t}' if t else ''),r['whole']))


VOLT = r'(?<![\d.±] )(?<![\d.±])(\d+(?:\.\d+)?) ?V\b'


# delays that are not the way of the data or of the clock to the output
SIDE_PATH = r'(?i)(n?(CLR|PRE|MR|SD|RD|CD|OE|LE|PL|S|SRCLR|CPLR|E|G\d?\w*|INH)\b|set|reset|clear|preset|select|enable|strobe|master|SRCLK|SH?CP|shift clock)'


def delay_path(t):
    """`A to Y` from the text of a delay row, '' when the row names no path."""
    t = clean(re.sub(VOLT+r'|(?<!\d)\d+ ?p[Ff]|± ?[\d.]+ ?V','',re.sub(r'(?i)^t ?(pd|plh|phl)\b,?|propagation( ?delay)?( time)?|V ?CC ?= ?(?=\d)|C ?L ?= ?|;? ?see Fig\w*\.? ?\d+','',t)))
    t = re.sub(r'^((?:\S+ or |\S+, )*[A-Z]\S*) ((?:\S+ or )*\S+)$',r'\1 to \2',t)
    return t if re.match(r'[^=°]*[A-Za-z][^=°]* to [^=°]*[A-Za-z][^=°]*$',t) and 'VCC' not in t else ''


def propose(pdf,name=None,kind=None):
    """[(name, page, values, factor, condition, printed line)] of what a sheet states for a logic chip."""
    if not re.search('(?i)texas instruments|nexperia|nxp',(text(pdf,1)+text(pdf,2)) if page_count(pdf)>1 else text(pdf,1)):
        print(f'{Path(pdf).stem}: the table layouts of this maker are not known here, read it by hand',file=sys.stderr)
        return []
    d = Draft(pdf,kind)
    fam = family(kind or name or Path(pdf).stem)
    level,delay = LEVELS.get(fam,4.5),DELAY.get(fam,4.5)
    usable = lambda r:r['groups'] and not ('SN54' in r['text'] and 'SN74' not in r['text'])
    rec,limits = d.table('recomm'),d.table('absolute max','limiting','maximum rat')
    for r in rec:
        if re.search(r'ns ?/ ?V|(?i:transition|rise|fall)',r['whole']) or re.match(r'V ?CC ?(\(?[ABIO]\)?)? ?=',r['text']):       # the edge rate at a supply is no supply range
            continue
        if r['groups'] and (re.search(r'(?i)supply ?volt|^operating',r['text']) or re.match(r'V ?CC\b(?! ?=)',r['text']) and len(r['text'])<60):
            g = r['groups'][-1] if not kind else r['groups'][0]
            side = re.match(r'V ?CC ?\(?([AB])\b',r['text'])
            if 'max' in g:
                d.put('supply_b_V' if side and side[1]=='B' else 'supply_V',r,g,'recommended operating supply voltage'+(f' VCC{side[1]}' if side else ''))
    for r in limits:
        if re.search(r'(?i)supply ?volt',r['text']) and (r['groups'] or ' to ' in r['whole']):
            m = re.search(r'to \+?(\d+(?:\.\d+)?)',r['whole'])
            d.put('supply_abs_max_V',r,{'max':r['groups'][0].get('max','') if r['groups'] else m[1] if m else '','head':''},'absolute maximum supply voltage')
        if re.search(r'(?i)output ?current|current per output|^I ?O\b|^I ?OUT\b',r['text']) and not re.search('(?i)clamp|diode|high|low',r['text']):
            m = re.search(r'± ?(\d+)',r['whole'])
            d.put('output_max_mA',r,{'max':m[1] if m else '','head':''},'absolute maximum continuous output current, either sign')
    rest = [r for r in d.rows if r not in limits and r not in rec]
    no_supply = r'(?i)leakage|off-state|continuous current'
    rails = [r for r in rest if usable(r) and 'max' in r['groups'][0] and re.match(r'I ?CC ?\(?[AB]\b\)?(?! ?[=+])',r['text'])]
    both = [r for r in rest if usable(r) and re.match(r'I ?CC ?\(?A\)? ?\+ ?I ?CC ?\(?B\)?',r['text'])]
    for r in both[:1]:                          # two supplies: the printed sum, else each by its name
        d.put('quiescent_uA',r,r['groups'][0],'ICCA + ICCB, static, '+re.sub(r'^I ?CC ?\(?A\)? ?\+ ?I ?CC ?\(?B\)? ?','',supplied(clean(r['text']))))
    if not both and rails:
        print(f'{Path(pdf).stem}: two supplies and no printed sum found',file=sys.stderr)
    for r in [] if both else rails:
        if len({q['groups'][0]['max'] for q in rails if q['text'][:6]==r['text'][:6]})>1:                          # several states of one rail: no guess
            continue
        side = re.match(r'I ?CC ?\(?([AB])',r['text'])[1]
        d.put('quiescent_uA' if side=='A' else 'quiescent_b_uA',r,r['groups'][0],f'ICC{side}, static, '+re.sub(r'^I ?CC ?\(?[AB]\)? ?','',supplied(clean(r['text']))))
    for r in rest:
        beside = [q['text'] for q in rest if q['page']==r['page'] and abs(q['y']-r['y'])<=14 and not q['groups']]
        if not rails and not both and usable(r) and 'max' in r['groups'][0] and not r['groups'][0]['max'].startswith('-') and not re.search(no_supply,r['whole']) and (re.match(r'I ?(CC|DD)\b(?! ?=)',r['text']) or any(re.match(r'I ?CC\b(?! ?=)',t) for t in beside) and not re.match('(Δ|I ?OFF|I ?O|C ?I)',r['text'],re.I)):
            d.put('quiescent_uA',r,r['groups'][0],'ICC, static, '+re.sub(r'^(IOS|ICC|IDD)\b ?','',supplied(clean(r['text']))))
        if usable(r) and re.match(r'C ?(i|I|IN|in)\b(?!/)',r['text']) or r['groups'] and re.search('(?i)^input cap',r['text']):
            g = dict(r['groups'][0])
            if 'min' in g and 'typ' not in g and 'max' not in g:
                g = dict(typ=g['min'],head=g['head'])
            d.put('input_capacitance_pF',r,g,'Ci '+re.sub(r'^C(i|I|IN|in)\b ?|C [iI]\b ?','',supplied(clean(r['text']))))
        if r['groups'] and (re.match(r'(?i)C ?pd\b',r['text']) or re.search(r'(?i)power diss?ipation cap|outputs? enabled',r['text'])):
            g = next((g for g in r['groups'] if re.search(rf'{delay:g} ?V',g['head'])),r['groups'][-1] if any(re.search(r'\d ?V',g['head']) for g in r['groups']) else r['groups'][0])
            own = re.search(r'(\d(?:\.\d+)?) ?V\b',r['text'])
            if own and not close(own[1],delay) and any(o['page']==r['page'] and abs(o['y']-r['y'])<45 and re.match(r'(?i)(outputs? enabled|C ?pd)?',o['text']) and re.search(rf'(?<![\d.]){delay:g} ?V',o['text']) and o['groups'] for o in rest):
                continue
            v = re.search(r'(?:= ?)?(\d(?:\.\d+)?) ?V',g['head'])
            if 'min' in g and 'typ' not in g and 'max' not in g:
                g = dict(typ=g['min'],head=g['head'])
            d.put('power_dissipation_capacitance_pF',r,dict(g,head=''),clean(re.sub(r'(?i)^C ?pd\b|power diss?ipation cap(acitance)?','',r['text']))+(f', VCC = {v[1]} V' if v else ''))
    for key,sign in (('output_high_V','OH'),('output_low_V','OL')):
        best = None
        for r in rest:
            m = re.search(rf'I ?{sign} ?= ?-? ?(\d+(?:\.\d+)?) ?mA',r['text']) or re.search(rf"I ?O ?= ?{'-' if sign=='OH' else ''} ?(\d+(?:\.\d+)?) ?mA",r['text'])
            if m and usable(r):
                v = d.near(r,VOLT,11) or d.near(r,VOLT,16)
                if close(v,level) and (best is None or float(m[1])>best[0]):
                    best = float(m[1]),r,v
        if best:
            d.put(key,best[1],best[1]['groups'][0],f"V{sign} at VCC = {level:g} V, I{sign} = {'-' if sign=='OH' else ''}{best[0]:g} mA")
    found = []
    for r in rest:
        near = sorted((abs(q['y']-r['y']),q['text']) for q in d.rows if q['page']==r['page'] and abs(q['y']-r['y'])<=30 and re.match(r'(?i)(t ?[a-z]{1,3}|t ?p[a-z]{2}|f ?max)([ ,]|$)',q['text']))
        if not near:
            near = [(0,q['text']) for q in d.rows if q['page']==r['page'] and q['y']<r['y'] and re.match(r'(?i)(t ?[a-z]{1,3}|t ?p[a-z]{2}|f ?max)([ ,]|$)',q['text'])][-1:]
        if not usable(r) or not near or re.search('(?i)capacitance|dissipation|C ?PD',r['text']):
            continue
        wanted = [g for g in r['groups'] if re.search(rf'(?<![\d.]){delay:g} ?V',g['head'])]
        by_row = any(q['groups'] and q['page']==r['page'] and abs(q['y']-r['y'])<=30 and '25°C' in q['text'].replace(' ','') for q in rest)
        if len(wanted)>1 and len({re.sub(r'T ?A.*','',g['head']) for g in wanted})>1 or by_row and '25°C' not in r['text'].replace(' ',''):       # merged heads; a temperature per line, this one's not on it
            continue
        g = wanted[0] if wanted else None
        v = d.near(r,VOLT,8) or d.heading(r,r'V ?(?:CC)? ?= ?(\d+(?:\.\d+)?) ?V')
        named = any(re.search(r'\d ?V',x['head']) for x in r['groups'])                       # columns by supply, none of them the wanted one: no guess
        g = g or (None if named else r['groups'][0] if close(v,delay) or delay in SPAN and re.search(SPAN[delay],r['text']) else None)
        load = d.near(r,r'(\d+) ?p[Ff]',8) or d.heading(r,r'C ?L ?= ?([\d ]+p[Ff](?: or [\d ]+p[Ff])?)').replace('pF','').strip()
        if g and re.match(r'(?i)t ?(pd|plh|phl)\b',near[0][1]):
            found.append(((0 if '50' in load else 1 if '30' in load else 2 if load else 3),len(found),r,g,load))
        if g and re.match(r'(?i)t ?(t|tlh|thl)\b',near[0][1]) and load in ('50',''):
            d.put('transition_time_ns',r,g,f'tt at VCC = {delay:g} V, CL = {load or "?"} pF')
    if found:
        named = [(f[0],delay_path(f[2]['text']),*f[1:]) for f in found]
        best = min(f[0] for f in named)
        named = [f for f in named if f[0]==best]
        main = [f for f in named if not re.match(SIDE_PATH,f[1])] or named
        rank,label,_,r,g,load = main[0]
        if rails or both:                                               # the head names one supply only
            print(f'{Path(pdf).stem}: two supplies, read the delay by hand, p. {r["page"]}',file=sys.stderr)
        elif label or len(found)==1:                      # several rows and none says from where to where: no guess
            d.put('propagation_delay_ns',r,g,f'tpd, {label or "input to output"}, VCC = {delay:g} V, CL = {load or "?"} pF')
        else:
            print(f'{Path(pdf).stem}: the delay rows name no path, p. {r["page"]}',file=sys.stderr)
    circuit = {m for r in d.rows for m in re.findall(r'C ?L ?= ?(\d+) ?pF',r['whole'])}
    known = f'CL = {circuit.pop()} pF of the test circuit' if len(circuit)==1 else "CL as in the sheet's test circuit"
    return [(*o[:4],o[4].replace('CL = ? pF',known),o[5]) for o in d.out]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('cache',type=Path)
    ap.add_argument('mpn',nargs='*',help='part numbers, or all')
    ap.add_argument('--show',action='store_true')
    ap.add_argument('--propose',action='store_true',help='CACHE is a data sheet; one type number may follow')
    a = ap.parse_args(argv)
    if a.propose:
        for n,p,v,f,c,line in propose(a.cache,a.cache.stem,*a.mpn):
            print(f'{n}|{p}|{v}|{f}|{c}        < {line[:120]}')
        return 0
    import partgen_logic_series
    known,bad = entries(partgen_logic_series.SHEETS),0
    for mpn in known if a.mpn==['all'] else a.mpn:
        path = path_of(mpn)
        try:
            rec = record(known[mpn],a.cache,a.show)
            partlib.write(path,rec)
            problems = partlib.check(rec,path)
        except (ValueError,KeyError,IndexError,OSError) as err:
            problems = [f'{type(err).__name__} {err}']
        for p in problems:
            print(f'{mpn}: {p}')
        bad |= bool(problems)
    return bad


if __name__=='__main__':
    sys.exit(main())
