# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Which part it is where the operating facts state a part number (parts.<ref>.mpn). Three things are told apart, each from what the board file says,
before anything is written over it:

    identity    the stated number, else the board's: what records and part-number patterns look up. `restate` writes it into the board's text in place
                of the numbers there. `own`: the stated number is the one the board has, or an orderable variant of it, and nothing changes at all.
    kind        what the identity's record is (`kind_of`), else what the name rules read in the stated number, else what the board's text and circuit
                said; the last is taken from the board and told (haslam.circuit.roles.identified).
    quantities  value, ratings and body: the board's. A quantity with its unit beside a number (4u7-TMK212AB7475KG-T, VLC5045-6.8uH) stays when the
                number goes; a code inside the number (SRP5030-3R3M) is that part's and goes with it.

    restate('US1M', 'CGA5L3X5R1V106K160AB')     ('US1M', ('CGA5L3X5R1V106K160AB',))
    restate('US1M', '1N5819 40V Schottky')      ('US1M 40V Schottky', ('1N5819',))
    restate('US1M', '4u7-TMK212AB7475KG-T')     ('US1M 4u7', ('4u7-TMK212AB7475KG-T',))
    restate('US1M', '10uF/25V X7R')             ('10uF/25V X7R', ())
"""
from bisect import bisect_left
from functools import lru_cache
from pathlib import Path
import re
from typing import NamedTuple

from . import library
from .board import FAMILY_MIN, before_comma, full, plain

UNIT = r'[\d.,]+[FPNUµμMKGT]?(?:FD|F|HZ|H|V(?:DC|AC)?|AH?|W|R|J|OHMS?|Ω|PPM|MM|%)|[XYZ]\d[A-Z]|C[0O]G|NP[0O]'                             # 25V, 0.1MFD, Z12V, X7R
QUANTITY = rf'[A-Z]?(?:{UNIT})+|[\d.,]+[KMR][\d.]+%|[\d.,]+(?:N\d?|[FPUµμKMRVAHGTW]\d{{0,2}})?|R\d{{2,3}}'                                                               # 15pF50V, 10k1%, 4u7, 2R2, R005
QUANTITIES = re.compile(rf'(?:{QUANTITY})(?:[-+@±~*=X]+(?:{QUANTITY}))*',re.I)                                                                # 600R@100MHz, 128x64
PACKAGE = re.compile(r'[A-Z]{0,4}(?:SOT\d{1,4}|(?:SOIC|SOP|SO|SON|SOD|DFN|QFN|QFP|LGA|BGA|CSP|TO|DO|PAK|DIP|SIP)\d{1,3})(?:[A-Z]{1,2}|LD|PIN)?|SC\d{2,3}A?')
CHIP = re.compile(r'[A-Z]{0,3}(?:01005|0201|0402|0603|0805|1005|1206|1210|1608|1806|1812|2010|2012|2016|2220|2512|2520|3216|3225|4532|5025|5750|6332)(?:METRIC)?')
LAND = re.compile(r'[A-Z]+\d+P\d{2,}X\d{2,}[\dA-Z-]*|(?:CAP|RES|IND|LED|DIO)[A-Z]{0,3}\d+X\d+[A-Z]?',re.I)      # IPC-7351: SOT95P280X145-5N, CAPC1608X90N
STANDARD = re.compile(r'(?:RS|EIA|TIA)\d{3}[A-Z]?|(?:IEC|ISO|IEEE)\d+|(?:USB|DDR|PCIE?|HDMI|CAT)\d{1,2}[A-Z]?')          # RS-485 names an interface
# a quantity that stands on its own beside a part number: with its unit, and no maker's code (3R3M, 104K, 5.0) could be it
SAID = re.compile(r'\d[\d.,]*(?:[pnuµμ](?:FD?|H)?\.?|M(?:FD|HZ)|m?V(?:DC|AC)?|mA|m?W|m?(?:Ω|OHMS?)|mR|[kM](?:Ω|OHMS?)|[kMG]?HZ|%)|\d+(?:n\d|(?-i:n)\d\d|[puµμ]\d{1,2})(?:F|H)?|\d{1,2}V\d{1,2}|'
                  r'\d{1,2}(?:\.\d+)?k|\d{1,3}k\d{1,2}|X[5-8][RST]|Y5V|C0G|NP0',re.I)
RATED = re.compile(r'\d+(?:\.\d+)?A',re.I)                 # a rating beside such a quantity; alone it may be a code (SMBJ-12A)
PLAIN = re.compile(r'\d+R\d*',re.I)
JOINT = re.compile(r'[-+@±~*=]+')
WORD = re.compile(r'[^\s,;:()|/\\_]+')


@lru_cache(maxsize=1)
def _numbers():
    """{plain part number: path} of all full records, of the classes too that the evaluator looks nothing up in (haslam.parts.board.full), and of
    the numbers without the ordering code behind their comma (before_comma). File names only."""
    paths = sorted(library.ROOT.glob('*/*.json'))
    return {plain(p.stem):p for p in paths}|before_comma(paths)


@lru_cache(maxsize=1)
def _sorted():
    return sorted(_numbers())


@lru_cache(maxsize=65536)
def paths_of(number):
    """The full records that a part number names: the one of that number, else those that it starts (LM2596S), as haslam.parts.board.full does."""
    at,w = _numbers(),plain(number)
    for whole in (w,w[:-1]+'R' if len(w)>=8 and w[-1]=='T' else w):                     # TI: the small reel (T) of the same part (R)
        if whole in at:
            return (at[whole],)
    if len(w)<FAMILY_MIN or not re.search('[A-Z]',w) or not re.search(r'\d',w):
        return ()
    hits,names = [],_sorted()
    for n in names[bisect_left(names,w):]:
        if not n.startswith(w):
            break
        if not (w[-1].isdigit() and n[len(w)].isdigit()):
            hits.append(at[n])
    return tuple(dict.fromkeys(hits)) if len({p.parent.name for p in hits})==1 else ()


@lru_cache(maxsize=65536)
def recorded(number):
    """Whether the library has a record of this part number, or of its family."""
    from haslam.excite.beliefs import recorded as matched
    return plain(number) in _numbers() or matched(number)


@lru_cache(maxsize=65536)
def names_a_part(word):
    """Whether a word of a value or description is a part number, recorded or not: letters with digits (or eight digits), and neither a quantity, a package nor a standard."""
    word = word.strip('<>=~≈+-*?"\'')
    p = plain(word)
    if len(p)<4 or not re.search(r'\d',p):
        return False
    if paths_of(p):                                                         # also IRF-540N, 1N-4148W
        return True
    if not re.search('[A-Z]',p):
        return len(p)>=8
    left = [q for q in JOINT.split(word) if not (SAID.fullmatch(q) or PLAIN.fullmatch(q) or CHIP.fullmatch(plain(q)) or PACKAGE.fullmatch(plain(q)))]
    if not re.search(r'\d',''.join(left)):                                  # 100nF-50V-Ceramic-0603, RES-10K-0402, DCR=35mR
        return False
    if QUANTITIES.fullmatch(word) or PACKAGE.fullmatch(p) or LAND.fullmatch(word) or STANDARD.fullmatch(p) or CHIP.fullmatch(p):
        return False
    return len(re.findall(r'\d',p))>=2 or recorded(word)


def _reads(word):
    """Whether a parser of the board's values (haslam.circuit.values) reads a quantity with its unit in a word."""
    from haslam.circuit import values as V
    return bool(re.search(r'[^\d.,]',word)) and any(V.quantity(k,word) is not None for k in V.QUANTITIES)


