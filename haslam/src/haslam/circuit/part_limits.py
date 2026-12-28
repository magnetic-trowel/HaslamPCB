# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What a converter IC can be connected to, from the parts library's records (haslam.parts): its input range, its
output range, the absolute maximum of its input and switch pins, the topologies its data sheet names, what it gives and
takes at full load, and whether it is isolated or fed from the mains. The last two also of regulators and load switches.

limits(text) answers for the records that a board's part text names (haslam.parts.identity.records_of): the full record of
the part number, else the span over the family the text starts, else the board record that names it best. Every range is
(lo, hi, source); a bound the records do not state is None. {} when the library has nothing on the part: the caller then
keeps its class prior and says so.

The brief reads them so that a bus of unknown voltage is never priced outside what the part on it can stand (a 5.5 V
regulator at the 12 V class prior), and so that a boost is told from a buck by what the part is."""
from __future__ import annotations

import math
import re
from functools import lru_cache
from os.path import commonprefix

from haslam.parts.library import topologies

# Converters the parts library has no record of, each row from the maker's own data sheet (the document in the last column):
# (part number, switching frequency Hz or None when a part on the board sets it, rated output current A, or None with the
# switch current limit A instead, input range V, document). Exact parts: a family's members differ in all of these
# (LM2674 is a 0.5 A part, LM2678 a 5 A one), so a part neither here nor in the library takes its class's prior, marked
# assumed (haslam.excite.loads.CLASS_A), never a relative's numbers. A record in the library comes first; the row then
# goes unread and can be deleted.
SWITCHER_TABLE = [
    (r'AP6335[67]', 450e3, 3.5, None, (3.8, 32), 'Diodes DS41949'),
    (r'TPS54202H', 500e3, 2.0, None, (4.5, 28), 'TI SLVSDG7'),
    (r'TPS54308', 350e3, 3.0, None, (4.5, 28), 'TI SLUSCV2'),
    (r'TPS54331', 570e3, 3.0, None, (3.5, 28), 'TI SLVS839'),
    (r'TPS56120[18]', 580e3, 1.0, None, (4.5, 17), 'TI SLVSC95'),
    (r'TPS562200', 650e3, 2.0, None, (4.5, 17), 'TI SLVSCB0'),
    (r'TPS563200', 650e3, 3.0, None, (4.5, 17), 'TI SLVSCB0'),
    (r'TPS565201', 500e3, 5.0, None, (4.5, 17), 'TI SLVSE71'),
    (r'TPS56637', 500e3, 6.0, None, (4.5, 28), 'TI SLVSEG1'),
    (r'TPS6200\d', None, 0.6, None, (2.0, 5.5), 'TI SLVS294'),
    (r'TPS6208[0-2]', 2e6, 1.2, None, (2.3, 6), 'TI SLVSAE8'),
    (r'TPS6208[5-7]', 2.4e6, 3.0, None, (2.5, 6), 'TI SLVSB70'),
    (r'TPS62088', 4e6, 3.0, None, (2.4, 5.5), 'TI SLVSD94'),
    (r'TPS6213[0-3]', 2.5e6, 3.0, None, (3, 17), 'TI SLVSAG7'),
    (r'TPS6216[0-3]', 2.25e6, 1.0, None, (3, 17), 'TI SLVSAM2'),
    (r'TPS62410', 2.25e6, 0.8, None, (2.5, 6), 'TI SLVS737'),
    (r'TPS62745', None, 0.3, None, (3.3, 10), 'TI SLVSC68'),
    (r'TLV62080', None, 1.2, None, (2.5, 6), 'TI SLVSAK9'),
    (r'TLV62084', None, 2.0, None, (2.7, 6), 'TI SLVSAK9'),
    (r'TLV62090', 1.4e6, 3.0, None, (2.5, 5.5), 'TI SLVSBB9'),
    (r'TLV62130', 2.5e6, 3.0, None, (3, 17), 'TI SLVSB74'),
    (r'TLV62150', 2.5e6, 1.0, None, (4, 17), 'TI SLVSB71'),
    (r'TLV62569', 1.5e6, 2.0, None, (2.5, 5.5), 'TI SLVSDG1'),
    (r'TLV62585', 1.5e6, 3.0, None, (2.5, 5.5), 'TI SLVSDE5'),
    (r'TLV62595', 2.2e6, 4.0, None, (2.5, 5.5), 'TI SLUSDR2'),
    (r'TPS61322(?!\d)', None, None, 0.5, (0.9, 5.5), 'TI SLVSDY5, minimum switch peak-current limit'),
    (r'TPS613223', None, None, 0.42, (0.9, 5.5), 'TI SLVSDY5, minimum switch peak-current limit'),
    (r'TPS613226', None, None, 0.75, (0.9, 5.5), 'TI SLVSDY5, minimum switch peak-current limit'),
    (r'LM2596', 150e3, 3.0, None, (4.5, 40), 'TI SNVS124'),
    (r'LM2674', 260e3, 0.5, None, (8, 40), 'TI SNVS007'),
    (r'LM2677', 260e3, 5.0, None, (8, 40), 'TI SNVS077'),
    (r'LM2678', 260e3, 5.0, None, (8, 40), 'TI SNVS029'),
    (r'LM2731X', 1.6e6, None, 1.8, (2.7, 14), 'TI SNVS217'),
    (r'LM2731Y', 600e3, None, 1.8, (2.7, 14), 'TI SNVS217'),
    (r'LM2735X', 1.6e6, None, 2.1, (2.7, 5.5), 'TI SNVS485'),
    (r'LM2735Y', 520e3, None, 2.1, (2.7, 5.5), 'TI SNVS485'),
    (r'LM3670', 1e6, 0.35, None, (2.5, 5.5), 'TI SNVS250'),
    (r'LMR14203', 1.25e6, 0.3, None, (4.5, 42), 'TI SNVS732'),
    (r'LMR33630', None, 3.0, None, (3.8, 36), 'TI SNVSAN3'),
    (r'LMR36510', None, 1.0, None, (4.2, 65), 'TI SNVSBF0, device comparison'),
    (r'LMR36520', 400e3, 2.0, None, (4.2, 65), 'TI SNVSBF0'),
    (r'LMR38010', None, 1.0, None, (4.2, 80), 'TI SNVSC73'),
    (r'LMR38020', None, 2.0, None, (4.2, 80), 'TI SNVSC73, device comparison'),
    (r'LMZ10501', 2e6, 1.0, None, (2.7, 5.5), 'TI SNVS677'),
    (r'LMZ14203', None, 3.0, None, (6, 42), 'TI SNVS632'),
    (r'LMZ20501', 3e6, 1.0, None, (2.7, 5.5), 'TI SNVS874'),
    (r'LMZ21700', None, 0.65, None, (3, 17), 'TI SNVS872'),
    (r'LMZ30604', None, 4.0, None, (2.95, 6), 'TI SNVS998'),
    (r'LMZ31704', None, 4.0, None, (2.95, 17), 'TI SLVSBV8'),
    (r'LMZ31707', None, 7.0, None, (2.95, 17), 'TI SLVSBV7'),
    (r'TPSM365R6', None, 0.6, None, (3, 65), 'TI SNVSC83'),
    (r'TPSM365R3', None, 0.3, None, (3, 65), 'TI SNVSC83'),
    (r'TPSM82902', None, 2.0, None, (3, 17), 'TI SLVSG66'),
    (r'TPSM8420[35]|TPSM84212', 400e3, 1.5, None, (None, 28), 'TI SLUSCV7'),
    (r'TPSM84338', None, 3.0, None, (3.8, 28), 'TI SLUSF98'),
    (r'TPSM86125[23]', 1.4e6, 1.0, None, (3, 17), 'TI SLUSFD2'),
    (r'TPSM86325[27]', 1.2e6, 3.0, None, (3, 17), 'TI SLUSF51'),
]
# drive current (A) of an integrated motor driver's bridge: the continuous (DC or RMS) current its data sheet rates, its
# peak where it states no other. The library has no motor drivers
MOTOR_TABLE = [(r'DRV8833(?!C)', 1.5, 'TI SLVSAR1, RMS'), (r'DRV8837(?!C)', 1.8, 'TI SLVSBA4'), (r'DRV8825', 2.5, 'TI SLVSA73'),
               (r'DRV8871', 3.6, 'TI SLVSCY9, peak'), (r'DRV8874', 6.0, 'TI SLVSF66, peak'), (r'DRV8876', 3.5, 'TI SLVSDS7, peak'),
               (r'DRV8411', 4.0, 'TI SLVSGI0, peak'), (r'DRV8426', 1.5, 'TI DRV8426, full scale'),
               (r'DRV8316', 8.0, 'TI SLVSF16, peak'), (r'MCF8316', 8.0, 'TI MCF8316D, peak'),
               (r'TB6612', 1.2, 'Toshiba TB6612FNG, average'), (r'A4988', 2.0, 'Allegro A4988'), (r'L298', 2.0, 'ST L298, DC')]


CONVERTERS = ('controller', 'charger', 'regulator', 'load_switch')


def table_row(text: str, table=None):
    """The first row of SWITCHER_TABLE (or `table`) whose part number a board's text holds, or None."""
    return next((r for r in (SWITCHER_TABLE if table is None else table) if re.search(r[0], text or '', re.I)), None)


