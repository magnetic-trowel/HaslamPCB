# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.circuit.directions and the rail sources and DC plan built on it: boards whose pads carry no pin names."""
from circuit_fixtures import C, D, board, fp

from haslam.circuit import brief as B
from haslam.circuit.directions import diode_ends, regulator_ends
from haslam.circuit.netlist import Netlist
from haslam.circuit.roles import cells_inverting, infer_roles
from haslam.excite import dc as DC

SOD = 'lib:SOD-323'


def bare(ref, value, *nets, lib=SOD, nums=None):
    """A part whose pads carry a number and a net, no name and no type."""
    return fp(ref, value, lib, [(n, net, '', '') for n, net in zip(nums or range(1, 99), nets)])


def ends(part):
    nl = Netlist.from_board(board([part, C('C1', '1uF', 'X', 'GND')]))
    e = diode_ends(nl, nl.parts[part.ref])
    return e and e[:2]


def test_a_diodes_direction_comes_from_its_symbol_its_pads_its_nets_or_kicads_library():
    assert ends(D('D1', '1N5819', k='OUT', a='IN')) == ('IN', 'OUT')
    assert ends(bare('D1', '1N5819', 'IN', 'OUT', nums=['A', 'K'])) == ('IN', 'OUT')
    assert ends(bare('D1', '1N5819', '.J1 > .pin1 to .D1 > .anode', 'OUT')) == ('.J1 > .pin1 to .D1 > .anode', 'OUT')
    assert ends(bare('D1', '1N5819', 'IN', 'Net-(D1-K)')) == ('IN', 'Net-(D1-K)')
    assert ends(bare('D1', '1N5819', 'OUT', 'IN', lib='Diode_SMD:D_SOD-123')) == ('IN', 'OUT')
    # another library may number either end 1; a net named after some other diode's terminal says nothing here
    assert ends(bare('D1', '1N5819', 'OUT', 'IN')) is None
    assert ends(bare('D1', '1N5819', 'Net-(D11-K)', 'IN')) is None


def test_an_unnamed_regulators_output_is_the_net_that_states_its_voltage():
    def reg(value, *nets):
        nl = Netlist.from_board(board([bare('U3', value, *nets, lib='lib:SOT-23-5'), C('C1', '1uF', nets[0], 'GND'),
                                       C('C2', '1uF', nets[-1], 'GND')]))
        e = regulator_ends(nl, infer_roles(nl), 'U3')
        return e and e[:2]
    assert reg('AP2112K-3.3', '+5V', 'GND', '+3V3') == ('+5V', '+3V3')
    assert reg('LM1117', '+5V', 'GND', '+3V3') == ('+5V', '+3V3')          # no voltage in the number: it steps down
    assert reg('LM1117', 'RAIL_A', 'GND', 'RAIL_B') is None


def plan(parts):
    b = board(parts)
    br = B.build(b, inverting=cells_inverting(True))
    return br, DC._nominal_plan(b, None, br)[1]


def loads():
    return [fp('U1', 'STM32F103C8T6', 'Package_QFP:LQFP-48_7x7mm_P0.5mm',
               [('1', '+3V3', 'VDD', 'power_in'), ('2', 'GND', 'VSS', 'power_in')]), C('C3', '100nF', '+3V3', 'GND')]


def test_an_unnamed_regulator_feeds_its_output_and_is_no_load_on_it():
    """fabplane: an AP2112K with bare pads was a 0.3 A load on its input and on the rail it makes, whose source was a
    memory-card socket."""
    br, pl = plan([fp('J1', 'Barrel_Jack', 'Connector_BarrelJack:BarrelJack_Horizontal', [('1', '+5V', '', ''), ('2', 'GND', '', '')]),
                   bare('U3', 'AP2112K-3.3', '+5V', 'GND', '+3V3', lib='lib:SOT-23-5'), C('C1', '1uF', '+5V', 'GND'),
                   fp('J3', 'MicroSD', 'Connector_Card:microSD_HC', [('4', '+3V3', '', ''), ('6', 'GND', '', '')])] + loads())
    f = pl.feeds['+3V3']
    assert (f['kind'], f['ref'], f['rin']) == ('linear', 'U3', '+5V')
    assert 'U3' not in {l['ref'] for l in pl.loads}


def test_a_diode_of_unknown_direction_feeds_the_rail_nothing_else_can_feed():
    usb = fp('J1', 'Barrel_Jack', 'Connector_BarrelJack:BarrelJack_Horizontal', [('1', '+5V', '', ''), ('2', 'GND', '', '')])
    for nets in (('+5V', '+3V3'), ('+3V3', '+5V')):                       # whichever pad is 1
        br, pl = plan([usb, bare('D1', '1N5819', *nets), C('C1', '1uF', '+5V', 'GND')] + loads())
        assert (pl.feeds['+3V3']['ref'], pl.feeds['+3V3']['rin']) == ('D1', '+5V') and '+5V' in pl.feeds


