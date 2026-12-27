# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry of the pad, clearance web, layer and zone drive thermal risk."""
import json
from types import SimpleNamespace as NS

import shapely as sh
from shapely.geometry import shape

from haslam.route import thermal_access as access


def rect(x, y, w, h):
    return [[list(sh.box(x-w/2, y-h/2, x+w/2, y+h/2).exterior.coords)]]


def fixture():
    layer = "F.Cu"
    pad = dict(ref="R1", number="2", net="GND", uuid="p1", pos=(5, 5),
               attr="smd", orient=0., layers=[layer], poly=rect(5, 5, 1, 1),
               zone_connection="inherited", conn_by_layer={layer: rect(5, 5, 1, 1)})
    zone = dict(name="fill", net="GND", layers=[layer], priority=0, clearance=.5,
                pad_connection="thermal", min_thickness=.25, spoke_width=.5,
                thermal_gap=.5, rings=rect(5, 5, 10, 10))
    board = NS(tracks=[], vias=[], zones=[NS(uuid="fill-id", name="fill", layers=[layer],
                                            net="GND", connect="thermal")],
               outline=[sh.box(0, 0, 10, 10)])
    info = dict(copper=[layer, "In1.Cu", "B.Cu"], pads=[pad], zones=[zone], nets={},
                netclasses={"Default": dict(clearance=.15)},
                settings=dict(min_resolved_spokes=2, min_clearance=.15, hole_clearance=.2))
    return board, info


def track(uid, start, end, layer="F.Cu", net="V"):
    return NS(net=net, layer=layer, width=.2, start=start, end=end, mid=None, uuid=uid)


def test_reserve_only_attainable_contested_lands():
    b, info = fixture()
    assert not access.reservations(access.assess(b, info=info))["requested"]
    b.tracks = [track("top", (4, 3.8), (6, 3.8))]
    row, = access.assess(b, info=info)
    assert row["available"] == 3
    assert access.reservations([row, row])["requested"] == ["p1"]
    skip = access.reservations([dict(row, unknown=True), dict(row, solid_alternative=True),
                                dict(row, available=1)])
    assert skip["requested"] == [] and skip["unknown"] == 1
    assert len(skip["constrained"]) == 1


def test_actual_traffic_cuts_three_exits_but_other_layer_does_not():
    b, info = fixture()
    b.tracks = [track("top", (4, 3.8), (6, 3.8)),
                track("bottom", (4, 6.2), (6, 6.2)),
                track("left", (3.8, 4), (3.8, 6)),
                track("right", (6.2, 4), (6.2, 6), "B.Cu")]
    row, = access.assess(b, info=info)
    assert json.loads(json.dumps(row))["zone_uuid"] == "fill-id"
    assert row["available"] == 1 and row["required"] == 2
    assert row["spoke_risk"] and row["insufficient"] and not row["unknown"]
    clear, = [d for d in row["directions"] if d["clear"]]
    assert clear["angle_deg"] == 0
    assert shape(clear["reservation"]).contains(shape(clear["geometry"]))
    assert {o["uuid"] for d in row["directions"] for o in d["blockers"]} == {"top", "bottom", "left"}
    b.tracks[3].layer = "F.Cu"
    row, = access.assess(b, info=info)
    assert row["available"] == 0 and row["insufficient"] and not row["spoke_risk"]


def test_via_span_holes_foreign_priority_and_cutout():
    b, info = fixture()
    b.vias = [NS(x=6.2, y=5., size=.5, drill=.3, layers=["In1.Cu","B.Cu"], net="V", uuid="v")]
    z = info["zones"][0]
    z["rings"][0].append(rect(5., 3.9, .5, .5)[0][0])
    info["zones"].append(dict(z, priority=1, net="V", rings=rect(3.8, 5., .5, .5)))
    row, = access.assess(b, info=info, nets={"GND"})
    assert row["available"] == 2
    b.vias[0].layers = ["F.Cu", "In1.Cu"]
    row, = access.assess(b, info=info)
    assert row["available"] == 1
    assert {o["kind"] for d in row["directions"] for o in d["blockers"]} >= {"boundary", "Zone", "Via"}
    info["zones"][1]["priority"] = -1
    row, = access.assess(b, info=info)
    assert row["available"] == 2
    assert not access.assess(b, info=info, nets={"other"})


def test_angle_pad_overrides_and_zone_connection_mode():
    b, info = fixture()
    p = info["pads"][0]
    p.update(orient=22.5, spoke_angle=45, thermal_gap=.32, spoke_width=.28)
    info["settings"]["min_resolved_spokes"] = 3
    row, = access.assess(b, info=info)
    assert row["required"] == 3 and row["available"] == 4
    d = row["directions"][0]
    assert (d["angle_deg"], d["gap_mm"], d["width_mm"]) == (67.5, .32, .28)
    b.zones[0].connect = "thru_hole_only"
    assert not access.assess(b, info=info)
    p.update(attr="pth")
    assert access.assess(b, info=info)
    p.update(zone_connection="full")
    assert not access.assess(b, info=info)


def test_zone_fills_and_padclearance_rules():
    b, info = fixture()
    pad = info["pads"][0]
    info["pads"].append(dict(pad, uuid="other", net="V", pos=(7., 5.),
                             own_clearance={"F.Cu": 1.}, poly=rect(7., 5., .2, .2)))
    info["zones"].append(dict(rule_area=True, no_fills=True, layers=["F.Cu"], rings=rect(3.8, 5., .3, .3)))
    info["zones"].append(dict(info["zones"][0], name="solid", priority=1, pad_connection="full"))
    row, = access.assess(b, info=info)
    assert row["available"] == 2 and row["solid_alternative"]
    assert {o["kind"] for d in row["directions"] for o in d["blockers"]} == {"Keepout", "Pad"}


def test_custom_land_with_origin_outside_copper_reports_unknown():
    b, info = fixture()
    info["pads"][0]["pos"] = (7, 6)
    row, = access.assess(b, info=info)
    assert row["unknown"] and not row["insufficient"] and not row["spoke_risk"]
