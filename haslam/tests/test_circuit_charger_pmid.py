# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A charger with an input (blocking) FET (VBUS -> FET -> PMID -> high-side switch): its commutation loop closes through
the PMID capacitor, so a decoupled PMID pin is the cell's input (circuit.structures._vin_pins), and the cell's bus volts
are the supply pin's bus, which the FET passes on (structures._pmid_feeds, rail_feed; circuit.resolve)."""
from circuit_fixtures import C, IC, L, board

from haslam.circuit.brief import build
from haslam.circuit.netlist import Netlist
from haslam.circuit.roles import infer_roles
from haslam.circuit.structures import find_structures

QFN = 'Package_DFN_QFN:QFN-24-1EP_4x4mm_P0.5mm_EP2.6x2.6mm'


def _charger(pmid=True):
    pins = [('1', 'VBUS', 'VBUS', 'power_in'), ('2', 'SW', 'SW', 'power_out'), ('3', 'BTST', 'BST', 'passive'),
            ('4', 'BAT', 'VBAT', 'power_in'), ('5', 'PGND', 'GND', 'power_in'), ('6', 'SYS', 'VBAT', 'power_out')]
    parts = [C('C1', '10uF', 'VBUS', 'GND'), L('L1', '1uH', 'SW', 'VBAT'), C('C3', '22uF', 'VBAT', 'GND'),
             C('C4', '47nF', 'BST', 'SW')]
    if pmid:
        pins.append(('7', 'PMID', 'PMID', 'power_out'))
        parts.append(C('C2', '10uF', 'PMID', 'GND'))
    return board([IC('U1', 'BQ25306', QFN, pins)] + parts)


def _cell(b):
    nl = Netlist.from_board(b)
    cells = find_structures(nl, infer_roles(nl))['commutation_cells']
    assert len(cells) == 1, [c['id'] for c in cells]
    return cells[0]


def _brief_cell(b):
    return next(s for s in build(b, facts=False)['structures'] if s.get('kind') == 'commutation_cell')


def test_a_decoupled_pmid_pin_is_the_cells_input_at_the_supply_pins_volts():
    b = _charger(pmid=True)
    c = _cell(b)
    assert c['rail'] == 'PMID' and c['rail_feed'] == 'VBUS'
    s = _brief_cell(b)
    assert s['rail'] == 'PMID'
    assert s['excite']['V'] == 5.0                      # VBUS's volts, not the 12 V class prior of an unknown bus


def test_a_charger_without_pmid_keeps_its_supply_pin_as_the_rail():
    b = _charger(pmid=False)
    c = _cell(b)
    assert c['rail'] == 'VBUS' and 'rail_feed' not in c
    assert _brief_cell(b)['excite']['V'] == 5.0
