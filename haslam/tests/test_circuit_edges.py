# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""'Is this net fast?' as a computation (haslam.circuit.edges): driver rise time against route delay."""
from circuit_fixtures import C, IC, R, board, fp
from shapely.geometry import box

from haslam.board.model import Track
from haslam.circuit import edges as E
from haslam.circuit.brief import build
from haslam.circuit.netlist import Netlist
from haslam.circuit.roles import infer_roles


def _parts():
    fpga = IC('U1', 'ICE40UP5K-SG48', 'Package_DFN_QFN:QFN-48-1EP_7x7mm_P0.5mm',
              [('1', 'IOB_3', 'LED_DATA', 'bidirectional'), ('2', 'IOB_4', 'SPI_CLK', 'bidirectional'),
               ('5', 'VCCIO', '+3V3', 'power_in'), ('49', 'GND', 'GND', 'power_in')])
    hc = IC('U2', '74HC595', 'Package_SO:SOIC-16_3.9x9.9mm_P1.27mm',
            [('14', 'SER', 'LED_DATA', 'input'), ('11', 'SRCLK', 'SPI_CLK', 'input'), ('9', 'QH\'', 'SLOW_OUT', 'output'),
             ('16', 'VCC', '+3V3', 'power_in'), ('8', 'GND', 'GND', 'power_in')])
    sens = IC('U3', 'XYZ123', 'Package_SO:SOIC-8_3.9x4.9mm_P1.27mm',
              [('1', 'OUT', 'MYSTERY', 'output'), ('2', 'VDD', '+3V3', 'power_in'), ('3', 'GND', 'GND', 'power_in')])
    j = fp('J1', 'Conn', 'Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical',
           [('1', 'SLOW_OUT', '', ''), ('2', 'MYSTERY', '', ''), ('3', 'GND', '', '')])
    return [fpga, hc, sens, j, C('C1', '100nF', '+3V3', 'GND'), C('C2', '10uF', '+3V3', 'GND', lib='Capacitor_SMD:C_0805_2012Metric')]


def _roles(size_mm=None):
    b = board(_parts())
    if size_mm:
        b.outline = [box(0, 0, size_mm, size_mm)]
    nl = Netlist.from_board(b)
    return nl, infer_roles(nl)


def test_propagation_delay_and_critical_lengths():
    # FR-4 er 4.5: stripline sqrt(4.5)/c = 7.08 ps/mm; microstrip sqrt(0.475*4.5 + 0.67)/c = 5.59 ps/mm
    assert abs(E.t_pd_ps_mm(4.5, False) - 7.076) < 0.01
    assert abs(E.t_pd_ps_mm(4.5, True) - 5.592) < 0.01
    rev, term = E.critical_mm(1.0, 7.076)
    assert abs(rev - 23.55) < 0.05 and abs(term - 70.66) < 0.05


def test_driver_edges_come_from_families_and_are_marked_assumed():
    nl, r = _roles()
    e = E.driver_edge(nl, r, 'LED_DATA')
    assert e.family == 'fpga' and e.ref == 'U1' and e.assumed and e.source
    slow = E.driver_edge(nl, r, 'SLOW_OUT')
    assert slow.family == '74HC' and slow.t_r_ns > e.t_r_ns
    assert E.driver_edge(nl, r, 'MYSTERY') is None          # a part no family row covers has no t_r
    assert r.nets['MYSTERY'].attrs['edge']['t_r_ns'] is None


def test_a_fast_edge_makes_a_plain_net_high_speed_only_where_the_board_is_long_enough():
    _, small = _roles(10.0)            # 20 mm of w + h: no route can reach t_r/2 of a fast FPGA edge
    assert small.nets['LED_DATA'].role == 'signal'
    _, big = _roles(150.0)
    nr = big.nets['LED_DATA']
    assert nr.role == 'high_speed' and nr.subrole == 'fast_edge', nr
    assert nr.attrs['edge']['can_ring'] and any('t_r' in e.fact for e in nr.evidence)
    assert big.nets['SLOW_OUT'].role == 'signal'           # a 74HC edge needs a far longer route than 300 mm
    _, none = _roles()
    assert 'can_ring' not in none.nets['LED_DATA'].attrs['edge']   # no outline: lengths stated, no promotion