def test_a_direction_the_board_does_not_state_is_said_and_no_current_is_planned_on_it():
    hdr = lambda r, n: fp(r, 'Conn_01x04', 'Connector_PinHeader_2.54mm:PinHeader_1x04',
                          [('1', n, '', ''), ('2', 'GND', '', ''), ('3', f'{r}_SDA', '', ''), ('4', f'{r}_SCL', '', '')])
    br, pl = plan([hdr('J1', '+5V'), hdr('J2', '+3V3'), bare('D1', '1N5819', '+3V3', '+5V'), C('C1', '1uF', '+5V', 'GND')] + loads())
    assert br['nets']['+3V3']['source']['kind'] == 'unknown'
    assert '+3V3' not in pl.feeds
    assert any(n.startswith('+3V3: no source part') and 'D1' in n for n in pl.notes)


def test_an_unnamed_diode_behind_the_input_jack_feeds_the_rail_and_not_the_connector_it_supplies():
    """A 12 V jack through a diode with bare pads: the lamp connector on +12V became the board's source."""
    jack = fp('J3', 'Barrel_Jack', 'Connector_BarrelJack:BarrelJack_Horizontal', [('1', 'Net-(D7-Pad2)', '', ''), ('2', 'GND', '', '')])
    lamp = fp('J2', 'Mini-DIN-6', 'lib:MD60S', [('1', '+3V3', '', ''), ('2', 'RED', '', ''), ('3', 'GREEN', '', ''), ('4', 'GND', '', '')])
    br, pl = plan([jack, lamp, bare('D7', 'SBR8U60P5', '+3V3', 'Net-(D7-Pad2)')] + loads())
    assert pl.feeds['+3V3']['ref'] in ('J3', 'D7')              # D7 when the jack's own net is a rail too
    assert 'J2' not in {f['ref'] for f in pl.feeds.values()}


def test_an_unnamed_regulator_on_a_rail_with_a_source_of_its_own_draws_from_it():
    """A load switch with bare pads on the output of a named regulator is that rail's load; its own output is not known."""
    parts = [fp('J1', 'Barrel_Jack', 'Connector_BarrelJack:BarrelJack_Horizontal', [('1', '+5V', '', ''), ('2', 'GND', '', '')]),
             fp('U3', 'AP2112K-3.3', 'Package_TO_SOT_SMD:SOT-23-5', [('1', '+5V', 'VIN', 'power_in'), ('2', 'GND', 'GND', 'power_in'),
                                                                     ('5', '+3V3', 'VOUT', 'power_out')]),
             bare('U4', 'TPS22917DBV', '+3V3', 'GND', 'EN', 'CT', 'QOD', 'LCD_PWR', lib='Package_TO_SOT_SMD:SOT-23-6'),
             C('C1', '1uF', '+5V', 'GND')]
    br, pl = plan(parts + loads())
    assert [l['rail'] for l in pl.loads if l['ref'] == 'U4'] == ['+3V3']


def test_an_unnamed_diode_behind_an_inductor_is_a_boosts_rectifier():
    """Whether or not the pins of the converter let its switch node be recognised."""
    def source(fns):
        parts = [fp('J1', 'Barrel_Jack', 'Connector_BarrelJack:BarrelJack_Horizontal', [('1', '+5V', '', ''), ('2', 'GND', '', '')]),
                 fp('J2', 'Screw_Terminal_01x02', 'TerminalBlock:TerminalBlock_bornier-2_P5.08mm', [('1', '+12V', '', ''), ('2', 'GND', '', '')]),
                 bare('L1', '4u7', '+5V', 'Net-(D1-Pad2)', lib='lib:L_4x4'), bare('D1', 'NRVTS245', '+12V', 'Net-(D1-Pad2)'),
                 fp('U1', 'TPS65131', 'lib:QFN-24', [(str(i + 1), n, f, '') for i, (n, f) in
                                                     enumerate(zip(('Net-(D1-Pad2)', '+5V', 'GND', 'FB'), fns))]),
                 C('C1', '6u8', '+12V', 'GND'), C('C2', '6u8', '+5V', 'GND')]
        roles = infer_roles(Netlist.from_board(board(parts)))
        s = roles.nets['+12V'].attrs['source']
        return bool(roles.switch_nodes), s['kind'], s.get('ref'), s.get('via')
    assert source(('SW', 'VIN', 'GND', 'FB')) == (True, 'derived', 'D1', 'diode')
    assert source(('', '', '', ''))[1:] == ('derived', 'D1', 'diode')
