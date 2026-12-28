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
    f_bw_Hz      bandwidth_kHz of an amplifier; else what one conversion of a converter that averages its input passes, 0.443 /
                 conversion_time_us; else an op-amp's gain_bandwidth_MHz, about what its closed loop passes at a gain of 1 (a
                 gain of G: 1/G of it). Op-amp sheets give a typical value only: no spread
    f_bw_ohm_Hz  of an amplifier whose bandwidth falls as the board's load resistor rises (bandwidth_load_kohm: the resistors
                 its sheet gives bandwidth_kHz at): their product
    f_sample_Hz  sampling_kHz of a converter that averages: an input near a harmonic of it does not average out
    v_sw_max_V   sw_abs_max_V                                         the largest allowed voltage
    c_sw_F       coss_pF
    cj_F         cj_pF of a diode and its cj_vs_vr curve from 1 V up
    I_out_max_A  iout_max_A                                           one number: typ, else max, else min
    I_sw_max_A   current_limit_A of a converter with its switch inside: a bound on the switch current, never an output current.
                                                                      One number: min, else typ, else max
    I_d_max_A    id_A                                                 one number: typ, else max, else min
    I_f_max_A    if_avg_A                                             the same
    I_supply_A   supply_A, supply_max_A                               [typ/3, typ, max]; max is 3 typ where the sheet gives
                                                                      none or one over 10 typ (a driver's load current)
    L_H, C_F     inductance_uH, capacitance_uF                       exact passive part numbers only
    DCR_ohm      dcr_mohm with a stated typical value. DCR_max_ohm keeps a maximum separate

lookup(text, best) answers for a board's text. A text that holds a full record's whole part number gets that record's facts. A
text that holds only the start of part numbers (`LMR51430`, made at 500 kHz and at 1.1 MHz) gets, for every fact, the range over
all records of the family, and its source names them: the board does not say which one is fitted. A board record whose own part
number is the text comes before the family; any other fills in what the full records do not state.
"""
from bisect import bisect_left
from functools import lru_cache
from math import sqrt
from statistics import median
from pathlib import Path
import re
import json

from . import library

ROOT = Path(__file__).resolve().parent/'board'
SWITCHING = ('controller','charger','mosfet','driver','load_switch')
CLOCKS = ('clock_kHz','clock_range_kHz','clock_buck_kHz','clock_boost_kHz','clock_buck_boost_kHz')
# fact -> (record names, factor, classes). A fact takes its first group of names that the record has, and all names of that group
SPANS = (('f_sw_Hz',(CLOCKS,),1e3,SWITCHING),
         ('L_H',(('inductance_uH',),),1e-6,('inductor',)),
         ('C_F',(('capacitance_uF',),),1e-6,('capacitor',)),
         ('r_on_ohm',(('switch_mohm',),('switch_high_side_mohm',),('switch_low_side_mohm',),('rds_on_mohm','rds_on_10V_mohm')),1e-3,SWITCHING),
         ('f_bw_Hz',(('bandwidth_kHz',),),1e3,('ic',)),('f_sample_Hz',(('sampling_kHz',),),1e3,('ic',)),
         ('c_sw_F',(('coss_pF',),),1e-12,SWITCHING),('cj_F',(('cj_pF',),),1e-12,('diode',)))
RATINGS = (('v_sw_max_V','sw_abs_max_V',SWITCHING,('max','typ','min')),('I_out_max_A','iout_max_A',('controller','charger'),('typ','max','min')),
           ('I_sw_max_A','current_limit_A',('controller',),('min','typ','max')),
           ('I_d_max_A','id_A',('mosfet',),('typ','max','min')),('I_f_max_A','if_avg_A',('diode',),('typ','max','min')))
CONSUMERS = ('mcu','module')
FULL_CLASSES = ('controller','mosfet','diode')          # full records with facts the evaluator reads
_SET = re.compile(r'\bR[A-Z]* ?=? ?[\d.]+ ?k[oOΩ]')    # a clock given at a stated setting resistor
FAMILY_MIN = 5                                          # letters and digits of a text that may name a family by its start


# an average over a time T passes 1/sqrt(2) of a sinusoid at this over T: sin(pi x) / (pi x) = 1/sqrt(2)
AVERAGE_BW = 0.442946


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
    if kind == 'ic' and 'f_bw_Hz' not in out:
        out.update({'f_bw_Hz':[k] for k in ('conversion_time_us','gain_bandwidth_MHz') if k in params})
    if 'bandwidth_load_kohm' in params:
        out['f_bw_ohm_Hz'] = ['bandwidth_kHz','bandwidth_load_kohm']
    if kind in CONSUMERS and params.get('supply_A',{}).get('typ'):
        out['I_supply_A'] = [k for k in ('supply_A','supply_max_A') if k in params]
    if kind == 'inductor':
        winding = params.get('dcr_mohm', {})
        if winding.get('typ', 0) > 0:
            out['DCR_ohm'] = ['dcr_mohm']
        if winding.get('max', 0) > 0:
            out['DCR_max_ohm'] = ['dcr_mohm']
    return out


def facts(record):
    """{name: number, [lo, hi] or [lo, typ, hi]} for the evaluator; {} when the record holds nothing it reads."""
    params,out = record.get('params',{}),{}
    scale = {name:x for name,_,x,_ in SPANS}
    order = {name:o for name,_,_,o in RATINGS}
    for name,keys in _sources(record).items():
        if keys == ['conversion_time_us']:               # a converter that averages its input over the conversion
            v = _span([params[keys[0]]])
            v = [_si(AVERAGE_BW/x,1e6) for x in (reversed(v) if isinstance(v,list) else (v,))]
            out[name] = v if len(v)>1 else v[0]
        elif name == 'f_bw_ohm_Hz':                      # the widest at the smallest resistor, the narrowest at the largest
            f,r = (params[k] for k in keys)
            v = sorted({_si(f['max']*r['min'],1e6),_si(f['min']*r['max'],1e6)})
            out[name] = v if len(v)>1 else v[0]
        elif keys == ['gain_bandwidth_MHz']:             # an op-amp's closed loop at a gain of 1
            v = _span([params[keys[0]]])
            out[name] = [_si(x,1e6) for x in v] if isinstance(v,list) else _si(v,1e6)
        elif name in scale:
            v = _span([params[k] for k in keys],name!='f_sw_Hz' or len(keys)==1)      # no clock mode is the typical one
            if name=='cj_F':
                curve = [q[1] for q in (record.get('curves',{}).get('cj_vs_vr') or {}).get('points',[]) if q[0]>=1]
                v = _span([*[params[k] for k in keys],*[dict(typ=y) for y in curve]])
            out[name] = [_si(x,scale[name]) for x in v] if isinstance(v,list) else _si(v,scale[name])
        elif name == 'DCR_max_ohm':
            out[name] = _si(params['dcr_mohm']['max'], 1e-3)
        elif name == 'DCR_ohm':
            v = _span([params['dcr_mohm']])
            out[name] = [_si(x,1e-3) for x in v] if isinstance(v,list) else _si(v,1e-3)
        elif name in order:
            out[name] = next(params[keys[0]][n] for n in order[name] if params[keys[0]].get(n,0)>0)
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


def sources(record):
    """{fact: one line naming the document, the place of the values, and what is ambiguous about them}."""
    out = {}
    for name,keys in _sources(record).items():
        p = record['params'][keys[0]]
        s = next(x for x in record['sources'] if x['id']==p['src'])
        out[name] = (f"{record['manufacturer']} {record['mpn']} {s['kind']} {s['url']} (" +
                     '; '.join(f"{k} {record['params'][k]['loc']}" for k in keys)+')'+
                     ' AMBIGUOUS (setting): a part on the board sets the clock; this is the range it can be set to.'*(keys==['clock_range_kHz'])+
                     ' '*bool(d := doubts(record,keys))+d)
    return out


def records(root=ROOT):
    """{path: board record}: those without a `library` entry (written by hand) first, then by file name. The first of two
    equally good matches wins (haslam.excite.beliefs.best_match)."""
    recs = {p:library.load(p) for p in sorted(Path(root).glob('*.json'),key=lambda p:p.name)}
    return dict(sorted(recs.items(),key=lambda x:'library' in x[1]))


@lru_cache(maxsize=4)
def table(root=ROOT):
    """The board records as ({match, mpn, data, source, sources}, ...). Read once per process: do not change it."""
    return tuple(dict(match=r['match'],mpn=r['mpn'],data=d,source='; '.join(dict.fromkeys(s.values())),sources=s)
                 for r in records(root).values() if (d := facts(r)) for s in (sources(r),))


@lru_cache(maxsize=2)
def sense_bandwidth(monitor=False):
    """(typ, lo, hi, n) of the input bandwidth (Hz) over the recorded current-sense amplifiers, or over the power monitors, which
    average over a conversion: the median of their typical values, the least and the largest. For such a part that no record
    names. An amplifier whose bandwidth the board's load resistor sets is no example of another's."""
    from haslam.intent.facts import interval
    key = 'conversion_time_us' if monitor else 'bandwidth_kHz'
    v = [interval(facts(r)['f_bw_Hz'],r['mpn']) for r in records().values()
         if r['class']=='ic' and key in r['params'] and 'bandwidth_load_kohm' not in r['params']]
    return median(x[0] for x in v),min(x[1] for x in v),max(x[2] for x in v),len(v)


def plain(name):
    """A part number as compared: capital letters and digits only."""
    return re.sub(r'[^A-Z0-9]','',name.upper())


def _words(text):
    """The words of a board's text that may be part numbers, in its order: of two names of one length the first counts, in every run."""
    return [w for t in re.split(r'[\s:,;()]+',text or '') for w in map(plain,(t,*t.split('_'))) if w]


@lru_cache(maxsize=8)
def _files(kind):
    return {plain(p.stem):p for p in (library.ROOT/kind).glob('*.json')}


@lru_cache(maxsize=512)
def record(text,kinds,same=None):
    """The full record (haslam.part/1, any class of `kinds`) whose whole part number a board's text holds, else the only one whose
    part number it starts; None when none or several fit. same: a function of a record; when it gives one and the same answer for
    every record that fits (the packages of one part), the first of them is the record."""
    at = {n:p for k in kinds for n,p in _files(k).items()}
    words = sorted(dict.fromkeys(_words(text)),key=len,reverse=True)
    hit = next((at[w] for w in words if w in at),None)
    for w in () if hit else words:
        if len(w)>=FAMILY_MIN and re.search(r'[A-Z]',w) and re.search(r'\d',w):
            hits = [p for n,p in at.items() if n.startswith(w) and not (w[-1].isdigit() and n[len(w)].isdigit())]
            if hits:
                one = len(hits)==1 or same and (a := same(library.load(hits[0]))) is not None and all(same(library.load(p))==a for p in hits[1:])
                hit = hits[0] if one else None
                break
    return library.load(hit) if hit else None


@lru_cache(maxsize=1)
def _names():
    """(sorted plain part numbers, {plain part number: path}) of the full records the evaluator can use. File names only: no
    record is opened."""
    at = {plain(p.stem):p for kind in FULL_CLASSES for p in (library.ROOT/kind).glob('*.json')}
    return sorted(at),at


@lru_cache(maxsize=1)
def _passive_names():
    # Unlike controller families, a passive prefix says nothing about
    # its value. Preserve punctuation and reject ambiguous identities.
    paths = {}
    for kind in ('inductor', 'capacitor'):
        for path in (library.ROOT / kind).glob('*.json'):
            key = path.stem.upper()
            paths[key] = None if key in paths else path
    return paths


@lru_cache(maxsize=4096)
def passive_path(text):
    names = _passive_names()
    matches = {names[w] for w in re.split(r'[\s:,;()]+', (text or '').upper()) if w in names}
    return matches.pop() if len(matches) == 1 else None


@lru_cache(maxsize=4096)
def full(text):
    """(paths of the full records a text names, True when it holds the whole part number of one, the word that names them). The longest name in the text
    wins, the first of equally long ones; a text that only starts part numbers must cover FAMILY_MIN characters and not stop inside a number
    (TPS6213 does not name TPS62130)."""
    passive = passive_path(text)
    if passive:
        return (passive,), True, plain(passive.stem)
    names,at = _names()
    words = _words(text)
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


@lru_cache(maxsize=128)
def _record(path):
    return library.load(path)


def capacitor(text):
    """Exact capacitor record for bias curves, or None. Treat the result as read-only."""
    path = passive_path(text)
    if path and path.parent.name == 'capacitor':
        return _record(path)


@lru_cache(maxsize=512)
def _read(path):
    r = _record(path)
    return r['mpn'],facts(r),sources(r)


def _join(values):
    """The range over several records' values of one fact; the typical value is kept when all agree on it."""
    three = [(v[0],v[1] if len(v)==3 else sqrt(v[0]*v[-1]) if v[0]>0 else (v[0]+v[-1])/2,v[-1]) if isinstance(v,(list,tuple)) else (v,v,v) for v in values]
    lo,hi = min(v[0] for v in three),max(v[2] for v in three)
    typ = {v[1] for v in three}
    return lo if lo==hi else [lo,typ.pop(),hi] if len(typ)==1 else [lo,hi]


@lru_cache(maxsize=1)
def supplements():
    """Sourced scalar estimates pending full library review. Never override a library fact."""
    return json.loads(ROOT.with_name("converter_supplements.json").read_text())


def lookup(text,best,*,supplement=None):
    """{fact: (value, source)} for a board's text; `best` is the entry of table() that names the text best, or None."""
    paths,exact,word = full(text)
    out = {}
    if exact:
        _,data,src = _read(paths[0])
        out = {k:(v,src[k]) for k,v in data.items()}
    elif paths:
        family = [_read(p) for p in paths]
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
                          ', '.join(f'{m} {x}' for m,x,_ in have)+'. '+have[0][2])
    for k,v in (best['data'] if best else {}).items():
        out.setdefault(k,(v,best['sources'][k]))
    if supplement:
        for key,value in supplement["data"].items():
            out.setdefault(key,(value,supplement["source"]))
    if 'I_out_max_A' in out:
        out.pop('I_sw_max_A',None)                      # the output rating is the tighter, published answer
    return out
