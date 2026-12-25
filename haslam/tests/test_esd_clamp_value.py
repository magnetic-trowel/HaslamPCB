# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.critical_recheck.clamp_value: the copper that carries a surge between a protected line and the plane."""
import math

import pytest

from haslam.board.model import Track, Via
from haslam.route import critical_recheck as R
from place_terms_fixtures import buck_board

# J1.1 (VIN) at (4, 22.5), U1.1 (VIN) at (17.5, 21.9), D1 at (9, 30): VIN pad (7, 30), GND pad (11, 30)
J, U, D, G = (4.0, 22.5), (17.5, 21.9), (7.0, 30.0), (11.0, 30.0)


def _rb(lines, via):
    b, brief = buck_board()
    b.tracks = [Track(uuid=f"t{k}", net=n, layer="F.Cu", start=a, end=c, width=0.4) for k, (n, a, c) in enumerate(lines)]
    b.vias = [Via(uuid="v", net="GND", x=via[0], y=via[1], size=0.6, drill=0.3, layers=["F.Cu", "B.Cu"])] if via else []
    brief["nets"] = dict(brief["nets"], GND=dict(role="ground"))
    spec = next(s for s in brief["structures"] if s["kind"] == "connector_chain")
    return R.RoutedBoard(b, fills=None, brief=brief), spec


THROUGH = [("VIN", J, D), ("VIN", D, U)]                        # the line runs through the protector's pad
STUB = [("VIN", J, (7.0, 22.5)), ("VIN", (7.0, 22.5), U), ("VIN", (7.0, 22.5), D)]       # the protector hangs off it


def test_the_line_through_the_pad_has_no_tap_and_a_stub_adds_its_whole_length():
    v0, x0 = R.clamp_value(*_rb(THROUGH, G))
    v1, x1 = R.clamp_value(*_rb(STUB, G))
    assert x0["tap_nH"] == 0.0
    # 7.5 mm of stub less the pad's half height (0.85 mm), at the track's own inductance per mm
    assert x1["tap_nH"] == pytest.approx(v1 - v0, abs=1e-3)
    rb, _ = _rb(STUB, G)
    h = rb.strip_h("F.Cu", (7.0, 22.5), D, n=3)
    lp = R.lprime_hj(0.4, h if math.isfinite(h) else rb.thickness)
    assert x1["tap_nH"] == pytest.approx(6.65 * lp, rel=0.02)


def test_a_ground_via_away_from_the_pad_adds_its_trace_and_none_gives_no_value():
    gnd = [("GND", G, (16.0, 30.0))]
    near, far = R.clamp_value(*_rb(THROUGH, G))[0], R.clamp_value(*_rb(THROUGH + gnd, (16.0, 30.0)))[0]
    assert far > near + 0.9
    assert R.clamp_value(*_rb(THROUGH, None))[0] is None
    b, brief = _rb([("VIN", J, U)], G)
    v, x = R.clamp_value(b, brief)
    assert v is None and "connector" in x["note"]


def test_a_chain_without_a_protector_to_ground_has_no_clamp_criterion():
    b, spec = _rb(THROUGH, G)
    assert R.clamp_value(b, dict(spec, protection=[])) == (None, {})