def test_interfaces_with_their_own_termination_rules_are_not_judged_here():
    mcu = IC('U1', 'STM32F405RGT6', 'Package_QFP:LQFP-64_10x10mm_P0.5mm',
             [('44', 'PA11', 'USB_DM', 'bidirectional'), ('45', 'PA12', 'USB_DP', 'bidirectional'),
              ('1', 'VDD', '+3V3', 'power_in'), ('2', 'VSS', 'GND', 'power_in')])
    usb = fp('J1', 'USB_B_Micro', 'Connector_USB:USB_Micro-B_Molex-105017-0001',
             [('2', 'USB_DM', 'D-', 'bidirectional'), ('3', 'USB_DP', 'D+', 'bidirectional'), ('5', 'GND', 'GND', 'power_in')])
    nl = Netlist.from_board(board([mcu, usb, C('C1', '100nF', '+3V3', 'GND')]))
    r = infer_roles(nl)
    assert 'interface' in r.nets['USB_DP'].attrs['edge']['judged_by']


def test_long_routes_raise_ringing_hazards_and_short_ones_do_not():
    b = board(_parts())
    b.outline = [box(0, 0, 200.0, 200.0)]
    for f in b.footprints:
        for p in f.pads:
            p.layers = ['F.Cu']
            p.x, p.y = {'U1': (10.0, 10.0), 'U2': (150.0, 10.0)}.get(f.ref, (5.0, 5.0))
    brief = build(b)
    hz = E.long_net_hazards(brief, b)
    codes = {(h['code'], h['objects'][0]) for h in hz}
    assert ('edge_ringing_risk', 'LED_DATA') in codes      # 140 mm unrouted estimate on stripline-free 2 layers
    h = next(h for h in hz if h['objects'][0] == 'LED_DATA')
    assert h['evidence']['length'].startswith('estimated') and 'U1' in h['objects']
    # routed short: a 10 mm track between the pads of a moved receiver
    for f in b.footprints:
        if f.ref == 'U2':
            for p in f.pads:
                p.x, p.y = 20.0, 10.0
    b.tracks = [Track(uuid='t1', net='LED_DATA', layer='F.Cu', width=0.2, start=(10.0, 10.0), end=(20.0, 10.0))]
    hz = E.long_net_hazards(brief, b)
    assert not any(h['objects'][0] == 'LED_DATA' for h in hz), hz


def test_board_hazards_finish_reports_edges_without_a_brief():
    from haslam.board_hazards import edge_hazards
    b = board(_parts())
    b.outline = [box(0, 0, 200.0, 200.0)]
    for f in b.footprints:
        for p in f.pads:
            p.layers = ['F.Cu']
            p.x, p.y = {'U1': (10.0, 10.0), 'U2': (150.0, 10.0)}.get(f.ref, (5.0, 5.0))
    assert any(h['code'] == 'edge_ringing_risk' for h in edge_hazards(b))


def test_fast_edge_weight_is_a_setting():
    from haslam.route.constraints import setting
    assert setting('fast_edge_weight') == 1.5
    assert setting('fast_edge_weight', opts={'fast_edge_weight': 1}) == 1.0


