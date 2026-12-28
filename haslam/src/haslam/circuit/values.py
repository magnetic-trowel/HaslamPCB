# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Parse the free-text facts a board file carries: component values, packages, net names.

Everything here is a pure function of one string. Parsers return None when the text does
not say. A bare number is read by the convention of its kind of part ("100" on a capacitor is
100 pF, "104" 100 nF, "0.1" 0.1 uF, "12" on a crystal 12 MHz): a guess, which `ambiguity` reports with
the other reading unless the number settles it. A number that no part of the kind can have ("742792625" on an
inductor) is no value but a part number (`order_number`). Callers attach the matched text as evidence.

Numbers are read in both notations in use: a decimal point with a thousands comma ("4.7uF",
"1,000,000pF") and a decimal comma with a thousands point ("4,7uF", "1.000.000pF"). A group that
is a decimal in one and thousands in the other ("4,700pF") is settled by the part where it can be
("32,768kHz" is the watch crystal); otherwise the parser takes its best guess (a point is a decimal
point, a comma a thousands comma) and `ambiguity` reports the guess and the other reading (the brief
lists every guess; haslam.board_hazards raises value_guessed).

- `capacitance`, `resistance`, `inductance`, `frequency`: SI values from a value field
  ("100nF/50V", "4u7", "0R05", "10uH 3A", "32.768kHz").
- `rated_voltage`: a capacitor's voltage rating ("10uF 25V") or a field ("Voltage": "16V").
- `net_voltage`: nominal voltage from a rail name ("+3V3", "VCC_12V", "1V8", "-12V").
- `package`: imperial chip size and body class from a footprint name ("C_0402_1005Metric",
  "CAPC1608X90N", "CP_Elec_6.3x5.4").
- `clean_net`: a net name without its sheet path and KiCad escapes ("~{RESET}" -> "RESET",
  with the active-low flag; "{slash}" -> "/"), upper case.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

_MICRO = str.maketrans({'µ': 'u', 'μ': 'u'})
_SEP = re.compile(r'[_/,;|()\[\]]+')

_PKG_IMPERIAL = ('01005', '0201', '0402', '0603', '0805', '1008', '1206', '1210', '1806', '1812',
                 '2010', '2220', '2512', '2920')
_METRIC_TO_IMPERIAL = {'0402': '01005', '0603': '0201', '1005': '0402', '1608': '0603', '2012': '0805',
                       '2520': '1008', '3216': '1206', '3225': '1210', '4532': '1812', '5025': '2010',
                       '5750': '2220', '6332': '2512'}
_CHIP_AREA = {'01005': 0.08, '0201': 0.18, '0402': 0.5, '0603': 1.28, '0805': 2.5, '1008': 5.0,
              '1206': 5.12, '1210': 8.0, '1806': 7.2, '1812': 14.4, '2010': 12.5, '2220': 28.5,
              '2512': 20.0, '2920': 37.5}
_PKG_RE = re.compile(r'(?<![\d.])(' + '|'.join(_PKG_IMPERIAL) + r')(?![\d.])')
_IPC_RE = re.compile(r'(?:CAP|RES|IND|LED|DIO)[CM]?(\d{4})X', re.I)
_METRIC_RE = re.compile(r'(\d{4})Metric', re.I)


# a number as value fields write it: '10', '4.7', and '.1' (a leading-dot decimal, '.1uF', '.33uH'; the
# lookbehind (?<![\w.]) each pattern puts before it keeps '1.5' from matching at '.5'). NUM is that number
# group for parsers elsewhere (current ratings, net voltages); put a lookbehind excluding '.' before it.
NUM = r'(\d+(?:\.\d+)?|\.\d+)'

# Digit separators. Value fields are written in two notations: '4.7uF' / '1,000pF' (decimal point, thousands
# comma) and '4,7uF' / '1.000pF' (decimal comma, thousands point). What the text itself settles is settled here:
# - both separators: the last one is the decimal mark ('1,234.5', '1.234,5');
# - the same separator twice or more: thousands ('1,000,000', '1.000.000');
# - a comma then one, two, or four and more digits: a decimal comma ('4,7uF', '0,47', '3,5795MHz'), when a unit
#   letter follows (a comma between fields still separates: '10uF,25V', 'C1,10uF', '0603,10k');
# - a zero before the comma: a decimal comma ('0,125');
# One separator and exactly three digits after a non-zero start ('1,000pF', '4.700nF', '32,768kHz') is one of the
# two notations and the text does not say which: _group finds it and each parser reads it both ways (_pick).
_MIXED_US = re.compile(r'(?<![\w.,])(\d{1,3}(?:,\d{3})+)(\.\d+)')
_MIXED_EU = re.compile(r'(?<![\w.,])(\d{1,3}(?:\.\d{3})+),(\d+)(?![\d.,])')
_MULTI = re.compile(r'(?<![\w.,])\d{1,3}([.,])\d{3}(?:\1\d{3})+(?![\d.,])')
_DEC_COMMA = re.compile(r'(?<![\w.,])(\d{1,3}),(\d{1,2}|\d{4,})(?=\s*[a-zA-ZΩ])')
_ZERO_COMMA = re.compile(r'(?<![\w.,])0,(\d+)(?![\d.,])')
_GROUP = re.compile(r'(?<![\w.,])([1-9]\d{0,2})([.,])(\d{3})(?![\d.,])')
_TOL = re.compile(r'[±+\-]*\d+(?:[.,]\d+)?\s*%')      # a tolerance ('1%', '±5 %', '0,1%') is not the value


