# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from haslam import materials
from haslam.physics import copper_sheet
from haslam.board.model import Track
from haslam.physics import operating_copper as op, incremental
from shapely.geometry import box


def run(edge=29, **kw):
    t = Track("", "P", "F.Cu", 1.5, (0.0, 0.0), (30.0, 0.0))
    pads = [("A", box(-1, -1, 1, 1), ["F.Cu"]), ("B", box(edge, -1, 31, 1), ["F.Cu"])]
    return op.evaluate(dict(amps=3, rise_c=10, drop_mv=25, **kw), "P", [t], [], pads, {}, {"A": 1, "B": -1})


def test_thermal_fixed_point():
    base = run(ambient_c=20, harmonics=[dict(hz=0, rms_fraction=1)])
    cold = run()
    ratio = op.multiplier(50) / (1 - materials.ALPHA_CU * cold["hot_rise_c"])
    warm = run(ambient_c=50)
    assert warm["loss_w"] == pytest.approx(cold["loss_w"] * ratio, rel=4e-5)
    assert base["loss_w"] > cold["loss_w"]
    assert warm["copper_c"] == 50 + warm["hot_rise_c"]


def test_spectrum():
    lines = [dict(hz=0, rms_fraction=0.8), dict(hz=2e7, rms_fraction=0.6)]
    op.validate(dict(harmonics=lines))
    a, b = run(), run(hz=2e7)
    mix = run(harmonics=lines)
    assert b["loss_w"] > a["loss_w"]
    assert mix["loss_w"] == pytest.approx(0.64 * a["loss_w"] + 0.36 * b["loss_w"])
    assert mix["drop_mv"] ** 2 == pytest.approx(0.64 * a["drop_mv"] ** 2 + 0.36 * b["drop_mv"] ** 2, rel=2e-6)


@pytest.mark.parametrize(
    "opts",
    [
        dict(harmonics=[]),
        dict(harmonics=[dict(hz=60, rms_fraction=0.5)]),
        dict(hz=3, harmonics=[dict(hz=60, rms_fraction=1)]),
        dict(ambient_c=float("nan")),
        dict(adaptive_mesh="false"),
    ],
)
def test_invalid(opts):
    with pytest.raises(ValueError):
        op.validate(opts)


def test_local_contact_edits():
    copper_sheet._solve.cache_clear()
    with incremental.revisions() as stats:
        run()
        edited = run(28.99)
    assert stats == dict(updates=1, direct=1, fallback=0)
    copper_sheet._solve.cache_clear()
    assert edited["loss_w"] == pytest.approx(run(28.99)["loss_w"], rel=1e-9)


def test_adaptive_strip():
    coarse = run()
    fine = run(adaptive_mesh=True)
    assert fine["mesh_nodes"] > coarse["mesh_nodes"]
    assert fine["loss_w"] == pytest.approx(coarse["loss_w"], rel=1e-8)


def test_failed_correction_refactors(monkeypatch):
    import numpy as np
    from scipy import sparse

    matrix = sparse.eye(200, format="csr")
    load = np.ones(200)
    monkeypatch.setattr(incremental, "cg", lambda *a, **kw: (load, 0))
    with incremental.revisions() as stats:
        incremental.solve(matrix, load)
        changed = matrix.copy()
        changed[10, 10] = 2
        assert incremental.solve(changed, load)[10] == 0.5
    assert stats == dict(fallback=1, direct=2, updates=0)


def test_hot_sizing():
    limits = dict(rise_c=10, drop_mv=25)
    assert op.target(dict(limits, ambient_c=50), 3, 0.035, 50) > op.target(limits, 3, 0.035, 50)


