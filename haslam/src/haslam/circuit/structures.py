# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Physical structures from roles and connectivity: what the placer must put first.

Every structure is a dict in the brief's shape (docs/topics/physics/comprehension.md), with
members named by part key (reference designator; brief.py rewrites them as footprint uuids):

- commutation_cell: buck, boost and half-bridge hot loops. `loop` lists [part, pad or [pads]]
  in current order and closes on the commutation capacitor (Cin+ ... Cin- for a buck, Cout+
  ... Cout- for a boost, Cbus+ ... Cbus- for a bridge), following the membership table of
  docs/topics/rules/power/hot-loops.md. A 4-switch buck-boost is a buck cell plus a boost
  cell; an integrated bridge IC is one half_bridge cell (Cbus+, IC supply pins, IC ground
  pins, Cbus-); a regulator module with its inductor inside is a buck cell without a switch
  node. `excite` carries V, I and t_sw_ns (E5 estimates, with their basis).
- decap: per (IC, rail, ground): the IC's power and ground pins and the capacitors that serve
  them. Ownership of capacitors on a rail shared by several ICs is a probability (`caps_p`),
  from pin counts, schematic sheet and reference blocks; never from positions.
- crystal: crystal, IC pins (xin, xout), load capacitors, series and feedback resistors.
- oscillator (extra kind): active oscillator, output net and its loads.
- connector_chain: per connector pin, the path connector -> protection -> series parts -> IC.
- victim: feedback dividers (FB node), Kelvin sense loops of shunts, analog-sensitive nets,
  references, crystal nets.
- heat_source / thermal_victim: parts that dissipate, parts whose function drifts with heat.
- antenna: antennas, RF connectors and integrated-antenna modules with their feed chains.

Each structure carries `confidence` (logistic of summed evidence, capped by the weakest
member role it depends on) and `evidence` (list of Evidence).
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

from haslam.parts import identity

from . import cellid
from . import values as V
from .evidence import MODERATE, STRONG, WEAK, confidence, ev
from .netlist import Netlist, Part
from .part_limits import MOTOR_TABLE, limits, rated_output, table_row
from .roles import (_rail_sources, by_record, cells_flag, control_pin, infer_roles, internal_supply, inverting_ic, inverting_output, inverting_rectifier, pin_read, switch_emitter,
                    unnamed)
from .roles import diode_side as diode_side
from .roles import (ANALOG_NET, ANALOG_PIN, BOOT_PIN, CP_PIN, EN_PIN, FB_PIN, IN_PIN, OUT_PIN, PWR_PIN, SW_PIN, SWITCHER_SUBS, Roles, belief,
                    cap_class, isolated, kind_words, part_number_text)

CTRL_PIN = re.compile(r'^(N?PG|PGOOD|POK|MODE\w*|SYNC\w*|SS\w*|TR|TRK|RT\w*|ILIM\w*|COMP|SEL\w*|CFG\w*|PS|FSW|FREQ|CTRL|'
                      r'DIS|N?SLEEP|N?FAULT|STAT\w*)$', re.I)
# a cell's current as a share of its weakest part's rating when nobody states its load (haslam.circuit.resolve.I_SHARE)
I_SHARE_TYP = 0.6
REGULATOR_SUBS = ('regulator_linear', 'regulator_switching', 'regulator_module', 'pmic', 'charger', 'charge_pump')
LOAD_KINDS = ('ic', 'module', 'oscillator', 'led', 'optocoupler', 'microphone', 'crystal')

VREF_TABLE = [(r'TPS54202', 0.596), (r'TPS561201', 0.768), (r'TLV6256', 0.6),
              # the TPS62 number holds many designs: each by its own TI data sheet's electrical characteristics, the others open
              (r'TPS6208[0-2]', 0.45),                                          # SLVSAE8F
              (r'TPS6205[0-6]|TPS6220[0-8]', 0.5),                              # SLVS432F, SLVS417F
              (r'TPS6206[57]|TPS6208[89]', 0.6),                                # SLVS833E, SLVSD94F
              (r'TPS622(4[023]|6[0-3]|9[013])', 0.6),                           # SLVS762C, SLVS763E, SLVS764G
              (r'TPS624(0[0-4]|10|20)|TPS62510|TPS6256[0-2]', 0.6),             # SLVS681F, SLVS737A, SLVS676D, SLVS651B, SLVS815D
              (r'TPS6281[0-3]|TPS6282[1-7]', 0.6),                              # SLVSGY0A, SLVSDV6C, SLVSEF9I
              (r'TPS6290[13]|TPS629203|TPS629210|TPS62993|TPS62A0[126]', 0.6),  # SLVSFS7A, SLVSES3A, SLVSGE2, SLVSGE0B, SLVSGV5A, SLUSEG9E, SLUSET0A
              (r'TPS6213[56]|TPS6214[78]', 0.7),                                # SLVSBH3B, SLVSDV2, SLVSDR8B
              (r'TPS6208[5-7]|TPS6209[57]|TPS6213[0-3]', 0.8),                  # SLVSB70C, SLVSBD8A, SLVSCD6A, SLVSAG7F
              (r'TPS6215[0-3]|TPS6216[0-3]|TPS6217[0-357]', 0.8),               # SLVSAL5E, SLVSAM2E, SLVSAT8E, SLVSB35C
              (r'TPS6218[024]|TPS6291[23]|TPS6293[23]', 0.8),                   # SLVSBB8B, SLVSCQ5A, SLVSFP4B, SLUSEA4D
              (r'TPS62125', 0.808), (r'TPS6211[0-2]', 1.153),                   # SLVSAQ5E, SLVS585E
              (r'MP1584', 0.8), (r'MT3608', 0.6),
              (r'SX1308', 0.6), (r'LM2596', 1.23), (r'LM2576', 1.23), (r'LM317', 1.25), (r'1117', 1.25), (r'LMR3600', 1.0), (r'LMR3801', 1.0),
              (r'LM2731', 1.23), (r'LM27313', 1.23), (r'LT8364', 1.6), (r'TPS6102', 0.5), (r'TPS613221', 0.6), (r'TPS63802', 0.5),
              (r'MIC28517', 0.6), (r'AP3441', 0.6), (r'AP62300', 0.8), (r'AP63357', 0.8), (r'MT2492', 0.6), (r'SY8201', 0.6),
              (r'TLV767', 0.8), (r'TLV757', 0.55), (r'TPS7A', 0.8), (r'LT1129', 3.75), (r'LT1373', 1.245), (r'LM25119', 0.8),
              (r'TPSM863257', 0.6), (r'LMR54406', 0.8), (r'MPM3683', 0.6)]


# =============================================================================== helpers
class _B:
    """Board accessors shared by the detectors."""

    def __init__(self, nl: Netlist, roles: Roles):
        self.nl = nl
        self.r = roles
        self.g = set(roles.grounds)

    def k(self, ref):
        return self.r.parts[ref].kind

    def sub(self, ref):
        return self.r.parts[ref].subtype

    def pads(self, ref, net):
        return sorted({p.number for p in self.nl.parts[ref].pins_on(net)}, key=_natkey)

    def pad_sel(self, ref, net):
        ps = self.pads(ref, net)
        return ps[0] if len(ps) == 1 else ps

    def pins_named(self, ref, rx_):
        return [p for p in self.nl.parts[ref].pins if p.net and not p.nc and rx_.match(p.fn)]

    def gnd_of(self, ref):
        """The part's ground net: the ground with most of its pins (PGND-named pins win)."""
        part = self.nl.parts[ref]
        cnt = defaultdict(float)
        for p in part.pins:
            if p.net in self.g:
                cnt[p.net] += 1 + (2 if re.match(r'^P?GND|^PGND', p.fn) and 'A' not in p.fn[:2] else 0)
        return max(cnt, key=cnt.get) if cnt else self.r.gnd

    def caps_on(self, net, gnd=None):
        """Capacitors from `net` to a ground (the given one first)."""
        lst = self.r.caps_to.get(net, [])
        if gnd:
            lst = sorted(lst, key=lambda t: (t[1] != gnd, _refkey(t[0])))
        return [c for c, _ in lst]

    def caps_between(self, a, b_):
        """Two-terminal capacitors from rail `a` to rail `b_` (split-supply decoupling, V+ to V-)."""
        if not hasattr(self, '_rr'):
            self._rr = defaultdict(list)
            for ref, part in self.nl.parts.items():
                t = self.nl.two_nets(part)
                if t and self.k(ref) == 'capacitor' and not part.dnp and t[0] in self.r.rails and t[1] in self.r.rails:
                    self._rr[frozenset(t)].append(ref)
        return sorted(self._rr.get(frozenset((a, b_)), []), key=_refkey)

    def cap_pad(self, cref, net):
        return self.pad_sel(cref, net)

    def supply_pads(self, ref, net):
        """The part's pads on a rail that carry the power current: control pins tied to the rail (EN, MODE,
        PG pull-ups, FB) are left out unless nothing else is there."""
        ps = [p for p in self.nl.parts[ref].pins_on(net) if not (EN_PIN.match(p.fn) or FB_PIN.match(p.fn) or CTRL_PIN.match(p.fn))]
        return sorted({p.number for p in ps}, key=_natkey) or self.pads(ref, net)

    def volts(self, net):
        nr = self.r.nets.get(net)
        b = (nr.attrs.get('volts') if nr else None) or {}
        return b.get('value')

    def short(self, net):
        return self.nl.nets[net].short if net in self.nl.nets else str(net)

    def two(self, ref):
        return self.nl.two_nets(self.nl.parts[ref])


def _natkey(s):
    return [int(t) if t.isdigit() else t for t in re.split(r'(\d+)', str(s))]


def _refkey(ref):
    m = re.match(r'([A-Za-z_#]*)(\d*)', ref)
    return (m.group(1), int(m.group(2)) if m.group(2) else 0, ref)


def _hf_order(nl, refs):
    """Commutation-cap preference: ceramic before polarized, smallest body, smallest value."""
    def key(ref):
        part = nl.parts[ref]
        cls, farads, _ = cap_class(part)
        pk = part.package
        return (part.capacitor.polarized, pk.area_mm2 if pk.area_mm2 is not None else 50.0, farads if farads is not None else 1.0, _refkey(ref))
    return sorted(refs, key=key)


def _struct(kind, sid, evs, conf_cap=1.0, prior=0.0, **kw):
    c = min(conf_cap, confidence(evs, prior=prior))
    d = {'id': sid, 'kind': kind, 'confidence': round(c, 3), 'evidence': evs}
    d.update(kw)
    return d


def fet_terminals(b: _B, ref: str, mid: str):
    """For a transistor with a terminal on `mid`: (gate net, other main-terminal net) from pin functions,
    else from nets (the gate is the net that is neither `mid` nor a rail/ground)."""
    part = b.nl.parts[ref]
    by = {p.fn: p.net for p in part.active_pins()}
    if 'G' in by and ('D' in by or 'S' in by):
        others = {by.get('D'), by.get('S')} - {mid}
        return by['G'], (others.pop() if len(others) == 1 else None)
    if 'B' in by and ('C' in by or 'E' in by):
        others = {by.get('C'), by.get('E')} - {mid}
        return by['B'], (others.pop() if len(others) == 1 else None)
    nets = set(part.nets) - {mid}
    if len(nets) != 2:
        return None, None
    a, c = sorted(nets)
    pa = a in b.g or a in b.r.rails or b.r.caps_to.get(a) or a in b.r.switch_nodes
    pc = c in b.g or c in b.r.rails or b.r.caps_to.get(c) or c in b.r.switch_nodes
    if pa and not pc:
        return c, a
    if pc and not pa:
        return a, c
    return None, None


def _drives_fet_on(b: _B, ic: str, net: str) -> bool:
    """Whether `ic` drives the gate of a discrete transistor that has another terminal on `net`."""
    for p in b.nl.pins(net):
        if b.k(p.ref) != 'transistor':
            continue
        gate, _ = fet_terminals(b, p.ref, net)
        if gate and any(q.ref == ic or (b.k(q.ref) == 'resistor' and len(b.nl.parts[q.ref].nets) == 2 and ic in _gate_drivers(b, gate, q.ref))
                        for q in b.nl.pins(gate)):
            return True
    return False


def _gate_drivers(b: _B, gate: str, r: str) -> list:
    """ICs that drive a FET's gate net through the resistor r. Not across a gate pull-up or pull-down: on its far side is
    a supply or ground, whose ICs drive nothing here."""
    o = b.nl.other_net(b.nl.parts[r], gate)
    if not o or o in b.g or o in b.r.rails:
        return []
    return [x.ref for x in b.nl.pins(o) if b.k(x.ref) in ('ic', 'module')]


def _inductor_current(part: Part) -> float | None:
    """The inductor's current rating from its value and fields (haslam.circuit.values.current_rating)."""
    return V.current_rating(part.value, *part.fields.values())


def _table(text, table):
    for pat, *vals in table:
        if re.search(pat, text, re.I):
            return pat, vals
    return None, None


# =============================================================================== commutation cells
def loops_of(cell):
    """A commutation cell's hot loops as [(loop_id, members, ret, gnd, sw)]: today the single legacy loop (`loop`,
    `ret`, `gnd`, `sw`). The one place a multi-loop cell schema (`loops: [...]`) is to be read, so that readers of a
    loop's members and return (the cells stage, the recheck) need not change with it."""
    return [("main", cell.get("loop") or [], cell.get("ret") or cell.get("gnd"), cell.get("gnd"), cell.get("sw"))]


def commutation_cells(b: _B) -> list:
    cells = []
    used_sw = set()
    sw = b.r.switch_nodes
    # ---------------------------------------------------------------- inductor-based converters
    by_ind = {}
    for net, d in sw.items():
        if d['kind'] == 'inductor':
            for L in d['inductors']:
                by_ind.setdefault(L, []).append(net)
    for L, swnets in sorted(by_ind.items(), key=lambda t: _refkey(t[0])):
        lpart = b.nl.parts[L]
        t = b.two(L)
        if not t:
            continue
        if len(swnets) >= 2:          # both ends switched: 4-switch buck-boost
            ext = cells_flag("HASLAM_CELLS_EXTBB")
            # with external-FET buck-boosts recognised, legs of discrete FETs are theirs even when the controller's
            # pins are named (it was read as an integrated 4-switch, its loop through the controller's pins)
            bb = _buck_boost_ext(b, L, swnets) if ext else []
            if not bb:
                bb = _buck_boost(b, L, swnets)
            cells += bb
            used_sw |= set(swnets)
            continue
        swn = swnets[0]
        other = t[0] if t[1] == swn else t[1]
        far = sw.get(other) or {}
        far_hb = far.get('of') if far.get('kind', '').endswith('_via_shunt') else other if far.get('kind') == 'half_bridge' \
            else None
        if far_hb and (sw.get(far_hb) or {}).get('kind') == 'half_bridge' and cells_flag("HASLAM_CELLS_EXTBB"):
            # the inductor's far end is the other half-bridge's switch node, directly or through an in-line sense
            # resistor (LT8705A's inductor-current shunt): a 4-switch buck-boost with external FETs
            bb = _buck_boost_ext(b, L, [swn, far_hb])
            if bb:
                cells += bb
                used_sw |= {swn, far_hb, other}
                continue
        c = _inverting(b, L, lpart, swn, other) if sw[swn].get('inverting') else _converter(b, L, lpart, swn, other)
        if c:
            cells.append(c)
            used_sw.add(swn)
    # ---------------------------------------------------------------- discrete half-bridges, grouped into bridges
    legs = []
    for net, d in sw.items():
        if d['kind'] != 'half_bridge' or net in used_sw:
            continue
        leg = _half_bridge_leg(b, net, d)
        if leg:
            legs.append(leg)
    by_rail = defaultdict(list)
    for leg in legs:
        by_rail[leg['rail']].append(leg)
    for rail, ls in by_rail.items():
        n = len(ls)
        for i, leg in enumerate(sorted(ls, key=lambda x: x['sw'])):
            leg['bridge'] = {'legs': n, 'type': {1: 'half_bridge', 2: 'full_bridge', 3: 'three_phase'}.get(n, f'{n}_legs'),
                             'sw_nets': [x['sw'] for x in ls]}
            cells.append(leg)
    # ---------------------------------------------------------------- integrated bridges (motor drivers, class D)
    by_ic = defaultdict(list)
    for net, d in sw.items():
        if d['kind'] == 'bridge_output':
            by_ic[d['ic']].append(net)
    for ic, outs in sorted(by_ic.items(), key=lambda t: _refkey(t[0])):
        if b.sub(ic) in SWITCHER_SUBS and any(c.get('controller') == ic for c in cells):
            continue                    # its converter is already a cell: another switch-named net is that stage's
        c = _integrated_bridge(b, ic, sorted(outs))
        if c:
            cells.append(c)
    # ---------------------------------------------------------------- regulator modules with the inductor inside
    covered = {c.get('controller') for c in cells}
    for ref, pr in b.r.parts.items():
        if pr.kind in ('ic', 'module') and pr.subtype == 'regulator_module' and ref not in covered:
            c = _module_cell(b, ref)
            if c:
                cells.append(c)
    cellid.distinguish(cells)
    for c in cells:
        _cell_members(b, c)
    return cells


def _cell_members(b: _B, c):
    """Second-step members of a cell: the bootstrap capacitor (directly or through a resistor), charge-pump
    capacitors of a bridge or gate driver, and RC snubbers on the switch node."""
    sws = c.get('sw_nets') or ([c['sw']] if c.get('sw') else [])
    ctrl = c.get('controller')
    boot, boot_r = None, None
    for swn in sws:
        boot, boot_r = _bootstrap(b, ctrl, swn)
        if boot:
            break
    c['bootstrap_cap'], c['bootstrap_r'] = boot, boot_r
    c['charge_pump_caps'] = _charge_pump_caps(b, ctrl, c.get('rail')) if ctrl else []
    sn = []
    for swn in sws:
        sn += [x for x in _snubbers(b, swn, c.get('gnd'), c.get('rail')) if x not in sn]
    c['snubbers'] = sn
    c.setdefault('series_shunt', [])


def _series_shunt(b: _B, ctrl, rail, avoid):
    """Low-ohm resistors from `rail` to a net that only the controller, the shunts and filter parts touch:
    the switch current enters the controller through them. -> (shunts, net, controller pins on it)."""
    found = defaultdict(list)
    for p in b.nl.pins(rail):
        if b.k(p.ref) != 'resistor' or len(b.nl.parts[p.ref].nets) != 2:
            continue
        part = b.nl.parts[p.ref]
        o = b.nl.other_net(part, rail)
        ohm = V.resistance(part.value)
        if o is None or o in avoid or o in b.g or o == rail:
            continue
        if (ohm is not None and 0 < ohm <= 0.2) or b.r.parts[p.ref].subtype == 'shunt':
            found[o].append(p.ref)
    for n, shunts in sorted(found.items()):
        cp = sorted({q.number for q in b.nl.pins(n) if q.ref == ctrl}, key=_natkey)
        others = {q.ref for q in b.nl.pins(n)} - set(shunts) - {ctrl}
        if cp and all(b.k(x) in ('capacitor', 'resistor', 'test_point') for x in others):
            return sorted(shunts, key=_refkey), n, cp
    return [], None, []


def _bootstrap(b: _B, ctrl, swn):
    """(capacitor, resistor) from the switch node to the controller's bootstrap pin (BST/BOOT/CB/HB/VB, or an
    unnamed pin), directly or through a resistor of 100 ohm or less (slowed turn-on)."""
    if not ctrl or swn not in b.nl.nets:
        return None, None
    pins = {}
    for p in b.nl.parts[ctrl].active_pins():
        pins.setdefault(p.net, []).append(p)

    def boot_pin(net):
        ps = pins.get(net) or []
        return any(BOOT_PIN.match(p.fn) or unnamed(p) or p.fn == p.number for p in ps) and \
            not any(PWR_PIN.match(p.fn) or FB_PIN.match(p.fn) for p in ps)
    for q in sorted(b.nl.pins(swn), key=lambda x: _refkey(x.ref)):
        if b.k(q.ref) != 'capacitor' or len(b.nl.parts[q.ref].nets) != 2:
            continue
        x = b.nl.other_net(b.nl.parts[q.ref], swn)
        if x is None or x in b.g or x in b.r.rails:
            continue
        if boot_pin(x):
            return q.ref, None
        for r in b.nl.pins(x):
            if b.k(r.ref) != 'resistor' or len(b.nl.parts[r.ref].nets) != 2:
                continue
            y = b.nl.other_net(b.nl.parts[r.ref], x)
            ohm = V.resistance(b.nl.parts[r.ref].value)
            if y and boot_pin(y) and ohm is not None and ohm <= 100:
                return q.ref, r.ref
    return None, None


def _charge_pump_caps(b: _B, ic, rail):
    """Capacitors on a driver's charge-pump pins: flying (pin to pin) and storage (VCP to the supply or ground)."""
    part = b.nl.parts[ic]
    cp_nets = {p.net for p in part.active_pins() if CP_PIN.match(p.fn)}
    ic_supply = {p.net for p in part.active_pins() if p.net in b.r.rails}
    out = []
    for n in sorted(cp_nets):
        for q in b.nl.pins(n):
            if b.k(q.ref) != 'capacitor' or q.ref in out or len(b.nl.parts[q.ref].nets) != 2:
                continue
            o = b.nl.other_net(b.nl.parts[q.ref], n)
            if o in cp_nets or o == rail or o in b.g or o in ic_supply:
                out.append(q.ref)
    return sorted(out, key=_refkey)


def _snubbers(b: _B, swn, gnd, rail):
    """RC snubbers from the switch node to ground or to the input rail: [resistor, capacitor] pairs whose
    middle net carries nothing else."""
    out = []
    for q in b.nl.pins(swn):
        k = b.k(q.ref)
        if k not in ('resistor', 'capacitor') or len(b.nl.parts[q.ref].nets) != 2:
            continue
        m = b.nl.other_net(b.nl.parts[q.ref], swn)
        if m is None or m in b.g or m in b.r.rails or m == swn:
            continue
        others = {x.ref for x in b.nl.pins(m)} - {q.ref}
        if len(others) != 1:
            continue
        x = next(iter(others))
        if {k, b.k(x)} != {'resistor', 'capacitor'} or len(b.nl.parts[x].nets) != 2:
            continue
        o = b.nl.other_net(b.nl.parts[x], m)
        if o in b.g or (rail and o == rail):
            out.append([q.ref, x] if k == 'resistor' else [x, q.ref])
    return out


def _vin_pins(b: _B, ic: str, exclude: set, suffix: str = '', token: str = ''):
    """Supply-input pins of a controller (VIN, PVIN, VCC, VDDSMPS, VREG_VIN ...) on non-ground nets not in
    `exclude`; pins sharing the switch pin's channel suffix or token (SMPS, VREG) first. Without a named
    input pin, the controller's pins on decoupled rails stand in (libraries without pin names)."""
    part = b.nl.parts[ic]
    named = re.compile(r'^P?VIN\w*|^VIN\d?$|^PVIN\w*|^VS$|^VCC$|^VM$|^VBAT$|^VSYS$|^AVIN$|^VDD_?SMPS|^VREG_?(VIN|IN)|^VIN_?SMPS|'
                       r'^VDD_?(DCDC|BUCK|REG)|^(DCDC|BUCK|SMPS)_?(VIN|IN|VDD)')
    pins = [p for p in part.active_pins() if p.net not in b.g and p.net not in exclude and (IN_PIN.match(p.fn) or named.match(p.fn))]
    # a charger with an input (blocking) FET: VBUS -> Q1 -> PMID -> high-side switch; the commutation loop closes through
    # the PMID capacitor, so a decoupled PMID pin is the switch's input (bq2560x, bq25306 ...)
    pmid = [p for p in part.active_pins() if re.match(r'^PMID\w*$', p.fn or '', re.I) and p.net not in b.g
            and p.net not in exclude and b.r.caps_to.get(p.net)]
    if pmid:
        return pmid
    pins = [p for p in pins if b.r.sem(p) != 'supply_out'] or pins       # a PMIC's VSYS output on the same net
    if suffix:
        same = [p for p in pins if p.fn.endswith(suffix)]
        pins = same or pins
    if token:
        same = [p for p in pins if token in p.fn]
        pins = same or pins
    if not pins:
        # no named input: the controller's power_in pins on decoupled rails it does not itself feed
        # a decoupled net the controller does not itself feed, rail or not: a numbered input net (`Net-(F1-Pad2)`) of a
        # pad-number-only board is not a rail by name (name-audit gate 3). An input may carry an enable/UVLO divider.
        # One cap is enough when another power part shares the net; a pin whose net is only the controller and one
        # cap (soft-start, internal LDO, compensation) is not an input.
        # one input cap is enough on a net a FET/diode/connector also sits on, unless the controller senses that net
        # through a divider (its output) or has a pin on its inductor's far end (a boost: that far end is the input,
        # and a decoupled net the controller drives, like a synchronous boost's VOUT, also feeds loads)
        far = {o for sw, d in b.r.switch_nodes.items() if sw in part.nets for L in d.get('inductors', [])
               for o in [b.nl.other_net(b.nl.parts[L], sw)] if o and o not in b.g}
        one_cap_ok = not any(p.net in far for p in part.active_pins())
        pins = [p for p in part.active_pins() if p.net not in b.g and p.net not in exclude
                and (p.net in b.r.rails or len(b.r.caps_to.get(p.net, ())) >= 2 or b.r.sem(p) == 'supply'
                     or (one_cap_ok and _feeds_load(b, p.net, ic) and not _senses_output(b, ic, p.net)))
                and b.r.caps_to.get(p.net) and not FB_PIN.match(p.fn) and not EN_PIN.match(p.fn) and not _downstream_of(b, p.net, ic)]
        top = _most_pins(p.net for p in pins)
        if top and b.sub(ic) in SWITCHER_SUBS and not any(p.fn and p.fn != p.number for p in part.active_pins()):
            # no pin names at all: the input is the net the converter gives most pins to (an AXP209's IPS, a
            # SOT-23's input with its enable tied to it)
            pins = [p for p in pins if p.net == top]
        if any(b.r.sem(p) == 'supply' for p in pins):
            pins = [p for p in pins if b.r.sem(p) == 'supply']
    # rank: named PVIN/VIN first, then nets with capacitors
    # a net the controller senses through a divider (its feedback, or an enable/UVLO divider) ranks after one it does
    # not: a boost's own output is never its input, a module's only input may carry an enable divider
    # a bias pin (VCC, AVIN, VDD: the control circuit's supply, often the IC's own internal regulator's capacitor) ranks
    # after the pin the switch draws from; and a net that feeds nothing but the IC is that regulator's, not an input
    pins.sort(key=lambda p: (not re.match(r'^P?VIN', p.fn), BIAS_PIN.match(p.fn or '') is not None,
                             not _feeds_load(b, p.net, ic) and not _source_on(b, p.net), _senses_output(b, ic, p.net),
                             -len(b.r.caps_to.get(p.net, ())), _natkey(p.number)))
    return pins


def _most_pins(nets):
    """The net that occurs most often in `nets` (one per pin), when it is alone in that and has two pins or more."""
    cnt = defaultdict(int)
    for n in nets:
        cnt[n] += 1
    best = sorted(cnt.values(), reverse=True)
    if not best or best[0] < 2 or best[1:2] == best[:1]:
        return None
    return max(cnt, key=cnt.get)


BIAS_PIN = re.compile(r'^(A?VCC|AVIN|A?VDD|VL|VDRV|V?BIAS|INTVCC|VREG)$', re.I)