def _norm(text: str | None) -> str:
    v = (text or '').translate(_MICRO).strip()
    v = _MIXED_US.sub(lambda m: m.group(1).replace(',', '') + m.group(2), v)
    v = _MIXED_EU.sub(lambda m: m.group(1).replace('.', '') + '.' + m.group(2), v)
    v = _MULTI.sub(lambda m: m.group(0).replace(m.group(1), ''), v)
    v = _ZERO_COMMA.sub(r'0.\1', v)
    return _DEC_COMMA.sub(r'\1.\2', v)


def _group(v: str):
    """(decimal reading, thousands reading, the group's text, its separator) of a normalised text holding a
    digit group that could be either ('1,000pF' -> '1.000pF', '1000pF'), else None."""
    m = _GROUP.search(v)
    if not m:
        return None
    return (_GROUP.sub(r'\1.\3', v), _GROUP.sub(r'\1\3', v), m.group(0), m.group(2))


# Frequencies a crystal or oscillator value names (Hz): the watch crystal, UART, USB, audio, video and radio
# references, and the round MHz values. A reading that lands on one of them is the one meant.
_STD_HZ = (32.768e3, 1.8432e6, 2.048e6, 2.4576e6, 3.2768e6, 3.579545e6, 3.6864e6, 4.096e6, 4.194304e6, 4.433619e6,
           4.9152e6, 6.144e6, 7.3728e6, 8.192e6, 9.8304e6, 11.0592e6, 11.2896e6, 12.288e6, 13.56e6, 14.31818e6,
           14.7456e6, 16.384e6, 16.9344e6, 18.432e6, 19.2e6, 19.6608e6, 22.1184e6, 22.5792e6, 24.576e6, 27.12e6,
           33.333e6, 38.4e6, 49.152e6) + tuple(k * 1e6 for k in (1, 2, 4, 6, 8, 10, 12, 16, 20, 24, 25, 26, 27, 30, 32,
                                                                 40, 48, 50, 100, 125))
_F_PLAUSIBLE = (1e3, 300e6)       # Hz: what a crystal or oscillator part is made for


_E24 = frozenset((10, 11, 12, 13, 15, 16, 18, 20, 22, 24, 27, 30, 33, 36, 39, 43, 47, 51, 56, 62, 68, 75, 82, 91))
_E96 = frozenset(round(100 * 10 ** (k / 96)) for k in range(96))
_BARE = re.compile(r'\s*(\d+(?:\.\d+)?|\.\d+)\s*')


def _preferred(x: float, series) -> bool:
    """Whether x is a preferred number of the series (E24: two digits, E96: three)."""
    if x <= 0:
        return False
    e = math.floor(math.log10(x) + 1e-12)
    m = x / 10 ** e
    k = m * (10 if series is _E24 else 100)
    return abs(k - round(k)) < 1e-6 and round(k) in series


def _code(s: str, digits: int):
    """The value a marking code names ('104' -> 10 x 10^4, '4992' -> 499 x 10^2): `digits` significant digits
    from a preferred series and a multiplier digit 0-6; None when s is not such a code."""
    if len(s) != digits + 1 or not s.isdigit() or s[0] == '0' or int(s[-1]) > 6:
        return None
    if int(s[:-1]) not in (_E24 if digits == 2 else _E96):
        return None
    return int(s[:-1]) * 10 ** int(s[-1])


# A digit string that is no value of its kind of part is a part number: Wurth's order numbers are digits only ('742792625', a
# bead, read as 743 H), as are the distributors'. A value is a preferred number, so its digits hold at most three significant
# ones, and none starts with a zero ('0472720001'); of 38,386 bare numbers on the resistors, capacitors, inductors and beads
# of the board corpus every one with more is a part number or a body size ('1206', '7343'). A crystal's frequency has any
# digits: its range tells (_F_PLAUSIBLE). A round number ('74404300000') is told by the most that a part written so has:
# ohm of a thick-film chip, F of a capacitor in pF, H of a choke for a board. The counts: docs/research/physics/component-priors.md
_BARE_MAX = {'resistance': 1e9, 'capacitance': 1e-3 / 1e-12, 'inductance': 1.0 / 1e-6, 'frequency': _F_PLAUSIBLE[1]}
_DIGIT_GROUPS = re.compile(r'\d+(?:([ .\-])\d+)(?:\1\d+)+')          # '744 777 004', '744-777-004', '744.777.004'
NUMBER_MIN = 8                 # digits of a part number that stands in groups or beside other words (Wurth: 8 to 14)


def _no_value(s: str, kind: str) -> bool:
    """Whether the whole number `s` (digits only), without a unit, is a value that no part of the kind has."""
    if len(s) >= 4 and s[0] == '0' and s.strip('0'):
        return True
    if kind != 'frequency' and len(s.strip('0')) > 3 and not (kind == 'resistance' and _code(s, 3) is not None):
        return True
    return float(s) > _BARE_MAX[kind]


