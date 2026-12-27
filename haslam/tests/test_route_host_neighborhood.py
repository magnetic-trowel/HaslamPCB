# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

from shapely import LineString, box

from haslam.route import host_close as h, host_neighborhood as neighborhood


def pad(net):
    return NS(kind="pad", net=net, layers=["F.Cu"], geom=box(0, 0, 1, 1))


def wire(net, x, key, locked=False):
    return NS(kind="track", net=net, locked=locked, uuid=key, r=.1,
              geom=LineString([(x, 0), (x, 2)]))


def test_reopen_only_eligible_nearby_copper_by_pair_clearance():
    wires = [wire("B", 1.41, "branch"), wire("B", 3, "remote"), wire("B", 1.5, "fixed", True),
             wire("C", 2.1, "signal"), wire("D", 1.45, "unrelated"), wire("A", 1.25, "own")]
    space = NS(pads=[pad("A")] + [pad("B")]*3 + [pad("C")]*2, items={"F.Cu": wires},
               width_limits=lambda *_: (.1, .2, .4), via_size=lambda _: (.6, .3),
               need=lambda t, *_: .6 if t.net == "C" else .2)
    assert neighborhood.pairs(space, {"A"}, {"A", "B", "C"}) == [
        ("A", "C", None), ("A", "B", ["branch"])]
    space.need = lambda *_: .2
    assert neighborhood.pairs(space, {"A"}, {"C"}) == []
    space.items = {"B.Cu": wires}
    assert not neighborhood.pairs(space, {"A"}, {"B"})


def test_no_pair_attempt_on_initially_closed_nets(tmp_path, monkeypatch):
    def unexpected(*args):
        raise AssertionError("attempted untouched route")
    monkeypatch.setattr(neighborhood, "challenge", unexpected)
    trials = [(dict(accepted=True, before={"A": 2}, after={"A": 1}), tmp_path)]
    h.reopen_neighbor(trials, tmp_path/"src", tmp_path/"trial", 1)
    assert len(trials) == 1


def test_optional_neighborhood_failure_does_not_discard_parent(tmp_path, monkeypatch):
    def blocked(*args):
        raise ValueError("incomplete refill")
    monkeypatch.setattr(neighborhood, "challenge", blocked)
    trials = [(dict(accepted=True, before={"A": 1, "B": 1}, after={"A": 1}), tmp_path)]
    h.reopen_neighbor(trials, tmp_path/"src", tmp_path/"trial", 1)
    assert trials[0][0]["accepted"]
    assert not trials[1][0]["accepted"] and "incomplete refill" in trials[1][0]["reason"]
