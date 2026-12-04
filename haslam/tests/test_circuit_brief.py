# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The physics brief (haslam.circuit.brief): the agreed shape, uuid keys, and independence from positions."""
import copy
import json
import os
import random

import pytest
from circuit_fixtures import C, IC, R, board, buck_board, fp, mcu_parts

from haslam.circuit.brief import build

KINDS = {'commutation_cell', 'decap', 'crystal', 'oscillator', 'connector_chain', 'victim', 'heat_source', 'thermal_victim', 'antenna',
         'power_path', 'rail_group'}
NET_ROLES = {'ground', 'rail', 'switch_node', 'clock', 'high_speed', 'analog', 'rf', 'reset', 'boot', 'signal', 'no_connect'}
REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def _strip_runtime(b):
    b = copy.deepcopy(b)
    b['summary'].pop('runtime_s', None)
    return b


def test_brief_shape_and_uuid_members():
    b = build(board(buck_board() + mcu_parts()))
    json.dumps(b)                                          # JSON-ready
    uuids = set(b['parts'])
    assert all(u.startswith('uuid-') for u in uuids)
    assert {d['role'] for d in b['nets'].values()} <= NET_ROLES
    assert b['nets']['+3V3']['role'] == 'rail' and b['nets']['+3V3']['volts'] == 3.3
    for s in b['structures']:
        assert s['kind'] in KINDS and s['id'] and 0.0 <= s['confidence'] <= 1.0 and isinstance(s['evidence'], list)
        for u in s['members_ref']:
            assert u in uuids
    cell = next(s for s in b['structures'] if s['kind'] == 'commutation_cell')
    assert cell['class'] == 'buck' and {'rail', 'sw', 'gnd', 'loop', 'excite'} <= set(cell)
    assert all(t[0] in uuids for t in cell['loop'])
    assert cell['loop'][0][0] == cell['loop'][-1][0]       # closed on the commutation capacitor
    assert {'V', 'I', 't_sw_ns'} <= set(cell['excite'])
    dec = next(s for s in b['structures'] if s['kind'] == 'decap')
    assert {'ic', 'power_pins', 'ground_pins', 'rail', 'ground', 'caps'} <= set(dec) and dec['ic'] in uuids
    x = next(s for s in b['structures'] if s['kind'] == 'crystal')
    assert {'ic', 'xin', 'xout', 'crystal', 'load_caps', 'f_Hz'} <= set(x)
    for u, d in b['parts'].items():
        assert {'ref', 'role', 'external', 'P_W'} <= set(d)
    order = [p['priority'] for p in b['placement_order']]
    assert order == sorted(order, reverse=True)
    assert b['placement_order'][0]['id'].startswith('cell:')      # the hot loop goes first


def test_brief_never_reads_positions():
    brd = board(buck_board() + mcu_parts())
    a = _strip_runtime(build(brd))
    rnd = random.Random(7)
    for f in brd.footprints:
        f.x, f.y, f.rot = rnd.uniform(-100, 100), rnd.uniform(-100, 100), rnd.choice([0, 90, 180, 270])
        f.side = rnd.choice(['F', 'B'])
        for p in f.pads:
            p.x, p.y = rnd.uniform(-100, 100), rnd.uniform(-100, 100)
    assert _strip_runtime(build(brd)) == a


def _reference_board():
    # HASLAM_TASKS points at a tasks directory, as in test_board_corpus.py
    roots = ([os.environ['HASLAM_TASKS']] if os.environ.get('HASLAM_TASKS') else []) + \
        [os.path.join(REPO, r, 'tasks') for r in ('haslam-work-v2', 'haslam-work')]
    for bid in ('pcbcorpus-brenocq-bldc-motor-bldcm-power', 'pcbcorpus-azoninc-doorman-doorman'):
        for root in roots:
            p = os.path.join(root, bid, 'reference', 'board.kicad_pcb')
            if os.path.exists(p):
                return p
    return None


@pytest.mark.skipif(_reference_board() is None, reason='reference boards not prepared (haslam-work/tasks)')
def test_real_board_brief_is_position_free():
    from haslam.board.kicad_file import load
    brd = load(_reference_board())
    a = _strip_runtime(build(brd))
    assert a['summary']['structures'].get('decap', 0) > 0
    rnd = random.Random(1)
    for f in brd.footprints:
        f.x, f.y = rnd.uniform(0, 300), rnd.uniform(0, 300)
        for p in f.pads:
            p.x, p.y = rnd.uniform(0, 300), rnd.uniform(0, 300)
    assert _strip_runtime(build(brd)) == a


