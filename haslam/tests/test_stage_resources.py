# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.resources: the stage's area per copper layer, via keep-outs on every layer, plane cuts, routing demand
of the board's other nets; on the synthetic buck of test_stage_library."""
import math
import os
import sys

from shapely.geometry import box

from haslam.board.model import Track, Via, Zone
from haslam.stage import ports as P
from haslam.stage import resources as RS

sys.path.insert(0, os.path.dirname(__file__))
from test_stage_library import buck, fp  # noqa: E402


def _via(uid, net, x, y):
    return Via(uuid=uid, net=net, x=x, y=y, size=0.6, drill=0.3, layers=["F.Cu", "B.Cu"])


def _board(extra_parts=()):
    b, cell = buck(extra=extra_parts)
    b.rules.hole_clearance = 0.25
    return b, cell


def test_via_takes_area_on_every_layer_and_cuts_other_nets_plane():
    b, cell = _board()
    vin = _via("v1", "VIN", 45.0, 30.0)          # away from the members' pads
    gnd = _via("v2", "GND", 50.0, 30.0)
    acc0 = RS.account(b, cell, [], [], [])
    acc = RS.account(b, cell, [], [], [vin, gnd])
    keep = math.pi * (0.3 + 0.2) ** 2           # pad radius + clearance (> drill radius + hole clearance)
    assert acc0["layers"]["B.Cu"]["taken_mm2"] == 0.0           # SMD members: nothing on the bottom
    assert abs(acc["layers"]["B.Cu"]["vias_mm2"] - 2 * keep) < 0.02 * keep
    assert abs(acc["layers"]["F.Cu"]["vias_mm2"] - 2 * keep) < 0.02 * keep
    # the VIN via cuts an antipad in the B.Cu GND plane; the GND via joins it
    cuts = {(c["layer"], c["net"]): c["mm2"] for c in acc["plane_cuts"]}
    assert abs(cuts[("B.Cu", "GND")] - keep) < 0.02 * keep
    assert acc["vias"] == dict(count=2, by_net={"VIN": 1, "GND": 1}, layer_passes=4)
    # both layers taken around each via: a region blocked on every layer
    assert abs(acc["crossings"]["blocked_all_layers_mm2"] - 2 * keep) < 0.02 * keep


def test_hole_clearance_wins_when_larger():
    b, cell = _board()
    b.rules.hole_clearance = 0.6
    acc = RS.account(b, cell, [], [], [_via("v1", "VIN", 45.0, 30.0)], pads=False)
    assert abs(acc["layers"]["B.Cu"]["vias_mm2"] - math.pi * (0.15 + 0.6) ** 2) < 0.03


def test_top_pour_without_vias_leaves_other_layers_free():
    b, cell = _board()
    z = Zone(uuid="s1", name="haslam-pst:cell:buck:U1:GND", net="GND", layers=["F.Cu"], outline=box(20, 10, 40, 30))
    acc = RS.account(b, cell, [z], [], [], pads=False)
    assert acc["layers"]["B.Cu"]["taken_mm2"] == 0.0
    assert abs(acc["layers"]["F.Cu"]["pours_mm2"] - box(20, 10, 40, 30).buffer(0.2).area) < 0.05
    assert acc["crossings"]["blocked_all_layers_mm2"] == 0.0


def _with_signal(y=20.0):
    """the buck plus a two-pad signal net SIG whose route must cross the stage (pads at x 5 and 55)."""
    two = [(1, "SIG", 0, 0, 0.6, 0.6, ""), (2, "", 1.0, 0, 0.6, 0.6, "")]
    return _board(extra_parts=[fp("R1", "R", two, 5.0, y), fp("R2", "R", two, 55.0, y)])


