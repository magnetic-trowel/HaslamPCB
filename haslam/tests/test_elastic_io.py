# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.io: board -> Design geometry, nets, planes, modules; DRC report parsing; and, with KiCad,
the write round trip and the judge."""
from __future__ import annotations

import math
import shutil
from pathlib import Path

import pytest

from haslam.board import kicad_file, transform
from haslam.elastic import io
from haslam.elastic.model import Drawn, ViaSite
from haslam.place.legalize import pad_shape

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"
TOL = 1e-6


@pytest.fixture(scope="module")
def board():
    return kicad_file.load(str(FIXTURE), rules=True)


@pytest.fixture(scope="module")
def design():
    return io.load(FIXTURE)


def _body(d, ref):
    return next(b for b in d.bodies if ref in b.refs)


def _at_file_pose(body, fp):
    body.x, body.y, body.theta, body.side = fp.x, fp.y, fp.rot, fp.side


def _copper_layers(board, p):
    return {l for l in p.layers if l in board.stackup.copper}


def test_pads_reproduce_board_positions(board, design):
    """Every pad, at the footprint's file pose, lands where the board model puts it: front, back, rotated."""
    sides = set()
    for fp in board.footprints:
        b = _body(design, fp.ref)
        saved = (b.x, b.y, b.theta, b.side)
        _at_file_pose(b, fp)
        for p in fp.pads:
            q = next(q for q in b.pads if q.number == p.number)
            # the pad's library point through Body.to_board = its absolute position
            (x, y), = b.to_board([(p.lx, p.ly)])
            assert abs(x - p.x) < TOL and abs(y - p.y) < TOL, (fp.ref, p.number)
            # the copper polygon through Body.place = pad_shape placed by the board's transform
            want = transform.place_geom(pad_shape(p), fp.x, fp.y, fp.rot, fp.side)
            got = b.place(q.shape)
            assert got.symmetric_difference(want).area < 1e-9, (fp.ref, p.number)
            if p.shape in ("rect", "circle", "roundrect") and p.offset == (0.0, 0.0) and not p.outline:
                c = got.centroid
                assert abs(c.x - p.x) < TOL and abs(c.y - p.y) < TOL, (fp.ref, p.number)
            # layers at the body's side = the board's copper layers of the pad
            have = set(design.pad_layers(b, q))
            assert have == (set(board.stackup.copper) if q.through else _copper_layers(board, p)), (fp.ref, p.number)
            sides.add((fp.side, fp.rot % 90 != 0 or fp.rot != 0))
        b.x, b.y, b.theta, b.side = saved
    assert {s for s, _ in sides} == {"F", "B"}          # the fixture covers both sides, rotated parts too


def test_poses_movable_reset_locked_kept(board, design):
    """Anchored parts (locked, or carrying Edge.Cuts like the slot S1: part of the outline, which the benchmark's
    scorer holds fixed too) keep their file pose and are fixed; the rest start at the centre."""
    c = design.outline.centroid
    assert any(fp.edge_cuts and not fp.locked for fp in board.footprints)       # the fixture has one (S1)
    for fp in board.footprints:
        b = _body(design, fp.ref)
        if fp.locked or fp.edge_cuts:
            assert b.fixed and (b.x, b.y, b.theta, b.side) == (fp.x, fp.y, fp.rot, fp.side)
        else:
            assert not b.fixed
            assert (b.x, b.y, b.theta) == pytest.approx((c.x, c.y, 0.0)) and b.side == fp.side
        assert design.uuids[fp.ref] == fp.uuid
        assert b.part_poses == {fp.ref: (0.0, 0.0, 0.0, "F")}


def test_body_flags_and_degrades(design):
    assert _body(design, "J1").both_sides and not _body(design, "Y1").both_sides
    s1 = _body(design, "S1")
    assert s1.pads == [] and s1.outline.area > 0
    assert any("S1" in n for n in design.notes)
    assert any("ignored existing routing" in n for n in design.notes)
    assert design.source == str(FIXTURE)


