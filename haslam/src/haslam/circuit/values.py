# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Parse the free-text facts a board file carries: component values, packages, net names.

Everything here is a pure function of one string. Parsers return None when the text does
not say; they never guess a unit (a bare "100" on a capacitor is unreadable, "0.1" is uF by
the common convention). Callers attach the matched text as evidence.

Numbers are read in both notations in use: a decimal point with a thousands comma ("4.7uF",
"1,000,000pF") and a decimal comma with a thousands point ("4,7uF", "1.000.000pF"). A group that
is a decimal in one and thousands in the other ("4,700pF") is settled by the part where it can be
("32,768kHz" is the watch crystal); otherwise the parser takes its best guess (a point is a decimal
point, a comma a thousands comma) and `ambiguity` reports the guess and the other reading (the brief
lists these; haslam.board_hazards raises value_notation_ambiguous).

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


def _pick(kind, core, text):
    """(value, ambiguity) of one quantity: core's reading of the text, and for a digit group the text does not
    settle (_group) how it was read: None when both notations give the same value or the context makes one
    obvious, else {'text', 'decimal', 'thousands', 'taken', 'why'}.
    - a frequency: the reading that is a standard crystal frequency, else the only one a crystal can have
      ('32,768kHz' is 32.768 kHz, '32,768Hz' is 32768 Hz, '4.096MHz' is 4.096 MHz);
    - a point: read as a decimal point, which is how KiCad's own values and most value fields write it;
    - a comma: read as a thousands comma: a writer of decimal commas rarely gives three decimals ('4,7nF', not
      '4,700nF'), a writer of thousands commas always groups by three.
    Both are guesses, 1000 times from the other reading, and are reported as such so the author can confirm."""
    v = _norm(text)
    g = _group(v)
    if g is None:
        return core(v), None
    d, t = core(g[0]), core(g[1])
    if d == t:                        # the group is not this quantity's number
        return d, None
    if kind == 'frequency' and d and t:
        sd, st = (any(abs(x - s) <= 2e-4 * s for s in _STD_HZ) for x in (d, t))
        pd, pt = (_F_PLAUSIBLE[0] <= x <= _F_PLAUSIBLE[1] for x in (d, t))
        if sd != st:
            return (d if sd else t), None
        if not sd and pd != pt:
            return (d if pd else t), None
    taken = d if g[3] == '.' else t
    why = "read as a decimal point" if g[3] == '.' else "read as a thousands comma"
    return taken, {'text': g[2], 'decimal': d, 'thousands': t, 'taken': taken, 'why': why}


# ------------------------------------------------------------------ component values
def capacitance(text: str | None) -> float | None:
    """Farads from a capacitor value ('100nF', '0.1uF/16V', '.1uF', '4u7', '22p', '1µF', '0.1', '4,7uF')."""
    return _pick('capacitance', _capacitance, text)[0]


def _capacitance(v: str) -> float | None:
    v = _SEP.sub(' ', v)
    if not v:
        return None
    mult = {'p': 1e-12, 'n': 1e-9, 'u': 1e-6, 'U': 1e-6, 'N': 1e-9, 'P': 1e-12}
    m = re.search(r'(?<![\w.])(\d+)([pnu])(\d+)(?:F)?(?![\w.])', v)            # 4u7, 2n2, 4p7
    if m:
        return float(f"{m.group(1)}.{m.group(3)}") * mult[m.group(2)]
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*([pnuPNU])(?:F|f)?(?![a-zA-Z])', v)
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


def resistance(text: str | None) -> float | None:
    """Ohms from a resistor value ('10k', '4K7', '0R05', 'R010', '50m', '2.2 kOhm', '0', '1M', '1,5k',
    '1% 4.7k').

    Package codes are removed first so '10k/0402' does not read as 0.0402 ohm."""
    return _pick('resistance', _resistance, text)[0]


def _resistance(v: str) -> float | None:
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
    m = re.search(r'(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*([kKM])?\s*R?(?![\w.])', v)
    if m:
        return float(m.group(1)) * {None: 1.0, 'k': 1e3, 'K': 1e3, 'M': 1e6}[m.group(2)]
    return None


def inductance(text: str | None) -> float | None:
    """Henries from an inductor value ('10uH', '4.7 uH', '2u2', '33n', 'IND_2.2UH_20%')."""
    return _pick('inductance', _inductance, text)[0]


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


_KINDS = {'capacitance': (_capacitance, 'F'), 'resistance': (_resistance, 'Ω'), 'inductance': (_inductance, 'H'),
          'frequency': (_frequency, 'Hz'), 'rated_voltage': (_rated_voltage, 'V')}


def ambiguity(text: str | None, kind: str) -> dict | None:
    """How a value's digit group was read when the text does not settle its notation, for the quantity `kind`
    (capacitance, resistance, inductance, frequency, rated_voltage): {'text': '4,700', 'decimal': 4.7e-12,
    'thousands': 4.7e-9, 'taken': 4.7e-9, 'why', 'unit'}, else None. '4,700pF' is 4.7 pF with a decimal comma
    and 4.7 nF with a thousands comma; 'taken' is the parser's guess (a point: decimal; a comma: thousands)."""
    core, unit = _KINDS[kind]
    a = _pick(kind, core, text)[1]
    return dict(a, unit=unit) if a else None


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
    polarized: bool           # electrolytic or tantalum body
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
    pol = re.search(r'CP_|_Elec|Elec_|Tantal|CPol|Radial.*CP|Electrolytic|SMD_Elec|PANASONIC_[A-Z]?\d|EEE-', lib, re.I) is not None
    th = re.search(r'_THT|THT_|Radial|Axial|DIP-|TO-92|TO-220|_P\d+\.\d+mm_(Vertical|Horizontal)|Disc_', lib, re.I) is not None
    return Package(size=size, area_mm2=_CHIP_AREA.get(size or ''), polarized=pol, through_hole=th, text=name)


def si(value: float | None, unit: str) -> str:
    """Engineering notation for logs and evidence ('1e-07','F' -> '100 nF')."""
    if value is None:
        return '?'
    a = abs(value)
    for f, p in ((1e9, 'G'), (1e6, 'M'), (1e3, 'k'), (1.0, ''), (1e-3, 'm'), (1e-6, 'u'), (1e-9, 'n'), (1e-12, 'p')):
        if a >= f * 0.9995:
            return f"{value / f:.4g} {p}{unit}"
    return f"{value:.3g} {unit}"
