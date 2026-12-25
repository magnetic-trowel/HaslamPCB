# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.ref_planes: which net and layers become reference planes, the stitching lattice, the zone text."""
import math
from types import SimpleNamespace
from pathlib import Path

import pytest
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from haslam.board import pcbnew_io
from haslam.route import ref_planes as R


def test_belov_cutoff_matches_the_cavity_table():
    # docs/topics/physics/fields-si-emi.md section 5: 10, 7.5 and 5 mm grids, r 0.15 mm, er 4.3
    for a, f in ((10.0, 3.39e9), (7.5, 4.77e9), (5.0, 7.78e9)):
        assert R.belov_fp(a, 0.15, 4.3) == pytest.approx(f, rel=0.02)


def test_lattice_pitch_inverts_the_cutoff():
    a = R.lattice_pitch(1.0e9, 0.15, 4.5)
    assert R.belov_fp(a, 0.15, 4.5) == pytest.approx(1.0e9, rel=1e-3)
    assert R.lattice_pitch(2.0e9, 0.15, 4.5) < a          # a faster edge wants a denser lattice
    assert R.lattice_pitch(None, 0.15, 4.5) is None


def test_reference_net_prefers_the_primary_ground():
    brief = dict(nets={"GND": dict(role="ground", subrole="ground"),
                       "AGND": dict(role="ground", subrole="ground_secondary", confidence=0.9),
                       "EARTH": dict(role="ground", subrole="chassis", confidence=0.99),
                       "+5V": dict(role="rail")})
    assert R.reference_net(brief)[0] == "GND"
    brief["nets"].pop("GND")
    assert R.reference_net(brief)[0] == "AGND"                 # chassis is never the signal reference
    brief["nets"].pop("AGND")
    assert R.reference_net(brief)[0] is None
    assert R.reference_net(dict(nets={"+5V": dict(role="rail")}))[0] is None


def test_inner_plane_layers():
    cu4 = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    cu6 = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
    assert R.inner_plane_layers(["F.Cu", "B.Cu"]) == []
    assert R.inner_plane_layers(cu4) == ["In1.Cu", "In2.Cu"]
    assert R.inner_plane_layers(cu6) == ["In1.Cu", "In4.Cu"]      # stripline layers between stay for routing
    assert R.inner_plane_layers(cu4, "one", {"F.Cu": 10, "B.Cu": 50}) == ["In2.Cu"]
    assert R.inner_plane_layers(cu4, "off") == []
    # gnd-pwr: the reference next to the outer layer with the most pads first, the rail plane on the other one
    assert R.inner_plane_layers(cu4, "gnd-pwr", {"F.Cu": 10, "B.Cu": 50}) == ["In2.Cu", "In1.Cu"]
    assert R.inner_plane_layers(cu6, "gnd-pwr", {"F.Cu": 50, "B.Cu": 10}) == ["In1.Cu", "In4.Cu"]


def test_copper_order_without_a_stackup():
    b = SimpleNamespace(stackup=None, layers={"B.Cu": "signal", "In2.Cu": "signal", "F.Cu": "signal",
                                              "In1.Cu": "power", "F.SilkS": "user"})
    assert R.copper_order(b) == ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]


def _board(zones=(), keepouts=()):
    rules = SimpleNamespace(edge_clearance=0.5, clearance=0.2, track_min=0.15, mask_margin=0.0,
                            netclasses={}, netclass_patterns=[])
    return SimpleNamespace(outline=[box(0, 0, 50, 40)], rules=rules, zones=list(zones), keepouts=list(keepouts),
                           footprints=[])