def said_beside(word):
    """The quantities that a word holds beside the part number it names: each piece before the number that is one (2M2-RC0603), and behind it those that
    no maker's code writes, with a unit (SAID) a decimal point (WSL2512-0.005R) or the point where it holds (120R@100MHz). What else stands there is the number's (SRP5030-3R3M)."""
    if paths_of(word):
        return []
    parts = JOINT.split(word)
    at = next((i for i,q in enumerate(parts) if re.match('[A-Z]',q,re.I) and re.search(r'\d',q) and not SAID.fullmatch(q)),0)
    out = [q for i,q in enumerate(parts) if SAID.fullmatch(q) or (i<at or '.' in q or f'{q}@' in word) and _reads(q) or i<at and re.search(r'\d[^\d.,]',q) and QUANTITIES.fullmatch(q)]
    return [q for q in parts if q in out or out and RATED.fullmatch(q)]


def _strike(text,number,names,put):
    """The text without the words that `names` calls a part, and those words; `number` stands where the first of them stood."""
    gone,keep,here = [],{number,*number.split()},not put or holds(number,text)

    def one(w):
        if w in keep or not names(w):
            return w
        gone.append(w)
        return ' '.join([*([] if here or len(gone)>1 else [number]),*said_beside(w)])
    out = []
    for w in text.split():
        left = one(w) if w in keep or plain(w) in _numbers() else WORD.sub(lambda m:one(m[0]),w)          # (some numbers hold a slash or an underscore)
        out.append(left if left==w else left.strip('/,;:|_()'))
    return ' '.join(filter(None,out)) if gone else text,tuple(gone)


