# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.module.plan on synthetic boards: slots matched by nets and fit, poses, vias, copper frames."""
import math
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import LineString, Point, box

from haslam import module as M
from haslam.board import transform as T


def pad(num, net, lx, ly, w=0.5, h=0.5):
    return NS(number=num, net=net, lx=lx, ly=ly, size=(w, h), lrot=0.0,
              kind="smd", shape="rect", offset=None, rratio=0.0, drill=None)


def fp(ref, pads, x=0.0, y=0.0, rot=0.0, side="F"):
    return NS(ref=ref, uuid="u-" + ref, x=x, y=y, rot=rot, side=side, pads=pads)


def board(*fps):
    return NS(footprints=list(fps))


def ic(side="F"):
    # an anchor with three role pins: VIN (1), GND (2), OUT (3)
    return fp("U1", [pad("1", "VIN_NET", -1, 0), pad("2", "GND", 0, 0), pad("3", "OUT_NET", 1, 0)], 10, 20, 0, side)


def cap(ref, a, b, pitch=2.0):
    return fp(ref, [pad("1", a, -pitch / 2, 0), pad("2", b, pitch / 2, 0)], 50, 50)


MOD = dict(schema=M.SCHEMA, anchor=dict(pins={"1": "VIN", "2": "PGND", "3": "OUT"}),
           slots=[dict(pads=[dict(net="VIN", x=-3.0, y=2.0), dict(net="PGND", x=-3.0, y=4.0)])],
           copper=[dict(layer="F.Cu", net="VIN", outline=[[-4, 1], [-2, 1], [-2, 3], [-4, 3]])],
           vias=[dict(x=-3.0, y=2.0, net="PGND"), dict(x=-3.0, y=4.0, net="PGND"), dict(x=3.0, y=3.0, net="PGND")])


def placed(p, f):
    x, y, r, s = p["moves"][f.uuid]
    return {q.number: T.to_board(q.lx, q.ly, x, y, r, s) for q in f.pads}


def test_a_slot_takes_the_part_with_its_nets_and_lands_each_pad_on_its_point():
    u, c = ic(), cap("C1", "VIN_NET", "GND")
    p = M.plan(board(u, c, cap("C2", "OUT_NET", "GND")), MOD, "U1")
    assert [s["ref"] for s in p["slots"]] == ["C1"] and not p["unmatched"]
    got = placed(p, c)
    # the slot is vertical in the anchor frame: the part is turned 90 degrees, VIN pad at (7, 22), GND at (7, 24)
    assert got["1"] == pytest.approx((7.0, 22.0), abs=1e-6) and got["2"] == pytest.approx((7.0, 24.0), abs=1e-6)
    assert p["slots"][0]["rms_mm"] < 1e-6
    assert set(p["refs"]) == {"U1", "C1"}


def test_another_package_does_not_fill_a_slot():
    # same nets, pad pitch 3.4 mm against the slot's 2.0: rms 0.7 mm > fit_tol
    p = M.plan(board(ic(), cap("C1", "VIN_NET", "GND", pitch=3.4)), MOD, "U1")
    assert not p["slots"] and p["unmatched"][0]["slot"] == 0


def test_a_via_on_another_nets_pad_is_dropped_and_one_on_its_own_net_kept():
    p = M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), MOD, "U1")
    # (-3, 2) is on C1's VIN pad: dropped; (-3, 4) is on its GND pad: kept; (3, 3) is clear: kept
    q = M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), MOD, "U1", vias_on_copper=False)
    xy = sorted((round(v["x"], 3), round(v["y"], 3)) for v in q["vias"])
    assert xy == [(7.0, 24.0), (13.0, 23.0)] and q["vias_dropped"] == 1


def test_by_default_a_via_off_the_modules_copper_of_its_net_is_dropped():
    gnd = dict(layer="F.Cu", net="PGND", outline=[[-4, 3.5], [-2, 3.5], [-2, 4.5], [-4, 4.5]])
    mod = dict(MOD, copper=MOD["copper"] + [gnd])
    p = M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), mod, "U1")
    # (-3, 4) lies on the PGND piece: kept; (3, 3) is on no PGND copper: dropped; (-3, 2) on VIN copper: dropped
    assert [(round(v["x"], 3), round(v["y"], 3)) for v in p["vias"]] == [(7.0, 24.0)] and p["vias_dropped"] == 2
    assert all(v["net"] == "GND" for v in p["vias"])


def test_copper_follows_the_anchor_pose_and_side():
    p = M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), MOD, "U1", at=(0.0, 0.0, 90.0))
    z = p["zones"][0]
    assert z["net"] == "VIN_NET" and z["layer"] == "F.Cu"
    assert z["outline"][0] == pytest.approx(T.to_board(-4, 1, 0, 0, 90, "F"))
    pb = M.plan(board(ic(side="B"), cap("C1", "VIN_NET", "GND")), MOD, "U1")
    assert pb["zones"][0]["layer"] == "B.Cu"


