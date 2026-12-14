# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PST13 legality contract: haslam.stage.legal (DRC comparison) and the repair machinery of haslam.stage.copper
(stale-track trimming, satellite re-routing, keepouts, jumpers, repair moves). KiCad-free: the synthetic critical
fixture board, zone fills given as {} (no KiCad refill)."""
import math
from pathlib import Path

import pytest
from shapely.geometry import LineString, Point, box

from critical_fixtures import write_board

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.route.critical_write import append_items, new_uuid
from haslam.stage import copper as C
from haslam.stage import legal

BST = "Net-(U1-BST)"
SW = "Net-(U1-SW)"
# a bootstrap cap beside U1 (BST pad at 123.02, 106.8; SW pad at 123.98, 106.8)
CBOOT = ("C6", "100nF", "Capacitor_SMD:C_0402_1005Metric", 123.5, 106.8, 0.0,
         [("1", BST, -0.48, 0.0, 0.56, 0.62, "smd", 0.0, "", "passive"),
          ("2", SW, 0.48, 0.0, 0.56, 0.62, "smd", 0.0, "", "passive")], (0.95, 0.5))


def _cell(b):
    return [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]


def _board(tmp_path, tracks=(), extra=(CBOOT,)):
    p = write_board(tmp_path / "b", extra=extra)
    if tracks:
        q = p.with_name("t.kicad_pcb")
        append_items(p, q, tracks=[(n, lay, w, a, b, new_uuid(), False) for n, lay, w, a, b in tracks])
        q.replace(p)
    return p


# ----------------------------------------------------------------------------- legal.compare
def _item(desc, x=0.0, y=0.0):
    return dict(description=desc, pos=dict(x=x, y=y), uuid="u")


def test_compare_counts_per_net_and_per_type():
    ref = dict(violations=[dict(type="clearance", severity="error", items=[_item("Track [A] on F.Cu")]),
                           dict(type="starved_thermal", severity="error", items=[_item("Pad 4 [GND] of U1")])],
               unconnected_items=[dict(items=[_item("Pad 1 [A] of R1"), _item("Pad 2 [A] of R2")])])
    rep = dict(violations=[dict(type="clearance", severity="error", items=[_item("Track [A] on F.Cu")]),
                           dict(type="starved_thermal", severity="error", items=[_item("Pad 4 [GND] of U1")]),
                           dict(type="starved_thermal", severity="error", items=[_item("Pad 2 [GND] of C3", 1, 2)]),
                           dict(type="silk_overlap", severity="warning", items=[])],
               unconnected_items=[dict(items=[_item("Pad 1 [A] of R1"), _item("Pad 2 [A] of R2")]),
                                  dict(items=[_item("Zone [VIN] on F.Cu"), _item("Pad 3 [VIN] of U1", 5, 6)])])
    r = legal.compare(rep, ref)
    assert not r["ok"]
    assert r["unconnected_nets"] == ["VIN"]            # net A: as many open items as the reference
    assert r["new_errors"] == {"starved_thermal": 1}   # warnings never count
    assert r["unconnected"][0]["items"][1]["pos"] == (5, 6)
    assert legal.compare(ref, ref)["ok"]


def test_check_reads_reference_and_flags_stage_nets(monkeypatch, tmp_path):
    from haslam.route import drc
    rep = dict(violations=[], unconnected_items=[dict(items=[_item("Pad 1 [Net-(U1-SW)] of L1"),
                                                             _item("Pad 5 [Net-(U1-SW)] of U1")])])
    monkeypatch.setattr(drc, "run", lambda board, out: rep)
    ref = tmp_path / "ref.json"
    ref.write_text('{"violations": [], "unconnected_items": []}')
    r = legal.check(tmp_path / "x.kicad_pcb", dict(vin="VIN", sw=SW, gnd="GND"), ref, repairs=[dict(action="a")])
    assert r["ok"] is False and r["stage_nets_open"] == [SW] and r["repairs"] == [dict(action="a")]


# ----------------------------------------------------------------------------- stale copper
def test_trim_stale_keeps_clear_stub_outside_region(tmp_path):
    # a +3V3 track from far right running over C2's GND pad (as if C2 had moved onto it)
    b0 = load(_board(tmp_path / "0"))
    gy = [p.y for f in b0.footprints if f.ref == "C2" for p in f.pads if p.net == "GND"][0]
    p = _board(tmp_path, tracks=[("+3V3", "F.Cu", 0.25, (138.0, gy), (131.0, gy))])
    b = load(p)
    info = C.stage_info(b, _cell(b))
    R = C.region_of(b, info, 1.0)
    t = [t for t in b.tracks if t.net == "+3V3"][0]
    pads = C.PadIndex(b, "F.Cu")
    st = C.trim_stale(b, t, R, pads, 0.1)
    assert st and len(st) == 1
    a, e = st[0]
    assert a == pytest.approx((138.0, gy))
    assert R.exterior.distance(Point(e)) < 1e-6         # the stub ends on R's edge
    assert not pads.crowds(LineString(st[0]).buffer(0.125), "+3V3", 0.1)
    # a track clear of every other net's pad is not stale
    t2 = type(t)(**dict(t.__dict__, start=(138.0, 104.0), end=(131.0, 104.0)))
    assert C.trim_stale(b, t2, R, pads, 0.1) is None


def test_satellite_bootstrap_rerouted_when_its_track_dangles(tmp_path):
    # the human's BST track from U1.6 runs to where the bootstrap cap used to be (now empty): stale; the cap is at C6
    p = _board(tmp_path, tracks=[(BST, "F.Cu", 0.25, (122.31, 109.05), (124.5, 108.6))])
    b = load(p)
    cell = _cell(b)
    info = C.stage_info(b, cell)
    R = C.region_of(b, info, 1.5)
    res = C.satellite_plan(b, info, R, {}, C.PadIndex(b, "F.Cu"), 0.05)
    assert res["nets"][BST]["status"] == "rerouted"
    assert res["nets"][BST]["dangling"] >= 1
    assert len(res["removed"]) == 1
    segs = [(a, e) for n, _l, _w, a, e in res["tracks"] if n == BST]
    assert segs
    route = LineString([segs[0][0]] + [e for _a, e in segs])
    u16 = box(122.31 - 0.53, 109.05 - 0.325, 122.31 + 0.53, 109.05 + 0.325)
    c6 = box(123.02 - 0.28, 106.8 - 0.31, 123.02 + 0.28, 106.8 + 0.31)
    assert route.intersects(u16) and route.intersects(c6)
    sw_pad = box(123.98 - 0.28, 106.8 - 0.31, 123.98 + 0.28, 106.8 + 0.31)
    assert route.buffer(0.125).distance(sw_pad) >= 0.2 - 0.06      # the net's clearance, less a pixel


def test_satellite_untouched_when_fine(tmp_path):
    p = _board(tmp_path, tracks=[(BST, "F.Cu", 0.25, (122.31, 109.05), (123.02, 106.8))])
    b = load(p)
    info = C.stage_info(b, _cell(b))
    res = C.satellite_plan(b, info, C.region_of(b, info, 1.5), {}, C.PadIndex(b, "F.Cu"), 0.05)
    assert res == dict(removed=[], tracks=[], nets={}, vias=[])


# ----------------------------------------------------------------------------- synthesize (no KiCad)
def _zones(path):
    from haslam.board.kicad_file import load as ld
    return [z for z in ld(path).zones if (z.name or "").startswith(C.STAGE_ZONE_PREFIX)]


def test_keepouts_honoured(tmp_path):
    p = _board(tmp_path)
    b = load(p)
    cell = _cell(b)
    ko = box(123.0, 111.5, 126.0, 113.5)                 # below the SW/L1 area, in the stage region
    out = tmp_path / "s.kicad_pcb"
    r0 = C.synthesize(p, tmp_path / "s0.kicad_pcb", cell, board=b, fills={})
    hit0 = sum(z.outline.intersection(ko).area for z in _zones(tmp_path / "s0.kicad_pcb"))
    assert hit0 > 0.5                                     # without the keepout the pours use it
    r = C.synthesize(p, out, cell, board=b, fills={}, keepouts={"*": {"F.Cu": [ko]}})
    for z in _zones(out):
        assert z.outline.intersection(ko).area < 0.02
    gnd_only = C.synthesize(p, out, cell, board=b, fills={}, keepouts={"GND": {"F.Cu": [ko]}})
    assert all(z.outline.intersection(ko).area < 0.02 for z in _zones(out) if z.net == "GND")
    assert r0["cell"] == r["cell"] == gnd_only["cell"]


def test_jumper_reaches_an_enclosed_pad(tmp_path):
    # C2's +3V3 pad walled in on F.Cu by another net's ring: no single-layer route; a jumper through B.Cu joins it
    b0 = load(_board(tmp_path / "0", extra=()))
    c2 = {p.net: (p.x, p.y) for f in b0.footprints if f.ref == "C2" for p in f.pads}
    (cx, cy), gy = c2["+3V3"], c2["GND"][1]
    far = cy + (2.05 if cy > gy else -2.05)
    x0, x1, y0, y1 = cx - 1.2, cx + 1.2, min((cy + gy) / 2, far), max((cy + gy) / 2, far)
    ring = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    p = _board(tmp_path, tracks=[("Net-(U2-XTAL1)", "F.Cu", 0.2, a, e) for a, e in ring], extra=())
    b = load(p)
    cell = _cell(b)
    r = C.synthesize(p, tmp_path / "s.kicad_pcb", cell, board=b, fills={}, margin=1.5)
    assert r["unreached"].get("+3V3", 0) == 0
    assert r["jumpers"] == 1
    out = load(tmp_path / "s.kicad_pcb")
    back = [t for t in out.tracks if t.net == "+3V3" and t.layer == "B.Cu"]
    assert back
    vias = [v for v in out.vias if v.net == "+3V3"]
    assert len(vias) == 2
    inside = box(x0, y0, x1, y1)
    assert sum(inside.contains(Point(v.x, v.y)) for v in vias) == 1


# ----------------------------------------------------------------------------- repair moves
def test_repair_moves_escalate(tmp_path):
    p = _board(tmp_path)
    b = load(p)
    cell = _cell(b)
    info = C.stage_info(b, cell)
    P = dict(route_first=[], slack=0.0, grid=0.05, ports=[], keep_nets=set(), via_hints=[], via_bans=[], sat_skip=set(), stale=set(),
             drop_vias=set(), fixed_vias=[])
    rec = dict(unreached={"+3V3": 1}, satellites={}, _vias=[("GND", 125.0, 112.0)], _size=(0.6, 0.3, 0.2), _R=box(0, 0, 1000, 1000))
    open_ = dict(unconnected=[dict(net="+3V3", items=[dict(pos=(132.0, 109.0), description="Pad 1 [+3V3] of C2")])],
                 errors=[])
    pads = C.PadIndex(b, "F.Cu")
    seq = []
    keep = {}
    for _ in range(5):
        seq += [m["action"] for m in C._repair_moves(open_, rec, P, info, pads, set(), keep)]
    assert seq == ["route_earlier", "widen_neck", "widen_neck", "keep_human_copper"]
    assert P["route_first"] == ["+3V3"] and P["slack"] == pytest.approx(2 * 0.05) and P["keep_nets"] == {"+3V3"}
    # a via of ours KiCad rejects is banned; a pad named by starved_thermal gets room from the other stage nets
    errs = dict(unconnected=[], errors=[
        dict(type="items_not_allowed", items=[dict(pos=(125.0, 112.0), description="Via [GND] on F.Cu - B.Cu")]),
        dict(type="starved_thermal", items=[dict(pos=(122.31, 110.95), description="Pad 4 [GND] of U1 on F.Cu",
                                                 net="GND"),
                                            dict(pos=(101.0, 101.0), description="Zone [GND] on B.Cu")])])
    moves = C._repair_moves(errs, rec, P, info, pads, set(), keep)
    assert [m["action"] for m in moves] == ["ban_via", "pad_room"]
    assert P["via_bans"] == [(125.0, 112.0, 0.6 / 2)]     # the rejected via's pad
    assert set(keep) == {"VIN", SW, "+3V3"}             # every stage net but the pad's own


def test_synthesize_repair_needs_reference(tmp_path):
    p = _board(tmp_path)
    b = load(p)
    with pytest.raises(ValueError):
        C.synthesize(p, tmp_path / "s.kicad_pcb", _cell(b), board=b, fills={}, repair=True)


def test_synthesize_repair_loop_records_moves(monkeypatch, tmp_path):
    # legal.check fails once (an open +3V3), then passes: one round of moves, recorded, and the final verdict
    p = _board(tmp_path)
    b = load(p)
    cell = _cell(b)
    calls = []

    def fake_check(path, cell_, ref, repairs=None):
        calls.append(Path(path).name)
        if len(calls) == 1:
            return dict(ok=False, unconnected_nets=["+3V3"], new_errors={}, stage_nets_open=["+3V3"],
                        unconnected=[dict(net="+3V3", items=[dict(pos=(132.0, 109.0), description="Pad")])],
                        errors=[], repairs=list(repairs or []))
        return dict(ok=True, unconnected_nets=[], new_errors={}, stage_nets_open=[], unconnected=[], errors=[],
                    repairs=list(repairs or []))
    monkeypatch.setattr(legal, "check", fake_check)
    r = C.synthesize(p, tmp_path / "s.kicad_pcb", cell, board=b, fills={}, repair=True, reference_drc={})
    assert len(calls) == 2
    assert r["legal"]["ok"] is True
    assert [m["action"] for m in r["repairs"]] == ["widen_neck"] and r["repairs"][0]["round"] == 1
    assert r["params"]["slack"] == pytest.approx(0.05)
    assert "repair_stop" not in r                       # a repair that ends legal: the record as before


# ----------------------------------------------------------------------------- zone holes (KiCad fill priority)
def test_zone_rings_keep_holes_that_hold_other_copper():
    # a pour with two holes: one around a piece of another net's pour (must stay a hole: the stage zone outranks
    # every zone on the layer and would fill it), one around a foreign pad only (KiCad keeps the pad's clearance)
    outer = box(0, 0, 10, 10)
    pour = outer.difference(box(2, 2, 4, 4)).difference(box(6, 6, 8, 8))
    held = box(2.3, 2.3, 3.7, 3.7)
    rings = C.zone_rings(pour, held)
    assert len(rings) == 2
    from shapely.geometry import Polygon
    assert Polygon(rings[1]).buffer(0).contains(held)
    assert len(C.zone_rings(pour, None)) == 1


def test_zone_text_writes_holes_kicad_and_haslam_read_back(tmp_path):
    p = _board(tmp_path)
    pour = box(100.0, 100.0, 104.0, 104.0).difference(box(101.0, 101.0, 102.0, 102.0))
    rings = C.zone_rings(pour, box(101.2, 101.2, 101.8, 101.8))
    C._append_zones(p, [("GND", "F.Cu", rings, "haslam-pst:test:GND", 7, 0.15)])
    z = [z for z in load(p).zones if z.name == "haslam-pst:test:GND"][0]
    assert len(z.outline.interiors) == 1
    assert z.outline.area == pytest.approx(15.0, abs=1e-6)
    assert z.priority == 7 and z.connect == "solid"


def test_held_copper_is_other_stage_pours_and_foreign_fills(tmp_path):
    b = load(_board(tmp_path))
    info = C.stage_info(b, _cell(b))
    R = box(90, 90, 150, 150)
    parts = {info["gnd"]: box(100, 100, 101, 101), info["vin"]: box(110, 110, 111, 111)}
    fills = {"FOREIGN": {info["layer"]: [box(120, 120, 121, 121)], "B.Cu": [box(130, 130, 131, 131)]},
             info["gnd"]: {info["layer"]: [box(140, 140, 141, 141)]}}
    h = C._held_copper(b, info, R, fills, parts, info["gnd"])
    assert h.area == pytest.approx(2.0)                # the VIN pour and the foreign fill on the layer, not GND's own


def test_keepout_ring_cannot_open_the_nets_own_pad(tmp_path):
    # a keepout ring for GND around U1's GND pin (as a rule band around the neighbouring SW pin draws one): the pin is
    # still joined, by a track through the ring; the pour stays out of the rest of the ring
    from haslam.route.critical_recheck import pad_poly
    p = _board(tmp_path, extra=())
    b = load(p)
    cell = _cell(b)
    u1 = [f for f in b.footprints if f.ref == "U1"][0]
    pin = [q for q in u1.pads if q.number == "4"][0]
    assert pin.net == "GND"
    pp = pad_poly(u1, pin, "F.Cu")
    ring = pp.buffer(0.6).difference(pp.buffer(0.05))
    r = C.synthesize(p, tmp_path / "s.kicad_pcb", cell, board=b, fills={}, keepouts={"GND": {"F.Cu": [ring]}})
    assert r["unreached"].get("GND", 0) == 0               # (sealed, 1 unreached, before routes could cross)
    zg = [z.outline for z in _zones(tmp_path / "s.kicad_pcb") if z.net == "GND"]
    through = sum(z.intersection(ring).area for z in zg)
    assert 0 < through < 0.5 * ring.area                   # a track's worth of the ring, not a pour over it


# ----------------------------------------------------------------------------- thermal halos, via pitch
def test_thermal_halo_covered_where_a_staying_zone_has_relief(tmp_path):
    # a board GND pour on F.Cu with thermal reliefs over the whole stage: a stage GND pour that reaches a GND pad's
    # halo (pad grown by half the thermal gap) covers all of it, so KiCad's starved-thermal count finds no spoke
    p = _board(tmp_path, extra=())
    q = p.with_name("z.kicad_pcb")
    ring = [(100.0, 100.0), (150.0, 100.0), (150.0, 125.0), (100.0, 125.0)]
    append_items(p, q, zones=[("GND", "F.Cu", [ring], "board-gnd", 0, 0.2, dict(connect="thermal", thermal_gap=0.5))])
    q.replace(p)
    b = load(p)
    cell = _cell(b)
    info = C.stage_info(b, cell)
    halos = C.thermal_halos(b, info)
    assert halos and all(n == "GND" for n, _pp, _h in halos)
    pp0, h0 = halos[0][1], halos[0][2]
    assert h0.area > pp0.area and pp0.buffer(0.25 + C.ARC_LOW_DEF + 1e-6).contains(h0)
    out = tmp_path / "s.kicad_pcb"
    r = C.synthesize(p, out, cell, board=b, fills={})
    assert r["thermal_halos"] >= 1
    from shapely.ops import unary_union
    ours = unary_union([z.outline for z in _zones(out) if z.net == "GND"])
    others = unary_union([z.outline for z in _zones(out) if z.net != "GND"])
    for _n, _pp, h in halos:
        if ours.intersects(h):                          # touched: all of it but the other nets' clearance band
            assert h.difference(ours).difference(others.buffer(0.25)).area < 1e-3


def test_thermal_halos_follow_pad_overrides(tmp_path):
    # a solid-connected pad (zone_connect 2 on the footprint) has no halo
    p = _board(tmp_path, extra=())
    q = p.with_name("z.kicad_pcb")
    ring = [(100.0, 100.0), (150.0, 100.0), (150.0, 125.0), (100.0, 125.0)]
    append_items(p, q, zones=[("GND", "F.Cu", [ring], "board-gnd", 0, 0.2, dict(connect="thermal", thermal_gap=0.5))])
    q.replace(p)
    n0 = len(C.thermal_halos(load(p), C.stage_info(load(p), _cell(load(p)))))
    text = p.read_text()
    i = text.index('(property "Reference" "U1"')
    j = text.rindex("(footprint", 0, i)
    p.write_text(text[:j] + text[j:i].replace("(layer", "(zone_connect 2)\n\t\t(layer", 1) + text[i:])
    C._THERMAL.clear()
    b = load(p)
    n1 = len(C.thermal_halos(b, C.stage_info(b, _cell(b))))
    assert n1 < n0


def test_via_pitch_from_board_hole_rules(tmp_path):
    b = load(_board(tmp_path))
    b.rules.hole_to_hole, b.rules.hole_clearance = 0.6, 0.0
    assert C.via_pitch(b, 0.6, 0.3, 0.2) == pytest.approx(0.9)     # drill + hole-to-hole
    b.rules.hole_to_hole = 0.25
    assert C.via_pitch(b, 0.6, 0.3, 0.2) == pytest.approx(0.8)     # pad + clearance


def test_stage_vias_are_written_free(tmp_path):
    # KiCad re-nets a non-free via from the copper it touches on load; stage vias keep the net they were placed on
    t = C.via_text("+3V3", 1.0, 2.0, 0.6, 0.3, "u-1")
    assert "(free yes)" in t and '(net "+3V3")' in t and "(locked" not in t
    p = _board(tmp_path)
    b = load(p)
    out = tmp_path / "s.kicad_pcb"
    r = C.synthesize(p, out, _cell(b), board=b, fills={}, n_vias=4)
    text = out.read_text()
    assert r["added"]["vias"] >= 1 and text.count("(free yes)") == r["added"]["vias"]
    assert len(load(out).vias) == len(b.vias) - r["removed"]["vias"] + r["added"]["vias"]


def test_cut_drops_a_stage_via_a_moved_pad_crowds(tmp_path):
    # a VIN via 0.05 mm from C2's +3V3 pad (as if C2 had moved beside it) goes in the cut; one far from pads stays
    b0 = load(_board(tmp_path / "0", extra=()))
    c2 = [f for f in b0.footprints if f.ref == "C2"][0]
    pad = [q for q in c2.pads if q.net == "+3V3"][0]
    from haslam.route.critical_recheck import pad_poly
    pp = pad_poly(c2, pad, "F.Cu")
    x0, y0, x1, y1 = pp.bounds
    p = _board(tmp_path, extra=())
    q = p.with_name("v.kicad_pcb")
    near, far = (x1 + 0.05 + 0.3, (y0 + y1) / 2), (x1 + 4.0, y1 + 4.0)
    append_items(p, q, vias=[("VIN", near[0], near[1], 0.6, 0.3, "via-near", False),
                             ("VIN", far[0], far[1], 0.6, 0.3, "via-far", False)])
    q.replace(p)
    b = load(p)
    info = C.stage_info(b, _cell(b))
    R = box(90, 90, 160, 140)
    _t, rm_v, _z, _k = C.cut_plan(b, info, R, {}, trims={}, pads=C.PadIndex(b, "F.Cu"))
    assert "via-near" in rm_v and "via-far" not in rm_v


def test_soft_cut_seeds_a_staying_pour_only_at_the_region_edge(tmp_path):
    # a board GND pour over the stage that also feeds pads off it stays; in the soft cut its fill is a seed only in
    # the edge strip given (one raster pixel), not inside the region
    p = _board(tmp_path, extra=())
    q = p.with_name("z.kicad_pcb")
    ring = [(100.0, 100.0), (150.0, 100.0), (150.0, 125.0), (100.0, 125.0)]
    append_items(p, q, zones=[("GND", "F.Cu", [ring], "board-gnd", 0, 0.2, dict(connect="thermal", thermal_gap=0.5))])
    q.replace(p)
    b = load(p)
    info = C.stage_info(b, _cell(b))
    R = C.region_of(b, info, 1.0)
    fill = {"GND": {"F.Cu": [box(100.0, 100.0, 150.0, 125.0)]}}
    from shapely.ops import unary_union
    _t, _v, rm_z, hard = C.cut_plan(b, info, R, fill)
    _t, _v, _z, soft = C.cut_plan(b, info, R, fill, soft=0.05)
    assert not rm_z                                         # it feeds pads off the stage: it stays
    hz = unary_union(hard["GND"]).area
    sz = unary_union(soft["GND"]).area
    assert sz < 0.05 * R.length + 1e-6 < hz                 # a one-pixel strip along the edge, not the fill


def test_port_route_joins_a_network_left_outside_the_region(tmp_path):
    # a VIN track that ends 2 mm off the stage region (its old connection went through parts that moved): the port
    # joins it to the region with a VIN track clear of other nets; a piece already in the region needs none
    b0 = load(_board(tmp_path / "0", extra=()))
    info0 = C.stage_info(b0, _cell(b0))
    R0 = C.region_of(b0, info0, 1.0)
    x0, y0, x1, y1 = R0.bounds
    a, e = (x1 + 2.0, (y0 + y1) / 2), (x1 + 6.0, (y0 + y1) / 2)
    p = _board(tmp_path, tracks=[("VIN", "F.Cu", 0.3, a, e)], extra=())
    b = load(p)
    info = C.stage_info(b, _cell(b))
    R = C.region_of(b, info, 1.0)
    r = C.port_route(b, info, R, {}, "VIN", e, 0.05)
    assert r is not None and r["tracks"] and not r["seed"].is_empty
    from shapely.ops import unary_union
    route = unary_union([LineString([s[3], s[4]]).buffer(s[2] / 2) for s in r["tracks"]])
    assert route.intersects(R) and route.distance(LineString([a, e])) < 0.05
    inside = [t for t in b.tracks if t.net == "VIN" and R.intersects(LineString([t.start, t.end]))]
    if inside:
        q = inside[0].start
        assert C.port_route(b, info, R, {}, "VIN", q, 0.05) is None


def test_satellite_via_a_moved_pad_crowds_is_relocated(tmp_path):
    # a BST via 0.05 mm from C1's GND pad (as if C1 had moved beside it), with a B.Cu BST track ending on it: the
    # via moves to the nearest legal spot, a B.Cu track joins the old spot to it, and the old via goes
    b0 = load(_board(tmp_path / "0"))
    c1 = [f for f in b0.footprints if f.ref == "C1"][0]
    gp = [q for q in c1.pads if q.net == "GND"][0]
    from haslam.route.critical_recheck import pad_poly
    x0, y0, x1, y1 = pad_poly(c1, gp, "F.Cu").bounds
    vx, vy = (x0 + x1) / 2, y0 - 0.05 - 0.3
    p = _board(tmp_path, tracks=[(BST, "B.Cu", 0.25, (vx, vy), (vx, vy - 3.0))])
    q = p.with_name("v.kicad_pcb")
    append_items(p, q, vias=[(BST, vx, vy, 0.6, 0.3, "bst-via", False)])
    q.replace(p)
    b = load(p)
    info = C.stage_info(b, _cell(b))
    R = C.region_of(b, info, 1.5)
    pads = C.PadIndex(b, "F.Cu")
    res = C.satellite_plan(b, info, R, {}, pads, 0.05)
    assert "bst-via" in res["removed"]
    (n, nx_, ny_, sz, _d), = res["vias"]
    assert n == BST and not pads.crowds(Point(nx_, ny_).buffer(sz / 2), BST)
    links = [t for t in res["tracks"] if t[1] == "B.Cu"]
    assert links and links[0][3] == (vx, vy) and links[0][4] == (nx_, ny_)


def test_joined_copper_groups_pieces_joined_on_another_layer(tmp_path):
    # two VIN vias in the stage region joined by a B.Cu VIN track form one group; a third VIN via with nothing on
    # B.Cu is a group of its own
    b0 = load(_board(tmp_path / "0", extra=()))
    info0 = C.stage_info(b0, _cell(b0))
    R0 = C.region_of(b0, info0, 1.0)
    c = R0.centroid
    a, e, f = (c.x - 6.0, c.y + 2.0), (c.x + 6.0, c.y + 2.0), (c.x - 6.0, c.y - 2.0)
    p = _board(tmp_path, tracks=[("VIN", "B.Cu", 0.3, a, e)], extra=())
    q = p.with_name("v.kicad_pcb")
    append_items(p, q, vias=[("VIN", a[0], a[1], 0.6, 0.3, "va", False), ("VIN", e[0], e[1], 0.6, 0.3, "ve", False),
                             ("VIN", f[0], f[1], 0.6, 0.3, "vf", False)])
    q.replace(p)
    b = load(p)
    info = C.stage_info(b, _cell(b))
    R = C.region_of(b, info, 1.0)
    groups = C.joined_copper(b, info, R, {}, grid=0.05)["VIN"]
    ga = [g for g in groups if g.contains(Point(a))]
    assert len(ga) == 1 and ga[0].contains(Point(e)) and not ga[0].contains(Point(f))


# ----------------------------------------------------------------------------- heat: thermal vias
def test_thermal_vias_in_pad_and_ring(tmp_path):
    # a 3 x 3 mm GND thermal pad over a B.Cu GND plane: vias in the pad at the board's hole-to-hole pitch, inside the
    # plane, as many as asked and fit; under "forbid", in a ring in the GND pour around the pad instead
    from types import SimpleNamespace
    b = load(_board(tmp_path))
    info = C.stage_info(b, _cell(b))
    pad = box(140.0, 100.0, 143.0, 103.0)
    tp = [(SimpleNamespace(ref="UX"), SimpleNamespace(net="GND", number="9"), pad)]
    fills = {"GND": {"B.Cu": [box(135.0, 95.0, 150.0, 110.0)]}}
    size, drill, clr = 0.6, 0.3, 0.2
    v = C.thermal_vias(b, info, fills, tp, 6, size, drill, clr, {}, mode="allow")
    assert len(v) == 6 and all(r == "UX.9" for *_x, r in v)
    pitch = drill + b.rules.hole_to_hole
    pts = [(x, y) for _n, x, y, _r in v]
    assert all(pad.buffer(-size / 2 + 1e-6).contains(Point(q)) for q in pts)
    assert min(math.dist(a, c) for i, a in enumerate(pts) for c in pts[i + 1:]) >= pitch - 1e-9
    assert C.thermal_vias(b, info, {}, tp, 6, size, drill, clr, {}) == []           # no plane to land in: none
    pour = {"GND": box(137.0, 97.0, 146.0, 106.0)}
    ring = C.thermal_vias(b, info, fills, tp, 4, size, drill, clr, pour, mode="forbid")
    assert len(ring) == 4 and not any(pad.buffer(size / 2).contains(Point(x, y)) for _n, x, y, _r in ring)


def test_spread_area_stays_out_of_other_copper(tmp_path):
    # the pad net's copper beyond R within the spread distance, less another net's fill (by the clearance)
    b = load(_board(tmp_path))
    info = C.stage_info(b, _cell(b))
    R = box(100.0, 100.0, 110.0, 110.0)
    pad = box(108.0, 104.0, 110.0, 106.0)
    foreign = box(111.0, 104.0, 112.0, 106.0)
    g = C.spread_area(b, info, R, {"FOREIGN": {"F.Cu": [foreign]}}, {}, "GND", pad, 3.0, 0.2)
    assert g is not None and not g.intersects(R.buffer(-1e-6))
    assert g.distance(foreign) >= 0.2 - 1e-6
    assert pad.buffer(3.0 + 1e-6).contains(g)
    assert C.spread_area(b, info, R, {}, {}, "GND", pad, 0.0, 0.2) is None


def test_soft_spread_zone_is_lowest_priority_and_pad_override(tmp_path):
    # the spread zone keeps priority 0 while every other zone moves one up (order kept); a pad's zone_connect
    # override is written into its pad block and read back
    p = _board(tmp_path, extra=())
    q = p.with_name("z.kicad_pcb")
    append_items(p, q, zones=[("GND", "F.Cu", [[(100, 100), (110, 100), (110, 110)]], "a", 0, 0.2, None),
                              ("VIN", "F.Cu", [[(100, 100), (110, 100), (110, 110)]], "b", 3, 0.2, None)])
    q.replace(p)
    C._append_zones(p, [("GND", "F.Cu", [[(101, 101), (105, 101), (105, 105)]], "haslam-pst:c:spread", 0, 0.15,
                         "spread-uid")])
    C._raise_zone_priorities(p, keep=["spread-uid"])
    pr = {z.name: z.priority for z in load(p).zones}
    assert pr["haslam-pst:c:spread"] == 0 and pr["a"] == 1 and pr["b"] == 4
    b = load(p)
    fp = [f for f in b.footprints if f.ref == "U1"][0]
    pad = fp.pads[0]
    assert pad.uuid and C._set_pad_zone_connect(p, pad.uuid, 2)
    C._THERMAL.clear()
    th = C.thermal_settings(load(p))
    assert th["pads"][(fp.uuid, 0)]["connect"] == "solid"
    assert C._set_pad_zone_connect(p, pad.uuid, 1)            # replaced, not doubled
    assert p.read_text().count("(zone_connect") == 1


# ----------------------------------------------------------------------------- repair stops
def _fake_checks(monkeypatch, errors):
    """legal.check always failing with `errors` ([(type, [item description])]); returns the list of its calls."""
    calls = []

    def fake_check(path, cell_, ref, repairs=None):
        calls.append(Path(path).name)
        errs = [dict(type=t, items=[dict(net=None, pos=(110.0 + k, 115.0), uuid=f"e{k}", description=d)
                                    for k, d in enumerate(items)]) for t, items in errors]
        new = {}
        for t, _ in errors:
            new[t] = new.get(t, 0) + 1
        return dict(ok=False, unconnected_nets=[], new_errors=new, stage_nets_open=[], unconnected=[], errors=errs,
                    repairs=list(repairs or []))
    monkeypatch.setattr(legal, "check", fake_check)
    return calls


def test_repair_stops_at_a_fixed_point(monkeypatch, tmp_path):
    # the same error at the same spot after the keep-out: round 2's moves repeat round 1's, so the loop stops there
    # (current code: 5 more identical syntheses and checks)
    p = _board(tmp_path)
    b = load(p)
    calls = _fake_checks(monkeypatch, [("clearance", ["Arc [GND] on F.Cu"])])
    r = C.synthesize(p, tmp_path / "s.kicad_pcb", _cell(b), board=b, fills={}, repair=True, reference_drc={})
    assert len(calls) == 2
    assert [m["action"] for m in r["repairs"]] == ["keepout_error"]
    assert r["repair_stop"] == dict(reason="fixed_point", round=1, moves=1)
    assert r["legal"]["ok"] is False


def test_repair_ends_at_once_on_part_geometry(monkeypatch, tmp_path):
    # errors that name only pads and footprints (two parts posed onto each other): no copper move reaches them
    p = _board(tmp_path)
    b = load(p)
    calls = _fake_checks(monkeypatch, [("courtyards_overlap", ["Footprint Q1", "Footprint C1"]),
                                       ("pth_inside_courtyard", ["PTH pad 2 [A] of Q1", "Footprint C1"]),
                                       ("shorting_items", ["PTH pad 3 [GND] of Q1", "PTH pad 1 [B] of C1"])])
    r = C.synthesize(p, tmp_path / "s.kicad_pcb", _cell(b), board=b, fills={}, repair=True, reference_drc={})
    assert len(calls) == 1 and r["repairs"] == []
    assert r["repair_stop"]["reason"] == "part_geometry" and r["repair_stop"]["round"] == 0
    assert r["repair_stop"]["errors"][0] == dict(type="courtyards_overlap", refs=["C1", "Q1"])


def test_part_errors_needs_every_item_a_part():
    # a track among the items (copper takes part): the repair goes on; something open: also
    res = dict(ok=False, unconnected_nets=[], unconnected=[],
               errors=[dict(type="courtyards_overlap", items=[dict(description="Footprint U1"),
                                                              dict(description="Footprint C1")]),
                       dict(type="clearance", items=[dict(description="Pad 1 [A] of C1 on F.Cu"),
                                                     dict(description="Track [B] on F.Cu, length 1 mm")])])
    assert C.part_errors(res) is None
    res["errors"] = res["errors"][:1]
    assert C.part_errors(res) == [dict(type="courtyards_overlap", refs=["C1", "U1"])]
    assert C.part_errors(dict(res, unconnected_nets=["A"])) is None


# ----------------------------------------------------------------------------- part conflicts from geometry
def _tht(x, ref="X1"):
    """A two-pin through-hole part (as J1) at (x, 112): its courtyard spans x +- 1.6, J1's 102.4 .. 105.6."""
    return (ref, "Conn", "Connector:Test_1x02", x, 112.0, 0.0,
            [("1", "VIN", 0.0, -1.0, 1.4, 1.4, "thru_hole", 0.8, "", "passive"),
             ("2", "GND", 0.0, 1.0, 1.4, 1.4, "thru_hole", 0.8, "", "passive")], (1.6, 2.4))