def test_pour_regions_stay_inside_and_below_other_zones():
    z = SimpleNamespace(net="+5V", layers=["F.Cu"], priority=0, outline=box(10, 10, 20, 20))
    hi = SimpleNamespace(net="+3V3", layers=["F.Cu"], priority=2, outline=box(30, 10, 40, 20))
    k = SimpleNamespace(layers=["F.Cu"], copperpour=True, outline=box(0, 30, 10, 40))
    [g] = R.pour_regions(_board([z, hi], [k]), "F.Cu", "GND", 0.2)
    assert box(0, 0, 50, 40).buffer(-0.49).contains(g)                       # inside the outline less the edge
    assert not g.intersects(box(10.1, 10.1, 19.9, 19.9).buffer(0.1))         # a priority-0 zone of another net: cut
    assert g.contains(box(31, 11, 39, 19))                                    # a higher zone fills over the pour
    assert not g.intersects(box(1, 31, 9, 39))                                # no-pour rule area
    assert R.pour_regions(_board([z]), "B.Cu", "GND", 0.2)[0].area == pytest.approx(49 * 39)    # other layers are not cut


def test_zone_chunks_name_priority_and_island_mode():
    prm = dict(clearance=0.2, min_thickness=0.15, thermal_gap=0.2, spoke_width=0.25, connect="thru_hole_only")
    [(uid, s)] = R.zone_chunks("GND", "B.Cu", [box(0, 0, 10, 10)], prm)
    assert uid in s and '(name "haslam-ref:GND")' in s and "(priority 0)" in s
    assert "(connect_pads thru_hole_only" in s and "island_removal_mode" not in s
    [(_u, s1)] = R.zone_chunks("GND", "B.Cu", [box(0, 0, 10, 10)], prm, island_removal=1)
    assert "(island_removal_mode 1)" in s1


def test_carry_includes_reference_pours(tmp_path):
    from haslam.joint.stages import carry_pc_zones
    src = tmp_path / "src.kicad_pcb"
    dst = tmp_path / "dst.kicad_pcb"
    src.write_text('(kicad_pcb\n\t(version 20250114)\n\t(zone\n\t\t(net "GND")\n\t\t(name "keep")\n\t)\n'
                   '\t(zone\n\t\t(net "GND")\n\t\t(name "haslam-ref:GND")\n\t)\n)\n', encoding="utf-8")
    dst.write_text('(kicad_pcb\n\t(version 20250114)\n)\n', encoding="utf-8")
    assert carry_pc_zones(src, dst) == 1
    assert dst.read_text(encoding="utf-8").count("haslam-ref:GND") == 1


def test_default_flow_runs_the_plane_parts():
    from haslam.route import finish
    assert finish.PARTS.index("planes") > finish.PARTS.index("power")       # pours fill what power copper left
    assert "planes" in finish.COPPER_PARTS and "return_vias" in finish.COPPER_PARTS


def test_tree_drop_sums_subtree_currents_along_the_shortest_tree():
    # source S at 0, loads A at 10 mm (1 A) and B at 20 mm (2 A) on a line: S-A carries 3 A, A-B 2 A
    pts = {"S.1": (0.0, 0.0), "A.1": (10.0, 0.0), "B.1": (20.0, 0.0), "X.1": (5.0, 5.0)}
    inj = {"S.1": 3.0, "A.1": -1.0, "B.1": -2.0}          # X carries no current: not in the tree
    assert abs(R.tree_drop(pts, inj, 0.001) - (3.0 * 10 + 2.0 * 10) * 0.001) < 1e-12
    assert R.tree_drop({"S.1": (0, 0)}, {"S.1": 1.0}, 0.001) == 0.0


def test_io_standard_scales_from_the_nearest_jedec_range():
    lo, hi, nm, name = R.io_standard(3.3)
    assert (lo, hi, nm) == (3.0, 3.6, 0.4) and "JESD8-C" in name
    lo, hi, nm, name = R.io_standard(3.0)                  # nearest 3.3 V, scaled
    assert lo == pytest.approx(3.0 * 3.0 / 3.3) and nm == pytest.approx(0.4 * 3.0 / 3.3) and "scaled" in name
    assert R.io_standard(1.8)[2] == pytest.approx(0.18)