def test_power_path_and_rail_group_members_are_uuids():
    ls = IC('U5', 'TPS22918DBVR', 'Package_TO_SOT_SMD:SOT-23-6', [('1', 'VIN', '+3V3', 'power_in'), ('6', 'VOUT', 'LED_PWR', 'power_out'),
                                                                   ('3', 'ON', 'LED_EN', 'input'), ('2', 'GND', 'GND', 'power_in')])
    leds = [fp(f'D{i}', 'SK6812MINI', 'LED_SMD:LED_SK6812MINI_PLCC4_3.5x3.5mm_P1.75mm',
               [('1', 'LED_PWR', 'VDD', 'power_in'), ('2', f'DO{i}', 'DOUT', 'output'), ('3', 'GND', 'VSS', 'power_in'),
                ('4', f'DO{i - 1}', 'DIN', 'input')]) for i in range(1, 7)]
    parts = buck_board() + mcu_parts() + [ls, C('C40', '1uF', '+3V3', 'GND'), C('C41', '10uF', 'LED_PWR', 'GND', lib='Capacitor_SMD:C_0805_2012Metric')] + \
        leds + [C(f'C{50 + i}', '100nF', 'LED_PWR', 'GND') for i in range(3)]
    b = build(board(parts))
    json.dumps(b)
    uuids = set(b['parts'])
    pp = next(s for s in b['structures'] if s['kind'] == 'power_path')
    assert pp['id'] == 'path:U5' and pp['switches'] == ['uuid-U5'] and pp['stages'] == [['uuid-U5']]
    assert pp['caps_in'] == ['uuid-C40'] and pp['caps_out'] == ['uuid-C41'] and pp['controller'] == 'uuid-U5'
    assert all(t[0] in uuids for t in pp['loop']) and pp['loop'][0][0] == pp['loop'][-1][0] == 'uuid-C40'
    assert {'class', 'rail_in', 'rail_out', 'gnd', 'series', 'group', 'excite', 'R_on_ohm', 'P_W'} <= set(pp)
    import math
    assert pp['priority'] == round(60.0 + 10 * math.log10(1 + pp['P_W']), 2)
    assert b['parts']['uuid-U5']['role'] == 'power_switch' and b['parts']['uuid-U5']['P_W'] >= pp['P_W']
    rg = next(s for s in b['structures'] if s['kind'] == 'rail_group')
    assert rg['id'] == 'rg:LED_PWR' and rg['loads'] == [f'uuid-D{i}' for i in range(1, 7)] and rg['pairing'] == 'nearest_load'
    assert rg['caps'] and all(c in uuids for c in rg['caps']) and set(rg['members_ref'].values()) >= {'D1', 'D6'}
    grouped = [s for s in b['structures'] if s['kind'] == 'decap' and s.get('rail_group') == 'rg:LED_PWR']
    assert grouped and all(s['pairing'] == 'nearest_load' and s['pin_caps'] == {} for s in grouped)
    assert all(s.get('pairing') in ('pin', 'nearest_pin', 'nearest_load') for s in b['structures'] if s['kind'] == 'decap')


def test_power_mux_group_is_the_controller_uuid_and_or_groups_name_the_rail():
    mux = IC('U1', 'TPS2115A', 'Package_SO:TSSOP-8', [('8', 'IN1', 'VUSB', 'power_in'), ('6', 'IN2', 'VBAT', 'power_in'),
                                                     ('7', 'OUT', 'VSYS', 'power_out'), ('5', 'GND', 'GND', 'power_in')])
    parts = [mux, C('C1', '1uF', 'VUSB', 'GND'), C('C2', '1uF', 'VBAT', 'GND'), C('C3', '10uF', 'VSYS', 'GND'),
             fp('J1', 'USB_C', 'Connector_USB:USB_C_Receptacle_GCT_USB4105', [('A4', 'VUSB', 'VBUS', 'passive'), ('A1', 'GND', 'GND', 'passive')])]
    b = build(board(parts))
    ps = [s for s in b['structures'] if s['kind'] == 'power_path']
    assert len(ps) == 2 and all(s['group'] == 'uuid-U1' == s['controller'] for s in ps)
    assert 'uuid-U1' not in {u for s in ps for u in s['members_ref'] if u not in s['switches']}