def test_a_role_without_a_net_on_the_anchor_leaves_its_slot_empty():
    mod = dict(MOD, slots=[dict(pads=[dict(net="NOPE", x=0, y=3), dict(net="PGND", x=0, y=5)])])
    p = M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), mod, "U1")
    assert p["unmatched"] and "no net" in p["unmatched"][0]["why"]


def test_load_checks_the_schema(tmp_path):
    f = tmp_path / "m.json"
    f.write_text('{"schema": "other"}')
    with pytest.raises(ValueError):
        M.load(f)


def test_keepouts_cover_the_modules_copper_but_not_the_held_parts():
    from shapely.geometry import Point, Polygon
    p = M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), MOD, "U1")
    kos = [Polygon(k["outline"]) for k in p["keepouts"]]
    assert kos and all(not k.interiors for k in kos)
    # C1's VIN pad at (7, 22) lies on the VIN copper but is held: outside every keep-out; the copper's far corner is in
    assert not any(k.contains(Point(7.0, 22.0)) for k in kos)
    assert any(k.contains(Point(6.1, 21.1)) for k in kos)


def test_a_slot_takes_the_part_it_names_before_another_that_fits():
    """Two capacitors of one package on the same nets fit a slot equally; the slot's own reference decides (they need
    not be the same value). Without it the first on the board won."""
    u = ic()
    mod = dict(MOD, slots=[dict(MOD["slots"][0], ref="C7")])
    p = M.plan(board(u, cap("C1", "VIN_NET", "GND"), cap("C7", "VIN_NET", "GND")), mod, "U1")
    assert [s["ref"] for s in p["slots"]] == ["C7"]
    p = M.plan(board(u, cap("C1", "VIN_NET", "GND"), cap("C7", "VIN_NET", "GND")), MOD, "U1")
    assert [s["ref"] for s in p["slots"]] == ["C1"]                     # no name: as before


def test_tracks_follow_the_anchor_and_keep_the_via_they_end_on():
    # a jumper of the reference layout: a ground via off the module's ground copper, joined by a back-layer track
    mod = dict(MOD, tracks=[dict(net="PGND", layer="B.Cu", width=0.25, a=[3.0, 3.0], b=[5.0, 3.0]),
                            dict(net="NOPE", layer="B.Cu", width=0.25, a=[0.0, 0.0], b=[1.0, 0.0])])
    p = M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), mod, "U1")
    (t,) = p["tracks"]                                   # a role with no net on this board writes nothing
    assert t["net"] == "GND" and t["layer"] == "B.Cu" and t["width"] == 0.25
    assert t["a"] == pytest.approx([13.0, 23.0]) and t["b"] == pytest.approx([15.0, 23.0])
    # the via at (3, 3) is on no ground copper of the module, but the track ends on it: kept (without the track it is
    # dropped: test_by_default_a_via_off_the_modules_copper_of_its_net_is_dropped)
    assert (13.0, 23.0) in [(round(v["x"], 3), round(v["y"], 3)) for v in p["vias"]]
    assert M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), MOD, "U1")["tracks"] == []
    # on the back side the layers swap with the anchor; a track off the board is not written
    pb = M.plan(board(ic(side="B"), cap("C1", "VIN_NET", "GND")), mod, "U1")
    assert pb["tracks"][0]["layer"] == "F.Cu"
    from shapely.geometry import box
    assert M.plan(board(ic(), cap("C1", "VIN_NET", "GND")), mod, "U1", inside=box(0, 0, 14, 40))["tracks"] == []


def test_an_internal_nets_lane_is_held_with_the_stage_and_an_exit_lane_is_not():
    """A bootstrap net joined inside the stage (escapes.internal) was reserved as a lane and left to the router,
    which left it open; it is laid with the held copper. A lane of a net that leaves the stage stays a reservation."""
    u = fp("U1", [pad("1", "VIN_NET", -1, 0), pad("2", "GND", 0, 0), pad("3", "OUT_NET", 1, 0), pad("4", "BOOT", 0, 1)],
           10, 20, 0)
    c = cap("C1", "VIN_NET", "GND")
    mod = dict(MOD, knobs={"_escapes": {"internal": ["BOOT"]}},
               lanes={"tracks": [dict(net="BOOT", layer="F.Cu", width=0.2, a=[0.0, 1.0], b=[0.0, 2.0]),
                                 dict(net="OUT_NET", layer="F.Cu", width=0.2, a=[1.0, 0.0], b=[2.0, 0.0])]})
    p = M.plan(board(u, c), mod, "U1")
    assert [(t["net"], t["width"]) for t in p["tracks"]] == [("BOOT", 0.2)]
    assert p["tracks"][0]["a"] == list(T.to_board(0.0, 1.0, 10, 20, 0, "F"))