def order_number(text: str | None, kind: str) -> str | None:
    """The part number (or the body size: '1206', '7343') that a value field holds in place of a value, digits only, for the quantity
    `kind` (resistance, capacitance, inductance, frequency), else None: '742792625', '744 777 004', '744-777-004', '282837-4', with a
    maker or a package beside it ('Wurth 744777004', 'WE-744232090', '744777004 1210'). A field that states a value has none
    ('22uH 74437368220')."""
    if kind not in _BARE_MAX:
        return None
    v = _norm(text)
    m = _DIGIT_GROUPS.fullmatch(v)
    if m:
        s = v.replace(m.group(1), '')
        return s if len(s) >= NUMBER_MIN and len(s.strip('0')) > 3 else None
    m = re.fullmatch(r'(\d+)(?:-(\d+))?', v)
    if m:
        return ''.join(m.groups('')) if _no_value(m.group(1), kind) else None
    if QUANTITIES[kind][0](v) is not None:
        return None
    for w in re.split(r'[\s/,;|()\[\]_:]+', _group_spaces(v)):
        w = re.sub(r'^[A-Za-z]+-(?=\d+$)', '', w)
        if w.isdigit() and len(w) >= NUMBER_MIN and _no_value(w, kind):
            return w
    return None


def field_value(fields: dict, kind: str) -> tuple[float, str] | None:
    """(value, where) that the other fields of a part state with its unit ('Val': '470n/3.4A', 'Critical Parameter': '1.5 uH', a column named
    'L (uH)': '1.5'), for a part whose value field holds its number; None when none does or two differ."""
    out = {}
    for k, t in (fields or {}).items():
        unit = re.fullmatch(r'\s*[LC]\s*[(\[]\s*([pnum]?[HF])\s*[)\]]\s*', str(k).translate(_MICRO))
        t = f"{t}{unit.group(1)}" if unit and _BARE.fullmatch(str(t)) else str(t)
        x = QUANTITIES[kind][0](_norm(t)) if re.search(r'[A-Za-zµμ]', t) and len(t) < 40 else None
        if x:
            out.setdefault(float(f'{x:.3g}'), f"field '{k}' ('{t}')")
    return next(iter(out.items())) if len(out) == 1 else None


def _group_spaces(v: str) -> str:
    """The text with the digit groups of one number joined ('Wurth 744 777 004' -> 'Wurth 744777004')."""
    return re.sub(r'(?<![\w.\-])\d{3}([ .\-])\d{3}(?:\1\d{2,5})+(?![\w.\-])', lambda m: m.group(0).replace(m.group(1), ''), v)


def _bare(kind, v):
    """A value that is only a number ('100' on a capacitor, '12' on a crystal), read by the convention of its
    kind of part: (value, why, other reading, why, sure) or None when this is not a bare number or the kind has
    no convention for it. sure: the number itself settles it, nothing to report.
    - capacitor: a three-digit code when the plain number is no preferred value ('104' is 100 nF, 104 pF is not
      made); else a whole number is pF and a decimal uF ('100' 100 pF, '4.7' 4.7 uF; '0.1' is haslam's old
      rule, kept unreported);
    - inductor: a code as above in uH ('101' 100 uH), else uH;
    - resistor: a code when the plain number is no E96 value ('103' 10 k, '4992' 49.9 k), else ohms (sure);
    - crystal: the one of Hz, kHz and MHz that is a standard frequency ('12' 12 MHz, '32.768' 32.768 kHz,
      '32768' 32768 Hz; sure), else Hz from 1000 up and MHz below."""
    m = _BARE.fullmatch(_TOL.sub(' ', v))
    if not m:
        return None
    s = m.group(1)
    x = float(s)
    if x <= 0:
        return None
    whole = s.isdigit()
    if kind in ('capacitance', 'inductance'):
        cap = kind == 'capacitance'
        u, small, name = (1e-12, 'pF', 'uF') if cap else (1e-6, 'uH', 'nH')
        c = _code(s, 2) if whole else None
        if c is not None and not _preferred(x, _E24):
            return c * u, f"a three-digit code, {s[:2]} x 10^{s[2]} {small}", x * u, f"{s} {small}", False
        if not cap:
            return x * 1e-6, "a bare number on an inductor is uH", x * 1e-9, "nH", False
        if whole:
            return x * 1e-12, "a whole number on a capacitor is pF", x * 1e-6, "uF", False
        if x < 1:
            return None                  # '0.1': uF, the parser's own long-standing rule
        return x * 1e-6, "a decimal on a capacitor is uF", x * 1e-12, "pF", False
    if kind == 'resistance':
        c = (_code(s, 2) or _code(s, 3)) if whole else None
        if c is not None and not _preferred(x, _E96) and not _preferred(x, _E24):
            return float(c), f"a marking code, {s[:-1]} x 10^{s[-1]} ohm", x, f"{s} ohm", False
        return None                      # ohms: the parser's own rule
    if kind == 'frequency':
        cands = [(x * k, n) for k, n in ((1.0, 'Hz'), (1e3, 'kHz'), (1e6, 'MHz'))]
        std = [(f, n) for f, n in cands if any(abs(f - q) <= 2e-4 * q for q in _STD_HZ)]
        if len(std) == 1:
            return std[0][0], f"{s} {std[0][1]} is a standard frequency", None, None, True
        if x >= 1000:
            return x, "a bare number of 1000 or more on a crystal is Hz", x * 1e3, "kHz", False
        return x * 1e6, "a bare number below 1000 on a crystal is MHz", x * 1e3, "kHz", False
    return None


