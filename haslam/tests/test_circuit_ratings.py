# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.circuit.ratings: a part's text rates several things; only its load path's figure counts, and an ambiguous one is
the highest and not sure. The texts of CORPUS stand on real boards (value, then the other fields)."""
from types import SimpleNamespace

import pytest

from haslam.circuit import ratings

# (kind, value, other text, current, sure, voltage)
CORPUS = [
    ('relay', 'G5LE-1', 'Omron G5LE relay, Miniature Single Pole, SPDT, 10A G5LE-1-36 DC5', 10, True, None),
    ('relay', 'HF115F 005-1HS3B', 'Relay_THT:Relay_SPST_Schrack-RP-II-1-16A-FormA_RM5mm Relay SPST Schrack-RP-II/1 RM5mm 16A 250V AC Form A', 16, True, 250),
    ('relay', 'G2RL-2', 'General Purpose Low Profile Relay DPDT Through Hole, Omron G2RL series, 8A 250VAC', 8, True, 250),
    ('relay', 'G6A', 'Industry-Standard 2-pole relay, designed to switch 2A Signal Loads, Single-side Stable', 2, True, None),
    ('relay', 'NEC EG2-3', 'General purpose signal relay, DPDT (2 Form C), double coil latching, through hole, 60W/125VA, 220VDC/250VAC, 2A, 3V DC coil',
     2, False, 250),
    ('relay', 'IM03DGR', 'Signal relay, High current version, 5A (max 62.5VA) 2 x 5A max IM03DGR-1', 5, True, None),
    ('relay', 'SRD-05VDC-SL-C', '', None, None, None),
    ('relay', 'SRD-24VDC-SL-C', 'Omron Relay SPDT, ', None, None, None),
    ('relay', 'UD2-4.5NUN-L', 'DPDT (2 Form C) Relay, 4.5V Coil Voltage, Surface Mount', None, None, None),
    ('relay', 'PUMP', 'Meder Electronics 5V reed relay', None, None, None),
    ('relay', 'KT05-1A-40L-THT', 'Standex Meder DIP reed relay, SPST, Closing Contact', None, None, None),         # one form A contact
    ('relay', 'G5RL-1A-E-TV8 DC24', 'MeineBib:Relay_SPST_Omron_G2RL-1A-E_GroundMod', None, None, None),
    ('relay', 'GOLD 240V 3A SSR', 'Zero Cross Opto-Triac, Vdrm 600V, Ift 8mA, IT 8A GOLD solid state relay 3A', 8, False, None),
    ('relay', 'HR_913550A', '', None, None, None),
    ('fuse', 'F Hold@1A Trip@1.8A', '', 1, True, None),
    ('fuse', 'nSMD100-16V', 'F1206 1A hold, 1.8A trip PTC resettable fuse', 1, True, None),
    ('fuse', 'Polyfuse', '50 mA rated, 150 mA trip, SMD 1206', 0.05, True, None),
    ('fuse', 'Polyfuse 1.5A/16v', 'PTC Resettable Fuse, Ihold = 10.0A, Itrip=17.0A, ', 1.5, True, 16),       # its value before its footprint's
    ('fuse', '10A', 'Fuseholder horizontal open, 5x20mm, 500V, 16A, Schurter 0031.8201, ', 10, True, 500),
    ('fuse', '2A125V fast fuse', 'LatestLittelfuse12/01/25primary2–5Agroup has10kA@75VDC/50A@125VDC/300A@32VDC interrupt;', 2, True, 125),
    ('fuse', '6V/0.75A/1.5A', 'Resettable fuse 750mA', 1.5, False, 6),                                          # hold and trip, unnamed
    ('fuse', '90V-2kA', 'Gas Discharge Tube with 2 Pins', None, None, 90),
    ('fuse', 'MF-NSMF050-2', '13.2V 500mA 100A 1A 1206 Resettable Fuses ROHS', 100, False, 13.2),               # hold, breaking, trip
    ('connector', 'Conn_01x04_Male', 'Molex Mini-Fit Jr. Power Connectors, old mpn/engineering number: 5566-04A', None, None, None),
    ('connector', 'CAN', '1x2P 8A 130V 2.54mm Screw Terminal Through Hole KF128-2.54-2P', 8, True, 130),
    ('connector', 'POWER', 'Generic Phoenix Contact connector footprint for: MSTBA_2,5/2-G; pin pitch: 5.00mm; Angled || order number: 1757475 12A || '
     'order number: 1923869 16A (HC)', 16, False, None),
    ('switch', 'ENG_START', 'Toggle Switches SPDT ON-ON 28VDC 1A, 3A Non-Illuminated', 3, False, 28),
    ('transistor', '2N7002', '60V 115mA 200mW 7.5Ω@10V,500mA 2.5V@250uA 1 N-Channel SOT-23', 0.115, True, 60),
    ('transistor', 'Si2369DS', '-7.6A Id, -30V Vds, P-Channel MOSFET, SOT-23', 7.6, True, 30),
    ('transistor', 'CJ2101', 'SMD MOSFET P-CH 20V-2.1A;SOT-323 PMOS 20V 1.4A', 2.1, False, 20),
    ('resistor', 'R_0R_22.4A_0603', 'SMD Chip Resistor PMR03EZPJ000', 22.4, True, None),
    ('inductor', '2.2uH', '3.3uH 20% 1.6A-DC 1.8A-sat 180mR Molded Power Inductor', 1.6, True, None),
]


def part(value, text=''):
    return SimpleNamespace(refdes='X1', value=value, fields={'Description': text})


@pytest.mark.parametrize('kind,value,text,a,sure,v', CORPUS, ids=[c[1] for c in CORPUS])
def test_corpus_texts(kind, value, text, a, sure, v):
    r = ratings.amps(part(value, text), kind)
    assert (r and r.value, r and r.sure) == (a, sure)
    assert ratings.volts(part(value, text), kind) == v


@pytest.mark.parametrize('text,a,v', [
    ('G5LE-1 coil 5V 80mA contact 10A 250VAC', 10, 250), ('G5LE-1 80mA 5V coil 10A 250VAC contact', 10, 250),
    ('G5LE-1 contact 10A 250VAC coil 5V 80mA', 10, 250), ('5V 80mA coil, 10A/250VAC', 10, 250)])
def test_the_coil_is_not_the_contact(text, a, v):
    assert ratings.amps(part(text), 'relay').value == a and ratings.volts(part(text), 'relay') == v


@pytest.mark.parametrize('text', ['SRD-05VDC 71.4mA', '5V 80mA relay', 'relay 72mA', 'JQC-3FF 12VDC 0.03A'])
def test_a_lone_relay_figure_that_may_be_the_coils_is_never_sure(text):
    assert not ratings.amps(part(text), 'relay').sure and ratings.volts(part(text), 'relay') is None


def test_a_coil_alone_rates_no_contact():
    assert ratings.amps(part('relay, coil 5V 80mA'), 'relay') is None and ratings.volts(part('relay, coil 5V 80mA'), 'relay') is None


def test_a_transistors_pulsed_current_is_no_rating():
    assert ratings.amps(part('AO3400', 'Id 5.8A, IDM 30A, pulsed 30A'), 'transistor') == ratings.Rating(5.8, 'X1 states 5.8A', True)
