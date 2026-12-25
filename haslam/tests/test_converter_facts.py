# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the brief takes a converter's parts to be: current ratings from their text, ratings and ranges from the parts
library (haslam.circuit.part_limits), the unknown bus volts they allow, and the converters read from parts whose library
gives no pin names."""
import re

import pytest
from circuit_fixtures import C, D, IC, L, Q, R, board, fp

from haslam.circuit import part_limits as PL
from haslam.circuit import structures as S
from haslam.circuit import values as V
from haslam.circuit.brief import build
from haslam.circuit.netlist import Part
from haslam.circuit.roles import _record_pins
from haslam.excite.beliefs import lookup


def _cells(parts):
    b = build(board(parts))
    ref = {u: p['ref'] for u, p in b['parts'].items()}
    return b, {(ref.get(s.get('controller')), ref.get(s.get('inductor')) or s['class']): s for s in b['structures']
               if s['kind'] == 'commutation_cell'}


def _jack(net='VIN'):
    return fp('J1', 'Conn', 'Connector_BarrelJack:BarrelJack_Horizontal', [('1', net, '', 'passive'), ('2', 'GND', '', 'passive')])


def _buck(value, vin='VIN', vout='+3V3', lval='4.7uH', names=True, fb='FB'):
    n = (lambda s: s) if names else (lambda s: '')
    return [IC('U1', value, 'Package_TO_SOT_SMD:SOT-23-5', [
                ('1', n('EN'), vin, 'input'), ('2', n('GND'), 'GND', 'power_in'), ('3', n('SW'), 'SW1', 'power_out'),
                ('4', n('VIN'), vin, 'power_in'), ('5', n(fb), 'FBN', 'input')]),
            C('C1', '10uF', vin, 'GND'), L('L1', lval, 'SW1', vout), C('C2', '22uF', vout, 'GND'),
            R('R1', '100k', vout, 'FBN'), R('R2', '22k', 'FBN', 'GND'), _jack(vin)]


# ----------------------------------------------------------------------------- current ratings in a part's text
@pytest.mark.parametrize('texts,amps', [
    (['4.7uH', 'https://example.com/inductors/4A/swpa4030s4r7mt.pdf'], None),       # a link is no rating
    (['4.7uH', 'lcsc.com/product/ind-3a.html'], None),
    (['10uH 500mA'], 0.5), (['2.2uH/250mA'], 0.25), (['10uH', 'Irms 2.1A, Isat 3.2A'], 2.1), (['.5A'], 0.5),
    (['1.0uH/4.2A/DCR=35mR/20%'], 4.2), (['10uH'], None), (['1210A 100uH'], None)])
def test_current_rating_of_a_text(texts, amps):
    assert V.current_rating(*texts) == amps


def test_inductor_current_ignores_the_datasheet_link():
    part = Part(ref='L1', refdes='L1', value='4.7uH', lib_id='', fields={'Datasheet': 'https://x.com/a/10A/b.pdf', 'I': '800mA'},
                attrs=frozenset(), pins=[], npads=2, sheet=None, uuid=None)
    assert S._inductor_current(part) == 0.8


# ----------------------------------------------------------------------------- the table and the library
def test_the_table_names_only_parts_and_cites_each():
    for pat, f, i_out, i_sw, vin, doc in PL.SWITCHER_TABLE:
        assert re.search(r'\d{3}', pat) and r'\d{2,}' not in pat, pat
        assert (i_out is None) != (i_sw is None) and doc and vin[1] > 0, pat
    # a family's relatives are not each other
    row = lambda t: (PL.table_row(t) or [None] * 6)[2]
    assert row('LM2674M-5.0') == 0.5 and row('LM2678T-ADJ') == 5.0 and row('TPS56637RPAR') == 6.0
    assert row('TLV62080DSGR') == 1.2 and row('TLV62595DMQR') == 4.0
    assert PL.table_row('TPS56999') is None and PL.table_row('LMR99999') is None and PL.table_row('DMP1045U') is None
    assert PL.table_row('DRV8837DSGR', PL.MOTOR_TABLE) and not PL.table_row('DRV8837CDSGR', PL.MOTOR_TABLE)


@pytest.mark.parametrize('value', ['TPS54202DDCR', 'AP63203WU-7', 'TLV62568DBVR', 'MP1584EN', 'TPS62175DQC'])
def test_the_library_record_rates_the_controller(value):
    _, cells = _cells(_buck(value, vin='+5V'))
    c = cells['U1', 'L1']
    assert c['excite']['I'] == pytest.approx(0.6 * lookup(value)['I_out_max_A'][0], abs=1e-3)


def test_the_weakest_rating_sets_the_current():
    weak = _cells(_buck('TPS54202DDCR', vin='+12V', lval='10uH 500mA'))[1]['U1', 'L1']['excite']
    strong = _cells(_buck('TPS54202DDCR', vin='+12V', lval='10uH 10A'))[1]['U1', 'L1']['excite']
    assert weak['I'] == pytest.approx(0.3) and strong['I'] == pytest.approx(1.2)
    lo, hi = weak['assumed']['I']['interval']
    assert lo < 0.3 < hi == pytest.approx(0.5)


# ----------------------------------------------------------------------------- volts the parts allow
@pytest.mark.parametrize('value', ['TLV62568DBVR', 'TPS62840DLCR', 'AP3441SHE-7B'])
def test_a_5v_part_is_never_priced_at_12v(value):
    c = _cells(_buck(value, vin='VSUPPLY'))[1]['U1', 'L1']
    top = PL.limits(value)['vin'][1]
    a = c['excite']['assumed']['V']
    assert 3.3 <= c['excite']['V'] <= top < 12 and a['interval'][1] <= top and 'input range' in a['basis']


def test_a_step_down_stage_input_is_above_its_output():
    c = _cells(_buck('AP63203WU-7', vin='VSUPPLY', vout='+24V'))[1]['U1', 'L1']
    assert 24 <= c['excite']['V'] <= 32


def test_two_converters_on_a_bus_share_its_range():
    a = _buck('AP63203WU-7', vin='VSUPPLY')
    b = [IC('U2', 'TLV62568DBVR', 'Package_TO_SOT_SMD:SOT-23-5', [
            ('1', 'EN', 'VSUPPLY', 'input'), ('2', 'GND', 'GND', 'power_in'), ('3', 'SW', 'SW2', 'power_out'),
            ('4', 'VIN', 'VSUPPLY', 'power_in'), ('5', 'FB', 'FB2', 'input')]),
         L('L2', '2.2uH', 'SW2', '+1V8'), C('C5', '10uF', '+1V8', 'GND'), R('R5', '100k', '+1V8', 'FB2'), R('R6', '50k', 'FB2', 'GND')]
    _, cells = _cells(a + b)
    assert cells['U1', 'L1']['excite']['V'] == cells['U2', 'L2']['excite']['V'] <= 5.5


def test_a_battery_a_buck_makes_10v_from_is_no_single_cell():
    c = _cells(_buck('AP63203WU-7', vin='LIPO_IN', vout='+10V'))[1]['U1', 'L1']
    assert c['excite']['V'] > 10


# ----------------------------------------------------------------------------- which converter, on which nets
def test_a_buck_without_pin_names_takes_them_from_its_record():
    m = _record_pins('XL1509-ADJE1')[0][1]
    net = {'VIN': 'VSUPPLY', 'SW': 'N1', 'FB': 'FBN', 'EN': 'GND', 'GND': 'GND'}
    parts = [IC('U1', 'XL1509-ADJE1', 'Package_SO:SOIC-8', [(k, '', net[f], 'passive') for k, f in sorted(m.items()) if f in net]),
             C('C1', '100uF', 'VSUPPLY', 'GND'), D('D1', 'SS34', 'GND', 'N1'), L('L1', '68uH', 'N1', '+5V'),
             C('C2', '220uF', '+5V', 'GND'), R('R1', '3k', '+5V', 'FBN'), R('R2', '1k', 'FBN', 'GND'), _jack('VSUPPLY')]
    c = _cells(parts)[1]['U1', 'L1']
    assert c['class'] == 'buck' and c['rail'] == 'VSUPPLY' and c['vout'] == '+5V'


def test_a_boost_part_is_a_boost_whatever_its_pins_are_called():
    # TPS61023 with its output on a pin the reader sees as a supply (Adafruit's Feather RP2040 USB host)
    parts = [IC('U1', 'TPS61023DRLR', 'Package_TO_SOT_SMD:SOT-563', [
                ('1', 'GND', 'GND', 'power_in'), ('2', 'SW', 'SW1', 'passive'), ('3', 'VOUT', '+5V', 'power_out'),
                ('4', 'FB', 'FBN', 'input'), ('5', 'EN', 'EN1', 'input'), ('6', 'VIN', 'VHI', 'power_in')]),
             L('L1', '1uH', 'VHI', 'SW1'), C('C1', '10uF', 'VHI', 'GND'), C('C2', '22uF', '+5V', 'GND'),
             R('R1', '732k', '+5V', 'FBN'), R('R2', '100k', 'FBN', 'GND'), _jack('VHI')]
    c = _cells(parts)[1]['U1', 'L1']
    assert c['class'] == 'boost' and c['rail'] == '+5V' and c['vin'] == 'VHI'


def test_a_lockout_divider_on_an_unnamed_pin_does_not_turn_a_boost_into_a_buck():
    # a TPS61202 drawn without pin names: VOUT 2, L 3, VIN 5, EN 6, UVLO 7 on a divider from the battery, PS 8, FB 10
    def parts(value):
        return [IC('U1', value, 'Package_SON:VSON-10', [
                    ('1', '', 'NAUX', ''), ('2', '', 'BATT5V', ''), ('3', '', 'NLX', ''), ('4', '', 'GND', ''), ('5', '', 'VBATT', ''),
                    ('6', '', 'VBATT', ''), ('7', '', 'NUV', ''), ('8', '', 'VBATT', ''), ('9', '', 'GND', ''), ('10', '', 'BATT5V', '')]),
                L('L1', '2.2uH', 'VBATT', 'NLX'), C('C1', '10uF', 'VBATT', 'GND'), C('C2', '1uF', 'VBATT', 'GND'),
                C('C3', '100nF', 'NAUX', 'GND'), C('C4', '10uF', 'BATT5V', 'GND'), C('C5', '1uF', 'BATT5V', 'GND'),
                R('R1', '3.4M', 'VBATT', 'NUV'), R('R2', '250k', 'NUV', 'GND'), _jack('VBATT'),
                fp('J2', 'Load', 'Connector:Screw', [('1', 'BATT5V', '', 'passive'), ('2', 'GND', '', 'passive')])]
    c = _cells(parts('TPS61202'))[1]['U1', 'L1']
    assert c['class'] == 'boost' and c['rail'] == 'BATT5V' and c['vin'] == 'VBATT'
    # the same nets with a step-down part: there the divider is the feedback and the other net the input
    c = _cells(parts('TPS62000'))[1]['U1', 'L1']
    assert c['class'] == 'buck' and c['rail'] == 'BATT5V' and c['vout'] == 'VBATT'


@pytest.mark.parametrize('rectifier', ['inside', 'diode'])
def test_a_boost_feeds_its_output_and_not_its_input(rectifier):
    # the inductor's far end was read as the converter's output whatever the topology: a boost's input rail was then fed
    # by its own inductor, and the input connector became a load of it
    parts = [L('L1', '4.7uH', 'VIN', 'LX'), C('C1', '10uF', 'VIN', 'GND'), C('C2', '10uF', '+5V', 'GND'), _jack('VIN'),
             R('R1', '1M', '+5V', 'FBN'), R('R2', '200k', 'FBN', 'GND'),
             fp('J2', 'Load', 'Connector:Screw', [('1', '+5V', '', 'passive'), ('2', 'GND', '', 'passive')])]
    pins = [('1', 'LX', 'SW', 'passive'), ('2', 'GND', 'GND', 'power_in'), ('3', 'FBN', 'FB', 'input'),
            ('4', 'VIN', 'EN', 'input'), ('5', 'VIN', 'VIN', 'power_in')]
    if rectifier == 'inside':
        parts.append(IC('U1', 'TPS61222', 'Package_TO_SOT_SMD:SOT-363', [(a, c, b, d) for a, b, c, d in pins] +
                        [('6', 'VOUT', '+5V', 'passive')]))
    else:
        parts += [IC('U1', 'MT3608', 'Package_TO_SOT_SMD:SOT-23-6', [(a, c, b, d) for a, b, c, d in pins]), D('D1', 'SS34', '+5V', 'LX')]
    b, cells = _cells(parts)
    assert cells['U1', 'L1']['class'] == 'boost' and cells['U1', 'L1']['rail'] == '+5V'
    assert b['nets']['VIN']['source']['kind'] == 'connector' and b['nets']['VIN']['source']['ref'] == 'J1'
    s = b['nets']['+5V']['source']
    assert (s['kind'], s['ref']) == (('converter', 'D1') if rectifier == 'diode' else ('regulator', 'U1'))


def test_rail_sources_read_twice_are_the_same():
    # the second reading (with the boosts known) must not see the signal nets or the voltages the first one led to
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import _rail_sources, infer_roles
    parts = _buck('TPS54202DDCR', vin='+12V') + [fp('F1', '1A', 'Fuse:Fuse_1206', [('1', '+3V3', '', 'passive'), ('2', 'VDDA', '', 'passive')]),
                                                C('C5', '1uF', 'VDDA', 'GND'), C('C6', '1uF', 'VDDA', 'GND'),
                                                R('R9', '0', 'SENSE_A', 'VREFA'), C('C7', '1uF', 'VREFA', 'GND'),
                                                IC('U9', 'ADS1115', 'Package_SO:TSSOP-10', [('1', 'VDD', 'VDDA', 'power_in'), ('2', 'GND', 'GND', 'power_in'),
                                                                                         ('3', 'AIN0', 'SENSE_A', 'input'), ('4', 'VREF', 'VREFA', 'power_in')])]
    roles = infer_roles(Netlist.from_board(board(parts)))
    read = lambda: {n: (dict(r.attrs['source']), r.attrs.get('volts')) for n, r in roles.rails.items()}
    first = read()
    _rail_sources(roles.nl, roles)
    assert read() == first and first['VDDA'][0]['via'] == 'fuse' and first['VDDA'][1]['value'] == 3.3


def test_a_buck_still_feeds_the_rail_behind_its_inductor():
    b, cells = _cells(_buck('TPS54202DDCR', vin='+12V'))
    assert b['nets']['+3V3']['source']['kind'] == 'converter' and b['nets']['+12V']['source']['kind'] == 'connector'


def test_the_input_is_the_pin_the_switch_draws_from_not_the_bias_pin():
    parts = _buck('LM25576', vin='BAT_IN')
    parts[0] = IC('U1', 'LM25576', 'Package_SO:TSSOP-20', [
        ('1', 'VCC', 'VCC', 'power_out'), ('2', 'GND', 'GND', 'power_in'), ('3', 'SW', 'SW1', 'power_out'),
        ('4', 'VIN', 'BAT_IN', 'power_in'), ('5', 'FB', 'FBN', 'input'), ('6', 'SD', 'UVLO', 'input')])
    parts += [C('C7', '1uF', 'VCC', 'GND'), C('C8', '1uF', 'VCC', 'GND'), C('C9', '1uF', 'VCC', 'GND'),
              R('R7', '100k', 'BAT_IN', 'UVLO'), R('R8', '10k', 'UVLO', 'GND')]
    assert _cells(parts)[1]['U1', 'L1']['rail'] == 'BAT_IN'


def test_an_amplifier_into_a_choke_is_no_converter():
    parts = [fp('Q1', '2N2222', 'Package_TO_SOT_THT:TO-92', [('1', 'EMIT', 'E', 'passive'), ('2', 'BASE', 'B', 'input'), ('3', 'COLL', 'C', 'passive')]),
             L('L1', '10uH', 'COLL', 'VRF'),
             C('C1', '10nF', 'EMIT', 'GND'), R('R1', '47', 'EMIT', 'GND'), C('C2', '100nF', 'VRF', 'GND'),
             C('C3', '1nF', 'BASE', 'RFIN'), _jack('VRF')]
    assert not _cells(parts)[1]


def test_every_cell_has_its_own_id():
    pins = [('1', 'VIN', '+5V', 'power_in'), ('2', 'GND', 'GND', 'power_in'), ('3', 'SW', 'SWA1', 'power_out'),
            ('4', 'SW', 'SWB1', 'power_out')]
    parts = [IC('U1', 'AXP209', 'Package_DFN_QFN:QFN-48', pins), C('C1', '10uF', '+5V', 'GND'), _jack('+5V'),
             L('L1', '2.2uH', 'SWA1', '+3V3'), C('C2', '10uF', '+3V3', 'GND'), L('L2', '2.2uH', 'SWB1', '+1V2'),
             C('C3', '10uF', '+1V2', 'GND')]
    b, cells = _cells(parts)
    ids = [s['id'] for s in b['structures'] if s['kind'] == 'commutation_cell']
    assert len(ids) == 2 == len(set(ids))


# ----------------------------------------------------------------------------- bridges
def test_a_gate_drivers_bridge_has_its_fets_edge_and_its_driver_no_cell():
    drv = IC('U1', 'DRV8300DRGER', 'Package_DFN_QFN:VQFN-24', [
        ('1', 'GVDD', '+12V', 'power_in'), ('2', 'GND', 'GND', 'power_in'), ('3', 'GHA', 'GHA', 'output'), ('4', 'SHA', 'SHA', 'passive'),
        ('5', 'GLA', 'GLA', 'output'), ('6', 'BSTA', 'BSTA', 'passive')])
    parts = [drv, Q('Q1', 'BSC010N04', 'GHA', 'SHA', 'VMOT'), Q('Q2', 'BSC010N04', 'GLA', 'GND', 'SHA'),
             C('C1', '10uF', 'VMOT', 'GND'), C('C2', '1uF', '+12V', 'GND'), C('C3', '1uF', 'BSTA', 'SHA'),
             R('R1', '10k', 'GLA', 'GND'), _jack('VMOT'),
             fp('J2', 'Motor', 'Connector:Screw', [('1', 'SHA', '', 'passive'), ('2', 'GND', '', 'passive')])]
    b, cells = _cells(parts)
    assert len(cells) == 1
    c = next(iter(cells.values()))
    assert c['integrated_switches'] is False and c['excite']['t_sw_ns'] == 15.0
    assert not [s for s in b['structures'] if s['id'] == 'heat:U1']         # its FETs carry the current


def test_a_small_class_d_amplifier_drives_a_speaker_not_5_a():
    amp = IC('U1', 'MAX98357A', 'Package_DFN_QFN:TQFN-16', [
        ('1', 'VDD', '+5V', 'power_in'), ('2', 'GND', 'GND', 'power_in'), ('3', 'OUTP', 'SPK_P', 'output'), ('4', 'OUTN', 'SPK_N', 'output')])
    parts = [amp, C('C1', '10uF', '+5V', 'GND'), C('C2', '100nF', '+5V', 'GND'), _jack('+5V'),
             fp('J2', 'Speaker', 'Connector:Screw', [('1', 'SPK_P', '', 'passive'), ('2', 'SPK_N', '', 'passive')])]
    b, cells = _cells(parts)
    a = next(iter(cells.values()))['excite']
    assert 0.4 < a['I'] < 1.0 and a['assumed']['I']['interval'][1] <= 5.0 / 4.0


def test_a_cell_without_a_capacitor_is_said():
    from haslam.board_hazards import cell_not_priced_hazards
    parts = [p for p in _buck('TPS54202DDCR', vin='+12V') if p.ref != 'C1']
    b, cells = _cells(parts)
    assert cells and b['summary']['cells_not_priced'][0]['cell'] == 'cell:buck:U1'
    assert cell_not_priced_hazards(b)[0]['code'] == 'cell_not_priced'
    assert not _cells(_buck('TPS54202DDCR', vin='+12V'))[0]['summary']['cells_not_priced']
