# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from haslam.elastic.model import NetSpec
from haslam.stage.host_widths import size


def scenario(amps=2.5):
    return dict(net="out", state="ready", load_A=amps, full_output_width_mm=.8)


def test_bound_honours_existing_demand_without_changing_dc():
    net = NetSpec("out", .2, .2, .2, current=.1)
    notes = []
    size({"out": net}, [scenario()], notes, lambda spec: spec.current * .4)
    assert net.width == 1.0 and net.current == .1 and net.neck == .2
    assert notes
    size({"out": net}, [scenario(1)], [], lambda spec: .3)
    assert net.width == 1.0


def test_shared_or_unknown_source_is_not_a_combined_load():
    net = NetSpec("out", .2, .2, .2)
    for rows in ([scenario(), scenario()], [dict(scenario(), state="unresolved")]):
        notes = []
        size({"out": net}, rows, notes, None)
        assert net.width == .2 and "unresolved" in notes[0]


def test_conflict_is_visible_and_width_limit_respected():
    net = NetSpec("out", .2, .2, .2, power_limits={"max_width_mm": .6})
    notes = []
    size({"out": net}, [scenario()], notes, lambda spec: .6)
    assert net.width == .6 and "exceeds" in notes[0]
    with pytest.raises(ValueError):
        size({"out": net}, [scenario(float("nan"))], notes, None)