def test_nets_from_classes(board, design):
    from haslam.route.legal_via import BoardVias
    nc = board.rules.netclasses
    for name, ns in design.nets.items():
        c = nc[board.nets[name].netclass]
        assert ns.clearance == pytest.approx(c.clearance)
        _w, lo, hi = BoardVias.of(board).track(name)
        # the class width, inside the resolved limits (SIG3, HS and Power: the HS rule's 10 mil maximum holds)
        assert ns.width >= min(c.track_width, hi if hi is not None else c.track_width) - TOL
        assert hi is None or ns.width <= hi + TOL
        assert ns.via_size == pytest.approx(c.via_diameter) and ns.via_drill == pytest.approx(c.via_drill)
        # the neck: the board minimum, raised to the net's resolved minimum (the fixture's hs_width rule: 0.15 mm)
        assert ns.neck <= ns.width and ns.neck == pytest.approx(min(max(board.rules.track_min, lo), ns.width))
        for bi, pi in ns.pins:
            assert design.bodies[bi].pads[pi].net == name
    assert design.min_clearance == pytest.approx(board.rules.clearance)
    assert design.edge_clearance == pytest.approx(board.rules.edge_clearance)
    assert design.layers == board.stackup.copper


def test_current_raises_width(monkeypatch):
    from haslam.physics.width import trace_width
    monkeypatch.setattr(io, "_currents", lambda *a, **k: {"VCC": 5.0})
    d = io.load(FIXTURE)
    assert d.nets["VCC"].current == 5.0
    assert d.nets["VCC"].width == pytest.approx(max(0.5, trace_width(5.0, 0.035, 10.)))
    assert d.nets["SIG2"].width == pytest.approx(0.15)


def test_planes_and_pours(board, design):
    """Every layer a net pours on is that net's plane layer, however much of the board the pour covers."""
    assert design.nets["GND"].plane and not design.nets["SIG1"].plane
    assert design.plane_layers == {"B.Cu": "GND"}
    z = next(z for z in board.zones if z.net == "GND")
    (net, layer, g), = design.pours
    assert (net, layer) == ("GND", "B.Cu")
    assert g.symmetric_difference(z.outline.intersection(design.outline)).area < 1e-9
    assert design.outline.buffer(1e-9).contains(g)
    pr = design.pour_rules[("GND", "B.Cu")]
    assert pr["clearance"] == pytest.approx(z.clearance) and pr["connect"] == z.connect


def _with_dru(tmp_path, extra):
    for f in FIXTURE.parent.glob("fixture.*"):
        shutil.copy2(f, tmp_path / f.name)
    dru = tmp_path / "fixture.kicad_dru"
    dru.write_text(dru.read_text() + extra)
    return tmp_path / "fixture.kicad_pcb"


def test_pair_clearance_rules(tmp_path, design):
    # net classes: Power 0.3, HS 0.2; the fixture's custom rule raises the Power class to 0.3
    assert design.pair_clearance("SIG1", "SIG2") == pytest.approx(0.2)
    assert design.pair_clearance("VCC", "SIG1") == pytest.approx(0.3)
    assert design.pair_clearance("SIG2", "SIG1") == design.pair_clearance("SIG1", "SIG2")
    d = io.load(_with_dru(tmp_path, '(rule "far"\n\t(condition "A.NetName == \'SIG1\' && B.NetName == \'SIG2\'")'
                                    '\n\t(constraint clearance (min 0.77mm)))\n'
                                    '(rule "pth"\n\t(condition "A.Type == \'Pad\' && A.isPlated()")'
                                    '\n\t(constraint hole_clearance (min 0.33mm)))\n'))
    assert d.pair_clearance("SIG1", "SIG2") == pytest.approx(0.77)
    assert d.pair_clearance("SIG2", "SIG1") == pytest.approx(0.77)        # conditions are commutative
    assert d.pair_clearance("SIG1", "GND") == pytest.approx(0.2)
    assert d.hole_rules["hole_clearance_pth"] == pytest.approx(0.33)
    assert d.hole_clearance >= 0.33
    assert d.hole_rules["via_diameter_min"] > 0 and d.hole_rules["via_drill_min"] > 0