def test_demand_prices_area_where_other_nets_must_route():
    b, cell = _with_signal()
    from haslam.board.model import Net
    b.nets["SIG"] = Net(name="SIG", pads=[("R1", "1"), ("R2", "1")])
    d = RS.demand_of(b, cell)
    assert [n[0] for n in d.nets] == ["SIG"]           # stage power nets and stage-internal nets (BOOT, FB) left out
    rho = d.at(30.0, 20.0)
    assert rho > 0 and d.at(30.0, 35.0) == 0.0
    on = RS.account(b, cell, [], [], [_via("v", "VIN", 30.0, 20.0)], demand=d, pads=False)
    off = RS.account(b, cell, [], [], [_via("v", "VIN", 30.0, 35.0)], demand=d, pads=False)
    assert off["objective_mm2"] == 0.0
    from shapely.geometry import Point
    disk = Point(30.0, 20.0).buffer(0.5)
    # two layers, each taking the disk (rho over the part inside SIG's box), divided over the two layers
    assert abs(on["objective_mm2"] - rho * disk.intersection(d.nets[0][1]).area) < 1e-3
    assert on["objective_mm2"] > 0
    assert on["crossings"]["nets"] == 1 and on["crossings"]["length_mm"] > 0.9


def test_signal_over_plane_cut_is_reported():
    b, cell = _board()
    b.tracks.append(Track(uuid="t1", net="SIG", layer="F.Cu", width=0.2, start=(40.0, 30.0), end=(50.0, 30.0)))
    acc = RS.account(b, cell, [], [], [_via("v1", "VIN", 45.0, 30.0)], pads=False)
    c = [x for x in acc["plane_cuts"] if x["net"] == "GND"][0]
    assert abs(c["signal_over_cut_mm"] - 1.0) < 0.02     # the antipad's diameter


def test_trial_items_are_what_synthesis_added():
    b, cell = _board()
    import copy
    t = copy.deepcopy(b)
    t.vias.append(_via("new", "GND", 30.0, 20.0))
    t.zones.append(Zone(uuid="s1", name="haslam-pst:cell:buck:U1:SW", net="SW", layers=["F.Cu"], outline=box(1, 1, 2, 2)))
    z, tr, v = RS.stage_items_trial(t, b, cell)
    assert [x.uuid for x in v] == ["new"] and [x.uuid for x in z] == ["s1"] and tr == []


def test_port_frontier_and_feed_congestion():
    b, cell = _with_signal()
    d = RS.demand_of(b, cell)
    f = P.feed_congestion(d, (30.0, 35.0), 1.0, 0.2)
    assert f(30.0, 35.0) == 0.0
    assert f(30.0, 10.0) > 0.0                           # the feed crosses SIG's box
    curve = [(0.0, 0, 0, 0.1), (1.0, 0, 0, 0.2), (2.0, 0, 0, 0.3), (3.0, 0, 0, math.inf)]
    cong = {0.0: 5.0, 1.0: 1.0, 2.0: 2.0}
    fr = P.port_frontier([(s, s, 0, w) for s, _x, _y, w in curve], congestion=lambda x, y: cong.get(x, 0.0))
    assert [p[0] for p in fr] == [0.0, 1.0]              # 2.0 is dominated by 1.0; the forbidden point is out
    ch = P.negotiate({"vin": [(s, s, 0, w) for s, _x, _y, w in curve]}, {}, history={},
                     congestion={"vin": lambda x, y: cong.get(x, 0.0)})
    assert ch["vin"][0] == 0.0 and ch["vin"][5] == 5.0


def test_soft_spread_zone_is_not_stage_resource():
    from types import SimpleNamespace as NS
    from haslam.stage import resources as R
    z = lambda name: NS(name=name, uuid=name, net="GND", outline=None, layers=["F.Cu"])
    b = NS(zones=[z(f"{R.STAGE_ZONE_PREFIX}cell:buck:U1:GND"), z(f"{R.STAGE_ZONE_PREFIX}cell:buck:U1:spread")],
           tracks=[], vias=[])
    zones, _t, _v = R.stage_items_trial(b, NS(tracks=[], vias=[]), {"id": "cell:buck:U1"})
    assert [x.name for x in zones] == [f"{R.STAGE_ZONE_PREFIX}cell:buck:U1:GND"]