def _pad(net, x, y, layers=("F.Cu",), drill=0.0):
    return SimpleNamespace(net=net, x=x, y=y, layers=list(layers), drill=drill)


def _fp_board(pads, outline=box(0, 0, 20, 20)):
    rules = SimpleNamespace(clearance=0.2, track_min=0.2, netclasses={}, netclass_patterns=[])
    st = SimpleNamespace(copper=["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"])
    fp = SimpleNamespace(ref="U1", value="X", pads=list(pads), x=0, y=0)
    return SimpleNamespace(footprints=[fp], outline=[outline], rules=rules, stackup=st, layers={})


def test_layer_changes_count_only_nets_with_pads_on_both_outer_layers():
    # A and B cross (whether either changes layer is not known before routing); D has pads on both outer layers
    b = _fp_board([_pad("A", 0, 5), _pad("A", 10, 5), _pad("B", 5, 0), _pad("B", 5, 10),
                   _pad("C", 15, 15), _pad("C", 18, 15), _pad("D", 1, 18), _pad("D", 3, 18, ("B.Cu",)),
                   _pad("GND", 2, 2), _pad("GND", 8, 8)])
    p = R.layer_changes(b, {"GND"})
    assert p == {"D": 1.0}
    assert "GND" not in p


def _sized(net, x, y, w, h, layers=("F.Cu",), drill=0.0):
    return SimpleNamespace(net=net, x=x, y=y, size=(w, h), layers=list(layers), drill=drill, outline=None)


def test_routing_room_counts_the_tracks_a_cut_passes(monkeypatch):
    monkeypatch.setattr(R, "_net_class", lambda board, net: (0.2, 0.2))
    # ten nets cross a 10 x 2 mm strip; a wall of through-hole pads at x = 5 leaves a 0.6 mm gap: one track of
    # 0.2 mm at 0.2 mm clearance per layer (floor((0.6 - 0.2) / 0.4))
    nets = [p for k in range(10) for p in (_sized(f"N{k}", 1.0, 0.1 + 0.18 * k, 0.01, 0.01),
                                           _sized(f"N{k}", 9.0, 0.1 + 0.18 * k, 0.01, 0.01))]
    wall = [_sized("", 5.0, 0.5, 0.4, 1.0, drill=0.3), _sized("", 5.0, 1.8, 0.4, 0.4, drill=0.3)]
    b = _fp_board(nets + wall, outline=box(0, 0, 10, 2))
    none = R.routing_room(b)
    planes = R.routing_room(b, {"GND"}, ["In1.Cu", "In2.Cu"])
    assert none["connections"] == 10 and none["bin_mm"] == pytest.approx(8.0)
    assert none["open"] == pytest.approx(10 - 4)               # four routing layers, one track each
    assert planes["open"] == pytest.approx(10 - 2)             # the planes leave two
    assert R.routing_room(b, {f"N{k}" for k in range(10)})["connections"] == 0



def test_routing_room_counts_pads_outside_the_outline_in_the_nearest_bin(monkeypatch):
    monkeypatch.setattr(R, "_net_class", lambda board, net: (0.2, 0.2))
    # a connector pad over the board edge (x < 0, y < 0) once gave a negative bin index, an empty slice and a
    # ValueError (the bridge then routed with no planes)
    pads = [_sized("A", -1.0, -0.5, 0.5, 0.5), _sized("A", 9.0, 1.0, 0.5, 0.5),
            _sized("B", 1.0, 1.5, 0.5, 0.5), _sized("B", 9.0, 1.5, 0.5, 0.5)]
    got = R.routing_room(_fp_board(pads, outline=box(0, 0, 10, 2)))
    assert got["connections"] == 2 and got["open"] == pytest.approx(0.0)