def test_a_part_with_netless_mechanical_pads_still_fills_its_slot():
    """An inductor footprint with two unnumbered mechanical pads (olimex L1) has four pads against its slot's two
    netted ones: the slot counts only pads on a net, so the part fills it."""
    u, c = ic(), cap("C1", "VIN_NET", "GND")
    c.pads += [pad("", "", -1.0, 1.0), pad("", "", 1.0, 1.0)]
    p = M.plan(board(u, c), MOD, "U1")
    assert [s["ref"] for s in p["slots"]] == ["C1"] and not p["unmatched"]


def test_an_internal_lane_that_changes_layer_keeps_its_via():
    """A bootstrap lane from B.Cu to F.Cu through its own via (lanes.vias): the via is held with the tracks, or the
    lane is two pieces (murex: every hold refused, its bootstrap net one item more open)."""
    u = fp("U1", [pad("1", "VIN_NET", -1, 0), pad("2", "GND", 0, 0), pad("3", "OUT_NET", 1, 0), pad("4", "BOOT", 0, 1)],
           10, 20, 0)
    c = cap("C1", "VIN_NET", "GND")
    mod = dict(MOD, knobs={"_escapes": {"internal": ["BOOT"]}},
               lanes={"tracks": [dict(net="BOOT", layer="B.Cu", width=0.2, a=[0.0, 1.0], b=[0.0, 2.0]),
                                 dict(net="BOOT", layer="F.Cu", width=0.2, a=[0.0, 2.0], b=[0.0, 3.0])],
                      "vias": [dict(net="BOOT", x=0.0, y=2.0, size=0.6, drill=0.3)]})
    p = M.plan(board(u, c), mod, "U1")
    boot = [v for v in p["vias"] if v["net"] == "BOOT"]
    assert len(boot) == 1 and (boot[0]["x"], boot[0]["y"]) == T.to_board(0.0, 2.0, 10, 20, 0, "F")


def _fb_board(fb_outside=True):
    """U1 with VIN and GND pads the module's VIN pour covers, and an FB pad between them whose net goes to R1 (not
    held) when fb_outside."""
    from place_terms_fixtures import board, fp
    u1 = fp("U1", "IC", [("1", "VIN", -1.0, 0.0, 0.5, 0.5), ("2", "GND", 1.0, 0.0, 0.5, 0.5),
                         ("3", "FB", 0.0, 0.0, 0.3, 0.3)], 20.0, 15.0)
    fps = [u1] + ([fp("R1", "R", [("1", "FB", 0.0, 0.0, 0.5, 0.5)], 35.0, 15.0)] if fb_outside else [])
    b = board(fps, size=(40.0, 30.0), layers=2, planes=())
    for f in b.footprints:
        for p in f.pads:
            p.x, p.y = f.x + p.lx, f.y - p.ly
    return b


def _fb_module():
    return dict(schema="haslam.module/1", source=dict(cell="cell:buck:U1"), anchor=dict(ref="U1", pins={"1": "vin",
                "2": "gnd"}), slots=[], vias=[],
                copper=[dict(layer="F.Cu", net="vin", outline=[[-3, -3], [3, -3], [3, 3], [-3, 3]])])


def test_a_held_pad_of_a_net_the_module_does_not_carry_gets_a_way_out_of_the_held_copper():
    """hugglesfox sludge: the held stage's pours sealed its controller's FB pin in (the gap left was narrower than
    the board's minimum track plus clearance), the router could not leave the pin and the held board was not
    clean. A lane of the net's width plus clearance is cut, the least copper way out, clear of the other nets' pads."""
    import math
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from shapely.geometry import Point
    from haslam.module import plan
    b = _fb_board()
    p = plan(b, _fb_module(), "U1")
    assert [(e["net"], e["pad"], e["layer"]) for e in p["exits"]] == [("FB", "U1.3", "F.Cu")]
    assert 0 < p["exits"][0]["cut_mm2"] < 3.0                  # a strip, not the pour
    fb = [t for t in p["tracks"] if t["net"] == "FB"]
    assert fb and fb[0]["a"] == [20.0, 15.0] and {t["width"] for t in fb} == {0.15}   # laid from the pad, held
    from haslam.module import _exits
    zones = [dict(layer="F.Cu", net="VIN", outline=[[17, 12], [23, 12], [23, 18], [17, 18]], holes=[])]
    held_pads = [(q.net, Point(20.0 + q.lx, 15.0).buffer(q.size[0] / 2).envelope) for q in b.footprints[0].pads]
    cut, exits, _sealed = _exits(b, zones, {"uuid-U1": (20.0, 15.0, 0.0, "F")}, held_pads, None)
    lane = exits[0]["lane"]
    after = unary_union([Polygon(z["outline"], z["holes"]) for z in cut])
    assert lane.contains(Point(20.0, 15.0)) and not lane.difference(Polygon(zones[0]["outline"])).is_empty
    assert after.intersection(lane).area < 1e-9 and after.area > 36.0 - 3.0
    h = 0.15 / 2 + 0.15                                        # track_min / 2 + clearance of the fixture's rules
    assert all(lane.distance(g) > 0.15 for net, g in held_pads if net != "FB")   # clear of the other nets' pads
    # a pad already free of the held copper, or a net only held parts carry, gets nothing
    assert plan(_fb_board(fb_outside=False), _fb_module(), "U1")["exits"] == []
    m = _fb_module()
    m["copper"][0]["outline"] = [[-3, -3], [-0.4, -3], [-0.4, 3], [-3, 3]]
    assert plan(b, m, "U1")["exits"] == []


