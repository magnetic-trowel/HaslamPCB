# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional integration checks against Stage 08's contact stack."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
from shapely.geometry import box

from haslam.board.model import Board, Stackup, Pad, Footprint, Track
from haslam.stage.contact_heat import Land, solve_tagged, partition, ledger
from haslam.stage.plated_feed import feed_stack


@pytest.mark.parametrize("wet,expected", [(["F.Cu"], 1.), (["B.Cu"], 0.),
                                           (["F.Cu", "B.Cu"], None)])
def test_pin_face_and_rim(wet, expected):
    pytest.importorskip("haslam.stage.contact_stack")
    layers = ["F.Cu", "B.Cu"]
    pin = Pad("1", "n", "thru_hole", "circle", (2, 2), 0, 0, 0, 2, 2, layers,
              drill=.8, uuid="pin")
    load = Pad("1", "n", "smd", "rect", (1, 1), 0, 0, 0, 6, 2, ["B.Cu"], uuid="sink")
    board = Board("", 0, footprints=[
        Footprint(name, "", "", name, pad.x, 2, 0, "F", False, pads=[pad])
        for name, pad in (("J", pin), ("U", load))],
        outline=[box(0, 0, 8, 4)],
        stackup=Stackup(layers, [.035, .035], [1.53], [4.2]),
        tracks=[Track("t", "n", "B.Cu", .6, (2, 2), (6, 2))])
    params = dict(pitch_mm=.125, inset_mm=.05, plating_mm=.02)
    model, keys = feed_stack(board, {}, "n", faces={"pin": wet}, **params)
    r = model.solve([[1., -1.]], 5e-5, groups=[int(k == "sink") for k, _ in keys])
    if expected is None:
        assert 0 < r.barrel_A[0, 0] < 1
    else:
        assert r.barrel_A[0, 0] == pytest.approx(expected, abs=1e-8)
    with pytest.raises(ValueError):
        feed_stack(board, {}, "n", faces={"other": wet}, **params)
    pin.offset = (.1, 0.)
    with pytest.raises(ValueError):
        feed_stack(board, {}, "n", faces={"pin": wet}, **params)


def test_contact_provenance_and_power():
    pytest.importorskip("haslam.stage.contact_stack")
    from haslam.stage.contact_sheet import ContactSheet
    model = ContactSheet(box(0, 0, 4, 2), [box(x, .5, x+1, 1.5) for x in (0, 3)],
                         layer="F.Cu", contact_ids=["a", "b"], pitch_mm=.125, thickness_mm=.035)
    lands = [Land(x, x, x, x, "synthetic") for x in "ab"]
    params = dict(drives=[dict(a=2., b=-2.), dict(a=-1., b=1.)], specific=5e-5, leads=.001)
    with pytest.raises(ValueError):
        solve_tagged(model, "F.Cu", lands[::-1], **params)
    r, packets = solve_tagged(model, "F.Cu", lands, **params)
    grid = NS(names=["F.Cu"], active=np.ones((2, 4), bool), cell=lambda x, y: (int(y), int(x)))
    scene = NS(grid=grid, q=np.zeros((1, 2, 4)), refs=["a", "b"])
    weights = [.25, .75]
    assert ledger(r, packets, weights)[1]["land"] == lands[0]
    # A sample on the right edge falls outside the half-open grid.
    with pytest.raises(ValueError, match="off-board"):
        partition(scene, r, packets, weights=weights, fraction=.5)
    grid.active = np.ones((2, 5), bool)
    scene.q = np.zeros((1, 2, 5))
    for fraction in (0., .5, 1.):
        q, p = partition(scene, r, packets, weights=weights, fraction=fraction)
        assert q.sum()+p.sum() == pytest.approx(weights @ r.total_W)
        np.testing.assert_allclose(p, weights @ (r.lead_W + (1-fraction)*r.interface_W))
    with pytest.raises(ValueError):
        partition(scene, r, packets, weights=[.5, .6], fraction=.5)


def test_pulse_remote_crossover():
    stack = pytest.importorskip("haslam.stage.contact_stack")
    from haslam.stage.plated_feed import pulse_window
    model = stack.ContactStack(
        {"F": (box(0, 0, 5, 2), .035), "B": (box(0, 0, 5, 2), .035)},
        {"J@F": ("F", box(.5, .5, 1.5, 1.5)),
         "C@B": ("B", box(.5, .5, 1.5, 1.5)),
         "U@B": ("B", box(3, .5, 4, 1.5))},
        [stack.Barrel("v", (2, 1), .6, .02, 1.5, "F", "B")], pitch_mm=.125)
    tags = [("J", "F"), ("C", "B"), ("U", "B")]
    params = dict(source="J", bypass="C", sink="U", winding=3., feed=1., ripple=.6,
                  specific=5e-5, leads=0.)
    result = pulse_window(model, tags, **params, limits={"v": 1.3})
    assert result["local"]["peak_util"] == pytest.approx(1/1.3)
    assert result["remote"]["peak_util"] == pytest.approx(np.sqrt(3.01)/1.3)
    assert result["remote_fraction"] == pytest.approx((0., np.sqrt(.69/2.01)))
    with pytest.raises(ValueError):
        pulse_window(model, tags, **params, limits={"unseen": 1.3})


@pytest.mark.parametrize("pitch", [.25, .125, .0625])
def test_coupled_heat_closure(pitch):
    pytest.importorskip("haslam.stage.contact_stack")
    from haslam.stage import thermal
    from haslam.stage.contact_sheet import ContactSheet
    from test_stage_thermal import fixture
    if not hasattr(thermal.Scene, "_network"):
        pytest.skip("requires Stage 04 junction network")
    board, plan = fixture()
    board.tracks[0].width = 1.
    plan["injection"] = {}
    scene = thermal.Scene(board, {}, plan, pitch=pitch, budget=100000)
    model = ContactSheet(box(2.5, 4.5, 9.5, 5.5),
                         [box(x-.5, 4.5, x+.5, 5.5) for x in (3, 9)],
                         layer="F.Cu", contact_ids=["a", "b"], pitch_mm=pitch, thickness_mm=.035)
    lands = [Land(x, x, x, x, "synthetic") for x in "ab"]
    r, packets = solve_tagged(model, "F.Cu", lands, [dict(a=3., b=-3.), dict(a=-1., b=1.)],
                              specific=2e-4, leads=.001)
    weights = [.75, .25]
    network = scene._network()
    for fraction in (0., .5, 1.):
        q, p = partition(scene, r, packets, fraction=fraction, weights=weights)
        t, junction = network.solve_j(q, p, scene.temps)
        cooling = plan["h"]*(scene.grid.pitch*1e-3)**2*(t[0]+t[-1]).sum()
        assert np.isfinite(junction).all()
        assert cooling == pytest.approx(weights @ r.total_W, abs=1e-9)
