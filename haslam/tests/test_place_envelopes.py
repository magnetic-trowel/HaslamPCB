# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import math

import pytest
from shapely import affinity
from shapely.geometry import box

from haslam.place import envelopes
from place_terms_fixtures import board, fp


def narrow():
    # A rectangular carrier with no explicit package size, and two locked
    # interfaces which together divide the entire allowed interval.
    carrier = fp("M1", "carrier", [(1, "P", -4.5, -7.5, 1., 1.), (2, "G", 4.5, 7.5, 1., 1.)],
                 5.25, 20., side="B")
    carrier.courtyard = []
    carrier.body = [box(-5, -8, 5, 8)]
    anchors = []
    for n, x, y in [(1, 2., 12.), (2, 8.5, 28.)]:
        f = fp(f"J{n}", "connector", [(1, "P", 0., 0., 1., 1.)], x, y, side="B", court=box(-1, -1, 1, 1))
        f.locked = True
        anchors.append(f)
    return board([carrier, *anchors], size=(10.5, 40.), layers=2, planes=())


def test_warning_identifies_assumptions_and_is_not_a_gate():
    b = narrow()
    rep, messages = {}, []
    envelopes.report(b, (), rep, messages.append)
    row, = rep["hazards"]
    assert row["severity"] == "warn" and row["objects"] == ["M1", "J1", "J2"]
    data = row["evidence"]
    assert data["basis"] == "assumed_pad_envelope"
    assert {s["basis"] for s in data["blockers"]} == {"declared_courtyard"}
    assert data["largest_free_span_mm"] == 14. < data["guaranteed_core_mm"][1]
    assert messages and "B.Cu" in messages[0]
    b.footprints[0].body = [box(-5, -9, 5, 9)]
    assert envelopes.conflicts(b)[0]["basis"] == "fallback_body"


def test_narrow_axis_can_be_y_and_hold_can_be_explicit():
    b = narrow()
    b.outline = [box(0, 0, 40, 10.5)]
    for f in b.footprints:
        f.x, f.y = f.y, f.x
        f.locked = False
    assert not envelopes.conflicts(b)
    row, = envelopes.conflicts(b, {f.uuid for f in b.footprints[1:]})
    assert row["narrow_axis"] == "Y"


def test_opposite_side_and_irregular_keepouts_are_not_filled_in():
    b = narrow()
    f = b.footprints[-1]
    f.side = "F"
    assert not envelopes.conflicts(b)
    f.courtyard_back = list(f.courtyard)
    assert envelopes.conflicts(b)
    f.courtyard_back = [f.courtyard[0].difference(box(0., 0., .5, .5))]
    assert not envelopes.conflicts(b)
    f.courtyard_back = list(f.courtyard)
    f.x = 11.4  # an obstacle near one edge can be passed on the other
    assert not envelopes.conflicts(b)


@ pytest.mark.parametrize("width", [10., 10.01, 10.5, 12., 15.9])
def test_claimed_core_is_inside_every_fitting_rotation(width):
    w, h, tilt = envelopes._core(10., 16., width)
    shape = box(-5., -8., 5., 8.)
    core = box(-w/2, -h/2, w/2, h/2)
    for n in range(-90, 91):
        theta = math.radians(n)
        if 10 * math.cos(theta) + 16 * abs(math.sin(theta)) <= width:
            assert abs(n) <= tilt + 1e-9
            assert affinity.rotate(shape, n).buffer(1e-9).covers(core)