def test_mcu_pins_take_their_reset_default_edge_and_say_so():
    """The netlist cannot tell what slew firmware sets: an STM32F1 pin is at its slowest setting at reset (125 ns at 50 pF),
    an nRF52 pin standard drive (8 ns at 15 pF), an ESP32 or RP2040 pin an assumed 10 ns; the edge entry and the
    hazard fix say a pin set fast needs review."""
    parts = [IC('U1', 'STM32F103C8T6', 'Package_QFP:LQFP-48_7x7mm_P0.5mm', [('10', 'PA0', 'LONG_A', 'bidirectional'),
                                                                          ('1', 'VDD', '+3V3', 'power_in'), ('2', 'VSS', 'GND', 'power_in')]),
             IC('U2', 'nRF52840', 'Package_DFN_QFN:QFN-73', [('5', 'P0.05', 'LONG_B', 'bidirectional'),
                                                             ('1', 'VDD', '+3V3', 'power_in'), ('2', 'VSS', 'GND', 'power_in')]),
             fp('U3', 'ESP32-WROOM-32', 'RF_Module:ESP32-WROOM-32', [('8', 'LONG_C', 'IO32', 'bidirectional'),
                                                                    ('2', '+3V3', '3V3', 'power_in'), ('1', 'GND', 'GND', 'power_in')]),
             fp('J1', 'Conn', 'Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical',
                [('1', 'LONG_A', '', ''), ('2', 'LONG_B', '', ''), ('3', 'LONG_C', '', ''), ('4', 'GND', '', '')]),
             C('C1', '100nF', '+3V3', 'GND')]
    b = board(parts)
    b.outline = [box(0, 0, 300.0, 300.0)]
    nl = Netlist.from_board(b)
    r = infer_roles(nl)
    got = {n: r.nets[n].attrs['edge'] for n in ('LONG_A', 'LONG_B', 'LONG_C')}
    assert [got[n]['t_r_ns'] for n in ('LONG_A', 'LONG_B', 'LONG_C')] == [125.0, 8.0, 10.0], got
    assert all('reset-default' in got[n]['slew'] for n in got)
    assert all(r.nets[n].subrole != 'fast_edge' for n in got)     # slow defaults: no promotion even at 600 mm
    for f in b.footprints:
        for p in f.pads:
            p.layers = ['F.Cu']
            p.x, p.y = (290.0, 290.0) if f.ref == 'J1' else (5.0, 5.0)
    hz = [h for h in E.long_net_hazards(build(b), b) if h['objects'][0] == 'LONG_B']
    assert hz and 'reset-default' in hz[0]['fix'], hz


def test_interface_edge_gives_standard_lanes_an_edge_and_sidebands_none():
    from haslam.circuit.edges import interface_edge
    assert interface_edge('usb2', 'hs')['t_r_ns'] == 0.3 and not interface_edge('usb2', 'hs')['assumed']
    assert interface_edge('pcie', 'gbps')['assumed'] and interface_edge('pcie', 'gbps')['t_r_ns'] == 0.1
    assert interface_edge('pcie', 'ls') is None           # PERST, CLKREQ: their driver decides
    assert interface_edge('i2c', 'ls') is None and interface_edge(None) is None


def test_a_net_with_only_shunts_beside_its_driver_has_no_edge():
    """Untyped pins (KiCad 5, imported boards) all count as drivers: an MCU's AREF with only its cap to ground was judged
    at the chip's fastest edge (can485). A net needs a receiver: another IC or connector pin, or a series part on to
    another signal net. A cap or a pull resistor to ground or a rail is a shunt; a test point is no load."""
    mcu = IC('U1', 'ATmega328P-AU', 'Package_QFP:TQFP-32_7x7mm_P0.8mm',
             [('20', '', 'AREF', ''), ('9', '', 'UNUSED', ''), ('10', '', 'LED_R', ''), ('11', '', 'TO_HDR', ''),
              ('12', '', 'PROBE', ''), ('4', '', '+5V', ''), ('5', '', 'GND', '')])
    j = fp('J1', 'Conn', 'Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical',
           [('1', 'TO_HDR', '', ''), ('2', 'GND', '', '')])
    tp = fp('TP1', 'TestPoint', 'TestPoint:TestPoint_Pad_D1.0mm', [('1', 'PROBE', '', '')])
    parts = [mcu, j, tp, C('C1', '100nF', 'AREF', 'GND'), R('R1', '10k', 'UNUSED', '+5V'),
             R('R2', '330', 'LED_R', 'LED_A'), fp('D1', 'LED', 'LED_SMD:LED_0603_1608Metric',
                                                [('1', 'GND', '', 'passive'), ('2', 'LED_A', '', 'passive')]),
             C('C2', '100nF', '+5V', 'GND')]
    nl = Netlist.from_board(board(parts))
    r = infer_roles(nl)
    edge = {n: E.net_edge(nl, r, n) for n in ('AREF', 'UNUSED', 'PROBE', 'LED_R', 'TO_HDR')}
    for n in ('AREF', 'UNUSED', 'PROBE'):
        assert edge[n]['t_r_ns'] is None and 'no receiver' in edge[n]['judged_by'], (n, edge[n])
    for n in ('LED_R', 'TO_HDR'):
        assert edge[n]['t_r_ns'], (n, edge[n])