def test_a_net_only_held_parts_carry_is_joined_through_the_held_copper():
    """jrsteensen absis: the bootstrap capacitor and its controller were both held, the menu's module did not join
    BST and the held pour lay between the two pads: the stage left BST open and was dropped. A lane is cut from the
    capacitor's pad to the controller's and the net's track held along it, unless a module track already joins it."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from place_terms_fixtures import board, fp
    from haslam.module import _exits
    u1 = fp("U1", "IC", [("1", "VIN", -1.0, 0.0, 0.5, 0.5), ("2", "BST", 0.0, 0.0, 0.3, 0.3)], 20.0, 15.0)
    c1 = fp("C1", "C", [("1", "BST", 0.0, 0.0, 0.5, 0.5), ("2", "SW", 1.0, 0.0, 0.5, 0.5)], 24.0, 15.0)
    b = board([u1, c1], size=(40.0, 30.0), layers=2, planes=())
    moves = {"uuid-U1": (20.0, 15.0, 0.0, "F"), "uuid-C1": (24.0, 15.0, 0.0, "F")}
    held_pads = [(q.net, Point(x + q.lx, 15.0).buffer(q.size[0] / 2).envelope)
                 for f, x in ((u1, 20.0), (c1, 24.0)) for q in f.pads]
    pour = [dict(layer="F.Cu", net="VIN", outline=[[16, 11], [23.5, 11], [23.5, 19], [16, 19]], holes=[])]
    cut, exits, _sealed = _exits(b, pour, moves, held_pads, None)
    assert [(e["net"], e["layer"]) for e in exits] == [("BST", "F.Cu")]
    lane, after = exits[0]["lane"], unary_union([Polygon(z["outline"], z["holes"]) for z in cut])
    ends = [Point(exits[0]["path"][0]), Point(exits[0]["path"][-1])]
    assert {round(e.x) for e in ends} == {20, 24} and after.intersection(lane).area < 1e-9
    assert _exits(b, pour, moves, held_pads, None, linked={"BST"})[1] == []     # a module track joins it already


def test_a_poured_net_another_nets_pour_boxes_in_gets_one_way_out_through_it():
    """fabiansteiner openvalve: a half bridge's switch node had its own held pour, so no lane was cut for it, and the
    held ground pour around it left its connector pin no way in. One lane is cut through the other net's pour only
    (its own pour is its way); a pour with a free way out needs none."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from place_terms_fixtures import board, fp
    from haslam.module import _exits
    u1 = fp("U1", "IC", [("1", "SW", 0.0, 0.0, 0.5, 0.5), ("2", "GND", 2.0, 0.0, 0.5, 0.5)], 20.0, 15.0)
    j1 = fp("J1", "J", [("1", "SW", 0.0, 0.0, 1.0, 1.0)], 35.0, 15.0)
    b = board([u1, j1], size=(40.0, 30.0), layers=2, planes=())
    moves = {"uuid-U1": (20.0, 15.0, 0.0, "F")}
    held_pads = [(q.net, Point(20.0 + q.lx, 15.0).buffer(q.size[0] / 2).envelope) for q in u1.pads]
    sw = dict(layer="F.Cu", net="SW", outline=[[19, 14], [21, 14], [21, 16], [19, 16]], holes=[])
    ring = dict(layer="F.Cu", net="GND", outline=[[16, 11], [26, 11], [26, 19], [16, 19]],
                holes=[[[18.6, 13.6], [21.4, 13.6], [21.4, 16.4], [18.6, 16.4]]])
    cut, exits, _sealed = _exits(b, [sw, ring], moves, held_pads, None)
    assert [(e["net"], e["pad"]) for e in exits] == [("SW", "U1.1")]
    gnd = unary_union([Polygon(z["outline"], z["holes"]) for z in cut if z["net"] == "GND"])
    own = unary_union([Polygon(z["outline"], z["holes"]) for z in cut if z["net"] == "SW"])
    assert gnd.intersection(exits[0]["lane"]).area < 1e-9                       # cut out of the ground pour
    assert own.area == Polygon(sw["outline"]).area                               # its own pour is whole
    open_ring = dict(ring, outline=[[16, 11], [26, 11], [26, 13], [16, 13]], holes=[])   # nothing between it and out
    assert _exits(b, [sw, open_ring], moves, held_pads, None)[1] == []


