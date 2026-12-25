# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.plane_cuts: the DC cost of holes in a plane, on a bar whose resistance is known."""
import pytest
from shapely import affinity
from shapely.geometry import Polygon, box

from haslam import materials
from haslam.board.model import Board, Footprint, Pad, Stackup, Zone
from haslam.physics import plane_cuts as P

BAR = box(0, 0, 40, 10)
SQUARE = materials.RHO_CU_OHM_MM / 0.035       # ohm per square of 35 um copper


def board():
    def part(ref, x):
        return Footprint(uuid=ref, ref=ref, lib_id="", value="", x=x, y=5.0, rot=0.0, side="F", locked=False, pads=[
            Pad(number="1", net="V", kind="smd", shape="rect", size=(1.0, 10.0), lx=0.0, ly=0.0, lrot=0.0, x=x, y=5.0,
            layers=["F.Cu"])])
    st = Stackup(copper=["F.Cu", "B.Cu"], cu_thickness=[0.035] * 2, gaps=[1.5], er=[4.3])
    zone = Zone(uuid="z", name="", net="V", layers=["F.Cu"], outline=BAR)
    return Board(path="", version=0, footprints=[part("J1", 0.5), part("U1", 39.5)], outline=[BAR], zones=[zone], stackup=st)


def row(fill, amps=2.0):
    return P.analyze(board(), fills={"V": {"F.Cu": [fill]}}, injections={"J1.1": amps, "U1.1": -amps})["V"]


def test_a_solid_bar_has_its_sheet_resistance_and_no_added_drop():
    r = row(BAR)
    assert r["R_mohm"] == pytest.approx(1e3 * SQUARE * 38 / 10, rel=0.03)
    assert r["holes"]["added_mV"] == pytest.approx(0, abs=1e-6)


def test_a_neck_costs_volts_and_a_slot_along_the_current_almost_none():
    # antipads merged across the bar but for 0.5 mm at each edge, against the same slot along the current
    neck, along = row(BAR.difference(box(19.5, 0.5, 20.5, 9.5))), row(BAR.difference(box(15.5, 4.5, 24.5, 5.5)))
    # at least the two 0.5 mm necks in parallel, 1 mm long, less the metal they replace
    floor = 1e3 * SQUARE * (1.0 - 0.1) * 2.0
    assert neck["holes"]["added_mV"] > floor
    assert along["holes"]["added_mV"] < 0.15 * neck["holes"]["added_mV"]
    # one source, one load: the largest rise is the mean
    assert neck["holes"]["added_mV"] == pytest.approx(neck["holes"]["mean_mV"], rel=1e-3)
    assert neck["holes"]["added_mohm"] == pytest.approx(neck["holes"]["added_mV"] / 2.0, rel=1e-3)


def test_a_cut_open_at_the_edge_shows_only_against_the_outline():
    r = row(BAR.difference(box(19.5, -1, 20.5, 9)))
    assert r["holes"]["added_mV"] == pytest.approx(0, abs=1e-6) and r["outline"]["added_mV"] > 1.0


def test_copper_that_does_not_close_is_reported_open():
    assert row(BAR.difference(box(19.5, -1, 20.5, 11)))["open"]


INJ = {"J1.1": 2.0, "U1.1": -2.0}


def slot(width, angle, offset, end=9.0):
    """The bar with a slot 8.5 mm long; 0.3 mm is a 0.1 mm track with 0.1 mm clearance."""
    s = box(20 + offset - width / 2, 0.5, 20 + offset + width / 2, end)
    return BAR.difference(affinity.rotate(s, angle, origin=(20 + offset, 5)))