def test_tension_from_brief(monkeypatch):
    d = io.load(FIXTURE)
    assert d.nets["GND"].tension == io.SUPPLY_TENSION
    assert all(n.tension in (io.HOT_TENSION, io.SIGNAL_TENSION, io.SUPPLY_TENSION) for n in d.nets.values())
    monkeypatch.setattr(io, "_brief_tensions", lambda b, notes: (None, {"SIG1": io.HOT_TENSION}))
    assert io.load(FIXTURE).nets["SIG1"].tension == io.HOT_TENSION


MODULE = [{"name": "M1", "parts": {"U1": [0, 0, 0, "F"], "R1": [6, 1.5, 37.5, "B"], "Y1": [-5, 2, 90, "F"]},
           "copper": [{"net": "GND", "layers": ["F.Cu"], "outline": [[0, 2], [3, 2], [3, 3], [0, 3]]}],
           "vias": [{"net": "GND", "x": 1.5, "y": 4.0, "size": 0.6, "drill": 0.3}], "angles": None}]


@pytest.mark.parametrize("pose", [(30.0, 20.0, 0.0, "F"), (12.5, 31.0, 37.5, "F"), (40.0, 10.0, 210.0, "B")])
def test_module_is_rigid(board, pose):
    d = io.load(FIXTURE, modules=MODULE)
    m = _body(d, "U1")
    assert m.name == "M1" and set(m.refs) == {"U1", "R1", "Y1"} and len(m.copper) == 2
    assert all(_body(d, r) is m for r in ("R1", "Y1"))
    assert m.outline.contains(m.copper[0].shape.buffer(-1e-6))
    m.x, m.y, m.theta, m.side = pose
    for ref in m.refs:
        fp = board.footprint(ref)
        x, y, rot, side = m.part_pose(ref)
        for p in fp.pads:
            q = next(q for q in m.pads if q.ref == ref and q.number == p.number)
            want = transform.place_geom(pad_shape(p), x, y, rot, side)
            assert m.place(q.shape).symmetric_difference(want).area < 1e-8, (ref, p.number)
            # front-side layer names inside the module: R1 sits upside down in the module
            if not q.through:
                own = {transform.flip_layer(l, 4) if fp.side == "B" else l for l in _copper_layers(board, p)}
                at = own if side == "F" else {transform.flip_layer(l, 4) for l in own}
                assert set(d.pad_layers(m, q)) == at, (ref, p.number)
    # pins of module pads point at the module body
    bi = d.bodies.index(m)
    assert any(b == bi for b, _ in d.nets["SIG3"].pins)


def test_module_with_anchored_part_is_pinned_where_it_sits(board):
    """A module holding a locked part is fixed at the pose that keeps that part at its file pose (it used to be
    placed like any module, moving the locked part)."""
    u6 = board.footprint("U6")
    assert u6.locked
    d = io.load(FIXTURE, modules=[{"name": "M", "parts": {"U6": [0, 0, 0, "F"], "R1": [4, 2, 90, "B"]}}])
    m = _body(d, "U6")
    assert m.name == "M" and m.fixed
    x, y, rot, side = m.part_pose("U6")
    assert (x, y, side) == (pytest.approx(u6.x), pytest.approx(u6.y), u6.side)
    assert transform.norm_deg(rot) == pytest.approx(transform.norm_deg(u6.rot))
    # two anchored parts the module's frame cannot both keep in place: the module is not used
    d2 = io.load(FIXTURE, modules=[{"name": "M", "parts": {"U6": [0, 0, 0, "F"], "S1": [1, 1, 0, "F"]}}])
    assert _body(d2, "U6").name == "U6" and _body(d2, "U6").fixed and _body(d2, "S1").fixed
    assert any("module M" in n and "not used" in n for n in d2.notes)


