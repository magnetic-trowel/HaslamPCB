# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Is this net fast? Edge rate against route delay (docs/topics/llm/net-role-classification.md).

A net is electrically long when its route delay exceeds a fraction of its driver's rise time:
over t_r/6 it wants signal-integrity review, over t_r/2 it rings unless the edge is slowed or
the line terminated (Johnson; ADI MT-097; the threshold is CONTESTED, see
docs/topics/rules/si-fundamentals.md). Names do not decide it: an HDMI_HPD line is slow, a
74LVC output crossing a board is fast.

    driver_edge(nl, roles, net) -> Edge | None   the fastest driver on the net and its t_r
    t_pd_ps_mm(er, outer)                         propagation delay per mm
    critical_mm(t_r_ns, t_pd)                     (review, terminate) lengths: t_r/6 and t_r/2
    long_net_hazards(brief, board)                haslam.hazards entries for routed or placed nets

Rise times come from the driver's family, never from an LLM guess; every value names its
source and is marked `assumed` (a family default, not this part's datasheet or IBIS model).
A logic, FPGA or oscillator row is the family's fastest plausible edge; an MCU row is the pin at
its reset-default slew and drive, because the netlist cannot say what firmware sets. On a net of a
known interface that says too little: an SPI, SDIO or RMII pin left at a 100 ns edge could not run
the bus, so firmware has set it faster, and the net takes the faster of the driver's reset edge and
the interface's (`net_edge`, INTERFACE_TR). Nets of interfaces whose standards
define the termination and edge (USB, PCIe, HDMI, LVDS, MIPI, Ethernet MDI, DDR, CAN, RS-485)
are judged by their interface rules, not here. Parts without a family row have no t_r:
their nets are not judged, and the brief says so ('edge': {'t_r_ns': None, ...}).
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

C_MM_NS = 299.792458          # speed of light, mm/ns
ER_DEFAULT = 4.5              # FR-4 when the board states no stackup (haslam.board.kicad_file's default)
REVIEW, TERMINATE = 6.0, 2.0  # route delay > t_r/6: review; > t_r/2: terminate or slow the edge

# interfaces whose standards fix edge and termination: their rule packs judge them (net-role-classification.md:
# "protocol data-rate and impedance tables stay deterministic in the interface rule packs")
JUDGED_BY_INTERFACE = ('usb2', 'usb3', 'pcie', 'sata', 'hdmi', 'displayport', 'mipi', 'lvds', 'serdes', 'ethernet_mdi',
                       'ddr', 'can', 'rs485')
DRIVER_TYPES = ('output', 'bidirectional', 'tri_state', 'open_collector', 'open_emitter')
NOT_DRIVER_FN = re.compile(r'^(P?GND\w*|VSS\w*|VDD\w*|VCC\w*|AVDD\w*|DVDD\w*|IOVDD\w*|VBAT\w*|VIN\w*|3V3|5V|NC|DNC|EP|PAD)$')

# (family, part-text regex, t_r ns (10-90 %, fastest plausible setting), source). First match wins; the regexes
# run on Part.text() (value, lib id, part-number fields). [S]: read from a snippet or secondary source.
_TI_HC = 'TI SN74HC04 (SCLS078H) 6.7: t_t typ 6 ns at 6 V, 8 ns at 4.5 V, CL 50 pF'
_TI_HCT = 'TI SN74HCT04 (SCLS042F): t_t typ 8 ns at 5.5 V, CL 50 pF'
_PCB_TABLE = 'Complete PCB Design (Elsevier), appendix "Rise and fall times for various logic families" [S]'
_E2E = 'TI E2E logic forum (879178 and an LVC thread): LVC about 1.5-2 ns at 3.3 V into 30 pF; AHC about 0.7 ns/V [S]'
_SIT = 'SiTime SiT8008B: t_r typ 1 ns (20-80 %) at 15 pF, 3.3 V; x1.33 to 10-90 % for a linear edge'
# MCU pins at their reset default: the netlist cannot say what firmware sets, so an MCU's edge is its power-on drive
# and slew. A pin firmware switches to a fast slew or a higher drive is faster than this: the hazards say so, and a net
# of a known bus takes the bus's edge (net_edge). ST gives only maxima, per speed setting and load; the row is the
# maximum at the lightest load its table lists.
_ST = 'ST datasheet "I/O AC characteristics", slowest speed setting (the reset value on almost all pins), t_r/t_f max: '
_STM32_F4 = _ST + 'STM32F405 (DS8626 Rev 12, table 50) 100 ns at 50 pF; F2 and F7 assumed alike'
_STM32_F1 = _ST + 'STM32F103 125 ns at 50 pF; F0 and F3 assumed alike'
_STM32_G0 = _ST + 'STM32G071 100 ns at 50 pF, 75 ns in the lighter condition'
_STM32_G4 = _ST + 'STM32G431 and L476 25 ns at 50 pF, 17 ns at 10 pF'
_STM32_H7 = _ST + 'STM32H743 16.6 ns at 50 pF, 10 ns at 10 pF'
_STM32 = 'assumed: this STM32 series is not in the table; the fastest reset edge of those that are (STM32H743, 10 ns) is taken'
_GD32 = ('assumed like the STM32 it replaces at reset (100 ns, STM32F405): GD32 and APM32 keep the STM32 GPIO speed '
         'register and its low-speed reset')
_NRF = ('Nordic nRF52 product specification, GPIO: PIN_CNF.DRIVE resets to S0S1 (standard drive), t_RF 8 ns at 15 pF, '
        '12 ns at 25 pF, 21-25 ns at 50 pF (simulated) [S]')
_SAM = ('Microchip SAM D/L/C "I/O Pin Characteristics": DRVSTR resets to 0, t_RISE 13-15 ns at 20 pF, 3.3 V '
        '(6-7 ns with DRVSTR=1) [S]')
_RP2 = ('assumed slow (10 ns): RP2040/RP2350 pads reset to slow slew and 4 mA (datasheet PADS_BANK0 SLEWFAST=0, '
        'DRIVE=4mA) but no rise time is published')
_ESP = ('assumed slow (10 ns): Espressif datasheets give the default drive (FUN_DRV=2, about 20 mA) but no rise time and '
        'no slew control')
_PIC = ('assumed slow (10 ns): PIC16/18 SLRCONx resets to 1 (slew-rate limited) on parts that have it; no rise time is '
        'given for the default')
_AVR = ('Microchip ATmega328P datasheet Table 28-6: SPI master rise/fall 3.6 ns typ; AVR ports have no slew or drive '
        'setting, so reset and running edges are the same')
_MCU = 'assumed slow (10 ns): no reset-default edge is documented for this MCU family'
_FPGA = ('assumed: FPGA datasheets give no LVCMOS edge ("see the IBIS models"); taken as fast as a CMOS oscillator '
         'output at light load (SiT8008B 0.46 ns 20-80 % at 5 pF)')
# (family, part-text regex, t_r ns 10-90 %, source): logic first (a '74LVC' must not read as '74HC')
FAMILY_TR = [
    ('74LVC', re.compile(r'(?<![A-Z0-9])(SN)?74(A?LVCH?|ALVCH?|AVC|LVT|AUC)\d|\bNC7S[ZV]\d', re.I), 1.5, _E2E),
    ('74AC', re.compile(r'(?<![A-Z0-9])(SN|MC|CD|M)?74(ACT?|VHCT?|FCT?)\d|(?<![A-Z0-9])(SN|MC)?74F\d', re.I), 1.5, _PCB_TABLE),
    ('74AHC', re.compile(r'(?<![A-Z0-9])(SN)?74AHCT?\d', re.I), 2.3, _E2E),
    ('74HCT', re.compile(r'(?<![A-Z0-9])(SN|MC|CD|M|NL|TC)?74HCT\d', re.I), 8.0, _TI_HCT),
    ('74HC', re.compile(r'(?<![A-Z0-9])(SN|MC|CD|M|NL|TC)?74HC\d', re.I), 6.0, _TI_HC),
    ('74LS', re.compile(r'(?<![A-Z0-9])(SN|DM)?74A?LS\d', re.I), 10.0, _PCB_TABLE),
]
# MCU families at reset: (family, part-text regex, t_r ns, source), for MCUs and MCU modules; the first match wins
MCU_TR = [
    ('STM32', re.compile(r'\bSTM32F[247]', re.I), 100.0, _STM32_F4),
    ('STM32', re.compile(r'\bSTM32F[013]', re.I), 125.0, _STM32_F1),
    ('STM32', re.compile(r'\bSTM32G0', re.I), 75.0, _STM32_G0),
    ('STM32', re.compile(r'\bSTM32(G4|L4)', re.I), 17.0, _STM32_G4),
    ('STM32', re.compile(r'\bSTM32H7', re.I), 10.0, _STM32_H7),
    ('STM32', re.compile(r'\bSTM32', re.I), 10.0, _STM32),
    ('GD32', re.compile(r'\bGD32|\bAPM32', re.I), 100.0, _GD32),
    ('nRF5', re.compile(r'\bnRF5\d', re.I), 8.0, _NRF),
    ('SAM', re.compile(r'\bATSAM|\bSAM[DLCE]\d', re.I), 13.0, _SAM),
    ('AVR', re.compile(r'\bAT(MEGA|TINY|XMEGA)|\bAT90', re.I), 3.6, _AVR),
    ('RP2', re.compile(r'RP2040|RP2350|\bPico\b', re.I), 10.0, _RP2),
    ('ESP', re.compile(r'ESP32|ESP8266|ESP-\d|WROOM|WROVER', re.I), 10.0, _ESP),
    ('PIC', re.compile(r'\b(dsPIC|PIC1\d|PIC2\d|PIC_\d)', re.I), 10.0, _PIC),
]
MCU_DEFAULT_TR = 10.0
MCU_FAMILIES = {f for f, _, _, _ in MCU_TR} | {'mcu'}
# families whose edge firmware can make faster than the row above (AVR ports have no slew or drive setting)
SETTABLE = MCU_FAMILIES - {'AVR'}
MCU_SLEW_NOTE = ("an MCU pin at its reset-default slew and drive: if firmware sets this pin to a fast slew or a higher "
                 "drive, its edge is faster than assumed and the net needs signal-integrity review")
MCU_MODULE = re.compile(r'ESP32|ESP8266|ESP-\d|WROOM|WROVER|RP2040|RP2350|\bPico\b|XIAO|nRF5\d|Arduino|STM32|ATmega', re.I)
SUBTYPE_TR = {'mcu': (MCU_DEFAULT_TR, _MCU), 'fpga': (0.5, _FPGA), 'oscillator': (1.3, _SIT)}


# Interfaces whose standards fix the edge: (interface, speed or None for any) -> (t_r ns 10-90 %, source, assumed).
# net_edge leaves these nets to interface rules (t_r None); interface_edge gives the edge a physics check needs to
# turn an inductance into a voltage (haslam.physics.return_path). As in the family tables, the value is the fastest
# plausible edge, so a check errs towards a finding; `assumed` marks a value that is not the standard's own number.
_USB2 = ('USB-IF USB 2.0 Electrical Compliance Test Specification v1.08, EL_6: high-speed driver rise and fall > 300 ps '
         '(10-90 %; compliance update 87, before it 500 ps)')
_USB2_FS = 'USB 2.0 spec 7.1.2: full-speed rise and fall 4-20 ns'
_GBPS = ('assumed: a multi-gigabit lane (USB 3, PCIe, SATA, HDMI/DP, MIPI, SerDes, DDR) has edges near a third of its unit '
         'interval; 100 ps is a 3 Gb/s lane, faster than the slowest of these and slower than the fastest')
_LVDS = 'assumed: TIA/EIA-644 drivers switch in 0.26-1.5 ns (common datasheet range); 0.3 ns taken'
_MDI = 'assumed: 100BASE-TX (ANSI X3.263 TP-PMD) rise 3-5 ns; a gigabit PHY is faster, 1 ns taken'
_RGMII = 'assumed: RGMII v2.0 rise/fall 0.75 ns max at 20-80 % (about 1.1 ns 10-90 %); 0.75 ns taken'
_SLOWBUS = 'assumed: slope-controlled transceivers (CAN ISO 11898-2, RS-485) switch in tens of ns; 10 ns taken'
_MEDIUM = 'assumed: SPI/QSPI/SDIO/I2S/ULPI at tens of MHz from MCU or memory pads; 2 ns taken'
_RMII = 'assumed: RMII and MII are 25-50 MHz CMOS buses without RGMII\'s double data rate; 1 ns taken'
_SDR = 'assumed: single-data-rate SDRAM and HyperBus (100-200 MHz LVTTL/LVCMOS) switch in about 1 ns'
INTERFACE_TR = {
    ('usb2', 'hs'): (0.3, _USB2, False), ('usb2', 'fs'): (4.0, _USB2_FS, False), ('usb2', None): (0.3, _USB2, True),
    ('usb2', 'medium'): (2.0, _MEDIUM, True), ('ddr', 'medium'): (1.0, _SDR, True), ('rgmii', 'medium'): (1.0, _RMII, True),
    ('usb3', None): (0.1, _GBPS, True), ('pcie', None): (0.1, _GBPS, True), ('sata', None): (0.1, _GBPS, True),
    ('hdmi', None): (0.1, _GBPS, True), ('displayport', None): (0.1, _GBPS, True), ('mipi', None): (0.1, _GBPS, True),
    ('serdes', None): (0.1, _GBPS, True), ('ddr', None): (0.1, _GBPS, True), ('lvds', None): (0.3, _LVDS, True),
    ('ethernet_mdi', None): (1.0, _MDI, True), ('rgmii', None): (0.75, _RGMII, True),
    ('can', None): (10.0, _SLOWBUS, True), ('rs485', None): (10.0, _SLOWBUS, True),
    ('emmc_sd', None): (2.0, _MEDIUM, True), ('qspi', None): (2.0, _MEDIUM, True), ('spi', None): (2.0, _MEDIUM, True),
    ('i2s', None): (2.0, _MEDIUM, True),
}


def is_sideband(interface, speed) -> bool:
    """Whether a net named for `interface` is not its fast lane: a sideband (HPD, PERST, CC; speed 'ls' on an interface
    that is not itself slow), or a net whose name alone claims the interface (speed 'unconfirmed', haslam.circuit.roles).
    Its driver decides its edge."""
    return speed == 'unconfirmed' or (speed == 'ls' and interface not in ('can', 'rs485'))


def interface_edge(interface, speed=None, speed_source=None) -> dict | None:
    """{'t_r_ns', 'source', 'assumed', 'interface'} of a standard interface's edge (INTERFACE_TR), or None (is_sideband:
    the net's driver decides, net_edge). `speed_source`: the brief's nets.<net>.speed_source, how the speed was found
    ({'why', 'assumed'}); a speed that was assumed makes the edge assumed."""
    if not interface or is_sideband(interface, speed):
        return None
    row = INTERFACE_TR.get((interface, speed)) or INTERFACE_TR.get((interface, None))
    if row is None:
        return None
    src = speed_source or {}
    return {'t_r_ns': row[0], 'source': row[1] + (f" ({src['why']})" if src.get('why') else ''),
            'assumed': bool(row[2] or src.get('assumed')), 'interface': interface}


@dataclass
class Edge:
    t_r_ns: float
    family: str
    source: str
    driver: str            # 'U3.12 (PA5)'
    ref: str               # driver part key
    pin: str               # driver pad number
    refdes: str = ''       # driver reference as on the board
    assumed: bool = True

    def to_json(self) -> dict:
        d = {'t_r_ns': self.t_r_ns, 'family': self.family, 'source': self.source, 'driver': self.driver,
             'driver_ref': self.refdes, 'driver_pin': self.pin, 'assumed': self.assumed}
        if self.family in MCU_FAMILIES:
            d['slew'] = MCU_SLEW_NOTE
        return d


def t_pd_ps_mm(er: float, outer: bool) -> float:
    """Propagation delay (ps/mm): stripline sqrt(er)/c; microstrip sqrt(0.475 er + 0.67)/c, the IPC-2141 /
    Motorola MECL handbook fit for FR-4 class microstrip."""
    e = (0.475 * er + 0.67) if outer else er
    return 1000.0 * math.sqrt(e) / C_MM_NS


def critical_mm(t_r_ns: float, t_pd: float) -> tuple[float, float]:
    """(review, terminate) route lengths in mm: delays of t_r/6 and t_r/2."""
    return (1000.0 * t_r_ns / REVIEW / t_pd, 1000.0 * t_r_ns / TERMINATE / t_pd)


def part_edge(part, pr) -> tuple[float, str, str] | None:
    """(t_r ns, family, source) for a part that can drive a net, from its family, or None."""
    if pr.kind not in ('ic', 'module', 'oscillator'):
        return None
    text = part.text()
    for fam, rx_, tr, src in FAMILY_TR:
        if rx_.search(text):
            return tr, fam, src
    key = 'oscillator' if pr.kind == 'oscillator' else pr.subtype
    if pr.kind == 'module' and MCU_MODULE.search(text):
        key = 'mcu'
    if key == 'mcu' or any(f in ('STM32', 'GD32') and rx_.search(text) for f, rx_, _, _ in MCU_TR):
        for fam, rx_, tr, src in MCU_TR:
            if rx_.search(text):
                return tr, fam, src
        return MCU_DEFAULT_TR, 'mcu', _MCU
    if key in SUBTYPE_TR:
        tr, src = SUBTYPE_TR[key]
        return tr, key, src
    return None


def _drives(pin, pr) -> bool:
    if pin.nc or NOT_DRIVER_FN.match(pin.fn or ''):
        return False
    if pin.ptype in DRIVER_TYPES:
        return True
    # untyped pins (KiCad 5 and imported boards): an oscillator's output, or any IC or module signal pin
    return pin.ptype in ('', 'unspecified')


def driver_edge(nl, roles, net: str) -> Edge | None:
    """The fastest-edged driver on `net`, or None when no pin on it belongs to a family with a known t_r."""
    nv = nl.nets.get(net)
    if nv is None:
        return None
    best = None
    for p in nv.pins:
        pr = roles.parts.get(p.ref)
        if pr is None or not _drives(p, pr):
            continue
        e = part_edge(nl.parts[p.ref], pr)
        if e and (best is None or e[0] < best.t_r_ns):
            best = Edge(e[0], e[1], e[2], p.label.replace(p.ref, nl.parts[p.ref].refdes, 1), p.ref, p.number,
                        refdes=nl.parts[p.ref].refdes)
    return best


SHUNT_KINDS = ('capacitor', 'resistor', 'inductor', 'ferrite', 'diode')   # two-terminal parts a net can end in
REFERENCE_ROLES = ('ground', 'rail')


def _may_be_faster(nl, roles, net: str) -> bool:
    """Whether a driver on `net` can be faster than its family row: an MCU pin firmware can set, or an IC without a
    row. A net driven only by fixed parts (74HC logic, an AVR) is as fast as they are, on any bus."""
    for p in nl.nets[net].pins:
        pr = roles.parts.get(p.ref)
        if pr is None or pr.kind not in ('ic', 'module', 'oscillator') or not _drives(p, pr):
            continue
        e = part_edge(nl.parts[p.ref], pr)
        if e is None or e[1] in SETTABLE:
            return True
    return False


def receivers(nl, roles, net: str, driver_ref: str) -> list:
    """The pins on `net` that take the driver's edge somewhere: another IC, module or connector pin, or a two-terminal
    part leading on to another signal net (a series resistor, an LED). Left out: the driver's own other pins, a part
    on this net alone (a test point), and a two-terminal part whose other side is a ground or rail (a bypass cap, a
    pull resistor: a shunt, not a load the edge travels to). An MCU pin with only shunts beside it (AREF and its cap,
    an unused pin and its pull-up) has no receiver, so no edge on it matters; with untyped pins (KiCad 5, imported
    boards) every IC pin counts as a driver, and before this such nets were judged at the chip's fastest edge."""
    nv = nl.nets.get(net)
    out = []
    for p in (nv.pins if nv is not None else ()):
        if p.ref == driver_ref or p.nc:
            continue
        part = nl.parts.get(p.ref)
        pr = roles.parts.get(p.ref)
        others = set(part.nets) - {net} if part is not None else set()
        if part is not None and not others:
            continue                                    # a test point or a part on this net alone
        if pr is not None and pr.kind in SHUNT_KINDS and len(others) == 1:
            o = roles.nets.get(next(iter(others)))
            if o is not None and o.role in REFERENCE_ROLES:
                continue
        out.append(p)
    return out


def board_t_pd(nl) -> tuple[float, str, bool]:
    """(t_pd ps/mm, basis, assumed) for routes on this board: the slowest layer kind it has (stripline on a
    board with inner layers, microstrip on a two-layer one), at the stackup's highest stated er."""
    st = getattr(nl, 'stackup', None)
    ers = [e for e in (getattr(st, 'er', None) or []) if e]
    er = max(ers) if ers else ER_DEFAULT
    outer = st is None or len(getattr(st, 'copper', None) or []) <= 2
    assumed = st is None or getattr(st, 'source', 'default') != 'file' or not ers
    kind = 'microstrip (two copper layers)' if outer else 'stripline (inner layers)'
    return t_pd_ps_mm(er, outer), f"{kind}, er {er:g}{' (assumed FR-4)' if assumed else ' (board stackup)'}", assumed


def net_edge(nl, roles, net: str, t_pd=None) -> dict:
    """The brief's 'edge' entry of a net: its t_r (or None): its driver's, or its interface's where that is faster and
    a driver on the net can be set to it (_may_be_faster; 'driver_t_r_ns' then keeps the driver's own). With it the review and terminate lengths on this
    board, and whether an unterminated route on it can reach the terminate length (`can_ring`)."""
    nr = roles.nets.get(net)
    iface = (nr.attrs.get('interface') if nr is not None else None) or None
    speed = nr.attrs.get('speed') if nr is not None else None
    if iface in JUDGED_BY_INTERFACE and not is_sideband(iface, speed):
        return {'t_r_ns': None, 'judged_by': f"interface rules ({iface})"}
    e = driver_edge(nl, roles, net)
    if e is None:
        return {'t_r_ns': None, 'judged_by': 'no driver with a known edge family'}
    if not receivers(nl, roles, net, e.ref):
        return {'t_r_ns': None, 'judged_by': f"no receiver: {e.driver} has only shunts to ground or a rail beside it"}
    t_pd, basis, assumed = t_pd or board_t_pd(nl)
    d = e.to_json()
    ie = interface_edge(iface, speed, nr.attrs.get('speed_source')) if nr is not None else None
    if ie and ie['t_r_ns'] < e.t_r_ns and _may_be_faster(nl, roles, net):
        d.update(ie, driver_t_r_ns=e.t_r_ns)
        d.pop('slew', None)                 # the pin is no longer taken at its reset default
    rev, term = critical_mm(d['t_r_ns'], t_pd)
    d.update(t_pd_ps_mm=round(t_pd, 2), t_pd_basis=basis, review_mm=round(rev, 1), terminate_mm=round(term, 1))
    if nl.extent_mm:
        span = nl.extent_mm[0] + nl.extent_mm[1]
        d['board_span_mm'] = round(span, 1)
        d['can_ring'] = term < span
    return d


# ------------------------------------------------------------------------------- lengths on a placed or routed board
def _route_graph(board, net):
    """Adjacency {node: [(node, mm, layer)]} of `net`'s tracks and vias; nodes are (x, y, layer) rounded to 1 um."""
    adj = {}

    def key(x, y, ly):
        return (round(x, 3), round(y, 3), ly)

    def link(a, b, mm, ly):
        adj.setdefault(a, []).append((b, mm, ly))
        adj.setdefault(b, []).append((a, mm, ly))
    for t in getattr(board, 'tracks', None) or []:
        if t.net != net:
            continue
        pts = [t.start] + ([t.mid] if getattr(t, 'mid', None) else []) + [t.end]
        mm = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        link(key(*t.start, t.layer), key(*t.end, t.layer), mm, t.layer)
    for v in getattr(board, 'vias', None) or []:
        if v.net != net:
            continue
        lys = list(v.layers or [])
        for i in range(len(lys) - 1):
            link(key(v.x, v.y, lys[i]), key(v.x, v.y, lys[i + 1]), 0.0, None)
    return adj


def _pad_nodes(adj, pad):
    """Graph nodes inside a pad's copper (a circle of its half-diagonal, on its layers)."""
    r = 0.5 * math.hypot(*pad.size) + 1e-3
    lys = set(pad.layers or [])
    return [n for n in adj if (n[2] in lys or '*.Cu' in lys) and math.hypot(n[0] - pad.x, n[1] - pad.y) <= r]


def net_paths(board, net, driver_ref, driver_pin, t_pd_of):
    """[(load 'R5.1', mm, ps, routed)] from the driver pad to every other pad of `net`: along the routed copper
    (Dijkstra on delay) where it reaches the pad, else the Manhattan distance between the pads (an estimate:
    an unrouted or placed-only net)."""
    import heapq
    pads = [(f.ref, p) for f in board.footprints for p in f.pads if p.net == net and getattr(f, 'on_board', True)]
    src = next((p for r, p in pads if r == driver_ref and str(p.number) == str(driver_pin)), None)
    if src is None:
        return []
    adj = _route_graph(board, net)
    dist = {}
    if adj:
        h = [(0.0, 0.0, n) for n in _pad_nodes(adj, src)]
        for d, mm, n in h:
            dist[n] = (d, mm)
        heapq.heapify(h)
        while h:
            d, mm, n = heapq.heappop(h)
            if dist.get(n, (math.inf,))[0] < d:
                continue
            for m, L, ly in adj.get(n, ()):
                nd = d + L * t_pd_of(ly or n[2])
                if nd < dist.get(m, (math.inf,))[0]:
                    dist[m] = (nd, mm + L)
                    heapq.heappush(h, (nd, mm + L, m))
    out = []
    for r, p in pads:
        if p is src or (r == driver_ref and str(p.number) == str(driver_pin)):
            continue
        hit = [dist[n] for n in _pad_nodes(adj, p) if n in dist] if adj else []
        if hit:
            d, mm = min(hit)
            out.append((f"{r}.{p.number}", mm, d, True))
        else:
            mm = abs(p.x - src.x) + abs(p.y - src.y)
            out.append((f"{r}.{p.number}", mm, mm * t_pd_of(None), False))
    return out


def layer_t_pd(board):
    """t_pd_of(layer) in ps/mm for `board`: microstrip on the outer copper, stripline inside; the slowest kind
    (stripline when the board has inner layers) for an unrouted estimate (layer None)."""
    st = getattr(board, 'stackup', None)
    ers = [e for e in (getattr(st, 'er', None) or []) if e]
    er = max(ers) if ers else ER_DEFAULT
    cu = list(getattr(st, 'copper', None) or ['F.Cu', 'B.Cu'])
    outer = {cu[0], cu[-1]}
    ms, sl = t_pd_ps_mm(er, True), t_pd_ps_mm(er, False)
    worst = sl if len(cu) > 2 else ms
    return lambda ly: worst if ly is None else (ms if ly in outer else sl)


def long_net_hazards(brief, board, max_nets=400):
    """haslam.hazards entries for nets whose driver-to-load delay on `board` exceeds t_r/2 (warn: it rings unless
    terminated or slowed) or t_r/6 (info: review). Routed copper where it exists, else Manhattan estimates."""
    from haslam import hazards as H
    out = []
    if not brief or board is None:
        return out
    t_pd_of = layer_t_pd(board)
    todo = [(n, d['edge']) for n, d in (brief.get('nets') or {}).items()
            if isinstance(d, dict) and (d.get('edge') or {}).get('t_r_ns')]
    for net, e in sorted(todo)[:max_nets]:
        paths = net_paths(board, net, e.get('driver_ref'), e.get('driver_pin'), t_pd_of)
        if not paths:
            continue
        load, mm, ps, routed = max(paths, key=lambda x: x[2])
        t_r_ps = 1000.0 * e['t_r_ns']
        if ps <= t_r_ps / REVIEW:
            continue
        ring = ps > t_r_ps / TERMINATE
        how = 'routed' if routed else 'estimated (Manhattan, not yet routed)'
        src = f"{e.get('interface') or e['family']}, {'assumed family default' if e.get('assumed') else 'part data'}: {e['source']}"
        ev = dict(length_mm=round(mm, 1), delay_ps=round(ps), t_r_ns=e['t_r_ns'], ratio=round(ps / t_r_ps, 2),
                  review_ps=round(t_r_ps / REVIEW), terminate_ps=round(t_r_ps / TERMINATE), length=how, t_r_source=src,
                  driver=e.get('driver'), load=load)
        objs = [net, e.get('driver_ref'), load.split('.')[0]]
        if ring:
            out.append(H.make('edge_ringing_risk', 'warn', 'electrical',
                              f"Net {net}: {mm:.0f} mm from driver {e.get('driver')} to {load} ({how}) is {ps:.0f} ps, over half "
                              f"the driver's {e['t_r_ns']:g} ns edge: unterminated, it will ring and may double-clock edge-"
                              f"sensitive inputs.", objects=objs, evidence=ev,
                              fix=f"Shorten it below {t_r_ps / TERMINATE / (ps / mm):.0f} mm, add a series resistor "
                                  f"(about 22-33 ohm) at {e.get('driver_ref')} pin {e.get('driver_pin')}, or lower the "
                                  f"driver's slew rate; a slower edge from the part's datasheet or IBIS [Ramp] lowers the risk."
                                  + (f" The driver is {e['slew']}." if e.get('slew') else '')))
        else:
            out.append(H.make('edge_si_review', 'info', 'electrical',
                              f"Net {net}: {mm:.0f} mm from {e.get('driver')} to {load} ({how}) is {ps:.0f} ps, over a sixth of "
                              f"the driver's {e['t_r_ns']:g} ns edge: electrically long; review for ringing.",
                              objects=objs, evidence=ev,
                              fix=f"Keep it under {t_r_ps / REVIEW / (ps / mm):.0f} mm, or plan a series resistor at the driver."
                                  + (f" The driver is {e['slew']}." if e.get('slew') else '')))
    return out
