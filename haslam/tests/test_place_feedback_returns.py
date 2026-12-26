# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs
from place_terms_fixtures import buck_board, cap0402


def test_series_feedback_path_and_incremental_move():
    b, brief = buck_board()
    ic = next(f for f in b.footprints if f.ref == "U1")
    pin = deepcopy(ic.pads[0])
    pin.number, pin.net, pin.lx = "7", "control", 1.1
    ic.pads.append(pin)
    b.footprints.extend([cap0402("C7", "FB", "mid", 25., 21.), cap0402("R7", "mid", "control", 26., 24.)])
    brief["nets"] = dict(brief["nets"], mid={"role": "signal"}, control={"role": "analog"})
    brief["parts"].update({"uuid-C7": {"kind": "capacitor"}, "uuid-R7": {"kind": "resistor"}})
    brief["structures"].append({"id": "response", "kind": "victim", "class": "feedback",
                                "nets": ["FB"], "ic": "uuid-U1", "fb_pin": "4",
                                "divider": {"sense_net": "VOUT"}})
    def build(enabled):
        terms = Terms(b, brief, knobs=Knobs(feedback_returns=enabled))
        return terms, next(s for s in terms.structs if s.id == "response")

    assert not build(False)[1].info.get("feedback_returns")
    t, s = build(True)
    assert s.info["feedback_returns"] == 1
    branch = s.comps[-1]
    assert branch.k_l > 0 and branch.k_c == 0
    poses = {p.uuid: (p.x0, p.y0, p.rot0, p.side0) for p in t.bv.parts}
    moved = {"uuid-R7": (24., 26., 90., 1)}
    delta = t.delta(poses, list(moved), moved)
    assert abs(delta) > 0
    assert delta == pytest.approx(t.total(poses | moved) - t.total(poses))
    brief["nets"]["mid"]["role"] = "ground"
    assert not build(True)[1].info.get("feedback_returns")
    brief["nets"]["mid"]["role"] = "signal"
    b.footprints.append(cap0402("C9", "mid", "GND", 30., 20.))
    assert not build(True)[1].info.get("feedback_returns")