def test_plane_choice_ranks_open_connections_then_exceeded_then_spent(monkeypatch):
    b = _fp_board([])
    rails = {"+5V": (0.30, False), "+3V3": (0.05, False)}
    monkeypatch.setattr(R, "rail_drops", lambda path, board, brief: (rails, ""))
    monkeypatch.setattr(R, "supply_headroom", lambda board, brief, n: (0.25, "test"))
    monkeypatch.setattr(R, "_reference_changes", lambda *a: [])
    room = {(): 0.0}
    monkeypatch.setattr(R, "routing_room", lambda board, nets=(), layers=(): dict(
        open=room.get(tuple(sorted(nets)), 0.0), bin_mm=1.0, connections=1))
    free = ["In1.Cu", "In2.Cu"]
    # equal open connections: +5V exceeds its tolerance as a track (u 1.2), a power plane of it removes that
    cfg, why = R.plane_choice("x", b, {}, "GND", free)
    assert cfg["name"] == "gnd-pwr:+5V" and cfg["planes"] == [("In1.Cu", "GND"), ("In2.Cu", "+5V")]
    # a +5V plane that leaves connections open loses to a +3V3 plane; no plane wins only on fewer open
    room[("+5V", "GND")] = 3.0
    assert R.plane_choice("x", b, {}, "GND", free)[0]["name"] == "gnd-pwr:+3V3"
    # no plane needs a lead over the best plane configuration beyond the estimate's uncertainty
    room.update({("+3V3", "GND"): 3.0, ("GND",): 3.0})
    cfg, why = R.plane_choice("x", b, {}, "GND", free)
    assert cfg["name"] == "gnd-pwr:+5V" and why["none_lead"] == 3.0
    assert why["none_sigma"] == pytest.approx(R.ROOM_SIGMA * 3.0 ** 0.5, abs=0.01)
    room.update({("+5V", "GND"): 30.0, ("+3V3", "GND"): 30.0, ("GND",): 30.0})
    assert R.plane_choice("x", b, {}, "GND", free)[0] == dict(planes=[], name="none")
    # gnd-pwr mode: the rail by the same objective, never "none"
    assert R.plane_choice("x", b, {}, "GND", free, mode="gnd-pwr")[0]["name"] == "gnd-pwr:+5V"
    # one free layer: ground or nothing
    room.clear()
    assert R.plane_choice("x", b, {}, "GND", free[:1])[0] == dict(planes=[("In1.Cu", "GND")], name="gnd")