def _source_on(b: _B, net) -> bool:
    """Whether a connector, a battery or another part's output is on `net`."""
    return any(b.k(p.ref) in ('connector', 'battery') or b.r.sem(p) == 'supply_out' for p in b.nl.pins(net))


def _senses_output(b: _B, ic: str, net: str) -> bool:
    """Whether the controller regulates `net`: it senses it through a divider at a feedback pin, by the pin's name, or,
    of a switching regulator without pin names, at any pin. A divider at an enable, an undervoltage lockout or an ADC pin hangs on
    a net the part watches (its input, a battery), not on its output."""
    p = _divider_tap(b, ic, net)
    if p is None:
        return False
    if not unnamed(p) and p.fn != p.number:
        return bool(FB_PIN.match(p.fn))
    return b.sub(ic) == 'regulator_switching'       # (a PMIC or charger senses other nets so too)


def _divider_tap(b: _B, ic: str, net: str):
    """The controller pin that senses `net` through a resistive divider, or None: a resistor from `net` to a tap net
    that holds a pin of `ic` and a resistor (or a resistor chain) to ground, and nothing but resistors, capacitors and
    `ic` (a feedback network). Topology only: the pins' names are not read."""
    for p in b.nl.pins(net):
        if b.k(p.ref) != 'resistor' or len(b.nl.parts[p.ref].nets) != 2:
            continue
        tap = b.nl.other_net(b.nl.parts[p.ref], net)
        if not tap or tap in b.g or tap == net:
            continue
        pins = b.nl.pins(tap)
        mine = [q for q in pins if q.ref == ic]
        others = [q for q in pins if q.ref not in (ic, p.ref)]
        if not mine or any(b.k(q.ref) not in ('resistor', 'capacitor') for q in others):
            continue
        for q in others:
            if b.k(q.ref) != 'resistor':
                continue
            far = b.nl.other_net(b.nl.parts[q.ref], tap)
            if far in b.g or (far and any(b.k(x.ref) == 'resistor' and b.nl.other_net(b.nl.parts[x.ref], far) in b.g
                                          for x in b.nl.pins(far) if x.ref != q.ref)):
                return mine[0]
    return None


def _feeds_load(b: _B, net, ic) -> bool:
    """Whether `net` powers a part other than `ic`: an IC or module, a power connector, a transistor, an inductor or a
    diode; capacitors, resistors (a divider), test points and RF probe connectors do not count."""
    for q in b.nl.pins(net):
        if q.ref == ic:
            continue
        k, sub = b.k(q.ref), b.sub(q.ref)
        if k in ('capacitor', 'resistor') or sub in ('test_point', 'rf', 'mounting_hole'):
            continue
        if k in ('ic', 'module', 'connector', 'transistor', 'inductor', 'diode', 'ferrite', 'fuse'):
            return True
    return False


def _out_pins(b: _B, ic: str, exclude: set, in_nets=()):
    """Output pins of a converter controller, by what they do, not only by name: a pin is an output when its name says
    so (OUT_PIN), or its electrical type is power_out, or its inferred role is supply_out, or, with no such pin, the
    controller senses its net through a feedback divider (_divider_tap) and the net carries capacitors to ground or is
    the far end of the controller's inductor (_downstream_of). A net that holds only the controller and capacitors is
    never an output (an internal regulator's VCAP). Pad-number-only libraries (Eagle and Altium imports,
    obd-solar FRICTION #45's PVOUT) are recognised by the last rule. Ranked: stated (name, type, role) before inferred;
    then more capacitors."""
    part = b.nl.parts[ic]
    # an output powers something: a net that holds only the controller, capacitors, its divider and probe points is the
    # IC's own internal regulator (an MCU's VCAP/VCORE, typed power_out; azonenberg-dumptruck's STM32H735), not the
    # converter's output
    # a net with an inductor on it is a switch node (a second stage's, e.g. the nRF52840's DCC), not an output
    base = [p for p in part.active_pins() if p.net and p.net not in b.g and p.net not in exclude and p.net not in in_nets]
    # a pin its name calls an output is one (as before this finder); the type, role and topology readings must also
    # pass the load tests (a VCAP or a second stage's switch pin is typed power_out)
    named = [p for p in base if OUT_PIN.match(p.fn)]
    cand = [p for p in base if p.net not in b.r.switch_nodes and not any(b.k(q.ref) == 'inductor' for q in b.nl.pins(p.net))
            and _feeds_load(b, p.net, ic)]
    stated = named or [p for p in cand if p.ptype == 'power_out' or b.r.sem(p) == 'supply_out']
    pins = stated
    # the divider fallback is a regulator's feedback: only for a regulator or an IC of no known kind (a pad-number-only
    # part with no recognised part number); an MCU's, FPGA's or memory's strap or ADC divider is not one
    if not pins and (b.sub(ic) in SWITCHER_SUBS + REGULATOR_SUBS or b.sub(ic) in (None, '', 'unknown')):
        seen = set()
        for p in cand:
            if p.net in seen:
                continue
            seen.add(p.net)
            if _divider_tap(b, ic, p.net) is not None and (b.r.caps_to.get(p.net) or _downstream_of(b, p.net, ic)):
                pins.append(p)
    pins.sort(key=lambda p: (not OUT_PIN.match(p.fn), -len(b.r.caps_to.get(p.net, ())), _natkey(p.number)))
    return pins


def _delivers(b: _B, ic: str, exclude: set):
    """The net a step-up converter delivers to, where its pins' names say no output (a charger's SYS or SNS): of the
    decoupled nets on the pins whose names are not read (and are no internal supply's, REGN), the one with the most capacitance to ground, for the
    output capacitor carries the load while the inductor charges. None where two are alike."""
    farads = {}
    for p in b.nl.parts[ic].active_pins():
        if p.fn and p.fn != p.number and not pin_read(p.fn) and not control_pin(p.fn) and not internal_supply(p.fn) and not _FEED_PIN.match(p.fn) and p.net and p.net not in b.g and p.net not in exclude:
            farads[p.net] = sum(V.capacitance(b.nl.parts[c].value) or 0. for c, _ in b.r.caps_to.get(p.net, ()))
    best = sorted(farads.items(), key=lambda t: -t[1])
    return best[0][0] if best and best[0][1] > 0 and (len(best) == 1 or best[0][1] > best[1][1]) else None


def _downstream_of(b: _B, net, ic, depth=4) -> bool:
    """True when `net` is the far end of one of `ic`'s power inductors, or derives from one through series
    parts: the converter's own output, which cannot be its input. (A PMIC's VSYS output still feeds its bucks.)"""
    ic_nets = set(b.nl.parts[ic].nets)
    outs = {d_out for sw, d in b.r.switch_nodes.items() if sw in ic_nets
            for L in d.get('inductors', []) for d_out in [b.nl.other_net(b.nl.parts[L], sw)] if d_out}
    for _ in range(depth):
        if net in outs:
            return True
        nr = b.r.rails.get(net)
        src = (nr.attrs.get('source') if nr else None) or {}
        if src.get('via') == 'diode' and any(b.k(p.ref) in ('connector', 'battery') for p in b.nl.pins(net)):
            # a diode that can backfeed a net with its own power entry does not make it the converter's output
            # (an SY8089's +5V input, fed from a header, with a 3V3 -> 5V diode: the input was refused)
            return False
        net = src.get('upstream') if src.get('kind') == 'derived' else None
        if not net:
            return False
    return False


def _boost_return(b, ctrl, gnd, suffix):
    emitters = [p for p in b.nl.parts[ctrl].active_pins() if p.net == gnd and switch_emitter(p.fn)]
    return sorted({p.number for p in emitters or _gnd_pins(b, ctrl, suffix)}, key=_natkey)


def _gnd_pins(b: _B, ic: str, suffix: str = '', token: str = ''):
    part = b.nl.parts[ic]
    pins = [p for p in part.active_pins() if p.net in b.g]
    if token:
        tk = [p for p in pins if token in p.fn]
        if tk:
            return tk
    pg = [p for p in pins if re.match(r'^PGND', p.fn)]
    if suffix and pg:
        same = [p for p in pg if p.fn.endswith(suffix)]
        pg = same or pg
    if pg:
        return pg
    # exposed pad / GND pins: the ones named GND or EP, else all on the ground net
    gp = [p for p in pins if re.match(r'^(GND|EP|PAD|EPAD|THERMAL|VSS|E?PAD)\w*$', p.fn) or not p.fn or p.fn == p.number]
    return gp or pins


def integrated_t_sw(V_):
    """(t_sw ns, basis) of an integrated converter's switch edge by its bus voltage: class defaults, faster switches
    below 24 V (low-voltage integrated FETs) than above."""
    t_sw = 2.0 if abs(V_) <= 24 else 5.0
    return t_sw, f"t_sw = {t_sw:g} ns, class default for an integrated converter at {abs(V_):g} V"


# full-scale sine current into the loads a small class-D amplifier drives (4 to 8 ohm speakers), of its bridge's V peak
SPEAKER_OHM = (4.0, 8.0)
CORE_SUBS = ('mcu', 'rf', 'fpga')       # a part whose switch pin is the converter of its own core supply


def audio_bridge_current(V_):
    """(I, lo, hi, basis) of a class-D bridge on V_ volts: a sine at full scale is V / (sqrt(2) R) rms, into the 4 to 8
    ohm speakers these parts are specified for; its peak into 4 ohm bounds it above."""
    r_lo, r_hi = SPEAKER_OHM
    typ = abs(V_) / (math.sqrt(2) * math.sqrt(r_lo * r_hi))
    return typ, abs(V_) / (math.sqrt(2) * r_hi), abs(V_) / r_lo, \
        f"a full-scale sine from {abs(V_):g} V into a {r_lo:g}-{r_hi:g} ohm speaker"


def _core_current(b: _B, ctrl, tab):
    """(A, why) an MCU's, radio's or FPGA's own core converter carries: its supply current, from the parts library, else
    the transient class of its pin count (haslam.physics.priors.ic_current_prior)."""
    if 'I_supply_A' in tab:
        return tab['I_supply_A'][0], f"its supply current ({tab['I_supply_A'][3][:80]})"
    from haslam.physics.priors import ic_current_prior
    n = len(b.nl.parts[ctrl].active_pins())
    return ic_current_prior(n), f"the supply current class of an IC of {n} pins"


def _cell_ratings(b: _B, ctrl, L, kind, tab, text, vin_V, vout_V):
    """The current ratings that bound a converter's inductor current, as [(A of inductor current, basis)]: the
    inductor's own text, and the controller's: its rated output current from the parts library, else SWITCHER_TABLE's,
    else the switch current limit the library states (a bound on the same current). A boost's output rating is
    referred to its inductor through the duty (haslam.physics.converter) when both rails' volts are known."""
    from haslam.physics import converter as CV
    out = []
    ir = _inductor_current(b.nl.parts[L]) if L else None
    if ir:
        out.append((ir, f"the {ir:g} A rating in {L}'s value"))
    if ctrl:
        row = table_row(text)
        io, name = None, None
        rated = rated_output(part_number_text(b.nl.parts[ctrl]))
        if rated:
            io, name = rated[0], f"{b.nl.parts[ctrl].value or ctrl} ({rated[0]:.3g} A), {rated[3]}"
        elif 'I_out_max_A' in tab:
            io, name = tab['I_out_max_A'][0], f"{b.nl.parts[ctrl].value or ctrl} ({tab['I_out_max_A'][0]:g} A), parts library"
        elif row and row[2]:
            io, name = row[2], f"{b.nl.parts[ctrl].value or ctrl} ({row[2]:g} A), {row[5]}"
        if io:
            up = 1.0
            if kind == 'boost' and vin_V and vout_V and abs(vout_V) > abs(vin_V):
                up = CV.inductor_from_output('boost', 1.0, CV.duty('boost', vin_V, vout_V))
            out.append((io * up, f"rated output of {name}" + (f", {up:.2f} x it in the inductor" if up > 1.0 else '')))
        elif 'I_sw_max_A' in tab:
            v = tab['I_sw_max_A'][0]
            out.append((v, f"the switch current limit of {b.nl.parts[ctrl].value or ctrl}, {v:g} A, parts library"))
        elif row and row[3]:
            out.append((row[3], f"the switch current limit of {b.nl.parts[ctrl].value or ctrl}, {row[3]:g} A, {row[5]}"))
    return sorted(out, key=lambda x: x[0])