# x of the added part -> (type, refs) KiCad reports, with every check an error
CONFLICTS = {
    107.2: set(),                                                         # courtyards touching: legal
    106.5: {("courtyards_overlap", ("J1", "X1"))},                        # overlap, holes outside
    105.0: {("courtyards_overlap", ("J1", "X1")), ("pth_inside_courtyard", ("J1", "X1"))},   # holes both ways
}


def _conflict_board(tmp_path, x, severities=None):
    """The fixture with X1 at x; `severities` {check: severity} written to its project (default: none, KiCad's)."""
    p = write_board(tmp_path / f"c{x}", extra=(_tht(x),))
    if severities:
        import json
        pro = json.loads(p.with_suffix(".kicad_pro").read_text())
        pro["board"]["design_settings"].setdefault("rule_severities", {}).update(severities)
        p.with_suffix(".kicad_pro").write_text(json.dumps(pro, indent=2))
    return p


@pytest.mark.parametrize("x", sorted(CONFLICTS))
def test_part_conflicts_geometry(tmp_path, x):
    b = load(_conflict_board(tmp_path, x))
    got = {(c["type"], tuple(sorted(c["refs"]))) for c in legal.part_conflicts(b)}
    assert got == CONFLICTS[x]
    n = len(legal.part_conflicts(b))
    assert n == {107.2: 0, 106.5: 1, 105.0: 5}[x]     # one per overlap layer, one per hole in another courtyard
    x1 = next(f.uuid for f in b.footprints if f.ref == "X1")
    c1 = next(f.uuid for f in b.footprints if f.ref == "C1")
    assert len(legal.part_conflicts(b, parts={x1})) == n and legal.part_conflicts(b, parts={c1}) == []
    assert legal.part_conflicts(b, before=b) == []                       # the reference has them all already