def _edited(tmp_path, old, new, name="edited.kicad_pcb"):
    txt = FIXTURE.read_text()
    assert old in txt
    p = tmp_path / name
    p.write_text(txt.replace(old, new, 1))
    return p


def test_integrity_finds_what_the_scorer_rejects(tmp_path):
    """io.integrity: a copy is valid; an edited board zone, a moved locked part, a moved Edge.Cuts footprint are not."""
    assert io.integrity(FIXTURE, FIXTURE) == []
    z = _edited(tmp_path, '(connect_pads\n\t\t\t(clearance 0.3)', '(connect_pads yes\n\t\t\t(clearance 0.3)', "z.kicad_pcb")
    assert [p["code"] for p in io.integrity(FIXTURE, z)] == ["zone_changed"]
    u6 = kicad_file.load(str(FIXTURE)).footprint("U6")
    txt = FIXTURE.read_text()
    at = txt.index("(at ", txt.index(f'(uuid "{u6.uuid}")'))
    x = txt[at + 4:].split()[0]
    (tmp_path / "m.kicad_pcb").write_text(txt[:at + 4] + f"{float(x) + 1:g}" + txt[at + 4 + len(x):])
    probs = io.integrity(FIXTURE, tmp_path / "m.kicad_pcb")
    assert [(p["code"], p["item"]) for p in probs] == [("anchored_moved", "U6")]
    # fills are not compared (DRC refills every zone); numbers within SAME_TOL are equal
    f = _edited(tmp_path, '(clearance 0.3)', '(clearance 0.30000001)', "f.kicad_pcb")
    assert io.integrity(FIXTURE, f) == []


def test_module_missing_part_degrades():
    d = io.load(FIXTURE, modules=[{"name": "X", "parts": {"NOPE": [0, 0, 0, "F"], "U2": [0, 0, 0, "F"]}}])
    assert any("NOPE" in n for n in d.notes)
    assert _body(d, "U2").name == "X"


