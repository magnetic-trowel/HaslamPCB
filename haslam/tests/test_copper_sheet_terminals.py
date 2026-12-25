# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.copper_sheet: which pads are one terminal (repeated numbers, touching pads)."""

import pytest
from shapely.geometry import box

from haslam.board.model import Track, Via
from haslam.physics import copper_sheet


def _t(x0, x1, y=0.0, w=1.0, layer="F.Cu"):
    return Track("", "V", layer, w, (x0, y), (x1, y))


def _pad(tok, x, y=0.0, layers=("F.Cu",), half=0.5):
    return tok, box(x - half, y - half, x + half, y + half), layers


def _r(tracks, pads, inj, vias=()):
    films = {l: 1e-5 for l in ("F.Cu", "B.Cu")}
    return copper_sheet.evaluate("V", tracks, vias, pads, {}, inj, {}, 1.6, films)["power"]


def test_a_repeated_pad_number_off_the_path_changes_nothing():
    two = _r([_t(0, 10)], [_pad("J1.1", 0), _pad("U1.1", 10)], {"J1.1": 1, "U1.1": -1})
    tail = [_t(0, 10), _t(10, 14)]
    same = _r(tail, [_pad("J1.1", 0), _pad("U1.1", 10), _pad("U1.1", 14)], {"J1.1": 1, "U1.1": -1})
    assert same == pytest.approx(two, rel=1e-3)


def test_repeated_pads_share_the_current_as_one_terminal():
    one = _r([_t(0, 10)], [_pad("J1.1", 0), _pad("U1.1", 10)], {"J1.1": 1, "U1.1": -1})
    both = _r([_t(0, 10), _t(-10, 0)], [_pad("J1.1", 0), _pad("U1.1", 10), _pad("U1.1", -10)], {"J1.1": 1, "U1.1": -1})
    assert both == pytest.approx(one / 2, rel=1e-3)


@pytest.mark.parametrize("gap", [-0.2, 0.0, 2e-7])
def test_pads_that_touch_are_one_contact(gap):
    a, b = _pad("U1.2", 10), _pad("U1.3", 11 + gap)
    alone = _r([_t(0, 10)], [_pad("J1.1", 0), a], {"J1.1": 1, "U1.2": -1})
    split = _r([_t(0, 10)], [_pad("J1.1", 0), a, b], {"J1.1": 1, "U1.2": -0.5, "U1.3": -0.5})
    assert split == pytest.approx(alone, rel=1e-3)


def test_pads_joined_on_one_layer_are_joined_on_the_other():
    """U1.2 (through) touches U1.3 (through) at B.Cu only by the shape the layers share: the merged node must hold on
    both layers, or the load on U1.3 floats."""
    th = ("F.Cu", "B.Cu")
    pads = [_pad("J1.1", 0, layers=th), _pad("U1.2", 10, layers=th), _pad("U1.3", 10.8, layers=("B.Cu",))]
    r = _r([_t(0, 10)], pads, {"J1.1": 1, "U1.2": -0.5, "U1.3": -0.5})
    assert r == pytest.approx(_r([_t(0, 10)], pads[:2], {"J1.1": 1, "U1.2": -1}), rel=1e-3)


def test_a_via_in_a_repeated_pad_keeps_its_barrel():
    v = Via(uuid="", net="V", x=10.0, y=0.0, size=0.6, drill=0.3, layers=["F.Cu", "B.Cu"])
    pads = [_pad("J1.1", 0), _pad("U1.1", 10), _pad("U1.1", 14), _pad("U2.1", 20, layers=("B.Cu",))]
    inj = {"J1.1": 1, "U2.1": -1}
    r = _r([_t(0, 10), _t(10, 20, layer="B.Cu")], pads, inj, [v])
    ref = _r([_t(0, 10), _t(10, 20, layer="B.Cu")], [p for k, p in enumerate(pads) if k != 2], inj, [v])
    assert r == pytest.approx(ref, rel=1e-3)


def test_separate_terminals_still_open():
    with pytest.raises(copper_sheet.OpenCircuit):
        _r([_t(0, 4)], [_pad("J1.1", 0), _pad("U1.1", 10), _pad("U1.1", 14)], {"J1.1": 1, "U1.1": -1})
