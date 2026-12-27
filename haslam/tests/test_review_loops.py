# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
import math

import pytest
from scipy.integrate import quad

from haslam.review.dc import Snapshot
from haslam.review.loops import analyze
from test_review_dc import pad, pcb, track


def branch(net, y, connect=True):
    return (pad(net+"a", 0, y, net=net)+pad(net+"b", 11, y, net=net)
            + (track(0, 11, y=y, net=net) if connect else ""))


def rect(a, b):
    return [[a, a+"a.1", a+"b.1"], [b, b+"b.1", b+"a.1"]]


def test_two_rectangular_loops(tmp_path):
    board = Snapshot(pcb(tmp_path, branch("P", 0)+branch("G", 3)+branch("S", 8)+branch("T", 11)))
    a, b = rect("P", "G"), rect("S", "T")
    rev = [[n, j, i] for n, i, j in reversed(b)]
    rows = analyze(board, dict(forward=dict(drive=a, receiver=b, di_dt_A_per_s=2e6),
                               reciprocal=dict(drive=b, receiver=a),
                               reverse=dict(drive=a, receiver=rev)), refine=True)
    json.dumps(rows, allow_nan=False)
    r = rows["forward"]
    assert r["drive_area_mm2"] == pytest.approx(33, rel=1e-6)
    assert r["drive_resistance_ohm"] == pytest.approx(2*1.72e-5*10/(.5*.035))
    assert r["shared_ohm"] == 0
    # Independent filament reference. Reduce the Neumann double integral
    # to a triangular convolution over the difference of the two abscissas.
    def pair(length, offset, gap):
        return .1*quad(lambda x: (length-abs(x))/math.hypot(offset+x, gap),
                       -length, length, points=[0])[0]
    expected = (2*pair(11, 0, 8)-pair(11, 0, 5)-pair(11, 0, 11)
                + 2*(pair(3, 8, 0)-pair(3, 8, 11)))
    assert r["mutual_nH"] == pytest.approx(expected, rel=.01)
    assert r["refinement"]["mutual_nH"] == pytest.approx(expected, rel=.01)
    assert r["magnetic_V"] == pytest.approx(r["mutual_nH"]*.002)
    assert rows["reciprocal"]["mutual_nH"] == pytest.approx(r["mutual_nH"])
    assert rows["reverse"]["mutual_nH"] == pytest.approx(-r["mutual_nH"])
    assert "magnetic_V" not in rows["reverse"]


def test_common_copper_and_failures(tmp_path):
    board = Snapshot(pcb(tmp_path, branch("P", 0)+branch("G", 3)+branch("S", 6)+branch("X", 8, False)))
    a = rect("P", "G")
    rows = analyze(board, {"shared": dict(drive=a, receiver=rect("S", "G"), current_A=-2),
                           "open": dict(drive=rect("P", "X")),
                           "missing": dict(drive=rect("P", "missing")),
                           "invalid": dict(drive=a, receiver=[], di_dt_A_per_s=True),
                           "bad": dict(drive=a, bandwidth=5),
                           "empty": dict(drive=[])})
    assert rows.pop("shared")["shared_V"] == pytest.approx(-2*1.72e-5*10/(.5*.035))
    assert all("error" in row for row in rows.values())