def test_parse_report_pushes(design):
    rep = {"violations": [
        {"type": "clearance", "severity": "error",
         "description": "Clearance violation (netclass 'Default' clearance 0.2000 mm; actual 0.1250 mm)",
         "items": [{"description": "Pad 1 [SIG1] of U1 on F.Cu", "pos": {"x": 10, "y": 11}},
                   {"description": "Pad 2 [GND] of U2 on F.Cu", "pos": {"x": 10.3, "y": 11}}]},
        {"type": "courtyards_overlap", "severity": "error", "description": "Courtyards overlap",
         "items": [{"description": "Footprint U3", "pos": {"x": 5, "y": 5}},
                   {"description": "Footprint U7", "pos": {"x": 6, "y": 5}}]},
        {"type": "copper_edge_clearance", "severity": "error",
         "description": "Board edge clearance violation (board setup constraints edge clearance 0.3000 mm; "
                        "actual 0.1000 mm)",
         "items": [{"description": "Pad 1 [SIG2] of Y1 on F.Cu", "pos": {"x": 1, "y": 2}},
                   {"description": "Segment on Edge.Cuts", "pos": {"x": 0, "y": 2}}]},
        {"type": "silk_overlap", "severity": "warning", "description": "", "items": []}],
        "unconnected_items": [{"type": "unconnected_items", "severity": "error", "description": "Missing connection",
                               "items": [{"description": "Pad 1 [SIG1] of U1 on F.Cu", "pos": {"x": 1, "y": 1}},
                                         {"description": "Pad 1 [SIG1] of U7 on F.Cu", "pos": {"x": 4, "y": 5}}]}]}
    r = io.parse_report(rep, design)
    assert r["counts"] == {"clearance": 1, "courtyards_overlap": 1, "copper_edge_clearance": 1}
    assert r["unconnected"] == [dict(net="SIG1", plane=False, a=(1.0, 1.0), b=(4.0, 5.0), refs=["U1", "U7"])]
    idx = {b.name: i for i, b in enumerate(design.bodies)}
    p0, p1, p2 = r["pushes"]
    assert (p0.a, p0.b, p0.mm, p0.source, p0.layer) == (idx["U1"], idx["U2"], pytest.approx(0.075), "drc", "F.Cu")
    assert (p1.a, p1.b, p1.mm) == (idx["U3"], idx["U7"], 0.1)
    assert (p2.a, p2.b, p2.mm, p2.pa) == (idx["Y1"], -1, pytest.approx(0.2), (1.0, 2.0))
    assert io.parse_report(rep)["pushes"] == []
    assert r["summary"] == dict(signal_unconnected=1, plane_unconnected=0, clearance=2, other=1)
    assert r["unconnected"][0]["plane"] is False
    rep["unconnected_items"][0]["items"] = [{"description": "Pad 2 [GND] of U1 on F.Cu", "pos": {"x": 1, "y": 1}},
                                            {"description": "Zone [GND] on B.Cu, priority 0", "pos": {"x": 2, "y": 2}}]
    rep["violations"].append({"type": "starved_thermal", "severity": "error",
                              "description": "Thermal relief connection to zone incomplete (layer B.Cu; zone min "
                                             "spoke count 2; actual 1)",
                              "items": [{"description": "Zone 'GND_B' [GND] on B.Cu, priority 0", "pos": {"x": 3, "y": 3}},
                                        {"description": "PTH pad 3 [VCC] of U4", "pos": {"x": 4, "y": 4}},
                                        {"description": "Via [GND] on F.Cu - B.Cu", "pos": {"x": 5, "y": 5}}]})
    r = io.parse_report(rep, design)
    assert r["summary"] == dict(signal_unconnected=0, plane_unconnected=1, clearance=2, other=2)
    pad, via = r["starved"]
    assert (pad["kind"], pad["ref"], pad["pad"], pad["net"]) == ("pad", "U4", "3", "VCC")
    assert (via["kind"], via["ref"], via["net"], via["layer"]) == ("via", "", "GND", "F.Cu")
    assert pad["zone"].startswith("Zone 'GND_B'")


def test_summary_cli(capsys):
    assert io.main(["info", str(FIXTURE)]) == 0
    out = capsys.readouterr().out
    assert "bodies   12" in out and "planes" in out


# ------------------------------------------------------------------------------------- with KiCad
def _kicad():
    try:
        from haslam.board import pcbnew_io
        from haslam.route import drc
        drc.kicad_cli()
        return pcbnew_io.available()
    except Exception:       # noqa: BLE001 - not configured
        return False


kicad = pytest.mark.skipif(not _kicad(), reason="KiCad (pcbnew + kicad-cli) not configured")


def _workdir(tmp_path):
    """KiCad runs in a container that sees only bound folders; HASLAM test runs bind tmp_path's parent or
    APPTAINER_BIND. Copy the fixture with its project there."""
    import os
    base = os.environ.get("APPTAINER_BIND")
    d = Path(base.split(",")[0].split(":")[0]) / f"elastic-io-test-{os.getpid()}" if base else tmp_path
    d.mkdir(parents=True, exist_ok=True)
    for f in FIXTURE.parent.glob("fixture.*"):
        shutil.copy2(f, d / f.name)
    return d