def test_two_nets_lanes_out_of_one_pour_keep_their_clearance_from_each_other():
    """fabiansteiner openvalve: the lanes of two neighbouring pins were each cut as if alone and their held tracks ran
    into each other (clearance errors on the placed board: every hold refused). A lane already laid blocks the
    others on its layer by the larger of the two nets' clearances."""
    from shapely.geometry import LineString, Point
    from place_terms_fixtures import board, fp
    from haslam.module import _exits
    from haslam.stage.copper import net_clearance
    u1 = fp("U1", "IC", [("1", "A", 0.0, 0.0, 0.3, 0.3), ("2", "B", 0.65, 0.0, 0.3, 0.3)], 20.0, 15.0)
    j1 = fp("J1", "J", [("1", "A", 0.0, 0.0, 1.0, 1.0), ("2", "B", 0.0, 2.54, 1.0, 1.0)], 35.0, 15.0)
    b = board([u1, j1], size=(40.0, 30.0), layers=2, planes=())
    moves = {"uuid-U1": (20.0, 15.0, 0.0, "F")}
    held_pads = [(q.net, Point(20.0 + q.lx, 15.0).buffer(q.size[0] / 2).envelope) for q in u1.pads]
    # a ground pour round both pins, thin (0.2 mm) only under a notch wide enough for one lane: both would take it
    ring = dict(layer="F.Cu", net="GND",
                outline=[[16, 11], [20.0, 11], [20.0, 14.4], [20.6, 14.4], [20.6, 11], [26, 11], [26, 19], [16, 19]],
                holes=[[[19.6, 14.6], [21.05, 14.6], [21.05, 15.4], [19.6, 15.4]]])
    _cut, exits, _sealed = _exits(b, [ring], moves, held_pads, None)
    assert sorted(e["net"] for e in exits) == ["A", "B"]
    a, bb = (LineString(e["path"]).buffer(e["width"] / 2) for e in sorted(exits, key=lambda e: e["net"]))
    need = max(net_clearance(b, n, 0.0) for n in ("A", "B"))
    assert a.distance(bb) >= need - 1e-6


def test_a_net_the_lanes_before_it_strand_is_laid_first():
    """fabiansteiner openvalve: the lane laid first took the switch node's only way out and the node was left with
    none. A stranded net is laid first and the order that strands the fewest nets is kept: here A, which has a
    second (longer) way, gives the shared corridor to B, which has no other."""
    from shapely.geometry import Point, box
    from shapely.ops import unary_union
    from place_terms_fixtures import board, fp
    from haslam.module import _exits
    u1 = fp("U1", "IC", [("1", "A", 0.0, 0.0, 0.3, 0.3), ("2", "B", 1.0, 0.0, 0.3, 0.3)], 20.0, 15.0)
    j1 = fp("J1", "J", [("1", "A", 0.0, 0.0, 1.0, 1.0), ("2", "B", 0.0, 2.54, 1.0, 1.0)], 35.0, 25.0)
    b = board([u1, j1], size=(40.0, 30.0), layers=2, planes=())
    moves = {"uuid-U1": (20.0, 15.0, 0.0, "F")}
    held_pads = [(q.net, Point(20.0 + q.lx, 15.0).buffer(q.size[0] / 2).envelope) for q in u1.pads]
    pour = dict(layer="F.Cu", net="GND", outline=[[10, 9], [26, 9], [26, 17], [10, 17]],
                holes=[[[19.5, 14.6], [21.5, 14.6], [21.5, 15.4], [19.5, 15.4]]])
    # where a lane may run: round the pins, one corridor up between them (room for one lane), one left from A
    inside = unary_union([box(19.4, 14.7, 21.6, 15.3), box(20.3, 7.0, 20.7, 15.0), box(8.0, 14.7, 19.6, 15.3)])
    _cut, exits, _sealed = _exits(b, [pour], moves, held_pads, inside)
    assert sorted(e["net"] for e in exits) == ["A", "B"]
    a = next(e for e in exits if e["net"] == "A")
    assert min(x for x, _y in a["path"]) < 15.0                                  # A takes the way left


def _boxed(layers=2, planes=(), kind="smd", pads=(("1", "VIN", -2.0, 0.0, 0.5, 0.5), ("2", "FB", 0.0, 0.0, 0.5, 0.5))):
    from place_terms_fixtures import board, fp
    u1 = fp("U1", "IC", list(pads), 20.0, 15.0)
    r1 = fp("R1", "R", [("1", "FB", 0.0, 0.0, 0.5, 0.5)], 35.0, 15.0)
    b = board([u1, r1], size=(40.0, 30.0), layers=layers, planes=planes)
    if kind == "thru_hole":
        for q in u1.pads:
            q.kind, q.drill, q.layers = kind, 0.3, list(b.stackup.copper)
    return b


def _pour(layer, net="VIN"):
    return dict(layer=layer, net=net, outline=[[-4, -4], [4, -4], [4, 4], [-4, 4]])


