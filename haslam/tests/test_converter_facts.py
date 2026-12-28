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


# ----------------------------------------------------------------------------- what the records rate a converter for
@pytest.mark.parametrize('text,key,most', [
    ('AMS1117-3.3', 'iout', 1.0), ('MCP73831T-2ACI/OT', 'iout', 0.505), ('TPS62088', 'iout', 3.0), ('RFM-0505S', 'iin', 0.25)])
def test_what_a_converter_gives_and_takes(text, key, most):
    """A regulator's, a charger's (into its cell), a table row's rated output, and a module's full-load input current."""
    assert PL.limits(text)[key][0] == pytest.approx(most)


def test_a_family_name_has_a_range_and_the_part_itself_its_own_rating():
    """PT4115 has a board record of its own (1.2 A), which the full record of the PT4115E (1.5 A) outvoted."""
    assert PL.rated_output('PT4115')[:3] == (1.2,) * 3 and PL.rated_output('PT4115E')[:3] == (1.5,) * 3
    assert PL.limits('PT4115')['iout'][0] == 1.5                            # the most any of the name gives: a ceiling
    typ, lo, hi, src = PL.rated_output('AL8861')
    assert (lo, hi) == (1.0, 1.5) and lo < typ < hi and src.startswith('AMBIGUOUS (variant)') and 'AL8861MP-13 1.5' in src
    assert PL.rated_output('TPS54331')[:3] == (3.0,) * 3 and PL.rated_output('no such part') is None


def test_a_fixed_output_is_its_output_range():
    lo, hi, _ = PL.limits('TPS63031')['vout']
    assert lo < 3.3 < hi < 3.4 and PL.limits('TPS63031')['vout_fixed'][0] == 3.3
    assert 'vin' not in PL.limits('AMS1117-3.3')                # no bus to switch: only its currents


def test_a_chargers_boost_out_of_the_battery_is_not_how_it_charges():
    assert 'topologies' not in PL.limits('BQ24298RTWR') and PL.limits('BQ25505')['topologies'] == {'boost'}
    m = _record_pins('BQ24298RTWR')[0][1]
    net = {'VBUS': 'VSUPPLY', 'SW': 'N1', 'SYS': 'VSYS', 'BAT': 'VBAT', 'PGND': 'GND', 'GND': 'GND'}
    parts = [IC('U1', 'BQ24298RTWR', 'Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm', [(k, '', net.get(f, f'P{k}'), 'passive') for k, f in m.items()]),
             L('L1', '1uH', 'N1', 'VSYS'), C('C1', '10uF', 'VSUPPLY', 'GND'), C('C2', '22uF', 'VSYS', 'GND'), _jack('VSUPPLY')]
    c = _cells(parts)[1]['U1', 'L1']
    assert (c['class'], c['rail']) == ('buck', 'VSUPPLY')


@pytest.mark.parametrize('names', [('AC/L', 'AC/N', '-Vo', '+Vo'), ('',) * 4])
def test_the_mains_is_no_dc_rail(names):
    """A module's mains input (vin_ac_min_V in its record) has no DC volts, by its pins' names or by its record's."""
    from circuit_fixtures import board, fp
    b = board([fp('PS1', 'HLK-2M05', 'Converter_ACDC:X', [('1', 'AC1', names[0], 'power_in'), ('2', 'AC2', names[1], 'power_in'),
                                                           ('3', 'GND', names[2], 'power_out'), ('4', '+5V', names[3], 'power_out')]),
               fp('J1', 'Conn', 'TerminalBlock:TB_1x02', [('1', 'AC1', '', ''), ('2', 'AC2', '', '')]), C('C1', '10uF', '+5V', 'GND')])
    from haslam.circuit import brief as B
    brief = B.build(b, facts=False)
    nets = brief['nets']
    assert next(p['subtype'] for p in brief['parts'].values() if p['ref'] == 'J1') == 'power'
    assert not any(nets[n].get('volts') or nets[n]['role'] == 'rail' for n in ('AC1', 'AC2'))
    assert nets['+5V']['role'] == 'rail'


# ----------------------------------------------------------------------------- current ratings in a part's text
@pytest.mark.parametrize('texts,amps', [
    (['4.7uH', 'https://example.com/inductors/4A/swpa4030s4r7mt.pdf'], None),       # a link is no rating
    (['4.7uH', 'lcsc.com/product/ind-3a.html'], None),
    (['10uH 500mA'], 0.5), (['2.2uH/250mA'], 0.25), (['10uH', 'Irms 2.1A, Isat 3.2A'], 2.1), (['.5A'], 0.5),
    (['1.0uH/4.2A/DCR=35mR/20%'], 4.2), (['10uH'], None), (['1210A 100uH'], None), (['L_1u_1.8A_0603'], 1.8), (['74479887310A'], None)])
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