def _hdr(*nets):
    return fp('J1', 'Conn', f'Connector_PinHeader_2.54mm:PinHeader_1x0{len(nets) + 1}_P2.54mm_Vertical',
              [(str(i + 1), n, '', '') for i, n in enumerate(nets)] + [(str(len(nets) + 1), 'GND', '', '')])


def _mcu(value, *pins):
    return IC('U1', value, 'Package_QFP:LQFP-64_10x10mm_P0.5mm',
              [(str(10 + i), fn, net, 'bidirectional') for i, (fn, net) in enumerate(pins)]
              + [('1', 'VDD', '+3V3', 'power_in'), ('2', 'VSS', 'GND', 'power_in')])


def _infer(*parts):
    nl = Netlist.from_board(board([*parts, C('C1', '100nF', '+3V3', 'GND')]))
    return nl, infer_roles(nl)


def test_a_bus_on_an_mcu_takes_the_bus_edge_not_the_reset_edge():
    """An STM32F405 pin at reset speed (100 ns) is limited to 4-8 MHz: it cannot be what drives an SPI or SDIO bus, its
    clock included. A GPIO keeps the reset edge, and so does a card-detect switch."""
    nl, r = _infer(_mcu('STM32F405RGT6', ('PA5', 'SPI1_SCK'), ('PA7', 'SPI1_MOSI'), ('PC8', 'SDIO_D0'), ('PC1', 'SD_CD'),
                        ('PC0', 'RELAY')), _hdr('SPI1_SCK', 'SPI1_MOSI', 'SDIO_D0', 'SD_CD', 'RELAY'))
    e = {n: r.nets[n].attrs['edge'] for n in ('SPI1_SCK', 'SPI1_MOSI', 'SDIO_D0', 'SD_CD', 'RELAY')}
    assert [e[n]['t_r_ns'] for n in e] == [2.0, 2.0, 2.0, 100.0, 100.0], e
    assert e['SPI1_MOSI']['driver_t_r_ns'] == 100.0 and 'slew' not in e['SPI1_MOSI'] and 'slew' in e['RELAY']


def test_a_bus_driven_by_fixed_logic_keeps_the_logic_edge():
    hc = IC('U2', '74HC595', 'Package_SO:SOIC-16_3.9x9.9mm_P1.27mm',
            [('9', "QH'", 'SPI_MOSI', 'output'), ('16', 'VCC', '+3V3', 'power_in'), ('8', 'GND', 'GND', 'power_in')])
    _nl, r = _infer(hc, _hdr('SPI_MOSI'))
    assert r.nets['SPI_MOSI'].attrs['edge']['t_r_ns'] == 6.0


def test_a_bare_name_needs_a_part_of_the_interface():
    """TXD0 is a UART's line as often as an Ethernet MAC's, DIN an LED string's as often as an I2S codec's."""
    _nl, r = _infer(_mcu('STM32F405RGT6', ('PA9', 'TXD0'), ('PB1', 'DIN')), _hdr('TXD0', 'DIN'))
    assert [r.nets[n].attrs['edge']['t_r_ns'] for n in ('TXD0', 'DIN')] == [100.0, 100.0]
    phy = IC('U2', 'LAN8720A', 'Package_DFN_QFN:QFN-24', [('17', 'TXD0', 'TXD0', 'input'), ('9', 'VDDIO', '+3V3', 'power_in')])
    _nl, r = _infer(_mcu('STM32F405RGT6', ('PA9', 'TXD0')), phy)
    assert r.nets['TXD0'].attrs['edge']['t_r_ns'] == 1.0 and r.nets['TXD0'].attrs['speed'] == 'medium'      # RMII