@kicad
def test_write_round_trip(tmp_path):
    d0 = _workdir(tmp_path)
    try:
        d = io.load(d0 / "fixture.kicad_pcb")
        u1, r1 = _body(d, "U1"), _body(d, "R1")
        u1.x, u1.y, u1.theta = 20.0, 15.0, 37.5
        r1.x, r1.y, r1.theta = 45.0, 30.0, 122.25
        drawn = Drawn(tracks=[{"net": "SIG1", "layer": "F.Cu", "a": [10.0, 30.0], "b": [20.0, 30.0], "width": 0.2}],
                      vias=[ViaSite("SIG1", 20.0, 30.0, 0.6, 0.3)])
        dst = d0 / "out" / "board.kicad_pcb"
        rep = io.write(d, drawn, dst)
        assert rep["tracks"] == 1 and rep["vias"] == 1 and rep["moved"] >= 2, rep
        assert dst.with_suffix(".kicad_pro").exists()
        b = kicad_file.load(str(dst))
        for ref in ("U1", "R1"):
            fp = b.footprint(ref)
            x, y, rot, side = _body(d, ref).part_pose(ref)
            assert (fp.x, fp.y, fp.side) == (pytest.approx(x, abs=1e-6), pytest.approx(y, abs=1e-6), side)
            assert transform.norm_deg(fp.rot) == pytest.approx(transform.norm_deg(rot), abs=1e-6)
            body = _body(d, ref)
            for p in fp.pads:
                q = next(q for q in body.pads if q.number == p.number)
                c = body.place(q.shape).centroid
                w = transform.place_geom(pad_shape(p), fp.x, fp.y, fp.rot, fp.side).centroid
                assert math.hypot(c.x - w.x, c.y - w.y) < 1e-5
        assert any(t.net == "SIG1" and t.start == pytest.approx((10.0, 30.0)) for t in b.tracks)
        assert any(v.net == "SIG1" and (v.x, v.y) == pytest.approx((20.0, 30.0)) for v in b.vias)
        assert b.footprint("U6").x == 40.0          # the locked part stayed
    finally:
        if d0 != tmp_path:
            shutil.rmtree(d0, ignore_errors=True)