# ----------------------------------------------------------------------------- pin names that come from a record
def _by_record(monkeypatch, value, pins, topologies=None, exposed=(), below=()):
    """The parts library states these pins ({pad: name}), and the topologies, for the part `value`; the board draws none."""
    from haslam.circuit import roles
    own, own_limits = roles._record_pins, S.limits
    monkeypatch.setattr(roles, '_record_pins', lambda t: ((value, pins, set(exposed), set(below)),) if value in t else own(t))
    if topologies:
        monkeypatch.setattr(S, 'limits', lambda t, *own: {'topologies': frozenset(topologies)} if value in t else own_limits(t, *own))


def _pads(ref, value, nets, lib='Package_DFN_QFN:QFN-24'):
    return IC(ref, value, lib, [(str(i + 1), '', n, '') for i, n in enumerate(nets)])


def _load(net):
    return fp('J2', 'Load', 'Connector:Screw', [('1', net, '', 'passive'), ('2', 'GND', '', 'passive')])


def test_a_records_pin_name_that_is_not_read_leaves_the_pin_to_the_circuit(monkeypatch):
    # TLV61225, a fixed step-up converter: its record calls the switch pin L, which no rule reads
    parts = lambda: [_pads('U1', 'TLV61225', ['VBAT', '+3V3', 'GND', '+3V3', 'N1', 'VBAT'], 'Package_TO_SOT_SMD:SOT-363'),
                     L('L1', '4.7uH', 'VBAT', 'N1'), C('C1', '10uF', 'VBAT', 'GND'), C('C2', '10uF', '+3V3', 'GND'), _jack('VBAT'), _load('+3V3')]
    before = _cells(parts())[1]['U1', 'L1']
    assert before['class'] == 'boost' and before['rail'] == '+3V3'
    _by_record(monkeypatch, 'TLV61225', {'1': 'VIN', '2': 'FB', '3': 'GND', '4': 'VOUT', '5': 'L', '6': 'EN'})
    after = _cells(parts())[1]['U1', 'L1']
    assert after['class'] == 'boost' and after['rail'] == '+3V3' and after['vin'] == 'VBAT'


@pytest.mark.parametrize('pad', ['9', 'EP', None])
def test_a_records_exposed_pad_may_have_another_number_on_the_board_or_none(pad):
    from haslam.parts import board as PB
    nets = {'1': 'NBST', '2': 'VDC', '3': 'VDC', '4': 'NSS', '5': 'NFB', '6': 'NCOMP', '7': 'GND', '8': 'NSW'} | ({pad: 'GND'} if pad else {})
    for r in ({'9': 'EP'}, {'9': 'GND (exposed pad)'}, {'EP': 'AGND (exposed pad)'}):
        pins = {'1': 'BST', '2': 'VIN', '3': 'EN', '4': 'SS', '5': 'FB', '6': 'COMP', '7': 'GND', '8': 'SW'} | r
        with pytest.MonkeyPatch.context() as mp:
            from haslam.circuit import roles
            from haslam.parts import library
            mp.setattr(PB, 'full', lambda t: (('x',), False, t))
            mp.setattr(library, 'load', lambda path: {'mpn': 'AP64501', 'class': 'controller', 'package': {'pins': pins}})
            mp.setattr(roles, '_record_pins', roles._record_pins.__wrapped__)
            parts = [IC('U1', 'AP64501', 'Package_SO:SOIC-8', [(k, '', n, '') for k, n in nets.items()])]
            nl = roles.Netlist.from_board(board(parts))
            roles._library_pins(nl)
            assert {p.number: p.fn for p in nl.parts['U1'].pins if p.number in '45678'} == {'4': 'SS', '5': 'FB', '6': 'COMP', '7': 'GND', '8': 'SW'}


def test_a_second_record_that_words_its_pins_otherwise_takes_no_name_away():
    from haslam.circuit.roles import _agreed
    ti = {'1': 'SWC', '4': 'GND', '6': 'VCC', '8': 'VOUT'}
    assert _agreed([ti]) == ti
    assert _agreed([ti, {'1': '', '4': 'GND', '6': 'VCC', '8': 'OUT'}]) == ti           # MC34063A of two makers
    assert _agreed([{'1': 'SW1', '2': 'GND', '3': 'EN'}, {'1': 'SW2', '2': 'GND', '3': ''}]) == {'2': 'GND'}        # another package's order
    assert _agreed([]) == {}


def test_a_net_named_as_a_supply_stays_a_rail_when_a_record_calls_its_pin_an_enable(monkeypatch):
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import infer_roles
    def rails(pulled=6):
        parts = [_pads('U1', 'TPS62420', ['VRAW', 'GND', 'N1', 'NFB', '+2V5'], 'Package_SON:SON-10'), _jack('+2V5'),
                 *(R(f'R{i}', '4K7', '+2V5', f'GPIO{i}') for i in range(pulled))]
        return infer_roles(Netlist.from_board(board(parts))).rails
    assert '+2V5' in rails()
    _by_record(monkeypatch, 'TPS62420', {'1': 'VIN', '2': 'GND', '3': 'SW', '4': 'FB', '5': 'EN2'})
    assert '+2V5' in rails() and '+2V5' not in rails(1)                 # (with one pull-up it is the enable's own net)


