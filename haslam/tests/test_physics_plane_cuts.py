# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.plane_cuts: the DC cost of holes in a plane, on a bar whose resistance is known."""
import pytest
from shapely import affinity
from shapely.geometry import box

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


def slot(width, angle, offset):
    """The bar with a slot 8.5 mm long; 0.3 mm is a 0.1 mm track with 0.1 mm clearance."""
    s = box(20 + offset - width / 2, 0.5, 20 + offset + width / 2, 9.0)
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
