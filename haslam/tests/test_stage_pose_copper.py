# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Host copper legality before placement and at the final held pose."""
from types import SimpleNamespace as Obj

import pytest

from haslam.module import plan
from haslam.stage import integrate as SI
from place_terms_fixtures import fp
from test_stage_integrate import _variant, _variant_board


POSE = (18., 12., 0.)


def fixture():
    b = _variant_board(False)
    m = _variant("watts", .1, 2, 1)
    m["tracks"] = [dict(net="sw", layer="F.Cu", width=.4, a=[1., 0.], b=[8., 0.])]
    return b, m


def test_internal_short_is_not_repaired_by_translating_the_anchor():
    b, m = fixture()
    m["tracks"] = [dict(net="sw", layer="F.Cu", width=2., a=[1., 0.], b=[17.5, 0.])]
    sp = SI.StagePose(b, m)
    assert "SW track to GND pad" in sp.why
    assert not sp.legal(POSE) and not sp.legal((15., 12., 0.))
    assert sp.exact((15., 12., 0.))


def test_pair_clearance_applies_only_to_the_named_pair(tmp_path):
    b, m = fixture()
    b.path = str(tmp_path / "test.kicad_pcb")
    (tmp_path / "test.kicad_dru").write_text("""(version 1)
(rule "pair"
  (condition "(A.NetName == 'SW' && B.NetName == 'GND') || (A.NetName == 'GND' && B.NetName == 'SW')")
  (constraint clearance (min 0.6mm)))""")
    assert SI.pair_gap(b, "SW", "GND", "F.Cu", "track", "pad") == pytest.approx(.6)
    assert SI.pair_gap(b, "SW", "VIN", "F.Cu") < .6
    assert SI.pair_gap(b, "SW", "SW", "F.Cu") == 0.
    # 1 mm pitch less 0.25 mm land half width and 0.20 mm track radius.
    assert "gap 0.55 mm, required 0.6 mm" in SI.StagePose(b, m).why
    m["tracks"][0]["width"] = .3
    assert SI.StagePose(b, m).legal(POSE)


@ pytest.mark.parametrize("net,layer,locked,legal", [
    ("AUX", "F.Cu", True, False), ("SW", "F.Cu", True, True),
    ("AUX", "B.Cu", True, True), ("AUX", "F.Cu", False, True)])
def test_pad_outside_courtyard_envelope(net, layer, locked, legal):
    b, m = fixture()
    f = fp("TP9", "test", [("1", net, 0., 0., .5, .5)], 24., 12.55)
    f.pads[0].layers = [layer]
    f.locked = locked
    b.footprints.append(f)
    sp = SI.StagePose(b, m)
    assert sp.legal(POSE) is legal
    assert bool(sp.exact(POSE)) != legal
    # At delivery, a still-overlapping host pad matters even if movable.
    why = SI.conflicts(b, plan(b, m, "U1"))
    assert ("TP9.1 on held copper" in why) == (net != "SW" and layer == "F.Cu")
    assert sp.legal((18., 9., 0.))


def test_held_via_reaches_back_pad_but_front_track_does_not():
    b, m = fixture()
    f = fp("TP9", "test", [("1", "AUX", 0., 0., .5, .5)], 26., 12.)
    f.pads[0].layers = ["B.Cu"]
    b.footprints.append(f)
    assert SI.StagePose(b, m, immovable=[f.uuid]).legal(POSE)
    m["vias"] = [dict(net="sw", x=8., y=0., size=.6, drill=.3)]
    sp = SI.StagePose(b, m, immovable=[f.uuid])
    assert not sp.legal(POSE) and sp.exact(POSE)


def test_locked_track_is_an_obstacle_unless_explicitly_owned():
    b, m = fixture()
    b.tracks = [Obj(start=(24., 10.), end=(24., 14.), net="AUX", layer="F.Cu", width=.4,
                    uuid="route", locked=True)]
    sp = SI.StagePose(b, m)
    assert not sp.legal(POSE) and sp.exact(POSE)
    assert SI.StagePose(b, m, exclude={"route"}).legal(POSE)