def test_a_converters_output_has_the_volts_of_the_rail_behind_its_shunt(monkeypatch):
    # OKL-T/3 feeds +1V2 through a 12 mohm shunt; its output net has no name of its own
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import infer_roles
    _by_record(monkeypatch, 'OKL-T/3', {'1': 'EN', '2': 'VIN', '3': 'GND', '4': 'VOUT', '5': 'TRIM'})
    parts = [_pads('U9', 'OKL-T/3-W12P-C', ['EN1', 'VBUS12', 'GND', 'N7', 'TRIM'], 'mod:LGA'), C('C1', '22uF', 'N7', 'GND'), R('R9', '1k', 'TRIM', 'GND'),
             C('C2', '22uF', 'VBUS12', 'GND'), _jack('VBUS12'), R('R1', '0.012', 'N7', '+1V2'), C('C3', '22uF', '+1V2', 'GND'), _load('+1V2')]
    n = infer_roles(Netlist.from_board(board(parts))).rails['N7'].attrs
    assert n['source']['ref'] == 'U9' and n['volts']['value'] == 1.2


def test_a_feedback_divider_on_a_pin_the_record_calls_def_1_sets_the_rail(monkeypatch):
    # TPS62420: DEF_1 is the feedback pin of its first converter
    parts = lambda: [_pads('U1', 'TPS62420', ['VRAW', 'GND', 'N1', 'DIV', 'VRAW', 'GND'], 'Package_SON:SON-10'),
                     L('L1', '2.2uH', 'N1', 'VCORE'), C('C1', '10uF', 'VRAW', 'GND'), C('C2', '22uF', 'VCORE', 'GND'),
                     R('R1', '150k', 'VCORE', 'DIV'), R('R2', '180k', 'DIV', 'GND'), _jack('VRAW'), _load('VCORE')]
    b, cells = _cells(parts())
    volts = b['nets']['VCORE']['volts']
    assert volts and cells['U1', 'L1']['vout'] == 'VCORE'
    _by_record(monkeypatch, 'TPS62420', {'1': 'VIN', '2': 'GND', '3': 'SW1', '4': 'DEF_1', '5': 'EN1', '6': 'GND'})
    b, cells = _cells(parts())
    assert b['nets']['VCORE']['volts'] == volts and cells['U1', 'L1']['vout'] == 'VCORE'


def test_the_output_pads_on_an_inductor_are_the_switch_pin(monkeypatch):
    # BQ24103: the data sheet calls its switch pin OUT, and gives it two pads
    _by_record(monkeypatch, 'BQ24103', {'1': 'OUT', '2': 'OUT', '3': 'IN', '4': 'IN', '5': 'PGND', '6': 'PGND', '7': 'SNS', '8': 'BAT'})
    parts = [_pads('U1', 'BQ24103', ['N1', 'N1', 'VDC', 'VDC', 'GND', 'GND', 'NSNS', 'VPACK']), L('L1', '10uH', 'N1', 'NSNS'),
             C('C1', '10uF', 'VDC', 'GND'), C('C2', '10uF', 'NSNS', 'GND'), C('C4', '10uF', 'NSNS', 'GND'), R('R1', '0.1', 'NSNS', 'VPACK'),
             C('C3', '10uF', 'VPACK', 'GND'), _jack('VDC'), _load('VPACK')]
    c = _cells(parts)[1]['U1', 'L1']
    assert c['class'] == 'buck' and c['rail'] == 'VDC' and c['vout'] == 'NSNS'


@pytest.mark.parametrize('out, internal', [('SYS', '4.7uF'), ('SNS', '4.7uF'), ('SYS', '100uF')])
def test_a_step_up_charger_delivers_to_the_net_with_its_output_capacitors(monkeypatch, out, internal):
    # BQ25883 (SYS), BQ25887 (SNS): VBUS passes a FET to PMID, the converter steps PMID up, the battery is behind another FET
    _by_record(monkeypatch, 'BQ25883', {'1': 'VBUS', '2': 'PMID', '3': 'SW', '4': out, '5': 'BAT', '6': 'GND', '7': 'BTST', '8': 'REGN'}, {'boost'})
    parts = [_pads('U1', 'BQ25883', ['VUSB', 'NPMID', 'NSW', 'NSYS', 'NBAT', 'GND', 'NBST', 'NREG']), L('L1', '1uH', 'NPMID', 'NSW'),
             C('C1', '1uF', 'VUSB', 'GND'), C('C2', '10uF', 'NPMID', 'GND'), C('C3', '22uF', 'NSYS', 'GND'), C('C4', '22uF', 'NSYS', 'GND'),
             C('C5', '10uF', 'NBAT', 'GND'), C('C6', '47nF', 'NBST', 'NSW'), C('C7', internal, 'NREG', 'GND'), _jack('VUSB'), _load('NBAT')]
    c = _cells(parts)[1]['U1', 'L1']
    assert c['class'] == 'boost' and c['rail'] == 'NSYS' and c['vin'] == 'NPMID'


