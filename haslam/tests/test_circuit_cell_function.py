# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Converter output pins by function, not only by name (obd-solar FRICTION #45: PVOUT; corpus: converters whose pins
carry only pad numbers got no cell)."""
from circuit_fixtures import C, D, IC, L, Q, R

from haslam.circuit.netlist import Netlist
from haslam.circuit.roles import infer_roles
from haslam.circuit.structures import find_structures
from circuit_fixtures import board


def _cells(parts):
    nl = Netlist.from_board(board(parts))
    st = find_structures(nl, infer_roles(nl))
    return {c['id']: c for c in st['commutation_cells']}, st


def _ltc3115(names=True, types=True, nets=('+12V', 'VBUS', 'SW1', 'SW2', 'FB', 'B1', 'B2')):
    vin, vout, sw1, sw2, fb, b1, b2 = nets
    def pin(num, fn, net, t):
        return (num, fn if names else '', net, t if types else 'passive')
    u = IC('U1', 'LTC3115-1', 'Package_SO:TSSOP-20-1EP_4.4x6.5mm_P0.65mm_EP2.15x3.35mm', [
        pin('17', 'PVIN', vin, 'power_in'), pin('13', 'VIN', vin, 'power_in'), pin('18', 'SW1', sw1, 'passive'),
        pin('3', 'SW2', sw2, 'passive'), pin('4', 'PVOUT', vout, 'power_out'), pin('1', 'PGND', 'GND', 'power_in'),
        pin('8', 'FB', fb, 'input'), pin('16', 'BST1', b1, 'passive'), pin('15', 'BST2', b2, 'passive')])
    return [u, L('L1', '10uH', sw1, sw2), C('C1', '10uF', vin, 'GND'), C('C2', '100nF', vin, 'GND'),
            C('C3', '22uF', vout, 'GND'), C('C4', '100nF', vout, 'GND'), C('C5', '100nF', b1, sw1),
            C('C6', '100nF', b2, sw2), R('R1', '1M', vout, fb), R('R2', '90.9k', fb, 'GND'),
            IC('U2', 'ESP32-C3', 'Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm', [('1', '', vout, ''), ('2', '', 'GND', '')])]


def _check(cells):
    assert set(cells) == {'cell:buck:U1', 'cell:boost:U1'}, sorted(cells)
    return cells['cell:buck:U1']['rail'], cells['cell:boost:U1']['rail']


def test_pvout_named_and_typed():
    assert _check(_cells(_ltc3115())[0]) == ('+12V', 'VBUS')


def test_output_by_type_alone():
    """An output pin with a name no pattern knows (XOUT) but electrical type power_out."""
    parts = _ltc3115()
    parts[0] = IC('U1', 'LTC3115-1', 'Package_SO:TSSOP-20-1EP_4.4x6.5mm_P0.65mm_EP2.15x3.35mm', [
        (n, 'XOUT' if n == '4' else f, net, t) for n, f, net, t in
        [('17', 'PVIN', '+12V', 'power_in'), ('13', 'VIN', '+12V', 'power_in'), ('18', 'SW1', 'SW1', 'passive'),
         ('3', 'SW2', 'SW2', 'passive'), ('4', 'PVOUT', 'VBUS', 'power_out'), ('1', 'PGND', 'GND', 'power_in'),
         ('8', 'FB', 'FB', 'input'), ('16', 'BST1', 'B1', 'passive'), ('15', 'BST2', 'B2', 'passive')]])
    assert _check(_cells(parts)[0]) == ('+12V', 'VBUS')


def test_pad_numbers_only_named_nets():
    """No pin names, no pin types (an Eagle or Altium import): the feedback divider and the capacitors find the output."""
    assert _check(_cells(_ltc3115(names=False, types=False))[0]) == ('+12V', 'VBUS')


def test_pad_numbers_only_numbered_nets():
    """No pin names or types and numbered nets: only the input rail and ground keep a name."""
    nets = ('+12V', 'Net-(U1-Pad4)', 'Net-(U1-Pad18)', 'Net-(U1-Pad3)', 'Net-(R1-Pad2)', 'Net-(C5-Pad1)', 'Net-(C6-Pad1)')
    cells, st = _cells(_ltc3115(names=False, types=False, nets=nets))
    assert _check(cells) == ('+12V', 'Net-(U1-Pad4)')


def test_internal_regulator_cap_pin_is_not_an_output():
    """An MCU's VCAP pin is typed power_out but holds only its capacitors (an internal LDO): the MCU's SMPS buck must
    not read it as a boost output (STM32H735 on azonenberg-dumptruck lost its buck cell)."""
    from circuit_fixtures import buck_board
    parts = buck_board()
    u = parts[0]
    u.pads.append(type(u.pads[0])(**{**u.pads[0].__dict__, 'number': '7', 'pinfunction': 'VCAP', 'pintype': 'power_out',
                                     'net': 'VCORE'}))
    parts.append(C('C9', '2.2uF', 'VCORE', 'GND'))
    cells, _ = _cells(parts)
    assert set(cells) == {'cell:buck:U1'}, sorted(cells)


def _strip(parts, keep_nets=('GND',)):
    """Pad-number-only version of a board: no pin names or types; every net but `keep_nets` renamed Net-(<ref>-Pad<n>)."""
    import copy
    parts = copy.deepcopy(parts)
    ren = {}
    for f in parts:
        for pad in f.pads:
            if pad.net and pad.net not in keep_nets and pad.net not in ren:
                ren[pad.net] = f"Net-({f.ref}-Pad{pad.number})"
    for f in parts:
        for pad in f.pads:
            pad.pinfunction, pad.pintype = '', ''
            if pad.net in ren:
                pad.net = ren[pad.net]
    return parts, ren


def test_pads_only_buck_on_numbered_nets_gets_cell_rails_and_feedback():
    """The name audit's hardest case (gates 1, 3, 4, 5): a buck with no pin names, no pin types and numbered nets
    except GND still yields its switch node, input rail, cell and feedback victim."""
    from circuit_fixtures import buck_board
    parts, ren = _strip(buck_board())
    nl = Netlist.from_board(board(parts))
    r = infer_roles(nl)
    st = find_structures(nl, r)
    assert ren['SW'] in r.switch_nodes, sorted(r.switch_nodes)
    cells = [c for c in st['commutation_cells'] if c['class'] == 'buck']
    assert cells and cells[0]['rail'] == ren['+12V'], st['commutation_cells']
    assert ren['+12V'] in r.rails and ren['+3V3'] in r.rails
    fb = [v for v in st['victims'] if v.get('class') == 'feedback']
    assert fb and ren['FB'] in fb[0]['nets'], st['victims']


def test_unnamed_pin_sem_by_topology():
    from circuit_fixtures import buck_board
    load = IC('U2', 'STM32G031K8', 'Package_QFP:LQFP-32_7x7mm_P0.8mm', [('1', 'VDD', '+3V3', 'power_in'),
                                                                        ('2', 'VSS', 'GND', 'power_in')])
    parts, ren = _strip(buck_board() + [load])
    r = infer_roles(nl := Netlist.from_board(board(parts)))
    assert {p.number: r.sem(p) for p in nl.parts['U1'].active_pins()}['3'] == 'supply'   # the TPS54202's record: VIN
    parts[0].value = 'SY8088AAC'            # a regulator the parts library has no record of
    nl = Netlist.from_board(board(parts))
    r = infer_roles(nl)
    u1 = nl.parts['U1']
    sems = {p.number: r.sem(p) for p in u1.active_pins()}
    assert sems['1'] == 'ground'            # on GND
    # a regulator's decoupled pins may be outputs: left to the converter code, never called a supply input
    assert sems['3'] is None and sems['2'] is None
    loads = [p for q in nl.parts.values() if q.ref.startswith('U') and q.ref != 'U1' for p in q.active_pins()
             if p.net == ren['+3V3']]
    assert loads and all(r.sem(p) == 'supply' for p in loads)      # an MCU's pins on the decoupled +3V3: supply


def test_fixed_output_buck_boost_pads_only_takes_the_fed_rail_as_output():
    """A fixed-output 4-switch buck-boost (TPS63031: FB tied to VOUT, no divider) with pad numbers only: the output is
    the decoupled rail that feeds the board (most caps and loads), the input the other (VINA's RC node is not it)."""
    u = IC('U1', 'TPS63031', 'Package_SON:Texas_DSK0010A', [
        ('1', '', '+3V3', ''), ('2', '', 'SWB', ''), ('3', '', 'GND', ''), ('4', '', 'SWA', ''), ('5', '', 'VBAT', ''),
        ('6', '', 'VINA', ''), ('7', '', 'VINA', ''), ('8', '', 'VINA', ''), ('9', '', 'GND', ''), ('10', '', '+3V3', '')])
    parts = [u, L('L1', '1.5uH', 'SWA', 'SWB'), C('C1', '10uF', 'VBAT', 'GND'), C('C2', '10uF', 'VBAT', 'GND'),
             C('C3', '22uF', '+3V3', 'GND'), C('C4', '22uF', '+3V3', 'GND'), C('C5', '100nF', '+3V3', 'GND'),
             C('C6', '100nF', 'VINA', 'GND'), R('R1', '100', 'VBAT', 'VINA'),
             IC('U2', 'ESP32-C3', 'Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm', [('1', '', '+3V3', ''), ('2', '', 'GND', '')])]
    cells, _ = _cells(parts)
    assert cells.get('cell:boost:U1', {}).get('rail') == '+3V3', cells
    assert cells.get('cell:buck:U1', {}).get('rail') == 'VBAT', cells


def _sy8089(fed=True, value='SY8089AAAC'):
    """SY8089-style SOT23-5 buck, pad numbers only: 1 EN and 4 IN on the input net with ONE cap, 3 LX, 5 FB on a divider.
    The input is fed through a power-path FET and a Schottky (olimex esp32-devkit-lipo); a soft-start-like pin net
    holding only the controller and one cap stands beside it."""
    u = IC('U1', value, 'Package_TO_SOT_SMD:SOT-23-5', [
        ('1', '', 'NIN', ''), ('2', '', 'GND', ''), ('3', '', 'NLX', ''), ('4', '', 'NIN', ''), ('5', '', 'NFB', '')])
    parts = [u, L('L1', '2.2uH', 'NLX', '+3V3'), C('C1', '22uF', 'NIN', 'GND'), C('C2', '22uF', '+3V3', 'GND'),
             R('R1', '470k', '+3V3', 'NFB'), R('R2', '100k', 'NFB', 'GND'),
             IC('U2', 'ESP32', 'Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm', [('1', '', '+3V3', ''), ('2', '', 'GND', '')])]
    if fed:
        parts += [Q('Q1', 'WPM2015', 'NG', 'NIN', 'VBAT'), D('D1', '1N5819', 'NIN', 'VUSB'),
                  C('C3', '10uF', 'VBAT', 'GND'), C('C4', '10uF', 'VUSB', 'GND')]
    return parts


def test_input_with_one_cap_counts_when_a_power_part_feeds_it():
    """One input cap is enough when a FET or diode also sits on the net; without them (the net holds only the
    controller and one cap, like a soft-start or internal-LDO pin) _vin_pins does not take it as an input."""
    cells, _ = _cells(_sy8089(fed=True))
    assert cells.get('cell:buck:U1', {}).get('caps') == ['C1'], cells
    # without the FET/diode, _vin_pins still finds no input; the buck finder of #184 then takes the controller's
    # non-inductor pin by the part-number table, so a cell exists either way
    from haslam.circuit import structures as S
    nl = Netlist.from_board(board(_sy8089(fed=False, value='SY8088AAC')))      # (no library record of its pins)
    r = infer_roles(nl)
    u = [k for k, p in nl.parts.items() if p.refdes == 'U1'][0]
    assert S._vin_pins(S._B(nl, r), u, set(r.switch_nodes)) == []


def test_synchronous_boost_output_with_one_cap_is_not_its_input():
    """MCP1640-style boost, pad numbers only (git4dcc rtb-d13): VIN/EN on the inductor's far end, VOUT on a net with one
    cap that feeds loads and a feedback divider. VOUT is not taken as the input: the cell stays a boost."""
    u = IC('U1', 'MCP1640', 'Package_TO_SOT_SMD:SOT-23-6', [
        ('1', '', 'NSW', ''), ('2', '', 'GND', ''), ('3', '', 'VLDO', ''), ('4', '', 'NFB', ''), ('5', '', 'NOUT', ''),
        ('6', '', 'VLDO', '')])
    parts = [u, L('L1', '4.7uH', 'NSW', 'VLDO'), C('C1', '10uF', 'VLDO', 'GND'), C('C2', '1uF', 'VLDO', 'GND'),
             C('C3', '10uF', 'NOUT', 'GND'), R('R1', '976k', 'NOUT', 'NFB'), R('R2', '562k', 'NFB', 'GND'),
             IC('U2', 'MCU', 'Package_DFN_QFN:QFN-32-1EP_5x5mm_P0.5mm', [('1', '', 'NOUT', ''), ('2', '', 'GND', '')])]
    cells, _ = _cells(parts)
    assert 'cell:buck:U1' not in cells, cells


def test_fixed_output_buck_boost_input_that_feeds_another_converter_stays_input():
    """TPS63070 with pad numbers only (pqws-atmo): its input V_In from the connector also feeds two other regulators, so
    it has more 'consumers' than the fixed 5V output (no divider) that feeds one sensor. Another converter's input is not
    a load, so V_In is not taken as the output."""
    u = IC('U4', 'TPS63070', 'Package_DFN_QFN:Texas_RNM0015A', [
        ('1', '', 'V_In', ''), ('12', '', 'V_In', ''), ('7', '', '5V', ''), ('11', '', 'Net-(L2-Pad1)', ''), ('9', '', 'Net-(L2-Pad2)', ''),
        ('10', '', 'GND', ''), ('3', '', 'NVAUX', '')])
    J = IC('J1', 'Conn_01x02', 'Connector_JST:JST_PH_B2B-PH-K_1x02_P2.00mm_Vertical', [('1', '', 'V_In', ''), ('2', '', 'GND', '')])
    parts = [u, J, L('L2', '1.5uH', 'Net-(L2-Pad1)', 'Net-(L2-Pad2)'), C('C13', '10uF', 'V_In', 'GND'), C('C10', '10uF', 'V_In', 'GND'),
             C('C15', '22uF', '5V', 'GND'), C('C16', '22uF', '5V', 'GND'), C('C14', '100nF', 'NVAUX', 'GND'),
             IC('U3', 'TPS63031', 'Package_SON:Texas_DSK0010A', [('5', '', 'V_In', ''), ('3', '', 'GND', '')]),
             IC('U6', 'AP2112K-1.8', 'Package_TO_SOT_SMD:SOT-23-5', [('1', '', 'V_In', ''), ('2', '', 'GND', '')]),
             IC('U5', 'SCD41', 'Sensor:Sensirion_SCD4x-1EP_10.1x10.1mm_P1.25mm_EP4.8x4.8mm',
                [('7', '', '5V', ''), ('6', '', 'GND', '')])]
    cells, _ = _cells(parts)
    assert cells.get('cell:buck:U4', {}).get('rail') == 'V_In', cells
    assert cells.get('cell:boost:U4', {}).get('rail') == '5V', cells