def test_electrical_only_matches_the_full_solve():
    """The fin path (electrical_only) gives the full sheet solve's drop, loss and load."""
    t = Track("", "P", "F.Cu", 1.5, (0.0, 0.0), (30.0, 0.0))
    pads = [("A", box(-1, -1, 1, 1), ["F.Cu"]), ("B", box(29, -1, 31, 1), ["F.Cu"])]
    args = ("P", [t], [], pads, {}, {"A": 1, "B": -1}, {"F.Cu": 0.035}, 1.6, {"F.Cu": 1e-5})
    copper_sheet._solve.cache_clear()
    full = copper_sheet.evaluate(*args)
    fast = copper_sheet.evaluate(*args, electrical_only=True)
    assert fast["drop"] == pytest.approx(full["drop"], rel=1e-12)
    assert fast["power"] == pytest.approx(full["power"], rel=1e-12)
    assert fast["load"] == full["load"]


def test_a_line_the_sheet_cannot_solve_leaves_the_net_unresolved(monkeypatch):
    from haslam.physics import width
    monkeypatch.setattr(width, "physics_net", lambda *a, **k: dict(resistance_model="graph", physics_fail=[]))
    r = run(ambient_c=85, harmonics=[dict(hz=0, rms_fraction=0.6), dict(hz=1e6, rms_fraction=0.8)])
    assert r["resistance_model"] != "sheet" and "spectral_unresolved" in r["physics_fail"]


def test_ambient_without_rise_defaults_to_ten():
    assert op.estimates(dict(ambient_c=50), 0.035) == op.estimates(dict(ambient_c=50, rise_c=10), 0.035)


def test_repeated_pads_of_a_driven_terminal_are_one_node():
    """A load that takes its current through two lands of one number solves as one land joining both; it left the
    whole net unresolved. An idle repeated number still shorts nothing."""
    from shapely.geometry import box
    from haslam.physics import copper_sheet as sheet

    fills = {"F.Cu": [box(0, 0, 20, 4)]}
    source = ("J1.1", box(0, 1, 1, 3), ("F.Cu",))
    lands = [box(18, 0, 19, 1), box(18, 3, 19, 4)]

    def solve(pads, inj):
        return sheet.evaluate("V", [], [], pads, fills, inj, {"F.Cu": .035}, 1.6, {"F.Cu": 1e-5})

    flow = {"J1.1": 1., "F1.1": -1.}
    split = solve([source] + [("F1.1", g, ("F.Cu",)) for g in lands], flow)
    joined = solve([source, ("F1.1", lands[0].union(lands[1]), ("F.Cu",))], flow)
    alone = solve([source, ("F1.1", lands[0], ("F.Cu",))], flow)
    assert split["power"] == pytest.approx(joined["power"], rel=1e-9)
    assert split["power"] < alone["power"]
    idle = [("X1.1", box(4, 0, 5, 1), ("F.Cu",)), ("X1.1", box(12, 0, 13, 1), ("F.Cu",))]
    whole = solve([source] + idle + [("F1.1", lands[0], ("F.Cu",))], flow)
    bridged = solve([source, ("X1.1", idle[0][1].union(idle[1][1]), ("F.Cu",)), ("F1.1", lands[0], ("F.Cu",))], flow)
    assert whole["power"] > bridged["power"]


def test_a_via_on_a_pad_of_a_layer_without_tracks():
    """The rail runs on the front, its load's pad sits on the back on the via's land: the back face is meshed too, and
    it had no film, so the whole pass stopped on a KeyError."""
    from haslam.board.model import Via
    from haslam.physics import width

    pads = [("J1.1", box(0, -1, 1, 1), ("F.Cu",)), ("U1.1", box(9.5, -1, 11, 1), ("B.Cu",))]
    r = width.physics_net("V", [Track("t", "V", "F.Cu", 1., (0.5, 0), (10, 0))],
                          [Via("v", "V", 10, 0, .6, .3, ["F.Cu", "B.Cu"])], pads, {}, {"J1.1": 1., "U1.1": -1.},
                          2., 10., t_of={"F.Cu": .035, "B.Cu": .035}, z={"F.Cu": 0., "B.Cu": 1.6})
    assert r["resistance_model"] == "sheet" and r["loss_w"] > 0