def test_an_output_a_record_names_makes_a_rail_of_a_part_of_unknown_kind(monkeypatch):
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import infer_roles
    parts = [_pads('U9', 'OKL-T/3-W12P-C', ['EN1', 'VBUS12', 'GND', 'N7', 'TRIM'], 'mod:LGA'), C('C1', '22uF', 'N7', 'GND'), R('R9', '1k', 'TRIM', 'GND'),
             C('C2', '22uF', 'VBUS12', 'GND'), _jack('VBUS12')]
    _by_record(monkeypatch, 'OKL-T/3', {'1': 'EN', '2': 'VIN', '3': 'GND', '4': 'VOUT', '5': 'TRIM'})
    assert 'N7' in infer_roles(Netlist.from_board(board(parts))).rails


def test_a_controllers_out_on_a_gate_is_no_supply(monkeypatch):
    # UC3845 with an IRF740 and a UF4007: OUT drives the gate behind a resistor; the boost makes 170 V from VCC
    _by_record(monkeypatch, 'UC3845', {'1': 'COMP', '2': 'FB', '3': 'CS', '4': 'RC', '5': 'GND', '6': 'OUT', '7': 'VCC', '8': 'VREF'})
    parts = [_pads('U1', 'UC3845', ['NCOMP', 'NFB', 'NCS', 'NRC', 'GND', 'NOUT', 'VCC', 'NREF'], 'Package_DIP:DIP-8'), C('C1', '470uF', 'VCC', 'GND'),
             L('L1', '100uH', 'VCC', 'NSW'), Q('Q1', 'IRF740', 'NG', 'NSW', 'NS', lib='Package_TO_SOT_THT:TO-220-3'), R('R5', '47', 'NOUT', 'NG'),
             R('R6', '0.1', 'NS', 'GND'), D('D1', 'UF4007', 'NHV', 'NSW'), C('C8', '4.7uF', 'NHV', 'GND'), C('C5', '10nF', 'NREF', 'GND'),
             R('R2', '470k', 'NHV', 'NFB'), R('R3', '6.8k', 'NFB', 'GND'), _jack('VCC'), _load('NHV')]
    b, cells = _cells(parts)
    assert b['nets']['NOUT'].get('role') != 'rail'
    assert [(c['class'], c['rail']) for c in cells.values()] == [('boost', 'NHV')]


def test_an_enable_pin_on_a_load_switchs_supply_is_no_gate_drive(monkeypatch):
    # Q1 switches +5V, on which sits a TPS62172's pin that its record calls EN, to the VUSB net; VUSB is also the gate of Q2, whose pads have no names:
    # two transistors on one net and an enable are no half bridge
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import infer_roles
    def switched(pin):
        parts = _buck('TPS62172', vin='VBAT', vout='+3V3')
        names = {str(p.number): p.pinfunction for p in parts[0].pads}
        for p in parts[0].pads:
            p.pinfunction = ''
        parts[0].pads[0].net, names[str(parts[0].pads[0].number)] = '+5V', pin
        _by_record(monkeypatch, 'TPS62172', names)
        sot = lambda ref, value, *nets: fp(ref, value, 'Package_TO_SOT_SMD:SOT-23', [(str(i + 1), n, '', '') for i, n in enumerate(nets)])
        parts += [sot('Q1', 'FDN360P', 'NG', '+5V', 'VUSB'), sot('Q2', '2N7002', 'VUSB', 'GND', 'NG'), C('C9', '10uF', '+5V', 'GND'),
                  fp('J3', 'USB', 'Connector_USB:USB_Micro-B', [('1', 'VUSB', '', ''), ('5', 'GND', '', '')])]
        return 'VUSB' in infer_roles(Netlist.from_board(board(parts))).switch_nodes
    assert not switched('EN')
    assert switched('LG')                                   # a gate drive there is still one


def test_a_divider_on_the_reference_pin_is_no_output(monkeypatch):
    # TPS63710, an inverting buck: its divider hangs between the reference pin, which here has no capacitor to ground, and FB;
    # the flying capacitor from CP shifts the switch node below ground
    names = {'1': 'VAUX', '2': 'EN', '4': 'VREF', '5': 'FB', '6': 'CAP', '7': 'VOUT', '8': 'SW', '9': 'GND', '11': 'CP', '12': 'VIN'}
    nets = {'1': 'NAUX', '2': 'P12V0', '4': 'NREF', '5': 'NFB', '6': 'NCAP', '7': 'N3V5', '8': 'NSW', '9': 'GND', '11': 'NCP', '12': 'P12V0'}
    _by_record(monkeypatch, 'TPS63710', names)
    parts = [IC('U1', 'TPS63710', 'Package_SON:WSON-12', [(k, '', n, '') for k, n in nets.items()]), C('C1', '22uF', 'P12V0', 'GND'),
             C('C2', '100nF', 'NAUX', 'GND'), C('C3', '1uF', 'NCAP', 'GND'), C('C4', '10uF', 'NCP', 'NSW'), L('L1', '2.2uH', 'NSW', 'N3V5'),
             C('C5', '22uF', 'N3V5', 'GND'), C('C6', '22uF', 'N3V5', 'GND'), R('R1', '150k', 'NREF', 'NFB'), R('R2', '43k', 'NFB', 'GND'),
             _jack('P12V0'), _load('N3V5')]
    c = [s for s in build(board(parts), inverting=True)['structures'] if s['kind'] == 'commutation_cell']
    assert [(s['class'], s.get('topology'), s['rail'], s['vout']) for s in c] == [('inverting', 'inverting_buck', 'P12V0', 'N3V5')]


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


