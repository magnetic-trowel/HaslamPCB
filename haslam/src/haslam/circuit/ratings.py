# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The current and voltage a part's own text rates its load path for, read by meaning and not by position.

A part's text (value, part number, descriptions) mixes ratings of different things: a relay's coil and its contacts, a
fuse's hold, trip and breaking current, a transistor's continuous and pulsed drain current, the condition of a test. Each
figure is attributed by the words of its clause (_figures); figures of something else than the load path are dropped, and
figures inside a part code (5566-02A, KT05-1A-40L, SRD-05VDC-SL-C) are not read at all.

A wrong low current or a coil's voltage taken for the contacts' is a fire or a shock, a wrong high one costs copper. So
what stays ambiguous (several different figures; a relay's figure in mA or beside a DC voltage that nothing says is the
contacts') is read as the highest figure and is not `sure`: haslam.circuit.load_paths then takes it as the least the part may
carry, never as a limit, and marks the net assumed. A voltage nothing ties to the contacts or the fuse is unknown (None)."""
import re
from typing import NamedTuple

from . import values as V

_AMPS = re.compile(r'(?<![\w.])[TF]?' + V.NUM + r'\s?(m?)A(?:[TF](?![A-Za-z0-9]))?(?:(?![A-Za-z0-9+])|(?=\d+\s?V))(?!\s?[hH]\b)')
_VOLTS = re.compile(r'(?:(?<![\w.])|(?<=\dA))' + V.NUM + r'\s?[vV](?:\s?\(?(AC|DC|ac|dc)\b\)?|(AC|DC|ac|dc)(?![A-Za-z0-9]))?(?![A-Za-z0-9])')
_CODE = re.compile(r'[A-Za-z0-9)]-$')                                   # a figure joined to a word by a hyphen: a part code ...
_UNIT = re.compile(r'\d\s?(?:m?A|[vV](?:AC|DC|ac|dc)?|VAC|VDC)-$')      # ... unless the word is another figure (20V-2.1A)
_CLAUSE = re.compile(r'[,;|()•]+\s|\s[/•|]\s|\n')
COIL = r'\bcoils?\b|\bwinding\b|\bpick-?up\b|\bdrop-?out\b|\bpull-?in\b|\bIft\b|\bIF\b|\binput\b|\btrigger\b|\bcontrol\b'
CONTACT = r'\bcontacts?\b|\bswitch(?:ing|ed|es)?\b|\bload\b|\boutput\b|\bcarry(?:ing)?\b|\bresistive\b'
# a current that is not what the part carries for long: tripping, breaking, pulsed, saturation, leakage
OTHER = r'\bI?-?trip\b|\bbreak(?:ing)?\b|\binterrupt\w*|\brupture\b|\bsurge\b|\binrush\b|\bpeak\b|\bpulsed?\b|\bI[DC]M\b|\bIFSM\b|' \
        r'\bImax\b|\bsat(?:uration)?\b|\bIsat\b|\bleak\w*'
_KEYS = re.compile(f'(?P<coil>{COIL})|(?P<contact>{CONTACT})', re.I)
SKIP_FIELDS = ('Datasheet', 'Sheetfile', 'Sheetname', 'Reference')


class Figure(NamedTuple):
    value: float
    text: str
    label: str          # 'coil' | 'contact' | 'other' | '' (nothing says)
    beside: str         # the figure of the other quantity next to it, '' when there is none
    milli: bool


class Rating(NamedTuple):
    value: float
    source: str
    sure: bool


def _texts(part):
    """The part's value, then its other texts, each once."""
    out = [part.value or '']
    for k, v in part.fields.items():
        if k not in SKIP_FIELDS and str(v) not in out:
            out.append(str(v))
    return [re.sub(r'https?://\S+', ' ', t) for t in out]


def _label(clause, m, relay):
    """What the figure `m` of a clause belongs to."""
    chunk = re.search(r'\S*$', clause[:m.start()]).group(0)
    if '@' in chunk and not re.search(r'hold|trip', chunk, re.I):
        return 'other'                                                  # the condition of another figure (7.5 ohm@10V,500mA)
    near = re.split(r'\d\s?m?A\b', clause[:m.start()])[-1][-24:], re.sub(r'\w+\s?[@=:].*', '', re.split(r'\d', clause[m.end():])[0][:16])
    if re.search(OTHER, near[1], re.I) or (re.search(OTHER, near[0], re.I) and not re.search(r'\bI?-?hold\b', near[1], re.I)):
        return 'other'
    if not relay:
        return ''
    keys = list(_KEYS.finditer(clause))
    kinds = {k.lastgroup for k in keys}
    if len(kinds) == 1:
        return kinds.pop()
    if not keys:
        return ''
    # coil and contacts in one clause: the words stand all before their figures, or all after
    first = min(x.start() for rx in (_AMPS, _VOLTS) for x in rx.finditer(clause))
    if keys[0].start() < first:
        return [k for k in keys if k.start() < m.start()][-1].lastgroup
    after = [k for k in keys if k.start() >= m.end()]
    return (after[0] if after else keys[-1]).lastgroup


def _figures(rx, text, relay=False):
    """The Figures of one text that `rx` (_AMPS or _VOLTS) reads."""
    other = _VOLTS if rx is _AMPS else _AMPS
    out = []
    if not relay:
        text = text.replace('_', ' ')       # R_0R_22.4A_0603 states 22.4 A; a relay's G5RL_1A_E has one form A contact
    for clause in _CLAUSE.split(text):
        for m in rx.finditer(clause):
            before = clause[:m.start()]
            if (_CODE.search(before) and not _UNIT.search(before)) or re.match(r'0\d', m.group(1)) or ('.' not in m.group(1) and len(m.group(1).strip('0')) > 3):
                continue                                                # part of a code: no rating has a leading zero or four digits
            v = float(m.group(1)) * (1e-3 if rx is _AMPS and m.group(2) else 1.0)
            if v <= 0:
                continue
            beside = next((x.group(0) for x in other.finditer(clause) if 0 <= x.start() - m.end() <= 3 or 0 <= m.start() - x.end() <= 3), '')
            out.append(Figure(v, m.group(0).strip(), _label(clause, m, relay), beside, bool(rx is _AMPS and m.group(2))))
    return out


def amps(part, kind):
    """Rating of the current the load path of `part` (a haslam.circuit part of `kind`) carries, or None when its text states
    none. A fuse's own value comes before its other texts, which often describe the holder or another size of its series."""
    relay = kind == 'relay'
    texts = _texts(part)
    coil = []
    found = []
    for i, t in enumerate(texts):
        f = _figures(_AMPS, t, relay)
        coil += [x for x in f if x.label == 'coil']
        found += [x for x in f if x.label not in ('coil', 'other')]
        if kind == 'fuse' and i == 0 and found:
            break
    if not found:
        return None
    top = max(found, key=lambda x: x.value)
    sure = len({x.value for x in found}) == 1 and all(x.value < top.value for x in coil)
    if relay and sure and not any(x.label == 'contact' or _ac(x.beside) for x in found):
        # nothing says these are the contacts': a figure in mA, or beside a DC voltage, may be the coil's
        # and '1A' to '4A' may count form A contacts
        sure = not any(x.milli or x.beside or re.fullmatch(r'[1-4]A', x.text) for x in found)
    return Rating(top.value, f"{part.refdes} states {top.text}", sure)


def _ac(text):
    return bool(re.search(r'V\s?\(?AC', text, re.I))


def volts(part, kind):
    """The highest voltage the text rates the part's contacts or fuse element for, or None: unknown. A relay's voltage is
    its contacts' only when a word says so or it is an AC one; its coil's, in words or in the part number, never counts."""
    relay = kind == 'relay'
    out = []
    for i, t in enumerate(_texts(part)):
        for x in _figures(_VOLTS, t, relay):
            if x.label in ('coil', 'other'):
                continue
            if not relay or x.label == 'contact' or _ac(x.text):
                out.append(x.value)
        if kind == 'fuse' and i == 0 and out:
            break
    return max(out) if out else None