def _get(record, name, *order):
    p = (record.get('params') or {}).get(name) or {}
    return next((float(p[k]) for k in order if isinstance(p.get(k), (int, float)) and p[k] > 0), None)


def _of(record):
    """One record's limits: {'vin': (lo, hi), 'vout': (lo, hi), 'vin_abs': v, 'vin_abs_min': v <= 0,
    'sw_abs': v}, absent when not stated."""
    out = {}
    lo, hi = _get(record, 'vin_V', 'min', 'typ'), _get(record, 'vin_V', 'max')
    if hi is None:                                       # a board record states one number, the operating one as typ
        hi = _get(record, 'vin_max_V', 'typ', 'max')
    if lo or hi:
        out['vin'] = (lo, hi)
    lo = _get(record, 'vout_V', 'min') or _get(record, 'vout_min_V', 'min', 'typ')
    hi = _get(record, 'vout_V', 'max') or _get(record, 'vout_max_V', 'max', 'typ')
    if not (lo or hi):                                   # one output: what the sheet gives it, with its tolerance
        fixed = 'output_V' if 'output_V' in (record.get('params') or {}) else 'vout_V'
        lo, hi = _get(record, fixed, 'min', 'typ'), _get(record, fixed, 'max', 'typ')
    if not (lo or hi) and 'boost' in topologies(record.get('summary') or ''):
        # a harvester steps up into its storage, which it regulates; a step-down stage behind it runs from there
        lo, hi = _get(record, 'vreg_V', 'min'), _get(record, 'vreg_V', 'max')
        if 'buck_vout_V' in (record.get('params') or {}):
            out['vin_buck'] = (lo, hi)
    if lo or hi:
        out['vout'] = (lo, hi)
    for key, name in (('vin_abs', 'vin_abs_max_V'), ('sw_abs', 'sw_abs_max_V')):
        v = _get(record, name, 'max', 'typ', 'min')
        if v:
            out[key] = v
    neg = ((record.get('params') or {}).get('vin_abs_max_V') or {}).get('min')
    if isinstance(neg, (int, float)) and neg <= 0:       # how far below ground the input pin may go
        out['vin_abs_min'] = float(neg)
    return out


