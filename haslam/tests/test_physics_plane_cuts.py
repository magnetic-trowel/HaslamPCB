# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.plane_cuts: the DC cost of holes in a plane, on a bar whose resistance is known."""
import pytest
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