def holds(number,text):
    """Whether a text has the number as words of its own."""
    return f' {number} ' in f' {text} '


def values_kept(text,was,gone):
    """A restated text with every quantity that the board's parsers read in the text as it was filed, and not in the numbers that went (`gone`): the
    ones that the restated text no longer gives are written behind it."""
    from haslam.circuit import values as V
    if not gone:
        return text
    numbers = [' '.join(q for q in JOINT.split(w) if q not in said_beside(w)) for w in gone]
    for k,(_,unit) in V.QUANTITIES.items():
        q = V.quantity(k,was)
        if q is not None and V.quantity(k,text)!=q and all(V.quantity(k,w)!=q for w in (*numbers,*(w for w in gone if not said_beside(w)))):
            text += f" {V.si(q,unit).replace(' ','')}"
    return text


def without(number,text):
    """(the text without its part numbers other than the stated one, those that went)."""
    return _strike(text or '',str(number),names_a_part,False)


def restate(number,text):
    """(the text with its part numbers replaced by the stated one, the part numbers that went). A text that names no part stays as it is."""
    return _strike(text or '',str(number),names_a_part,True)


def footprint(number,lib_id):
    """A footprint's identifier without the parts that it spells (RF_Module:ESP32-WROOM-32, Samsung_CL05A104KA5NNNC:C0402), as a text to look parts up by.
    Only a recorded one counts: any other word may be the body, which the name goes on saying."""
    lib,colon,name = (lib_id or '').rpartition(':')
    left = lambda t:t if t==str(number) or not re.search(r'\d',t) else '' if known(t) else '_'.join(w for w in t.split('_') if w==str(number) or not known(w))
    return left(lib)+colon+left(name)


# -------------------------------------------------------------------------------------- the same part under two numbers
PACKING = re.compile(r'reel|tube|tray|tape|packing|pcs|package option|ordering information',re.I)
DIFFERS = re.compile(r'\d\s*[VA]\b')


@lru_cache(maxsize=4096)
def _variants(path):
    """The plain numbers under which a record's part is ordered: its own, and those of its variants that only the packing tells apart."""
    r = library.load(path)
    also = [v if isinstance(v,str) else v['mpn'] for v in r.get('variants') or ()
            if isinstance(v,str) or PACKING.search(v.get('note') or '') and not DIFFERS.search(v['note'])]
    base = plain(Path(path).stem.split(',')[0])                              # without the ordering code behind its comma
    return {plain(x) for x in (r['mpn'],*also)}-_numbers().keys()|{plain(r['mpn'])}|({base} if _numbers().get(base)==path else set())