def fine_raster_mw(fill):
    """Loss (mW) by haslam.em's raster at 0.05 mm: another network, fine enough for these slots."""
    from haslam.em.kicad import BoardMesh
    from haslam.em.solve import potentials
    m = BoardMesh(None, (-2, -2, 42, 12), 0.05, nsub=1, b=board(), fills={"V": {"F.Cu": [fill]}}, nets=["V"])
    V, _ = potentials(m.m, {m.pad(t): a for t, a in INJ.items()}, 0.0, read=list(INJ))
    return 1e3 * sum(INJ[t] * V[t].real for t in INJ)


@pytest.mark.parametrize("angle", (0, 30))
def test_a_narrow_slot_costs_the_same_wherever_it_falls_on_the_grid(angle):
    def mw(fill):
        return 1e3 * P.solve(board(), "V", {"F.Cu": [fill]}, INJ, P.PITCH_MM)[1]
    solid, fine_solid = mw(BAR), fine_raster_mw(BAR)
    fine = fine_raster_mw(slot(0.3, angle, 0.0)) - fine_solid
    got = [mw(slot(0.3, angle, 0.025 * k)) - solid for k in range(10)]
    assert max(got) < 1.03 * min(got)
    assert got == pytest.approx([fine] * 10, rel=0.05)


@pytest.mark.parametrize("width", (0.01, 0.1, 0.3))
def test_a_cut_right_through_is_open_wherever_it_falls_on_the_grid(width):
    for k in range(6):
        x = 19.5 + 0.045 * k
        assert row(BAR.difference(box(x, -1, x + width, 11)))["open"]


def test_layers_joined_by_vias_share_the_current():
    from haslam.board.model import Via
    b = board()
    b.zones[0].layers.append("B.Cu")
    one = P.solve(b, "V", {"F.Cu": [BAR]}, INJ, P.PITCH_MM)[1]
    b.vias = [Via(uuid=f"{x}{y}", x=x, y=y, size=0.6, drill=0.3, layers=["F.Cu", "B.Cu"], net="V")
              for x in (2, 38) for y in range(1, 10)]
    two = P.solve(b, "V", {"F.Cu": [BAR], "B.Cu": [BAR]}, INJ, P.PITCH_MM)[1]
    assert 0.5 * one < two < 0.62 * one


def seam(*pts, nm=1):
    """A slit along pts whose lips lie nm apart, on KiCad's 1 nm grid."""
    w = nm * 1e-6
    return Polygon([*pts, *[(x + w, y + w) for x, y in reversed(pts)]])


def test_a_seam_in_a_fill_is_no_cut():
    # KiCad's fill of one zone may hold such a slit, 135 mm long on one board: across the bar but for 1 mm here
    across = BAR.difference(seam((20, -0.1), (20.000003, 9)))
    assert across.area < BAR.area and across.length > BAR.length + 17
    a, b = row(across), row(BAR)
    assert a["P_mW"] == pytest.approx(b["P_mW"], rel=1e-4)
    # a hole that a seam joins to the edge is still a hole to fill
    hole = box(19, 3, 21, 8)
    joined, plain = row(BAR.difference(hole).difference(seam((20, -0.1), (20.000003, 4)))), row(BAR.difference(hole))
    assert plain["holes"]["added_mW"] > 0.5
    assert joined["holes"]["added_mW"] == pytest.approx(plain["holes"]["added_mW"], rel=1e-3)


@pytest.mark.parametrize("width, end", ((0.3, 9.0), (0.31, 8.93), (1.03, 8.93)))
def test_closing_seams_leaves_real_slots_open(width, end):
    """Also slots whose width and end fall inside a cell; each against the raster at 0.05 mm."""
    mw = [1e3 * P.solve(board(), "V", {"F.Cu": [f]}, INJ, P.PITCH_MM)[1]
          for f in (BAR, *(slot(width, 0, o, end) for o in (0.0, 0.04, 0.09)))]
    fine = fine_raster_mw(slot(width, 0, 0.0, end)) - fine_raster_mw(BAR)
    assert [m - mw[0] for m in mw[1:]] == pytest.approx([fine] * 3, rel=0.05)