def _mod(copper, vias=(), pins=None):
    return dict(schema="haslam.module/1", source=dict(cell="c"), anchor=dict(ref="U1", pins=pins or {"1": "VIN"}),
                slots=[], vias=list(vias), copper=copper)


def test_a_through_hole_pad_free_on_another_layer_gets_no_lane():
    """The layers without held copper were left out before looking for a way, so the free layer was never seen and the
    pour on the other one was cut."""
    from haslam.module import plan
    b = _boxed(kind="thru_hole")
    assert plan(b, _mod([_pour("F.Cu")]), "U1")["exits"] == []
    assert [e["net"] for e in plan(b, _mod([_pour("F.Cu"), _pour("B.Cu")]), "U1")["exits"]] == ["FB"]   # boxed on both
    # an inner layer that is another net's plane is no way out; one no zone covers is
    both = _mod([_pour("F.Cu"), _pour("B.Cu")])
    planes = (("GND", "In1.Cu"), ("GND", "In2.Cu"))
    assert len(plan(_boxed(4, planes, "thru_hole"), both, "U1")["exits"]) == 1
    assert plan(_boxed(4, planes[:1], "thru_hole"), both, "U1")["exits"] == []


def test_a_net_between_a_boxed_pad_and_a_through_hole_pad_still_gets_its_lane():
    """Only held parts carry BST: its through-hole pad is free on the back, its SMD pad is boxed in, so the pair still
    needs the lane, whichever pad comes first."""
    from place_terms_fixtures import board, fp
    from haslam.module import _exits
    for flip in (False, True):
        u1 = fp("U1", "IC", [("1", "BST", 0.0, 0.0, 0.3, 0.3)], 18.0, 15.0)
        c1 = fp("C1", "C", [("1", "BST", 0.0, 0.0, 0.5, 0.5)], 22.0, 15.0)
        c1.pads[0].kind, c1.pads[0].drill, c1.pads[0].layers = "thru_hole", 0.3, ["F.Cu", "B.Cu"]
        b = board([c1, u1] if flip else [u1, c1], size=(40.0, 30.0), layers=2, planes=())
        moves = {"uuid-U1": (18.0, 15.0, 0.0, "F"), "uuid-C1": (22.0, 15.0, 0.0, "F")}
        pour = [dict(layer="F.Cu", net="VIN", outline=[[16, 11], [24, 11], [24, 19], [16, 19]], holes=[])]
        held = [("BST", Point(18.0, 15.0).buffer(0.15)), ("BST", Point(22.0, 15.0).buffer(0.25))]
        assert [(e["net"], e["layer"]) for e in _exits(b, pour, moves, held, None)[1]] == [("BST", "F.Cu")]


def _ringed(layers, planes, vias, ring_back=False):
    pads = (("1", "GND", 0.0, 0.0, 0.5, 0.5), ("2", "VIN", 2.5, 0.0, 0.5, 0.5))
    from place_terms_fixtures import board, fp
    b = board([fp("U1", "IC", list(pads), 20.0, 15.0),
               fp("J1", "J", [("1", "GND", 0, 0, 1, 1), ("2", "VIN", 0, 3, 1, 1)], 35.0, 15.0)],
              size=(40.0, 30.0), layers=layers, planes=planes)
    sq = [[-1.2, -1.2], [1.2, -1.2], [1.2, 1.2], [-1.2, 1.2]]
    hole = [[-1.4, -1.4], [1.4, -1.4], [1.4, 1.4], [-1.4, 1.4]]
    cu = [dict(layer="F.Cu", net="GND", outline=sq), dict(_pour("F.Cu"), holes=[hole])]
    if ring_back:
        cu.append(dict(_pour("B.Cu"), holes=[hole]))
    return b, _mod(cu, vias, pins={"1": "GND", "2": "VIN"})


def test_a_pour_its_own_via_joins_to_the_plane_gets_no_lane():
    """The usual four-layer converter: the ground pour inside the input pour reaches the ground plane through the module's
    own vias. A lane cut the input pour, hot-loop copper, for a way it already had."""
    from haslam.module import plan
    via = [dict(net="GND", x=0.0, y=0.8, size=0.5, drill=0.3)]
    gnd = (("GND", "In1.Cu"),)
    p = plan(*_ringed(4, gnd, via), "U1")
    assert p["exits"] == [] and len(p["vias"]) == 1
    assert len([z for z in p["zones"] if z["net"] == "VIN"]) == 1
    assert plan(*_ringed(2, (), via), "U1")["exits"] == []                # the back is open: the router goes on from there
    assert [e["net"] for e in plan(*_ringed(4, gnd, ()), "U1")["exits"]] == ["GND"]       # no via: boxed in
    assert [e["net"] for e in plan(*_ringed(2, (), via, ring_back=True), "U1")["exits"]] == ["GND"]   # no way there either