@kicad
def test_judge_unconnected_and_stacked(tmp_path):
    d0 = _workdir(tmp_path)
    try:
        d = io.load(d0 / "fixture.kicad_pcb")
        # spread the movable parts on a grid; the board has no tracks then: nets are open
        spots = [(10 + 10 * (i % 5), 8 + 12 * (i // 5)) for i in range(len(d.bodies))]
        for b, (x, y) in zip(d.bodies, spots):
            if not b.fixed:
                b.x, b.y = x, y
        dst = d0 / "spread" / "board.kicad_pcb"
        io.write(d, Drawn(), dst)
        r = io.judge(dst, d)
        assert any(u["net"] == "SIG1" for u in r["unconnected"]), r["unconnected"][:3]
        # two parts stacked on one spot: courtyards and copper collide
        _body(d, "U2").x, _body(d, "U2").y = _body(d, "U1").x, _body(d, "U1").y
        dst2 = d0 / "stacked" / "board.kicad_pcb"
        io.write(d, Drawn(), dst2)
        r2 = io.judge(dst2, d)
        types = set(r2["counts"])
        assert types & {"clearance", "shorting_items", "courtyards_overlap"}, r2["counts"]
        i1, i2 = d.bodies.index(_body(d, "U1")), d.bodies.index(_body(d, "U2"))
        assert any({p.a, p.b} == {i1, i2} for p in r2["pushes"])
    finally:
        if d0 != tmp_path:
            shutil.rmtree(d0, ignore_errors=True)


@kicad
def test_write_module_copper(tmp_path):
    d0 = _workdir(tmp_path)
    try:
        d = io.load(d0 / "fixture.kicad_pcb", modules=MODULE)
        m = _body(d, "U1")
        m.x, m.y, m.theta = 25.0, 20.0, 37.5
        dst = d0 / "mod" / "board.kicad_pcb"
        rep = io.write(d, Drawn(), dst)
        assert rep["zones"] == 1 and rep["vias"] == 1, rep
        b = kicad_file.load(str(dst))
        (vx, vy), = m.to_board([(1.5, 4.0)])
        assert any(v.net == "GND" and (v.x, v.y) == pytest.approx((vx, vy), abs=1e-6) for v in b.vias)
        z = next(z for z in b.zones if z.name.startswith("elastic:M1"))
        assert z.net == "GND" and z.layers == ["F.Cu"]
        assert z.outline.symmetric_difference(m.place(m.copper[0].shape)).area < 1e-5     # file keeps nm
        for ref in m.refs:
            x, y, rot, side = m.part_pose(ref)
            fp = b.footprint(ref)
            assert (fp.x, fp.y, fp.side) == (pytest.approx(x, abs=1e-6), pytest.approx(y, abs=1e-6), side)
    finally:
        if d0 != tmp_path:
            shutil.rmtree(d0, ignore_errors=True)


# ------------------------------------------------------------------------------------- ground-via slots
def test_ground_slots_modes():
    none = io.load(FIXTURE, ground_vias="none")
    auto = io.load(FIXTURE, ground_vias="auto")
    assert none.ground_slots == [] and all(not b.copper for b in none.bodies if len(b.refs) == 1)
    assert auto.ground_slots and io.load(FIXTURE, ground_vias="all").ground_slots
    for s in auto.ground_slots:
        b, b0 = auto.bodies[s["body"]], none.bodies[s["body"]]
        pad = b.pads[s["pad"]]
        assert auto.nets[pad.net].plane and not pad.through
        via = b.copper[s["copper"][0]]
        assert via.layers == ("*",) and via.net == pad.net
        assert b.outline.contains(via.shape) and b.outline.contains(b0.outline.buffer(-1e-9))
        # the part itself is unchanged: pads, poses
        assert [q.shape.wkt for q in b.pads] == [q.shape.wkt for q in b0.pads] and b.part_poses == b0.part_poses
        if len(s["copper"]) > 1:
            strap = b.copper[s["copper"][1]]
            assert strap.layers == pad.layers and strap.shape.intersects(pad.shape) and strap.shape.intersects(
                via.shape)
    assert "gnd vias" in io.summary(auto)


@kicad
def test_write_ground_slots(tmp_path):
    d0 = _workdir(tmp_path)
    try:
        d = io.load(d0 / "fixture.kicad_pcb", ground_vias="auto")
        slot = d.ground_slots[0]
        body = d.bodies[slot["body"]]
        if not body.fixed:
            body.x, body.y, body.theta = 30.0, 22.0, 33.0
        dst = d0 / "slots" / "board.kicad_pcb"
        rep = io.write(d, Drawn(), dst)
        assert rep["ground_vias"] == len(d.ground_slots) and rep["vias"] == 0 and rep["tracks"] == 0
        assert rep["straps"] == sum(1 for s in d.ground_slots if s["strap_width"] > 0) + sum(
            len(s.get("shares") or []) for s in d.ground_slots)
        b = kicad_file.load(str(dst))
        vias, tracks = io.slot_items(d, body)
        v = vias[0]
        assert any(w.net == slot["net"] and (w.x, w.y) == (pytest.approx(v.x, abs=1e-5), pytest.approx(v.y, abs=1e-5))
                   for w in b.vias)
        for t in tracks:
            assert any(x.net == t["net"] and x.layer == t["layer"] and x.end == pytest.approx(tuple(t["b"]), abs=1e-5)
                       for x in b.tracks)
        ref = body.refs[0]
        fp = b.footprint(ref)
        x, y, rot, side = body.part_pose(ref)
        assert (fp.x, fp.y, fp.side) == (pytest.approx(x, abs=1e-6), pytest.approx(y, abs=1e-6), side)
        for p in fp.pads:
            q = next(q for q in body.pads if q.number == p.number)
            c = body.place(q.shape).centroid
            w = transform.place_geom(pad_shape(p), fp.x, fp.y, fp.rot, fp.side).centroid
            assert math.hypot(c.x - w.x, c.y - w.y) < 1e-5
    finally:
        if d0 != tmp_path:
            shutil.rmtree(d0, ignore_errors=True)
