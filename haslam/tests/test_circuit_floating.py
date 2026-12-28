# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Floating-output, high-side current sensed step-down stages."""
import pytest

from circuit_fixtures import C, D, IC, L, R, board, fp
from haslam.circuit.brief import build
from haslam.circuit.structures import converter_cells


def stage(sense='SET', input_net='bus', resistance='0.3R'):
    return [
        IC('U9', 'anonymous', 'Package_TO_SOT_SMD:SOT-23-5', [
            ('1', 'SW', 'mid', 'power_out'), ('2', 'GND', 'GND', 'power_in'),
            ('4', sense, 'bright', 'input'), ('5', 'VIN', input_net, 'power_in')]),
        C('C9', '2.2uF', 'bus', 'GND'), C('C7', '1uF', 'bright', 'dim'),
        L('L9', '33uH', 'mid', 'dim'), D('D9', 'Schottky', 'bus', 'mid'),
        R('R9', resistance, 'bright', 'bus'), R('R8', '0.3R', 'bright', 'open'),
        fp('J9', 'Connector', 'Connector_Generic:Conn_01x02',
           [('1', 'bright', '', 'passive'), ('2', 'dim', '', 'passive')])]


def cells(parts):
    return list(converter_cells(build(board(parts), facts=False)))


@ pytest.mark.parametrize('sense', ['SET', 'CSN', 'ISENSE'])
def test_differential_load_and_physical_commutation_path(sense):
    c, = cells(stage(sense))
    assert c['id'] == 'cell:buck:U9' and c['class'] == 'buck' and c['topology'] == 'floating_buck'
    assert c['vin'] == c['rail'] == 'bus' and c['gnd'] == 'GND'
    assert (c['vout'], c['output_return']) == ('bright', 'dim')
    assert c['series_shunt'] == ['uuid-R9'] and c['output_caps'] == ['uuid-C7']
    assert c['shunt_sense'] == dict(positive='bus', negative='bright', positive_pads=['5'], negative_pads=['4'])
    assert c['caps_p'] == {'uuid-C9': 1.0}
    assert c['switches'] == dict(low='uuid-U9', high=None, rectifier='uuid-D9')
    assert c['loop'] == [['uuid-C9', '1'], ['uuid-D9', '1'], ['uuid-D9', '2'],
                         ['uuid-U9', ['1']], ['uuid-U9', ['2']], ['uuid-C9', '2']]


def test_a_floating_buck_without_pin_names_is_no_boost():
    """An import without pin names: the diode's cathode on the input made it a boost out of the load's return."""
    bare = [IC('U9', 'AL8860', 'Package_TO_SOT_SMD:SOT-23-5', [('1', '', 'SW', ''), ('2', '', 'GND', ''), ('4', '', 'bright', ''), ('5', '', 'VIN', '')]),
            C('C9', '2.2uF', 'VIN', 'GND'), C('C7', '1uF', 'bright', 'dim'), L('L9', '33uH', 'SW', 'dim'), D('D9', 'Schottky', 'VIN', 'SW'),
            R('R9', '0.3R', 'bright', 'VIN'), fp('J9', 'Connector', 'Connector_Generic:Conn_01x02', [('1', 'bright', '', 'passive'), ('2', 'dim', '', 'passive')])]
    c, = cells(bare)
    assert (c['class'], c['topology'], c['vin'], c['vout'], c['output_return']) == ('buck', 'floating_buck', 'VIN', 'bright', 'dim')
    for gone in ('C7', 'R9'):
        assert all(c.get('topology') != 'floating_buck' for c in cells([p for p in bare if p.ref != gone]))


def test_no_floating_claim_for_incomplete_or_contradictory_evidence():
    for parts in [stage('EN'), stage(resistance='10k'), stage()[:-1],
                  [p for p in stage() if p.ref != 'C7'], [p for p in stage() if p.ref != 'R9']]:
        assert all(c.get('topology') != 'floating_buck' for c in cells(parts))
    # A boost supplies its winding from the input, with rectifier into its output.
    c, = cells(stage(input_net='dim'))
    assert c['class'] == 'boost' and (c['vin'], c['vout']) == ('dim', 'bus')
