# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace
import math
from types import SimpleNamespace

import pytest
from shapely.geometry import LineString, box

from haslam.stage import interface
from haslam.stage.paired_pose import Lane, check_exits, displacement, pairs, return_delta


def test_halfplanes():
    assert displacement([(1, 0, 2), (0, 1, 1)]) == (2, 1)
    assert displacement([(1, -1, 1), (1, 1, 1)]) == (1, 0)
    assert displacement([(1, 0, 1), (2, 0, 1)]) == (1, 0)
    assert displacement([(1, 0, 1), (-1, 0, 1)]) is None
    assert displacement([]) == (0, 0)


def fixture():
    part = SimpleNamespace(ref="C", uuid="movable", x=0., y=0., rot=0., side="F",
                           pads=[SimpleNamespace(net="return")])
    def lane(name, y):
        line = LineString([(-1., y), (1., y)])
        hard = [("pad", (part, SimpleNamespace(number="1")), .1, box(-.2, y+.3, .2, y+.4))]
        return Lane(name, "F.Cu", "fixed", {part.uuid: (0., 1., .31)},
                    line, line, .15, 1., .1, .4, hard, ())
    return [lane("a", -2), lane("b", 2)], {part.uuid: part}


def proposals(rays, members, maximum=math.inf, legal=lambda _: True, repeated=lambda _: False):
    return pairs(rays, members, legal, repeated, maximum,
                 {"return": {"F.Cu": [box(-1, -3, 1, 3)]}}, ["return"])


def test_joint_remeasure_and_history():
    rays, members = fixture()
    first, *others = proposals(rays, members)
    assert first.companion == "b"
    assert first.return_overlap_mm2 > 0
    assert all(s["after_mm"] > s["before_mm"] for s in first.sweeps)
    assert first.touched == ("a", "b", "return")
    assert members["movable"].y == 0
    assert proposals(rays, members, repeated=lambda move: move == first.proposed) == others
    assert not proposals(rays, members, legal=lambda _: False)
    assert not proposals(rays, members, maximum=.001)


def test_refuse_collision_source_motion_and_opposing_push():
    (a, b), members = fixture()
    for changed in [replace(b, net=a.net), replace(b, source="movable"), replace(b, layer="B.Cu"),
                    replace(b, ray=a.ray), replace(b, pushes={"movable": (0., -1., .3)})]:
        assert not proposals([a, changed], members)


def test_refill_preserves_other_ports(monkeypatch):
    ports = [{"net": net} for net in "abcd"]
    def verify(path, ports, fills):
        if fills:
            raise interface.WalledPorts(fills)
    monkeypatch.setattr(interface, "_verify_ports", verify)
    def run(blocked):
        return check_exits("old", ports, "abc", "new", ports, blocked, ["a", "b"])
    assert run("c") == ["c"]
    assert run("") == []
    with pytest.raises(interface.WalledPorts):
        run("b")
    with pytest.raises(interface.WalledPorts):
        run("d")
    with pytest.raises(ValueError, match="missing"):
        check_exits("old", ports, "", "new", ports, "", ["e"])


def test_removed_and_added_regions_do_not_cancel():
    old = {"g": {"F.Cu": [box(0, 0, 2, 1), box(1, 0, 2, 1)]}}
    new = {"g": {"F.Cu": [box(1, 0, 3, 1)]}}
    r, = return_delta(old, new, [{"gnd": "g"}]*2)
    assert (r["before_mm2"], r["removed_mm2"], r["added_mm2"]) == (2., 1., 1.)
