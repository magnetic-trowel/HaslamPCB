# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.thermal import Scene, Thermal
from haslam.stage.thermal_sensitivity import frontiers, sensitivity
from shapely.geometry import box
from test_stage_thermal import fixture

from haslam import materials as mat


@pytest.mark.parametrize("ref", [None, "a", "b"])
@pytest.mark.parametrize("isolated", [True, False])
def test_copper_and_barrel_against_central_differences(ref, isolated):
    b, p = fixture()
    p["parts"]["a"]["W"] *= 2
    b.outline = [b.outline[0] - box(1, 1, 2, 2)]
    s = Scene(b, {}, p, [] if isolated else None, pitch=0.25)
    f = sensitivity(s, ref=ref)
    m = s.grid
    assert np.isnan(f.additions()[m.lab >= 0]).all()
    assert np.isnan(f.copper_K_mm2[:, ~m.active]).all()
    th = s._network()
    gaps = b.stackup.gaps

    def target(sheet, links):
        net = Thermal(
            m,
            gaps,
            h=p["h"],
            substrate=m.active,
            junctions=s.junctions,
            sinks=s.sinks,
            sheet=sheet,
            links=links,
        )
        T, J, _, _, state = s._steady(net)
        assert state["converged"]
        return T.max() if ref is None else J[s.refs.index(ref)]

    eps = 1.0e-6
    for k in range(2):
        j, i = np.unravel_index(np.nanargmax(f.additions()[k]), m.active.shape)
        dx = np.zeros_like(th.g)
        dx[k, j, i] = th.g_cu[k] * eps
        actual = (target(th.g - dx, []) - target(th.g + dx, [])) / (2 * eps)
        assert actual == pytest.approx(
            f.copper_K_mm2[k, j, i] * m.pitch**2, rel=2e-4, abs=1.0e-6
        )
    j, i = np.unravel_index(np.nanargmax(f.barrel_K), m.active.shape)
    G = mat.K_CU * mat.barrel_area_mm2(0.3, mat.VIA_PLATING_MM) * 1.0e-3 / gaps[0]

    def linked(step):
        return target(th.g, [((0, j, i), (1, j, i), G * step)])

    assert (linked(-eps) - linked(eps)) / (2 * eps) == pytest.approx(
        f.barrel_K[j, i], rel=2e-4
    )


def test_switch_and_unstable_states():
    b, p = fixture()
    s = Scene(b, {}, p)
    assert any(mask.any() for _, _, mask in frontiers(s, {}, p["cells"], []))
    p["cells"][0]["sw"] = "return"
    assert not list(frontiers(s, {}, p["cells"], []))
    with pytest.raises(ValueError):
        sensitivity(s, ref="missing")
    s.s[0] = 1.0
    with pytest.raises(ValueError, match="stable"):
        sensitivity(s)
    s.s.fill(0)
    s.p.fill(0)
    s.q.fill(0)
    with pytest.raises(ValueError, match="excitation"):
        sensitivity(s)


def test_ranked_seeds_are_connected_and_deduplicated():
    from haslam.stage.thermal_opportunity import rooted
    from haslam.stage.thermal_sensitivity import ranked_patches

    b, plan = fixture()
    s = Scene(b, {}, plan)
    old = rooted(s.grid, "F.Cu", "return")
    trials = list(ranked_patches(s, {}, plan["cells"], [], ref="a", areas=(4.0,)))
    assert trials
    for net, layer, _, poly, score in trials:
        assert score > 0 and layer == "F.Cu" and net == "return"
        assert poly.intersection(old).area > 0
        assert poly.difference(old).area == pytest.approx(4.0, abs=0.1)
    assert len({s.grid.cells_in(g).tobytes() for _, _, _, g, _ in trials}) == len(
        trials
    )


@pytest.mark.parametrize("amps", [0.25, 1.0, 1.75])
def test_finite_sheet_against_full_solve(amps):
    from haslam.stage.thermal_sensitivity import PatchModel

    board, p = fixture()
    p["injection"] = {"a.1": amps, "b.1": -amps}
    p["parts"]["a"]["W"] *= 2
    board.outline = [board.outline[0] - box(2, 3, 3, 4)]
    s = Scene(board, {}, p, pitch=0.25)
    field = sensitivity(s, ref="a", finite=True)
    assert all(np.isnan(x[:, ~s.grid.active]).all() for x in field.finite)
    k, j, i = np.unravel_index(np.nanargmax(field.additions()), field.occupied.shape)
    m = s.grid
    x = m.x0 + i * m.pitch
    y = m.y0 + j * m.pitch
    poly = box(x, y, x + m.pitch, y + m.pitch)
    expected = (
        field.target_C - s.solve((m.names[k], poly))["packages"]["a"]["junction_C"]
    )
    assert abs(field.finite[-1][k, j, i] - expected) < abs(
        field.additions()[k, j, i] * m.pitch**2 - expected
    )
    model = PatchModel(s, ref="a")
    for g in (poly, box(2, 3, 6, 6), box(0, 0, 1, 1)):
        actual = field.target_C - s.solve(("F.Cu", g))["packages"]["a"]["junction_C"]
        assert model.gain("F.Cu", g, rings=100) == pytest.approx(actual, abs=2e-6)
    assert model.gain("F.Cu", box(-2, -2, -1, -1)) == 0
    with pytest.raises(ValueError):
        model.gain("F.Cu", poly, rings=0)