@lru_cache(maxsize=65536)
def same(a,b):
    """Whether two numbers are one part: equal, or orderable variants in one record."""
    return plain(a)==plain(b) or any({plain(a),plain(b)}<=_variants(p) for x in (a,b) for p in paths_of(x))


def own(number,value,fields=(),lib_id=''):
    """Whether `number` is the part that the board names already: every number in the value is it, or only the family that it is of (LM2596); where the
    value has none or a family, those of the part-number fields, then those that the footprint spells. Beside it a word that the library does not
    know may stand (MCP1703T-3302 LDO 72dB-PSRR); a second part that it knows (1N5819/SS14) makes the number a choice."""
    number = str(number)
    if plain(number) in {plain(t) for t in (value,*fields) if t}-{''}:
        return True
    words = lambda t:[w for x in (t or '').split() for w in ([x] if plain(x) in _numbers() or same(x,number) else WORD.findall(x)) if names_a_part(w)]
    for names in (words(value),[w for t in fields for w in words(t)],[w for w in WORD.findall((lib_id or '').rpartition(':')[2]) if known(w)]):
        hits = [same(w,number) for w in names]
        others = [w for h,w in zip(hits,names) if not h and not plain(number).startswith(plain(w))]
        if any(hits):
            return not any(map(recorded,others))
        if others:
            return False
    return False


def known(word):
    """Whether a word of a footprint's name is a part of the library's."""
    p = plain(word)
    return bool(len(p)>=FAMILY_MIN and re.search('[A-Z]',p) and not PACKAGE.fullmatch(p) and (p in _numbers() or full(word)[2] or recorded(word)))


# ------------------------------------------------------------------------------------------------------ what a record is
# class of a record -> (kind, subtype) in the words of haslam.circuit.roles; a subtype of None is read from the summary by the same rules
KINDS = {'controller':('ic','regulator_switching'),'regulator':('ic','regulator_linear'),'load_switch':('ic','load_switch'),'charger':('ic','charger'),
         'gate_driver':('ic','gate_driver'),'reference':('ic','reference'),'supervisor':('ic','logic'),'battery_protector':('ic','battery_monitor'),
         'mcu':('ic','mcu'),'module':('module',None),'protection':('diode',None),'diode':('diode',None),'zener':('diode','zener'),
         'bridge':('diode','bridge'),'mosfet':('transistor',None),'bjt':('transistor',None),'igbt':('transistor',None),'jfet':('transistor',None),
         'capacitor':('capacitor',None),'inductor':('inductor',None),'coupled_inductor':('inductor',None),'ferrite_bead':('ferrite',None),
         'common_mode_choke':('common_mode_choke',None),'transformer':('transformer',None),'led':('led',None),'crystal':('crystal',None),
         'resonator':('crystal',None),'fuse':('fuse',None),'resettable_fuse':('fuse',None),'ntc':('thermistor',None),'inrush_limiter':('thermistor',None),
         'optocoupler':('optocoupler',None),'sense_resistor':('resistor','shunt')}
FUNCTIONS = {'logic':'logic','memory':'memory','sensor':'sensor','rs485':'interface','can':'interface','port expander':'interface','motor driver':'motor_driver'}


@lru_cache(maxsize=65536)
def records_of(text):
    """The records of the part that a text names, by the longest number in it: the full ones, else the board record."""
    from haslam.excite.beliefs import best_match
    from . import board,lookuptable
    if paths := full(text)[0] or next(filter(None,map(paths_of,(text,*text.split()))),()):
        return tuple(map(library.load,paths))
    hit = best_match(lookuptable.candidates(text),lambda e:e['match'],text) if text else None
    return (library.load(board.ROOT/f"{hit['name']}.json"),) if hit else ()