def _read(kind, core, v):
    """(value, ambiguity or None) of a normalised text without an undecided digit group."""
    b = _bare(kind, v)
    if b is None:
        return core(v), None
    val, why, other, other_why, sure = b
    if sure:
        return val, None
    return val, {'text': v.strip(), 'taken': val, 'why': why, 'other': other, 'other_why': other_why, 'what': 'unit'}


def _pick(kind, core, text):
    """(value, ambiguity) of one quantity. The ambiguity is None when the text says the value, or the part makes
    it obvious; else it is how the parser guessed: {'text', 'taken', 'why', 'other', 'other_why', 'what'}, with
    what = 'unit' for a bare number (_bare) and 'notation' for a digit group the text does not settle (_group):
    - a frequency: the reading that is a standard crystal frequency, else the only one a crystal can have
      ('32,768kHz' is 32.768 kHz, '32,768Hz' is 32768 Hz, '4.096MHz' is 4.096 MHz); not reported;
    - a point: read as a decimal point, which is how KiCad's own values and most value fields write it;
    - a comma: read as a thousands comma: a writer of decimal commas rarely gives three decimals ('4,7nF', not
      '4,700nF'), a writer of thousands commas always groups by three.
    The last two are guesses, 1000 times from the other reading, reported so the author can confirm."""
    v = _norm(text)
    if order_number(text, kind):
        return None, None
    g = _group(v)
    if g is None:
        return _read(kind, core, v)
    d, t = _read(kind, core, g[0])[0], _read(kind, core, g[1])[0]
    if d == t:                        # the group is not this quantity's number
        return d, None
    if kind == 'frequency' and d and t:
        sd, st = (any(abs(x - s) <= 2e-4 * s for s in _STD_HZ) for x in (d, t))
        pd, pt = (_F_PLAUSIBLE[0] <= x <= _F_PLAUSIBLE[1] for x in (d, t))
        if sd != st:
            return (d if sd else t), None
        if not sd and pd != pt:
            return (d if pd else t), None
    point = g[3] == '.'
    return (d if point else t), {'text': g[2], 'taken': d if point else t, 'other': t if point else d,
                                 'why': "the separator is a decimal point" if point else "the separator groups thousands",
                                 'other_why': "it groups thousands" if point else "it is a decimal comma",
                                 'what': 'notation'}


# ------------------------------------------------------------------ component values
def capacitance(text: str | None) -> float | None:
    """Farads from a capacitor value ('100nF', '0.1uF/16V', '.1uF', '4u7', '22p', '1µF', '0.1', '4,7uF')."""
    return _pick('capacitance', _capacitance, text)[0]


def _capacitance(v: str) -> float | None:
    v = _SEP.sub(' ', v)
    if not v:
        return None
    mult = {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'U': 1e-6, 'N': 1e-9, 'P': 1e-12}
    m = re.search(r'(?<![\w.])(\d+)([pnuPNU])(\d+)(?:F)?(?![\w.])', v)       # 4u7, 2n2, 4p7, 0U1 (100 nF)
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * mult[m.group(2)]
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*([pnuPNU])(?:F|f)?(?![a-zA-Z\d])', v)
    if m:
        return float(m.group(1)) * mult[m.group(2)]
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*[mM][fF](?![a-zA-Z])', v)          # 1mF
    if m:
        return float(m.group(1)) * 1e-3
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*F(?![a-zA-Z])', v)                 # 1F, 0.47F supercaps
    if m:
        return float(m.group(1))
    m = re.fullmatch(r'\s*(0?\.\d+)\s*', v)                                         # bare 0.1 -> uF
    if m:
        return float(m.group(1)) * 1e-6
    return None


_NOT_FITTED = re.compile(r'^\s*NA\s*[(/]|(?<![A-Za-z0-9])(?:DN[PFIM]|N[MFCP]|NO[ _-]?(?:POP|FIT|LOAD|STUFF|MOUNT)|'
                         r'(?:DO )?NOT[ _-](?:FIT|PLACE|POPULATE|MOUNT|INSTALL|STUFF)\w*)(?![A-Za-z0-9])', re.I)


def not_fitted(text: str | None) -> bool:
    """True when a resistor's value field says that it is left off the board: '0R DNP', '10k/DNP', '0R NM', 'NC', 'NA(0R/R0402)' (one maker's
    word on 84 corpus boards, on connectors and ICs as well: not assembled). Resistors only: on a
    capacitor NF is a unit ('100 NF'), and a jumper's NC says how it is closed. KiCad's own attribute is Part.dnp
    (haslam.circuit.netlist)."""
    return bool(_NOT_FITTED.search(text or ''))


def resistance(text: str | None) -> float | None:
    """Ohms from a resistor value ('10k', '4K7', '0R05', 'R010', '50m', '2.2 kOhm', '0', '1M', '1,5k',
    '1% 4.7k', '330E': e_ohms).

    Package codes are removed first so '10k/0402' does not read as 0.0402 ohm."""
    if zero_ohm(text) or zero_inductance(text):
        return 0.0
    return _pick('resistance', _resistance, text)[0]