def _span(values):
    """(lo, hi) over several records' ranges; an end one of them leaves open stays open."""
    lo, hi = [v[0] for v in values], [v[1] for v in values]
    return (None if None in lo else min(lo)), (None if None in hi else max(hi))


@lru_cache(maxsize=2048)
def limits(text: str, value: str | None = None) -> dict:
    """{'vin': (lo, hi, src), 'vout': (lo, hi, src), 'vin_buck' of a step-down stage that runs from another bus than the
    part's input, 'vin_abs': (v, src), 'vin_abs_min': (v, src), 'sw_abs': (v, src), 'topologies': {...}} and what
    _gives, (v, src) or True, of the converter a board's text names; a missing key is a fact no record states.
    value: the part's value, which then decides against the footprint (haslam.excite.beliefs.part_words)."""
    from haslam.excite.beliefs import part_words
    from haslam.parts import identity
    if value is not None:
        text = part_words(text or '', value)
    recs = [r for r in identity.records_of(text or '') if r['class'] in CONVERTERS]
    if not recs:
        row = table_row(text)
        if not row:
            return {}
        src = f"{row[5]} data sheet"
        return {'vin': (*row[4], src), **({'iout': (row[2], src)} if row[2] else {})}
    src = f"{recs[0].get('manufacturer', '')} {recs[0]['mpn']} data sheet".strip() if len(recs) == 1 else \
        f"data sheets of the {commonprefix([r['mpn'] for r in recs])} family ({len(recs)} records)"
    orders = [r for r in identity.orders_of(recs) if r['class'] in CONVERTERS]
    given = {**(_gives(orders) if orders else {}), **_gives(recs)}
    if any(r['class'] not in ('controller', 'charger') for r in recs):         # a regulator or load switch has no bus to switch
        return {k: v if v is True else (v, src) for k, v in given.items()}
    rows = [_of(r) for r in recs]
    out = {}
    for key in ('vin', 'vout', 'vin_buck'):
        have = [r[key] for r in rows if key in r]
        if len(have) == len(rows):
            out[key] = (*_span(have), src)
    for key in ('vin_abs', 'sw_abs'):
        have = [r[key] for r in rows if key in r]
        if len(have) == len(rows):
            out[key] = (min(have), src)
    have = [r['vin_abs_min'] for r in rows if 'vin_abs_min' in r]
    if len(have) == len(rows):
        out['vin_abs_min'] = (max(have), src)
    tops = [frozenset(topologies(r.get('summary') or '')) for r in recs]
    if all(t == tops[0] for t in tops) and tops[0]:
        out['topologies'] = tops[0]
    return out | {k: v if v is True else (v, src) for k, v in given.items()}