@pytest.mark.parametrize('value, vref', (('TPS62420DRCR', 0.6), ('TPS62082DSGR', 0.45), ('TPS62203DBV', 0.5), ('TPS621361RGXR', 0.7), ('TPS62130_3V3', 0.8),
                                         ('TPS62A02DRLR', 0.6), ('TPS629203DRLR', 0.6), ('TPS62912', 0.8), ('TPS62112', 1.153), ('TPS62840', None), ('TPS62864', None)))
def test_the_reference_of_a_tps62_is_its_own(value, vref):
    """daisho: a TPS62420's 0.6 V read as the 0.8 V of a TPS62130, so its 1.10 V rail was 1.46 V. A design whose sheet is not held states none."""
    from haslam.circuit.structures import VREF_TABLE, _table
    assert _table(value + ' lib:X', VREF_TABLE)[1] == ([vref] if vref else None)


def test_the_references_in_the_table_are_those_of_the_records():
    from haslam.circuit.structures import VREF_TABLE, _table
    from haslam.parts import library
    n = 0
    for path in (library.ROOT / 'controller').glob('TPS62*.json'):
        r = library.load(path)
        if 'typ' in (v := r['params'].get('reference_V') or {}):
            n += 1
            assert _table(r['mpn'], VREF_TABLE)[1] == [v['typ']], r['mpn']
    assert n > 10


def _roles(parts):
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import infer_roles
    return infer_roles(Netlist.from_board(board(parts)))


def test_a_soft_start_pin_is_no_output(monkeypatch):
    # TPS55340: its record names no output; the boost delivers through its rectifier, and SS holds the only capacitor on a pin that is not read
    _by_record(monkeypatch, 'TPS55340', {'1': 'SW', '2': 'VIN', '3': 'EN', '4': 'SS', '5': 'SYNC', '6': 'GND', '7': 'COMP', '8': 'FB', '9': 'FREQ'}, {'boost'})
    parts = lambda diode: [_pads('U1', 'TPS55340', ['NSW', 'VCC', 'VCC', 'NSS', 'GND', 'GND', 'NCOMP', 'NFB', 'NFREQ']), L('L1', '10uH', 'VCC', 'NSW'),
                           C('C1', '10uF', 'VCC', 'GND'), C('C2', '47nF', 'NSS', 'GND'), C('C3', '22uF', 'NOUT', 'GND'), C('C4', '10nF', 'NCOMP', 'GND'),
                           C('C5', '22pF', 'NCOMP', 'GND'), R('R1', '86k', 'NOUT', 'NFB'), R('R2', '10k', 'NFB', 'GND'), R('R3', '78k', 'NFREQ', 'GND'),
                           _jack('VCC'), _load('NOUT')] + ([D('D1', 'SS54', 'NOUT', 'NSW')] if diode else [])
    b, cells = _cells(parts(True))
    assert [(c['class'], c['rail'], c['vin']) for c in cells.values()] == [('boost', 'NOUT', 'VCC')]
    for b in (b, _cells(parts(False))[0]):
        assert not any(b['nets'][n].get('role') == 'rail' for n in ('NSS', 'NCOMP', 'NFREQ'))
        assert not any(s.get('rail') == 'NSS' for s in b['structures'])


def test_two_capacitors_on_a_soft_start_pin_make_no_rail(monkeypatch):
    _by_record(monkeypatch, 'TPS54331', {'1': 'BOOT', '2': 'VIN', '3': 'EN', '4': 'SS', '5': 'VSENSE', '6': 'COMP', '7': 'GND', '8': 'PH'})
    parts = [_pads('U1', 'TPS54331', ['NBST', 'VDC', 'VDC', 'NSS', 'NFB', 'NCOMP', 'GND', 'NSW'], 'Package_SO:SOIC-8'), C('C1', '15pF', 'NSS', 'GND'),
             C('C2', '10nF', 'NSS', 'GND'), C('C3', '10uF', 'VDC', 'GND'), _jack('VDC')]
    assert 'NSS' not in _roles(parts).rails


def test_the_out_of_a_catch_diode_converter_is_its_switch(monkeypatch):
    # LM2574N-5.0: the sheet calls the switch pin OUTPUT; the inductor and the catch diode are on it, no capacitor to ground
    _by_record(monkeypatch, 'LM2574', {'1': 'FB', '2': 'SIG_GND', '3': 'ON/OFF', '4': 'PWR_GND', '5': 'VIN', '7': 'OUTPUT'})
    parts = [IC('U3', 'LM2574N-5.0', 'DIP-8__300', [('1', '', '+5V', ''), ('2', '', 'GND', ''), ('3', '', 'GND', ''), ('4', '', 'GND', ''),
                                                    ('5', '', '+12V', ''), ('7', '', 'N138', '')]), L('L1', '330uH', '+5V', 'N138'),
             D('D3', 'SB160', 'N138', 'GND'), C('C4', '220uF', '+5V', 'GND'), C('C5', '22uF', '+12V', 'GND'), _jack('+12V'), _load('+5V')]
    b, cells = _cells(parts)
    assert b['nets']['N138']['role'] == 'switch_node' and [(c['class'], c['rail'], c['vout']) for c in cells.values()] == [('buck', '+12V', '+5V')]


