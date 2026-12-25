# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Every circuit value the stages read, resolved once in the brief, with the ones the board does not state listed
as assumptions (docs/topics/architecture/brief-assumptions.md).

The brief is built before placement from the netlist and the parts. `resolve(brief, ...)` runs at its end (after
the commander's facts are applied, haslam.intent.facts.apply) and gives every value a stage reads a number:

- nets: `volts` of every rail and of every net a structure names as its rail (rail, rail_in, rail_out, vin, vout);
- commutation cells: excite V, I, f_sw_Hz, t_sw_ns;
- power paths: excite V, I.

A value the board states (a net name, a regulator's part number, a divider) or the facts state stands. Any other
is estimated from the parts, never a bare constant:

- a rail's volts: through the structure it feeds or is fed by (a power path does not change voltage; a linear regulator
  only steps down, on its output's side of ground, so its input is at least |V_out| and has its sign; a converter's
  bus takes the converter's input prior, capped by its switch's rating, haslam.physics.priors.cell_v_in), else the
  interval the board bounds it to (the lowest capacitor rating on it, a battery of unknown chemistry,
  haslam.circuit.roles._rail_voltage), else the span of the board's own stated rails, else the low-voltage range
  [VOLTS_FLOOR, VOLTS_SELV]; the typical of an interval is its geometric mean (haslam.intent.facts.interval);
- a cell's current: its parts' ratings (inductor, switcher table, part table I_out max, a controller's class prior
  from the datasheet library by package, haslam.excite.loads.CLASS_A); its f_sw: the part table, the switcher table,
  else the class range F_SW_PRIOR; its edge: the part table, else the class default of its switch kind;
- a power path's current: its pass elements' ratings and dissipation (haslam.circuit.structures._path_current).

Each estimate is marked where it lives (a net's `volts_assumed`, a structure's `excite.assumed[field]`) and listed
once in brief["assumptions"]: what, the value, its interval, its source (part_table, derived, prior), why, and the
facts key that states it (`fact`, in the haslam.intent/1 facts format). A prior (a class value, or a cell's current
as a fixed share of its weakest rating) is a fixed default, not read from this board's parts: its row says so
(`fixed_default`, and its basis starts with FIXED) and it comes first. That list is the commander's questions
before a run starts: the facts file answers them, the brief is built again, and a stated value always wins.
Placement-dependent quantities (loop inductance, copper loss) are computed by the stages, never asked.

Stages read these values from the brief and keep no defaults of their own: `need` raises MissingValue, a brief bug.
"""
from __future__ import annotations

import math
import re
from functools import lru_cache

# the low-voltage range a rail no part bounds lies in: the lowest core supply rails run at (an 0.8 V FPGA or SoC
# core; haslam.circuit.roles' capacitor-bound floor) up to the extra-low-voltage DC limit (IEC 61140 ELV, 60 V)
# a battery of unknown pack is already bounded by (roles._rail_voltage)
VOLTS_FLOOR, VOLTS_SELV = 0.8, 60.0
# a converter input no part states: the class prior of converter inputs, typical and range (the evaluator's corners,
# haslam.excite.params). A stage that must be safe over it reads an end (`bound`); the typical is central, not a bound
V_IN_TYP, V_IN_RANGE = 12.0, (3.3, 48.0)
# a switching frequency no table or datasheet states, by the cell's kind: (typ, lo, hi, why). A motor driver's and a
# discrete half bridge's PWM (the test bench's priors, haslam.sim.autotb), else an integrated converter's class range
# (the evaluator's prior, haslam.excite.params)
F_SW_PRIOR = {
    'motor_driver': (20e3, 1e3, 100e3, "motor PWM: from about 1 kHz (microcontroller default) to 100 kHz"),
    'half_bridge': (100e3, 20e3, 500e3, "discrete half-bridge PWM"),
    None: (1e6, 0.3e6, 3e6, "integrated converter: the class range 0.3-3 MHz"),
}
# a cell's current as a share of its weakest part's rating, when nobody states its load (haslam.excite.params I_FRAC
# and the 0.6 typical haslam.circuit.structures applies to an inductor's rating)
I_SHARE = (0.6, 0.15, 1.0)
RAIL_KEYS = ('rail', 'rail_in', 'rail_out', 'vin', 'vout')
NEEDED = {'commutation_cell': ('V', 'I', 'f_sw_Hz', 't_sw_ns'), 'power_path': ('V', 'I')}
FIELD_FACT = {'V': 'V_V', 'I': 'I_A', 'f_sw_Hz': 'f_sw_Hz', 't_sw_ns': 't_i_s'}
UNIT = {'V': 'V', 'I': 'A', 'f_sw_Hz': 'Hz', 't_sw_ns': 'ns'}


class MissingValue(KeyError):
    """A stage asked the brief for a value it does not carry: a bug in the brief (resolve), not a default to take."""


def need(d, key, what=''):
    """d[key], which the brief guarantees; MissingValue when it is absent or None."""
    v = (d or {}).get(key)
    if v is None:
        raise MissingValue(f"{what or 'brief'}: no '{key}' (haslam.circuit.resolve guarantees it; a brief bug)")
    return v


def bound(d, key, end, what=''):
    """A value at one end of its assumed interval: `end` 'lo' or 'hi' of excite.assumed[key] (or a net's volts_assumed
    for key 'volts') when the brief assumed it, else the stated value. A stage that must be safe over the assumption
    (copper sized for the largest current an unknown input voltage implies) reads the end that is worst for it."""
    v = need(d, key, what)
    a = d.get('volts_assumed') if key == 'volts' else (d.get('assumed') or {}).get(key)
    if not a:
        return v
    lo, hi = a['interval']
    return (lo if end == 'lo' else hi) * (-1 if v < 0 else 1)


def gmean(lo, hi):
    """The typical of an interval: its geometric mean, the facts' own reading of [lo, hi] (haslam.intent.facts)."""
    lo, hi = abs(lo), abs(hi)
    return math.sqrt(lo * hi) if lo > 0 and hi > 0 else max(lo, hi)


def _applied(brief):
    """The brief fields the facts set (haslam.intent.facts.apply records them): stated, never assumed."""
    return {a.get('what') for a in ((brief.get('facts') or {}).get('applied') or [])}


def _assume_net(n, d, v, lo, hi, source, basis):
    """Assume net n at v volts (signed); lo, hi bound its magnitude (`bound` puts the sign back)."""
    d['volts'] = round(v, 4)
    vb = d.get('volts_belief') or {}
    lineage = list(vb.get('lineage') or [])
    d['volts_belief'] = {'value': d['volts'], 'unit': 'V', 'exactness': 'assumed', 'relative_to': f"assumed: {basis}",
                         'interval': _signed(v, lo, hi), 'lineage': lineage + [f"assumed ({source})"]}
    d['volts_assumed'] = {'source': source, 'basis': basis, 'interval': [round(lo, 4), round(hi, 4)],
                          'fact': f"nets.{n}.V_V"}


def _signed(v, lo, hi):
    """The interval [lo, hi] of a magnitude on v's side of ground."""
    return [round(-hi, 4), round(-lo, 4)] if v < 0 else [round(lo, 4), round(hi, 4)]


def _regulator_inputs(parts, nets):
    """{input net: (ref, V_out signed, [part texts])} of the linear regulators whose output's volts the board states: the
    input is at least |V_out| and on the same side of ground (the regulator only drops voltage). The highest output of a
    net's regulators bounds it; the texts name every regulator on the net."""
    out = {}
    for p in parts.values():
        m = p.get('P_W_model') or {}
        if m.get('law') != 'linear':
            continue
        d = nets.get(m.get('vout')) or {}
        v = d.get('volts') if d.get('volts') and not d.get('volts_assumed') else m.get('vout_V')
        if v:
            ref, vo, texts = out.get(m['vin'], (None, 0.0, []))
            texts = texts + [str(p.get('value') or '')]
            out[m['vin']] = (p.get('ref'), float(v), texts) if abs(v) > abs(vo) else (ref, vo, texts)
    return out


@lru_cache(maxsize=1)
def _regulator_records():
    """{plain part number: record path} of the parts library's linear regulators (file names only)."""
    from haslam.parts import library
    from haslam.parts.board import plain
    return {plain(f.stem): f for f in sorted((library.ROOT / 'regulator').glob('*.json'))}


@lru_cache(maxsize=1024)
def _input_max(text):
    """(V, part number) of the highest input voltage the parts library gives the linear regulator a text names (its input
    range, else its absolute maximum), or None. A text that only starts part numbers takes the lowest over the family."""
    from haslam.parts import library
    from haslam.parts.board import FAMILY_MIN, plain
    recs = _regulator_records()
    words = sorted({plain(w) for t in re.split(r'[\s:,;()]+', text) for w in (t, *t.split('_'))}, key=len, reverse=True)
    hit = next(([w] for w in words if w in recs), None) or next(
        (h for w in words if len(w) >= FAMILY_MIN and re.search(r'[A-Z]', w) and re.search(r'\d', w)
         and (h := [n for n in recs if n.startswith(w) and not (w[-1].isdigit() and n[len(w)].isdigit())])), ())
    tops = []
    for n in hit:
        r = library.load(recs[n])
        v = (r['params'].get('vin_V') or {}).get('max') or (r['params'].get('vin_abs_max_V') or {}).get('max')
        if v:
            tops.append((float(v), r['mpn']))
    return min(tops, default=None)


def _above_output(vo, texts):
    """(hi, basis) of a regulator's input whose output reaches every rail the board states, so that none of them bounds
    it: the lowest input rating of the regulators on the net, else the low-voltage range; None when neither is above it."""
    top = min((r for r in map(_input_max, texts) if r and r[0] > abs(vo)), default=None)
    if top:
        return top[0], f"at most {top[1]}'s input range ({top[0]:g} V)"
    return (VOLTS_SELV, f"at most the low-voltage range ({VOLTS_SELV:g} V)") if VOLTS_SELV > abs(vo) else None


def _rail_bounds(d, known):
    """(lo, hi, basis) a rail of unknown voltage lies in, from what the board bounds it by."""
    vb = d.get('volts_belief') or {}
    iv = vb.get('interval')
    if iv and iv[1]:
        return float(iv[0]), float(iv[1]), str(vb.get('relative_to') or 'the parts on it')
    if known:
        lo, hi = min(known), max(known)
        return lo, hi, f"no part on it bounds it: within the board's stated rails ({lo:g}-{hi:g} V)"
    return VOLTS_FLOOR, VOLTS_SELV, f"no part or rail on the board bounds it: the low-voltage range ({VOLTS_FLOOR:g}-{VOLTS_SELV:g} V)"


def _cell_bus(s):
    """The bus a cell's switch stands off: its rail (a buck's input, a boost's output), as the evaluator's sources and
    the router read it (haslam.excite.sources, haslam.physics.priors.cell_bus); an inverting buck-boost adds its
    output's magnitude to it."""
    return s.get('rail') or s.get('vout')


def _cell_v_prior(s, nets):
    """(V, lo, hi, basis) of a converter on a bus of unknown voltage: the class prior of converter inputs, capped by
    the switch's rating (a part is not run above V_abs / RATING_MARGIN) and by what the board bounds the bus to."""
    from haslam.physics import criteria as CR
    ex = s.get('excite') or {}
    v = V_IN_TYP
    d = nets.get(_cell_bus(s)) or {}
    iv = (d.get('volts_belief') or {}).get('interval')
    hi = min([x for x in (iv[1] if iv else None, ex.get('V_abs') and ex['V_abs'] / CR.RATING_MARGIN) if x] or [V_IN_RANGE[1]])
    lo = min(max(float(iv[0]) if iv else V_IN_RANGE[0], V_IN_RANGE[0]), hi)
    v = min(max(v, lo), hi)
    basis = (f"converter input of unknown voltage: the class prior {V_IN_TYP:g} V ({V_IN_RANGE[0]:g}-{V_IN_RANGE[1]:g})"
             + (f", capped at its switch rating / {CR.RATING_MARGIN:g}" if ex.get('V_abs') else '')
             + (f", within {iv[0]:g}-{iv[1]:g} V the board bounds the bus to" if iv else ''))
    return v, lo, hi, basis


def _mark(s, field, value, lo, hi, source, basis, fact):
    ex = s.setdefault('excite', {})
    ex[field] = value
    ex.setdefault('assumed', {})[field] = {'source': source, 'basis': basis, 'interval': [lo, hi], 'fact': fact}


def resolve(brief, nl=None, roles=None):
    """Fill every needed value of the brief in place (module docstring) and write brief['assumptions']."""
    from haslam.excite.beliefs import lookup
    nets = brief.setdefault('nets', {})
    structs = brief.get('structures') or []
    parts = brief.get('parts') or {}
    ref = lambda u: (parts.get(u) or {}).get('ref')
    text = lambda u: ' '.join(str((parts.get(u) or {}).get(k) or '') for k in ('value', 'lib_id', 'description'))
    stated = _applied(brief)
    # a value marked assumed by an earlier pass that the facts now state is no longer an assumption
    for n, d in nets.items():
        if d.get('volts_assumed') and f"nets.{n}.volts" in stated:
            d.pop('volts_assumed')
    for s in structs:
        for f in list((s.get('excite') or {}).get('assumed') or {}):
            if f"{s['id']}.excite.{f}" in stated:
                s['excite']['assumed'].pop(f)
    known = [abs(float(d['volts'])) for d in nets.values() if d.get('volts') is not None and not d.get('volts_assumed')
             and d.get('role') == 'rail']
    need_v = {n for n, d in nets.items() if d.get('role') == 'rail'}
    need_v |= {s[k] for s in structs for k in RAIL_KEYS if isinstance(s.get(k), str) and s.get(k) in nets}
    need_v -= {n for n, d in nets.items() if d.get('role') == 'ground'}

    # 1. converter buses: the converter's input prior where nothing states the bus
    for s in structs:
        if s.get('kind') != 'commutation_cell':
            continue
        bus = _cell_bus(s)
        if bus in nets and nets[bus].get('volts') is None:
            v, lo, hi, basis = _cell_v_prior(s, nets)
            _assume_net(bus, nets[bus], v, lo, hi, 'prior', f"bus of {s['id']}: {basis}")
    # 2. power paths do not change voltage: an unknown end takes the other's
    for s in structs:
        if s.get('kind') != 'power_path':
            continue
        a, b = s.get('rail_in'), s.get('rail_out')
        for x, y in ((a, b), (b, a)):
            if x in nets and y in nets and nets[x].get('volts') is None and nets[y].get('volts') is not None:
                v = float(nets[y]['volts'])
                iv = (nets[y].get('volts_assumed') or nets[y].get('volts_belief') or {}).get('interval') or [v, v]
                _assume_net(x, nets[x], v, *sorted((abs(iv[0]), abs(iv[1]))), 'derived',
                            f"the other side of {s['id']} ({y}, {v:g} V): a pass element does not change the voltage")
    # 3. every other rail: the interval the board bounds it to
    regs = _regulator_inputs(parts, nets)
    for n in sorted(need_v):
        d = nets.get(n)
        if d is None or d.get('volts') is not None:
            continue
        lo, hi, why = _rail_bounds(d, known)
        side = 1.0
        if n in regs:
            r, vo, texts = regs[n]
            side = math.copysign(1.0, vo)
            rated = bool(((d.get('volts_belief') or {}).get('interval') or [None, None])[1])      # hi is a part's rating
            top = None if rated or abs(vo) < hi else _above_output(vo, texts)
            if top:
                lo, hi, why = abs(vo), top[0], f"{r} only steps it down to {vo:g} V, no rail of the board is above that; {top[1]}"
            elif abs(vo) < hi:                    # else a rating at or below the output: the readings disagree, keep the part's
                lo = max(lo, abs(vo))
                why += f"; {r} only steps it down to {vo:g} V"
        _assume_net(n, d, side * gmean(lo, hi), lo, hi, 'prior', f"rail of unknown voltage, {why}; typical the geometric mean")

    # 4. structures' own values
    for s in structs:
        kind = s.get('kind')
        if kind not in NEEDED:
            continue
        sid = s['id']
        ex = s.setdefault('excite', {})
        ctrl = s.get('controller')
        cref = ref(ctrl)
        tab = lookup(text(ctrl)) if ctrl else {}
        # V: the bus's (or a path's input) volts, assumed when the bus's are
        if ex.get('V') is None or (ex.get('assumed') or {}).get('V'):
            net = _cell_bus(s) if kind == 'commutation_cell' else (s.get('rail_in') if s.get('rail_in') in nets else s.get('rail_out'))
            d = nets.get(net) or {}
            fd = nets.get(s.get('rail_feed')) or {}
            prior = lambda x: x.get('volts') is None or ((x.get('volts_assumed') or {}).get('source') == 'prior')
            if prior(d) and not prior(fd):
                net, d = s['rail_feed'], fd     # a charger's PMID: the bus its input FET passes on (structures)
            if d.get('volts') is not None:
                v = abs(float(d['volts']))
                if kind == 'commutation_cell' and s.get('class') == 'inverting' and s.get('topology') != 'inverting_buck':
                    vo = (nets.get(s.get('vout')) or {}).get('volts')
                    v += abs(float(vo)) if vo is not None else 0.0
                ex['V'] = v
                na = d.get('volts_assumed')
                if na:
                    lo, hi = na['interval']
                    _mark(s, 'V', v, lo, hi, na['source'], f"the volts of {net}: {na['basis']}", na['fact'])
                else:
                    (ex.get('assumed') or {}).pop('V', None)
        # I: a cell's from its parts' ratings; a power path's from its pass elements (structures._path_current)
        if f"{sid}.excite.I" not in stated:
            if kind == 'commutation_cell':
                s['_ctrl_sub'] = (parts.get(ctrl) or {}).get('subtype')
                I, lo, hi, src, why = _cell_current(s, ex, tab, text, ref)
                s.pop('_ctrl_sub')
                fact = f"cells.{sid}.I_A"
            else:
                I = float(ex.get('I') or 0.0)
                lo, hi = (ex.get('I_belief') or {}).get('interval') or [I * I_SHARE[1] / I_SHARE[0], I]
                src, why = 'part_table', '; '.join(b for b in ex.get('basis') or [] if 'I' in b) or "its pass elements' ratings"
                fact = f"nets.{s.get('rail_out')}.I_A"
            _mark(s, 'I', I, lo, hi, src, why, fact)
        if kind != 'commutation_cell':
            continue
        # f_sw: the part table, the switcher table (the brief's own), else the class range
        if f"{sid}.excite.f_sw_Hz" not in stated:
            fact = f"parts.{cref}.f_sw_Hz" if cref else f"cells.{sid}.f_sw_Hz"
            if 'f_sw_Hz' in tab:
                t, lo, hi, doc = tab['f_sw_Hz']
                _mark(s, 'f_sw_Hz', t, lo, hi, 'part_table', f"datasheet ({str(doc)[:100]})", fact)
            elif ex.get('f_sw_Hz'):
                f = float(ex['f_sw_Hz'])
                _mark(s, 'f_sw_Hz', f, f, f, 'part_table', next((b for b in ex.get('basis') or [] if b.startswith('f_sw')),
                                                               'haslam.circuit switcher table'), fact)
            else:
                sub = (parts.get(ctrl) or {}).get('subtype') if ctrl else None
                t, lo, hi, why = F_SW_PRIOR.get(sub) or F_SW_PRIOR.get(s.get('class')) or F_SW_PRIOR[None]
                _mark(s, 'f_sw_Hz', t, lo, hi, 'prior', f"switching frequency unknown: {why}", fact)
        # the commutation edge: the part table, else the brief's class default for its switch kind
        if f"{sid}.excite.t_sw_ns" not in stated:
            fact = f"cells.{sid}.t_i_s"
            if 't_i_s' in tab:
                t, lo, hi, doc = tab['t_i_s']
                _mark(s, 't_sw_ns', t * 1e9, lo * 1e9, hi * 1e9, 'part_table', f"datasheet ({str(doc)[:100]})", fact)
            else:
                # the brief's class default for its switch kind, within the class range of current commutation times
                # the evaluator corners it over (haslam.excite.params.T_I)
                from haslam.excite.params import T_I
                if ex.get('t_sw_ns') is None:          # an integrated converter's, by its (now resolved) bus voltage
                    from .structures import integrated_t_sw
                    ex['t_sw_ns'], why0 = integrated_t_sw(need(ex, 'V', sid))
                    ex.setdefault('basis', []).append(why0)
                t = float(need(ex, 't_sw_ns', sid))
                tx = text(ctrl)
                klass = 'gan' if ('GaN' in tx or 'EPC' in tx) else (
                    'discrete' if s.get('class') in ('half_bridge', 'motor_driver') and 'integrated' not in tx else 'integrated')
                lo, hi = min(T_I[klass][0] * 1e9, t), max(T_I[klass][1] * 1e9, t)
                why = next((b for b in ex.get('basis') or [] if b.startswith('t_sw')), 'class default')
                _mark(s, 't_sw_ns', t, lo, hi, 'prior', f"{why}; {klass} class range {lo:g}-{hi:g} ns", fact)
    brief['assumptions'] = assumptions(brief)
    return brief


def _cell_current(s, ex, tab, text, ref):
    """(I, lo, hi, source, basis) of a cell's switch current from its parts (module docstring)."""
    from haslam.excite.loads import controller_prior
    basis = [b for b in ex.get('basis') or [] if b.startswith('I =')]
    typ, lo_f, hi_f = I_SHARE
    I = ex.get('I')
    cls_default = any('class default' in b for b in basis)
    if I is not None and not cls_default:
        r = float(I) / typ
        return float(I), lo_f * r, hi_f * r, 'prior', f"{basis[0] if basis else 'its rating'}; {lo_f:g}-{hi_f:g} x it"
    if 'I_out_max_A' in tab:
        r, _, _, doc = tab['I_out_max_A']
        return typ * r, lo_f * r, hi_f * r, 'prior', (f"{typ:g} x the controller's {r:g} A I_out max "
                                                          f"({str(doc)[:80]}); {lo_f:g}-{hi_f:g} x it")
    if 'I_sw_max_A' in tab:                  # no output current rated: the switch current limit bounds the same current
        r, _, _, doc = tab['I_sw_max_A']
        return typ * r, lo_f * r, hi_f * r, 'prior', (f"{typ:g} x the controller's {r:g} A switch current limit "
                                                          f"({str(doc)[:80]}); {lo_f:g}-{hi_f:g} x it")
    ctrl = s.get('controller')
    # a converter's controller with no rating: the datasheet library's prior for its class and package. Not for a
    # cell that converts no power (a motor driver's or a discrete half bridge's): the library has converters only
    # (haslam.excite.loads' own rule), and the brief's class default for its kind stands
    from haslam.excite.loads import DCDC, NOT_CONVERTERS
    top = s.get('topology') or s.get('class')
    if ctrl and top in DCDC and s.get('_ctrl_sub') not in NOT_CONVERTERS:
        rl, r, rh, n, why = controller_prior(top, text(ctrl))
        return typ * r, lo_f * rl, hi_f * rh, 'prior', (f"{typ:g} x {ref(ctrl)}'s rating, a class prior {r:g} A "
                                                        f"({rl:g}-{rh:g}: {why}, haslam.excite.loads.CLASS_A)")
    r = float(I) / typ if I is not None else None
    if r is None:
        raise MissingValue(f"{s['id']}: no part rates its current and no controller to take a class prior from")
    return float(I), lo_f * r, hi_f * r, 'prior', f"{basis[0] if basis else 'class default'}; {lo_f:g}-{hi_f:g} x it"


def assumptions(brief):
    """One row per assumed value (module docstring): the commander's questions, most consequential first (a cell's
    and a rail's operating point before an edge time)."""
    out = []
    for n, d in sorted((brief.get('nets') or {}).items()):
        a = d.get('volts_assumed')
        if a:
            out.append(_row(dict(subject=n, what='volts', value=d['volts'], unit='V',
                                 interval=_signed(d['volts'], *a['interval']),
                                 source=a['source'], basis=a['basis'], fact=a['fact'])))
    order = {'I': 0, 'V': 1, 'f_sw_Hz': 2, 't_sw_ns': 3}
    for s in brief.get('structures') or []:
        for f, a in sorted(((s.get('excite') or {}).get('assumed') or {}).items(), key=lambda x: order.get(x[0], 9)):
            if f == 'V' and a['fact'].startswith('nets.'):
                continue                       # asked once, as its net's volts
            out.append(_row(dict(subject=s['id'], what=f, value=s['excite'][f], unit=UNIT.get(f, ''), interval=a['interval'],
                                 source=a['source'], basis=a['basis'],
                                 fact=a['fact'] + (' (seconds)' if f == 't_sw_ns' else ''))))
    rank = {'prior': 0, 'derived': 1, 'part_table': 2}
    out.sort(key=lambda r: (rank.get(r['source'], 3), r['what'] not in ('I', 'volts'), r['subject']))
    return out


FIXED = "FIXED DEFAULT, not derived from this board's parts: "


def _row(r):
    """An assumption row; a prior says plainly that it is a fixed default (a class value or a fixed share of a rating),
    not read from this board's parts, so the commander answers those first (they come first in the list)."""
    r['fixed_default'] = r['source'] == 'prior'
    if r['fixed_default'] and not r['basis'].startswith(FIXED):
        r['basis'] = FIXED + r['basis']
    return r


def questions_text(brief, limit=None):
    """The assumptions as lines for the commander (python -m haslam.circuit.brief prints them)."""
    rows = brief.get('assumptions') or []
    out = [f"{len(rows)} value(s) the board does not state, assumed from its parts; state them in the facts file "
           f"(haslam.intent/1 'facts') and build again:"] if rows else []
    for r in rows[:limit]:
        lo, hi = r['interval']
        out.append(f"  {r['fact']}: {r['subject']} {r['what']} assumed {r['value']:.4g} {r['unit']} "
                   f"({lo:.3g}-{hi:.3g}, {r['source']}): {r['basis'][:200]}")
    if limit and len(rows) > limit:
        out.append(f"  ... {len(rows) - limit} more in brief['assumptions']")
    return '\n'.join(out)