def test_usb_speed_comes_from_the_parts_on_the_pair():
    from haslam.physics.return_path import net_edges
    usb = fp('J1', 'USB_B_Micro', 'Connector_USB:USB_Micro-B_Molex-105017-0001',
             [('2', 'USB_DM', 'D-', 'bidirectional'), ('3', 'USB_DP', 'D+', 'bidirectional'), ('5', 'GND', 'GND', 'power_in')])

    def speed(*parts):
        b = board([usb, *parts, C('C1', '100nF', '+3V3', 'GND')])
        n = build(b)['nets']['USB_DP']
        e = net_edges(dict(nets=dict(USB_DP=n)))[0]['USB_DP']
        return n['speed'], e['t_r_ns'], e['assumed']
    pins = [('PA11', 'USB_DM'), ('PA12', 'USB_DP')]
    assert speed(_mcu('STM32F405RGT6', *pins)) == ('fs', 4.0, False)
    # behind series resistors
    behind = [_mcu('RP2040', ('USB_DM', 'DM_R'), ('USB_DP', 'DP_R')), R('R1', '27', 'USB_DM', 'DM_R'), R('R2', '27', 'USB_DP', 'DP_R')]
    assert speed(*behind) == ('fs', 4.0, False)
    assert speed(IC('U3', 'USB3320C', 'Package_DFN_QFN:QFN-32', [('1', 'DM', 'USB_DM', 'bidirectional'), ('2', 'DP', 'USB_DP', 'bidirectional'),
                                                                 ('3', 'VBUS', 'VBUS', 'power_in')])) == ('hs', 0.3, False)
    assert speed(IC('U3', 'XYZ123', 'Package_DFN_QFN:QFN-32', [('1', 'DM', 'USB_DM', 'bidirectional'), ('2', 'DP', 'USB_DP', 'bidirectional')])
                 ) == ('hs', 0.3, True)
    j2 = fp('J2', 'Conn', 'Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical', [('1', 'USB_DM', '', ''), ('2', 'USB_DP', '', '')])
    assert speed(j2) == ('hs', 0.3, True)


def test_a_name_that_is_no_fast_net_gets_no_fast_edge():
    """A sideband (HDMI_HPD) and a net only its name makes a gigabit lane have their driver's edge, not the lane's."""
    from haslam.physics.return_path import net_edges
    parts = [_mcu('RP2040', ('GPIO1', 'HDMI_HPD'), ('GPIO2', 'ROM_BA0')), _hdr('HDMI_HPD', 'ROM_BA0')]
    e = net_edges(build(board([*parts, C('C1', '100nF', '+3V3', 'GND')])))[0]
    assert e['HDMI_HPD']['t_r_ns'] == 10.0 and e['ROM_BA0']['t_r_ns'] == 10.0, e


def test_slower_members_of_a_fast_family():
    from haslam.circuit.roles import name_iface
    assert name_iface('HDMI_AUDIO.SDOUT') == ('i2s', 'medium') and name_iface('HDMI_D0_P') == ('hdmi', 'gbps')
    assert name_iface('SD_CD') == ('emmc_sd', 'ls') and name_iface('SD_DAT3/CD') == ('emmc_sd', 'medium')
    ram = IC('U2', 'MT48LC16M16A2', 'Package_SO:TSOP-II-54', [('20', 'BA0', 'SDRAM_BA0', 'input'), ('1', 'VDD', '+3V3', 'power_in')])
    _nl, r = _infer(_mcu('STM32H743', ('PG4', 'SDRAM_BA0')), ram)
    a = r.nets['SDRAM_BA0'].attrs
    assert a['interface'] == 'ddr' and a['speed'] == 'medium' and E.interface_edge('ddr', 'medium')['t_r_ns'] == 1.0
