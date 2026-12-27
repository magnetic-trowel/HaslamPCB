# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the board physics (haslam.excite) learns about a part from the text on a board.

Two sources, both haslam.part/1 records:

    records/<class>/<MPN>.json   the full records, found by part number (`full`)
    board/<name>.json            board records (status "board record"): a part family named by a regular expression (`match`, tested
                                 against a part's value, footprint and part-number fields) with what one data sheet states for it.
                                 It may leave out any fact: the evaluator falls back on physics or a flagged prior

facts(record) turns a record into the evaluator's own numbers (SI units). A span is one number, [lo, hi], or [lo, typ, hi]
when the record gives a typical value and a limit:

    f_sw_Hz      clock_kHz with the clocks of the other modes; when a part on the board, a pin or a register sets the clock
                 (set_by of equations.clock_setting) clock_range_kHz instead, or nothing without it
    r_on_ohm     switch_mohm (a converter with one switch), else switch_high_side_mohm, else switch_low_side_mohm; a boost
                 the other way round, its high side being the rectifier; a MOSFET: rds_on_mohm and rds_on_10V_mohm, as the
                 gate drive is not known here
    v_sw_max_V   sw_abs_max_V                                         the largest allowed voltage
    c_sw_F       coss_pF
    cj_F         cj_pF of a diode and its cj_vs_vr curve from 1 V up
    vf_V         a diode's forward drop (forward_V): [lowest, typical, highest] at the current asked for, else at the printed one
    I_out_max_A  iout_max_A                                           one number: typ, else max, else min
    I_sw_max_A   current_limit_A of a converter with its switch inside: a bound on the switch current, never an output current.
                                                                      One number: min, else typ, else max
    I_d_max_A    id_A                                                 one number: typ, else max, else min
    I_f_max_A    if_avg_A                                             the same
    I_supply_A   supply_A, supply_max_A                               [typ/3, typ, max]; max is 3 typ where the sheet gives
                                                                      none or one over 10 typ (a driver's load current)

lookup(text, best, amps) answers for a board's text. A text that holds a full record's whole part number gets that record's facts. A
text that holds only the start of part numbers (`LMR51430`, made at 500 kHz and at 1.1 MHz) gets, for every fact, the range over
all records of the family, and its source names them: the board does not say which one is fitted. A board record whose own part
number is the text comes before the family; any other fills in what the full records do not state.
"""
from bisect import bisect_left
from functools import lru_cache
from math import exp, isclose, log, sqrt
from pathlib import Path
import re

from . import library

ROOT = Path(__file__).resolve().parent/'board'
SWITCHING = ('controller','charger','mosfet','driver','load_switch')
CLOCKS = ('clock_kHz','clock_range_kHz','clock_buck_kHz','clock_boost_kHz','clock_buck_boost_kHz')
# fact -> (record names, factor, classes). A fact takes its first group of names that the record has, and all names of that group
SPANS = (('f_sw_Hz',(CLOCKS,),1e3,SWITCHING),
         ('r_on_ohm',(('switch_mohm',),('switch_high_side_mohm',),('switch_low_side_mohm',),('rds_on_mohm','rds_on_10V_mohm')),1e-3,SWITCHING),
         ('c_sw_F',(('coss_pF',),),1e-12,SWITCHING),('cj_F',(('cj_pF',),),1e-12,('diode',)))
RATINGS = (('v_sw_max_V','sw_abs_max_V',SWITCHING,('max','typ','min')),('I_out_max_A','iout_max_A',('controller','charger'),('typ','max','min')),
           ('I_sw_max_A','current_limit_A',('controller',),('min','typ','max')),
           ('I_d_max_A','id_A',('mosfet',),('typ','max','min')),('I_f_max_A','if_avg_A',('diode',),('typ','max','min')))
CONSUMERS = ('mcu','module')
FULL_CLASSES = ('controller','mosfet','diode')          # full records with facts the evaluator reads
_SET = re.compile(r'\bR[A-Z]* ?=? ?[\d.]+ ?k[oOΩ]')    # a clock given at a stated setting resistor
_IF = re.compile(r'\bI_?F *=? *([\d.]+) *(m?)A\b',re.I)    # the forward current a printed drop holds at
_AT_C = re.compile(r'vf_vs_if(?:_(\d+)C)?$')               # the measured curves from 25 C up; a maker's model has another name
FAMILY_MIN = 5                                          # letters and digits of a text that may name a family by its start


def _si(x,scale):
    """x in SI units, without the last-digit noise of the unit factor."""
    return x if scale==1 else float(f'{x*scale:.12g}')


def _span(params,typical=True):
    """One number, [lo, hi] or [lo, typ, hi] over the published values; the first entry's typical value is the typical one."""
    v = [p[n] for p in params for n in ('min','typ','max') if n in p]
    lo,hi,typ = min(v),max(v),params[0].get('typ') if typical else None
    return lo if lo==hi else [lo,hi] if typ is None else [lo,typ,hi]


def _settable(record):
    """Does a part on the board, a pin or a register choose the clock? A full record says so (set_by); a board record in the text beside its clock."""
    by = record.get('equations',{}).get('clock_setting',{}).get('set_by')
    clock = record.get('params',{}).get('clock_kHz',{}).get('cond','')
    return by not in ('fixed','none') if by else bool(_SET.search(clock)) and 'range' not in clock


def _sources(record):
    """{fact: the record names it comes from}."""
    params,kind,out = record.get('params',{}),record.get('class'),{}
    for name,groups,_,kinds in SPANS:
        if name=='f_sw_Hz' and 'clock_range_kHz' not in params and _settable(record):
            continue                                    # known for the data sheet's test circuit only: no clock of a board
        if name=='r_on_ohm' and re.search(r'^\w* ?boost$',library.topology(record.get('summary',''))):
            groups = (groups[0],groups[2],groups[1],*groups[3:])      # a boost switches its low side; its high side is the rectifier
        if kind in kinds:
            hit = next(([k for k in g if k in params] for g in groups if g[0] in params),None)
            if hit:
                if 'clock_range_kHz' in hit:
                    hit = ['clock_range_kHz']           # clock_kHz then holds at the resistor of the data sheet's test only
                out[name] = hit
    for name,key,kinds,_ in RATINGS:
        if kind in kinds and any(params.get(key,{}).get(n,0)>0 for n in ('min','typ','max')):
            out[name] = [key]
    if 'I_sw_max_A' in out and library.topology(record.get('summary','')).endswith('controller'):
        del out['I_sw_max_A']                           # its switches are other parts
    if kind=='diode' and 'vf_V' in params:
        out['vf_V'] = ['vf_V']
    if kind in CONSUMERS and params.get('supply_A',{}).get('typ'):
        out['I_supply_A'] = [k for k in ('supply_A','supply_max_A') if k in params]
    return out


def forward_V(record,amps=None):
    """A diode's forward drop [lowest, typical, highest], or one number, at a forward current (A; None: the one its printed drop holds at).

    typical   the typical curve at 25 C, else the printed typical drop, else the printed maximum
    lowest    the lowest of the curves from 25 C up: a warm junction drops less
    highest   the printed maximum: it bounds every smaller current too. Beyond its own current it rises as the typical curve does

    A curve is read at its end where the current lies outside it: too high a drop below, too low a one above."""
    printed,curves = record['params']['vf_V'],record.get('curves',{})
    at = _IF.search(printed.get('cond',''))
    at = float(at[1])*(1e-3 if at[2] else 1) if at else None
    i = amps or at

    def read(name,x):
        pts = curves[name]['points']
        return library.interpolate(record,name,min(max(x,pts[0][0]),pts[-1][0]))
    warm = [read(k,i) for k in curves if _AT_C.match(k) and int(_AT_C.match(k)[1] or 25)>=25] if i else []
    typ = read('vf_vs_if',i) if i and 'vf_vs_if' in curves else None
    if amps is None or typ is None:
        typ = printed.get('typ',typ or printed.get('max',printed.get('min')))
    top = printed.get('max',typ)
    if amps and at and amps>at and 'vf_vs_if' in curves:
        top += read('vf_vs_if',amps)-read('vf_vs_if',at)
    lo,hi = min([typ,*warm]),max([typ,top,*warm])
    return typ if lo==hi else [lo,typ,hi]


def _outside(record,amps):
    """What forward_V assumes at a current its record does not reach, for the fact's source; '' where it assumes nothing."""
    if not amps:
        return ''
    at,curve = _IF.search(record['params']['vf_V'].get('cond','')),record.get('curves',{}).get('vf_vs_if')
    if curve:
        first,last = curve['points'][0][0],curve['points'][-1][0]
        if amps>last:
            return f' ASSUMED: the typical curve ends at {last:.3g} A; its drop there is taken at {amps:.3g} A, which is too low.'
        return f' ASSUMED: the typical curve starts at {first:.3g} A; its drop there is taken at {amps:.3g} A, which is too high.' if amps<first else ''
    amp = float(at[1])*(1e-3 if at[2] else 1) if at else None
    if amp and abs(amps/amp-1)<.01:
        return ''
    return f" ASSUMED: no curve; the drop printed at {f'{amp:.3g} A' if amp else 'an unstated current'} is taken at {amps:.3g} A" + \
        (f", which is too {'low' if amps>amp else 'high'}." if amp else '.')


def facts(record,amps=None):
    """{name: number, [lo, hi] or [lo, typ, hi]} for the evaluator; {} when the record holds nothing it reads. amps: the forward current of a
    diode, for its drop."""
    params,out = record.get('params',{}),{}
    scale = {name:x for name,_,x,_ in SPANS}
    order = {name:o for name,_,_,o in RATINGS}
    for name,keys in _sources(record).items():
        if name in scale:
            v = _span([params[k] for k in keys],name!='f_sw_Hz' or len(keys)==1)      # no clock mode is the typical one
            if name=='cj_F':
                curve = [q[1] for q in (record.get('curves',{}).get('cj_vs_vr') or {}).get('points',[]) if q[0]>=1]
                v = _span([*[params[k] for k in keys],*[dict(typ=y) for y in curve]])
            out[name] = [_si(x,scale[name]) for x in v] if isinstance(v,list) else _si(v,scale[name])
        elif name in order:
            out[name] = next(params[keys[0]][n] for n in order[name] if params[keys[0]].get(n,0)>0)
        elif name=='vf_V':
            out[name] = forward_V(record,amps)
        else:
            typ,top = params['supply_A']['typ'],params.get('supply_max_A',{}).get('max')
            out[name] = [typ/3,typ,top if top and typ<=top<=10*typ else 3*typ]
    return out


def doubts(record,keys):
    """The record's ambiguities about any of these record names, as one text ('' when there is none). Where only a curve of the
    maker's model contradicts the sheet, the sheet's value is not in doubt, and the text says so."""
    def left_out(a):
        curve = record.get('curves',{}).get(a['keys'][0],{})
        return a['kind']=='model' and curve.get('table_check',{}).get('result')=='contradicts'
    return ' '.join(f"The data sheet's value holds; model curve left out: {a['says']}" if left_out(a) else f"AMBIGUOUS ({a['kind']}): {a['says']} Used: {a['used']}"
                    for a in record.get('ambiguities',[]) if set(a['keys'])&set(keys))


def sources(record,amps=None):
    """{fact: one line naming the document, the place of the values, and what is ambiguous or assumed about them}. amps: as for facts."""
    out = {}
    for name,keys in _sources(record).items():
        p = record['params'][keys[0]]
        s = next(x for x in record['sources'] if x['id']==p['src'])
        out[name] = (f"{record['manufacturer']} {record['mpn']} {s['kind']} {s['url']} (" +
                     '; '.join(f"{k} {record['params'][k]['loc']}" for k in keys)+')'+
                     ' AMBIGUOUS (setting): a part on the board sets the clock; this is the range it can be set to.'*(keys==['clock_range_kHz'])+
                     ' '*bool(d := doubts(record,keys))+d+(_outside(record,amps) if name=='vf_V' else ''))
    return out


def records(root=ROOT):
    """{path: board record}: those without a `library` entry (written by hand) first, then by file name. The first of two
    equally good matches wins (haslam.excite.beliefs.best_match)."""
    recs = {p:library.load(p) for p in sorted(Path(root).glob('*.json'),key=lambda p:p.name)}
    return dict(sorted(recs.items(),key=lambda x:'library' in x[1]))


@lru_cache(maxsize=4)
def table(root=ROOT):
    """The board records as ({match, mpn, data, source, sources, record}, ...). Read once per process: do not change it."""
    return tuple(dict(match=r['match'],mpn=r['mpn'],data=d,source='; '.join(dict.fromkeys(s.values())),sources=s,record=r)
                 for r in records(root).values() if (d := facts(r)) for s in (sources(r),))


def plain(name):
    """A part number as compared: capital letters and digits only."""
    return re.sub(r'[^A-Z0-9]','',name.upper())


@lru_cache(maxsize=1)
def _names():
    """(sorted plain part numbers, {plain part number: path}) of the full records the evaluator can use. File names only: no
    record is opened."""
    at = {plain(p.stem):p for kind in FULL_CLASSES for p in (library.ROOT/kind).glob('*.json')}
    return sorted(at),at


@lru_cache(maxsize=4096)
def full(text):
    """(paths of the full records a text names, True when it holds the whole part number of one, the word that names them). The longest name in the text
    wins, the first of equally long ones; a text that only starts part numbers must cover FAMILY_MIN characters and not stop inside a number
    (TPS6213 does not name TPS62130)."""
    names,at = _names()
    words = [w for t in re.split(r'[\s:,;()]+',text or '') for w in map(plain,(t,*t.split('_'))) if w]
    words += [w[:-1]+'R' for w in words if len(w)>=8 and w[-1]=='T' and w not in at]      # TI: the small reel (T) of the same part (R)
    words = list(dict.fromkeys(words))      # in the order of the text: of two names of one length the first counts, in every run
    exact = max((w for w in words if w in at),key=len,default=None)
    if exact:
        return (at[exact],),True,exact
    for w in sorted(words,key=len,reverse=True):
        if len(w)<FAMILY_MIN or not re.search(r'[A-Z]',w) or not re.search(r'\d',w):
            continue
        hits = []
        for n in names[bisect_left(names,w):]:
            if not n.startswith(w):
                break
            if not (w[-1].isdigit() and n[len(w)].isdigit()):
                hits.append(at[n])
        if hits and len({p.parent.name for p in hits})==1:
            return tuple(hits),False,w
    return (),False,''


@lru_cache(maxsize=512)
def _read(path,amps=None):
    r = library.load(path)
    return r['mpn'],facts(r,amps),sources(r,amps)


def _join(values):
    """The range over several records' values of one fact. Its typical value is the geometric mean of the records' own typical values (a record
    without one counts with the middle of its range): the middle of the joint range can lie outside all of them."""
    middle = lambda x: sqrt(x[0]*x[-1]) if x[0]>0 else (x[0]+x[-1])/2
    three = [(v[0],v[1] if len(v)==3 else middle(v),v[-1]) if isinstance(v,(list,tuple)) else (v,v,v) for v in values]
    lo,hi,typ = min(v[0] for v in three),max(v[2] for v in three),sorted({v[1] for v in three})
    if lo==hi:
        return lo
    if len(typ)==1:
        return [lo,typ[0],hi]
    mean = exp(sum(log(v[1]) for v in three)/len(three)) if typ[0]>0 else sum(v[1] for v in three)/len(three)
    return [lo,hi] if isclose(mean,middle((lo,hi)),rel_tol=1e-9) else [lo,mean,hi]


def lookup(text,best,amps=None):
    """{fact: (value, source)} for a board's text; `best` is the entry of table() that names the text best, or None. amps: the forward current of
    a diode, for its drop (a board record has the printed one only)."""
    if amps and best and 'vf_V' in best['data']:
        best = dict(best,data=facts(best['record'],amps),sources=sources(best['record'],amps))
    paths,exact,word = full(text)
    out = {}
    if exact:
        _,data,src = _read(paths[0],amps)
        out = {k:(v,src[k]) for k,v in data.items()}
    elif paths:
        family = [_read(p,amps) for p in paths]
        whole = best and plain(best['mpn'])==word       # the board record is of the very part the text names: it comes first
        if whole:
            out = {k:(v,best['sources'][k]) for k,v in best['data'].items()}
        # else it is one more member of the family, unless the text says more than its pattern does (LMR16006X)
        wide = best and re.fullmatch(best['match'].replace('(?i)','').rstrip('$'),word,re.I)
        rows = family+([('board record '+best['match'],best['data'],best['sources'])] if wide else [])
        for k in dict.fromkeys(k for _,d,_ in family for k in d):
            have = [(m,d[k],s[k]) for m,d,s in rows if k in d]
            if k in out:
                continue
            if all(x==have[0][1] for _,x,_ in have):
                out[k] = (have[0][1],have[0][2]+f' The board text says only {word}.')
            else:
                out[k] = (_join([x for _,x,_ in have]),'AMBIGUOUS (variant): the board text names a family, not one part; range over '+
                          ', '.join(f'{m} {x}' for m,x,_ in have)+'. '+have[0][2]+
                          ''.join(f' {m}: {s[s.index("ASSUMED"):]}' for m,_,s in have[1:] if 'ASSUMED' in s))
    for k,v in (best['data'] if best else {}).items():
        out.setdefault(k,(v,best['sources'][k]))
    if 'I_out_max_A' in out:
        out.pop('I_sw_max_A',None)                      # the output rating is the tighter, published answer
    return out
