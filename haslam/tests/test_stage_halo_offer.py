# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import copy
import json
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon, box

from haslam.board.model import Zone
from haslam.stage import dispatch, halo_offer, integrate, shared, switching
from test_stage_integrate import _variant_board, _variant


def test_coverage_preserves_outline_cutouts_and_clearance():
    poly = box(0, 0, 5, 5).difference(box(1, 1, 2, 2))
    pad = box(4, 2, 6, 3)
    obstacle = box(6.4, 0, 7, 5)
    g = halo_offer._grow(poly, pad, 0.5, [(obstacle, 0.25)])
    assert g.covers(pad) and g.covers(poly) and g.distance(obstacle) >= 0.25
    assert len(g.interiors) == 1
    assert halo_offer._grow(poly, pad, 0.5, [(obstacle, 0.6)]) is None
    assert halo_offer._grow(poly, box(1, 1, 3, 3), 0.5, []) is None
    assert halo_offer._grow(poly, box(3, 3, 4, 4), 0.5, []) is None
    assert halo_offer._grow(poly, box(6, 6, 7, 7), 0.5, []) is None


def fixture():
    board = _variant_board(False)
    board.zones = [Zone("host", "host", "GND", ["F.Cu"], box(0, 0, 36, 24), clearance=0.45)]
    module = _variant("watts", .02, 1., 2.)
    module["tracks"] = []
    module["source"].update(engine="M19m", anchor="U1", trial=0)
    module["copper"][0].update(net="gnd", connect="solid", min_thickness=.1,
                                outline=[[-.3, -.5], [0, -.5], [0, .5], [-.3, .5]])
    return board, module


def test_fully_covered_pad_with_thin_edge_still_gets_printable_margin():
    b, m = fixture()
    m["copper"][0].update(outline=[[-.28, -.5], [.28, -.5], [.28, .5], [-.28, .5]])
    pad = box(-.25, -.25, .25, .25)
    assert Polygon(m["copper"][0]["outline"]).covers(pad)
    alt, changes = halo_offer.alternative(b, m)
    assert [c["reason"] for c in changes] == ["edge_margin"]
    assert Polygon(alt["copper"][0]["outline"]).covers(pad.buffer(.2))
    assert not halo_offer.alternative(b, alt)


def test_covered_pad_boxed_in_by_clearance_does_not_spawn_duplicate():
    poly = box(-1, -1, 1, 1)
    pad = box(-.5, -.5, .95, .5)
    assert halo_offer._grow(poly, pad, .3, [(box(1.2, -2, 2, 2), .2)]) is None


def test_thermal_host_only_and_no_mutation():
    b, m = fixture()
    before = copy.deepcopy(m)
    alt, changes = halo_offer.alternative(b, m)
    assert m == before and changes[0]["added_mm2"] > 0.
    assert alt["source"]["trial"] == m["source"]["trial"]
    assert Polygon(alt["copper"][0]["outline"]).bounds[3] > 0.6
    assert not halo_offer.alternative(b, alt)
    b.zones[0].connect = "solid"
    assert not halo_offer.alternative(b, m)


def test_isolated_pad_direct_escape_uses_owned_solid_landing_only_under_pressure():
    b, m = fixture()
    b.zones[0].clearance = .6
    m["copper"][0].update(name="haslam-pst:cell:buck:U1:gnd", clearance=.15,
                          outline=[[2, 2], [3, 2], [3, 3], [2, 3]])
    m["tracks"] = [dict(net="gnd", layer="F.Cu", a=[0., 0.], b=[0., 1.], width=.25)]
    m["vias"] = [dict(net="gnd", x=0., y=1., size=.6)]
    before = copy.deepcopy(m)
    alt, changes = halo_offer.alternative(b, m)
    assert m == before and len(changes) == 1
    assert changes[0]["reason"] == "direct_via_landing" and changes[0]["zone"] == 1
    assert alt["copper"][1]["name"] == m["copper"][0]["name"]
    assert alt["tracks"] == m["tracks"] and alt["vias"] == m["vias"]
    assert Polygon(alt["copper"][1]["outline"]).covers(box(-.25, -.25, .25, .25))
    assert not halo_offer.alternative(b, alt)
    b.zones[0].clearance = .3
    assert not halo_offer.alternative(b, m)
    b.zones[0].clearance = .6
    m["tracks"][0]["layer"] = "B.Cu"
    assert not halo_offer.alternative(b, m)


def test_landing_needs_continuous_clearance_and_printable_width():
    pad = box(-.25, -.25, .25, .25)
    via = Point(0, 1).buffer(.3)
    trace = LineString([(0., 0.), (0., 1.)]).buffer(.125)
    def landing(obstacles):
        return halo_offer._landing(pad, trace, via, .25, .2, obstacles)
    obstacle = box(.48, 0., 1., 1.)
    assert landing([(obstacle, .15)]).distance(obstacle) >= .15 - 1e-12
    assert not landing([(box(-1, .4, 1, .6), .1)])
    assert not landing([(box(-1, .4, -.16, .6), .1), (box(.16, .4, 1, .6), .1)])
    assert not landing([(obstacle, .3)])


def test_offers_share_seed_but_keep_distinct_hashes_and_candidates(tmp_path, monkeypatch):
    b, m = fixture()
    path = tmp_path / "in.kicad_pcb"
    path.write_text("fixture")
    monkeypatch.setattr(switching, "variant", lambda *a, **kw: (m, {}, None))
    report = dispatch._offers(b, path, tmp_path, [dict(cell="cell:buck:U1", reason=None)], 1, None)
    base, alt = report["cells"][0]["offers"]
    assert base["sha256"] != alt["sha256"]
    assert "complete_thermal_pads" in alt["metrics"] and not base["metrics"]
    folder = Path(report["offers"])
    assert json.loads((folder / base["file"]).read_text()) == m
    assert "alternative" in json.loads((folder / alt["file"]).read_text())["source"]
    menu = integrate.menus(integrate.load_modules(list(folder.glob("*.module.json"))))
    assert len(menu["cell:buck:U1"]) == 2
    pooled = shared.pool([report, report], tmp_path / "pool")
    assert len(pooled["cells"][0]["offers"]) == 2


def test_joint_pose_rejection_does_not_remove_other_outline_at_same_pose():
    from haslam.stage.pose_pool import PosePool

    b, m = fixture()
    alt, _ = halo_offer.alternative(b, m)
    for offer in (m, alt):
        offer["host_poses"] = [[18., 12., 0.]]
    cell = m["source"]["cell"]
    variants = [("stage-0-0.module.json", m), ("stage-0-0.halo.module.json", alt)]
    pool = PosePool(b, (), {}, ("track",), lambda *_: None, None, None)
    pool.front(cell, variants, None)
    first = next(c for c in pool.entries[pool.current[cell]]["candidates"] if c["module"] == variants[0][0])
    pool.reject(first)
    remaining = pool.front(cell, variants, None)["front"]
    i, _ = integrate.pick(remaining, axes=("W",))
    assert remaining[i]["module"] == variants[1][0] and remaining[i]["pose"] == first["pose"]
