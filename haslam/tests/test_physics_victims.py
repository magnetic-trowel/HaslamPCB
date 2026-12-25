# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The placer's coupling term judges a victim pin by the evaluator's receiver (haslam.physics.victims)."""
import math

import pytest

from haslam.em.cprice import edge_gain, rx_gain
from haslam.excite import receivers as RX
from haslam.excite.harm import pair_u
from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs
from haslam.physics.victims import divider_ohm

from place_terms_fixtures import buck_board, fp

FSW = 5e5


def _board(fn='FB', sub='regulator_switching', cls='feedback', kind='ic', f_sw=FSW, pins=None, extra=(), divider=True):
    """The buck board with its sense divider read by a pin named fn: the controller's own (pin 4) for a feedback net,
    else pin 1 of another part, U2 (a victim inside the aggressor's own cell is not priced)."""
    b, brief = buck_board()
    u = next(f for f in b.footprints if f.ref == 'U1')
    for p in u.pads:
        if p.number == '4':
            p.net, p.pinfunction = ('SENS', fn) if cls == 'feedback' else (None, '')
        elif p.number in '123':
            p.pinfunction = {'1': 'VIN', '2': 'SW', '3': 'GND'}[p.number]
    if cls != 'feedback':
        u2 = fp('U2', 'Package_SO:SOIC-8', [('1', 'SENS', -2.5, 0.0, 0.6, 1.5), ('2', 'GND', 2.5, 0.0, 0.6, 1.5)], 26.0, 9.0)
        u2.pads[0].pinfunction = fn
        b.footprints.append(u2)
        brief['parts']['uuid-U2'] = {'ref': 'U2', 'kind': kind, 'subtype': sub, 'role': 'ic'}
    b.footprints.extend(extra)
    brief['parts']['uuid-U1'].update(kind='ic', subtype='regulator_switching')
    if pins:
        brief['parts']['uuid-U1' if cls == 'feedback' else 'uuid-U2']['pins'] = pins
    for f in extra:
        brief['parts'][f.uuid] = {'ref': f.ref, 'kind': 'capacitor', 'role': 'filter'}
    for s in brief['structures']:
        if s['kind'] == 'commutation_cell':
            s['excite'] = dict(s['excite'], f_sw_Hz=f_sw)
        if s['kind'] == 'victim':
            s['class'] = cls
            if divider:
                s['divider'] = dict(r_top_ohm=1e5, r_bot_ohm=1e4, vref_V=0.8)
    return b, brief


def _victim(b, brief):
    T = Terms(b, brief, knobs=Knobs(jit='off'))
    assert not T.warnings
    s = next((s for s in T.structs if s.kind == 'coupling'), None)
    row = next((r for r in T.breakdown(T.bv.pose0()) if r['kind'] == 'coupling'), None)
    return s, row


def test_a_feedback_pin_is_behind_its_loops_crossover():
    s, row = _victim(*_board())
    c = s.comps[0]
    f = RX.LOOP_R[0] * FSW
    # the evaluator's effect of 1 nH of mutual inductance, in mV
    val = {'I_A': 3.3, 't_i_s': 5e-9, 'f_sw_Hz': FSW}
    _, d = pair_u('victim', 0.008, 2 * math.pi * FSW * 1e-9, 1e-9, val, (0.008, f))
    assert c.k_l == pytest.approx(d['effect'] * 1e3)
    assert c.k_l < 0.01 * c.didt * 1e3               # a 5 ns spike is far beyond a 50 kHz crossover
    assert s.alloc.value == pytest.approx(8.0)       # 1 % of the divider's 0.8 V reference
    assert row['info']['receivers'][0]['kind'] == 'loop'
    assert c.zv == pytest.approx(divider_ohm(dict(r_top_ohm=1e5, r_bot_ohm=1e4))) == pytest.approx(1e6 / 110)


def test_a_sampling_input_sees_the_spike():
    s, _ = _victim(*_board(fn='PA0', sub='mcu', cls='analog'))
    c = s.comps[0]
    assert c.k_c3 == 0.0 and s.alloc.value == pytest.approx(1.0)
    assert c.k_l >= c.didt * 1e3                     # the whole edge, and the fundamental beside it


def test_the_facts_state_a_fast_receiver():
    slow, _ = _victim(*_board())
    fast, _ = _victim(*_board(pins={'FB': {'f_c_Hz': 3e7}}))      # a comparator-like (constant on-time) input
    assert fast.comps[0].k_l > 50 * slow.comps[0].k_l
    assert fast.comps[0].k_c3 > 50 * slow.comps[0].k_c3


def test_facts_pins_reach_the_brief():
    from haslam.intent.facts import apply
    _, brief = _board()
    apply(brief, {'parts': {'U1': {'pins': {'FB': {'f_c_Hz': 3e7}}}}})          # refused before: 'a value is a number'
    assert brief['parts']['uuid-U1']['pins'] == {'FB': {'f_c_Hz': 3e7}}


def test_an_output_is_no_victim_and_an_unread_net_keeps_its_class():
    assert _victim(*_board(fn='PGOOD', cls='analog'))[0] is None
    s, _ = _victim(*_board(kind='connector', sub=None, cls='analog'))
    c = s.comps[0]
    assert s.alloc.value == 1.0 and c.k_l == pytest.approx(c.didt * 1e3) and c.k_c3 == 0.0


def test_a_capacitor_on_the_victims_net_takes_the_charge():
    cap = fp('C9', 'Capacitor_SMD:C_0402_1005Metric', [('1', 'SENS', -0.5, 0.0, 0.5, 0.55), ('2', 'GND', 0.5, 0.0, 0.5, 0.55)],
             29.0, 14.0)
    cap.value = '1nF'
    bare, _ = _victim(*_board(fn='PA0', sub='mcu', cls='analog'))
    held, _ = _victim(*_board(fn='PA0', sub='mcu', cls='analog', extra=[cap]))
    added = held.comps[0].k_c2 - bare.comps[0].k_c2
    assert added == pytest.approx(1e-9 / (1 + 0.45e-9 * 1e-9 / 5e-9 ** 2) * 1e12)     # 1 nF behind an 0402's ESL


def test_the_capacitive_kernel_is_the_evaluators_pole():
    """cap_one's k3 against haslam.em.cprice: the spike lasts t + R C and passes a single pole at f."""
    import numpy as np
    from haslam.physics import _kernels as KN
    one = lambda v: np.array([v], float)
    a = (one(0.0), one(0.0), one(4.0))
    v = (one(3.0), one(0.0), one(0.5))
    h, er, t, R, f, V, cx = 0.2, 4.3, 5e-9, 9e3, 5e4, 50.0, 100.0
    ca, cv = one(KN.cext(4.0, h)), one(KN.cext(0.5, h))
    raw = KN.cap_one(*a, ca, *v, cv, h, er, 0, V, t / R * 1e12 + cx, 0.0, 1.0, 2.0)
    got = KN.cap_one(*a, ca, *v, cv, h, er, 0, V, t / R * 1e12 + cx, 2e-12 * math.pi * f * R, 1.0, 2.0)
    cm = KN.patches_cm_pre(*a, ca, *v, cv, h, KN.EPS0)
    C = (cm + KN.cself(0.5, h, er) + 5.0 + cx) * 1e-12
    assert got / raw == pytest.approx(rx_gain(f, t, R * C), rel=1e-6)
    assert raw == pytest.approx(1e3 * cm * 1e-12 * edge_gain(V, t, R, C), rel=0.05)