_E_OHM = re.compile(r'(\d+(?:\.\d+)?)E(\d{1,2})?')
# what may stand beside a value written with E: a rating ('800mA', '0.1W', '50V', '100ppm'), a number ('1/4W' split) or a word
_E_PKG = re.compile(r'_?(?<![\d.])(?:' + '|'.join(_PKG_IMPERIAL) + r')(?![\d.])_?')
_E_BESIDE = re.compile(r'\d+(?:\.\d+)?(?:[mkun]?[WVA]|VDC|ppm)?|[^\W\d_]+', re.I)


def e_ohms(text: str | None) -> tuple[float | None, tuple | None]:
    """(ohms, None) of a value field that writes ohm as E ('10E', '330E', '49.9E', '4E7' = 4.7 ohm, '150E/800mA'); (None, its
    two readings) when the text does not say which is meant; (None, None) when it is not in this notation.

    E is also an exponent and a letter of part numbers, so the number stands alone in the field, beside ratings and words only
    ('3313J-1-103E' and 'SW_MEC_5E' are part names, '10E-6' an exponent). Two readings remain:
    - digits after the E: a decimal ('4E7') or an exponent ('1E3' is 1.3 ohm or 1000). An exponent's number is a preferred
      one; where it is not (4 is in no series, 4.7 is), the decimal is meant;
    - three digits and more: ohms ('470E'), or a marking code when they are no preferred value ('103E': 103 ohm or 10 k)."""
    v = _E_PKG.sub(' ', _TOL.sub(' ', _norm(text)))
    toks = re.sub(r'[/,;|()\[\]]+', ' ', v).split()                       # not '_': 'SW_MEC_5E' is one name
    es = [m for m in map(_E_OHM.fullmatch, toks) if m]
    if len(es) != 1 or not all(_E_BESIDE.fullmatch(t) or _E_OHM.fullmatch(t) for t in toks):
        return None, None
    num, dec = es[0].groups()
    x = float(num)

    def made(y):
        return _preferred(y, _E24) or _preferred(y, _E96)
    if dec is None:
        if num.isdigit() and len(num) >= 3 and num[-1] != '0' and not made(x):
            return None, (x, float(int(num[:-1]) * 10 ** int(num[-1])))
        return x, None
    if '.' in num:
        return None, None                                                   # '4.7E3': an exponent
    y = float(f"{num}.{dec}")
    if made(x):
        return None, (y, x * 10 ** int(dec))
    return (y if made(y) or y == 0 else None), None