def test_pose_and_sources_require_new_snapshot():
    from haslam.stage.thermal_sensitivity import PatchModel, finite_patches

    b, p = fixture()
    g = box(2, 3, 4, 5)

    def fresh():
        return Scene(b, {}, p, pitch=0.25)

    old = PatchModel(fresh(), ref="a")
    gain = old.gain("F.Cu", g)
    b.footprints[0].x += 0.25
    b.footprints[0].pads[0].x += 0.25
    moved = PatchModel(fresh(), ref="a")
    assert not np.isclose(moved.gain("F.Cu", g), gain)
    p["parts"]["a"]["W"] *= 2
    assert PatchModel(fresh(), ref="a").target_C > moved.target_C
    assert old.gain("F.Cu", g) == pytest.approx(gain)
    rows = finite_patches(fresh(), {}, p["cells"], [], ref="a", seeds=2)
    assert rows and all(row[-1] > 0 for row in rows)
    assert rows == sorted(rows, key=lambda row: -row[-1])
    p["cells"][0]["sw"] = "return"
    assert not finite_patches(fresh(), {}, p["cells"], [])


def test_mesh_reversal_and_missing_evidence():
    from copy import deepcopy

    from haslam.stage.thermal import summarize
    from haslam.stage.thermal_sensitivity import mesh_evidence

    b, p = fixture()
    pairs = []
    for pitch, gain in ((0.5, 0.35), (0.25, -0.15)):
        s = Scene(b, {}, p, pitch=pitch)
        before = summarize(s, s.solve())
        after = deepcopy(before)
        after["packages"]["a"]["junction_C"] -= gain
        pairs.append((before, after))
    assert mesh_evidence(pairs, ref="a")["order"] == "reversal"
    assert mesh_evidence(pairs)["order"] == "unresolved"
    with pytest.raises(ValueError):
        mesh_evidence(pairs[:1])
    with pytest.raises(ValueError):
        mesh_evidence(reversed(pairs))
    after["energy_residual_W"] = 1.0
    with pytest.raises(ValueError):
        mesh_evidence(pairs)


def test_stale_or_singular_response_rejected():
    from types import SimpleNamespace

    from haslam.stage.thermal_sensitivity import PatchModel

    b, p = fixture()
    scene = Scene(b, {}, p)
    f = sensitivity(scene, ref="a")
    r = SimpleNamespace(
        target_C=f.target_C,
        target_slope_K_A=1.0,
        residual_slope_V=0.0,
        extra_sheet_K_mm2=np.ones_like(f.rise_K),
    )
    with pytest.raises(ValueError, match="slope"):
        PatchModel(scene, ref="a", response=r)
    r.residual_slope_V = 5.0
    with pytest.raises(ValueError, match="field"):
        PatchModel(scene, ref="a", response=r)


def test_signed_exchange_counts_lost_spreading():
    from haslam.stage.thermal_sensitivity import PatchModel

    board, plan = fixture()
    first = box(1, 3, 6, 7)
    second = box(5, 3, 9, 7)

    def scene(poly):
        return Scene(board, {"return": {"B.Cu": [poly]}}, plan, pitch=0.25)

    before, after = scene(first), scene(second)
    model = PatchModel(before, ref="a")
    expected = model.target_C - after.solve()["packages"]["a"]["junction_C"]
    gain = model.gain("B.Cu", second - first, removed=first - second, rings=100)
    assert gain == pytest.approx(expected, abs=2e-6)
    assert gain < model.gain("B.Cu", second - first, rings=100)


def test_union_exchange_on_raster_boundary():
    from haslam.stage.thermal_sensitivity import PatchModel

    b, p = fixture()

    def metal(edge):
        return box(0, 0, 6, edge).union(box(0, edge + 0.5, 6, 6))

    def scene(shape):
        return Scene(b, {"return": {"B.Cu": [shape]}}, p, pitch=0.2)

    old, new = metal(2), metal(3)
    model = PatchModel(scene(old), ref="a")
    expected = model.target_C - scene(new).solve()["packages"]["a"]["junction_C"]
    assert model.gain("B.Cu", new, removed=old, rings=120) == pytest.approx(
        expected, abs=1e-7
    )
