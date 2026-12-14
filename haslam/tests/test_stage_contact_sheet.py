# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.contact_sheet import ContactSheet
from shapely.geometry import box

from haslam import materials


def strip(h=0.125):
    return ContactSheet(
        box(0, 0, 4, 1),
        [box(0, 0, 1, 1), box(3, 0, 4, 1)],
        pitch_mm=h,
        thickness_mm=0.035,
    )


@pytest.mark.parametrize("specific", [1e-5, 5e-5, 2e-4])
def test_transfer_length(specific):
    sheet = materials.RHO_CU_OHM_MM / 0.035
    length = np.sqrt(specific / sheet)
    exact = sheet * (2 + 2 * length / np.tanh(1 / length))
    errors = [
        abs(strip(h).solve([[1, -1]], specific).total_W[0] / exact - 1)
        for h in [0.25, 0.125, 0.0625, 0.03125]
    ]
    assert np.all(np.diff(errors) < 0)
    assert errors[-1] < 0.0003


def test_energy_and_local_heat():
    heat = []

    def save(xy, w):
        assert xy.shape == (len(w), 2)
        assert (w >= 0).all()
        heat.append(w.sum(0))

    amps = np.array([[1, -1], [-2, 2], [0, 0]])
    r = np.array([1e-5, 2e-4])
    z = strip().solve(amps, r, deposit=save)
    np.testing.assert_allclose(z.contact_A, amps, atol=1e-9)
    np.testing.assert_allclose(z.total_W, np.sum(heat, axis=0))
    np.testing.assert_allclose(z.total_W, z.total_W[0] * np.array([1, 4, 0]))
    np.testing.assert_allclose(z.interface_W, r * z.rms_contact_A_mm2**2)
    assert (z.rms_contact_A_mm2[0] > 1).all()


@pytest.mark.parametrize("x", [1.5, 3.0, 6.0])
def test_physical_sharing(x):
    # Two 1 mm² contacts tied above the foil, one independent return.
    m = ContactSheet(
        box(0, 0, 10, 2),
        [box(t, 0.5, t + 1, 1.5) for t in [0.25, x, 8.5]],
        pitch_mm=0.1,
        thickness_mm=0.035,
    )
    shares = []
    for ratio in [1, 4, 20]:
        r = [5e-5, 5e-5 * ratio, 5e-5]
        z = m.solve([[3, -3]], r, groups=[0, 0, 1])
        shares.append(z.contact_A[0, 0] / 3)
        manual = m.solve([z.contact_A[0], [1.5, 1.5, -3], [3, 0, -3], [0, 3, -3]], r)
        assert abs(manual.volts[0, 0] - manual.volts[0, 1]) < 1e-10
        np.testing.assert_allclose(manual.total_W[0], z.total_W[0])
        np.testing.assert_allclose(manual.volts[2, 1], manual.volts[3, 0])
        assert (manual.total_W[1:] > z.total_W[0]).all()
    assert 0 < shares[0] < 0.12 and np.all(np.diff(shares) > 0)


@pytest.mark.parametrize(
    "a,r,g",
    [
        ([[1, 0]], 1, None),
        ([[1, -1]], 0, None),
        ([[1, -1]], np.nan, None),
        ([[1, -1]], 1, [0, 2]),
        ([[1, -1]], 1, [0, 0]),
        ([[1, -1]], 1, [1.0, 0.0]),
    ],
)
def test_invalid(a, r, g):
    with pytest.raises(ValueError):
        strip().solve(a, r, groups=g)


@pytest.mark.parametrize("x", [0.5, 3.1])
def test_invalid_masks(x):
    with pytest.raises(ValueError):
        ContactSheet(
            box(0, 0, 4, 1),
            [box(0, 0, 1, 1), box(x, 0, x + 1, 1)],
            pitch_mm=0.1,
            thickness_mm=0.035,
        )


def test_package_star():
    model = ContactSheet(
        box(0, 0, 10, 2),
        [box(t, 0.5, t + 1, 1.5) for t in [0.25, 6, 8.5]],
        pitch_mm=0.1,
        thickness_mm=0.035,
    )
    shares = []
    for lead in [0, 1e-4, 1e-3, 1e-2]:
        heat = []
        r = [lead, lead, 0]
        z = model.solve(
            [[3, -3]],
            5e-5,
            groups=[0, 0, 1],
            lead_ohm=r,
            deposit=lambda xy, w, heat=heat: heat.append(w.sum(0)),
        )
        shares.append(z.contact_A[0, 0] / 3)
        replay = model.solve(z.contact_A, 5e-5)
        np.testing.assert_allclose(
            replay.volts + z.contact_A * r, z.volts[:, [0, 0, 1]], atol=1e-10
        )
        np.testing.assert_allclose(z.board_W, np.sum(heat, axis=0))
        np.testing.assert_allclose(
            z.total_W, replay.total_W + np.sum(z.contact_A**2 * r, axis=1)
        )
    assert np.all(np.diff(shares) > 0)
    assert 0.45 < shares[-1] < 0.5
    with pytest.raises(ValueError):
        model.solve([[3, -3]], 5e-5, groups=[0, 0, 1], lead_ohm=-1)


def test_mesh_retains_void_below_original_clipping_grid():
    import shapely as sh
    from haslam.stage.contact_mesh import checked_mesh

    metal = box(0, 0, 4, 2) - box(1.2, 1, 2.7, 1 + 3e-8)
    tri, _, _ = checked_mesh(metal, 0.35)
    reconstructed = sh.coverage_union_all(sh.polygons(tri))
    assert len(reconstructed.interiors) == 1
    assert not reconstructed.covers(sh.Point(1.5, 1 + 1.5e-8))
    with pytest.raises(ValueError):
        checked_mesh(box(0, 0, 4, 2) - box(1.2, 1, 2.7, 1 + 3e-11), 0.35)