@lru_cache(maxsize=65536)
def names_another(value,text):
    """Whether a field's text names a recorded part of another kind than the one that the board's value names: a library symbol copied from another part
    keeps that one's number in a field (DS90LV027AQMA in the value, REF5030AID in 'Part Number'; IRLML2803 and MMBT2222AT). Two parts of one kind are
    equivalents, and the field may say more than the value (LM1117 with AMS1117-3.3: its output voltage). A value that starts with a quantity
    (10u 50V X7R TPS56637 VIN) names the part that this one serves, not itself."""
    first = (value or '').split()
    if not first or not any(names_a_part(w) for w in (first[0],*WORD.findall(first[0]))):
        return False
    mine,other = records_of(value),records_of(text or '')
    if not mine or not other or {r['mpn'] for r in mine}&{r['mpn'] for r in other}:
        return False
    words = lambda t:[plain(w) for x in t.split() for w in dict.fromkeys((x,*WORD.findall(x))) if names_a_part(w)]     # D_BAT54C: also BAT54C
    if any(a.startswith(b) or b.startswith(a) for a in words(value) for b in words(text)) or any(re.search(r['match'],text) for r in mine if r.get('match')):
        return False
    a,b = ((k.kind,k.subtype) if (k := kind_of(t)) else None for t in (value,text))
    return a!=b if a is None or b is None else a[0]!=b[0] or None not in (a[1],b[1]) and a[1]!=b[1]


def orders_of(records):
    """The full records of the part that a lone board record is of ('MCP73831-2-OT' has the board record MCP73831: its twelve order numbers), () where
    there are none: what the board record does not state is what all of them state."""
    if len(records)!=1 or records[0].get('summary') or not records[0].get('mpn'):
        return ()
    return tuple(r for r in records_of(records[0]['mpn']) if r.get('summary') and r['class']==records[0]['class'])


class Kind(NamedTuple):
    """What a record says its part is. What several records of a family do not agree on is left out."""
    kind: str
    subtype: str|None
    who: str                    # the record's name and class
    coarse: bool                # the subtype is only the `function` word of a board record: a naming rule outranks it


@lru_cache(maxsize=65536)
def kind_of(text):
    """The Kind of the part that a text names, from its record; None without a record, or where the class says no kind. What a converter can be connected
    to and what it gives is haslam.circuit.part_limits.limits."""
    each = [r for r in records_of(text) if r['class'] in KINDS or r.get('function') in FUNCTIONS]
    if not each:
        return None
    r,said = each[0],' '.join((each[0].get('summary') or '').split())
    kind,sub = KINDS.get(r['class']) or ('ic',FUNCTIONS[r['function']])
    if r['class']=='controller':
        coil = re.search('inductor|buck|boost|step-',said[:200],re.I) and not re.search(r'no inductor|without (?:an )?inductor|inductorless',said[:200],re.I)
        sub = 'charge_pump' if re.search(r'charge[- ]pump|switched[- ]capacitor',said[:200],re.I) and not coil else \
              'regulator_module' if all('isolation_kV' in (x.get('params') or {}) for x in each) or re.search(r'\bmodule\b|integrated inductor',said[:200],re.I) else sub
    if kind=='diode' and r['class']=='protection':
        lines = {len((x.get('topology') or {}).get('lines') or ()) for x in each}
        sub = None if len(lines)>1 or lines=={0} else 'tvs' if lines=={1} else 'esd_array'
    if r['class']=='mosfet':
        said = {'N':'N-channel','P':'P-channel'}[r['polarity']] if len({x.get('polarity') for x in each})==1 and r.get('polarity') else ''
    if sub is None:
        from haslam.circuit.roles import TEXT_RULES
        sub = next((s for k,s,_,rx in TEXT_RULES if k==kind and s and rx.search(said[:200])),None)
    return Kind(kind,sub,f"{r['mpn']} (class {r['class']})",r['class'] not in KINDS)