def _excite(b: _B, ctrl, L, V_, kind, external=False, vin_V=None, vout_V=None):
    """E5 estimates of the switched voltage, current and edge time, with their basis. external: the switches are
    discrete FETs that `ctrl` only drives, so its own output rating and edge say nothing of them."""
    from haslam.excite.beliefs import lookup
    basis = []
    text = b.nl.parts[ctrl].text() if ctrl else ''
    tab = lookup(text, value=part_number_text(b.nl.parts[ctrl])) if ctrl else {}
    sub = b.r.parts[ctrl].subtype if ctrl else None
    row = table_row(text) if ctrl else None
    f_sw, f_src = (tab['f_sw_Hz'][0], 'parts library') if 'f_sw_Hz' in tab else (row[1], row[5]) if row else (None, None)
    I_ = None
    # a regulator whose inductor was not found (a transformer, a fuse in series) is priced as a bridge on its input loop,
    # at its own rating
    converts = kind != 'half_bridge' or (sub in SWITCHER_SUBS and not external)
    ratings = _cell_ratings(b, ctrl, L, kind, tab, text, vin_V, vout_V) if converts else []
    if ctrl and sub in CORE_SUBS and kind == 'buck' and any(SW_PIN.match(p.fn) for p in b.nl.parts[ctrl].active_pins()):
        I_, why = _core_current(b, ctrl, tab)
        basis.append(f"I = {I_:g} A, {ctrl}'s own core converter: {why}")
    elif ratings:
        I_ = round(I_SHARE_TYP * ratings[0][0], 3)
        basis.append(f"I = {I_SHARE_TYP:g} x {ratings[0][1]}")
        if len(ratings) > 1:
            basis.append(f"the weakest of the stage's ratings: the {'controller' if 'rating in' in ratings[0][1] else 'inductor'} "
                         f"allows {ratings[1][0]:g} A")
    elif kind == 'half_bridge' and ctrl and not external:
        mv = table_row(text, MOTOR_TABLE)
        if mv:
            I_ = round(I_SHARE_TYP * mv[1], 3)
            basis.append(f"I = {I_SHARE_TYP:g} x rated output of {b.nl.parts[ctrl].value or ctrl} ({mv[1]:g} A), {mv[2]}")
        elif sub == 'audio_amp' and V_:
            I_, _, _, why = audio_bridge_current(V_)
            I_ = round(I_, 3)
            basis.append(f"I = {I_:g} A, {why}")
        elif sub == 'motor_driver':
            r = sorted(x[1] for x in MOTOR_TABLE)[len(MOTOR_TABLE) // 2]
            I_ = round(I_SHARE_TYP * r, 3)
            basis.append(f"I = {I_SHARE_TYP:g} x the median rating of an integrated motor driver ({r:g} A), {ctrl}'s own is not known")
    if I_ is None:
        I_ = {'buck': 1.0, 'boost': 0.5, 'half_bridge': 5.0}.get(kind, 1.0)
        basis.append(f"I = class default for {kind} ({I_:g} A), no rating found")
    if f_sw:
        basis.append(f"f_sw = {V.si(f_sw, 'Hz')} for {b.nl.parts[ctrl].value or ctrl} ({f_src})")
    if kind == 'half_bridge' and not external and sub in ('motor_driver', 'audio_amp'):
        t_sw = 50.0 if sub == 'motor_driver' else 5.0
        basis.append(f"t_sw = {t_sw:g} ns, class default for an integrated {sub}")
    elif kind == 'half_bridge':
        gan = ctrl and re.search(r'EPC|GaN|LMG', text)
        t_sw = 1.0 if gan else 15.0
        basis.append(f"t_sw = {t_sw:g} ns, class default for a {'GaN' if gan else 'discrete Si MOSFET'} half-bridge")
    elif V_ is not None:
        t_sw, why = integrated_t_sw(V_)
        basis.append(why)
    else:
        t_sw = None                    # by its bus voltage, once haslam.circuit.resolve has resolved that
    if V_ is None:
        basis.append('V unknown: the rail has no voltage in its name or part numbers')
    # the switch's absolute maximum from the curated part table (each entry cites its datasheet): the
    # overshoot criterion's V_abs (haslam.physics.criteria); the lowest stated value when it is a range
    V_abs = None
    if ctrl:
        vm = tab.get('v_sw_max_V')
        va = limits(text, part_number_text(b.nl.parts[ctrl])).get('vin_abs') if kind == 'buck' else None
        if vm:
            V_abs = vm[1]
            basis.append(f"V_abs = {V_abs:g} V, the switch's rating ({vm[3][:80]})")
        elif va and not external:
            # a step-down converter's switch pin swings between ground and its input: where its sheet gives no switch
            # rating of its own, the input's absolute maximum is the one it is rated by (30 of the 31 library bucks
            # that state both have them within 3 %)
            V_abs = va[0]
            basis.append(f"V_abs = {V_abs:g} V, the input's absolute maximum ({va[1]})")
    return {'V': V_, 'I': I_, 't_sw_ns': t_sw, 'f_sw_Hz': f_sw, 'V_abs': V_abs, 'basis': basis}


def _caps_with_p(b: _B, rail, gnd, owner, competitors=()):
    """Commutation-cap candidates on (rail, gnd) in preference order, with ownership probability:
    split by pin count when other consumers sit on the same rail."""
    caps = _hf_order(b.nl, b.caps_on(rail, gnd))
    if not caps:
        return [], {}
    n_comp = len(competitors)
    p = {}
    for c in caps:
        aff = _affinity(b, c, owner)
        others = sum(math.exp(_affinity(b, c, o)) for o in competitors)
        p[c] = round(math.exp(aff) / (math.exp(aff) + others), 3) if n_comp else 1.0
    order = {c: i for i, c in enumerate(caps)}
    caps = sorted(caps, key=lambda c: (-p[c], order[c]))
    return caps, p


def _affinity(b: _B, cap, owner) -> float:
    """Schematic affinity of a capacitor to a part: same sheet, same reference block. Not positions."""
    a = 0.0
    pc, po = b.nl.parts[cap], b.nl.parts[owner]
    if pc.sheet and po.sheet and _multi_sheet(b):
        a += 2.0 if pc.sheet == po.sheet else -1.0
    if _blocks(b) and pc.number is not None and po.number is not None and pc.number >= 100 and po.number >= 100:
        a += 1.5 if pc.number // 100 == po.number // 100 else -0.5
    return a


def _multi_sheet(b: _B) -> bool:
    if not hasattr(b, '_ms'):
        b._ms = len({p.sheet for p in b.nl.parts.values() if p.sheet}) >= 2
    return b._ms


def _blocks(b: _B) -> bool:
    """True when references are numbered in per-sheet blocks of 100 (U301, C305 ...)."""
    if not hasattr(b, '_bl'):
        nums = [p.number for p in b.nl.parts.values() if p.number is not None and p.prefix in ('C', 'R', 'U')]
        b._bl = len(nums) >= 10 and sum(n >= 100 for n in nums) >= 0.7 * len(nums)
    return b._bl


def _consumers(b: _B, rail, exclude=()):
    """Parts that draw from a rail through power pins (for cap ownership)."""
    out = []
    for p in b.nl.pins(rail):
        if p.ref in exclude or p.ref in out:
            continue
        if b.k(p.ref) in LOAD_KINDS and b.r.sem(p) in ('supply', 'supply_out'):
            out.append(p.ref)
    return out


def _cell_ground(b: _B, ctrl, other_hint=None):
    if ctrl:
        gp = _gnd_pins(b, ctrl)
        if gp:
            cnt = defaultdict(int)
            for p in gp:
                cnt[p.net] += 1
            return max(cnt, key=cnt.get)
    return other_hint or b.r.gnd


def _floating_output(b: _B, ctrl, swn, other, diode):
    """Low-side buck with a sensed high-side shunt and a differential load.

    Its commutating devices look exactly like an asynchronous boost. Distinguish
    them by tracing both halves of the load circuit, independently of net names. A pad without a name counts by where it sits.
    """
    rect, bus = diode
    pins = list(b.nl.parts[ctrl].active_pins())
    feed = [p for p in pins if p.net == bus and (unnamed(p) or IN_PIN.match(p.fn))]
    if (not feed or other in b.g or b.nl.parts[rect].dnp or not b.caps_on(bus)
            or not any(p.net in b.g for p in pins) or any(p.net == other for p in pins)):
        return None
    taps = defaultdict(set)
    for p in b.nl.pins(bus):
        part = b.nl.parts[p.ref]
        if b.k(p.ref) != 'resistor' or part.dnp:
            continue
        out = b.nl.other_net(part, bus)
        if not out or out in b.g or out in (swn, other):
            continue
        ohms = V.resistance(part.value)
        if (ohms is not None and 0 < ohms <= 1) or b.sub(p.ref) == 'shunt':
            taps[out].add(p.ref)
    candidates = []
    for out, shunts in sorted(taps.items()):
        sense = [p for p in pins if p.net == out and (unnamed(p) or re.fullmatch(
            r'(?:I?SET|CS|ISENSE|SENSE|SNS|VSENSE|FB|ISNS)(?:N|P|[+-])?\d*', p.fn, re.I))]
        if not sense:
            continue
        across = {p.ref for p in b.nl.pins(other)
                  if out in b.nl.parts[p.ref].nets and not b.nl.parts[p.ref].dnp}
        caps = _hf_order(b.nl, [ref for ref in across if b.k(ref) == 'capacitor' and b.two(ref)])
        loads = {ref for ref in across if b.k(ref) in ('connector', 'jumper', 'led', 'unknown')
                 or b.sub(ref) == 'led'}
        if not caps or not loads:
            continue
        candidates.append(dict(vout=out, output_return=other, output_caps=caps, series_shunt=sorted(shunts, key=_refkey),
                               shunt_sense=dict(positive=bus, negative=out,
                                                positive_pads=sorted({p.number for p in feed}, key=_natkey),
                                                negative_pads=sorted({p.number for p in sense}, key=_natkey))))
    return candidates[0] if len(candidates) == 1 else None


# makers' number series of step-up and step-down converters (LMR6xxxx is TI's step-up series, other LMRs step down)
BOOST_PART = re.compile(r'boost|step.?up|TPS61|TLV61|MT3608|SX1308|LM2731|LM27313|LM2735|LT1373|LT8364|XL6009|MCP16[45]|AP3012|AP3015|ME21[08]8|LMR6|HT77', re.I)
BUCK_PART = re.compile(r'buck|step.?down|TPS5|TPS62|TLV62|LMR(?!6)\d|LM259|LM257|MP1584|MP2\d|AP63|AP62|AP3441|MT2492|SY8|XL4|TPSM|LMZ|MPM', re.I)


def _converter(b: _B, L, lpart, swn, other):
    nv = b.nl.nets[swn]
    evs = [ev('topology', f"power inductor {L} ({lpart.value}) between '{b.short(swn)}' and '{b.short(other)}'", MODERATE)]
    evs += [e for e in b.r.switch_nodes[swn]['evidence'] if e.weight > 0][:3]
    ics = sorted({p.ref for p in nv.pins if b.k(p.ref) in ('ic', 'module') and p.ref != L}, key=_refkey)
    sw_pins = [p for p in nv.pins if p.ref in ics and SW_PIN.match(p.fn)]
    ctrl = sw_pins[0].ref if sw_pins else (ics[0] if ics else None)
    fets = sorted({p.ref for p in nv.pins if b.k(p.ref) == 'transistor'}, key=_refkey)
    diodes = sorted({p.ref for p in nv.pins if b.k(p.ref) == 'diode' and b.sub(p.ref) not in ('tvs', 'esd_array', 'zener')}, key=_refkey)
    suffix = token = ''
    if sw_pins:
        m = re.search(r'(\d|[AB])$', sw_pins[0].fn)
        suffix = m.group(1) if m else ''
        mt = re.search(r'SMPS|VREG|DCDC|BUCK|BOOST', sw_pins[0].fn)
        token = mt.group(0) if mt else ''
    # gate driver/controller for external FETs
    if ctrl is None and fets:
        for q in fets:
            gate, _ = fet_terminals(b, q, swn)
            if gate:
                drv = [p.ref for p in b.nl.pins(gate) if b.k(p.ref) in ('ic', 'module')]
                if not drv:      # through a gate resistor
                    for p in b.nl.pins(gate):
                        if b.k(p.ref) == 'resistor':
                            drv += _gate_drivers(b, gate, p.ref)
                if drv:
                    ctrl = drv[0]
                    evs.append(ev('topology', f"{ctrl} drives the gate of {q}", WEAK))
                    break
    # ---- hypotheses
    hs = ls = None
    hs_rail = ls_ret = None
    for q in fets:
        gate, o = fet_terminals(b, q, swn)
        if o is None:
            continue
        if o in b.g or (o not in b.r.rails and any(b.k(p.ref) == 'resistor' and (V.resistance(b.nl.parts[p.ref].value) or 1) <= 0.2
                                                   for p in b.nl.pins(o))):
            ls, ls_ret = q, o
        elif o != other and (o in b.r.rails or b.r.caps_to.get(o)):
            hs, hs_rail = q, o
        elif o == other:
            hs, hs_rail = q, o      # sync boost: high-side FET to the output
    d_catch = d_boost = None
    for d in diodes:
        dpart = b.nl.parts[d]
        side = diode_side(dpart, swn)
        o = b.nl.other_net(dpart, swn)
        named = any(p.fn or p.number.upper() in ('A', 'K', 'C') for p in dpart.active_pins())
        if side == 'K' and o in b.g:
            d_catch = d
        elif o and o not in b.g and o != other and (side == 'A' or not named and b.r.caps_to.get(o)):
            # a library without pin names may number the anode 1; a diode between the switch node and a decoupled supply
            # is the boost's rectifier either way (the other direction would short that supply through the switch)
            d_boost = (d, o)
    vin_pins = _vin_pins(b, ctrl, {swn, other}, suffix, token) if ctrl else []
    if ctrl and not vin_pins and not any(p.fn for p in b.nl.parts[ctrl].active_pins()) and \
            b.sub(ctrl) in ('regulator_switching', 'regulator_module', 'pmic'):
        # a switcher with no pin names at all: its input is the net of most of its pins off the switch node, the
        # inductor's far end, ground and its bootstrap capacitor (an AP63205 with EN tied to VIN: two pins on it)
        boot = {n for n in b.nl.parts[ctrl].nets for p in b.nl.pins(n)
                if b.k(p.ref) == 'capacitor' and b.nl.other_net(b.nl.parts[p.ref], n) == swn}
        cnt = defaultdict(int)
        for p in b.nl.parts[ctrl].active_pins():
            if p.net and p.net not in b.g and p.net not in (swn, other) and p.net not in boot:
                cnt[p.net] += 1
        best = sorted(cnt.items(), key=lambda kv: (-kv[1], kv[0]))
        if best and (len(best) == 1 or best[0][1] > best[1][1]):
            vin_pins = [p for p in b.nl.parts[ctrl].active_pins() if p.net == best[0][0]]
    # the buck-or-boost vote keeps the output pin's name (a stated OUT_PIN); the function-based finder (_out_pins) only
    # supplies the rail of a converter the other evidence already makes a boost. KiCad's power_out type and the divider
    # fallback misread RF pins (CC1352P) and multi-rail PMICs (TPS65941, TPS65219) as boost outputs in the corpus scan.
    out_pins = [p for p in b.nl.parts[ctrl].active_pins() if OUT_PIN.match(p.fn) and p.net not in (swn,) and p.net not in b.g] if ctrl else []
    if ctrl and not out_pins:
        # a dual-rail IC's positive output (TPS6513x VPOS beside its SWP boost)
        out_pins = [p for p in b.nl.parts[ctrl].active_pins() if re.match(r'^(VPOS|VOUTP|OUTP)$', p.fn or '', re.I)
                    and p.net not in (swn,) and p.net not in b.g]
    named_in = re.compile(r'^(P?VIN\w*|AVIN|PVIN\w*|VIN_?\w*)$', re.I)
    if ctrl and vin_pins and not any(named_in.match(p.fn or '') or IN_PIN.match(p.fn or '') for p in vin_pins) and \
            any(p.net == other and named_in.match(p.fn or '') for p in b.nl.parts[ctrl].active_pins()):
        # the IC's named input (PVIN, AVIN) sits on the inductor's far end: a pin standing in for an input elsewhere
        # (its VPOS output on a decoupled rail) is no input (tangara's TPS65133 boost half read as a buck)
        vin_pins = []
    # a multi-channel IC (a PMIC's SW1/SW2): an output pin of another channel says nothing of this one, and this
    # channel's own output pin (VOUT1 beside SW1) on the inductor's far end says the far end is its output (a buck):
    # an I/O supply pin there (VDDIO from +1V8) is then that output's load, not the converter's input
    if suffix:
        own_out = [p for p in out_pins if p.fn.endswith(suffix)]
        out_pins = own_out
    else:
        own_out = []
    ctrl_in_on_other = ctrl and not any(p.net == other for p in own_out) and \
        any(p.net == other and b.r.sem(p) == 'supply' and not SW_PIN.match(p.fn) for p in b.nl.parts[ctrl].active_pins())
    sb, eb, sbo, ebo = 0.0, [], 0.0, []
    # what the part is, by its data sheet's title in the parts library, else by its maker's number series
    txt = kind_words(b.nl.parts[ctrl]) if ctrl else ''
    number = part_number_text(b.nl.parts[ctrl]) if ctrl else ''
    tops = limits(number if b.nl.parts[ctrl].filed else txt, number).get('topologies', frozenset()) if ctrl else frozenset()
    by_sheet = bool(tops) and ('buck' in tops) != ('boost' in tops) and 'buck-boost' not in tops
    is_boost, is_buck = ('boost' in tops, 'buck' in tops) if by_sheet else (bool(BOOST_PART.search(txt)), bool(BUCK_PART.search(txt)))
    # a pin without a name is taken for the input, and a divider on one for the feedback, because of the nets they sit
    # on. A boost's output pin sits on a decoupled net too, and so does the lockout divider on its input: such a
    # reading is a guess, and says nothing where the part itself says what it is (a TPS61202 read as a buck into its battery)
    part_says = is_boost != is_buck
    stated = lambda p: bool(p is not None and not unnamed(p) and p.fn != p.number)
    if vin_pins and (stated(vin_pins[0]) or not part_says):
        sb += 2.0
        eb.append(ev('pinfunction', f"{ctrl} input pin {vin_pins[0].label} on '{b.short(vin_pins[0].net)}' (not the inductor's far end)", 2.0))
    if hs and hs_rail != other:
        sb += 2.5
        eb.append(ev('topology', f"high-side switch {hs} from '{b.short(hs_rail)}' to the switch node", 2.5))
    if d_catch:
        sb += 2.0
        eb.append(ev('topology', f"catch diode {d_catch}: cathode on the switch node, anode on ground", 2.0))
    if b.r.caps_to.get(other):
        sb += 0.5
        eb.append(ev('topology', f"{len(b.r.caps_to[other])} capacitor(s) on the far end (output)", 0.5))
    if any(p.net == other for p in own_out):
        sb += 2.0
        eb.append(ev('pinfunction', f"{ctrl}'s own channel output {own_out[0].label} on the inductor's far end", 2.0))
    if d_boost:
        sbo += 3.0
        ebo.append(ev('topology', f"rectifier {d_boost[0]}: anode on the switch node, cathode on '{b.short(d_boost[1])}'", 3.0))
    if ctrl_in_on_other:
        sbo += 2.0
        ebo.append(ev('pinfunction', f"{ctrl} supply pin on the inductor's far end '{b.short(other)}' (inductor fed from the input)", 2.0))
    if out_pins and any(p.net != other for p in out_pins) and ctrl and b.sub(ctrl) != 'regulator_linear':
        sbo += 1.5
        ebo.append(ev('pinfunction', f"{ctrl} output pin {out_pins[0].label} on another net", 1.5))
    if ls and not hs and not d_catch:
        sbo += 1.5
        ebo.append(ev('topology', f"low-side switch {ls} only", 1.5))
    if ctrl:
        # what the controller regulates: the net its feedback divider hangs on is its output, which has a capacitor to ground (the
        # divider of a TPS63710 hangs on its reference pin)
        reg = sorted({n for n in b.nl.parts[ctrl].nets | {other} | ({d_boost[1]} if d_boost else set())
                      if n not in b.g and n != swn and (b.r.caps_to.get(n) or not any(map(by_record, b.nl.parts[ctrl].pins))) and _senses_output(b, ctrl, n)})
        if part_says:
            reg = [n for n in reg if stated(_divider_tap(b, ctrl, n))]
        if reg == [other]:
            sb += 3.0
            eb.append(ev('topology', f"{ctrl}'s feedback divider senses the inductor's far end '{b.short(other)}'", 3.0))
        elif reg and other not in reg and b.nl.parts[ctrl].pins_on(other) and \
                sum(ctrl in {p.ref for p in b.nl.pins(n)} for n, d in b.r.switch_nodes.items() if d.get('kind') == 'inductor') == 1:
            sbo += 3.0
            ebo.append(ev('topology', f"{ctrl}'s feedback divider senses '{b.short(reg[0])}', not the inductor's far end", 3.0))
    w, src = (3.0, 'parts library') if by_sheet else (1.5, 'by its part number')
    if is_buck:
        sb += w
        eb.append(ev('table', f"{ctrl} ({b.nl.parts[ctrl].value}) is a step-down converter ({src})", w))
    if is_boost:
        sbo += w
        ebo.append(ev('table', f"{ctrl} ({b.nl.parts[ctrl].value}) is a step-up converter ({src})", w))
    if sb == 0 and sbo == 0:
        return None
    floating = (_floating_output(b, ctrl, swn, other, d_boost)
                if ctrl and d_boost and not fets and not d_catch and len(diodes) == 1 else None)
    # Select the physical loop first. A floating buck uses the same pad
    # sequence as a boost, but the diode cathode is on the input bus.
    kind = 'boost' if floating or sb < sbo else 'buck'
    # a converter commutates: its inductor's current needs a switched way in from the input and a way on when that
    # switch opens. A controller with a pin on the switch node may hold either inside; without one, a buck needs a
    # switch from a supply net to the node (the high side) and a boost a switch to ground and a rectifier out of the
    # node. A low-side FET driven from a GPIO into an inductor (n1kdo's 2N7000 pulling a choked open-drain line)
    # has no input path at all: read as a buck from the GPIO's MCU, its high side had no pad and the DC plan's
    # current balanced nowhere. Such a part is a switched inductive load, not a converter
    on_sw = bool(ctrl) and any(p.net == swn for p in b.nl.parts[ctrl].active_pins())
    feed_sw = bool(hs) or any(o is not None and o not in b.g and o != other and q != ls
                              for q in fets for o in [fet_terminals(b, q, swn)[1]])
    rect_out = bool(d_boost) or (bool(hs) and bool(ls)) or any(
        diode_side(b.nl.parts[d], swn) == 'A' and b.nl.other_net(b.nl.parts[d], swn) not in b.g for d in diodes)
    # the current must also have a way on when the high side opens: without a controller's own switch, a low side or a
    # diode on the node (a 2N2222 amplifier into its tuned load is not a buck)
    can = {'buck': on_sw or (feed_sw and (bool(ls) or bool(diodes) or len(fets) > 1)), 'boost': on_sw or ((bool(ls) or bool(fets)) and rect_out)}
    if not can[kind]:
        alt = 'boost' if kind == 'buck' else 'buck'
        if not can[alt]:
            return None
        evs.append(ev('topology', f"no {kind} commutation path at '{b.short(swn)}' (no switch "
                                  f"{'from the input' if kind == 'buck' else 'and rectifier'}): read as a {alt}", MODERATE))
        kind = alt
    margin = abs(sb - sbo)
    if floating:
        sense = floating['shunt_sense']
        evs.append(ev('topology', f"{d_boost[0]} returns to {ctrl} input '{sense['positive']}', "
                                  f"{', '.join(floating['series_shunt'])} sensed at {ctrl} pads "
                                  f"{sense['positive_pads']} and {sense['negative_pads']}, "
                                  f"load and {floating['output_caps'][0]} across '{sense['negative']}' and "
                                  f"inductor return '{other}' form a floating buck", STRONG))
    else:
        evs += eb if kind == 'buck' else ebo
    if not floating and margin < 1.0:
        evs.append(ev('derived', f"buck {sb:g} vs boost {sbo:g}: topology ambiguous", -1.5))
    if kind == 'buck':
        # an external high-side FET switches its own drain's net: that net is the input, whatever net a pin of the
        # controller names (a charger's VAC, a controller's VIN sense or supply ahead of a blocking FET or a filter)
        rail = hs_rail if hs and hs_rail != other else vin_pins[0].net if vin_pins else hs_rail
        out = other
    else:
        rail = d_boost[1] if d_boost else (next((p.net for p in out_pins if p.net != other), None)
                                           or (hs_rail if hs_rail and hs_rail != other else None)
                                           or (_delivers(b, ctrl, {swn, other}) if ctrl and by_sheet else None)
                                           or (next((p.net for p in _out_pins(b, ctrl, {swn, other})), None) if ctrl else None)
                                           # no pin named: the decoupled net it is on besides its input's is its output
                                           or (vin_pins[0].net if vin_pins and not stated(vin_pins[0]) else None))
        out = rail
    if rail is None:
        return None
    gnd = _cell_ground(b, ctrl, ls_ret if ls_ret in b.g else None)
    if ls_ret and ls_ret not in b.g:       # low-side through a shunt: the shunt's ground
        for p in b.nl.pins(ls_ret):
            if b.k(p.ref) == 'resistor':
                o2 = b.nl.other_net(b.nl.parts[p.ref], ls_ret)
                if o2 in b.g:
                    gnd = o2
    excl = {ctrl} if ctrl else set()
    comp = [x for x in _consumers(b, rail, exclude=excl | {L}) if x != ctrl]
    caps, cp = _caps_with_p(b, rail, gnd, ctrl or L, comp)
    if not caps:
        evs.append(ev('topology', f"no capacitor from '{b.short(rail)}' to ground: no commutation capacitor found", -2.0))
    hf = caps[0] if caps else None
    loop = []
    if hf:
        loop.append([hf, b.cap_pad(hf, rail)])
    series_shunt = []
    if kind == 'buck':
        if hs and hs_rail != other:
            loop += [[hs, b.pad_sel(hs, rail)], [hs, b.pad_sel(hs, swn)]]
        elif ctrl:
            series_shunt, sn, sn_pins = _series_shunt(b, ctrl, rail, {swn, other})
            if series_shunt:
                # the switch current enters the controller through an input shunt (TX4138 ILIM, MC34063 Rsc)
                sh = series_shunt[0]
                loop += [[sh, b.pad_sel(sh, rail)], [sh, b.pad_sel(sh, sn)], [ctrl, sn_pins]]
                evs.append(ev('topology', f"input shunt {', '.join(series_shunt)} from '{b.short(rail)}' into {ctrl} "
                                          f"(pins {', '.join(sn_pins)}): inside the switch current path", MODERATE))
            else:
                loop.append([ctrl, [p.number for p in vin_pins if p.net == rail] or b.supply_pads(ctrl, rail)])
            if d_catch or ls:
                loop.append([ctrl, b.pads(ctrl, swn)])
        if ls:
            loop += [[ls, b.pad_sel(ls, swn)], [ls, b.pad_sel(ls, ls_ret)]]
        elif d_catch:
            loop += [[d_catch, b.pad_sel(d_catch, swn)], [d_catch, b.pad_sel(d_catch, gnd)]]
        elif ctrl:
            gp = _gnd_pins(b, ctrl, suffix, token)
            loop.append([ctrl, sorted({p.number for p in gp}, key=_natkey)])
    else:
        if d_boost:
            loop += [[d_boost[0], b.pad_sel(d_boost[0], rail)], [d_boost[0], b.pad_sel(d_boost[0], swn)]]
            if ls:
                loop += [[ls, b.pad_sel(ls, swn)], [ls, b.pad_sel(ls, ls_ret)]]
            elif ctrl:
                loop.append([ctrl, b.pads(ctrl, swn)])
                loop.append([ctrl, _boost_return(b, ctrl, gnd, suffix)])
        elif hs:
            loop += [[hs, b.pad_sel(hs, rail)], [hs, b.pad_sel(hs, swn)]]
            if ls:
                loop += [[ls, b.pad_sel(ls, swn)], [ls, b.pad_sel(ls, ls_ret)]]
        elif ctrl:
            loop.append([ctrl, b.supply_pads(ctrl, rail)])
            loop.append([ctrl, _boost_return(b, ctrl, gnd, suffix)])
    if hf:
        loop.append([hf, b.cap_pad(hf, gnd if gnd in b.nl.parts[hf].nets else min(b.nl.parts[hf].nets - {rail}))])
    core = loop[1:-1] if hf else loop
    vin_net = rail if kind == 'buck' else other
    V_ = b.volts(rail)
    exc = _excite(b, ctrl, L, V_, 'buck' if floating else kind, external=bool(hs or ls),
                  vin_V=b.volts(rail if floating else vin_net), vout_V=None if floating else b.volts(out))
    out_caps = [] if floating else _hf_order(b.nl, b.caps_on(out if kind == 'buck' else other))
    conf_cap = min(b.r.nets[swn].confidence, b.r.parts[L].kind_confidence + 0.2)
    cls_, top_ = kind, None
    if kind == 'buck' and ctrl and cells_flag("HASLAM_CELLS_INVBUCK", getattr(b.r, 'inverting', False)):
        # an inverting buck (TPS6371x): a flying capacitor from the IC's CP pin to the switch node shifts the
        # switch node below ground, the inductor runs from it to a negative output. Its hot loop is a buck's (the
        # input capacitor, the IC's input and ground pins: the CP node commutates between them); its output is
        # -D V_in at I_L = I_out (haslam.physics.converter's inverting_buck)
        cp = [p for p in b.nl.parts[ctrl].active_pins() if re.match(r'^CP\d?$', p.fn or '', re.I)]
        fly = [r for p in cp for r in {q.ref for q in b.nl.pins(p.net)} if r != ctrl and b.k(r) == 'capacitor'
               and swn in b.nl.parts[r].nets]
        vo = b.volts(out)
        if fly and (vo is None or vo < 0):
            cls_, top_ = 'inverting', 'inverting_buck'
            evs.append(ev('topology', f"flying capacitor {fly[0]} from {ctrl}'s CP pin to the switch node: an inverting "
                                      f"buck to '{b.short(out)}'", STRONG))
            kind = 'buck'
    if floating:
        cls_, top_, vin_net = 'buck', 'floating_buck', rail
    cid = f"cell:{cls_}:{ctrl or L}" + (f":{suffix}" if suffix else '')
    # the controller's named input behind a fitted 0-ohm resistor from the bus: one rail with it (haslam.circuit.resolve)
    tied = next((p.net for p in vin_pins if kind == 'buck' and hs and stated(p) and p.net not in (rail, out) and any(
        b.k(q.ref) == 'resistor' and not b.nl.parts[q.ref].dnp and b.nl.other_net(b.nl.parts[q.ref], p.net) == rail
        and V.resistance(b.nl.parts[q.ref].value) == 0 and not V.not_fitted(b.nl.parts[q.ref].value)
        for q in b.nl.pins(p.net))), None)
    return _struct('commutation_cell', cid, evs, conf_cap=conf_cap, prior=-0.5,
                   **{'class': cls_, **({'topology': top_} if top_ else {}), 'loop': loop, 'rail': rail, 'sw': swn,
                      'gnd': gnd, 'excite': exc, 'controller': ctrl, 'inductor': L, 'caps': caps, 'caps_p': cp,
                      # an asynchronous boost's controller is its low-side switch: the loop above runs
                      # through its SW and ground pads (it was None there, unlike a synchronous one)
                      'switches': {'high': hs or (ctrl if kind == 'buck' else None), 'low': ls or d_catch or ctrl,
                                   'rectifier': (d_boost[0] if d_boost else d_catch)},
                      'vin': vin_net, 'vout': out if kind == 'buck' else rail, 'output_caps': out_caps[:6] if kind == 'buck' else [],
                      'input_caps': out_caps[:6] if kind == 'boost' else [], 'series_shunt': series_shunt,
                      **({'bus_tied': tied} if tied else {}),
                      'integrated_switches': bool(ctrl and not hs and not ls),
                      'loop_core': core, 'cap_rail': rail, 'cap_gnd': gnd, 'anchor': ctrl or hs or L,
                      **(floating or {})})


def _inverting(b: _B, L, lpart, swn, gnd):
    """An inverting buck-boost (TI SLVA721): the switch IC between its input rail and the negative rail it makes
    (its ground pins on that rail), the inductor from the switch node to ground. The high side commutates I_L
    between the input and the switch node, the low side between the switch node and the negative rail: the hot loop
    is the input capacitor, the IC's input pins, its reference (ground) pins on the negative rail and the output
    capacitor back to ground; a capacitor straight from the input to the negative rail closes it alone. The bus is
    the swing V_in + |V_out| across the switch."""
    nv = b.nl.nets[swn]
    sw_pins = [p for p in nv.pins if p.ref != L and SW_PIN.match(p.fn) and b.k(p.ref) in ('ic', 'module')]
    ctrl = next((p.ref for p in sw_pins if inverting_ic(b.nl, b.r, p.ref)), None)
    dedicated = None
    if ctrl is None and sw_pins:
        # a dedicated inverter (TPS63700; an MC34063 in its inverting circuit): the IC on ground, its switch from
        # the input to the switch node, a rectifier from the switch node to the negative output
        d_, neg_ = inverting_rectifier(b.nl, b.r, swn, L)
        if d_:
            ctrl, dedicated = sw_pins[0].ref, (d_, neg_)
        elif cells_flag("HASLAM_CELLS_DUALRAIL", getattr(b.r, 'inverting', False)):
            # a dual +/- rail IC's inverting half: its rectifier is inside, from the switch node to its VNEG pin
            for p in sw_pins:
                vn = inverting_output(b.nl, b.r, p.ref, swn)
                if vn:
                    ctrl, dedicated = p.ref, (None, vn)
                    break
    if ctrl is None:
        return None
    neg = dedicated[1] if dedicated else inverting_ic(b.nl, b.r, ctrl)
    vin_pins = _vin_pins(b, ctrl, {swn, gnd, neg})
    if not vin_pins:
        return None
    rail = vin_pins[0].net
    vi, vo = b.volts(rail), b.volts(neg)
    if (vo is not None and vo >= 0) or (vi is not None and vi <= 0):
        return None                        # not an input above ground and an output below it
    evs = [ev('topology', f"power inductor {L} ({lpart.value}) from '{b.short(swn)}' to ground '{b.short(gnd)}'", MODERATE),
           ev('pinfunction', f"{ctrl} input {vin_pins[0].label} on '{b.short(rail)}', " +
              (f"rectifier {dedicated[0]} from the switch node to '{b.short(neg)}'" if dedicated and dedicated[0] else
               f"its negative output on '{b.short(neg)}' (a dual +/- rail IC's inverting half)" if dedicated else
               f"its ground pins on '{b.short(neg)}'") + ": an inverting buck-boost", STRONG)]
    evs += [e for e in b.r.switch_nodes[swn]['evidence'] if e.weight > 0][:3]
    gp = sorted({p.number for p in b.nl.parts[ctrl].pins_on(neg)}, key=_natkey)
    vin_pads = [p.number for p in vin_pins if p.net == rail] or b.supply_pads(ctrl, rail)
    rect = dedicated[0] if dedicated else next(
        (p.ref for p in nv.pins if b.k(p.ref) == 'diode' and b.sub(p.ref) not in ('tvs', 'esd_array', 'zener')
         and b.nl.other_net(b.nl.parts[p.ref], swn) == neg), None)
    direct = sorted((c for c, nets in ((r, b.nl.parts[r].nets) for r in b.nl.parts if b.k(r) == 'capacitor')
                     if nets == {rail, neg}), key=_refkey)
    core = [[ctrl, vin_pads]]
    if rect:
        core += [[ctrl, b.pads(ctrl, swn)], [rect, b.pad_sel(rect, swn)], [rect, b.pad_sel(rect, neg)]]
    else:
        core += [[ctrl, gp]]
    excl = {ctrl, L}
    if direct:
        caps, cp, cap_gnd = _hf_order(b.nl, direct), {c: 1.0 for c in direct}, neg
    else:
        # through ground: the input capacitor (rail to ground) and the output capacitor (negative rail to ground)
        caps, cp = _caps_with_p(b, rail, gnd, ctrl, [x for x in _consumers(b, rail, exclude=excl) if x != ctrl])
        outs = _hf_order(b.nl, b.caps_on(neg, gnd))
        cap_gnd = gnd
        if outs:
            co = outs[0]
            g_out = gnd if gnd in b.nl.parts[co].nets else min(b.nl.parts[co].nets - {neg})
            core += [[co, b.cap_pad(co, neg)], [co, b.cap_pad(co, g_out)]]
        else:
            evs.append(ev('topology', f"no capacitor from '{b.short(neg)}' to ground: the output side of the loop is open", -2.0))
    if not caps:
        evs.append(ev('topology', f"no input capacitor on '{b.short(rail)}': no commutation capacitor found", -2.0))
    V_ = vi + abs(vo) if vi is not None and vo is not None else None
    exc = _excite(b, ctrl, L, V_, 'buck')
    exc['basis'].append(f"V = V_in + |V_out| (the switch's swing)" if V_ is not None else
                        "V unknown: the input or the negative output has no voltage")
    exc['basis'].append("I is the switch's (the inductor's) current: I_out / (1 - D) delivered")
    conf_cap = min(b.r.nets[swn].confidence, b.r.parts[L].kind_confidence + 0.2)
    # the IC's reference: the negative rail for a buck IC used as an inverter, the board's ground for a dedicated one
    ref_net = _cell_ground(b, ctrl, gnd) if dedicated else neg
    return _struct('commutation_cell', f"cell:inverting:{ctrl}", evs, conf_cap=conf_cap, prior=-0.5,
                   **{'class': 'inverting', 'topology': 'inverting_buck_boost', 'loop': [], 'rail': rail, 'sw': swn,
                      'gnd': ref_net, 'excite': exc, 'controller': ctrl, 'inductor': L, 'caps': caps, 'caps_p': cp,
                      'switches': {'high': ctrl, 'low': rect or ctrl, 'rectifier': rect},
                      'vin': rail, 'vout': neg, 'output_caps': _hf_order(b.nl, b.caps_on(neg, gnd))[:6], 'input_caps': [],
                      # a capacitor from the input to the negative rail is allocated as a split-supply pair's
                      # (allocate_caps: b.caps_between), one to ground as any rail's
                      'series_shunt': [], 'integrated_switches': True, 'loop_core': core,
                      'cap_rail': (rail, neg) if direct else rail,
                      'cap_gnd': cap_gnd, 'anchor': ctrl})


# the input half-bridge's switch pin of a 4-switch buck-boost: L1 (TI's TPS63xxx), SW1 (TPS5528x), SWA, LX1
_LEG1 = re.compile(r'^(L1|SW1|SWA|LX1|SW_?IN|LXI)$', re.I)


def _input_leg_first(b: _B, ctrl, swnets):
    """swnets ordered (input leg, output leg) by the controller's switch pins (_LEG1), as found where they do not tell."""
    fn_of = {p.net: p.fn for p in b.nl.parts[ctrl].active_pins() if p.net in swnets}
    first = [n for n in swnets if _LEG1.match(fn_of.get(n) or '')]
    return (first + [n for n in swnets if n not in first]) if len(first) == 1 else list(swnets)


def converter_cells(brief):
    """Converter ownership for dispatch, preserving physical loops in the brief.

    Only explicitly identified four-switch legs sharing both controller and
    winding form one converter. A lone or inconsistent leg remains a reported
    four-switch problem and cannot fall through to a single-leg adapter.
    """
    topology = 'buck_boost_4switch'
    cells = [c for c in brief['structures'] if c.get('kind') == 'commutation_cell']
    pairs = defaultdict(list)
    windings = defaultdict(set)
    for c in cells:
        if c.get('topology') == topology:
            ctrl, winding = c.get('controller'), c.get('inductor')
            pairs[ctrl, winding].append(c)
            windings[ctrl].add(winding)

    def ref(key):
        return brief.get('parts', {}).get(key, {}).get('ref') or key or 'unknown'

    out = []
    for c in cells:
        if c.get('topology') != topology:
            out.append(c)
            continue
        ctrl, winding = c.get('controller'), c.get('inductor')
        pair = pairs.pop((ctrl, winding), None)
        if not pair:
            continue
        suffix = ref(ctrl)
        if len(windings[ctrl]) > 1:
            suffix += ':' + ref(winding)
        legs = {leg['class']: leg for leg in pair}
        row = {'id': f'cell:{topology}:{suffix}', 'kind': 'commutation_cell', 'class': topology,
               'topology': topology, 'controller': ctrl, 'inductor': winding,
               'leg_ids': [s['id'] for s in pair]}
        out.append(row)
        if not ctrl or not winding or len(pair) != 2 or set(legs) != {'buck', 'boost'}:
            row['reason'] = 'missing or ambiguous four-switch leg pair'
            continue
        a, b = legs['buck'], legs['boost']
        terminals = (a.get('rail'), b.get('rail'), a.get('sw'), b.get('sw'), a.get('gnd'))
        if (not all(terminals) or len(set(terminals)) != 5 or a.get('gnd') != b.get('gnd')
                or a.get('integrated_switches') != b.get('integrated_switches')
                or any((leg.get('vin') or terminals[0]) != terminals[0]
                       or (leg.get('vout') or terminals[1]) != terminals[1] for leg in pair)):
            row['reason'] = 'inconsistent four-switch terminals or leg construction'
            continue
        row.update(leg_ids=[a['id'], b['id']], vin=a['rail'], vout=b['rail'], sw=a['sw'], sw_out=b['sw'],
                   links={side: leg['power_links'] for side, leg in [('in', a), ('out', b)] if leg.get('power_links')},
                   gnd=a['gnd'], integrated_switches=a.get('integrated_switches'),
                   input_caps=list(a.get('caps') or []), output_caps=list(b.get('caps') or []),
                   bootstrap_caps=[s['bootstrap_cap'] for s in (a, b) if s.get('bootstrap_cap')],
                   switches={side + '_' + role: device for side, leg in [('in', a), ('out', b)]
                             for role in ('high', 'low') if (device := (leg.get('switches') or {}).get(role))})
    return out


def _buck_boost(b: _B, L, swnets):
    """A 4-switch buck-boost: one buck cell on the input half-bridge, one boost cell on the output half-bridge."""
    nv = [b.nl.nets[n] for n in swnets]
    ics = sorted({p.ref for v in nv for p in v.pins if b.k(p.ref) in ('ic', 'module')}, key=_refkey)
    if not ics:
        return []
    ctrl = ics[0]
    swnets = _input_leg_first(b, ctrl, swnets)
    part = b.nl.parts[ctrl]
    outs = _out_pins(b, ctrl, set(swnets))
    if not outs:
        # no output pin stated or sensed (a fixed-output part: FB tied to VOUT, no divider; TPS63031 with unnamed pins):
        # the output is the rail the converter feeds the board with: of the controller's decoupled nets, the one with
        # the most capacitors and other parts' supply pins; the input is then _vin_pins' choice of the rest
        # another converter's or charger's input on the net is not a load: an input bus that also feeds a second
        # converter is not the output (TPS63070 on pqws-atmo: V_In feeds U3 too, 5V feeds the MQ-7 heater)
        def fed(n):
            return len(b.r.caps_to.get(n, ())) + sum(1 for q in b.nl.pins(n) if q.ref != ctrl and b.k(q.ref) in ('ic', 'module')
                                                       and b.r.sem(q) == 'supply' and b.r.parts[q.ref].subtype not in REGULATOR_SUBS)
        nets = sorted({p.net for p in part.active_pins() if p.net and p.net not in b.g and p.net not in swnets
                       and b.r.caps_to.get(p.net)}, key=lambda n: (-fed(n), n))
        if len(nets) >= 2 and fed(nets[0]) > fed(nets[1]):
            outs = [p for p in part.active_pins() if p.net == nets[0]]
    vin = _vin_pins(b, ctrl, set(swnets) | {p.net for p in outs[:1]})
    if vin and not any(p.fn for p in part.active_pins()):
        # Separate the power input from a local VCC bypass on pad-only imports.
        inputs = {p.net for p in vin if any(b.k(q.ref)=='connector' for q in b.nl.pins(p.net))}
        if len(inputs)==1:
            vin = [p for p in vin if p.net in inputs]
    if not vin and outs:
        return []
    if not outs and vin:
        outs = _out_pins(b, ctrl, set(swnets), in_nets={vin[0].net})
    if not vin or not outs or vin[0].net == outs[0].net:
        return []
    rin, rout = vin[0].net, outs[0].net
    gnd = _cell_ground(b, ctrl)
    gp = sorted({p.number for p in _gnd_pins(b, ctrl)}, key=_natkey)
    out = []
    for kind, rail, swn in (('buck', rin, swnets[0]), ('boost', rout, swnets[1])):
        comp = [x for x in _consumers(b, rail, exclude={ctrl, L})]
        caps, cp = _caps_with_p(b, rail, gnd, ctrl, comp)
        hf = caps[0] if caps else None
        loop = ([[hf, b.cap_pad(hf, rail)]] if hf else []) + [[ctrl, b.supply_pads(ctrl, rail)], [ctrl, gp]] + \
               ([[hf, b.cap_pad(hf, gnd)]] if hf else [])
        evs = [ev('topology', f"both ends of {L} are switch nodes of {ctrl} (4-switch buck-boost)", STRONG),
               ev('pinfunction', f"{kind} side: {ctrl} pins on '{b.short(rail)}'", MODERATE)]
        if not caps:
            evs.append(ev('topology', 'no capacitor on that rail', -2.0))
        out.append(_struct('commutation_cell', f"cell:{kind}:{ctrl}", evs, conf_cap=0.9, prior=-0.5,
                           **{'class': kind, 'loop': loop, 'rail': rail, 'sw': swn, 'gnd': gnd,
                              'excite': _excite(b, ctrl, L, b.volts(rail), kind), 'controller': ctrl, 'inductor': L,
                              'caps': caps, 'caps_p': cp, 'topology': 'buck_boost_4switch', 'integrated_switches': True,
                              'loop_core': [[ctrl, b.supply_pads(ctrl, rail)], [ctrl, gp]], 'cap_rail': rail, 'cap_gnd': gnd,
                              'anchor': ctrl}))
    return out


# 4-switch buck-boost controllers with external FETs: (part regex, the input (buck) leg's switch pin by function,
# by pad number for the package the board uses or None, source). Without a row: the leg named SW1 / SWA, else the
# leg whose high-side FET's drain is the controller's VIN-named net, else the order found (said so).
EXT_BB_LEGS = [
    (r'LM5176', 'SW1', {'28'}, "TI LM5176 datasheet (SNVSA87), pin functions: SW1 (pin 28, HTSSOP-28 PWP) the buck "
                               "leg's switch node, SW2 (pin 18) the boost leg's"),
    (r'LT8705', 'SW1', None, "ADI LT8705A datasheet, pin functions: SW1 the buck side's switch node, SW2 the boost "
                             "side's"),
    (r'LTC3780', 'SW1', None, "ADI LTC3780 datasheet, pin functions: SW1 the buck side's switch node, SW2 the boost "
                              "side's"),
]


def _ext_leg(b: _B, swn, ctrl=None):
    """(high FET, its rail, low FET, its return net, shunt or None) of a discrete half-bridge on `swn`, or None."""
    hs = ls = None
    for q in sorted({p.ref for p in b.nl.nets[swn].pins if b.k(p.ref) == 'transistor'}, key=_refkey):
        part = b.nl.parts[q]
        nets = set(part.nets) - {swn}
        gate, o = fet_terminals(b, q, swn)
        if o is not None:
            main = {o}
        else:
            # the gate: the net of the FET's fewest pads (a power package has one gate pad and several drain or
            # source pads), else the net only the FET and the controller (or a gate resistor) touch
            # (pads, then the net's own pin count: a gate net is the FET's gate and its driver's pin)
            cnt = {n: (sum(1 for p in part.pins if p.net == n), len(b.nl.pins(n))) for n in nets}
            lo = min(cnt.values(), default=None)
            drive = {n for n, c in cnt.items() if c == lo} if list(cnt.values()).count(lo) == 1 else set()
            main = nets - drive
        if len(main) != 1:
            continue
        o = next(iter(main))
        shunt = next((p.ref for p in b.nl.pins(o) if b.k(p.ref) == 'resistor'
                      and ((V.resistance(b.nl.parts[p.ref].value) or 1) <= 0.2 or b.sub(p.ref) == 'shunt')
                      and b.nl.other_net(b.nl.parts[p.ref], o) in b.g), None)
        if o in b.g or shunt:
            ls = (q, o, shunt)
        else:
            # the other FET: its drain is the leg's rail (an output may reach its capacitors only through a load
            # switch: meshsat's /PA_OUT)
            hs = (q, o)
    if not hs or not ls:
        return None
    return hs[0], hs[1], ls[0], ls[1], ls[2]


LOAD_SWITCH_IN = re.compile(r'^(P?VIN\d*|IN\d*|VI|VBUS_?IN)$', re.I)
LOAD_SWITCH_OUT = re.compile(r'^(P?VOUT\d*|OUT\d*|VO|VBUS_?OUT)$', re.I)


def series_conductors(b: _B, net):
    """Parts in series from `net` that conduct at a switching edge, as [(ref, near pads, far net)]: a low-ohm
    resistor (a current-sense shunt), a fuse, a ferrite, or a load switch / eFuse (closed in operation) with its
    input pins on `net` and its output pins on the far net."""
    out = []
    for ref in sorted({p.ref for p in b.nl.pins(net)}, key=_refkey):
        part = b.nl.parts[ref]
        k = b.k(ref)
        if k in ('resistor', 'fuse', 'ferrite') and len(part.nets) == 2:
            if k == 'resistor' and not ((V.resistance(part.value) or 1) <= 0.2 or b.sub(ref) == 'shunt'):
                continue
            far = b.nl.other_net(part, net)
            if far and far not in b.g:
                out.append((ref, b.pad_sel(ref, net), far))
        elif k == 'ic' and b.sub(ref) == 'load_switch':
            ins = [p for p in part.active_pins() if p.net == net and LOAD_SWITCH_IN.match(p.fn or '')]
            outs = {p.net for p in part.active_pins() if LOAD_SWITCH_OUT.match(p.fn or '') and p.net not in b.g}
            if ins and len(outs) == 1:
                out.append((ref, sorted({p.number for p in ins}, key=_natkey), next(iter(outs))))
    return out


def _buck_boost_ext(b: _B, L, swnets):
    """A 4-switch buck-boost with external FETs (LM5176, LT8705A, LTC3780: two discrete half-bridges, the inductor
    between their switch nodes), behind HASLAM_CELLS_EXTBB: one buck cell on the input leg, one boost cell on the
    output leg (topology buck_boost_4switch, priced by region as the integrated kind), each loop the leg's bulk
    capacitor, its high-side FET, its low-side FET and the current-sense shunt back to ground. The FETs'
    common-source inductance (a gate-drive loop sharing the power source path) is not modelled: said in each
    cell's `unmodelled`."""
    legs = {n: _ext_leg(b, n) for n in swnets}
    if any(v is None for v in legs.values()):
        return []
    fets = {x for v in legs.values() for x in (v[0], v[2])}
    power = set(swnets) | {x for v in legs.values() for x in (v[1], v[3])}
    # the controller: the IC on the FETs' gate nets (directly or through a gate resistor)
    gates = {n for q in fets for n in set(b.nl.parts[q].nets) - power}
    gates |= {b.nl.other_net(b.nl.parts[p.ref], n) for n in list(gates) for p in b.nl.pins(n)
              if b.k(p.ref) == 'resistor' and len(b.nl.parts[p.ref].nets) == 2}
    drv = sorted({p.ref for n in gates if n for p in b.nl.pins(n) if b.k(p.ref) in ('ic', 'module')}, key=_refkey)
    ctrl = drv[0] if drv else None
    order, why = list(swnets), "the order the switch nodes were found (no pin names, no part row)"
    if ctrl:
        part = b.nl.parts[ctrl]
        text = part.text()
        by_fn = {p.net: p.fn for p in part.active_pins() if p.net in swnets}
        by_num = {p.net: p.number for p in part.active_pins() if p.net in swnets}
        row = next((r for t in (text, part.symbol_text()) for r in EXT_BB_LEGS if re.search(r[0], t, re.I)), None)
        first = []
        if row:
            first = [n for n in swnets if (by_fn.get(n) or '').upper() == row[1]]
            if not first and row[2]:
                first = [n for n in swnets if by_num.get(n) in row[2]]
            if first:
                why = row[3]
        if not first:
            first = [n for n in swnets if _LEG1.match(by_fn.get(n) or '')]
            why = "the controller's SW1 / SWA pin" if first else why
        if not first:
            vin_nets = {p.net for p in part.active_pins() if re.match(r'^(P?VIN\w*|VIN)$', p.fn or '', re.I)}
            first = [n for n in swnets if legs[n][1] in vin_nets]
            why = "the leg whose high-side FET's drain is the controller's VIN net" if first else why
        if len(first) == 1:
            order = first + [n for n in swnets if n not in first]
    out = []
    for kind, swn in (('buck', order[0]), ('boost', order[1])):
        hs, rail, ls, lret, shunt = legs[swn]
        gnd = b.nl.other_net(b.nl.parts[shunt], lret) if shunt else lret
        comp = [x for x in _consumers(b, rail, exclude={ctrl, L} | fets)]
        caps, cp = _caps_with_p(b, rail, gnd, hs, comp)
        core = [[hs, b.pad_sel(hs, rail)], [hs, b.pad_sel(hs, swn)], [ls, b.pad_sel(ls, swn)], [ls, b.pad_sel(ls, lret)]]
        if shunt:
            core += [[shunt, b.pad_sel(shunt, lret)], [shunt, b.pad_sel(shunt, gnd)]]
        cap_rail, through = rail, None
        if not caps:
            # the leg's capacitor behind a series conductor (meshsat's LM5176 outputs: a 5 mOhm output-current shunt
            # to the capacitors; an eFuse or load switch, closed in operation): the loop runs through it
            for ref_, near, far_ in series_conductors(b, rail):
                c2, p2 = _caps_with_p(b, far_, gnd, hs, [x for x in _consumers(b, far_, exclude={ctrl, L, ref_} | fets)])
                if c2:
                    caps, cp, cap_rail, through = c2, p2, far_, ref_
                    far_pads = b.pad_sel(ref_, far_) if b.k(ref_) != 'ic' else sorted(
                        {p.number for p in b.nl.parts[ref_].active_pins() if p.net == far_}, key=_natkey)
                    core = [[ref_, far_pads], [ref_, near]] + core
                    break
        evs = [ev('topology', f"both ends of {L} are switch nodes of discrete half-bridges driven by {ctrl} "
                              f"(4-switch buck-boost, external FETs)", STRONG),
               ev('topology', f"{kind} leg: {hs} from '{b.short(rail)}' and {ls} to '{b.short(lret)}' on "
                              f"'{b.short(swn)}'", MODERATE),
               ev('derived', f"input leg: {why}", 0.0)]
        if through:
            evs.append(ev('topology', f"its capacitor behind {through} (a series conductor, closed in operation) on "
                                      f"'{b.short(cap_rail)}'", WEAK))
        if not caps:
            evs.append(ev('topology', f"no capacitor on '{b.short(rail)}', nor behind a series conductor (shunt, fuse, "
                                      f"ferrite, load switch): the loop is open", -2.0))
        V_ = b.volts(rail)
        out.append(_struct('commutation_cell', f"cell:{kind}:{ctrl or L}", evs, conf_cap=0.9, prior=-0.5,
                           **{'class': kind, 'loop': [], 'rail': rail, 'sw': swn, 'gnd': gnd,
                              'excite': _excite(b, ctrl, L, V_, kind, external=True), 'controller': ctrl, 'inductor': L,
                              'caps': caps, 'caps_p': cp, 'topology': 'buck_boost_4switch',
                              'integrated_switches': False,
                              'power_links': dict(shunt=shunt, return_net=lret, series=through, bank_net=cap_rail),
                              'switches': {'high': hs, 'low': ls, 'rectifier': None, 'shunt': shunt,
                                           # both legs' FETs, for the converter's DC feed (haslam.excite.dc)
                                           'in_high': legs[order[0]][0], 'in_low': legs[order[0]][2],
                                           'out_high': legs[order[1]][0], 'out_low': legs[order[1]][2]},
                              'vin': legs[order[0]][1], 'vout': legs[order[1]][1],
                              'unmodelled': ['common_source_inductance'],
                              'loop_core': core, 'cap_rail': cap_rail, 'cap_gnd': gnd, 'anchor': hs}))
    return out


def _half_bridge_leg(b: _B, swn, d):
    hi = [q for q in d.get('high', [])]
    lo = [q for q in d.get('low', [])]
    if not hi or not lo:
        return None
    hs, ls = hi[0], lo[0]
    _, rail = fet_terminals(b, hs, swn)
    _, ret = fet_terminals(b, ls, swn)
    if rail is None or ret is None:
        return None
    gnd = ret if ret in b.g else None
    shunt = None
    if gnd is None:
        for p in b.nl.pins(ret):
            if b.k(p.ref) == 'resistor' and (V.resistance(b.nl.parts[p.ref].value) or 1) <= 0.2:
                o2 = b.nl.other_net(b.nl.parts[p.ref], ret)
                if o2 in b.g:
                    gnd, shunt = o2, p.ref
    gnd = gnd or b.r.gnd
    evs = list(d['evidence'])
    comp = _consumers(b, rail)
    caps, cp = _caps_with_p(b, rail, gnd, hs, [c for c in comp])
    hf = caps[0] if caps else None
    if not caps:
        evs.append(ev('topology', f"no bus capacitor on '{b.short(rail)}'", -2.0))
    loop = ([[hf, b.cap_pad(hf, rail)]] if hf else []) + [[hs, b.pad_sel(hs, rail)], [hs, b.pad_sel(hs, swn)],
                                                         [ls, b.pad_sel(ls, swn)], [ls, b.pad_sel(ls, ret)]]
    if shunt:
        loop += [[shunt, b.pad_sel(shunt, ret)], [shunt, b.pad_sel(shunt, gnd)]]
    if hf:
        loop.append([hf, b.cap_pad(hf, gnd)])
    drv = None
    gate, _ = fet_terminals(b, hs, swn)
    if gate:
        cand = [p.ref for p in b.nl.pins(gate) if b.k(p.ref) in ('ic', 'module')]
        for p in b.nl.pins(gate):
            if b.k(p.ref) == 'resistor':
                cand += _gate_drivers(b, gate, p.ref)
        drv = cand[0] if cand else None
    exc = _excite(b, drv, None, b.volts(rail), 'half_bridge', external=True)
    return _struct('commutation_cell', f"cell:half_bridge:{hs}+{ls}", evs, conf_cap=b.r.nets[swn].confidence, prior=-0.5,
                   **{'class': 'half_bridge', 'loop': loop, 'rail': rail, 'sw': swn, 'gnd': gnd, 'excite': exc,
                      'controller': drv, 'switches': {'high': hs, 'low': ls}, 'shunt': shunt, 'caps': caps, 'caps_p': cp,
                      'integrated_switches': False, 'loop_core': loop[1:-1] if hf else loop, 'cap_rail': rail, 'cap_gnd': gnd,
                      'anchor': hs})


def _integrated_bridge(b: _B, ic, outs):
    part = b.nl.parts[ic]
    # a gate driver's phase pins (SHA, PHASE) sense the bridge of the discrete FETs it drives: those legs are cells of
    # their own (_half_bridge_leg), and no bridge current flows through the driver
    outs = [n for n in outs if not _drives_fet_on(b, ic, n)]
    if not outs:
        return None
    sup = [p for p in part.active_pins() if p.net not in b.g and p.net not in outs and
           re.match(r'^(VM\w*|VMOT\w*|VBB\w*|PVDD\w*|VS\d?|VCC|VIN|PVIN\w*|VBAT|V\+|VDD|AVDD|VPWR)$', p.fn)]
    sup = [p for p in sup if b.r.caps_to.get(p.net)]
    if not sup:
        return None
    # the supply with the largest capacitance is the bridge bus
    def bus_rank(p):
        tot = 0.0
        for c in b.caps_on(p.net):
            f = cap_class(b.nl.parts[c])[1]
            tot += f or 1e-7
        return (re.match(r'^(VM|VMOT|VBB|PVDD)', p.fn) is not None, tot)
    rail = max(sup, key=bus_rank).net
    gnd = _cell_ground(b, ic)
    gp = sorted({p.number for p in _gnd_pins(b, ic)}, key=_natkey)
    comp = [x for x in _consumers(b, rail) if x != ic]
    caps, cp = _caps_with_p(b, rail, gnd, ic, comp)
    hf = caps[0] if caps else None
    evs = [ev('pinfunction', f"{ic} ({part.value}) bridge outputs on {len(outs)} net(s)", STRONG),
           ev('pinfunction', f"supply pin(s) on '{b.short(rail)}'", MODERATE)]
    loop = ([[hf, b.cap_pad(hf, rail)]] if hf else []) + [[ic, b.supply_pads(ic, rail)], [ic, gp]] + ([[hf, b.cap_pad(hf, gnd)]] if hf else [])
    shunts = []
    for o in outs:
        for p in b.nl.pins(o):
            if b.k(p.ref) == 'resistor' and b.r.parts[p.ref].role == 'shunt':
                shunts.append(p.ref)
    return _struct('commutation_cell', f"cell:half_bridge:{ic}", evs, conf_cap=0.95, prior=-0.5,
                   **{'class': 'half_bridge', 'loop': loop, 'rail': rail, 'sw': outs[0], 'sw_nets': outs, 'gnd': gnd,
                      'excite': _excite(b, ic, None, b.volts(rail), 'half_bridge'), 'controller': ic, 'caps': caps, 'caps_p': cp,
                      'integrated_switches': True, 'phase_shunts': sorted(set(shunts), key=_refkey),
                      'bridge': {'legs': len(outs), 'type': 'integrated', 'sw_nets': outs},
                      'loop_core': [[ic, b.supply_pads(ic, rail)], [ic, gp]], 'cap_rail': rail, 'cap_gnd': gnd, 'anchor': ic})


def _module_cell(b: _B, ref):
    part = b.nl.parts[ref]
    known = identity.kind_of(part_number_text(part))
    if isolated(part) or not known and re.search(r'A05|A12|B05|URB|MORNSUN|RAC|IRM|TMR|TEN|isolat', kind_words(part), re.I):
        return None             # isolated module, by its record, else by name: no exposed commutation loop
    vin = _vin_pins(b, ref, set())
    if not vin:
        return None
    rail = vin[0].net
    gnd = _cell_ground(b, ref)
    caps, cp = _caps_with_p(b, rail, gnd, ref, [x for x in _consumers(b, rail) if x != ref])
    if not caps:
        return None
    hf = caps[0]
    gp = sorted({p.number for p in _gnd_pins(b, ref)}, key=_natkey)
    loop = [[hf, b.cap_pad(hf, rail)], [ref, [p.number for p in vin if p.net == rail]], [ref, gp], [hf, b.cap_pad(hf, gnd)]]
    evs = [ev('table', f"regulator module '{part.value}' (inductor inside)", MODERATE),
           ev('pinfunction', f"input pin {vin[0].label}", MODERATE)]
    return _struct('commutation_cell', f"cell:buck:{ref}", evs, conf_cap=0.85, prior=-0.5,
                   **{'class': 'buck', 'loop': loop, 'rail': rail, 'sw': None, 'gnd': gnd,
                      'excite': _excite(b, ref, None, b.volts(rail), 'buck'), 'controller': ref, 'caps': caps, 'caps_p': cp,
                      'integrated_switches': True, 'integrated_inductor': True,
                      'loop_core': loop[1:-1], 'cap_rail': rail, 'cap_gnd': gnd, 'anchor': ref})


# =============================================================================== decoupling
def _power_pins(b: _B, ref):
    """Pins that draw from a rail (power_in or supply-named, on a rail or a capacitor-decoupled net)."""
    part = b.nl.parts[ref]
    sub = b.sub(ref)
    out = []
    for p in part.active_pins():
        n = p.net
        if n in b.g or n in b.r.switch_nodes:
            continue
        on_rail = n in b.r.rails or bool(b.r.caps_to.get(n))
        if not on_rail:
            continue
        sem = b.r.sem(p)
        if sem == 'supply':
            func = 'load'
            if sub in REGULATOR_SUBS and (IN_PIN.match(p.fn) or re.match(r'^P?VIN', p.fn)):
                func = 'regulator_input'
                if {q.ref for q in b.nl.pins(n) if b.k(q.ref) != 'capacitor'} == {ref} and not re.match(r'^P?VIN', p.fn):
                    func = 'bypass'      # a converter's VCC/VDD bias pin on its own capacitor-only node (internal LDO)
            out.append((p, func))
        elif sem == 'supply_out' or re.match(r'^(VREFOUT|REFOUT|VREF)$', p.fn):
            if sub in REGULATOR_SUBS or b.k(ref) in ('ic', 'module'):
                src = sub in REGULATOR_SUBS + ('load_switch',) and (OUT_PIN.match(p.fn) or p.ptype == 'power_out' or sem == 'supply_out')
                func = 'regulator_output' if src else 'bypass'
                out.append((p, func))
    return out


RANK_W = 0.0        # weight of a linear rank-order term in capacitor ownership; 0 measured best (eval ablation)
TIE_ORDER = 'schematic'   # 'schematic': equal scores fill consumers in reference order with capacitors in
                          # reference order (block rank order); 'random': seeded shuffle (ablation)
CELL_BASE = 2.0     # commutation cells claim their rail's capacitors first
CELL_QUOTA = 2      # one HF commutation cap and one more
CELL_CLASS = 'count'   # 'count': cells prefer small ceramics (<= 1 uF) only when the loads' pins leave some spare
                       # (else the bulk ones, largest first); 'hf': always prefer them (ablation)
CONVERTER_OUT = True   # a buck's output (a boost's input) bulk capacitors (>= 10 uF) belong at its inductor
CELL_HF_SCARCE = -3.0  # a cell's score offset for a small ceramic when the loads need them all ('count' mode)
ENTRY_BULK = True      # polarized bulk capacitors (>= 10 uF) on a rail fed by a connector stay at the entry
LOAD_BIG_HF = 0.3      # a load's score for a > 1 uF capacitor in an HF body (roles.CAP_CLASS 'package') is cut back to
                       # the value classes': the body decides what a pin may be paired with, not who owns it. At 0.1 a
                       # 4.7 uF 0603 shifted the reference-order fill of a rail's small caps by one (ownership eval,
                       # 1,378 caps: 74.60% at 0.1, 74.67% at 0.3, as with the value classes)
CELL_DONATE = True     # a cell left without a capacitor takes the second capacitor of another cell on its rail


def _decap_groups(b: _B, cells) -> list:
    """Power pins grouped per (IC, rail, function); a converter's pins on its cell's rail belong to the cell."""
    # the controller's pins that close a cell's loop belong to the cell; its other supply pins on the same
    # rail (an MCU's IOVDD beside its internal SMPS input) stay loads
    in_cell = defaultdict(set)
    for c in cells:
        if c.get('controller'):
            # A shunt-sensing supply pin observes the bus but does not carry
            # the switched current. It shares the cell's input capacitor.
            sense = c.get('shunt_sense')
            if sense:
                in_cell[(c['controller'], sense['positive'])].update(sense['positive_pads'])
            for t in c.get('loop_core') or []:
                if t[0] == c['controller']:
                    in_cell[(c['controller'], c['cap_rail'])].update(t[1] if isinstance(t[1], list) else [t[1]])
    # a converter's own pins on its cell's output (a buck's VOUT sense, a module's output pins) are its output, not a
    # load of that rail: as a load the module took the decaps of the parts it feeds (MPM3610 on arduino-abx00027)
    cell_out = set()
    for c in cells:
        ctrl = c.get('controller')
        if ctrl:
            for n in (c.get('vout'), c.get('rail') if c.get('class') == 'boost' else None):
                if n:
                    cell_out.add((ctrl, n))
            if not c.get('vout') and b.r.parts[ctrl].subtype == 'regulator_module':
                # a module cell records no output: its other decoupled nets (not its input rail, not ground) are
                for q in b.nl.parts[ctrl].active_pins():
                    if q.net and q.net != c.get('rail') and q.net not in b.g and b.r.caps_to.get(q.net):
                        cell_out.add((ctrl, q.net))
    groups = {}
    for ref, part in b.nl.parts.items():
        if b.k(ref) not in LOAD_KINDS or part.dnp:
            continue
        for p, func in _power_pins(b, ref):
            if p.number in in_cell.get((ref, p.net), ()) or (func in ('regulator_input', 'regulator_output') and (ref, p.net) in in_cell):
                continue           # the converter's own loop pins on its cell's rail are the cell (input or output side)
            if func == 'load' and (ref, p.net) in cell_out:
                continue
            g = groups.setdefault((ref, p.net, func), {'ref': ref, 'rail': p.net, 'function': func, 'pins': []})
            if p.number not in g['pins']:
                g['pins'].append(p.number)
    # split supplies: an IC with supply pins on two rails and capacitors straight across them (an op-amp's
    # V+ to V-) owns one of those capacitors; the higher rail is the 'rail', the lower one the return
    by_ic = defaultdict(dict)
    for (ref, rail, func), g in groups.items():
        if func == 'load':
            by_ic[ref][rail] = g['pins']
    for ref, rp in by_ic.items():
        rails = sorted(rp, key=lambda n: (-(b.volts(n) if b.volts(n) is not None else 0.0), n))
        for i, hi in enumerate(rails):
            for lo in rails[i + 1:]:
                if b.caps_between(hi, lo):
                    groups[(ref, (hi, lo), 'split_supply')] = {'ref': ref, 'rail': (hi, lo), 'function': 'split_supply',
                                                               'pins': list(rp[hi]), 'return_pins': list(rp[lo])}
    if CONVERTER_OUT:
        # the output filter of a buck (input filter of a boost): bulk capacitors at the inductor's far terminal
        for c in cells:
            L = c.get('inductor')
            far = c.get('vout') if c['class'] == 'buck' else c.get('vin') if c['class'] == 'boost' else None
            if not L or not far or far == c.get('cap_rail') or far not in b.r.rails:
                continue
            big = [x for x in b.caps_on(far) if (cap_class(b.nl.parts[x])[1] or 0) >= 9.9e-6 or b.nl.parts[x].capacitor.polarized]
            pins = b.pads(L, far)
            if big and pins:
                # the converter's own filter is its first one or two bulk capacitors; more of them on the rail sit
                # at the loads (they stay its leftovers, owned but not pinned)
                func = 'converter_output' if c['class'] == 'buck' else 'converter_input'
                groups[(L, far, func)] = {'ref': L, 'rail': far, 'function': func, 'pins': pins, 'quota': min(2, len(big)),
                                          'cell': c['id']}
    if ENTRY_BULK:
        # a rail that enters through a connector (or its series diode or fuse) keeps its polarized bulk
        # capacitors at the entry: they hold the cable's inductance up, not one load's pins
        for rail, nr in b.r.rails.items():
            src = nr.attrs.get('source') or {}
            if src.get('kind') not in ('connector', 'battery') and not (src.get('kind') == 'derived' and src.get('via') in ('diode', 'fuse')):
                continue
            big = [c for c in b.caps_on(rail) if _entry_cap(b, c)]
            pins = b.pads(src['ref'], rail) if src.get('ref') in b.nl.parts else []
            if big and pins:
                groups[(src['ref'], rail, 'entry')] = {'ref': src['ref'], 'rail': rail, 'function': 'entry', 'pins': pins,
                                                       'quota': len(big)}
    return list(groups.values())


def _entry_cap(b: _B, c) -> bool:
    part = b.nl.parts[c]
    far = cap_class(part)[1]
    return part.capacitor.polarized and (far is None or far >= 9.9e-6)


def allocate_caps(b: _B, cells, groups):
    """Joint per-rail allocation of rail-to-ground capacitors to commutation cells and decap groups.

    Score of capacitor c for consumer j: a base (cells CELL_BASE, groups log(1 + power pins)),
    plus schematic affinity (same sheet +2 / other -1, same reference block +1.5), plus a class
    preference (loads take small ceramics; cells take them too unless the loads' pins need every one, then
    the largest bulk ones; regulator outputs take bulk), plus RANK_W times the
    agreement of c's reference rank with j's rank on that rail. Greedy assignment by score with
    quotas (cells CELL_QUOTA, loads one per power pin, regulator pins one); leftovers go to the
    best-scoring consumer. Ownership probabilities are the softmax of the same scores."""
    cons = defaultdict(list)
    for c in cells:
        cons[c['cap_rail']].append(('cell', c, c['anchor']))
    for g in groups:
        cons[g['rail']].append(('decap', g, g['ref']))
    for rail, lst in cons.items():
        lst.sort(key=lambda t: (_refkey(t[2]), t[0]))
        caps = b.caps_between(*rail) if isinstance(rail, tuple) else sorted(b.caps_on(rail), key=_refkey)
        for _, x, _ in lst:
            x['caps'], x['caps_p'], x['quota_caps'] = [], {}, []
        if not caps:
            continue
        ncap, ng = len(caps), len(lst)
        cls = {c: cap_class(b.nl.parts[c])[0] for c in caps}            # HF capability: body (loads' pins)
        vcls = {c: cap_class(b.nl.parts[c], 'value')[0] for c in caps}  # charge: value (cells, bias pins)
        far = {c: cap_class(b.nl.parts[c])[1] for c in caps}
        known = sorted(f for f in far.values() if f)
        med = known[len(known) // 2] if known else None
        # schematic rank order: the k-th load (by reference) tends to own the k-th capacitors; sources and
        # bypass pins sit outside that order (a regulator drawn first would shift every load by one)
        ranked = [j for j, (typ, x, _) in enumerate(lst) if typ == 'cell' or x['function'] == 'load']
        rank_of = {j: (k / (len(ranked) - 1) if len(ranked) > 1 else 0.5) for k, j in enumerate(ranked)}
        S = {}
        n_hf = sum(vcls[c] in ('hf', 'mid') for c in caps)
        n_load = sum(len(x['pins']) for t, x, _ in lst if t == 'decap' and x['function'] == 'load')
        hf_spare = CELL_CLASS == 'hf' or n_hf > n_load
        for i, c in enumerate(caps):
            rc = i / (ncap - 1) if ncap > 1 else 0.5
            big = math.log10(far[c] / med) if far[c] and med else 0.0
            for j, (typ, x, anchor) in enumerate(lst):
                if typ == 'cell':
                    if hf_spare:
                        v = CELL_BASE + (0.5 if vcls[c] in ('hf', 'mid') else 0.3)
                    else:
                        # the loads' pins need every small ceramic: the converter takes the bulk ones, largest first,
                        # and a small one only if the loads leave it over
                        v = CELL_BASE + (CELL_HF_SCARCE if vcls[c] in ('hf', 'mid') else 0.5 + 0.1 * max(0.0, big))
                else:
                    v = 0.0               # pin counts enter through the quotas, not the score (layout check)
                    f = x['function']
                    if f in ('regulator_output', 'regulator_input'):
                        v += 0.5 + 0.5 * big          # sources and inputs take the larger capacitors
                    elif f in ('converter_output', 'converter_input'):
                        if not ((far[c] or 0) >= 9.9e-6 or b.nl.parts[c].capacitor.polarized):
                            S[(c, j)] = None      # an exclusive owner: only its eligible capacitors, never a leftover
                            continue
                        v += 0.5 + 0.5 * big
                    elif f == 'bypass':
                        v += 0.5 if vcls[c] in ('mid', 'bulk') else 0.0
                    elif f in ('load', 'split_supply'):
                        v += 0.3 if cls[c] == 'hf' else 0.0
                        if cls[c] == 'hf' and vcls[c] != 'hf':
                            v -= LOAD_BIG_HF   # a large value in a small body is HF-capable; loads take the small ones first
                    elif f == 'entry':
                        if not _entry_cap(b, c):
                            S[(c, j)] = None
                            continue
                        v += 1.0
                v += _affinity(b, c, anchor)
                if len(ranked) > 1 and j in rank_of:
                    v += RANK_W * (1.0 - abs(rc - rank_of[j]))
                S[(c, j)] = v
        quota = [CELL_QUOTA if t == 'cell' else (len(x['pins']) if x['function'] in ('load', 'split_supply') else x.get('quota', 1))
                 for t, x, _ in lst]
        count = [0] * ng
        owner = {}
        if TIE_ORDER == 'random':
            import random
            import zlib
            rnd = random.Random(zlib.crc32(str(rail).encode()))
            corder = {c: rnd.random() for c in caps}
            jorder = {j: rnd.random() for j in range(ng)}
            tie = lambda t: (-t[0], corder[t[1]], jorder[t[2]])   # noqa: E731
        else:
            tie = lambda t: (-t[0], _refkey(t[1]), t[2])          # noqa: E731
        for v, c, j in sorted(((v, c, j) for (c, j), v in S.items() if v is not None), key=tie):
            if c in owner or count[j] >= quota[j]:
                continue
            owner[c] = j
            count[j] += 1
            lst[j][1].setdefault('quota_caps', []).append(c)      # within quota: the ones a pin pairing may name
        for c in caps:
            if c in owner:
                continue
            ok = [j for j in range(ng) if S[(c, j)] is not None]
            if not ok:
                continue
            # leftovers: among the owners that score within 0.5 of the best, the one with the fewest capacitors
            # per pin (not always the first in reference order)
            top = max(S[(c, j)] for j in ok)
            near = [j for j in ok if S[(c, j)] >= top - 0.5]
            j0 = min(near, key=lambda j: (count[j] / max(1, quota[j]), -S[(c, j)], j))
            owner[c] = j0
            count[j0] += 1
        for c in caps:
            if c not in owner:
                continue
            sp = [S[(c, j)] + (math.log(quota[j]) if lst[j][0] == 'decap' else 0.0) if S[(c, j)] is not None else None
                  for j in range(ng)]
            mx = max(v for v in sp if v is not None)
            z = [math.exp(v - mx) if v is not None else 0.0 for v in sp]
            tz = sum(z)
            j0 = owner[c]
            lst[j0][1]['caps'].append(c)
            lst[j0][1]['caps_p'][c] = round(z[j0] / tz, 3)
        for j, (typ, x, _) in enumerate(lst):
            x['shared_by'] = ng
            if typ == 'cell' and not x['caps'] and CELL_DONATE:
                # a converter left without a capacitor while another converter on the rail holds two or more:
                # the other keeps the one that closes its loop and gives up the next (trellis-core: the first
                # of two bucks took both input capacitors and the second borrowed one of them)
                donors = [(k, y) for k, (t2, y, _) in enumerate(lst) if t2 == 'cell' and k != j and len(y['caps']) >= 2]
                spare = [(c, k, y) for k, y in donors for c in _hf_order(b.nl, y['caps'])[1:] if S[(c, j)] is not None]
                if spare:
                    c, k, y = max(spare, key=lambda t: (S[(t[0], j)], -_refkey(t[0])[1]))
                    y['caps'].remove(c)
                    y['caps_p'].pop(c, None)
                    if c in (y.get('quota_caps') or []):
                        y['quota_caps'].remove(c)
                    x['caps'], x['caps_p'], x['quota_caps'] = [c], {c: 0.5}, [c]
            if typ == 'cell' and not x['caps']:
                # more converters than capacitors: borrow the best-scoring one, flagged as shared
                c = max(caps, key=lambda c: S[(c, j)] if S[(c, j)] is not None else -99.0)
                x['caps'] = [c]
                x['caps_p'] = {c: 0.0}
                x['cap_shared'] = True


def _finish_cells(b: _B, cells):
    for c in cells:
        caps = _hf_order(b.nl, c['caps'])
        c['caps'] = caps
        rail, gnd = c['cap_rail'], c['cap_gnd']
        if isinstance(rail, tuple):              # an inverting cell's capacitor from its input to its negative rail
            rail = rail[0]
        # ret: the net the loop's input capacitor returns to (its terminal that is not the rail), read from the
        # capacitor: a buck's or a boost's ground; an inverting cell's ground, or its negative rail when the
        # capacitor sits between the input and the IC's reference (TI SLVA721). Without a capacitor, cap_gnd.
        c['ret'] = gnd
        if caps:
            hf = caps[0]
            c['ret'] = gnd if gnd in b.nl.parts[hf].nets else min(b.nl.parts[hf].nets - {rail})
            gpad = b.cap_pad(hf, c['ret'])
            c['loop'] = [[hf, b.cap_pad(hf, rail)]] + c['loop_core'] + [[hf, gpad]]
            if c.get('cap_shared'):
                c['evidence'].append(ev('count', f"no capacitor left for this converter on '{b.short(rail)}'; {hf} is shared", -1.0))
            elif c.get('shared_by', 1) > 1:
                c['evidence'].append(ev('count', f"{c['shared_by']} consumers on '{b.short(rail)}'; ownership {c['caps_p'].get(hf, 0):.2f}",
                                        0.0))
        else:
            c['loop'] = list(c['loop_core'])
            c['evidence'].append(ev('topology', f"no capacitor from '{b.short(rail)}' to ground: the loop is open", -2.0))
        c['confidence'] = round(min(c['confidence'], confidence(c['evidence'], prior=-0.5) + 0.0), 3) if not caps or c.get('cap_shared') \
            else c['confidence']
        for k in ('loop_core', 'cap_rail', 'cap_gnd', 'anchor', 'shared_by', 'quota_caps'):
            c.pop(k, None)


def decaps(b: _B, groups) -> list:
    out = []
    b.uncovered = []
    by_rail = defaultdict(list)
    for g in groups:
        by_rail[g['rail']].append(g)
    split_ok = {(g['ref'], r) for g in groups if g['function'] == 'split_supply' and g.get('caps') for r in g['rail']}
    for key, gs in by_rail.items():
        split = isinstance(key, tuple)
        n_pins = sum(len(g['pins']) for g in gs)
        ncap = len(b.caps_between(*key) if split else b.caps_on(key))
        for g in sorted(gs, key=lambda g: (_refkey(g['ref']), g['function'])):
            rail = key[0] if split else key
            mine = g.get('caps') or []
            if not mine:
                if g['function'] == 'load' and (g['ref'], rail) not in split_ok:
                    b.uncovered.append((g['ref'], rail, len(g['pins'])))
                continue
            ref = g['ref']
            ng = g.get('shared_by', len(gs))
            if split:
                gnd = key[1]
                gpins = sorted(g['return_pins'], key=_natkey)
            else:
                gnd = _decap_ground(b, ref, rail)
                gpins = sorted({p.number for p in b.nl.parts[ref].active_pins() if p.net == gnd}, key=_natkey)
            cls = {c: cap_class(b.nl.parts[c])[0] for c in mine}
            hf = [c for c in mine if cls[c] in ('hf', 'mid')]
            bulk = [c for c in mine if c not in hf]
            pins = sorted(g['pins'], key=_natkey)
            cp = g['caps_p']
            # a pin pairing only where the netlist decides it: one power pin, and capacitors this group owns with
            # p >= 0.5. Several pins on one net: the placer pairs each capacitor with the nearest pin.
            qc = [c for c in g.get('quota_caps') or [] if c in mine]
            # a load pins only its small ceramics (their place is at the pin); its bulk capacitors serve the rail
            pool = [c for c in qc if c in hf] if g['function'] in ('load', 'split_supply') else ([c for c in qc if c in hf] or qc)
            sure = [c for c in pool if cp.get(c, 0.0) >= 0.5]
            pin_caps = {pins[0]: sure} if len(pins) == 1 and sure and g['function'] != 'entry' else {}
            # bulk at a cable entry may sit anywhere on the rail: no pin of the connector claims it
            pairing = 'pin' if pin_caps else ('nearest_load' if g['function'] == 'entry' else 'nearest_pin')
            if g['function'] == 'entry':
                evs = [ev('topology', f"'{b.short(rail)}' enters through {ref}; polarized bulk capacitor(s) {', '.join(mine)}", MODERATE)]
            elif g['function'] in ('converter_output', 'converter_input'):
                evs = [ev('topology', f"bulk capacitor(s) {', '.join(mine)} on '{b.short(rail)}' at power inductor {ref} "
                                      f"({'output' if g['function'] == 'converter_output' else 'input'} filter of {g['cell']})", MODERATE)]
            else:
                evs = [ev('topology', f"{len(pins)} power pin(s) of {ref} on '{b.short(rail)}'", MODERATE)]
            if split:
                evs.append(ev('topology', f"capacitor(s) straight across {ref}'s supply pins ('{b.short(rail)}' to '{b.short(gnd)}')", STRONG))
                if ng > 1:
                    evs.append(ev('count', f"{ng} ICs share the {ncap} capacitor(s) across these rails", 0.0))
            elif ng == 1:
                evs.append(ev('topology', f"only consumer on the rail: all {ncap} capacitor(s) to ground serve it", STRONG))
            else:
                mp = sum(cp.values()) / len(cp)
                evs.append(ev('count', f"{ng} consumers share the rail ({n_pins} power pins, {ncap} caps); mean ownership {mp:.2f}",
                              math.log(max(mp, 0.05) / max(1 - mp, 0.05))))
                if _multi_sheet(b) and b.nl.parts[ref].sheet:
                    same = [c for c in mine if b.nl.parts[c].sheet == b.nl.parts[ref].sheet]
                    if same:
                        evs.append(ev('sheet', f"{len(same)} of the caps on {ref}'s schematic sheet '{b.nl.parts[ref].sheet}'", WEAK))
            if len(hf) >= len(pins):
                evs.append(ev('count', f"{len(hf)} HF caps for {len(pins)} pins", WEAK))
            conf_cap = min(b.r.nets[rail].confidence if rail in b.r.nets else 0.6, 0.97)
            if split:
                conf_cap = min(conf_cap, b.r.nets[gnd].confidence if gnd in b.r.nets else 0.6)
            sid = f"decap:{ref}:{b.short(rail)}" + (f"~{b.short(gnd)}" if split else '') + ('' if g['function'] == 'load' else f":{g['function']}")
            out.append(_struct('decap', sid, evs,
                               conf_cap=conf_cap, prior=0.0,
                               ic=ref, power_pins=pins, ground_pins=gpins, rail=rail, ground=gnd, caps=sorted(mine, key=_refkey),
                               caps_p=cp, hf_caps=hf, bulk_caps=bulk, pin_caps=pin_caps, pairing=pairing, function=g['function'],
                               shared_by=ng))
    return out


RG_MIN = 6          # identical loads on one rail that make a rail group
RG_MIN_SCARCE = 4   # ... or this many when the rail has fewer capacitors than those loads


def rail_groups(b: _B, groups, dec) -> list:
    """Rails that feed many identical loads (per-key LEDs, LED strings, sensor arrays). Which capacitor serves
    which of them is not in the netlist (reference order is a guess there), so the brief names the group and
    the placer pairs each capacitor with its nearest load; the decap structures of those loads say so
    (`rail_group`, pairing 'nearest_load', no pin pairs)."""
    by_rail = defaultdict(lambda: defaultdict(list))
    for g in groups:
        if g['function'] != 'load' or isinstance(g['rail'], tuple):
            continue
        value = b.nl.parts[g['ref']].value.strip().upper()
        if value not in ('', '~'):
            # one part number; footprint variants (rotated, reverse-mount) of it are the same load
            by_rail[g['rail']][(b.k(g['ref']), value)].append(g)
    out = []
    for rail, classes in sorted(by_rail.items()):
        _, gs = max(classes.items(), key=lambda t: (len(t[1]), t[0]))
        n, ncap_rail = len(gs), len(b.caps_on(rail))
        if not (n >= RG_MIN or (n >= RG_MIN_SCARCE and ncap_rail < n)):
            continue
        loads = sorted((g['ref'] for g in gs), key=_refkey)
        caps = sorted({c for g in gs for c in g.get('caps') or []}, key=_refkey)
        if not caps:
            continue                     # nothing to pair
        libs = sorted({b.nl.parts[x].lib_id.split(':')[-1] for x in loads})
        gcount = defaultdict(int)
        for c, gn in b.r.caps_to.get(rail, []):
            if c in caps:
                gcount[gn] += 1
        gnd = max(gcount, key=lambda n_: (gcount[n_], n_ == b.r.gnd)) if gcount else b.r.gnd
        basis = f"{n} identical loads ({b.nl.parts[loads[0]].value}, {' / '.join(libs[:3])}) on '{b.short(rail)}' with {len(caps)} capacitor(s)"
        evs = [ev('count', basis, STRONG if n >= RG_MIN else MODERATE)]
        if ncap_rail < n:
            evs.append(ev('count', f"fewer capacitors ({ncap_rail}) than loads ({n}) on the rail: each serves its neighbours", WEAK))
        sid = f"rg:{b.short(rail)}"
        out.append(_struct('rail_group', sid, evs, conf_cap=min(0.95, b.r.nets[rail].confidence if rail in b.r.nets else 0.6),
                           prior=0.0, rail=rail, ground=gnd, loads=loads, caps=caps, pairing='nearest_load', basis=basis))
        members = set(loads)
        for d in dec:
            if d['function'] == 'load' and d['rail'] == rail and d['ic'] in members:
                d['rail_group'] = sid
                d['pairing'] = 'nearest_load'
                d['pin_caps'] = {}
    return out


def _decap_ground(b: _B, ref, rail):
    part = b.nl.parts[ref]
    gnds = defaultdict(int)
    for p in part.active_pins():
        if p.net in b.g:
            gnds[p.net] += 1
    if not gnds:
        cap_g = defaultdict(int)
        for c, gn in b.r.caps_to.get(rail, []):
            cap_g[gn] += 1
        return max(cap_g, key=cap_g.get) if cap_g else b.r.gnd
    if len(gnds) > 1 and re.search(r'A(VDD|VCC)|VDDA|VCCA|VREF|ANA', b.short(rail)):
        ag = [n for n in gnds if b.r.nets[n].subrole == 'analog_ground']
        if ag:
            return ag[0]
    cap_g = defaultdict(int)
    for c, gn in b.r.caps_to.get(rail, []):
        cap_g[gn] += 1
    return max(gnds, key=lambda n: (cap_g.get(n, 0), gnds[n]))


# =============================================================================== crystals and oscillators
XIN_FN = re.compile(r'(XIN|X_?IN|^XI$|^X1$|OSC_?IN|OSC\d?_?IN|OSCI$|XTAL_?IN|XTAL1|XTALI|XTAL_?P|HSE_?IN|LSE_?IN|OSC32_?IN|CLKIN|EXTAL|XC1|XT1|XA|PH0|PC14|XTAL$)')
XOUT_FN = re.compile(r'(XOUT|X_?OUT|^XO$|^X2$|OSC_?OUT|OSC\d?_?OUT|OSCO$|XTAL_?OUT|XTAL2|XTALO|XTAL_?N|HSE_?OUT|LSE_?OUT|OSC32_?OUT|XTAL$|XC2|XT2|XB|PH1|PC15)')


CL_STATED = re.compile(r'(?:C_?L|load)\s*[=:]?\s*' + V.NUM + r'\s*p', re.I)
CL_ANY = re.compile(r'(?<![\d.])(\d{1,2}(?:\.\d)?)\s*pF', re.I)


def crystal_load(part, c_xin, c_xout):
    """(C_L pF, basis) of a crystal: stated in its value or fields ('16MHz 12pF', 'CL=9pF'), else from
    its load capacitors, C_L = C1 C2 / (C1 + C2) + C_stray (haslam.physics.priors.CRYSTAL_C_STRAY_PF);
    (None, why) when neither is known."""
    from haslam.physics.priors import CRYSTAL_C_STRAY_PF
    txt = ' '.join([part.value or ''] + [str(v) for k, v in part.fields.items() if k not in ('Datasheet', 'Footprint')])
    m = CL_STATED.search(txt) or CL_ANY.search(txt)
    if m and 3.0 <= float(m.group(1)) <= 40.0:
        return float(m.group(1)), f"stated in the crystal's text ('{m.group(0)}')"
    c1 = [c for c in c_xin if c] or None
    c2 = [c for c in c_xout if c] or None
    if c1 and c2:
        a, b = sum(c1) * 1e12, sum(c2) * 1e12
        if 1.0 <= a <= 100.0 and 1.0 <= b <= 100.0:
            cl = a * b / (a + b) + CRYSTAL_C_STRAY_PF
            return round(cl, 2), (f"load caps {a:g} and {b:g} pF in series plus {CRYSTAL_C_STRAY_PF:g} pF stray "
                                  f"(ST AN2867: C_L = C1 C2 / (C1 + C2) + C_s)")
    return None, "no C_L stated and no load capacitor on both crystal nets"


def crystals(b: _B) -> list:
    out = []
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        if pr.kind != 'crystal' or b.nl.parts[ref].dnp:
            continue
        part = b.nl.parts[ref]
        xn = sorted({p.net for p in part.active_pins() if p.net not in b.g}, key=str)
        if len(xn) < 2:
            continue
        xn = xn[:2] if len(xn) == 2 else xn
        evs = [ev('topology', f"crystal {ref} ({part.value}) between '{b.short(xn[0])}' and '{b.short(xn[1])}'", MODERATE)]
        side = {}
        series = {}
        for n in xn:
            ics = [p for p in b.nl.pins(n) if b.k(p.ref) in ('ic', 'module')]
            if ics:
                side[n] = (n, ics)
                continue
            for p in b.nl.pins(n):
                if b.k(p.ref) == 'resistor':
                    rp = b.nl.parts[p.ref]
                    o = b.nl.other_net(rp, n)
                    ohm = V.resistance(rp.value)
                    if o and o not in xn and o not in b.g and (ohm is None or ohm <= 10e3):
                        ics2 = [x for x in b.nl.pins(o) if b.k(x.ref) in ('ic', 'module')]
                        if ics2:
                            side[n] = (o, ics2)
                            series[n] = p.ref
        common = None
        if len(side) >= 2:
            refs = [set(x.ref for x in v[1]) for v in side.values()]
            inter = set.intersection(*refs)
            if inter:
                common = sorted(inter, key=_refkey)[0]
        if common is None:
            cand = [x.ref for v in side.values() for x in v[1]]
            common = cand[0] if cand else None
            if common:
                evs.append(ev('topology', f"only one crystal terminal reaches {common}", -1.0))
        if common is None:
            evs.append(ev('topology', 'no IC on the crystal nets', -2.0))
        xin = xout = None
        if common:
            pins = {n: [p for p in b.nl.parts[common].active_pins() if p.net == side[n][0]] for n in side if n in side}
            for n, ps in pins.items():
                for p in ps:
                    if XIN_FN.search(p.fn) and not XOUT_FN.search(p.fn):
                        xin = (n, p)
                    elif XOUT_FN.search(p.fn) and not XIN_FN.search(p.fn):
                        xout = (n, p)
            named = xin is not None or xout is not None
            if xin is None or xout is None:
                rest = [(n, ps[0]) for n, ps in pins.items() if ps and (not xin or n != xin[0]) and (not xout or n != xout[0])]
                for n, p in sorted(rest, key=lambda t: _natkey(t[1].number)):
                    if xin is None and (not series.get(n)):
                        xin = (n, p)
                    elif xout is None:
                        xout = (n, p)
                    elif xin is None:
                        xin = (n, p)
            if named:
                evs.append(ev('pinfunction', f"oscillator pins {', '.join(x[1].label for x in (xin, xout) if x)}", STRONG))
            elif xin and xout:
                evs.append(ev('pinfunction', 'IC pins on both crystal nets (unnamed: xin/xout order from pin numbers)', WEAK))
        # XIN side first: its cap is placed first and closest (crystals-clocks.md XTAL-CAP)
        loads, per_side = [], {}
        for n in sorted(xn, key=lambda n: (not (xin and n == xin[0]), not (xout and n == xout[0]))):
            mine = [c for c in b.caps_on(n) if c not in loads]
            if series.get(n):
                far = side[n][0]
                mine += [c for c in b.caps_on(far) if c not in loads and c not in mine]
            loads += mine
            per_side[n] = mine
        if loads:
            vals = [cap_class(b.nl.parts[c])[1] for c in loads]
            evs.append(ev('topology', f"load capacitors {', '.join(loads)} ({', '.join(V.si(v, 'F') for v in vals)})", MODERATE))
        fb = [p.ref for p in b.nl.pins(xn[0]) if b.k(p.ref) == 'resistor' and set(b.nl.parts[p.ref].nets) == set(xn[:2])]
        f = V.frequency(part.value) or V.frequency(' '.join(str(v) for v in part.fields.values())) or (pr.attrs.get('value_unstated') or {}).get('value')
        cl_pf, cl_basis = crystal_load(part, [cap_class(b.nl.parts[c])[1] for c in per_side.get(xin[0], [])] if xin else [],
                                       [cap_class(b.nl.parts[c])[1] for c in per_side.get(xout[0], [])] if xout else [])
        st = _struct('crystal', f"xtal:{ref}", evs, conf_cap=pr.kind_confidence, prior=0.0,
                     ic=common, xin=(xin[1].number if xin else None), xout=(xout[1].number if xout else None), crystal=ref,
                     load_caps=loads, load_caps_xin=(per_side.get(xin[0], []) if xin else []),
                     load_caps_xout=(per_side.get(xout[0], []) if xout else []), f_Hz=f, nets=xn, series_r=[series[n] for n in series], feedback_r=fb,
                     xin_fn=(xin[1].function if xin else None), xout_fn=(xout[1].function if xout else None),
                     C_L_pF=cl_pf, C_L_basis=cl_basis)
        if common and re.search(r'ESP32', b.nl.parts[common].text(), re.I):
            dmin = 2.0 if re.search(r'S3', b.nl.parts[common].text()) else 2.7
            st['budget'] = {'d_min': {'value': dmin, 'unit': 'mm', 'class': 'E5',
                                      'basis': 'Espressif hardware design guidelines, crystal distance from the chip (docs/topics/rules/crystals-clocks.md XTAL-DMIN)'}}
        out.append(st)
    return out


def oscillators(b: _B) -> list:
    out = []
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        if pr.kind != 'oscillator':
            continue
        part = b.nl.parts[ref]
        outs = [p for p in part.active_pins() if p.net not in b.g and p.net not in b.r.rails and
                (re.match(r'^(OUT\w*|CLK\w*|OUTPUT|Q|FOUT|CLKOUT)$', p.fn) or (not p.fn or p.fn == p.number) and p.number == '3')]
        if not outs:
            continue
        o = outs[0]
        loads = []
        series = None
        for p in b.nl.pins(o.net):
            if p.ref != ref and b.k(p.ref) in ('ic', 'module'):
                loads.append([p.ref, p.number])
            elif b.k(p.ref) == 'resistor':
                rp = b.nl.parts[p.ref]
                far = b.nl.other_net(rp, o.net)
                if far and far not in b.g and (V.resistance(rp.value) or 0) <= 200:
                    series = p.ref
                    loads += [[x.ref, x.number] for x in b.nl.pins(far) if b.k(x.ref) in ('ic', 'module')]
        evs = [ev('topology', f"oscillator {ref} output {o.label} on '{b.short(o.net)}'", MODERATE)]
        if loads:
            evs.append(ev('topology', f"drives {', '.join(r for r, _ in loads[:3])}", MODERATE))
        f = V.frequency(part.value) or V.frequency(' '.join(str(v) for v in part.fields.values())) or (pr.attrs.get('value_unstated') or {}).get('value')
        out.append(_struct('oscillator', f"osc:{ref}", evs, conf_cap=pr.kind_confidence, part=ref, out_net=o.net, out_pin=o.number,
                           loads=loads, series_r=series, f_Hz=f))
    return out


# =============================================================================== connector chains
PROTECT_SUBS = ('tvs', 'esd_array', 'zener')
EXTERNAL = {'usb': 'cable', 'power': 'cable', 'ethernet': 'cable', 'audio': 'cable', 'wire_to_board': 'cable', 'can': 'cable',
            'hdmi': 'cable', 'sfp': 'cable', 'header': 'cable', 'debug': 'cable', 'rf': 'antenna', 'board_to_board': None,
            'ffc_fpc': None, 'card': None}
SHIELD_FN = re.compile(r'^(SHIELD\w*|SH\d*|S\d|EH\d?|MH\d?|MP\d?|SHELL\w*|GND_?SHIELD|CASE|MOUNT\w*|FRAME|PE|EARTH)$')


def connector_chains(b: _B) -> list:
    out = []
    seen_shield = set()
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        if pr.kind != 'connector':
            continue
        part = b.nl.parts[ref]
        ext = EXTERNAL.get(pr.subtype, 'cable')
        for p in sorted(part.active_pins(), key=lambda x: _natkey(x.number)):
            n = p.net
            if not n:
                continue
            is_shield = bool(SHIELD_FN.match(p.fn)) or (b.r.nets.get(n) and b.r.nets[n].subrole == 'chassis')
            if n in b.g and not is_shield:
                continue
            if is_shield:
                if (ref, n) in seen_shield:
                    continue
                seen_shield.add((ref, n))
                bond, kind_b, evs = _shield_bond(b, ref, p, n)
                out.append(_struct('connector_chain', f"chain:{ref}:{p.number}", evs, conf_cap=pr.kind_confidence, prior=0.5,
                                   connector=ref, pin=p.number, net=n, chain=[[ref, p.number]] + [[x, b.pad_sel(x, n)] for x in bond],
                                   protection=[x for x in bond if b.k(x) in ('diode', 'varistor')], external=ext,
                                   connector_type=pr.subtype, series=[], pin_kind='shield', bond=bond, shield_bond=kind_b))
                continue
            chain, prot, series_parts, evs = _walk_chain(b, ref, p, n)
            if len(chain) < 2 or (ext is None and not prot):
                continue
            out.append(_struct('connector_chain', f"chain:{ref}:{p.number}", evs, conf_cap=pr.kind_confidence, prior=0.5,
                               connector=ref, pin=p.number, net=n, chain=chain, protection=prot, external=ext,
                               connector_type=pr.subtype, series=series_parts, protected=bool(prot),
                               pin_kind='power' if n in b.r.rails else 'signal'))
    return out


def _shield_bond(b: _B, cref, pin, net):
    """How a connector shield reaches the board's ground: directly, through parts (R, C, bead, TVS), or not."""
    if net in b.g and b.r.nets[net].subrole != 'chassis':
        return [], 'direct_to_ground', [ev('topology', f"shield pin {pin.label} on ground '{b.short(net)}' (direct bond)", MODERATE)]
    bond = []
    for p in b.nl.pins(net):
        if p.ref == cref:
            continue
        part = b.nl.parts[p.ref]
        o = b.nl.other_net(part, net)
        if o in b.g and b.k(p.ref) in ('resistor', 'capacitor', 'ferrite', 'inductor', 'diode', 'varistor', 'jumper', 'net_tie'):
            bond.append(p.ref)
    kinds = sorted({b.k(x) for x in bond})
    kind_b = ('rc_to_ground' if {'resistor', 'capacitor'} <= set(kinds) else '+'.join(kinds) + '_to_ground') if bond else 'floating'
    return bond, kind_b, [ev('topology', f"shield pin {pin.label} on '{b.short(net)}' bonded {kind_b.replace('_', ' ')}", MODERATE)]


def _walk_chain(b: _B, cref, pin, net):
    cell_parts = getattr(b, 'cell_parts', set())
    chain = [[cref, pin.number]]
    prot, series_parts = [], []
    evs = [ev('topology', f"connector pin {pin.label} on '{b.short(net)}'", WEAK)]
    seen_nets = {net}
    cur = net
    for depth in range(4):
        nxt = None
        ic_pins = []
        for p in sorted(b.nl.pins(cur), key=lambda x: _refkey(x.ref)):
            if p.ref == cref:
                continue
            k = b.k(p.ref)
            sub = b.sub(p.ref)
            if p.ref in cell_parts:
                continue
            o_clamp = b.nl.other_net(b.nl.parts[p.ref], cur) if k == 'diode' else None
            if (k == 'diode' and sub in PROTECT_SUBS and (sub == 'esd_array' or o_clamp is None or o_clamp in b.g or o_clamp in b.r.rails)) \
                    or k == 'varistor' or (k == 'diode' and _clamps(b, p.ref, cur)):
                if p.ref not in prot:
                    prot.append(p.ref)
                    chain.append([p.ref, p.number])
                    evs.append(ev('topology', f"{sub or k} {p.ref} on '{b.short(cur)}'", MODERATE))
            elif k in ('ic', 'module') and b.sub(p.ref) != 'esd_array':
                ic_pins.append(p)
        if ic_pins:
            ip = ic_pins[0]
            chain.append([ip.ref, ip.number])
            evs.append(ev('topology', f"reaches {ip.label}", WEAK))
            break
        for p in sorted(b.nl.pins(cur), key=lambda x: _refkey(x.ref)):
            k = b.k(p.ref)
            part = b.nl.parts[p.ref]
            if p.ref == cref or k not in ('resistor', 'ferrite', 'inductor', 'fuse', 'common_mode_choke', 'capacitor', 'diode', 'jumper', 'net_tie'):
                continue
            if p.ref in cell_parts:
                continue           # a converter's inductor or rectifier is the cell, not a cable filter
            if k == 'diode' and (b.sub(p.ref) in PROTECT_SUBS or _clamps(b, p.ref, cur)):
                continue
            o = _through(b, p.ref, cur)
            if o is None or o in seen_nets or o in b.g:
                continue
            if k == 'resistor' and (V.resistance(part.value) or 0) > 10e3:
                continue           # a pull resistor, not a series element
            if k == 'capacitor' and not (b.r.nets.get(cur) and b.r.nets[cur].role == 'high_speed'):
                continue           # only AC-coupling capacitors on fast lines count as series parts
            chain += [[p.ref, p.number], [p.ref, b.pad_sel(p.ref, o)]]
            series_parts.append(p.ref)
            evs.append(ev('topology', f"series {k} {p.ref} to '{b.short(o)}'", WEAK))
            nxt = o
            break
        if nxt is None:
            break
        seen_nets.add(nxt)
        cur = nxt
    return chain, prot, series_parts, evs


def _clamps(b: _B, ref, net):
    """A plain diode from a signal net to a ground or rail acts as a clamp; one from a supply input
    into a rail (OR-ing, reverse protection) is a series power part, not a clamp."""
    part = b.nl.parts[ref]
    o = b.nl.other_net(part, net)
    if o is None or not (o in b.g or o in b.r.rails) or b.sub(ref) not in ('signal', 'schottky') or net in b.r.rails:
        return False
    if o in b.r.rails and not any(b.k(p.ref) in ('ic', 'module') for p in b.nl.pins(net)):
        return False          # nothing on the input but the connector: the diode carries the supply
    return True


def _through(b: _B, ref, net):
    part = b.nl.parts[ref]
    if b.k(ref) == 'common_mode_choke':
        ps = [p for p in part.active_pins()]
        mine = [p for p in ps if p.net == net]
        if not mine:
            return None
        num = mine[0].number
        # windings 1-4/2-3 (KiCad L_CommonMode) unless numbering says 1-2/3-4
        pairs = {'1': '4', '4': '1', '2': '3', '3': '2'} if len(ps) == 4 else {}
        tgt = pairs.get(num)
        o = next((p.net for p in ps if p.number == tgt), None)
        return o
    return b.nl.other_net(part, net)


# =============================================================================== victims
def feedback_victims(b: _B) -> list:
    out = []
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        if pr.kind not in ('ic', 'module'):
            continue
        part = b.nl.parts[ref]
        if pr.subtype not in REGULATOR_SUBS + ('led_driver', 'motor_driver', None) and not any(SW_PIN.match(p.fn) for p in part.pins):
            continue
        for p in part.active_pins():
            nameless = unnamed(p) or p.fn == p.number
            # an unnamed pin is the feedback pin when its net is the tap of a resistive divider from a decoupled rail to
            # ground, by name (a net named FB) or by topology alone (name-audit gate 5: numbered FB nets)
            # the divider's top must be the converter's own output (the far end of its inductor, or a net its output
            # pin drives): a charger's thermistor divider from its REGN (BQ24195L TS) is a divider tap but not feedback
            outs = {o for sw, d in b.r.switch_nodes.items() if sw in part.nets for L in d.get('inductors', [])
                    for o in [b.nl.other_net(b.nl.parts[L], sw)] if o} | {x.net for x in part.active_pins() if OUT_PIN.match(x.fn)}
            by_topology = nameless and p.net not in b.g and any(
                b.k(q.ref) == 'resistor' and (o := b.nl.other_net(b.nl.parts[q.ref], p.net)) and o not in b.g and o in outs
                and b.r.caps_to.get(o) and _divider_tap(b, ref, o) is not None and _divider_tap(b, ref, o).net == p.net
                for q in b.nl.pins(p.net))
            if not (FB_PIN.match(p.fn) or (nameless and pr.subtype in REGULATOR_SUBS and re.search(r'(^|[^A-Z])V?FB([^A-Z]|$)', b.short(p.net)))
                    or (by_topology and (pr.subtype in REGULATOR_SUBS or any(SW_PIN.match(x.fn) for x in part.pins)
                                         or any(sw for sw in b.r.switch_nodes if sw in part.nets)))) \
                    or p.net in b.g:
                continue
            f = p.net
            if f in b.r.rails and not re.search(r'FB', b.short(f)):
                continue      # fixed-output part sensing its rail directly
            top = bot = None
            for q in b.nl.pins(f):
                if b.k(q.ref) != 'resistor':
                    continue
                o = b.nl.other_net(b.nl.parts[q.ref], f)
                if o is None:
                    continue
                if o in b.g:
                    bot = (q.ref, o)
                elif top is None or o in b.r.rails:
                    top = (q.ref, o)
            if not top and not bot:
                continue
            evs = [ev('pinfunction', f"feedback pin {p.label} on '{b.short(f)}'", STRONG)]
            loop = [[ref, p.number]]
            div = {}
            if top:
                loop.insert(0, [top[0], b.pad_sel(top[0], f)])
                div['top'], div['sense_net'] = top[0], top[1]
                div['r_top_ohm'] = V.resistance(b.nl.parts[top[0]].value)
            if bot:
                loop.append([bot[0], b.pad_sel(bot[0], f)])
                div['bottom'] = bot[0]
                div['r_bot_ohm'] = V.resistance(b.nl.parts[bot[0]].value)
            if top and bot:
                evs.append(ev('topology', f"divider {top[0]} (to '{b.short(top[1])}') / {bot[0]} (to ground)", STRONG))
                rt, rb = div['r_top_ohm'], div['r_bot_ohm']
                if rt and rb:
                    ratio = 1 + rt / rb
                    div['ratio'] = round(ratio, 4)
                    pat, vals = _table(part.text(), [(p_, v_) for p_, v_ in VREF_TABLE])
                    vrail = b.volts(top[1])
                    if vals:
                        div['vref_V'] = vals[0]
                        div['vref_source'] = 'table'
                        div['vout_implied_V'] = round(vals[0] * ratio, 3)
                        if vrail and abs(vals[0] * ratio - abs(vrail)) <= 0.06 * abs(vrail):
                            evs.append(ev('derived', f"Vref {vals[0]} V x {ratio:.3f} = {vals[0] * ratio:.2f} V matches '{b.short(top[1])}'", MODERATE))
                    elif vrail:
                        for vr in (0.5, 0.6, 0.765, 0.8, 0.9, 1.0, 1.21, 1.23, 1.25):
                            if abs(vr * ratio - abs(vrail)) <= 0.04 * abs(vrail):
                                div['vref_V'] = vr
                                div['vref_source'] = 'matched to the rail name'
                                div['vout_implied_V'] = round(vr * ratio, 3)
                                evs.append(ev('derived', f"a common Vref {vr} V x {ratio:.3f} matches '{b.short(top[1])}' ({vrail} V)", WEAK))
                                break
            cff = [q.ref for q in b.nl.pins(f) if b.k(q.ref) == 'capacitor' and top and top[1] in b.nl.parts[q.ref].nets]
            if cff:
                loop.append([cff[0], b.pad_sel(cff[0], f)])
                div['feedforward_cap'] = cff[0]
            out.append(_struct('victim', f"victim:feedback:{ref}:{p.number}", evs, conf_cap=0.95, prior=0.0,
                               **{'class': 'feedback', 'loop': loop, 'nets': [f], 'ic': ref, 'fb_pin': p.number, 'divider': div}))
    return out


def divider_victims(b: _B, taken: set) -> list:
    """Resistive dividers that are not regulator feedback: a node with one resistor from a rail, a switch
    node, a connector net or an analog net, and one resistor to ground, read by an IC or a connector
    (voltage monitors, back-EMF sense, thresholds). The node is high impedance: a victim."""
    out = []
    for m, nv in sorted(b.nl.nets.items()):
        if m in taken or m in b.g or m in b.r.rails or m in b.r.switch_nodes:
            continue
        res = [p for p in nv.pins if b.k(p.ref) == 'resistor' and len(b.nl.parts[p.ref].nets) == 2]
        if len(res) < 2 or len(res) > 3:
            continue
        top = bot = None
        for p in res:
            o = b.nl.other_net(b.nl.parts[p.ref], m)
            if o in b.g:
                bot = bot or p.ref
            elif o is not None:
                onr = b.r.nets.get(o)
                feeds = o in b.r.rails or o in b.r.switch_nodes or (onr and onr.role in ('analog', 'switch_node')) or \
                    any(b.k(q.ref) == 'connector' for q in b.nl.pins(o))
                if feeds and top is None:
                    top = (p.ref, o)
        if not top or not bot:
            continue
        others = [p for p in nv.pins if p.ref not in (top[0], bot)]
        if any(b.k(p.ref) == 'transistor' for p in others):
            continue          # a gate network, not a measurement
        readers = [p for p in others if b.k(p.ref) in ('ic', 'module', 'connector')]
        if not readers:
            continue
        src = (b.r.rails[top[1]].attrs.get('source') or {}) if top[1] in b.r.rails else {}
        # a cell's rail follows its charge, also where a charger is its source: a divider from it measures the cell
        cell = top[1] in b.r.nets and b.r.nets[top[1]].subrole == 'battery' or src.get('ref') in b.r.parts and b.sub(src['ref']) == 'charger'
        vtop = b.volts(top[1])
        analog_reader = any(ANALOG_PIN.match(p.fn) or any(ANALOG_PIN.match(x) for x in p.fn.split('/')) for p in readers
                            if b.k(p.ref) in ('ic', 'module'))
        if not cell and src.get('kind') in ('regulator', 'converter', 'internal', 'module', 'derived') and vtop is not None and abs(vtop) <= 5.5 \
                and not ANALOG_NET.search(b.short(m)) and not analog_reader:
            continue          # a strap or bias on a logic pin from a regulated rail, not a measurement
        rt, rb = V.resistance(b.nl.parts[top[0]].value), V.resistance(b.nl.parts[bot].value)
        evs = [ev('topology', f"divider {top[0]} from '{b.short(top[1])}' and {bot} to ground on '{b.short(m)}', read by {readers[0].label}",
                  MODERATE + 0.5)]
        if rt is not None and rb is not None and rt + rb > 0:
            evs.append(ev('value', f"ratio {rb / (rt + rb):.3f}", 0.3))
        loop = [[top[0], b.pad_sel(top[0], m)], [bot, b.pad_sel(bot, m)]] + [[p.ref, p.number] for p in readers[:2]]
        out.append(_struct('victim', f"victim:divider:{b.short(m)}", evs, conf_cap=0.9, prior=0.0,
                           **{'class': 'analog', 'subclass': 'divider', 'nets': [m], 'loop': loop,
                              'divider': {'top': top[0], 'bottom': bot, 'sense_net': top[1], 'r_top_ohm': rt, 'r_bot_ohm': rb,
                                          'ratio': round(rb / (rt + rb), 4) if rt and rb else None}}))
    return out


# the inputs of a current-sense amplifier, fuel gauge or controller by name: IN+/IN-, CSP/CSN (and a gauge's CSPL, CSPH),
# SRP/SRN, SENSE+, ISNS, ISP/ISN, RS+
SENSE_IN_PIN = re.compile(r'^(V?_?IN\d?_?[+\-PN]|[+\-]V?_?IN\d?|I?_?CS\d?_?([+\-]|[PN][LHAB]?)|SR[PN]\d?|IS\d?_?[+\-PN]|'
                          r'RS\d?_?[+\-PN]|[IV]?_?(SENSE?|SNS|SEN|SHUNT)_?\d?_?([+\-PNHL]|POS|NEG)?\d?|[+\-]I?SENSE)$')


def _tap_rank(b: _B, p) -> int:
    """How likely pin `p` measures the net it is on: a sense input by name 0, another analog input 1, a pin that says
    nothing 2, a logic pin 3, a supply, ground or open-drain pin tied to the net 4."""
    sem = b.r.sem(p)
    if SENSE_IN_PIN.match(p.fn):
        return 0
    if sem in ('ground', 'supply', 'supply_out') or p.ptype in ('open_collector', 'open_emitter', 'power_in', 'power_out'):
        return 4
    return 1 if sem == 'analog' or ANALOG_PIN.match(p.fn) else 3 if sem == 'signal' else 2


def _sense_taps(b: _B, ic, on_a, on_c):
    """(rank, pin on side a, pin on side c) of the two pins `ic` reads a shunt with: the best-ranked pin of each side, one
    wired straight to the net before one behind a filter resistor, then in pin order. A pin that names no measurement
    behind a resistor to ground, with the shunt's other side wired straight in, is on a pull-down, not a filter (5): filter
    resistors come in pairs. on_a, on_c: sense_victims' reach."""
    pin = {p.number: p for p in b.nl.parts[ic].pins if p.net}

    def rank(k, f, other):
        t = _tap_rank(b, pin[k])
        straight = any(r == ic and g is None for (r, _), g in other.items())
        return 5 if f and t > 1 and straight and any(n in b.g for n in b.nl.parts[f].nets) else t

    def side(reach, other, taken=None):
        return min((rank(k, f, other), f is not None, _natkey(k)) + (k,) for (r, k), f in reach.items()
                   if r == ic and (k != taken or sum(q[0] == ic for q in reach) == 1))
    pa = side(on_a, on_c)
    pc = side(on_c, on_a, pa[-1])
    return pa[0] + pc[0], pa[-1], pc[-1]


def sense_victims(b: _B) -> list:
    out = []
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        if pr.role != 'shunt':
            continue
        part = b.nl.parts[ref]
        act = part.active_pins()
        nets = sorted({p.net for p in act}, key=str)
        four = len(nets) >= 3 and len(act) >= 4
        if len(nets) < 2:
            continue
        if four:
            # Kelvin pads: the two nets carrying fewest pins elsewhere are the sense nets
            cnt = sorted(nets, key=lambda n: len(b.nl.pins(n)))
            sense_nets, power_nets = cnt[:2], cnt[2:]
        else:
            sense_nets, power_nets = nets[:2], nets[:2]
        a, c = sense_nets[0], sense_nets[1]
        # amplifier: an IC with pins on both sense nets, directly or through filter resistors (<= 1 kohm). A resistor
        # across the shunt (a second one in parallel) and another shunt are no filters: they lead to other currents' pins,
        # except the rest of a shunt made of two in series
        reach = {}                      # net -> {(ic, pin number): the filter resistor it is reached through, or None}
        for n in (a, c):
            reach[n] = {(p.ref, p.number): None for p in b.nl.pins(n) if b.k(p.ref) in ('ic', 'module')}
            for p in b.nl.pins(n):
                if b.k(p.ref) == 'resistor' and p.ref != ref and (
                        b.r.parts[p.ref].role != 'shunt' or {q.ref for q in b.nl.pins(n)} == {ref, p.ref}):
                    rp = b.nl.parts[p.ref]
                    o = b.nl.other_net(rp, n)
                    ohm = V.resistance(rp.value)
                    if o and o not in b.g and o not in nets and (ohm is not None and ohm <= 1e3):
                        for x in b.nl.pins(o):
                            if b.k(x.ref) in ('ic', 'module'):
                                reach[n].setdefault((x.ref, x.number), p.ref)
        amps = {r for r, _ in reach[a]} & {r for r, _ in reach[c]}
        taps = {r: _sense_taps(b, r, reach[a], reach[c]) for r in amps}
        evs = [ev('value', f"shunt {ref} ({part.value}, {V.si(pr.attrs.get('ohms'), 'Ω')})", STRONG)]
        if not amps:
            evs.append(ev('topology', 'no IC reads both sides', -1.0))
            amp = None
        else:
            amp = sorted(amps, key=lambda r: (b.sub(r) != 'current_sense', taps[r][0], _refkey(r)))[0]
            evs.append(ev('topology', f"{amp} ({b.nl.parts[amp].value}) reads both sides", STRONG))
        loop = [[ref, b.pad_sel(ref, a)]]
        filt = []
        if amp:
            _, pa, pc = taps[amp]
            loop += [[amp, pa], [amp, pc]]
            filt = [f for f in (reach[a][amp, pa], reach[c][amp, pc]) if f]
        loop.append([ref, b.pad_sel(ref, c)])
        low_side = any(n in b.g for n in power_nets)
        kelvin = 'four_terminal' if four else 'pad_inner_edge'
        if low_side and not four:
            evs.append(ev('topology', 'low-side shunt: the amplifier ground side must tap the shunt pad, not the plane', WEAK))
        out.append(_struct('victim', f"victim:sense:{ref}", evs, conf_cap=pr.confidence, prior=0.0,
                           **{'class': 'sense', 'loop': loop, 'nets': sense_nets, 'shunt': ref, 'ohms': pr.attrs.get('ohms'),
                              'amp': amp, 'kelvin': kelvin, 'filter': sorted(set(filt), key=_refkey), 'low_side': low_side,
                              'power_nets': power_nets}))
    return out


def analog_victims(b: _B, taken_nets: set) -> list:
    out = []
    for net, nr in sorted(b.r.nets.items()):
        if net in taken_nets:
            continue
        conf = nr.confidence if nr.role == 'analog' else nr.tags.get('analog', 0.0)
        if conf < 0.5 or (nr.role == 'clock' and nr.subrole == 'xtal'):
            continue
        sub = nr.subrole if nr.role == 'analog' else 'analog'
        cls = 'reference' if sub == 'reference' else 'feedback' if sub == 'feedback' else 'sense' if sub == 'sense' else 'analog'
        pins = [[p.ref, p.number] for p in b.nl.pins(net) if b.k(p.ref) in ('ic', 'module')]
        evs = list(nr.evidence)[:4]
        out.append(_struct('victim', f"victim:{cls}:{b.short(net)}", evs, conf_cap=conf, prior=0.0,
                           **{'class': cls, 'nets': [net], 'subclass': sub, 'ic_pins': pins}))
    return out


# =============================================================================== antennas
RF_PASS = ('capacitor', 'inductor', 'resistor', 'ferrite')


def antennas(b: _B) -> list:
    out = []
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        part = b.nl.parts[ref]
        is_ant = pr.kind == 'antenna'
        is_rfc = pr.kind == 'connector' and pr.subtype == 'rf'
        is_mod = pr.kind in ('module', 'ic') and re.search(r'WROOM|WROVER|MINI-1|C3-MINI|SUPERMINI|NORA-B1|BL54L|XBEE|XB24|ESP-\d\d|'
                                                            r'SC14CVMDECT|Pico\s*W|PicoW|XIAO.*(ESP32|nRF)|nRF52\d+-\w*module', part.text(), re.I)
        if not (is_ant or is_rfc or is_mod):
            continue
        evs = []
        feed = []
        match = []
        f = None
        if is_mod and not is_ant and not is_rfc:
            ant_pins = [p for p in part.active_pins() if re.search(r'(^|[^A-Z])(ANT|RF)', p.fn)]
            if ant_pins:
                continue     # module with an antenna pin: its antenna part or connector carries the structure
            evs.append(ev('table', f"module '{part.value}' with an integrated antenna", MODERATE))
            f = 2.45e9
            out.append(_struct('antenna', f"ant:{ref}", evs, conf_cap=pr.kind_confidence, part=ref, feed=[], f_Hz=f, integrated=True,
                               external=None))
            continue
        sig = [p for p in part.active_pins() if p.net not in b.g]
        if not sig:
            continue
        start = sig[0]
        feed = [[ref, start.number]]
        cur = start.net
        seen = {cur}
        ic_pin = None
        for depth in range(6):
            nxt = None
            for p in b.nl.pins(cur):
                if p.ref == ref:
                    continue
                k = b.k(p.ref)
                if k in ('ic', 'module'):
                    ic_pin = p
                    break
            if ic_pin:
                # shunt parts on the IC-side net belong to the match too
                for p in sorted(b.nl.pins(cur), key=lambda x: _refkey(x.ref)):
                    if p.ref not in match and b.k(p.ref) in RF_PASS and b.nl.other_net(b.nl.parts[p.ref], cur) in b.g:
                        match.append(p.ref)
                        feed.append([p.ref, p.number])
                break
            for p in sorted(b.nl.pins(cur), key=lambda x: _refkey(x.ref)):
                if p.ref == ref or p.ref in [x[0] for x in feed]:
                    continue
                k = b.k(p.ref)
                if k not in RF_PASS:
                    continue
                o = b.nl.other_net(b.nl.parts[p.ref], cur)
                if o is None:
                    continue
                if o in b.g:
                    match.append(p.ref)
                    feed.append([p.ref, p.number])
                    continue
                if o in seen:
                    continue
                if nxt is None:
                    feed += [[p.ref, p.number], [p.ref, b.pad_sel(p.ref, o)]]
                    match.append(p.ref)
                    nxt = o
            if nxt is None:
                break
            seen.add(nxt)
            cur = nxt
        if ic_pin:
            feed.append([ic_pin.ref, ic_pin.number])
            evs.append(ev('topology', f"feed reaches {ic_pin.label}", STRONG))
            t = b.nl.parts[ic_pin.ref].text()
            if re.search(r'LORA|RFM9|SX127|SX126|868|915', t, re.I):
                f = 868e6 if '868' in t else 915e6
            elif re.search(r'GPS|GNSS|L1', t):
                f = 1.575e9
            elif re.search(r'ESP|nRF|BLE|WiFi|2\.4|BL54|NORA|CC25|CC26', t, re.I):
                f = 2.45e9
        else:
            evs.append(ev('topology', 'feed does not reach an IC', -1.0))
        if re.search(r'2450|2\.4', part.text()):
            f = f or 2.45e9
        evs.insert(0, ev('lib_id' if is_rfc else 'value', f"{'RF connector' if is_rfc else 'antenna'} {ref} ({part.value})", STRONG))
        if match:
            evs.append(ev('topology', f"matching parts {', '.join(match[:5])}", WEAK))
        out.append(_struct('antenna', f"ant:{ref}", evs, conf_cap=pr.kind_confidence, part=ref, feed=feed, f_Hz=f, match=match,
                           integrated=False, external='antenna' if is_rfc else None))
    return out


# =============================================================================== heat
CONVERTER_ETA = 0.88            # a switching converter's efficiency when nobody states it (its loss prior)
HEAT_SOURCE_MIN_W = 0.1         # a part dissipating less is in the P_W map only, not a heat source


def heat(b: _B, cells, heat_models=None) -> tuple[list, dict]:
    """Heat sources with an E5 power estimate, and the per-part P_W map. heat_models (a dict, filled when given):
    {ref: the law and inputs of a regulator's or converter's loss}, which haslam.intent.facts.apply re-sizes the
    loss from when the facts state its volts, currents or efficiency (the brief's heat_models)."""
    heat_models = {} if heat_models is None else heat_models
    pw = {}
    out = []
    cell_by_ctrl = {c.get('controller'): c for c in cells if c.get('controller')}
    for ref, pr in b.r.parts.items():
        part = b.nl.parts[ref]
        P = basis = model = None
        if pr.kind == 'ic' and pr.subtype == 'regulator_linear':
            vin = vout = vin_net = vout_net = None
            for p in part.active_pins():
                if IN_PIN.match(p.fn) and b.volts(p.net):
                    vin, vin_net = b.volts(p.net), p.net
                if (OUT_PIN.match(p.fn) or b.r.sem(p) == 'supply_out') and b.volts(p.net):
                    vout, vout_net = b.volts(p.net), p.net
            vo = pr.attrs.get('vout', {}).get('value') if pr.attrs.get('vout') else None
            vout = vout or vo
            if vin and vout and vin > vout:
                pk = part.lib_id
                I_ = 0.8 if re.search(r'TO-?220|TO-?263|D2PAK', pk) else 0.5 if re.search(r'SOT-?223|TO-?252|DPAK', pk) else \
                    0.3 if re.search(r'SOT-?89|DFN|SON', pk) else 0.15
                P = round((vin - vout) * I_, 3)
                basis = f"(Vin {vin:g} - Vout {vout:g}) V x {I_:g} A, the load current assumed from the {part.package.text or 'package'} class"
                # what haslam.intent.facts.apply re-sizes the loss from once the facts state volts or current
                model = {'law': 'linear', 'vin': vin_net, 'vout': vout_net, 'vout_V': vout, 'I_A': I_}
        elif ref in cell_by_ctrl and cell_by_ctrl[ref]['class'] in ('buck', 'boost', 'inverting'):
            c = cell_by_ctrl[ref]
            ex = c['excite']
            vout = b.volts(c.get('vout') or '') if c.get('vout') else None
            if c.get('output_return'):
                ret = b.volts(c['output_return'])
                vout = vout - ret if vout is not None and ret is not None else None
            if ex.get('I') and (vout or ex.get('V')):
                # excite.I is the commutated current: a buck's output current, but a boost's input current and an
                # inverting stage's I_in + I_out. Priced as output current, a 5 V -> 12 V boost read 2.7x its loss
                vin = b.volts(c.get('vin') or '') if c.get('vin') else None
                share, top = 1.0, None
                if vout and vin and c['class'] != 'buck':
                    from haslam.physics import converter as CV
                    top = CV.topology_of(c['class'], c, vout, vin)[0]
                    share = CV.output_share(top, vin, vout, CONVERTER_ETA) if top else 1.0
                pout = abs(vout or ex['V']) * ex['I'] * share * (1 if vout else 0.5)
                P = round(pout * (1 - CONVERTER_ETA) / CONVERTER_ETA, 3)
                basis = f"conversion loss at 88% efficiency of {pout:.2f} W (I from {ex['basis'][0] if ex['basis'] else '?'}" + \
                    (f"; {share:.2f} of it reaches the output of a {top}" if share != 1.0 else "") + ")"
            model = {'law': 'converter', 'cell': c['id']}
        elif ref in cell_by_ctrl and cell_by_ctrl[ref]['class'] == 'half_bridge' and cell_by_ctrl[ref].get('integrated_switches'):
            # (a gate driver's external FETs carry the bridge's current, not the driver)
            ex = cell_by_ctrl[ref]['excite']
            if ex.get('I'):
                P = round(min(3.0, 0.15 * ex['I'] ** 1.5), 3)
                basis = f"integrated bridge conduction and switching loss, class estimate at {ex['I']:g} A"
            model = {'law': 'bridge', 'cell': cell_by_ctrl[ref]['id']}
        elif pr.kind == 'ic' and pr.subtype == 'fpga':
            n = len(part.active_pins())
            P = 2.0 if n > 300 else 1.0 if n > 100 else 0.3
            basis = f"FPGA class estimate by pin count ({n})"
        elif pr.kind == 'ic' and pr.subtype == 'phy':
            P = 0.4
            basis = 'PHY/bridge class estimate'
        elif pr.kind in ('ic', 'module') and pr.subtype == 'mcu' and len(part.active_pins()) > 100:
            P = 0.5
            basis = 'large MCU/SoC class estimate'
        if P is not None and P > 0:
            pw[ref] = (P, basis)
            if P >= HEAT_SOURCE_MIN_W:
                out.append(_struct('heat_source', f"heat:{ref}", [ev('derived', basis, MODERATE)], conf_cap=0.6, prior=0.0,
                                   part=ref, P_W=P, P_W_belief={'value': P, 'unit': 'W', 'class': 'E5', 'basis': basis,
                                                                'interval': [round(P / 3, 3), round(P * 3, 3)]}))
        if model is not None:
            heat_models[ref] = model
    return out, pw


def thermal_victims(b: _B) -> list:
    out = []
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        part = b.nl.parts[ref]
        cls = None
        if pr.kind == 'capacitor' and (part.capacitor.tech or '').startswith('aluminium'):
            cls, why = 'electrolytic', f"{part.capacitor.tech} body '{part.package.text}'"
        elif pr.kind in ('crystal', 'oscillator'):
            cls, why = 'crystal', f"{pr.kind} '{part.value}'"
        elif pr.kind == 'ic' and pr.subtype == 'reference':
            cls, why = 'reference', f"voltage reference '{part.value}'"
        elif pr.kind == 'thermistor' or (pr.kind in ('ic', 'module') and pr.subtype == 'sensor' and
                                          re.search(r'BME|BMP|SHT|HDC|Si70|TMP|MCP98|LM75|AT30TS|DS18|DHT|MAX318|MAX6675|temp|humid|press', part.text(), re.I)):
            cls, why = 'sensor', f"temperature/humidity/pressure sensing part '{part.value}'"
        elif pr.kind == 'battery':
            cls, why = 'battery', f"battery '{part.value}'"
        if cls:
            out.append(_struct('thermal_victim', f"tvictim:{ref}", [ev('derived', why, MODERATE)], conf_cap=pr.kind_confidence,
                               part=ref, **{'class': cls}))
    return out


def _implausible_vout(b: _B, ic, net, vo, vb, cells=()) -> str | None:
    """Why a divider's implied output cannot be the rail's voltage, or None: outside 0.3-60 V, above the
    lowest capacitor rating on the rail (the bound an estimate carries), or, for a step-down part, above
    its own input rail."""
    if not 0.3 <= vo <= 60.0:
        return f"implied {vo:g} V is outside 0.3-60 V"
    if str(vb.get('relative_to', '')).startswith('estimate') and vb.get('interval') and vo > vb['interval'][1] * 1.001:
        return f"implied {vo:g} V is above the rail's capacitor rating ({vb['interval'][1]:g} V)"
    if b.sub(ic) in ('regulator_linear', 'regulator_switching', 'regulator_module') and not b.r.switch_nodes.get(net):
        vin = [b.volts(p.net) for p in b.nl.parts[ic].active_pins() if p.net != net and IN_PIN.match(p.fn) and p.net in b.r.rails]
        vin = [x for x in vin if x]
        boost = any(c for c in cells if c.get('controller') == ic and c.get('class') == 'boost')
        if vin and not boost and vo > max(abs(x) for x in vin) * 1.02:
            return f"implied {vo:g} V is above the input rail ({max(abs(x) for x in vin):g} V) of a step-down part"
    return None


def _apply_dividers(b: _B, fb, cells):
    """A feedback divider with a known reference states its rail's voltage: Vout = Vref (1 + Rtop/Rbot).
    It fills rails whose voltage is unknown or only estimated, flags conflicts with a stated one, and
    refreshes the excitation of cells on those rails."""
    for v in fb:
        d = v.get('divider') or {}
        net, vo = d.get('sense_net'), d.get('vout_implied_V')
        if not net or not vo or net not in b.r.rails or d.get('vref_source') != 'table':
            continue
        nr = b.r.rails[net]
        vb = nr.attrs.get('volts') or {}
        src = f"feedback divider {d.get('top')}/{d.get('bottom')} x Vref {d.get('vref_V')} V of {v['ic']}"
        why = _implausible_vout(b, v['ic'], net, vo, vb, cells)
        if why:
            d['vout_dropped'] = why          # a misread value or a wrong pairing: say so, leave the rail as it was
            continue
        if vb.get('value') is None or str(vb.get('relative_to', '')).startswith('estimate'):
            nr.attrs['volts'] = belief(vo, 'V', src, round(vo * 0.95, 3), round(vo * 1.05, 3), lineage=[vb.get('relative_to', '')] if vb else [])
        elif abs(abs(vb['value']) - vo) > 0.08 * abs(vb['value']):
            vb.setdefault('lineage', []).append(f"conflict: {src} gives {vo:g} V")
    for c in cells:
        ex = c['excite']
        v = b.volts(c['rail'])
        vb = (b.r.nets.get(c['rail']).attrs.get('volts') or {}) if b.r.nets.get(c['rail']) else {}
        if c['class'] == 'inverting' and c.get('topology') != 'inverting_buck':
            # the switch swings from the input to the negative output: V_in + |V_out|
            vo = b.volts(c['vout'])
            v = v + abs(vo) if v is not None and vo is not None else None
            if v is not None and ex.get('V') != v:
                ex['V'] = v
                ex['basis'] = [x for x in ex['basis'] if not x.startswith('V ')] + \
                    [f"V = V_in + |V_out| from '{b.short(c['rail'])}' and '{b.short(c['vout'])}' (the switch's swing)"]
            continue
        if v is not None and ex.get('V') != v:
            ex['V'] = v
            ex['basis'] = [x for x in ex['basis'] if not x.startswith('V ')] + [f"V from '{b.short(c['rail'])}': {vb.get('relative_to', '')}"]
        elif v is not None and str(vb.get('relative_to', '')).startswith('estimate'):
            ex['basis'].append(f"V {v:g} V is an estimate from capacitor ratings")


def converters_without_cell(b: _B, cells) -> list:
    """ICs (or modules) with a pin on an inductor's switch node that are no cell's controller, on a switch node no
    cell claims: a converter haslam found the inductor of but could not build (a pin name its patterns miss, e.g.
    PVOUT before FRICTION #45), so neither the placer nor the evaluator prices its hot loop. One row per IC with
    the switch nets, the inductors, and the IC's pin names on them."""
    claimed = set()
    for c in cells:
        claimed |= set(c.get('sw_nets') or ([c['sw']] if c.get('sw') else []))
    ctrls = {c.get('controller') for c in cells if c.get('controller')}
    rows = {}
    for net, d in sorted(b.r.switch_nodes.items()):
        if d.get('kind') != 'inductor' or net in claimed:
            continue
        for p in b.nl.pins(net):
            pr = b.r.parts.get(p.ref)
            if pr is None or pr.kind not in ('ic', 'module') or p.ref in ctrls or p.ref in (d.get('inductors') or ()):
                continue
            r = rows.setdefault(p.ref, {'ic': p.ref, 'sw_nets': [], 'inductors': [], 'pins': []})
            if net not in r['sw_nets']:
                r['sw_nets'].append(net)
            r['inductors'] += [x for x in d.get('inductors') or () if x not in r['inductors']]
            lab = f"{p.number}:{p.fn}" if p.fn else str(p.number)
            if lab not in r['pins']:
                r['pins'].append(lab)
    return [rows[k] for k in sorted(rows, key=_refkey)]


# =============================================================================== entry
# a charger's supply-input pins (the bus its input FET passes on to PMID): VBUS, VAC1/VAC2, VIN, IN, ACIN, USBIN
_FEED_PIN = re.compile(r'^(VBUS|VAC|VIN|IN|ACIN|USBIN)\d?(_\d+)?$', re.I)


def _pmid_feeds(b: _B, cells):
    """rail_feed of a cell whose rail is its controller's PMID net (_vin_pins): the net of the controller's supply-input
    pin. The input (blocking) FET passes that bus to PMID, so PMID is at its volts (less the FET's drop), which
    haslam.circuit.resolve reads when PMID's own volts are only a prior. A buck's input behind an external blocking FET
    alike: the one rail that a transistor's channel joins to it."""
    for c in cells:
        ctrl, rail = c.get('controller'), c.get('rail')
        if rail and c.get('class') == 'buck' and (c.get('switches') or {}).get('high') not in (None, ctrl):
            own = {c['switches'].get(k) for k in ('high', 'low')}
            ups = {fet_terminals(b, p.ref, rail)[1] for p in b.nl.pins(rail) if b.k(p.ref) == 'transistor' and p.ref not in own}
            ups = {n for n in ups if n in b.r.rails and n not in b.g and n != rail}
            if len(ups) == 1:
                c['rail_feed'] = ups.pop()
                continue
        if not ctrl or not rail or ctrl not in b.nl.parts:
            continue
        pins = b.nl.parts[ctrl].active_pins()
        if not any(p.net == rail and re.match(r'^PMID\w*$', p.fn or '', re.I) for p in pins):
            continue
        feed = next((p.net for p in pins if p.net and p.net != rail and p.net not in b.g and _FEED_PIN.match(p.fn or '')),
                    None)
        if feed:
            c['rail_feed'] = feed


# the cells that a converter of a topology (haslam.circuit.part_limits) makes: a buck on a floating ground inverts, a boost also drives a
# SEPIC, Cuk or flyback stage, whose switch is the boost's
MAKES = {'buck': ('buck', 'inverting'), 'boost': ('boost',), 'SEPIC': ('boost',), 'inverting': ('inverting',), 'buck-boost': ('buck', 'boost', 'inverting')}


def _tell_topology(b: _B, cell):
    """Add to what is told of a cell's controller whose part number the facts state (PartRole.told) that its record is no converter of the cell's kind.
    The circuit around it decides the cell, and the cell stays."""
    ref = cell.get('controller')
    part = b.nl.parts.get(ref)
    rec = identity.kind_of(part_number_text(part)) if part is not None and part.filed else None
    if rec is None:
        return
    tops = [t for t in MAKES if t in limits(part_number_text(part)).get('topologies', ())]
    if isolated(part):
        what = 'an isolated converter, which switches nothing outside itself'
    elif tops and not any(cell['class'] in MAKES[t] for t in tops):
        what = f"a {' or '.join(tops)} converter"
    elif rec.subtype not in (*SWITCHER_SUBS, 'regulator_module', 'mcu', 'rf', None):
        what = rec.subtype
    else:
        return
    r = b.r.parts[ref]
    r.told = '; '.join(filter(None, (r.told, f"record {rec.who} says {what}, the board's circuit around it is a {cell['class']} cell ({cell['id']}): the "
                                             f"cell is kept, so the number or the circuit is wrong")))


def _tell_turned(b: _B, cells):
    """Tell where a stated converter's number turns a cell round. What its record or its name says is a vote for the cell's class, so the cell agrees with
    it by itself: the circuit is read again with the parts as the board file has them, and a cell of another class or direction is told of. The
    stated number wins, and the cell stays."""
    cells = [c for c in cells if c.get('controller') and b.nl.parts[c['controller']].filed]
    if not cells:
        return
    nl = b.nl.as_filed()
    own = {(c.get('controller'), c.get('sw')): c for c in commutation_cells(_B(nl, infer_roles(nl, b.r.inverting)))}

    def way(c):
        between = f" from {b.short(c['vin'])} to {b.short(c['vout'])}" if c.get('vin') and c.get('vout') else ''
        return f"a {c['class']}{between}"
    for c in cells:
        o = own.get((c['controller'], c.get('sw')))
        if o and o['class'] != c['class']:
            r, part = b.r.parts[c['controller']], b.nl.parts[c['controller']]
            r.told = '; '.join(filter(None, (r.told, f"with the stated {part_number_text(part)} its cell {c['id']} is {way(c)}; without it the "
                                                     f"circuit reads as {way(o)}: the stated number is kept, so check it")))


def find_structures(nl: Netlist, roles: Roles) -> dict:
    b = _B(nl, roles)
    cells = commutation_cells(b)
    boosts = {c['sw']: (c['rail'], next((x for x in (c['switches']['rectifier'], c['switches']['high'], c['controller'])
                                         if x and nl.parts[x].pins_on(c['rail'])), c['inductor']))
              for c in cells if c['class'] == 'boost' and not c.get('topology') and c.get('inductor')}
    if boosts:
        _rail_sources(nl, roles, boosts)
    for c in cells:
        _tell_topology(b, c)
    _tell_turned(b, cells)
    _pmid_feeds(b, cells)
    b.cell_parts = {x for c in cells for x in [c.get('inductor')] + list((c.get('switches') or {}).values()) if x and x != c.get('controller')}
    groups = _decap_groups(b, cells)
    allocate_caps(b, cells, groups)
    by_id = {c['id']: c for c in cells}
    for g in groups:
        if g['function'] in ('converter_output', 'converter_input') and g.get('caps') and g.get('cell') in by_id:
            by_id[g['cell']]['output_caps' if g['function'] == 'converter_output' else 'input_caps'] = sorted(g['caps'], key=_refkey)
    _finish_cells(b, cells)
    st = {'commutation_cells': cells}
    st['decaps'] = decaps(b, groups)
    st['rail_groups'] = rail_groups(b, groups, st['decaps'])
    st['uncovered'] = [{'ic': r, 'rail': n, 'pins': k} for r, n, k in getattr(b, 'uncovered', [])]
    st['converters_without_cell'] = converters_without_cell(b, cells)
    st['cells_not_priced'] = [
        {'cell': c['id'], 'why': f"no capacitor from '{b.short(c['rail'])}' to its ground closes the hot loop" if not c.get('caps')
         else f"only {len(c.get('loop') or [])} terminals of its hot loop were found"}
        for c in cells if not c.get('caps') or len(c.get('loop') or []) < 3]
    st['crystals'] = crystals(b)
    st['oscillators'] = oscillators(b)
    st['chains'] = connector_chains(b)
    fb = feedback_victims(b)
    _apply_dividers(b, fb, cells)
    se = sense_victims(b)
    taken = {n for v in fb + se for n in v.get('nets', [])}
    dv = divider_victims(b, taken)
    taken |= {n for v in dv for n in v['nets']}
    se = se + dv
    xv = []
    for x in st['crystals']:
        taken |= set(x['nets'])
        loop = ([[x['ic'], x['xin']]] if x['ic'] and x['xin'] else []) + [[x['crystal'], b.pads(x['crystal'], n)[0]] for n in x['nets'][:2]] + \
               ([[x['ic'], x['xout']]] if x['ic'] and x['xout'] else [])
        xv.append(_struct('victim', f"victim:crystal:{x['crystal']}", [ev('topology', f"crystal {x['crystal']} terminals (high impedance)", STRONG)],
                          conf_cap=x['confidence'], **{'class': 'crystal', 'nets': x['nets'][:2], 'loop': loop}))
    st['victims'] = fb + se + xv + analog_victims(b, taken)
    st['antennas'] = antennas(b)
    st['heat_models'] = {}
    hs, pw = heat(b, cells, st['heat_models'])
    pp, ph = power_paths(b, cells, groups)
    st['power_paths'] = pp
    have = {h['part']: i for i, h in enumerate(hs)}
    for h in ph:                       # a pass element's I^2 R joins the heat sources (the larger estimate wins)
        i = have.get(h['part'])
        if i is None:
            hs.append(h)
        elif h['P_W'] > hs[i]['P_W']:
            hs[i] = h
        if h['P_W'] > (pw.get(h['part']) or (0.0,))[0]:
            pw[h['part']] = (h['P_W'], h['P_W_belief']['basis'])
    st['heat_sources'] = hs
    st['P_W'] = pw
    st['thermal_victims'] = thermal_victims(b)
    return st


# =============================================================================== power paths (no switching)
# R_ds(on) of pass elements by part number (datasheet typical at Vgs = 10 V / 4.5 V for logic-level parts), E5
FET_RON_TABLE = [(r'IPT012N08N5', 1.2e-3), (r'IRF1018E', 8.4e-3), (r'DMG2305U', 52e-3), (r'DMG3415U', 39e-3), (r'DMP3013SFV', 13e-3),
                 (r'DMP6023LSS', 28e-3), (r'DMP510DL', 5.0), (r'AO3401', 50e-3), (r'AO3400', 30e-3), (r'SI2301', 110e-3),
                 (r'SI2302', 60e-3), (r'IRLML6402', 65e-3), (r'IRLML2502', 45e-3), (r'IRF9540', 0.2), (r'IRF540', 44e-3), (r'IRLZ44', 22e-3),
                 (r'BSC0\d\dN', 3e-3), (r'CSD1\d{4}', 5e-3), (r'PSMN\d', 5e-3), (r'NVMFS|NTMFS', 3e-3), (r'IPB\d|IPD\d', 5e-3)]
# rated current and on-resistance of load-switch, eFuse, power-mux and ideal-diode ICs (datasheet), E5
LOAD_SWITCH_TABLE = [(r'NCP4556\d', 24.0, 3.3e-3), (r'TPS2211\d|TPS22918', 2.0, 52e-3), (r'TPS22919', 1.5, 90e-3), (r'TPS2115', 1.25, 84e-3),
                     (r'TPS2121', 4.5, 56e-3), (r'TPS2116', 2.5, 40e-3), (r'TPS259\d', 4.0, 30e-3), (r'AP2280\d|AP22802', 2.0, 70e-3),
                     (r'AP2171|AP2191', 1.0, 100e-3), (r'AP2553|AP255\d', 2.5, 70e-3), (r'TPS205\d', 0.5, 70e-3), (r'SY6280', 2.0, 110e-3),
                     (r'LM66100', 1.5, 79e-3), (r'MIC20\d\d', 0.5, 90e-3), (r'RT9742', 1.5, 70e-3), (r'MAX17613', 3.0, 260e-3),
                     (r'SLG5NT', 4.0, 15e-3)]
FET_CLASS = [(r'TOLL|HSOF|LFPAK|D2PAK|TO-?263|TO-?247', 30.0, 2e-3), (r'TO-?220|DPAK|TO-?252', 10.0, 10e-3),
             (r'PowerPAK|PowerDI|SON|DFN|SO-?8|SOIC-?8|PG-|TDSON|SuperSO', 5.0, 10e-3), (r'SOT-?223|SOT-?89', 2.0, 50e-3),
             (r'SOT-?23|SOT-?323|SC-?70|SOT-?563|SOT-?723|DFN1006', 1.0, 80e-3)]
SMALL_FET = re.compile(r'BSS\d|2N7002|BS170|BS250|MMBF|NTR4003|DMG1012|FDV30\d|SI1\d{3}|PMV\d{2}X|NX\d{4}|DMN6\d|DMN2\d{3}U?W', re.I)
IN_SW_PIN = re.compile(r'^(P?VIN\d*|IN\d?|VIN_?[A-Z0-9]*|IN_?[12AB]|VBUS|VBAT|PVIN)$', re.I)
OUT_SW_PIN = re.compile(r'^(V?OUT\d*|OUT_?[A-Z0-9]*|VOUT_?[A-Z0-9]*|PVOUT)$', re.I)
CONN_CURRENT = {'usb': 3.0, 'power': 2.0, 'battery': 2.0, 'header': 1.0, 'wire_to_board': 1.0, 'board_to_board': 1.0}


def _gds(b: _B, ref):
    """{'G': net, 'D': net, 'S': net} of a MOSFET from its pin functions, or None."""
    by = {}
    for p in b.nl.parts[ref].active_pins():
        f = (p.fn or '')[:1].upper()
        if f in 'GDS' and (len(p.fn) == 1 or p.fn[1:].isdigit() or p.fn[1:2] in '_ '):
            by.setdefault(f, set()).add(p.net)
    if not all(len(by.get(k, ())) == 1 for k in 'GDS'):
        return None
    return {k: next(iter(v)) for k, v in by.items()}


def fet_ron(text, lib_id):
    """(ohm, basis) of a discrete FET's on-resistance from its text (FET_RON_TABLE) or its package class."""
    for rx_, r in FET_RON_TABLE:
        if re.search(rx_, text, re.I):
            return r, f"R_ds(on) {r * 1e3:g} mOhm for {re.search(rx_, text, re.I).group(0)} (table)"
    for rx_, _, r in FET_CLASS:
        if re.search(rx_, lib_id, re.I):
            return r, f"R_ds(on) {r * 1e3:g} mOhm, package class {re.search(rx_, lib_id, re.I).group(0)}"
    return 50e-3, 'R_ds(on) 50 mOhm, default class'


def _fet_ron(b: _B, ref):
    part = b.nl.parts[ref]
    return fet_ron(part.text(), part.lib_id)


def _power_net(b: _B, n, fet_nets=None) -> bool:
    """A net that carries supply current: a rail, a ground, or a net with IC supply pins, decoupling, or the
    main terminals of two or more power FETs (an OR node)."""
    if n in b.r.rails or n in b.g:
        return True
    if fet_nets and fet_nets.get(n, 0) >= 2:
        return True
    if b.r.caps_to.get(n):
        return True
    for p in b.nl.pins(n):
        if b.k(p.ref) in ('ic', 'module') and b.r.sem(p) in ('supply', 'supply_out'):
            return True
    return False


def _up_score(b: _B, n) -> float:
    """How much `n` looks like the supply side of a path (sources, input names) rather than the load side."""
    nr = b.r.rails.get(n)
    src = (nr.attrs.get('source') if nr else None) or {}
    sc = {'battery': 3.0, 'connector': 2.5, 'rectifier': 2.0, 'regulator': 2.0, 'converter': 2.0, 'module': 1.5, 'internal': 1.0,
          'derived': 1.0}.get(src.get('kind'), 0.0)
    s = b.short(n)
    if re.search(r'BAT|VIN|_IN\b|IN$|RAW|VBUS|USB|INPUT|SUPPLY|SRC', s):
        sc += 1.0
    if re.search(r'OUT|PROT|LOAD|SYS|_SW\b|SWITCHED|PACK', s):
        sc -= 0.75
    sc -= 0.1 * sum(1 for p in b.nl.pins(n) if b.k(p.ref) in ('ic', 'module') and b.r.sem(p) == 'supply')
    return sc


def _gate_drive(b: _B, q, g, d, s):
    """'ground' (gate held at ground: reverse-polarity protection), 'mirror' (a bipolar pair or an ideal-diode
    controller drives it), 'switch' (a GPIO, transistor, switch or driver turns it on and off) or None."""
    if g in b.g:
        return 'ground'
    parts = [p for p in b.nl.pins(g) if p.ref != q]
    kinds = {b.k(p.ref) for p in parts}
    for p in parts:
        pr = b.r.parts[p.ref]
        if pr.kind == 'ic' and re.search(r'ideal diode|LTC4412|LM5050|LTC435\d|LM7480|TPS2113|MAX40200', b.nl.parts[p.ref].text(), re.I):
            return 'mirror'
        if pr.kind == 'transistor' and pr.subtype in ('pnp', 'bjt') and len(set(b.nl.parts[p.ref].nets) & {d, s}) >= 1:
            return 'mirror'
    if 'ic' in kinds or 'module' in kinds or 'switch' in kinds or 'transistor' in kinds:
        return 'switch'
    res = [p for p in parts if b.k(p.ref) == 'resistor']
    for p in res:                      # a driver one resistor away: GPIO, switch, transistor, connector control pin
        o = b.nl.other_net(b.nl.parts[p.ref], g)
        if o and o not in b.g and o not in b.r.rails and o not in (d, s) and \
                any(b.k(x.ref) in ('ic', 'module', 'switch', 'transistor', 'connector') and x.ref != q for x in b.nl.pins(o)):
            return 'switch'
    if res and all(b.nl.other_net(b.nl.parts[p.ref], g) in b.g or b.nl.other_net(b.nl.parts[p.ref], g) in (s,) for p in res) and \
            any(b.nl.other_net(b.nl.parts[p.ref], g) in b.g for p in res):
        return 'ground'
    return None


def _path_current(b: _B, sws, rail_in, rail_out, series, ic=None, stages=None):
    """(I, basis) for a power path: fuse rating > load-switch table > shunt full scale > connector or FET class."""
    for f in series + [p.ref for n in (rail_in, rail_out) for p in b.nl.pins(n) if b.k(p.ref) == 'fuse']:
        v = b.nl.parts[f].value
        m = re.search(r'(?<![\d.])' + V.NUM + r'\s*(m?)A(?![a-z])', v)
        if m:
            amps = float(m.group(1)) * (1e-3 if m.group(2) else 1.0)
            return amps, f"fuse {f} rated {amps:g} A ('{v}')"
        m = re.search(r'MF-\w*?(\d{3})|0ZC[A-Z](\d{4})', v)
        if m:
            amps = int(m.group(1)) / 100 if m.group(1) else int(m.group(2)) / 100
            return amps, f"fuse {f} hold current {amps:g} A from its part number"
    if ic:
        for rx_, amps, _ in LOAD_SWITCH_TABLE:
            if re.search(rx_, b.nl.parts[ic].text(), re.I):
                return amps, f"{ic} rated {amps:g} A (table)"
    for sh in series:
        if b.r.parts[sh].subtype == 'shunt':
            ohm = b.r.parts[sh].attrs.get('ohms') or V.resistance(b.nl.parts[sh].value)
            if ohm:
                return round(0.05 / ohm, 2), f"shunt {sh} ({ohm * 1e3:g} mOhm) at an assumed 50 mV full scale"
    best = (1.0, 'default 1 A')
    conns = [b.r.parts[p.ref].subtype for n in (rail_in, rail_out) for p in b.nl.pins(n) if b.k(p.ref) == 'connector']
    if conns:
        amps = max(CONN_CURRENT.get(c or 'header', 1.0) for c in conns)
        best = (amps, f"connector class ({', '.join(sorted({c or 'header' for c in conns}))}) {amps:g} A")
    n_par = min(len(st_) for st_ in stages) if stages else 1
    for q in sws[:1]:
        for rx_, amps, _ in FET_CLASS:
            if re.search(rx_, b.nl.parts[q].lib_id, re.I) and amps * n_par > best[0]:
                best = (amps * n_par, f"package class of {q} ({re.search(rx_, b.nl.parts[q].lib_id, re.I).group(0)}) "
                                      f"{amps:g} A x {n_par} in parallel")
                break
    return best


PKG_WATTS = [(r'TOLL|HSOF|LFPAK|D2PAK|TO-?263|TO-?247', 5.0), (r'TO-?220|DPAK|TO-?252', 3.0),
             (r'PowerPAK|PowerDI|SON|DFN|SO-?8|SOIC-?8|PG-|TDSON|SuperSO', 2.0), (r'SOT-?223|SOT-?89', 1.0),
             (r'SOT-?23|SOT-?323|SC-?70|SOT-?563|SOT-?723|DFN1006', 0.35)]


def _dissipation_cap(b: _B, p):
    """The largest current the path's pass elements can carry at their package's dissipation (a designer who
    picked a SOT-23 FET with 5 ohm on-resistance did not plan amperes through it), or None."""
    if p.get('ic') or not p['ron']:
        return None
    worst = None
    for st_ in p['stages']:
        w = next((w for rx_, w in PKG_WATTS if re.search(rx_, b.nl.parts[st_[0]].lib_id, re.I)), None)
        if w is None:
            return None
        r1, _ = _fet_ron(b, st_[0])
        i_max = len(st_) * math.sqrt(w / r1)
        worst = i_max if worst is None else min(worst, i_max)
    return worst


def _path_series(b: _B, net):
    """Shunts and fuses continuing the path from `net` (an output into a connector through a shunt)."""
    out = []
    for p in b.nl.pins(net):
        k, sub = b.k(p.ref), b.r.parts[p.ref].subtype
        if (k == 'resistor' and sub == 'shunt') or k == 'fuse':
            out.append(p.ref)
    return sorted(set(out), key=_refkey)


def _low_side_load(b: _B, n, fets):
    """(supply rail, loop terminals) of the load a low-side switch returns through `n`: a connector with a pin
    on a rail (an off-board heater, motor, LED string), an on-board two-terminal load, or (only the rail) the
    cathode of a flyback diode; None when no rail is found."""
    others = [p for p in b.nl.pins(n) if p.ref not in fets]
    for p in others:
        if b.k(p.ref) == 'connector':
            up = next((q for q in b.nl.parts[p.ref].active_pins() if q.net in b.r.rails and q.net != n), None)
            if up:
                return up.net, [[p.ref, up.number], [p.ref, p.number]]
    for p in others:
        part = b.nl.parts[p.ref]
        o = b.nl.other_net(part, n)
        if o in b.r.rails and b.k(p.ref) in ('resistor', 'inductor', 'led', 'relay', 'heater', 'motor', 'buzzer', 'speaker') and \
                not (b.k(p.ref) == 'resistor' and (V.resistance(part.value) or 0) >= 1e3):
            return o, [[p.ref, b.pad_sel(p.ref, o)], [p.ref, p.number]]
    top = None
    for p in others:
        part = b.nl.parts[p.ref]
        if b.k(p.ref) == 'diode' and diode_side(part, n) == 'A' and b.nl.other_net(part, n) in b.r.rails:
            top = b.nl.other_net(part, n)
            break
    # a load wired to two single-pad terminals: the pad on `n` and its twin (same footprint) on a rail
    pads = [p for p in others if b.k(p.ref) == 'connector' and len(b.nl.parts[p.ref].active_pins()) == 1]
    for p in pads:
        lib = b.nl.parts[p.ref].lib_id
        rails = [top] if top else sorted(b.r.rails)
        for rn in rails:
            twin = next((q for q in b.nl.pins(rn) if q.ref != p.ref and b.k(q.ref) == 'connector' and
                         len(b.nl.parts[q.ref].active_pins()) == 1 and b.nl.parts[q.ref].lib_id == lib), None)
            if twin:
                return rn, [[twin.ref, twin.number], [p.ref, p.number]]
    return (top, []) if top else None


def _supply_caps(b: _B, rail, owned) -> list:
    """_path_caps of `rail`, or of the rail joined to it by a fuse, bead or 0 ohm link when it has none."""
    caps = _path_caps(b, rail, None, owned)
    if caps:
        return caps
    near = []
    for n, nr in sorted(b.r.rails.items()):
        src = nr.attrs.get('source') or {}
        if src.get('kind') == 'derived' and src.get('via') in ('fuse', 'ferrite', 'resistor', 'jumper', 'net_tie', 'shunt') and \
                src.get('upstream') == rail:
            near.append(n)
    src = b.r.rails[rail].attrs.get('source') or {} if rail in b.r.rails else {}
    if src.get('kind') == 'derived' and src.get('via') in ('fuse', 'ferrite', 'resistor', 'jumper', 'net_tie', 'shunt'):
        near.append(src.get('upstream'))
    for n in near:
        caps = _path_caps(b, n, None, owned) if n else []
        if caps:
            return caps
    return []


def _sw_pads(b: _B, ref, net, rx_=None):
    """The pass element's pads on `net`: for an IC its switch pins (VIN, VOUT), not control pins tied there."""
    if rx_ is not None:
        ps = sorted({p.number for p in b.nl.parts[ref].pins_on(net) if rx_.match(p.fn)}, key=_natkey)
        if ps:
            return ps[0] if len(ps) == 1 else ps
    return b.pad_sel(ref, net)


def _cap_owners(cells, groups) -> dict:
    """cap -> (owner reference, function, ownership probability) after the allocation."""
    owned = {}
    for g in groups or []:
        for c in g.get('caps') or []:
            owned[c] = (g['ref'], g['function'], (g.get('caps_p') or {}).get(c, 0.0))
    for c in cells:
        for x in c.get('caps') or []:
            owned[x] = (c.get('controller') or c['id'], 'cell', (c.get('caps_p') or {}).get(x, 0.0))
    return owned


def _path_caps(b: _B, net, ic, owned) -> list:
    """A power path's capacitors on `net`: the path IC's own, entry bulk and capacitors no consumer holds, up
    to 4; failing those, up to 2 of a regulator pin's or a converter filter's, or the one best capacitor a load or
    a cell holds, only to close the loop. Capacitors to a chassis ground (Y-capacitors) carry no path current."""
    chassis = {n for n in b.g if b.r.nets[n].subrole == 'chassis'}
    caps = [c for c, g_ in b.r.caps_to.get(net, []) if g_ not in chassis]
    hf = {c: i for i, c in enumerate(_hf_order(b.nl, caps))}

    def rank(c):
        ref, func, _ = owned.get(c, (None, None, 0.0))
        if ic and ref == ic:
            return 0
        if func is None or func == 'entry':
            return 1
        if func in ('regulator_input', 'regulator_output', 'converter_output', 'converter_input'):
            return 2
        return 3
    srt = sorted(caps, key=lambda c: (rank(c), hf[c]))
    if not srt:
        return []
    best = rank(srt[0])        # claim what nobody holds; borrow a held one only to close the loop
    return [c for c in srt if rank(c) <= max(best, 1)][:{0: 4, 1: 4, 2: 2}.get(best, 1)]


def power_paths(b: _B, cells, groups=None) -> tuple[list, list]:
    """Non-switching power paths (load switches, power muxes, ideal-diode OR, reverse-polarity FETs, FET banks):
    -> (power_path structures, heat_source structures)."""
    cell_parts = getattr(b, 'cell_parts', set()) | {c.get('controller') for c in cells}
    owned = _cap_owners(cells, groups)
    paths = []
    # ---- integrated load switches, eFuses, power muxes
    for ref, pr in sorted(b.r.parts.items(), key=lambda t: _refkey(t[0])):
        if pr.kind != 'ic' or pr.subtype != 'load_switch' or ref in cell_parts:
            continue
        part = b.nl.parts[ref]
        ins = sorted({p.net for p in part.active_pins() if IN_SW_PIN.match(p.fn) and p.net not in b.g and _power_net(b, p.net)})
        outs = sorted({p.net for p in part.active_pins() if OUT_SW_PIN.match(p.fn) and p.net not in b.g} - set(ins))
        if not ins or not outs:
            continue
        cls = 'power_mux' if len(ins) >= 2 else ('ideal_diode' if re.search(r'ideal diode|LM66100|LTC4412|TPS2113', part.text(), re.I)
                                                 else 'load_switch')
        _, _, ron = next(((a, i, r) for a, i, r in LOAD_SWITCH_TABLE if re.search(a, part.text(), re.I)), (None, None, 0.1))
        rbasis = (f"R_on {ron * 1e3:g} mOhm for {ref} (table)" if any(re.search(a, part.text(), re.I) for a, _, _ in LOAD_SWITCH_TABLE)
                  else 'R_on 100 mOhm, load-switch class')
        for rin in ins:
            paths.append({'class': cls, 'switches': [ref], 'stages': [[ref]], 'controller': ref, 'rail_in': rin, 'rail_out': outs[0],
                          'ron': ron, 'ron_basis': rbasis, 'ic': ref, 'group': ref if len(ins) >= 2 else None})
    # ---- discrete MOSFETs: banks (same drain and source) chained through middle nets
    fets = {}
    for ref, pr in b.r.parts.items():
        if pr.kind != 'transistor' or pr.subtype not in ('nmos', 'pmos', 'mosfet') or ref in cell_parts:
            continue
        t = _gds(b, ref)
        if not t or t['D'] == t['S'] or t['D'] in b.r.switch_nodes or t['S'] in b.r.switch_nodes:
            continue
        both = (t['D'] in b.r.rails or t['D'] in b.g) and (t['S'] in b.r.rails or t['S'] in b.g)
        if SMALL_FET.search(b.nl.parts[ref].text()) and not both:
            continue
        fets[ref] = t
    # FET groups joined through middle nets that reach both a rail and a ground are totem poles (CMOS logic,
    # half-bridges), not power paths
    term = lambda n: n in b.g or n in b.r.rails   # noqa: E731
    comp = {}
    for ref in sorted(fets):
        if ref in comp:
            continue
        stack, seen = [ref], {ref}
        while stack:
            x = stack.pop()
            for n in (fets[x]['D'], fets[x]['S']):
                if term(n):
                    continue
                for y, t in fets.items():
                    if y not in seen and n in (t['D'], t['S']):
                        seen.add(y)
                        stack.append(y)
        for x in seen:
            comp[x] = frozenset(seen)
    for grp in set(comp.values()):
        ends = {n for x in grp for n in (fets[x]['D'], fets[x]['S']) if term(n)}
        if len(grp) >= 2 and any(n in b.g for n in ends) and any(n not in b.g for n in ends):
            for x in grp:
                fets.pop(x, None)
    banks = defaultdict(list)
    fet_nets = defaultdict(int)
    for ref, t in fets.items():
        banks[frozenset((t['D'], t['S']))].append(ref)
        fet_nets[t['D']] += 1
        fet_nets[t['S']] += 1
    for ref, t in fets.items():
        # a low-side switch's drain: the return of an off-board load (a connector pin) or of an inductive load
        # (a flyback diode to a rail) carries the load current
        d = t['D'] if t['S'] in b.g else None
        if d and d not in b.g and not SMALL_FET.search(b.nl.parts[ref].text()) and any(
                b.k(p.ref) == 'connector' or (b.k(p.ref) == 'diode' and diode_side(b.nl.parts[p.ref], d) == 'A' and
                                               (b.nl.other_net(b.nl.parts[p.ref], d) in b.r.rails))
                for p in b.nl.pins(d)):
            fet_nets[d] += 1           # counts as a power net below (one more main terminal than its FETs)
    bank_nets = {k: tuple(sorted(k)) for k in banks}
    adj = defaultdict(list)
    for k, (a, c) in bank_nets.items():
        if _power_net(b, a, fet_nets) and _power_net(b, c, fet_nets):   # a pre-charge FET into a resistor is no stage
            adj[a].append(k)
            adj[c].append(k)
    used = set()
    for k in sorted(banks, key=lambda k: sorted(banks[k])):
        if k in used:
            continue
        a, c = bank_nets[k]
        chain, ends = [k], [a, c]
        # extend through a middle net that only FET main terminals (and gate/bias parts) touch: back-to-back banks
        def middle(n):
            if n in b.g or len(adj[n]) != 2:
                return False
            other = {p.ref for p in b.nl.pins(n)} - {q for kk in adj[n] for q in banks[kk]}
            return n not in b.r.rails or all(b.k(x) in ('resistor', 'capacitor', 'diode', 'test_point') for x in other)
        for i in (0, 1):
            n = ends[i]
            while middle(n):
                k2 = next(x for x in adj[n] if x not in chain)
                if k2 in used:
                    break
                chain.append(k2)
                a2, c2 = bank_nets[k2]
                n = c2 if a2 == n else a2
                ends[i] = n
        e0, e1 = ends
        if not (_power_net(b, e0, fet_nets) and _power_net(b, e1, fet_nets)) or e0 == e1:
            continue
        if e0 in b.g and e1 in b.g:
            continue
        if (e0 in b.g or e1 in b.g) and len(chain) >= 2:
            continue           # a totem pole from a rail to ground through a middle node: a logic gate or a half-bridge
        if (e0 in b.g or e1 in b.g) and len(chain) == 1:
            other = e1 if e0 in b.g else e0
            src = (b.r.rails.get(other).attrs.get('source') if other in b.r.rails else None) or {}
            if src.get('kind') in ('regulator', 'converter', 'battery', 'internal', 'module', 'rectifier') or \
                    (src.get('kind') == 'connector' and 'input connector' in (src.get('note') or '')):
                continue       # a FET straight across a supply rail is a crowbar or a clamp, not a load path
        used |= set(chain)
        sws = sorted({q for kk in chain for q in banks[kk]}, key=_refkey)
        q0 = banks[chain[0]][0]
        t0, sub = fets[q0], b.sub(q0)
        drive = _gate_drive(b, q0, t0['G'], t0['D'], t0['S'])
        if e0 in b.g or e1 in b.g:                       # low side: the load's return through the FET to ground
            rin, rout = (e1, e0) if e0 in b.g else (e0, e1)
        elif sub == 'pmos' and drive in ('mirror', 'ground') and len(chain) == 1:
            rin, rout = t0['D'], t0['S']                 # body diode forward: ideal diode or reverse-polarity PMOS
        elif sub == 'pmos' and drive == 'switch' and len(chain) == 1:
            rin, rout = t0['S'], t0['D']                 # high-side load switch
        else:
            rin, rout = (e0, e1) if _up_score(b, e0) >= _up_score(b, e1) else (e1, e0)
        if len(sws) >= 2 or len(chain) >= 2:
            cls = 'fet_bank'
        elif rout in b.g or (sub == 'nmos' and t0['S'] in b.g and t0['D'] not in b.g and drive == 'switch'):
            cls = 'fet_switch'
        elif drive == 'ground' or (sub == 'nmos' and t0['S'] in b.g):
            cls = 'reverse_polarity'
        elif drive == 'mirror':
            cls = 'ideal_diode'
        else:
            cls = 'fet_switch'
        stages = [sorted(banks[kk], key=_refkey) for kk in chain]
        ron, rb = 0.0, []
        for st_ in stages:
            r1, basis = _fet_ron(b, st_[0])
            ron += r1 / len(st_)
            rb.append(basis + (f", {len(st_)} in parallel" if len(st_) > 1 else ''))
        ctrl = None
        for p in b.nl.pins(t0['G']) if t0['G'] not in b.g and t0['G'] not in b.r.rails else ():
            if b.k(p.ref) in ('ic', 'module'):
                ctrl = p.ref
        if ctrl is None and t0['G'] not in b.g:
            for p in b.nl.pins(t0['G']):
                if b.k(p.ref) == 'resistor':
                    o = b.nl.other_net(b.nl.parts[p.ref], t0['G'])
                    if not o or o in b.g or o in b.r.rails:
                        continue             # a gate pull to ground or a rail names no controller
                    ctrl = next((x.ref for x in b.nl.pins(o) if b.k(x.ref) in ('ic', 'module')), None)
                    if ctrl:
                        break
        paths.append({'class': cls, 'switches': sws, 'stages': stages, 'controller': ctrl, 'rail_in': rin, 'rail_out': rout,
                      'ron': ron, 'ron_basis': '; '.join(rb), 'ic': None, 'group': None, 'drive': drive})
    # ---- OR groups: several paths into one output
    by_out = defaultdict(list)
    for p in paths:
        by_out[p['rail_out']].append(p)
    for out, ps in by_out.items():
        if len(ps) >= 2 and all(p['class'] in ('ideal_diode', 'reverse_polarity', 'power_mux', 'load_switch', 'fet_switch') for p in ps) \
                and out not in b.g:
            for p in ps:
                p['group'] = p['group'] or f"or:{b.short(out)}"
                if p['class'] in ('reverse_polarity',) and p.get('drive') != 'ground':
                    p['class'] = 'ideal_diode'
    # ---- structures
    out_s, heat_s = [], []
    for p in paths:
        rin, rout = p['rail_in'], p['rail_out']
        gnd = b.r.gnd if rout not in b.g else rout
        series = _path_series(b, rout) + [x for x in _path_series(b, rin) if x not in _path_series(b, rout)]
        caps_in = _path_caps(b, rin, p['ic'], owned) if rin not in b.g else []
        caps_out = _path_caps(b, rout, p['ic'], owned) if rout not in b.g else []
        if rout not in b.g and (caps_in or caps_out):   # the ground the path's capacitors return to (a BMS's BAT-)
            c0, n0 = (caps_in[0], rin) if caps_in else (caps_out[0], rout)
            gnd = min(b.nl.parts[c0].nets - {n0}, default=gnd)
        sw0 = p['switches'][0]
        last = p['stages'][-1][0]
        loop, top, load_terms = [], rin, []
        if rout in b.g:
            # low side: the load hangs between a supply rail and the drain; the loop closes through the load's
            # terminals (a connector's two pins, or an on-board load) and that rail's capacitor
            ld = _low_side_load(b, rin, set(p['switches']))
            if ld:
                top, load_terms = ld
                caps_in = _supply_caps(b, top, owned)
        if caps_in:
            cnet = top if top in b.nl.parts[caps_in[0]].nets else min(b.nl.parts[caps_in[0]].nets - b.g, default=top)
            loop.append([caps_in[0], b.cap_pad(caps_in[0], cnet)])
        loop += load_terms
        loop += [[sw0, _sw_pads(b, sw0, rin, IN_SW_PIN if p['ic'] else None)],
                 [last, _sw_pads(b, last, rout, OUT_SW_PIN if p['ic'] else None)]]
        if caps_out:
            loop += [[caps_out[0], b.cap_pad(caps_out[0], rout)], [caps_out[0], b.cap_pad(caps_out[0], min(b.nl.parts[caps_out[0]].nets - {rout}))]]
        if caps_in:
            loop.append([caps_in[0], b.cap_pad(caps_in[0], min(b.nl.parts[caps_in[0]].nets - {cnet}))])
        I_, ibasis = _path_current(b, p['switches'], rin, rout, series, p['ic'], p['stages'])
        cap = _dissipation_cap(b, p)
        if cap is not None and cap < I_:
            ibasis = f"{ibasis}, capped at {cap:.2g} A by what the pass element(s) can dissipate"
            I_ = round(cap, 3)
        V_ = b.volts(top) if top not in b.g else b.volts(rout)
        P_ = round(I_ ** 2 * p['ron'], 4)
        evs = [ev('topology', f"{p['class'].replace('_', ' ')}: {', '.join(p['switches'])} from '{b.short(rin)}' to '{b.short(rout)}'", STRONG)]
        if p.get('drive'):
            evs.append(ev('topology', f"gate drive: {p['drive']}", WEAK))
        if load_terms:
            evs.append(ev('topology', f"low side: the load between '{b.short(top)}' and '{b.short(rin)}' ({load_terms[0][0]})", WEAK))
        if not caps_in or (not caps_out and rout not in b.g):
            evs.append(ev('topology', 'no capacitor on one side: the loop closes off the board', -1.0))
        if p['group']:
            evs.append(ev('topology', f"one of several paths into '{b.short(rout)}' (group {p['group']})", 0.0))
        pid = f"path:{'+'.join(st_[0] for st_ in p['stages'])}" + (f":{b.short(rin)}" if p['ic'] and p['group'] else '')
        out_s.append(_struct('power_path', pid, evs, conf_cap=0.9, prior=0.5,
                             **{'class': p['class'], 'switches': p['switches'], 'stages': p['stages'], 'controller': p['controller'],
                                'rail_in': rin, 'rail_out': rout, 'gnd': gnd, 'series': series, 'caps_in': caps_in,
                                'caps_out': caps_out, 'loop': loop, 'group': p['group'],
                                'excite': {'V': V_, 'I': I_, 'basis': [ibasis], 'I_belief': belief(I_, 'A', ibasis, round(I_ / 3, 3), I_)},
                                'R_on_ohm': belief(round(p['ron'], 6), 'ohm', p['ron_basis'],
                                                   *((round(p['ron'] * 0.8, 6), round(p['ron'] * 1.5, 6)) if 'table' in p['ron_basis']
                                                     else (round(p['ron'] * 0.5, 6), round(p['ron'] * 2.0, 6)))),
                                'P_W': P_}))
        for st_ in p['stages']:
            rons = {q: ((p['ron'], p['ron_basis']) if p['ic'] else _fet_ron(b, q)) for q in st_}
            g_sum = sum(1 / max(r, 1e-9) for r, _ in rons.values())
            for q in st_:
                r1, rbasis = rons[q]
                # parallel switches share the current by their conductance (equal R_on: I/n each); an even split put
                # a 20 mOhm FET's beside a 10 mOhm one at 0.5 W instead of 0.22 W and over-counted the stage's loss
                Iq = I_ * (1 / max(r1, 1e-9)) / g_sum
                Pq = round(Iq ** 2 * r1, 4)
                if Pq >= 0.05:
                    basis = f"I_q^2 x R_on: I {I_:g} A ({ibasis}) over {len(st_)} parallel by conductance ({Iq:.3g} A), {rbasis}"
                    heat_s.append(_struct('heat_source', f"heat:{q}", [ev('derived', basis, MODERATE)], conf_cap=0.6, prior=0.0,
                                          part=q, P_W=Pq, P_W_belief={'value': Pq, 'unit': 'W', 'class': 'E5', 'basis': basis,
                                                                      'interval': [round(Pq / 9, 4), round(Pq, 4)]}))
    best = {}           # one heat source per pass element (a power mux's paths share their IC; one conducts at a time)
    for h in heat_s:
        if h['part'] not in best or h['P_W'] > best[h['part']]['P_W']:
            best[h['part']] = h
    return out_s, [h for h in heat_s if best[h['part']] is h]