def _resistance(v: str) -> float | None:
    e = e_ohms(v)[0]
    if e is not None:
        return e
    v = v.replace('Ω', 'R').replace('Ohm', 'R').replace('ohm', 'R').replace('OHM', 'R')
    v = _PKG_RE.sub(' ', _SEP.sub(' ', _TOL.sub(' ', v)))
    if not v.strip():
        return None
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*m(?:R)?(?![\w])', v)                # 50m, 50mR
    if m:
        return float(m.group(1)) * 1e-3
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*[uµμ](?:R)?(?![\w])', v)            # 300µ (a shunt)
    if m:
        return float(m.group(1)) * 1e-6
    m = re.search(r'(?<![\w.])(\d+)R(\d+)(?![\w.])', v)                              # 0R05, 2R2
    if m:
        return float(f"{m.group(1)}.{m.group(2)}")
    m = re.search(r'(?<![\w.])R(\d+)(?![\w.])', v)                                   # R050
    if m:
        return float(f"0.{m.group(1)}")
    m = re.search(r'(?<![\w.])(\d+)([kKM])(\d+)(?![\w.])', v)                        # 4K7, 1M5
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * {'k': 1e3, 'K': 1e3, 'M': 1e6}[m.group(2)]
    for m in re.finditer(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*([kKM])?\s*R?(?![\w.])', v):
        if m.group(0).isdigit() and _no_value(m.group(0), 'resistance'):
            continue                                                                  # a part number beside other words
        return float(m.group(1)) * {None: 1.0, 'k': 1e3, 'K': 1e3, 'M': 1e6}[m.group(2)]
    return None


_LINK_WORDS = re.compile(r'(?<![A-Za-z0-9])(?:THT|SMD|SMT|link|jumper|bridge|[RL](?=[\s_/,;|()\[\]-]))(?![A-Za-z0-9])', re.I)
_ZERO = re.compile(r'0+(?:[.,]0+)?\s*(?:[RE]0*|ohms?|Ω)?', re.I)          # E for ohm: '0E' beside '10E', '330E'
_ZERO_L = re.compile(r'0+(?:[.,]0+)?\s*(?:[munpµμ]?H|[unµμ])', re.I)


def _whole(text):
    """The value field without its tolerance, package code and the words that name a link."""
    v = _LINK_WORDS.sub(' ', _TOL.sub(' ', (text or '').strip()))
    v = re.sub(r'(?<![\w.])R?(?:' + '|'.join(_PKG_IMPERIAL) + r')(?![\w.])', ' ', _SEP.sub(' ', v))
    return v.strip(' -')


def zero_ohm(text: str | None) -> bool:
    """True when the value field states 0 ohm and nothing else: '0', '0R', '0E', '0 ohm', '0.0', 'THT-0ohm',
    '0402/0R/5%', 'R_0402_0', '0R link'.

    The whole field is read, not a zero in it: 'IHLP1212_470n_0', 'PCV-0-223-10L' and '0R05' are no links."""
    return bool(_ZERO.fullmatch(_whole(text)))


def zero_inductance(text: str | None) -> bool:
    """True when the value field states an inductance of zero ('0u', '0nH', '0H'): no part has one, the field is unfilled."""
    return bool(_ZERO_L.fullmatch(_whole(text)))


def inductance(text: str | None) -> float | None:
    """Henries from an inductor value ('10uH', '4.7 uH', '2u2', '33n', 'IND_2.2UH_20%'); a zero ('0u') is no value."""
    return _pick('inductance', _inductance, text)[0] or None


def _inductance(v: str) -> float | None:
    v = _SEP.sub(' ', v)
    if not v:
        return None
    mult = {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'm': 1e-3}
    m = re.search(r'(?<![\w.])(\d+)([nu])(\d+)(?:H)?(?![\w.])', v)                  # 2u2, 2u2H
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * mult[m.group(2)]
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*([pnumPNUM])H(?![a-zA-Z])', v)       # 10uH, 2.2UH, 1mH
    if m:
        return float(m.group(1)) * mult[m.group(2).lower()]
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*([nu])(?![a-zA-Z])', v)              # 10u, 33n
    if m:
        return float(m.group(1)) * mult[m.group(2)]
    return None


def frequency(text: str | None) -> float | None:
    """Hertz from a crystal or oscillator value ('8MHz', '32.768kHz', '32768Hz', '32k768', '12M', '32,768kHz')."""
    return _pick('frequency', _frequency, text)[0]


def _frequency(v: str) -> float | None:
    v = _SEP.sub(' ', v)
    m = re.search(r'(\d+(?:\.\d+)?|\.\d+)\s*([kKmMgG])?[hH][zZ]', v)
    if m:
        return float(m.group(1)) * {None: 1.0, 'k': 1e3, 'K': 1e3, 'm': 1e6, 'M': 1e6, 'g': 1e9, 'G': 1e9}[m.group(2)]
    m = re.search(r'(?<![\w.])(\d+)k(\d+)(?![\w.])', v)                             # 32k768
    if m:
        return float(f"{m.group(1)}.{m.group(2)}") * 1e3
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*M(?![\w.])', v)                      # 12M
    if m:
        return float(m.group(1)) * 1e6
    return None


def rated_voltage(text: str | None) -> float | None:
    """A voltage rating from a value or field ('10uF 25V', '100n/50V', '6.3V', '16 V', '6,3V')."""
    return _pick('rated_voltage', _rated_voltage, text)[0]


def _rated_voltage(v: str) -> float | None:
    v = _SEP.sub(' ', v)
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*[vV](?![a-zA-Z0-9])', v)
    if m:
        return float(m.group(1))
    m = re.search(r'(?<![\w.])(\d+)[vV](\d+)(?![\w.])', v)                            # 6V3
    if m:
        return float(f"{m.group(1)}.{m.group(2)}")
    return None


_LINK = re.compile(r'\S+://\S*|\bwww\.\S*|\S+\.(?:pdf|html?|aspx?|php)\b\S*', re.I)
_AMPS = re.compile(r'(?<![A-Za-z0-9.])(0?\.\d+|[1-9]\d{0,2}(?:\.\d+)?)\s*(m?)A(?![A-Za-z0-9])')


def currents(*texts) -> list[float]:
    """The currents (A) a part's texts state, in their order. Links and file names are not read (a data sheet's URL ends in
    '-2a.pdf', a distributor's in '/4A'), and neither is a digit run that a part number or body size holds (0603A, 7028A)."""
    return [round(float(n) * (1e-3 if m else 1.0), 6) for t in texts for n, m in _AMPS.findall(_LINK.sub(' ', str(t or '')))]


def current_rating(*texts) -> float | None:
    """The current rating (A) a part's value and fields state ('10uH/2.2A', '500mA', '.5 A'): the lowest of those written,
    as an inductor's is the lower of its saturation and its heating current. Only 0.05 to 100 A: outside it the text is no
    power part's rating."""
    return min((x for x in currents(*texts) if 0.05 <= x <= 100), default=None)


QUANTITIES = {'capacitance': (_capacitance, 'F'), 'resistance': (_resistance, 'Ω'), 'inductance': (_inductance, 'H'),
          'frequency': (_frequency, 'Hz'), 'rated_voltage': (_rated_voltage, 'V')}


def quantity(kind: str, text: str | None) -> float | None:
    """What the parser of a quantity (a key of QUANTITIES) reads in a text."""
    return _pick(kind, QUANTITIES[kind][0], text)[0]


def ambiguity(text: str | None, kind: str) -> dict | None:
    """How a value was guessed where its text does not say, for the quantity `kind` (capacitance, resistance,
    inductance, frequency, rated_voltage), else None: {'text', 'taken', 'why', 'other', 'other_why', 'what',
    'unit'}. what 'notation': '4,700pF' is 4.7 nF with a thousands comma (taken) and 4.7 pF with a decimal
    comma (other). what 'unit': '100' on a capacitor is 100 pF (taken) or 100 uF (other)."""
    core, unit = QUANTITIES[kind]
    a = _pick(kind, core, text)[1]
    return dict(a, unit=unit) if a else None


# What boards fit where a value is not known: (5 %, median, 95 %) of the values written with a unit on 14,597 corpus boards, one value
# counted once per board, by the part's body (tools/research/parts/value_fields.py; tables in docs/research/physics/component-priors.md).
# Resistors and beads (ohm at 100 MHz) show no useful trend with the body.
CLASS_VALUES = {
    'capacitance': {'polar': (1e-6, 47e-6, 1e-3), '0201': (1e-12, 10e-9, 2.2e-6), '0402': (8e-12, 100e-9, 10e-6), '0603': (15e-12, 100e-9, 10e-6),
                    '0805': (22e-12, 1e-6, 22e-6), '1206': (100e-12, 4.7e-6, 100e-6), '1210': (100e-9, 22e-6, 100e-6),
                    'tht': (22e-12, 100e-9, 47e-6), '': (26e-12, 4.7e-6, 330e-6)},
    'inductance': {'0201': (1.3e-9, 4.7e-9, 47e-9), '0402': (2e-9, 10e-9, 180e-9), '0603': (2.7e-9, 72e-9, 10e-6), '0805': (9.9e-9, 2.2e-6, 34e-6),
                   '': (0.47e-6, 4.7e-6, 100e-6)},
    'resistance': {'': (27.0, 8.2e3, 560e3)}, 'impedance': {'': (16.0, 220.0, 600.0)}, 'frequency': {'': (32.768e3, 12e6, 32e6)}}


def class_value(quantity: str, lib_id: str | None) -> tuple[float, float, float]:
    """(low, median, high) of a quantity of a part of unknown value, by its body (CLASS_VALUES)."""
    from haslam.circuit import capacitors
    rows, p = CLASS_VALUES[quantity], package(lib_id)
    return rows.get('polar' if quantity == 'capacitance' and capacitors.of('', lib_id).polarized else 'tht' if p.through_hole else p.size or '') or rows['']


# ------------------------------------------------------------------ net names
_ESC_RE = re.compile(r'\{(slash|SLASH|plus|minus|dblquote|quote|lt|gt|colon|space|backslash|tab|return)\}')
_ESC_MAP = {'slash': '/', 'plus': '+', 'minus': '-', 'dblquote': '"', 'quote': "'", 'lt': '<', 'gt': '>',
            'colon': ':', 'space': ' ', 'backslash': '\\', 'tab': ' ', 'return': ' '}


def split_sheet(name: str | None) -> str:
    """The net's own name without its hierarchical sheet path ('/Power/+3V3' -> '+3V3')."""
    if not name:
        return ''
    n = name
    if n.startswith('/') or ('/' in n and not n.startswith(('Net-(', 'unconnected-('))):
        n = n.rsplit('/', 1)[-1]
    return n


@dataclass(frozen=True)
class NetName:
    raw: str
    short: str           # without the sheet path, escapes resolved, upper case
    active_low: bool     # an overbar (~{...}), a leading n/N_ or a trailing _N/_B
    auto: bool           # KiCad's generated "Net-(R1-Pad2)" name: carries no designer intent
    unconnected: bool    # KiCad's "unconnected-(...)" single-pad net


def clean_net(name: str | None) -> NetName:
    raw = name or ''
    auto = raw.startswith('Net-(') or '/Net-(' in raw
    unc = raw.startswith('unconnected-(') or '/unconnected-(' in raw
    s = split_sheet(raw)
    low = '~{' in s
    s = re.sub(r'~\{([^}]*)\}', r'\1', s)
    s = re.sub(r'_\{([^}]*)\}', r'_\1', s)
    s = _ESC_RE.sub(lambda m: _ESC_MAP[m.group(1).lower()], s)
    s = s.replace('{', '').replace('}', '').strip()
    up = re.sub(r'\s+', '_', s.upper())          # '+24V Bus' reads like '+24V_BUS'
    if not low and (re.match(r'^N(?=[A-Z]{3})|^N_', up) and re.search(r'RST|RESET|CS|EN|INT|IRQ|OE|WE|RD|WR|FAULT|PG|SHDN|BOOT', up)):
        low = True
    if not low and re.search(r'_(N|B|L)$', up) and re.search(r'RST|RESET|CS|EN|INT|IRQ|OE|WE|FAULT|SHDN', up):
        low = True
    return NetName(raw=raw, short=up, active_low=low, auto=auto, unconnected=unc)


def net_voltage(name: str | None) -> tuple[float, str] | None:
    """Nominal volts from a rail name and the text that said so, or None.

    '+3V3' 3.3; '3.3V' 3.3; '1V8' 1.8; 'VCC_12V' 12; '12V0' 12.0; 'P3V3' 3.3; '-12V' -12;
    '+5VA' 5; a bare signed number '+12', '-5', '+3.3' (Altium and Eagle imports name rails so);
    'Net3V3_1' 3.3 (an imported net named after a 3V3 port). Names without a digit-V pattern ('VCC',
    'VBUS') return None.

    A rail is negative only by an explicit sign: a leading '-' ('-12V'); a '-' right before its digits after a
    letter ('A-2V5', 'VCC-5V'; not a range '18-50V' nor a KiCad pin-named net 'Net-(U1-3V3)'); NEG or MINUS in the
    name ('NEG5V', '5V_NEG', 'MINUS12V'); or N before the digits, the negative half of a P/N pair ('N12V0A' beside
    'P12V0A', 'N5V'). A bare M is no sign: 'M3V3' reads +3.3 V (an M prefix for minus made such a rail -3.3 V,
    and M is as often a module or a net letter)."""
    n = clean_net(name).short
    if not n:
        return None
    word_neg = re.search(r'NEG|MINUS', n) is not None or re.match(r'^N\d', n) is not None
    auto = n.upper().startswith('NET-(')

    def is_neg(start):
        return n.startswith('-') or word_neg or \
            (not auto and start > 1 and n[start - 1] == '-' and n[start - 2].isalpha())

    def prefix_ok(i):
        # the digits must start the name or follow a separator, a sign, P/N, or a supply word
        if i == 0 or not n[i - 1].isalnum():
            return True
        pre = n[:i]
        return re.search(r'(^[PNM]|^NET|NEG|MINUS|VCC|VDD|VIN|VOUT|VBAT|VSYS|VBUS|VCCIO|VDDIO|PWR|AVDD|DVDD|VREG|V)$', pre) is not None
    m = re.match(r'^([+-])(\d{1,3}(?:\.\d{1,2})?)(?:_[A-Z0-9_]*)?$', n)                    # +12, -5, +3.3, +12_ISO
    if m and 1.2 <= float(m.group(2)) <= 1000:          # '+1', '-2' are more often pin or pair names than rails
        v = float(m.group(2))
        return (-v if m.group(1) == '-' else v), m.group(1) + m.group(2)
    m = re.search(r'(?<![0-9.])(\d{1,3})P(\d{1,3})V(?![0-9A-Z])', n)                  # 12P0V, 3P3V
    if m and prefix_ok(m.start()):
        v = float(f"{m.group(1)}.{m.group(2)}")
        return (-v if is_neg(m.start()) else v), m.group(0)
    for m in re.finditer(r'(?<![0-9.])(\d{1,3})V(\d{1,3})(?![0-9])', n):              # 3V3, 12V0, P3V3, VDD3V3
        if prefix_ok(m.start()):
            v = float(f"{m.group(1)}.{m.group(2)}")
            break
    else:
        for m in re.finditer(r'(?<![0-9.])(\d{1,3}(?:\.\d{1,3})?)\s*V(?![0-9])', n):     # 3.3V, 5V, VCC_12V
            if prefix_ok(m.start()):
                v = float(m.group(1))
                break
        else:
            return None
    if v <= 0 or v > 1000:
        return None
    return (-v if is_neg(m.start()) else v), m.group(0)


# ------------------------------------------------------------------ packages
@dataclass(frozen=True)
class Package:
    size: str | None          # imperial chip code ('0402') or None
    area_mm2: float | None    # body area for chip sizes
    through_hole: bool
    text: str                 # the footprint name it came from


def package(lib_id: str | None) -> Package:
    """Chip size and body class from a footprint lib id ('Capacitor_SMD:C_0402_1005Metric')."""
    lib = lib_id or ''
    name = lib.split(':', 1)[-1]
    size = None
    m = _PKG_RE.search(name)
    if m:
        size = m.group(1)
    else:
        m = _IPC_RE.search(name) or _METRIC_RE.search(name)
        if m and m.group(1) in _METRIC_TO_IMPERIAL:
            size = _METRIC_TO_IMPERIAL[m.group(1)]
    th = re.search(r'_THT|THT_|^(?:[^:]*:)?(?:[^:]*[^A-Z:])?TH(?![A-Z])[^:]*$|^(?:[^:]*:)?E\d+(?:,\d)?-\d|Radial|Axial|DIP-|TO-92|TO-220|_P\d+\.\d+mm_(Vertical|Horizontal)|Disc_', lib, re.I) is not None
    return Package(size=size, area_mm2=_CHIP_AREA.get(size or ''), through_hole=th, text=name)


# the fields of a board that hold a part number, or a distributor's
NUMBER_FIELDS = ('MPN', 'Manufacturer Part Number', 'Manufacturer_Part_Number', 'Part Number', 'PartNumber', 'MFR_PN', 'MFN', 'Mfr. No.', 'LCSC Part Number')


def footprint_text(lib_id, fields) -> str:
    """A footprint's identifier as a text to look a part up by: where the facts state the part (haslam.intent.facts.restated), without the other
    part that its name spells. What it says of the body is read from the identifier itself."""
    if not (fields and fields.get('facts.parts.mpn')):
        return lib_id
    from haslam.parts import identity
    return identity.footprint(fields['facts.parts.mpn'], lib_id)


def part_text(value, lib_id, fields) -> str:
    """Value, footprint, description and part-number fields joined: the text keyword rules read."""
    keys = ('Description', *NUMBER_FIELDS[:-1], 'Comment', 'Val')
    stated = fields and fields.get('facts.parts.mpn')
    extra = ' '.join(str(fields[k]) for k in keys if fields and fields.get(k) and not (k == 'MPN' and stated and f' {stated} ' in f' {value} '))
    return f"{value} {footprint_text(lib_id, fields)} {extra}"


def si(value: float | None, unit: str) -> str:
    """Engineering notation for logs and evidence ('1e-07','F' -> '100 nF')."""
    if value is None:
        return '?'
    a = abs(value)
    for f, p in ((1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1.0, ''), (1e-3, 'm'), (1e-6, 'u'), (1e-9, 'n'), (1e-12, 'p')):
        if a >= f * 0.9995:
            return f"{value / f:.4g} {p}{unit}"
    return f"{value:.3g} {unit}"