@lru_cache(maxsize=2048)
def rated_output(text: str):
    """(typ, lo, hi, source) of the output current A that a converter is rated for, as a stage's current is assumed from; None where no record or
    table row states one. The record of exactly this number decides, a board record too: PT4115 is a 1.2 A part, and PT4115E, whose number its name
    starts, a 1.5 A one. A text that names only a family has the range over it. (limits gives the most of a family, a ceiling.)"""
    from haslam.excite.beliefs import best_match
    from haslam.parts import board, identity, library, lookuptable
    text = text or ''
    recs = [r for r in identity.records_of(text) if r['class'] in CONVERTERS]
    if not board.full(text)[1]:
        hit = best_match(lookuptable.candidates(text), lambda e: e['match'], text)
        own = hit and library.load(board.ROOT / f"{hit['name']}.json")
        if own and board.plain(own['mpn']) in map(board.plain, re.split(r'[\s:,;()|/_]+', text)) and (v := _gives([own]).get('iout')):
            return v, v, v, f"{own.get('manufacturer', '')} {own['mpn']} data sheet".strip()
    for some in (recs, [r for r in identity.orders_of(recs) if r['class'] in CONVERTERS]):
        each = {r['mpn']: _gives([r]).get('iout') for r in some}
        if each and all(each.values()):
            lo, hi = min(each.values()), max(each.values())
            if lo == hi:
                return lo, lo, hi, limits(text)['iout'][1]
            return math.sqrt(lo * hi), lo, hi, "AMBIGUOUS (variant): the text names a family, not one part; range over " + \
                ', '.join(f"{m} {v:g}" for m, v in sorted(each.items(), key=lambda x: (x[1], x[0]))) + " A"
    v = None if recs else limits(text).get('iout')
    return v and (v[0], v[0], v[0], v[1])