def test_a_reference_change_spreads_from_the_barrel_not_from_the_pad(monkeypatch):
    from haslam.physics import return_path as RP
    pad = lambda net, x, layer: SimpleNamespace(net=net, x=x, y=0.0, layers=[layer], drill=0.0)
    foot = lambda x, *pads: SimpleNamespace(x=x, y=0.0, pads=list(pads))
    b = SimpleNamespace(
        stackup=SimpleNamespace(copper=["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], gaps=[0.2, 0.2, 0.2]),
        footprints=[foot(0, pad("S", 0.0, "F.Cu"), pad("S", 0.0, "B.Cu")),
                    foot(1, pad("GND", 1.0, "F.Cu"), pad("+3V3", 1.0, "F.Cu"))])
    monkeypatch.setattr(RP, "net_edges", lambda brief: ({"S": {"t_r_ns": 1.0}},))
    monkeypatch.setattr(R, "layer_changes", lambda board, nets: {"S": 1.0})
    monkeypatch.setattr(R, "_io_margin", lambda *a: (0.1, "test"))
    monkeypatch.setattr(R, "_class_via", lambda board, net, key: {"via_diameter": 0.6, "via_drill": 0.3}[key], raising=False)
    monkeypatch.setattr(R, "_via_dia", lambda board, net: 0.6)
    (row,) = R._reference_changes(b, {}, "GND", "+3V3", "In2.Cu", "In1.Cu")
    # mu0 0.2 mm / pi ln(1 / 0.15) = 0.152 nH to the capacitor 1 mm away; the pad's 0.3 mm gave 0.096 nH
    L = 0.4e-9 * 0.2 * math.log(1.0 / 0.15)
    assert row["dv"] == pytest.approx(RP.dv(L + RP.MOUNT_L, 1.0), abs=1e-4)


def test_relieve_reference_clears_a_starved_pad_of_a_pre_route_plane(tmp_path, monkeypatch):
    """A plane pre_route pours keeps its thermal gap around a through-hole pad of its net whose relief would starve
    (KiCad's starved_thermal); the zone keeps its uuid and other zones are untouched."""
    import critical_fixtures as F
    from shapely.geometry import Point
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W, drc
    p = F.write_board(tmp_path)
    b = load(p)
    pad = next(q for fp in b.footprints for q in fp.pads if q.net == "GND" and q.drill)
    x0, y0, x1, y1 = b.outline[0].bounds
    ring = [(x0 + 1, y0 + 1), (x1 - 1, y0 + 1), (x1 - 1, y1 - 1), (x0 + 1, y1 - 1)]
    uid = W.new_uuid()
    text = p.read_text(encoding="utf-8")
    p.write_text(W._insert(text, [W.zone_sexpr("GND", "B.Cu", [ring], R.NAME + "GND", uid=uid, clearance=0.2,
                                               connect="thru_hole_only", thermal_gap=0.2, spoke_width=0.2)]),
                 encoding="utf-8")
    others = [z.uuid for z in load(p).zones if z.uuid != uid]
    starved = [dict(type="starved_thermal", items=[
        dict(description=f"Zone '{R.NAME}GND' [GND] on B.Cu", pos=dict(x=x0 + 1, y=y0 + 1)),
        dict(description="PTH pad 2 [GND] of J1", pos=dict(x=pad.x, y=pad.y))])]
    calls = []
    monkeypatch.setattr(drc, "run", lambda path, out, timeout=None: calls.append(path) or {})
    monkeypatch.setattr(drc, "errors", lambda report: starved if len(calls) == 1 else [])
    written, rep = R.relieve_reference(p)
    assert written == {uid: "B.Cu"} and rep["starved_relieved"] == 1 and len(calls) == 2
    after = load(p)
    z = next(z for z in after.zones if z.uuid == uid)
    assert not z.outline.intersects(Point(pad.x, pad.y).buffer(max(pad.size) / 2))
    assert z.outline.area > 0.9 * (x1 - x0 - 2) * (y1 - y0 - 2) - 50
    assert [z.uuid for z in after.zones if z.uuid != uid] == others


def test_relieve_reference_leaves_a_board_without_pre_route_planes(tmp_path, monkeypatch):
    import critical_fixtures as F
    from haslam.route import drc
    p = F.write_board(tmp_path)
    before = p.read_bytes()
    monkeypatch.setattr(drc, "run", lambda *a, **k: pytest.fail("no DRC without reference planes"))
    assert R.relieve_reference(p) == ({}, {}) and p.read_bytes() == before


def test_relieve_starved_cuts_the_pour_out_of_a_mask_opening_over_another_nets_copper(tmp_path, monkeypatch):
    """A drawn mask opening that exposes another net's pad is cut from the pour once KiCad reports a bridge in it. The
    report is KiCad 10.0.7's (test_kicad_keeps_the_pour_...): it names the opening and the pad, not the pour. An opening
    KiCad does not report stays, whether over the pour alone or over a pad too."""
    import critical_fixtures as F
    from shapely.geometry import Point
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.route import drc
    p = F.write_board(tmp_path)
    b = load(p)
    pads = [(q, l) for fp in b.footprints for q in fp.pads for l in ("F.Cu",) if q.net and l in q.layers]
    other = next(q for q, _l in pads if q.net != "GND")
    quiet = next(q for q, _l in pads if q.net != "GND" and abs(q.x - other.x) + abs(q.y - other.y) > 4)
    x0, y0, x1, y1 = b.outline[0].bounds
    ring = lambda x, y, r: [[(x + dx * r, y + dy * r) for dx, dy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]]
    allpads = unary_union([Point(q.x, q.y).buffer(max(q.size)) for q, _l in pads]
                          + [Point(v.x, v.y).buffer(1) for v in b.vias]
                          + [LineString([t.start, t.end]).buffer(1) for t in b.tracks])
    free = b.outline[0].buffer(-1.5).difference(allpads).representative_point()
    info = dict(pads=[], settings=dict(mask_to_copper=0.0), mask_openings=[
        dict(layer="F.Mask", owner="", cls="PCB_SHAPE", uuid="50447a5a", polys=[ring(other.x, other.y, 1.0)]),
        dict(layer="F.Mask", owner="", cls="PCB_SHAPE", uuid="quiet", polys=[ring(quiet.x, quiet.y, 0.5)]),
        dict(layer="F.Mask", owner="", cls="PCB_SHAPE", uuid="free", polys=[ring(free.x, free.y, 0.2)])])
    monkeypatch.setattr(pcbnew_io, "export_dsn", lambda *a, **k: info)
    bridge = [dict(type="solder_mask_bridge", severity="error",
                   description="Front solder mask aperture bridges items with different nets", items=[
                       dict(description="Circle on F.Mask", pos=dict(x=other.x, y=other.y), uuid="50447a5a"),
                       dict(description=f"Pad 8 [{other.net}] of U2 on F.Cu", pos=dict(x=other.x, y=other.y), uuid="pad")])]
    calls = []
    monkeypatch.setattr(drc, "run", lambda path, out, timeout=None: calls.append(path) or {})
    monkeypatch.setattr(drc, "errors", lambda report: bridge if len(calls) == 1 else [])
    prm = dict(clearance=0.2, min_thickness=0.2, thermal_gap=0.2, spoke_width=0.2, connect="thru_hole_only")
    polys = [box(x0 + 0.5, y0 + 0.5, x1 - 0.5, y1 - 0.5)]
    planned = [("F.Cu", polys, prm), ("B.Cu", polys, prm)]
    seen = []
    monkeypatch.setattr(R, "zone_chunks", lambda net, layer, ps, params: seen.append((layer, unary_union(ps))) or [("u", "")])
    monkeypatch.setattr(R.W, "_insert", lambda text, chunks: text)
    _z, _v, rep = R.relieve_starved(p, b, "GND", planned, [("u", "", "F.Cu")], [], {})
    got = dict(seen)
    assert rep["mask_openings_cut"] == 1 and rep["starved_relieved"] == 0 and len(calls) == 2
    assert not got["F.Cu"].intersects(box(other.x - 1, other.y - 1, other.x + 1, other.y + 1))
    assert got["F.Cu"].contains(Point(free.x, free.y).buffer(0.2))
    assert got["F.Cu"].contains(Point(quiet.x, quiet.y))
    assert got["B.Cu"].equals(polys[0])


@pytest.mark.skipif(not pcbnew_io.available(), reason="no Python with pcbnew")
def test_kicad_keeps_the_pour_beside_a_mask_opening_over_another_nets_pad(tmp_path):
    """The whole part with KiCad itself: an opening drawn over U2's +3V3 pad costs the pour that opening, not the pour."""
    import critical_fixtures as F
    from shapely.geometry import Point
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    p = F.write_board(tmp_path)
    x, y = 126.475, 120.095                       # U2 pad 8
    assert any(q.net == "+3V3" and abs(q.x - x) + abs(q.y - y) < 0.01 for fp in load(p).footprints for q in fp.pads)
    text = p.read_text(encoding="utf-8")
    i = text.rindex("\t(embedded_fonts no)")
    p.write_text(text[:i] + f"\t(gr_circle (center {x} {y}) (end {x + 1.5} {y}) (stroke (width 0) (type solid)) (fill yes) "
                 f'(layer "F.Mask") (uuid "{W.new_uuid()}"))\n' + text[i:], encoding="utf-8")
    rep = R.run(p, tmp_path / "out.kicad_pcb", workdir=tmp_path / "w", log=lambda *_: None)
    assert rep["mask_openings_cut"] == 1 and rep["kept"] == rep["planned"] > 0
    assert rep["drc_out"]["by_type"].get("solder_mask_bridge", 0) == 0
    pour = [z for z in load(tmp_path / "out.kicad_pcb").zones if (z.name or "").startswith(R.NAME)]
    assert pour and not any("F.Cu" in z.layers and z.outline.intersects(Point(x, y).buffer(1.5)) for z in pour)


def test_fill_layers_fill_inner_layers_without_a_plane_below_rail_pours():
    z = lambda net, layer, name: SimpleNamespace(net=net, layers=[layer], name=name)
    b = _fp_board([])
    b.zones = []
    assert R.fill_layers(b) == ["In1.Cu", "In2.Cu"]                       # "none": both inner layers
    b.zones = [z("GND", "In1.Cu", "haslam-ref:GND")]
    assert R.fill_layers(b) == ["In2.Cu"]                                 # one plane: the other layer only
    b.zones += [z("+3V3", "In2.Cu", "haslam-pc:+3V3")]
    assert R.fill_layers(b) == ["In2.Cu"]                                 # a rail pour is no plane: fill below it
    b.zones += [z("+5V", "In2.Cu", "haslam-ref:+5V")]
    assert R.fill_layers(b) == []                                         # "gnd-pwr": both planes
    b.zones = []
    assert R.fill_layers(b, {"inner": "off"}) == []
    b.stackup.copper = ["F.Cu", "B.Cu"]
    assert R.fill_layers(b) == ["F.Cu", "B.Cu"] and R.fill_layers(b, {"outer": False}) == []


def test_pre_route_chooses_again_from_the_board_without_its_earlier_planes(tmp_path, monkeypatch):
    """The joint loop routes its kept board again: the reference zones an earlier pass drew are taken off first, so
    the choice sees both inner layers free, as the first pass did, and the routing gets the board without them."""
    import critical_fixtures as F
    from haslam.board.kicad_file import load
    from haslam.route import critical_write as W
    p = F.write_board(tmp_path / "in")
    x0, y0, x1, y1 = load(p).outline[0].bounds
    ring = [(x0 + 1, y0 + 1), (x1 - 1, y0 + 1), (x1 - 1, y1 - 1), (x0 + 1, y1 - 1)]
    text = p.read_text(encoding="utf-8")
    p.write_text(W._insert(text, [W.zone_sexpr("GND", "B.Cu", [ring], R.NAME + "GND", uid=W.new_uuid())]),
                 encoding="utf-8")
    others = len(load(p).zones) - 1
    monkeypatch.setattr(R, "copper_order", lambda board: ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"])
    monkeypatch.setattr(R, "inner_plane_layers", lambda cu, mode="adjacent", pads=None: ["In1.Cu", "In2.Cu"])
    monkeypatch.setattr(R, "reference_net", lambda brief, nets=None: ("GND", "test"))
    seen = []
    monkeypatch.setattr(R, "plane_choice", lambda path, board, brief, gnd, free, mode="choose": (
        seen.append((list(free), len(board.zones))) or (dict(planes=[], name="none"), dict(choice="none"))))
    rep = R.pre_route(p, tmp_path / "work", brief={})
    assert seen == [(["In1.Cu", "In2.Cu"], others)]
    out = Path(rep["board"])
    assert out != p and f'(name "{R.NAME}' not in out.read_text(encoding="utf-8")
    assert len(load(out).zones) == others
    # a board without reference zones is routed as it is
    q = F.write_board(tmp_path / "plain")
    assert R.strip_own(q, tmp_path / "w2") is None
