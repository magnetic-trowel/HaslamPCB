# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite-volume thermal support at real boundaries. No editor or file I/O."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
from shapely import Polygon, box

from haslam.em import thermal as TH
from haslam.em.kicad import BoardMesh
from haslam.excite import heat
from haslam.place.legalize import hole_shape


def board(shape, pitch=1., metal=None, track=None, holes=()):
    stackup = NS(copper=["F.Cu", "B.Cu"], cu_thickness=[.035, .035], gaps=[1.5])
    b = NS(outline=[shape], stackup=stackup, footprints=list(holes), vias=[],
           tracks=[track] if track else [])
    fills = {} if metal is None else {"GND": {"B.Cu": [metal]}}
    return BoardMesh("", (0, 0, 6, 6), pitch, b=b, fills=fills, topology=None)


parametrize = pytest.mark.parametrize


@parametrize("pitch", [1., .5, .25])
def test_oblique_thermal_edge_conserves_area_and_heat_at_each_pitch(pitch):
    shape = Polygon([(.63, .3), (5.1, .3), (4.57, 5.4), (1.2, 5.4)])
    bm = board(shape, pitch, shape.buffer(-.015))
    cells = heat.substrate_cells(bm)
    th = TH.Thermal(bm.m, [1.5], h=10., substrate=cells)
    assert th.face_area_m2.sum() == pytest.approx(shape.area * 1e-6, rel=1e-12)
    # Both external faces receive the same flux. The exact solution is uniform, even on slivers.
    q = np.broadcast_to(100. * th.face_area_m2, th.shape)
    assert np.allclose(th.solve(q)[:, cells.active], 10., rtol=1e-9)
    assert np.allclose(th.variant(h=25.).solve(q)[:, cells.active], 4., rtol=1e-9)
    # Heat only those metal cells that the old mask would discard. Independently sum the
    # two surface flows and the through-laminate flow to check *each* layer's balance.
    edge = (bm.m.lab[1] >= 0) & ~heat._substrate_mask(bm.m, bm.b)
    assert edge.any()
    q = np.zeros(th.shape)
    q[1, edge] = .001 / edge.sum()
    t = th.solve(q)
    outward = 10. * (th.face_area_m2 * t).sum(axis=(1, 2))
    up = TH.K_FR4 / .0015 * ((t[1] - t[0]) * th.face_area_m2).sum()
    assert outward[0] == pytest.approx(up, rel=1e-9)
    assert outward[1] + up == pytest.approx(.001, rel=1e-9)


def test_npth_conserves_annular_support_and_rejects_copper_in_bore():
    pad = NS(kind="np_thru_hole", drill=1.4, slot=None, lx=0., ly=0., lrot=0., layers=[])
    hole = NS(x=2.5, y=2.5, rot=0., side="F", pads=[pad])
    shape = box(0, 0, 6, 6)
    bm = board(shape, .5, holes=[hole])
    cells = heat.substrate_cells(bm)
    assert cells.area.sum() * .25 == pytest.approx(shape.area - hole_shape(pad).area)
    with pytest.raises(TH.LaminateError):
        heat.substrate_cells(board(shape, .5, box(2.9, 2., 5., 3.), holes=[hole]))


def test_tangent_hole_tips_share_a_real_edge_neighbour():
    # Leftmost point x=2 falls on a grid line. Both tips in that cell share the
    # adjacent intact cell at x=1 along nonzero edge lengths.
    pad = NS(kind="np_thru_hole", drill=2., slot=None, lx=0., ly=0., lrot=0., layers=[])
    hole = NS(x=3., y=2.5, rot=0., side="F", pads=[pad])
    cells = heat.substrate_cells(board(box(0, 0, 6, 6), holes=[hole]))
    assert 0 < cells.area[2, 2] < 1
    assert cells.aperture["x"][2, 1] == pytest.approx(1.)