def _gives(recs):
    """What the records rate a converter to give and take: 'iout' A of one output (iout_max_A, read as
    haslam.parts.board reads it; a charger's into its cell, icharge_max_A), 'prog_gain' V (a charger's cell current is this over its
    program resistor, prog_gain_V) and 'iterm_ratio' of that current at which it ends the charge, where its records agree, 'iin' A into its input at full load, 'pin' W
    into it at full load, by its output voltages and its efficiency there, 'vout_fixed' V, 'vout_negative' V, the
    magnitude of a second output below ground, and True for 'isolated' (isolation_kV), 'ac_input' (fed from the mains,
    vin_ac_min_V), 'linear' (it passes its output current through) and 'switching' (a charger that does not). Of a family the largest; a fact that one of its
    records does not state is left out.

    'iin' is the stated one (input_full_load_A). Where none is stated: of a linear part the current of its outputs and
    its own (a charger with a power path also feeds the board from its input: open); of a step-down one, whose output is
    no higher than its input, the current of all its outputs (iout_total_A, channels_count)."""
    P = [r.get('params') or {} for r in recs]
    most = lambda name: max(v) if all(v := [_get({'params': p}, name, 'typ', 'max', 'min') for p in P]) else None
    stated = lambda name: all(name in p for p in P)
    words = [r.get('summary') or '' for r in recs]
    linear = all(r['class'] == 'regulator' or r['class'] == 'charger' and 'linear charger' in w for r, w in zip(recs, words))
    out, taken = most('iout_max_A') or most('icharge_max_A'), most('input_full_load_A')
    passes = linear and not any('power path' in w for w in words) or recs[0]['class'] == 'load_switch'
    if taken is None and out and (passes or not linear and not stated('isolation_kV') and all(topologies(w) == ('buck',) for w in words)):
        taken = max(_get({'params': p}, 'iout_total_A', 'max') or (_get({'params': p}, 'iout_max_A', 'typ', 'max', 'min') or out) *
                    p.get('channels_count', {}).get('typ', 1) for p in P)
        if passes:
            taken += max((_get({'params': p}, 'quiescent_uA', 'max', 'typ') or 0) for p in P) * 1e-6
    eta, volts = most('efficiency_full_load_pct'), [most('vout_V'), most('vout_negative_V')]
    fixed = {_get({'params': p}, 'output_V', 'typ') or _get({'params': p}, 'vout_V', 'typ') for p in P}
    one = lambda name: next(iter(x)) if len(x := {_get({'params': p}, name, 'typ') for p in P}) == 1 else None
    v = dict(iout=out, iin=taken, pin=out * sum(abs(x or 0) for x in volts) / (eta / 100) if out and eta and volts[0] else None,
             vout_fixed=next(iter(fixed)) if len(fixed) == 1 else None, vout_negative=volts[1],
             prog_gain=one('prog_gain_V'), iterm_ratio=one('iterm_ratio'),
             isolated=stated('isolation_kV'), ac_input=stated('vin_ac_min_V'), linear=linear,
             switching=recs[0]['class'] == 'charger' and all('switching charger' in w or topologies(w) or 'sw_abs_max_V' in p for w, p in zip(words, P)))
    return {k: x for k, x in v.items() if x}


def bus_range(text: str, cls: str, value: str | None = None):
    """(lo, hi, basis) of the volts a converter's bus can have by its part: a buck's or inverting stage's input range, a
    boost's output range, 'input' the part's own input (its absolute switch rating / the derating the caller applies bounds it otherwise). None when the
    records state no end of it."""
    lim = limits(text, value)
    if cls == 'boost':
        r, what = lim.get('vout'), 'output range'
    else:
        r, what = cls == 'buck' and lim.get('vin_buck') or lim.get('vin'), 'input range'
    if not r or (r[0] is None and r[1] is None):
        return None
    lo, hi, src = r
    span = f"{lo:g}-{hi:g} V" if lo and hi else f"up to {hi:g} V" if hi else f"from {lo:g} V"
    return lo, hi, f"the part's {what} {span} ({src})"