def test_diff_pair_budget_uses_the_sourced_window():
    from circuit_fixtures import R
    soc = IC('U1', 'SOC', 'Package_BGA:BGA-100', [('A2', 'HDMI_TX0_P', 'HDMI_D0_P', 'output'), ('A3', 'HDMI_TX0_N', 'HDMI_D0_N', 'output'),
                                                 ('B1', 'VDD', '+1V8', 'power_in'), ('B2', 'VSS', 'GND', 'power_in')])
    j = fp('J1', 'HDMI_A', 'Connector_Video:HDMI_A_Molex_208658-1001_Horizontal',
           [('1', 'HDMI_D0_P', 'D0+', 'passive'), ('3', 'HDMI_D0_N', 'D0-', 'passive'), ('2', 'GND', 'GND', 'passive')])
    b = build(board([soc, j, C('C1', '100nF', '+1V8', 'GND'), R('R1', '10k', '+1V8', 'GND')]))
    dp = next(d for d in b['diff_pairs'] if d['interface'] == 'hdmi')
    assert dp['budget']['Zdiff']['interval'] == [90.0, 110.0] and 'AM57xx' in dp['budget']['Zdiff']['basis']


def test_diff_pairs_say_whether_kicad_pairs_them_and_propose_renames():
    """net-role-classification.md: propose _P/_N renames for pairs KiCad's suffix rule will not pair."""
    from circuit_fixtures import R
    can = IC('U1', 'TCAN1042', 'Package_SO:SOIC-8', [('6', 'CANL', 'CAN_L', 'bidirectional'), ('7', 'CANH', 'CAN_H', 'bidirectional'),
                                                    ('3', 'VCC', '+5V', 'power_in'), ('2', 'GND', 'GND', 'power_in')])
    parts = mcu_parts() + [can, R('R1', '120', 'CAN_H', 'CAN_L'), C('C1', '100nF', '+5V', 'GND'),
                           fp('J1', 'USB_C_Receptacle', 'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12',
                              [('A6', 'USB_DP', 'D+', 'bidirectional'), ('A7', 'USB_DM', 'D-', 'bidirectional'),
                               ('A1', 'GND', 'GND', 'passive')]),
                           fp('J2', 'Conn_01x03', 'Connector_JST:JST_PH_B3B-PH-K', [('1', 'CAN_H', '', ''), ('2', 'CAN_L', '', ''),
                                                                                     ('3', 'GND', '', '')])]
    b = build(board(parts))
    pairs = {(d['p'], d['n']): d for d in b['diff_pairs']}
    can_ = pairs[('CAN_H', 'CAN_L')]
    assert can_['kicad_pair'] is False and can_['rename_proposal']['p'] == 'CAN_P' and can_['rename_proposal']['n'] == 'CAN_N'
    usb = pairs[('USB_DP', 'USB_DM')]
    assert usb['kicad_pair'] is False and (usb['rename_proposal']['p'], usb['rename_proposal']['n']) == ('USB_D_P', 'USB_D_N')


def test_kicad_suffix_pairs_need_no_rename():
    from haslam.circuit.roles import _kicad_pair
    assert _kicad_pair('/hdmi/TMDS_D0_P', '/hdmi/TMDS_D0_N', 'TMDS_D0_', '', 'P', 'N') == (True, None)
    assert _kicad_pair('/USB_D+', '/USB_D-', 'USB_D', '', '+', '-') == (True, None)
    assert _kicad_pair('TXP0', 'TXN0', 'TX', '0', 'P', 'N') == (True, None)      # digits after the suffix: KiCad pairs them
    ok, ren = _kicad_pair('/io/Lvds_a', '/io/Lvds_b', 'LVDS_', '', 'A', 'B')
    assert not ok and ren['p'] == '/io/Lvds_P' and ren['n'] == '/io/Lvds_N' and 'note' in ren


