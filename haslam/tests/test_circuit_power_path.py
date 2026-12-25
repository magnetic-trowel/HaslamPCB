# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Supply current keeps its role along its series path (haslam.circuit.roles._supply_paths), and a net that carries a
load's current without an IC on it is found, bounded by its parts and judged on the finished copper
(haslam.circuit.load_paths, haslam.board_hazards)."""
import pytest
from circuit_fixtures import C, D, IC, Q, R, board, fp

from haslam.board.model import Rules, Track
from haslam.circuit.brief import build
from haslam.circuit.load_paths import widths


def conn(ref, *nets, value='Conn', lib='TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS'):
    return fp(ref, value, lib, [(str(i + 1), n, '', 'passive') for i, n in enumerate(nets)])


def fuse(ref, a, b, value='Fuse'):
    return fp(ref, value, 'Fuse:Fuse_1812_4532Metric', [('1', a, '', 'passive'), ('2', b, '', 'passive')])


def ldo(vin='VIN', vout='+3V3', typ='power_in'):
    return IC('U1', 'AP2112K-3.3', 'Package_TO_SOT_SMD:SOT-23-5', [('1', 'VIN', vin, typ), ('2', 'GND', 'GND', 'power_in'), ('5', 'VOUT', vout, 'power_out')])


def mcu():
    return IC('U2', 'STM32F103', 'Package_QFP:LQFP-48', [('1', 'VDD', '+3V3', 'power_in'), ('2', 'VSS', 'GND', 'power_in'), ('3', 'PA0', 'SIG', 'bidirectional'),
                                                         ('4', 'PA1', 'DRV', 'bidirectional')])


def caps():
    return [C('C1', '10uF', 'VIN', 'GND'), C('C2', '10uF', '+3V3', 'GND'), C('C3', '100nF', '+3V3', 'GND')]


def nets(parts):
    return build(board(parts))['nets']


# ------------------------------------------------------------------------------- supply paths
def test_a_supply_keeps_its_role_through_transistor_and_fuse():
    n = nets([conn('J1', 'Net-(J1-Pin_1)', 'GND'), Q('Q1', 'AO3401', 'GND', 'Net-(J1-Pin_1)', 'Net-(F1-Pad2)'), fuse('F1', 'Net-(F1-Pad2)', 'VIN'),
              ldo(), mcu(), *caps()])
    assert n['Net-(J1-Pin_1)']['role'] == n['Net-(F1-Pad2)']['role'] == n['VIN']['role'] == 'rail'


def test_a_signal_clamped_to_a_rail_is_no_supply():
    n = nets([conn('J1', 'VIN', 'GND', 'IN'), ldo(), mcu(), *caps(), D('D1', 'BAT54', '+3V3', 'IN'), R('R1', '1k', 'IN', 'SIG')])
    assert n['IN']['role'] != 'rail' and not n['IN'].get('carries')


def test_the_return_through_a_shunt_is_marked():
    n = nets([conn('J1', 'VIN', 'BATN'), R('R9', '0.01', 'BATN', 'GND', lib='Resistor_SMD:R_2512_6332Metric'), ldo(), mcu(), *caps()])
    assert n['BATN']['role'] != 'rail' and n['BATN']['power_path']
    from haslam.route.power_copper import classify
    power, ground, _, victims = classify(dict(nets=n), set(n))
    assert 'BATN' in power and 'BATN' not in ground | victims


# ------------------------------------------------------------------------------- load paths
def relay(ref='K1', value='SRD-05VDC', com='COM', no='NO', nc='NC'):
    return fp(ref, value, 'Relay_THT:Relay_SPDT', [('1', com, '', 'passive'), ('2', '+5V', '', 'passive'), ('3', no, '', 'passive'), ('4', nc, '', 'passive'),
                                                   ('5', 'COIL', '', 'passive')])


def relay_board(value='SRD-05VDC', terminal='Conn', extra=()):
    return [relay(value=value), D('D1', '1N4148', '+5V', 'COIL'), Q('Q1', '2N7002', 'DRV', 'COIL', 'GND'), conn('J1', 'COM', 'NO', 'NC', value=terminal),
            conn('J2', '+5V', 'GND'), C('C5', '10uF', '+5V', 'GND'), C('C6', '10uF', '+5V', 'GND'), ldo(vin='+5V'), mcu(), *caps(), *extra]


def test_relay_contacts_carry_a_load_and_the_coil_does_not():
    n = nets(relay_board())
    assert {k for k, d in n.items() if d.get('carries')} == {'COM', 'NO', 'NC'}
    c = n['COM']['carries']
    assert c['assumed'] and 'land' in c['limit']                    # nothing states a current: the land's, and said so
    assert widths(dict(nets=n))['COM'][0] == pytest.approx(1.0, rel=0.01)      # the fixture's 1 mm lands
    assert widths(dict(nets=n), {'COM': 0.5})['COM'] == (pytest.approx(0.115, abs=0.02), False)    # a stated current wins


def test_a_contact_that_is_read_is_a_signal():
    n = nets(relay_board(extra=[R('R1', '10k', 'NO', '+3V3'), C('C9', '1uF', 'COM', 'AIN'), IC('U5', 'OPA1612', 'Package_SO:SOIC-8', [
        ('1', 'IN+', 'AIN', 'input'), ('8', 'V+', '+5V', 'power_in'), ('4', 'V-', 'GND', 'power_in')])]))
    assert not n['NO'].get('carries') and not n['COM'].get('carries')


def test_the_weakest_rating_limits_the_path():
    n = nets(relay_board('G5LE 10A 250VAC', extra=[]) + [fuse('F1', 'NO2', 'OUT', '2A'), relay('K2', '10A 250VAC', 'COM2', 'NO2', 'NC2'),
                                                         conn('J3', 'OUT', 'COM2', 'NC2')])
    assert n['COM']['carries']['amps'] == 10 and not n['COM']['carries']['assumed'] and n['COM']['carries']['volts_rated'] == 250
    assert n['NO2']['carries']['amps'] == n['OUT']['carries']['amps'] == 2          # the fuse, on both of its sides


def test_a_low_side_switch_to_a_connector():
    n = nets([conn('J1', 'VIN', 'GND'), ldo(), mcu(), *caps(), Q('Q1', 'AO3400 5.8A', 'DRV', 'LOAD', 'GND'), conn('J2', 'VIN', 'LOAD')])
    assert n['LOAD']['carries']['amps'] == 2.39 and n['LOAD']['carries']['assumed']      # not its 5.8 A on a heat sink: its 1 mm land's
    n = nets([conn('J1', 'VIN', 'GND'), ldo(), mcu(), *caps(), Q('Q1', 'NMOS', 'DRV', 'LOAD', 'GND'), conn('J2', 'VIN', 'LOAD', value='13.5A 600V')])
    c = n['LOAD']['carries']                    # the transistor states nothing: its land limits it, not the terminal's 13.5 A
    assert c['amps'] == 2.39 and c['assumed'] and c['volts_rated'] is None
    n = nets([conn('J1', 'VIN', 'GND'), ldo(), mcu(), *caps(), Q('Q1', '2N7002', 'DRV', 'LOAD', 'GND'), conn('J2', 'VIN', 'LOAD'), R('R1', '4k7', 'LOAD', '+3V3')])
    assert not n['LOAD'].get('carries')         # an open drain with a pull-up: a signal


# ------------------------------------------------------------------------------- the finished board and the hazards
def test_narrow_copper_and_unstated_currents_are_reported():
    from haslam import board_hazards as B
    bd = board(relay_board('G5LE 10A 250VAC'))
    br = build(bd)
    bd.tracks = [Track(uuid='1', net='COM', layer='F.Cu', width=0.15, start=(5.0, 0.0), end=(25.0, 0.0)),
                 Track(uuid='2', net='NO', layer='F.Cu', width=8.0, start=(5.0, 9.0), end=(25.0, 9.0)),
                 Track(uuid='3', net='SIG', layer='F.Cu', width=0.15, start=(5.0, 5.0), end=(25.0, 5.0))]
    h = B.load_width_hazards(bd, br)
    assert [(x['code'], x['objects']) for x in h] == [('load_net_narrow', ['COM'])]
    assert h[0]['evidence']['narrowest_mm'] == 0.15 and h[0]['evidence']['need_mm'] > 6
    codes = [x['code'] for x in B.load_hazards(Rules(), br, 'x.kicad_pcb', bd)]
    assert codes == ['load_clearance_unproven']         # rated 250 V, 0.2 mm; the current is stated by the relay
    bd = board(relay_board())
    assert 'load_current_unstated' in [x['code'] for x in B.load_hazards(Rules(), build(bd), 'x.kicad_pcb', bd)]


def test_a_supply_return_is_as_wide_as_its_rail():
    from haslam.route.constraints import _path_rails
    bd = board([conn('J1', 'VIN', 'BATN'), R('R9', '0.01', 'BATN', 'GND', lib='Resistor_SMD:R_2512_6332Metric'), ldo(), mcu(), *caps()])
    assert _path_rails(bd, build(bd), {'VIN': (1.0, 0.5), '+3V3': (0.5, 0.2)}) == {'BATN': {'VIN'}}


@pytest.mark.parametrize('value,amps,assumed,codes', [
    ('G5LE-1 coil 5V 80mA contact 10A 250VAC', 10, False, ['load_clearance_unproven']),
    ('SRD-05VDC-SL-C', 2.39, True, ['load_current_unstated', 'load_voltage_unknown']),
    ('SRD-05VDC 71.4mA', 2.39, True, ['load_current_unstated', 'load_voltage_unknown'])])
def test_a_relays_coil_never_silences_its_contacts(value, amps, assumed, codes):
    """R1 B3: the coil's 80 mA was taken for the contacts' rating as a fact, its 5 V for their voltage."""
    from haslam import board_hazards as B
    bd = board(relay_board(value))
    br = build(bd)
    c = br['nets']['COM']['carries']
    assert (c['amps'], c['assumed']) == (amps, assumed)
    assert [x['code'] for x in B.load_hazards(Rules(), br, 'x.kicad_pcb', bd)] == codes
    bd.tracks = [Track(uuid='1', net='COM', layer='F.Cu', width=0.15, start=(5.0, 0.0), end=(25.0, 0.0))]
    assert [x['code'] for x in B.load_width_hazards(bd, br)] == ['load_net_narrow']


def test_two_contacts_of_a_connector_carry_twice_its_rating():
    j = conn('J1', 'COM', 'COM', 'NO', 'NC', value='8A 130V Screw Terminal')
    parts = [p for p in relay_board('G5RL contact 16A 250VAC') if p.ref != 'J1'] + [j]
    n = nets(parts)
    assert n['COM']['carries']['amps'] == 16 and n['NO']['carries']['amps'] == 8


def test_a_failed_width_check_is_said(monkeypatch):
    from haslam import settings
    from haslam.circuit import load_paths
    from haslam.route.constraints import load_widths
    monkeypatch.setattr(load_paths, 'widths', lambda *a, **k: 1 / 0)
    monkeypatch.setattr(settings, '_NOTICES', {})
    bd = board(relay_board())
    assert load_widths('x.kicad_pcb', bd, build(bd)) == {} and [x['code'] for x in settings.notices()] == ['load_widths_failed']
    with pytest.raises(ZeroDivisionError):
        load_widths('x.kicad_pcb', bd, build(bd), strict=True)