def test_a_converter_named_like_a_linear_regulator_has_a_switch(monkeypatch):
    # L7980, a 2 A step-down converter: L79xx is also the negative linear regulators' name
    _by_record(monkeypatch, 'L7980', {'1': 'OUT', '2': 'SYNCH', '3': 'EN', '4': 'COMP', '5': 'FB', '6': 'FSW', '7': 'GND', '8': 'VCC'})
    parts = [_pads('U1', 'L7980', ['NSW', 'NSY', 'NEN', 'NCO', 'NFB', 'NFS', 'GND', '+12V'], 'Package_SO:SOIC-8'), L('L1', '10uH', 'NSW', '+5V'),
             D('D1', 'SS34', 'NSW', 'GND'), C('C1', '10uF', '+12V', 'GND'), C('C2', '22uF', '+5V', 'GND'), _jack('+12V'), _load('+5V')]
    b, cells = _cells(parts)
    assert b['nets']['NSW']['role'] == 'switch_node' and [(c['class'], c['rail'], c['vout']) for c in cells.values()] == [('buck', '+12V', '+5V')]


def test_an_out_without_a_capacitor_on_a_half_bridge_is_no_rail(monkeypatch):
    # L6599: OUT is the return of its high-side driver, between the two transistors
    _by_record(monkeypatch, 'L6599', {'1': 'VCC', '2': 'GND', '3': 'LVG', '4': 'OUT', '5': 'HVG', '6': 'VBOOT'})
    parts = [_pads('U1', 'L6599AD', ['+12V', 'GND', 'NLG', 'NMID', 'NHG', 'NB'], 'Package_SO:SO-16'), Q('Q1', 'IRF740', 'NHG', 'VBUS', 'NMID'),
             Q('Q2', 'IRF740', 'NLG', 'NMID', 'GND'), L('L1', '100uH', 'NMID', 'NRES'), C('C1', '100nF', 'NB', 'NMID'), C('C2', '10uF', 'VBUS', 'GND'),
             C('C3', '10uF', '+12V', 'GND')]
    assert 'NMID' not in _roles(parts).rails


def test_an_output_pad_with_nothing_on_it_is_no_rail(monkeypatch):
    # TPS63020: VOUT has two pads, and the board leaves one of them open
    _by_record(monkeypatch, 'TPS63020', {'1': 'VINA', '2': 'GND', '3': 'FB', '4': 'VOUT', '5': 'VOUT'})
    rails = _roles([_pads('U1', 'TPS63020', ['+5V', 'GND', 'NFB', '+3V3', 'NOPEN']), C('C1', '22uF', '+3V3', 'GND'), C('C2', '10uF', '+5V', 'GND'), _jack('+5V')]).rails
    assert '+3V3' in rails and 'NOPEN' not in rails


def test_a_modules_output_on_a_diode_is_a_rail(monkeypatch):
    # R-78E5.0: the module feeds the board through one half of a BAT54C, without a capacitor of its own
    _by_record(monkeypatch, 'R-78E5.0', {'1': '+VIN', '2': 'GND', '3': '+VOUT'})
    parts = [_pads('U4', 'R-78E5.0-0.5', ['+12V', 'GND', 'NOUT'], 'Converter_DCDC:Converter_DCDC_RECOM_R-78E-0.5_THT'), D('D3', 'BAT54', 'VCC', 'NOUT'),
             C('C1', '10uF', '+12V', 'GND'), C('C2', '10uF', 'VCC', 'GND'), _jack('+12V'), _load('VCC')]
    assert 'NOUT' in _roles(parts).rails


def _inverter(out, vin='+5V', fb=None):
    nets = [vin, 'GND', 'NCP', out, fb or 'NC5', vin, 'NC1', 'NC2']
    return [_pads('U2', 'LM27761', nets, 'QFN-8'), C('C1', '10uF', vin, 'GND'), C('C2', '1uF', 'NC1', 'NC2'), C('C3', '10uF', out, 'GND'),
            C('C4', '4.7uF', 'NCP', 'GND'), _jack(vin), _load(out)] + ([R('R1', '100k', out, fb), R('R2', '174k', fb, 'GND')] if fb else [])


