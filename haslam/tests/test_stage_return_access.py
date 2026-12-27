# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Return construction needs real contacts, drill space and a shared plane."""
from types import SimpleNamespace as Obj

import shapely as sh

from circuit_fixtures import board, fp
from haslam.board.model import Keepout, Stackup
from haslam.route.critical_recheck import pad_poly
from haslam.stage import return_access


def fixture():
    def land(ref, x, y, rail):
        f = fp(ref, "test", "test", [("1", rail, "", "passive"), ("2", "RET", "", "passive")])
        for i, p in enumerate(f.pads):
            p.x, p.y = x, y - 2 + 2*i
            p.lx, p.ly = p.x, p.y
            p.layers = ["F.Cu"]
        return f
    b = board([land("A", 3, 5, "SW"), land("B", 12, 6, "BUS"), land("C", 8, 5, "FB")])
    b.outline = [sh.box(0, 0, 16, 10)]
    b.stackup = Stackup(["F.Cu", "B.Cu"], [.035, .035], [1.5], [4.])
    cells = [dict(roles=dict(controller=["A"], feedback=["C"]),
                  nets=dict(gnd="RET", vin="SRC", vout="BUS", sw="SW"), sensitive=["FB"])]
    return b, cells


def test_new_reference_two_surface_contacts_and_no_via_in_pad():
    b, cells = fixture()
    before = b.to_dict()
    zones, taps, report = return_access.propose(b, {}, cells, 0)
    assert before == b.to_dict()
    assert len(taps) == 2
    assert {r["pad"] for r in report["contacts"]} == {"A.2", "B.2"}
    plane, = [sh.Polygon(z["outline"], z["holes"]) for z in zones if z["layer"] == "B.Cu"]
    for tap in taps:
        disk = sh.Point(tap["x"], tap["y"]).buffer(tap["size"]/2)
        assert plane.covers(disk)
        assert not any(pad_poly(f, p).intersects(disk) for f in b.footprints for p in f.pads)
    _, _, broad = return_access.propose(b, {}, cells, 1)
    assert broad["net"] == "RET"


def test_plated_entry_can_anchor_a_sheet_without_another_drill():
    b, cells = fixture()
    p = b.footprints[1].pads[1]
    p.kind = "thru_hole"
    p.drill = .5
    p.layers = ["F.Cu", "B.Cu"]
    zones, taps, report = return_access.propose(b, {}, cells, 1)
    assert zones and len(taps) == 1
    assert report["direct"] == ["B.2"]


def test_parallel_taps_share_the_same_plane_and_preserve_spacing():
    b, cells = fixture()
    _, taps, report = return_access.propose(b, {}, cells, 1, parallel=True)
    assert len(taps) == 4
    assert sorted(item["pad"] for item in report["contacts"]) == ["A.2", "A.2", "B.2", "B.2"]
    points = [sh.Point(t["x"], t["y"]) for t in taps]
    assert min(a.distance(b) for a in points for b in points if a is not b) >= taps[0]["size"]+.2


def test_no_bridge_across_foreign_reference_or_via_keepout():
    b, cells = fixture()
    obstacle = sh.box(7, 0, 9, 10)
    assert return_access.propose(b, {"OTHER":{"B.Cu":[obstacle]}}, cells, 1)[:2] == ([], [])
    b.keepouts = [Keepout("test", "", ["F.Cu", "B.Cu"], b.outline[0], vias=True)]
    assert return_access.propose(b, {}, cells, 1)[:2] == ([], [])


def test_follow_uses_only_the_same_contiguous_return_under_a_blocked_pad():
    b, cells = fixture()
    fills = {"BUS":{"B.Cu":[sh.box(0, 0, 6.5, 10)]}}
    # The first contact is blocked even though another return stroke
    # exists nearby. No bridge may be inferred across the open gap.
    b.tracks = [Obj(start=(5., 5.), end=(10., 5.), width=.6, net="RET", layer="F.Cu")]
    assert return_access.propose(b, fills, cells, 1, follow=True)[:2] == ([], [])
    b.tracks[0].start = (3., 5.)
    assert return_access.propose(b, fills, cells, 1)[:2] == ([], [])
    _, taps, report = return_access.propose(b, fills, cells, 1, follow=True)
    assert len(taps) == 2
    assert {c["pad"] for c in report["contacts"] if c["along_return"]} == {"A.2"}
    assert all(t["x"] > 6.5 + t["size"]/2 for t in taps)


def test_existing_inner_plane_receives_taps_but_no_duplicate_plane():
    b, cells = fixture()
    b.stackup = Stackup(["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], [.035]*4, [.2, 1., .2], [4.]*3)
    fills = {"RET":{"In1.Cu":b.outline}}
    zones, taps, report = return_access.propose(b, fills, cells, 1)
    assert report["layer"] == "In1.Cu"
    assert len(taps) == 2
    assert {z["layer"] for z in zones} == {"F.Cu"}
    b.vias = [Obj(**tap, layers=["F.Cu", "B.Cu"]) for tap in taps]
    assert return_access.propose(b, fills, cells, 1)[:2] == ([], [])