def test_a_lane_goes_round_the_modules_vias_and_drops_one_only_without_another_way():
    """A via the lane's shortest way would cross is hot-loop copper: the lane goes round it. Only a pad with no other way
    out takes the via's place."""
    from haslam.module import plan
    b = _boxed()
    m = _mod([_pour("F.Cu")])
    e = plan(b, m, "U1")
    path = [t for t in e["tracks"] if t["net"] == "FB"]
    (x, y) = path[-1]["b"]
    mid = ((x + 20.0) / 2, (y + 15.0) / 2)
    via = dict(net="VIN", x=T.to_local(*mid, 20.0, 15.0, 0.0, "F")[0], y=T.to_local(*mid, 20.0, 15.0, 0.0, "F")[1],
               size=0.5, drill=0.3)
    p = plan(b, _mod([_pour("F.Cu")], [via]), "U1")
    assert len(p["vias"]) == 1 and [x["net"] for x in p["exits"]] == ["FB"]
    r = 0.25 + 0.15 + 0.15 / 2                                             # via radius + clearance + half the track
    assert all(LineString([t["a"], t["b"]]).distance(Point(mid)) >= r - 1e-3 for t in p["tracks"] if t["net"] == "FB")
    fence = [dict(net="VIN", x=1.1 * math.cos(k * math.pi / 6), y=1.1 * math.sin(k * math.pi / 6), size=0.5, drill=0.3)
             for k in range(12)]
    p = plan(b, _mod([_pour("F.Cu")], fence), "U1")
    assert [x["net"] for x in p["exits"]] == ["FB"] and 0 < p["vias_dropped"] < 4


def test_module_pads_are_taken_in_their_real_shape():
    """A module via over a custom pad's copper beyond its anchor size was held on it."""
    from shapely.geometry import box
    from haslam.module import plan
    b = _boxed()
    fb = b.footprints[0].pads[1]
    via = [dict(net="VIN", x=1.2, y=0.0, size=0.5, drill=0.3)]
    assert plan(b, _mod([_pour("F.Cu")], via), "U1")["vias_dropped"] == 0
    fb.shape, fb.outline = "custom", box(-0.25, -0.25, 1.2, 0.25)
    assert plan(b, _mod([_pour("F.Cu")], via), "U1")["vias"] == []


def test_a_lane_keeps_clear_of_the_modules_own_tracks():
    """Only pads and other lanes blocked a lane: it ran across a held module track of another net on its layer."""
    from haslam.module import plan
    b, m = _boxed(), _mod([_pour("F.Cu")])
    fb = [t for t in plan(b, m, "U1")["tracks"] if t["net"] == "FB"]
    x, y = fb[-1]["b"]                                    # the way out is straight up or down: a track across it
    _u, v = T.to_local((x + 20.0) / 2, (y + 15.0) / 2, 20.0, 15.0, 0.0, "F")
    across = dict(net="VIN", layer="F.Cu", width=0.3, a=[-0.6, v], b=[0.6, v])
    p = plan(b, dict(m, tracks=[across]), "U1")
    held = [LineString([t["a"], t["b"]]) for t in p["tracks"] if t["net"] == "VIN"]
    lane = [LineString([t["a"], t["b"]]) for t in p["tracks"] if t["net"] == "FB"]
    assert lane and min(g.distance(h) for g in lane for h in held) >= 0.15 + 0.15 + 0.15 / 2 - 1e-3


@pytest.mark.parametrize("x", [20.0 + 0.0125 * k for k in range(12)])
def test_a_fine_pitch_pin_finds_its_way_wherever_the_raster_falls(x):
    """0.5 mm pitch, 0.25 mm pads, 0.2 mm clearance and track: 0.075 mm of room each side of the lane between the
    neighbours. The raster was laid from the held copper's corner, so the pin's own point rounded into a neighbour's
    clearance on some positions and the pin counted as having no way out."""
    from place_terms_fixtures import board, fp
    from haslam.module import _exits
    u1 = fp("U1", "IC", [("1", "SW", -0.5, 0.0, 0.25, 1.0), ("2", "FB", 0.0, 0.0, 0.25, 1.0),
                         ("3", "SW", 0.5, 0.0, 0.25, 1.0)], x, 15.0)
    b = board([u1, fp("R1", "R", [("1", "FB", 0.0, 0.0, 0.5, 0.5)], 35.0, 15.0)], size=(40.0, 30.0), layers=2, planes=())
    b.rules.clearance = b.rules.track_min = 0.2
    held = [(q.net, box(x + q.lx - 0.125, 14.5, x + q.lx + 0.125, 15.5)) for q in u1.pads]
    pour = [dict(layer="F.Cu", net="SW", outline=[[16.03, 11.07], [24, 11.07], [24, 19], [16.03, 19]], holes=[])]
    (e,) = _exits(b, pour, {"uuid-U1": (x, 15.0, 0.0, "F")}, held, None)[1]
    track = LineString(e["path"]).buffer(0.1)
    assert min(track.distance(g) for n, g in held if n == "SW") >= 0.2 - 1e-4


