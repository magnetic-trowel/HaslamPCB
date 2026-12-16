# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Escape channels of a stage's signal pads (haslam.stage.escape; PST4 through-nets): a held stage must leave every
controller pin a way to be connected. KiCad-free: the synthetic critical fixture board, zone fills given."""
import math

import pytest
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union

from critical_fixtures import write_board

from haslam.board.kicad_file import load
from haslam.board.model import Keepout
from haslam.circuit.brief import build
from haslam.route.critical_write import append_items, new_uuid
from haslam.stage import copper as C
from haslam.stage import escape as E

BST = "Net-(U1-BST)"
SW = "Net-(U1-SW)"
# a bootstrap cap beside U1 (BST pad at 123.02, 106.8; SW pad at 123.98, 106.8); U1.6 (BST) is at 122.31, 109.05
CBOOT = ("C6", "100nF", "Capacitor_SMD:C_0402_1005Metric", 123.5, 106.8, 0.0,
         [("1", BST, -0.48, 0.0, 0.56, 0.62, "smd", 0.0, "", "passive"),
          ("2", SW, 0.48, 0.0, 0.56, 0.62, "smd", 0.0, "", "passive")], (0.95, 0.5))
U16 = Point(122.31, 109.05)


def _setup(tmp_path, tracks=()):
    p = write_board(tmp_path / "b", extra=(CBOOT,))
    if tracks:
        q = p.with_name("t.kicad_pcb")
        append_items(p, q, tracks=[(n, lay, w, a, b, new_uuid(), False) for n, lay, w, a, b in tracks])
        q.replace(p)
    b = load(p)
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    info = C.stage_info(b, cell)
    return p, b, cell, info, C.region_of(b, info, 1.5)


def _stage_fills(path):
    fl = {}
    for z in load(path).zones:
        if (z.name or "").startswith(C.STAGE_ZONE_PREFIX):
            fl.setdefault(z.net, {}).setdefault(z.layers[0], []).append(z.outline)
    return fl


def _ring(gap=0.0):
    """A pour of another net on both layers around the stage's signal pads (U1.6 and C6.1), with a slot `gap` wide
    through it on the front."""
    hole = box(121.6, 106.2, 123.45, 109.55)
    ring = hole.buffer(1.2, join_style=2).difference(hole.buffer(0.25, join_style=2))
    front = ring.difference(box(122.3 - gap / 2, 100.0, 122.3 + gap / 2, 106.2)) if gap else ring
    return {"VIN": {"F.Cu": [front], "B.Cu": [ring]}}


def test_a_pad_ringed_by_a_pour_is_walled_and_a_slot_of_track_width_plus_clearances_frees_it(tmp_path):
    _p, b, _cell, info, R = _setup(tmp_path)
    w, _vs, _vd = E._spec(b, BST)
    clr = C.net_clearance(b, BST)
    assert E.walled(b, {}, info, R, internal=[BST]) == []                       # nothing in the way: U1.6 reaches C6.1
    shut = E.walled(b, _ring(), info, R)
    assert shut == [dict(net=BST, pad="U1.6", missing=["exit"])]               # the pads join, but neither gets out
    assert E.walled(b, _ring(), info, R, internal=[BST]) == []                 # a net that needs no way out is fine
    assert E.walled(b, _ring(gap=w + 2 * clr - 0.1), info, R, grid=0.025) == shut   # a slot too narrow for the track
    assert E.walled(b, _ring(gap=w + 2 * clr + 0.1), info, R, grid=0.025) == []     # one that fits it


def test_a_via_gets_out_where_the_layer_is_shut(tmp_path):
    _p, b, _cell, info, R = _setup(tmp_path)
    fills = _ring()
    front_only = {"VIN": {"F.Cu": fills["VIN"]["F.Cu"]}}
    win = R.buffer(2.0).envelope
    cu = list(b.stackup.copper)
    u1 = next(fp for fp in b.footprints if fp.ref == "U1")
    pad = next(p for p in u1.pads if p.number == "6")
    w, vs, vd = E._spec(b, BST)
    obst = E.obstacles(b, front_only, BST, win)
    beyond = win.difference(R)
    res = E.reach(obst, E.pad_start(u1, pad, cu), w, win, via=(vs, vd))
    assert E.reaches(res, beyond, on_layer=True) == [] and "B.Cu" in E.reaches(res, beyond)   # down, and out
    res = E.reach(obst, E.pad_start(u1, pad, cu), w, win, via=None)
    assert E.reaches(res, beyond) == []
    # attribution: without the pour the pad gets out on its own layer
    res = E.reach(obst, E.pad_start(u1, pad, cu), w, win, via=None, drop=lambda k, o, l: k == "fill")
    assert E.reaches(res, beyond) == ["F.Cu"]


def test_escape_honors_via_only_keepouts_and_allows_vias_in_track_only_areas(tmp_path):
    _p, b, _cell, info, region = _setup(tmp_path)
    fills = {"wall": {"F.Cu": _ring()["VIN"]["F.Cu"]}}
    u1 = next(fp for fp in b.footprints if fp.ref == "U1")
    pad = next(p for p in u1.pads if p.number == "6")
    w, size, drill = E._spec(b, BST)
    window = region.buffer(2.).envelope
    start = E.pad_start(u1, pad, b.stackup.copper)
    rule = Keepout("via-rule", "escape rule", ["F.Cu", "B.Cu"], window, vias=True)
    b.keepouts.append(rule)
    row, = E.channels(b, info, region, fills=fills)["nets"]
    assert row["status"] == "walled" and row["vias"] == 0
    rule.tracks, rule.vias = True, False
    obstacle = E.obstacles(b, {}, BST, window)
    _, sites = E._masks(E.Raster(window, .1), obstacle, start, w, (size, drill), None, None, 0., None)
    assert sites.any()


def test_power_escape_is_sized_on_the_inner_layer_it_traverses(tmp_path, monkeypatch):
    from haslam.route.critical_physics import ipc2221_dT

    monkeypatch.setenv("HASLAM_TRACK_HEAT", "ipc2221")
    _p, b, _cell, info, region = _setup(tmp_path)
    b.stackup.copper = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    b.stackup.cu_thickness = [.035, .0175, .0175, .035]
    wall = _ring()["VIN"]
    wall["In2.Cu"] = wall["B.Cu"]
    result = E.channels(b, info, region, fills={"wall": wall}, currents={BST: 2.})
    row, = result["nets"]
    assert row["status"] == "reserved"
    assert row["port"]["layer"] == "In1.Cu"
    inner_width, = {w for _, layer, w, *_ in result["tracks"] if layer == "In1.Cu"}
    assert ipc2221_dT(2., inner_width, .0175, internal=True) == pytest.approx(10.)
    assert row["port"]["w_mm"] == round(inner_width, 4)


def test_connected_stage_power_net_gets_an_interface_lane(tmp_path):
    _p, b, _cell, info, region = _setup(tmp_path)
    net = info["vin"]
    layers = list(b.stackup.copper)
    source = {}
    for fp in info["fps"]:
        for pad in fp.pads:
            if pad.net == net:
                for layer, geom in E.pad_start(fp, pad, layers).items():
                    source[layer] = source[layer].union(geom) if layer in source else geom
    route = E.channels(b, info, region, connected={net: source}, grid=0.1, shared_perimeter=True)
    port, = route["nets"]
    assert port["net"] == net and port["status"] == "reserved"
    assert port["port"]["layer"] in layers
    assert region.envelope.distance(Point(port["port"]["x"], port["port"]["y"])) > port["w_mm"] / 2


def test_external_approach_can_select_a_different_reachable_exit(tmp_path):
    _p, b, _cell, info, region = _setup(tmp_path)
    ports = []
    for direction in (-1.0, 1.0):
        rows = E.channels(b, info, region, grid=0.1, approach={BST: (direction, 0.0)})["nets"]
        escape = next(r for r in rows if r["net"] == BST)
        assert escape["status"] == "reserved"
        ports.append(escape["port"]["x"])
    assert ports[0] < ports[1]


def test_stage_pours_wall_the_bootstrap_pin_unless_channels_are_reserved(tmp_path):
    p, b, cell, _info, _R = _setup(tmp_path)
    r0 = C.synthesize(p, tmp_path / "s0.kicad_pcb", cell, board=b, fills={}, margin=1.5)
    assert "walled" not in r0 and r0["escapes"] == []                           # off by default
    b0 = load(tmp_path / "s0.kicad_pcb")
    i0 = C.stage_info(b0, cell)
    before = E.walled(b0, _stage_fills(tmp_path / "s0.kicad_pcb"), i0, C.region_of(b0, i0, 1.5), grid=0.025)
    assert before and before[0]["net"] == BST                                   # the diagnosis: the held pour walls it
    r1 = C.synthesize(p, tmp_path / "s1.kicad_pcb", cell, board=b, fills={}, margin=1.5, escapes=True)
    assert r1["walled"] == []
    (e,) = r1["escapes"]
    assert e["net"] == BST and e["status"] == "reserved" and e["exit"] and e["pads"] == ["U1.6", "C6.1"]
    assert e["priced_mm"] == 0.0 and e["vias"] == 0
    assert not r1["unreached"]                                                  # the stage's own nets still close
    # nothing is written for a channel: the same tracks and vias as without, only the pours differ
    b1 = load(tmp_path / "s1.kicad_pcb")
    assert not [t for t in b1.tracks if t.net == BST] and len(b1.vias) <= len(b0.vias) + 1
    # the stage's copper keeps its clearance from the channel's line, as from a track of the net
    clr = C.net_clearance(b, BST)
    lines = [LineString([a, bb]).buffer(w / 2) for _n, lay, w, a, bb in r1["channels"]["tracks"] if lay == "F.Cu"]
    stage = unary_union([z.outline for z in b1.zones if (z.name or "").startswith(C.STAGE_ZONE_PREFIX)
                         and "F.Cu" in z.layers])
    assert unary_union(lines).distance(stage) >= clr


def test_channel_keeps_clearance_from_pads_and_stays_off_the_switch_node_and_the_hot_loop(tmp_path):
    _p, b, _cell, info, R = _setup(tmp_path)
    ch = E.channels(b, info, R, {}, 0.05)
    (rec,) = ch["nets"]
    assert rec["status"] == "reserved" and rec["priced_mm"] == 0.0
    clr = C.net_clearance(b, BST)
    from haslam.route.critical_recheck import pad_poly
    others = unary_union([pad_poly(fp, q, "F.Cu") for fp in b.footprints for q in fp.pads
                          if q.net != BST and "F.Cu" in q.layers])
    lines = unary_union([LineString([a, bb]).buffer(w / 2) for _n, _l, w, a, bb in ch["tracks"]])
    assert lines.distance(others) >= clr - 1e-6
    own = unary_union([pad_poly(fp, q, "F.Cu") for fp in b.footprints for q in fp.pads if q.net == BST])
    sw_pads = [Point(q.x, q.y) for fp in info["fps"] for q in fp.pads if q.net == SW]
    for F in (E.priced_area(b, info), E.priced_area(b, info, R, 0.05)):        # straight tree, and the routed one
        assert all(F.buffer(1e-6).contains(pt) for pt in sw_pads)              # the switch node's tree is priced
    centre = unary_union([LineString([a, bb]) for _n, _l, _w, a, bb in ch["tracks"]])
    assert centre.difference(own).intersection(F).length < 0.05                # the centre line stays out of it
    # it ends beyond the region (the exit) and passes both pads
    ends = [Point(a) for _n, _l, _w, a, _b in ch["tracks"]] + [Point(bb) for _n, _l, _w, _a, bb in ch["tracks"]]
    assert any(not R.contains(pt) for pt in ends)
    assert lines.intersects(own.geoms[0]) and lines.intersects(own.geoms[1])
    # the slack the stage keeps beyond the line is the raster's resolution
    assert ch["slack"] == E.SLACK_PX * 0.05
    g = unary_union(E.channel_geoms(ch, "F.Cu"))
    assert g.area > lines.area and g.contains(lines.buffer(-1e-6))


def test_an_internal_net_is_joined_and_given_no_exit(tmp_path):
    _p, b, _cell, info, R = _setup(tmp_path)
    full = E.channels(b, info, R, {}, 0.05)["nets"][0]
    ch = E.channels(b, info, R, {}, 0.05, internal=[BST])
    (rec,) = ch["nets"]
    assert rec["exit"] is False and rec["status"] == "reserved" and rec["length_mm"] < full["length_mm"]
    assert all(R.contains(Point(a)) and R.contains(Point(bb)) for _n, _l, _w, a, bb in ch["tracks"])


def test_a_net_that_is_routed_already_gets_no_channel(tmp_path):
    _p, b, _cell, info, R = _setup(tmp_path, tracks=[(BST, "F.Cu", 0.25, (122.31, 109.05), (123.02, 106.8))])
    ch = E.channels(b, info, R, {}, 0.05)
    assert [r["status"] for r in ch["nets"]] == ["routed"] and not ch["tracks"]


def test_a_pad_no_channel_reaches_is_reported_walled(tmp_path):
    _p, b, _cell, info, R = _setup(tmp_path)
    # a pour of a net the stage does not carry all round, on both layers (the stage's own pours are drawn after the
    # channels and never count)
    assert E.channels(b, info, R, _ring(), 0.05)["nets"][0]["status"] == "reserved"
    ch = E.channels(b, info, R, {"OTHER": _ring()["VIN"]}, 0.05)
    (rec,) = ch["nets"]
    assert rec["status"] == "walled" and rec["walled"] == ["exit"]             # the pads still join inside the ring
    assert math.isclose(rec["priced_mm"], 0.0)


def test_search_holds_the_bootstrap_capacitor_and_its_net_needs_no_exit(tmp_path):
    import os
    import sys
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "research", "power"))
    import search as S
    from haslam.stage.poses import movable
    _p, b, cell, info, R = _setup(tmp_path)
    assert "C6" not in [fp.ref for fp in movable(b, cell, info)]               # as before, unless asked
    esc = S.internal_nets(b, cell)
    refs = {fp.uuid: fp.ref for fp in b.footprints}
    assert sorted(refs[u] for u in esc["held"]) == ["C1", "C2", "C6", "L1", "U1"] and esc["internal"] == [BST]
    ch = E.channels(b, info, R, {}, 0.05, held=esc["held"], internal=esc["internal"])
    (rec,) = ch["nets"]
    assert rec["pads"] == ["U1.6", "C6.1"] and not rec["exit"] and rec["status"] == "reserved"
    # a member the module does not hold gets no channel to where it stands, and its net must stay reachable
    held = [u for u in esc["held"] if refs[u] != "C6"]
    (rec,) = E.channels(b, info, R, {}, 0.05, held=held)["nets"]
    assert rec["pads"] == ["U1.6"] and rec["exit"]


def test_bootstrap_capacitor_is_posed_at_its_pin_and_exported_as_a_slot(tmp_path):
    from haslam.board import transform
    from haslam.stage import cells, macro
    from haslam import module as M
    p, b, cell, info, _R = _setup(tmp_path)
    c6 = next(fp for fp in b.footprints if fp.ref == "C6")
    u1 = next(fp for fp in b.footprints if fp.ref == "U1")
    out0, _n = cells.poses(b, cell, info)
    assert c6.uuid not in out0                                                  # not a member that moves by default
    out, notes = cells.poses(b, cell, info, bootstrap=True)
    assert notes["roles"]["C6"] == "bootstrap" and "C6" not in notes["unplaced"]
    x, y, r, side = out[c6.uuid]
    pad = {q.net: transform.pad_xy(c6, q, x, y, r, side) for q in c6.pads}
    # its pin pad nearer the bootstrap pin than where the part stood (the legal pose nearest the pin's outward exit;
    # the inductor is in the way of a closer one), its other pad turned toward the switch-node pin
    stood = next(q for q in c6.pads if q.net == BST)
    assert math.dist(pad[BST], (U16.x, U16.y)) < math.dist((stood.x, stood.y), (U16.x, U16.y)) - 0.3
    sw_pin = next((q.x, q.y) for q in u1.pads if q.net == SW)
    assert math.dist(pad[SW], sw_pin) < math.dist(pad[BST], sw_pin) + 0.96
    m0 = macro.export(str(p), cell, margin=1.5)
    assert "C6" not in [s["ref"] for s in m0["slots"]]
    m = macro.export(str(p), cell, margin=1.5, bootstrap=True)
    slot = next(s for s in m["slots"] if s["ref"] == "C6")
    assert sorted(q["net"] for q in slot["pads"]) == ["n6", "sw"]                # the anchor pin's role, not a net name
    plan = M.plan(b, m, "U1")
    assert "C6" in plan["refs"] and not plan["unmatched"]


def test_the_module_carries_the_stages_own_tracks(tmp_path):
    """A piece of stage copper a channel cuts off is joined by a jumper (via, back-layer track, via): the module must
    hold the track too, or the piece is open on the board the stage is held on."""
    from haslam.stage import macro
    p, _b, cell, _info, _R = _setup(tmp_path, tracks=[("GND", "B.Cu", 0.25, (118.0, 108.0), (120.0, 108.0)),
                                                       ("GND", "B.Cu", 0.25, (118.0, 108.0), (90.0, 108.0))])
    m = macro.export(str(p), cell, margin=1.5)
    (t,) = m["tracks"]                                    # the one wholly inside the stage region
    assert t["net"] == "gnd" and t["layer"] == "B.Cu" and t["width"] == 0.25
    assert (t["a"][0] - t["b"][0]) ** 2 + (t["a"][1] - t["b"][1]) ** 2 == __import__("pytest").approx(4.0)


def test_a_channel_the_stage_copper_closes_is_reported(tmp_path):
    p, b, cell, _info, _R = _setup(tmp_path)
    r = C.synthesize(p, tmp_path / "s.kicad_pcb", cell, board=b, fills={}, margin=1.5, escapes=True)
    ch = dict(tracks=[(n, lay, w, tuple(a), tuple(bb)) for n, lay, w, a, bb in r["channels"]["tracks"]], vias=[])
    out = load(tmp_path / "s.kicad_pcb")
    clr = lambda n: C.net_clearance(out, n)  # noqa: E731
    assert E.honoured(out, ch, clr) == []
    # a stage-net track laid across the channel afterwards (a route through a keep-out) closes it
    _n, lay, _w, a, bb = r["channels"]["tracks"][-1]
    mid = ((a[0] + bb[0]) / 2, (a[1] + bb[1]) / 2)
    q = tmp_path / "x.kicad_pcb"
    append_items(tmp_path / "s.kicad_pcb", q, tracks=[("GND", lay, 0.25, (mid[0] - 1, mid[1] - 1), (mid[0] + 1, mid[1] + 1),
                                                      new_uuid(), False)])
    (bad,) = E.honoured(load(q), ch, clr)
    assert bad["net"] == BST and bad["gap_mm"] == 0.0 and bad["clearance_mm"] == clr(BST)


def test_a_lane_is_sized_for_its_current_and_records_its_port(tmp_path):
    from haslam.route.critical_modules import DT_MAX_K
    from haslam.route.critical_physics import track_width
    _p, b, _cell, info, R = _setup(tmp_path)
    w0 = E._spec(b, BST)[0]
    (r0,) = E.channels(b, info, R, {}, 0.05)["nets"]
    assert r0["w_mm"] == round(w0, 4) and r0["current_A"] is None
    port = r0["port"]
    assert not R.contains(Point(port["x"], port["y"])) and port["layer"] in ("F.Cu", "B.Cu")
    I = 2.0                                      # a current the class width cannot carry at the heating limit
    want = track_width(I, dT=DT_MAX_K, t_mm=b.stackup.cu_thickness[0])
    assert want > w0
    ch = E.channels(b, info, R, {}, 0.05, currents={BST: I})
    (r1,) = ch["nets"]
    assert math.isclose(r1["w_mm"], round(want, 4), abs_tol=1e-4) and r1["port"]["current_A"] == I
    assert all(math.isclose(w, want) for _n, _l, w, _a, _b in ch["tracks"])


def test_a_sensitive_lane_keeps_away_from_the_switch_node_and_the_inductor_where_it_can(tmp_path):
    _p, b, _cell, info, R = _setup(tmp_path)
    V = E.victim_area(b, info, R, 0.05)
    l1 = next(fp for fp in b.footprints if fp.ref == "L1")
    assert all(V.contains(Point(q.x, q.y)) for fp in info["fps"] for q in fp.pads if q.net == SW)
    assert V.contains(Point(l1.x, l1.y))
    plain = E.channels(b, info, R, {}, 0.05)["nets"][0]
    vic = E.channels(b, info, R, {}, 0.05, victims=[BST])["nets"][0]
    assert vic["victim"] and vic["status"] == "reserved" and "victim_mm" in vic and "victim_mm" not in plain
    # its pads sit inside the area (beside the SW pin): the length there is no more than the plain lane's
    centre = unary_union([LineString([a, bb]) for _n, _l, _w, a, bb in
                          E.channels(b, info, R, {}, 0.05)["tracks"]])
    assert vic["victim_mm"] <= centre.intersection(V).length + 0.1


def test_the_module_reports_its_ports_and_lanes(tmp_path):
    from haslam.stage import macro
    p, b, cell, _info, _R = _setup(tmp_path)
    r = C.synthesize(p, tmp_path / "s.kicad_pcb", cell, board=b, fills={}, margin=1.5, escapes=True)
    m = macro.export(str(tmp_path / "s.kicad_pcb"), cell, margin=1.5, synth=r, currents={"vin": 0.5, "vout": 1.0})
    lane = [q for q in m["ports"] if q["kind"] == "lane"]
    assert [q["net"] for q in lane] == [BST] and lane[0]["w_mm"] > 0
    assert m["lanes"]["tracks"] and all(t["net"] == BST for t in m["lanes"]["tracks"])
    edge = {q["net"]: q for q in m["ports"] if q["kind"] == "edge"}
    # every stage net with pads off the stage has a port: the segments of the module's outer boundary its copper forms,
    # or, when other copper encloses it (exposed False), the point of its copper nearest that boundary
    assert set(edge) == {"vin", "vout", "gnd"}
    assert all(bool(q["segments"]) == q["exposed"] and (q["length_mm"] > 0) == q["exposed"] for q in edge.values())
    assert any(q["exposed"] for q in edge.values())
    if "vout" in edge:
        assert edge["vout"]["current_A"] == 1.0


def test_another_cells_stage_copper_is_planned_around_but_kept(tmp_path):
    p, b, cell, _info, _R = _setup(tmp_path)
    C.synthesize(p, tmp_path / "s.kicad_pcb", cell, board=b, fills={}, margin=1.5)
    text = (tmp_path / "s.kicad_pcb").read_text()
    tag = f"{C.STAGE_ZONE_PREFIX}{cell['id']}:"
    assert tag in text
    q = tmp_path / "o.kicad_pcb"
    q.write_text(text.replace(tag, f"{C.STAGE_ZONE_PREFIX}cell:other:"))       # as a first cell's copper
    for path, other in ((tmp_path / "s.kicad_pcb", False), (q, True)):
        bb = load(path)
        info = C.stage_info(bb, cell)
        held = []
        _t, _v, rm_z, _k = C.cut_plan(bb, info, C.region_of(bb, info, 1.5), {}, held_zones=held)
        ours = {z.uuid for z in bb.zones if (z.name or "").startswith(C.STAGE_ZONE_PREFIX) and z.net in info["nets"]}
        assert ours and ours <= set(rm_z)                    # planned around either way
        assert (set(held) == ours) if other else not held     # only another cell's are kept in the file
    C.synthesize(q, tmp_path / "s2.kicad_pcb", cell, board=load(q), fills={}, margin=1.5)
    names = [z.name or "" for z in load(tmp_path / "s2.kicad_pcb").zones]
    assert any(n.startswith(f"{C.STAGE_ZONE_PREFIX}cell:other:") for n in names) and any(n.startswith(tag) for n in names)


def test_fit_bounds_holds_everything_already_on_the_board(tmp_path):
    from haslam.stage import alone as AL
    p, b, cell, _info, _R = _setup(tmp_path, tracks=[("GND", "F.Cu", 0.25, (150.0, 140.0), (151.0, 140.0))])
    x0, y0, x1, y1 = AL.fit_bounds(load(p), cell, 1.0)
    assert x1 >= 151.0 and y1 >= 140.0


def test_a_switch_the_controller_drives_is_movable_when_asked(tmp_path):
    from haslam.stage.poses import is_driven, movable
    _p, b, cell, info, _R = _setup(tmp_path)
    c6 = next(fp for fp in b.footprints if fp.ref == "C6")
    # a part on a switch role with one pad on the stage's switch node and one on a net of the controller's
    cell2 = dict(cell, switches=dict(cell.get("switches") or {}, high=c6.uuid), controller=cell["controller"])
    info2 = dict(info, fps=list(info["fps"]) + ([c6] if c6 not in info["fps"] else []))
    assert is_driven(b, cell2, info2, c6)
    assert c6 not in movable(b, cell2, info2) and c6 in movable(b, cell2, info2, driven=True)
    l1 = next(fp for fp in b.footprints if fp.ref == "L1")
    assert not is_driven(b, cell2, info2, l1)                                  # not a switch


def test_a_lane_necks_to_the_legal_minimum_where_its_class_width_does_not_fit(tmp_path):
    """A fine-pitch pin of a wide net class (aravind's VREG_5V: 0.5 mm class, 0.5 mm pitch) was walled in every
    trial: the class width is KiCad's default, not a limit, and the router necks at pins. A lane that cannot leave
    at its class width leaves at the board's legal minimum (never below what its current needs)."""
    _p, b, _cell, info, R = _setup(tmp_path)
    nc = b.rules.netclasses[b.nets[BST].netclass]
    nc.track_width = 0.6
    b.rules.track_min = 0.15
    clr = C.net_clearance(b, BST)
    assert E.walled(b, _ring(gap=0.15 + 2 * clr + 0.1), info, R, grid=0.025) == []        # necked, it fits
    assert E.walled(b, _ring(gap=0.15 + 2 * clr - 0.1), info, R, grid=0.025) != []        # narrower than the neck


def test_source_contract_rejects_lost_or_reassigned_pads(tmp_path):
    from copy import deepcopy
    from haslam.stage.interface import Contract
    _, b, _, info, _ = _setup(tmp_path)
    ids = {fp.uuid for fp in info["fps"]}
    c = Contract(b, ids)
    core = deepcopy(b)
    core.footprints = [f for f in core.footprints if f.uuid in ids]
    c.check(core)
    f = core.footprints[0]
    pad = f.pads.pop()
    with pytest.raises(ValueError, match="pad identity"):
        c.check(core)
    f.pads.append(pad)
    pad.net += "-changed"
    with pytest.raises(ValueError, match="pad identity"):
        c.check(core)
    core.footprints.pop()
    with pytest.raises(ValueError, match="membership"):
        c.check(core)


def test_same_net_pad_blocks_vias_but_not_traces(tmp_path):
    _, b, _, _, region = _setup(tmp_path)
    obstacles = E.obstacles(b, {}, BST, region, allow_vip=False)
    assert any(k == "via_keepout" and g.covers(U16) for k, _, _, g in obstacles["F.Cu"])
    assert not any(k == "pad" and g.covers(U16) for k, _, _, g in obstacles["F.Cu"])
    allowed = E.obstacles(b, {}, BST, region)        # default: the design's "warn" (vias in pads reported)
    assert not any(k == "via_keepout" and g.covers(U16) for k, _, _, g in allowed["F.Cu"])


def test_via_drill_edge_not_just_center(tmp_path):
    from types import SimpleNamespace
    _, board, _, _, _ = _setup(tmp_path)
    via = SimpleNamespace(net=BST, x=123.34, y=106.8, drill=0.2)
    board.vias = [via]
    assert C.vias_in_pads(board, touch=True)[0][0] == "C6.1"
    assert not C.vias_in_pads(board)             # its centre is off the pad: "warn" lists centres in pads
    via.x += 0.2
    assert not C.vias_in_pads(board, touch=True)


def test_a_lane_through_another_nets_copper_pays_the_band_it_cuts(tmp_path, monkeypatch):
    _p, b, _cell, info, region = _setup(tmp_path)
    seen = []
    grid3 = E._grid3
    monkeypatch.setattr(E, "_grid3", lambda ok_t, ok_v, cost, via: seen.append(cost) or grid3(ok_t, ok_v, cost, via))
    w, _vs, _vd = E._spec(b, BST)
    clr = C.net_clearance(b, BST)
    gap = max(clr, C.net_clearance(b, "GND"))
    copper = box(121.0, 104.0, 124.0, 108.0)
    for entry, price in ((copper, (w + 2 * gap) / (w + 2 * clr)), ((copper, 0.3), 0.3)):
        seen.clear()
        E.channels(b, info, region, grid=0.1, copper_price={"GND": {"B.Cu": [entry]}}, skip=[SW])
        assert seen and max(c["B.Cu"].max() for c in seen) == pytest.approx(1.0 + price)
        assert min(c["B.Cu"].min() for c in seen) == pytest.approx(1.0)


def test_search_pitch_and_outline_room_come_from_the_rules(tmp_path):
    from haslam.stage import interface
    _p, b, _cell, info, _R = _setup(tmp_path)
    nets = [BST, info["vin"]]
    clr = min(C.net_clearance(b, n) for n in nets)
    assert E.raster_pitch(b, nets) == pytest.approx(clr / 2)
    lane = max(C.net_clearance(b, n) + max(E._spec(b, n)[1], *(E.lane_width(b, n, None, l) for l in b.stackup.copper))
               for n in nets)
    assert E.window_margin(b, nets, grid=0.1) == pytest.approx(lane + 0.8)
    room = interface.outline_margin(b, nets, grid=0.1)
    assert room == pytest.approx(2 * lane + 0.8 + 8 * clr / 2 + b.rules.edge_clearance)


def test_a_back_side_stage_is_written_front_side_up_and_held_on_its_own_side(tmp_path):
    """The module is in the anchor's frame, front side up: its coordinates are mirrored for a back-side anchor, so
    are its layers. Written with the board's own layer names, haslam.module.plan flipped them a second time and a
    back-side stage's copper was held on the far side from its parts."""
    from haslam import module as M
    from haslam.stage import macro
    p = write_board(tmp_path / "b", back=("U1", "C1", "C2", "L1", "C6"), extra=(CBOOT,))
    q = p.with_name("t.kicad_pcb")
    append_items(p, q, tracks=[("GND", "B.Cu", 0.25, (118.0, 108.0), (120.0, 108.0), new_uuid(), False)])
    q.replace(p)
    b = load(p)
    cell = [s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell"][0]
    m = macro.export(str(p), cell, margin=1.5)
    (t,) = m["tracks"]
    assert t["layer"] == "F.Cu"                           # the anchor's own side, named as the front
    plan = M.plan(b, m, "U1")
    assert {tr["layer"] for tr in plan["tracks"] if tr["net"] == "GND"} == {"B.Cu"}