HOLES_WARN = dict(pth_inside_courtyard="warning", npth_inside_courtyard="ignore")


def test_part_conflicts_follow_project_severity(tmp_path):
    b = load(_conflict_board(tmp_path, 105.0, severities=HOLES_WARN))
    assert {c["type"] for c in legal.part_conflicts(b)} == {"courtyards_overlap"}
    b = load(_conflict_board(tmp_path / "off", 105.0, severities=dict(HOLES_WARN, courtyards_overlap="ignore")))
    assert legal.part_conflicts(b) == []


def _has_kicad():
    from haslam.route import drc
    try:
        drc.kicad_cli()
        return True
    except drc.DrcError:
        return False


@pytest.mark.skipif(not _has_kicad(), reason="no kicad-cli")
@pytest.mark.parametrize("x", sorted(CONFLICTS))
@pytest.mark.parametrize("severities", [None, HOLES_WARN])
def test_part_conflicts_agree_with_kicad(tmp_path, x, severities):
    from collections import Counter
    from haslam.drc_items import item_ref
    from haslam.route import drc
    p = _conflict_board(tmp_path, x, severities)
    rep = drc.run(str(p), str(tmp_path / "drc.json"))
    types = set(legal.KICAD_DEFAULT_SEVERITY)
    kicad = Counter((v["type"], tuple(sorted(item_ref(it["description"]) for it in v["items"])))
                    for v in rep["violations"] if v["severity"] == "error" and v["type"] in types)
    ours = Counter((c["type"], tuple(sorted(c["refs"]))) for c in legal.part_conflicts(load(p)))
    assert ours == kicad