def test_capacitor_below_its_rail_voltage_is_a_hazard():
    """A capacitor rated below its rail's voltage fails in use: block when the board states the
    rail voltage (a net name), warn when it is only inferred (a charger's one Li-ion cell assumed);
    no rating, or a rating at or above the rail, is not judged."""
    from haslam.board_hazards import capacitor_voltage_hazards
    ic = IC('U1', 'DRV8871', 'Package_SO:SOIC-8', [('1', 'VM', '+12V', 'power_in'), ('2', 'GND', 'GND', 'power_in')])
    chg = IC('U2', 'TP4056', 'Package_SO:SOIC-8', [('5', 'BAT', 'VBAT', 'power_out'), ('4', 'VCC', '+5V', 'power_in'),
                                                   ('3', 'GND', 'GND', 'power_in')])
    b = build(board([ic, chg, C('C1', '10uF 6.3V', '+12V', 'GND'), C('C2', '10uF 25V', '+12V', 'GND'),
                     C('C3', '100nF', '+12V', 'GND'), C('C4', '10uF 2.5V', 'VBAT', 'GND'),
                     C('C5', '10uF 16V', '+5V', 'GND')]))
    rows = {r['ref']: r for r in b['summary']['caps_over_rating']}
    assert set(rows) == {'C1', 'C4'}
    assert rows['C1']['confident'] and rows['C1']['rail_V'] == 12.0 and rows['C1']['rated_V'] == 6.3
    assert not rows['C4']['confident'] and rows['C4']['doubts']
    hz = {h['objects'][0]: h for h in capacitor_voltage_hazards(b)}
    assert hz['C1']['code'] == 'capacitor_over_voltage' and hz['C1']['severity'] == 'block'
    assert hz['C1']['category'] == 'electrical' and hz['C1']['objects'] == ['C1', '+12V']
    ev = hz['C1']['evidence']
    assert ev['rated_V'] == 6.3 and ev['rail_V'] == 12.0 and 'net name' in ev['rail_V_source']
    assert hz['C4']['severity'] == 'warn'


def test_a_guessed_value_is_a_hazard_and_an_obvious_one_is_not():
    """'4,700pF' is 4.7 nF with a thousands comma and 4.7 pF with a decimal comma; '100' on a capacitor is 100 pF
    by convention and could be 100 uF: each is read by the guess and the hazard says so, with the other reading
    and how to write it. What the text or the part settles is read and not reported: a decimal comma with two
    digits, a watch crystal, a resistor's plain ohms."""
    from haslam.board_hazards import value_guess_hazards
    ic = IC('U1', 'STM32F103', 'Package_QFP:LQFP-48', [('1', 'VDD', '+3V3', 'power_in'), ('2', 'VSS', 'GND', 'power_in'),
                                                         ('3', 'OSC32_IN', 'X1', 'input'), ('4', 'OSC32_OUT', 'X2', 'output')])
    xtal = fp('Y1', '32,768kHz', 'Crystal:Crystal_SMD_3215-2Pin', [('1', 'X1', '', 'passive'), ('2', 'X2', '', 'passive')])
    b = build(board([ic, xtal, C('C1', '4,700pF', '+3V3', 'GND'), C('C2', '4,7uF', '+3V3', 'GND'),
                     C('C3', '100nF 1,000V', '+3V3', 'GND'), C('C4', '100', '+3V3', 'GND'), C('C5', '104', '+3V3', 'GND'),
                     R('R1', '4.990k', '+3V3', 'X1'), R('R2', '4k99', '+3V3', 'X2'), R('R3', '100', '+3V3', 'X2')]))
    rows = {(r['ref'], r['quantity']): r for r in b['summary']['ambiguous_values']}
    assert set(rows) == {('C1', 'capacitance'), ('C3', 'rated_voltage'), ('C4', 'capacitance'), ('C5', 'capacitance'),
                         ('R1', 'resistance')}
    c1 = rows[('C1', 'capacitance')]
    assert c1['what'] == 'notation' and c1['taken'] == pytest.approx(4.7e-9) and c1['other'] == pytest.approx(4.7e-12)
    assert rows[('R1', 'resistance')]['taken'] == pytest.approx(4990.0)
    c4 = rows[('C4', 'capacitance')]
    assert c4['what'] == 'unit' and c4['taken'] == pytest.approx(100e-12) and c4['other'] == pytest.approx(100e-6)
    assert rows[('C5', 'capacitance')]['taken'] == pytest.approx(100e-9)
    hz = {h['objects'][0]: h for h in value_guess_hazards(b)}
    assert all(h['code'] == 'value_guessed' and h['severity'] == 'warn' for h in hz.values())
    assert '4.7 nF (taken)' in hz['C1']['message'] and 'gives 4.7 pF' in hz['C1']['message'] and "'4n7'" in hz['C1']['fix']
    assert 'gives 4.99 k' in hz['R1']['message'] and 'decimal point' in hz['R1']['message']
    assert 'read as 100 pF' in hz['C4']['message'] and 'could be 100 uF' in hz['C4']['message']
    assert "'100pF'" in hz['C4']['fix']