def test_slot_has_no_lateral_heat_bridge_and_subcell_split_requires_refinement():
    shape = box(0, 0, 6, 6).difference(box(2.9, -1, 3.1, 7))
    bm = board(shape)
    cells = heat.substrate_cells(bm)
    assert cells.active.all() and not cells.aperture["x"][:, 2].any()
    th = TH.Thermal(bm.m, [1.5], substrate=cells)
    q = np.zeros(th.shape)
    q[0, 2, 2] = .0001
    assert not th.solve(q)[:, :, 3:].any()
    with pytest.raises(TH.LaminateError, match="disconnected"):
        heat.substrate_cells(board(box(0, 0, 6, 6).difference(box(2.3, -1, 2.7, 7))))


def test_supported_filament_and_invalid_geometry_are_distinct():
    shape = box(.6, 0, 6, 6)
    track = NS(start=(.8, .5), end=(.8, 5.5), net="X", layer="B.Cu", width=.2)
    assert np.allclose(heat.substrate_cells(board(shape, track=track)).area[:, 0], .4)
    track.width = .5  # centre inside, actual copper runs over the edge
    with pytest.raises(TH.LaminateError, match="outside"):
        heat.substrate_cells(board(shape, track=track))
    with pytest.raises(TH.LaminateError):
        heat.substrate_cells(board(box(2., 0, 6, 6), metal=box(0, 0, 1, 4)))


@parametrize("width", [.4, 2.4])
def test_full_edge_cell_still_checks_physical_track_width(width):
    shape = box(1., 0, 6, 6)

    def filament(margin):
        x = 1. + width / 2 + margin
        t = NS(start=(x, 1.5), end=(x, 4.5), net="X", layer="B.Cu", width=width)
        return board(shape, track=t)

    assert heat.substrate_cells(filament(.01)).area.sum() == 30.
    with pytest.raises(TH.LaminateError, match="outside"):
        heat.substrate_cells(filament(-.1))


def test_dissipating_part_requires_contact_even_at_later_corners():
    data = [(None, {"U1": .1, "U2": 0.}, {}, {}), (None, {"U2": 1.e-12}, {}, {})]
    pads = {"U1": [(0, 2, 3)], "U2": []}
    assert heat._heated_parts(data[:1], pads) == ["U1"]
    with pytest.raises(TH.LaminateError, match="U2"):
        heat._heated_parts(data, pads)
    pads["U2"] = [(1, 3, 4)]
    assert heat._heated_parts(data, pads) == ["U1", "U2"]


def test_sustained_current_never_discards_an_unresolved_source_or_return(monkeypatch):
    from haslam.excite import dc

    def injections(plan, cv, lost):
        lost.extend(cv.get("lost", []))
        return cv["pattern"]

    monkeypatch.setattr(dc, "injections", injections)
    plan = NS(piece={})
    ok = {"pattern": {"A": 1., "B": -1., "idle": 0.}}
    terminals = {"A": [(0, 1, 2)], "B": [(1, 2, 3)], "unresolved": []}
    assert heat._sustained_injections(plan, [ok], terminals) == [{"A": 1., "B": -1.}]
    for issue, pattern in [
        ("C", {"pattern": {"C": 1., "unresolved": -1.}}),  # perfectly balanced but both contacts missing
        ("no pad", {"pattern": {}, "lost": [("sense", .1)]}),
        ("left on", {"pattern": {"A": 1., "B": -.99}}),
        ("nonfinite", {"pattern": {"A": np.nan}}),
    ]:
        with pytest.raises(TH.LaminateError, match=f"corner 1: .*{issue}"):
            heat._sustained_injections(plan, [ok, pattern], terminals)


def test_aligned_legacy_equivalence_and_reject_unmapped_sources():
    bm = board(box(1, 1, 6, 6))
    cells = heat.substrate_cells(bm)
    th = TH.Thermal(bm.m, [1.5], substrate=cells)
    legacy = TH.Thermal(bm.m, [1.5], substrate=heat._substrate_mask(bm.m, bm.b))
    assert (th.A - legacy.A).nnz == 0
    q = np.zeros(th.shape)
    q[0, 0, 0] = 1.e-30
    with pytest.raises(TH.LaminateError, match="outside"):
        th.solve(q)
    with pytest.raises(TH.LaminateError, match="outside"):
        heat.etc_solve(th, q * 0., q, 1.)