def test_the_rail_of_an_inverter_is_below_ground(monkeypatch):
    names = {'1': 'VIN', '2': 'GND', '3': 'CPOUT', '4': 'VOUT', '6': 'EN', '7': 'C1-', '8': 'C1+'}
    volts = lambda parts, net: build(board(parts))['nets'][net]['volts']
    _by_record(monkeypatch, 'LM27761', names, below=('3', '4'))
    assert volts(_inverter('NOUT'), 'NOUT') == -5.0                         # an unregulated charge pump inverts its input
    assert volts(_inverter('3V3_N'), '3V3_N') == -3.3                       # the name states the size
    assert volts(_inverter('+3V3'), '+3V3') == 3.3                          # a sign in the name stands
    _by_record(monkeypatch, 'LM27761', names | {'5': 'VFB'}, below=('3', '4'))
    assert volts(_inverter('NOUT', fb='NFB'), 'NOUT') < 0                   # regulated: how far below is not known, the side is
    _by_record(monkeypatch, 'LM27761', names)
    assert volts(_inverter('3V3_N'), '3V3_N') == 3.3


@pytest.mark.parametrize('only, summary', [
    (True, '1.5-10 V input unregulated charge-pump inverter, 20 mA'), (True, '-2 to -15 V output non-synchronous inverting buck-boost converter'),
    (True, '4.5-40 V input, inverting power module with inductor'), (True, '3.1-14 V input inverting converter with a flying capacitor'),
    (False, 'unregulated charge pump, inverter or doubler, 200 mA'), (False, 'boost, SEPIC or inverting converter, 60 V'),
    (False, 'boost, buck or inverting regulator'), (False, 'fixed 5 V step-up output and fixed -5 V inverting buck-boost output'),
    (False, 'boost/SEPIC/inverting converter'), (False, 'boost, flyback, SEPIC and inverting converters')])
def test_only_a_part_that_can_do_nothing_else_is_an_inverter(only, summary):
    from haslam.circuit.roles import _INVERTS
    assert bool(_INVERTS.search(summary)) is only


def test_a_switch_collector_on_the_sense_pin_is_at_the_supply(monkeypatch):
    # MC34063 driving an external transistor: SWC, DRC and IPK are behind the sense resistor, SWE drives the gate, and Q2 is the boost's switch
    parts = lambda: [_pads('U1', 'MC34063AD', ['NIN', 'NDRV', 'NCT', 'GND', 'NFB', 'VDC', 'NIN', 'NIN'], 'Package_SO:SOIC-8'), R('R2', '0.22', 'VDC', 'NIN'),
                     L('L1', '470uH', 'NIN', 'NSW'), Q('Q2', 'IRF740', 'NDRV', 'NSW', 'GND', lib='Package_TO_SOT_THT:TO-220-3'), D('D2', 'UF4007', 'NHV', 'NSW'),
                     C('C4', '3.3uF', 'NHV', 'GND'), C('C1', '100uF', 'VDC', 'GND'), C('C3', '1nF', 'NCT', 'GND'), R('R3', '220k', 'NHV', 'NFB'),
                     R('R1', '10k', 'NFB', 'GND'), _jack('VDC'), _load('NHV')]
    before = {(c['class'], c['rail'], c['vin']) for c in _cells(parts())[1].values()}
    assert before == {('boost', 'NHV', 'NIN')}
    _by_record(monkeypatch, 'MC34063', {'1': 'SWC', '2': 'SWE', '3': 'CT', '4': 'GND', '5': 'FB', '6': 'VCC', '7': 'IPK', '8': 'DRC'})
    b, cells = _cells(parts())
    assert {(c['class'], c['rail'], c['vin']) for c in cells.values()} == before and b['nets']['NIN'].get('role') != 'switch_node'


def test_a_supply_a_part_makes_for_itself_takes_no_volts_of_the_board(monkeypatch):
    # LM5116: VCC is its own 7.4 V regulator, with a capacitor and the bootstrap diode
    _by_record(monkeypatch, 'LM5116', {'1': 'VIN', '2': 'GND', '3': 'VCC', '4': 'HB', '5': 'SW'})
    parts = lambda *more: [_pads('U2', 'LM5116', ['+48V', 'GND', 'NVCC', 'NHB', 'NSW'], 'HTSSOP-20'), C('C1', '1uF', 'NVCC', 'GND'), D('D2', '1N4148', 'NHB', 'NVCC'),
                           C('C2', '1uF', 'NHB', 'NSW'), C('C3', '10uF', '+48V', 'GND'), _jack('+48V'), *more]
    assert 'NVCC' not in _roles(parts()).rails
    assert 'NVCC' in _roles(parts(_load('NVCC'), C('C4', '1uF', 'NVCC', 'GND'), D('D5', 'SS14', 'NVCC', '+12V'), C('C6', '1uF', '+12V', 'GND'))).rails