def test_a_paste_opening_is_no_pad_of_another_net():
    """A thermal pad's paste openings are pads without a copper layer and without a net: every via of the module under
    one was dropped as standing on another net's pad (a boost converter kept 4 of its 16)."""
    ep, paste = pad("9", "GND", 0.0, 0.0, 2.0, 2.0), pad("", "", 0.5, 0.5, 0.8, 0.8)
    ep.layers, paste.layers = ["F.Cu", "F.Mask"], ["F.Paste"]
    u = fp("U1", [ep, paste], x=10, y=20)
    mod = dict(anchor=dict(pins={"9": "gnd"}), slots=[], vias=[dict(net="gnd", x=0.5, y=0.5, size=0.5, drill=0.3)],
               copper=[dict(layer="F.Cu", net="gnd", outline=[[-1, -1], [1, -1], [1, 1], [-1, 1]])])
    p = M.plan(board(u), mod, "U1")
    assert len(p["vias"]) == 1 and p["vias_dropped"] == 0
    paste.layers = ["F.Cu"]                             # a bare copper pad there does take its place
    assert M.plan(board(u), mod, "U1")["vias"] == []


def test_a_way_out_that_needs_no_lane_is_kept_free_of_the_other_nets_lanes():
    """giovanniraseraf BUCK_EN, mcqn FB: a pin with a way out that crosses no held copper got no lane, the way was not
    remembered, and the next net's lane with its held track took it. Here A leaves by a corridor the pour leaves open and
    B, cut through the pour, would take the same corridor: it takes its longer way."""
    from shapely.geometry import Point, box
    from shapely.ops import unary_union
    from place_terms_fixtures import board, fp
    from haslam.module import _exits
    u1 = fp("U1", "IC", [("1", "A", 0.0, 0.0, 0.3, 0.3), ("2", "B", 1.0, 0.0, 0.3, 0.3)], 20.0, 15.0)
    j1 = fp("J1", "J", [("1", "A", 0.0, 0.0, 1.0, 1.0), ("2", "B", 0.0, 2.54, 1.0, 1.0)], 35.0, 25.0)
    b = board([u1, j1], size=(40.0, 30.0), layers=2, planes=())
    moves = {"uuid-U1": (20.0, 15.0, 0.0, "F")}
    held_pads = [(q.net, Point(20.0 + q.lx, 15.0).buffer(q.size[0] / 2).envelope) for q in u1.pads]
    # the pour is open round A and up the corridor at x = 20.5; B's pin stands in the pour
    pour = dict(layer="F.Cu", net="GND", holes=[], outline=[
        [10, 9], [20.0, 9], [20.0, 14.4], [19.6, 14.4], [19.6, 15.4], [20.75, 15.4], [20.75, 14.4], [21.0, 14.4], [21.0, 9],
        [30, 9], [30, 17], [10, 17]])
    # where a lane may run: round the pins, the corridor (room for one track), and right from B
    inside = unary_union([box(19.4, 14.7, 21.6, 15.3), box(20.3, 7.0, 20.7, 15.0), box(21.0, 14.7, 32.0, 15.3)])
    _cut, exits, sealed = _exits(b, [pour], moves, held_pads, inside)
    assert [e["net"] for e in exits] == ["B"] and sealed == []
    assert max(x for x, _y in exits[0]["path"]) > 30.0                           # B takes the way A does not need


def test_a_net_left_without_a_way_out_is_reported():
    """A pad fenced in by other nets' held pads got no lane and nothing said so: the plan names its net."""
    import math
    from haslam.module import plan
    ring = [(str(3 + k), "VIN", 0.55 * math.cos(k * math.pi / 4), 0.55 * math.sin(k * math.pi / 4), 0.3, 0.3)
            for k in range(8)]
    b = _boxed(pads=[("1", "VIN", -2.0, 0.0, 0.5, 0.5), ("2", "FB", 0.0, 0.0, 0.3, 0.3)] + ring)
    p = plan(b, _mod([_pour("F.Cu")]), "U1")
    assert p["exits"] == [] and p["sealed"] == ["FB"]
    assert plan(_boxed(), _mod([_pour("F.Cu")]), "U1")["sealed"] == []


def test_a_paste_opening_over_a_pin_does_not_take_its_lane():
    """olimex U1: a paste opening overlaps the FB pin; counted as another net's pad it left the pin no way out."""
    from haslam.module import plan
    b = _boxed(pads=(("1", "VIN", -2.0, 0.0, 0.5, 0.5), ("2", "FB", 0.0, 0.0, 0.5, 0.5), ("", "", 0.2, 0.0, 0.6, 0.6)))
    b.footprints[0].pads[2].layers = ["F.Paste"]
    p = plan(b, _mod([_pour("F.Cu")]), "U1")
    assert [e["net"] for e in p["exits"]] == ["FB"] and p["sealed"] == []