def test_a_name_the_board_gives_is_read_as_ever():
    # what is said here of a record's names holds for none that the board draws: a load switch's two outputs before a filter are no switch
    # node, a module's 1V8_OUT stays a rail where only a transistor's gate is on it
    parts = [IC('U1', 'TPS22965DSG', 'Package_SON:WSON-8', [('1', 'VIN', 'VBAT', 'power_in'), ('2', 'VIN', 'VBAT', 'power_in'), ('3', 'ON', 'VBAT', 'input'),
                                                            ('4', 'VBIAS', 'VBAT', 'power_in'), ('5', 'GND', 'GND', 'power_in'), ('7', 'VOUT', 'NOUT', 'power_out'),
                                                            ('8', 'VOUT', 'NOUT', 'power_out')]),
             L('L1', '2.2uH', 'NOUT', '+3V3'), C('C1', '1uF', 'VBAT', 'GND'), C('C2', '1uF', '+3V3', 'GND'), C('C3', '1uF', '+3V3', 'GND'), _jack('VBAT'), _load('+3V3')]
    assert not _cells(parts)[1] and 'NOUT' not in _roles(parts).switch_nodes
    parts = [fp('U2', 'mosaic-X5', 'mod:LGA', [('1', '1V8', '1V8_OUT', 'power_out'), ('2', '+3V3', 'VDD_3V3', 'power_in'), ('3', 'GND', 'GND', 'power_in')]),
             Q('Q3', 'BSS138', '1V8', 'NPPS', 'MPPS', lib='Package_TO_SOT_SMD:SOT-23'), R('R1', '2.2k', '1V8', 'MPPS'), R('R2', '10k', '1V8', 'NRST'),
             C('C1', '1uF', '+3V3', 'GND'), _jack('+3V3')]
    assert '1V8' in _roles(parts).rails


@pytest.mark.parametrize('cathode', ('C', 'K'))
@pytest.mark.parametrize('one, two', (('SW', 'VOUT'), ('VOUT', 'SW')))
def test_a_diode_with_lettered_pads_tells_its_direction(cathode, one, two):
    # FAN5331 step-up converter on an Eagle board: the diode's pads are numbered A and C, and carry no names
    a, k = ('A', cathode)
    pads = [(a, 'NSW'), (k, 'VOUT')] if one == 'SW' else [(k, 'VOUT'), (a, 'NSW')]
    parts = [IC('U1', 'FAN5331', 'SOT23-5', [('1', 'SW', 'NSW', ''), ('2', 'GND', 'GND', ''), ('3', 'FB', 'NFB', ''), ('4', 'EN', '+3V3', ''), ('5', 'VIN', '+3V3', '')]),
             L('L1', '10uH', '+3V3', 'NSW'), fp('D1', 'MBR0540', 'SOD-123', [(n, net, '', '') for n, net in pads]), C('C1', '10uF', '+3V3', 'GND'),
             C('C2', '10uF', 'VOUT', 'GND'), R('R1', '110k', 'VOUT', 'NFB'), R('R2', '10k', 'NFB', 'GND'), _jack('+3V3'), _load('VOUT')]
    assert [(c['class'], c['rail'], c['vin']) for c in _cells(parts)[1].values()] == [('boost', 'VOUT', '+3V3')]


def test_a_modules_input_behind_a_filter_inductor_is_a_rail(monkeypatch):
    # R-78E5.0: 33 uH from +12V to its input, no capacitor there: that one is inside
    _by_record(monkeypatch, 'R-78E5.0', {'1': '+VIN', '2': 'GND', '3': '+VOUT'})
    parts = [_pads('U4', 'R-78E5.0-0.5', ['NIN', 'GND', '+5V'], 'Converter_DCDC:Converter_DCDC_RECOM_R-78E-0.5_THT'), L('L1', '33uH', '+12V', 'NIN'),
             C('C1', '22uF', '+12V', 'GND'), C('C2', '22uF', '+5V', 'GND'), _jack('+12V'), _load('+5V')]
    b, _ = _cells(parts)
    assert b['nets']['NIN']['role'] == 'rail' and b['nets']['NIN']['volts'] == pytest.approx(12)


def test_control_drive_and_internal_supply_names():
    from haslam.circuit.roles import control_pin, internal_supply, unnamed
    assert all(map(control_pin, ('PROG', 'TEMP', 'NTC', 'THERM', 'DITH', 'TSET', 'DT', 'DTC', 'RTD', 'RSLOPE', 'RFREQ', 'VERR', 'CTL', 'IBAT', 'HDRV', 'LODRV', 'HIDRV', 'DRVH', 'DRVL1')))
    assert all(map(internal_supply, ('REGN', 'VREG3', 'VREG5', 'BIAS', 'VBIAS', 'BP', 'BP/M', 'BYP', 'V7V')))
    assert not any(control_pin(n) or internal_supply(n) for n in ('SYS', 'BAT', 'SNS', 'PMID'))


def test_an_internal_supply_that_feeds_other_parts_stays_a_rail(monkeypatch):
    # VREG5 of a TPS51225 also supplies a logic part: two capacitors, as without a record
    _by_record(monkeypatch, 'TPS51225', {'1': 'VIN', '2': 'GND', '3': 'VREG5', '4': 'EN'})
    parts = [_pads('U1', 'TPS51225', ['+12V', 'GND', 'NREG', 'NEN']), C('C1', '10uF', '+12V', 'GND'), C('C2', '1uF', 'NREG', 'GND'), C('C3', '100nF', 'NREG', 'GND'),
             IC('U2', '74LVC1G04', 'SOT23-5', [('5', 'VCC', 'NREG', 'power_in'), ('3', 'GND', 'GND', 'power_in'), ('2', 'A', 'NA', 'input'), ('4', 'Y', 'NY', 'output')]), _jack('+12V')]
    assert 'NREG' in _roles(parts).rails
