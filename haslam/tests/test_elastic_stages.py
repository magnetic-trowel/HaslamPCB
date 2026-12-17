# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.stages: a converter stage as one rigid module with ports, keep areas and its own ground."""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import pytest
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union

from haslam.elastic import grounds, io, plan, stages
from haslam.elastic.grounds import local
from haslam.elastic.model import ALL

FIXTURE = Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"

# U1 is the anchor; U3 sits 4 mm to its right. GND copper joins U1.2 and U3.2 on F.Cu, VCC copper joins U1.3 and U3.3
# (through pads); one GND via; the return keep on B.Cu under both
STAGE = {
    "schema": "haslam.module/1", "ext": "haslam.elastic.stage/1", "name": "stage:U1", "cells": ["c1"],
    "anchor": {"ref": "U1"},
    "parts": {"U1": [0, 0, 0, "F"], "U3": [4, 0, 0, "F"]},
    "copper": [
        {"net": "GND", "layers": ["F.Cu"], "outline": [[0.5, -0.35], [5.9, -0.35], [5.9, 0.35], [0.5, 0.35]],
         "holes": [], "priority": 0, "kind": "fill"},
        {"net": "VCC", "layers": ["F.Cu"], "outline": [[0, 1.0], [4.6, 1.0], [4.6, 1.6], [0, 1.6]],
         "holes": [], "priority": 1, "kind": "fill"}],
    "vias": [{"net": "GND", "x": 3.3, "y": 0.0, "size": 0.6, "drill": 0.3}],
    "keep": [{"cell": "c1", "layers": ["B.Cu"], "outline": [[-1, -1], [6, -1], [6, 2], [-1, 2]], "nets": ["GND"]}],
    "ports": [{"net": "VCC", "role": "vin", "cell": "c1", "layer": "F.Cu", "x": 4.6, "y": 1.3, "dir": [1, 0],
               "current_A": 1.0},
              {"net": "GND", "role": "gnd", "cell": "c1", "layer": "F.Cu", "x": 3.0, "y": 0.0, "dir": [0, -1],
               "current_A": 1.0}],
    "internal_nets": [], "angles": None, "quotes": {"c1": {"L_nH": 1.0}},
}


def _stage_body(d):
    return next(b for b in d.bodies if getattr(b, "stage", None) is not None)


def _pad(b, ref, num):
    return next(i for i, p in enumerate(b.pads) if p.ref == ref and p.number == num)


@pytest.fixture()
def design(tmp_path):
    f = tmp_path / "stages.json"
    f.write_text(json.dumps({"modules": [STAGE]}))        # stage_synth.py's file layout
    return io.load(FIXTURE, modules=stages.load_specs(f))


def test_spec_round_trip_ports(design):
    b = _stage_body(design)
    assert b.stage["interface"]["required"] > 0
    assert b.stage["interface"]["missing"] == []
    assert set(b.refs) == {"U1", "U3"} and b.stage["cells"] == ["c1"]
    ports = {p.port: (i, p) for i, p in enumerate(b.pads) if p.port}
    assert {"vin", "gnd"} <= set(ports) and set(ports) <= {"vin", "gnd", "esc"}
    vi, vp = ports["vin"]
    assert vp.net == "VCC" and vp.layers == ("F.Cu",) and not vp.number.isdigit()
    # the vin port is a square touching the VCC copper from outside, on the side the port faces, clear of other nets
    cu = next(c.shape for c in b.copper if c.net == "VCC")
    assert vp.shape.intersects(cu) and vp.shape.intersection(cu).area < 0.75 * vp.shape.area
    assert vp.shape.centroid.x > 4.6
    foe = [c.shape for c in b.copper if c.net != "VCC"] + [q.shape for q in b.pads if q.net not in ("VCC", "")]
    assert min(vp.shape.distance(f) for f in foe) >= stages.CLEAR - 1e-9
    gi, gp = ports["gnd"]
    assert gp.layers == (ALL,) and gp.shape.centroid.x == pytest.approx(3.3)      # on the module's ground via
    # the real pads the module copper joins are reached through the ports only
    assert {_pad(b, "U1", "2"), _pad(b, "U3", "2"), _pad(b, "U1", "3"), _pad(b, "U3", "3")} <= b.port_closed
    bi = design.bodies.index(b)
    assert [pi for bj, pi in design.nets["VCC"].pins if bj == bi] == [vi]
    assert [pi for bj, pi in design.nets["GND"].pins if bj == bi] == [gi]
    # a pin of a net with pins outside leaves by an escape: its port is the module's only SIG1 pin
    sig_ports = [i for i, p in enumerate(b.pads) if p.port == "esc" and p.net == "SIG1"]
    assert [pi for bj, pi in design.nets["SIG1"].pins if bj == bi] == sig_ports and len(sig_ports) == 1
    assert all(c.priority is not None for c in b.copper if ALL not in c.layers and not c.track)


@pytest.mark.parametrize("pose", [(30.0, 20.0, 0.0, "F"), (12.5, 31.0, 37.5, "F"), (40.0, 10.0, 210.0, "B")])
def test_moves_and_turns_rigidly(design, pose):
    b = _stage_body(design)
    b.x, b.y, b.theta, b.side = pose
    # copper, vias, ports and keep areas ride with the body
    gnd_cu = next(c for c in b.copper if c.net == "GND" and ALL not in c.layers)
    port = next(p for p in b.pads if p.port == "vin")
    u3 = b.pads[_pad(b, "U3", "2")]
    assert b.place(gnd_cu.shape).intersects(b.place(u3.shape))
    assert b.place(port.shape).intersects(b.place(unary_union([c.shape for c in b.copper if c.net == "VCC"])))
    keep = stages.keep_board(design)
    assert len(keep) == 1
    layer, poly, nets = keep[0]
    assert layer == ("F.Cu" if b.side == "B" else "B.Cu") and nets == ("GND",)
    want = b.place(Polygon([(-1, -1), (6, -1), (6, 2), (-1, 2)]))
    assert poly.symmetric_difference(want).area < 1e-9
    x, y, rot, side = b.part_pose("U3")
    (ex, ey), = b.to_board([(4.0, 0.0)])
    assert (x, y) == (pytest.approx(ex), pytest.approx(ey)) and side == b.side
    vs = io._module_vias(design, b)
    (vx, vy), = b.to_board([(3.3, 0.0)])
    assert len(vs) == 1 and (vs[0].x, vs[0].y) == (pytest.approx(vx), pytest.approx(vy))


def test_internal_nets_no_bands_and_band_ends_on_port(design):
    b = _stage_body(design)
    bi = design.bodies.index(b)
    conns, stubs, _served, _sig = plan._plan_nets(design)
    port_pads = {i for i, p in enumerate(b.pads) if p.port}
    for net, a, c in conns:
        ends = [e for e in (tuple(a), tuple(c)) if e[0] == bi]
        assert len(ends) < 2, (net, a, c)                       # nothing planned inside the module
        for e in ends:
            if net in ("VCC", "GND"):
                assert e[1] in port_pads, (net, a, c)           # a power net's band ends on its port
    vcc = [x for x in conns if x[0] == "VCC" and bi in (x[1][0], x[2][0])]
    assert vcc, "the VCC port joins the rest of VCC"
    assert not any(s[1][0] == bi and s[1][1] not in port_pads for s in stubs)   # no stub from a stage pad


def test_ground_scheme_keep_and_served(design):
    rep = grounds.apply(design, "none", log=None)
    assert "stage" in rep["spec"]                           # added by itself when a stage is present
    b = _stage_body(design)
    bi = design.bodies.index(b)
    design.ground_update(design, None)
    assert design.ground_keep and design.ground_keep[0][0] == "B.Cu"
    assert design.ground_served(bi, _pad(b, "U1", "2")) == "skip"
    port = next(i for i, p in enumerate(b.pads) if p.port == "esc")
    assert design.ground_served(bi, port) is None


def test_local_skips_stage_cells(tmp_path):
    brief = {"structures": [{"kind": "commutation_cell", "id": "c1", "gnd": "GND", "rail": "VCC",
                             "loop": [["U1", ["3"]], ["U3", ["3", "2"]], ["U1", ["2"]]]}]}
    plain = io.load(FIXTURE)
    plain.brief = brief
    assert any(g.kind == "cell" for g in local.find_groups(plain))
    staged = io.load(FIXTURE, modules=[STAGE])
    staged.brief = brief
    assert not any(g.kind == "cell" for g in local.find_groups(staged))


def test_stages_none_unchanged():
    from haslam.elastic import __main__ as M
    a = argparse.Namespace(modules=None, stages="none")
    assert M.stage_modules(a) == (None, None)
    a = argparse.Namespace(modules="m.json", stages="none")
    assert M.stage_modules(a) == ("m.json", None)
    d = io.load(FIXTURE)
    assert not any(getattr(b, "stage", None) is not None or any(p.port for p in b.pads) for b in d.bodies)
    assert all(not getattr(b, "port_closed", None) for b in d.bodies)
    rep = grounds.apply(d, "none", log=None)
    assert rep["spec"] == "none" and d.ground_schemes == []
    plain = {k: v for k, v in STAGE["copper"][0].items() if k not in ("priority", "holes")}   # a plain module's copper
    m = io.load(FIXTURE, modules=[{"name": "M", "parts": {"U1": [0, 0, 0, "F"]}, "copper": [plain]}])
    assert all(c.priority is None for b in m.bodies for c in b.copper)
    assert not any(getattr(b, "stage", None) is not None for b in m.bodies)


def test_variant_swaps_layout():
    s = dict(STAGE, alternatives=[{"parts": {"U1": [0, 0, 0, "F"], "U3": [0, 4, 90, "F"]}, "copper": [], "vias": [],
                                   "keep": [], "ports": [], "quotes": {}}])
    v = stages.variant(s, 1)
    assert v["parts"]["U3"] == [0, 4, 90, "F"] and v["variant"] == 1 and stages.variant(s, 0) is s
    d = io.load(FIXTURE, modules=[v])
    b = _stage_body(d)
    assert b.stage["variant"] == 1 and math.isclose(b.part_poses["U3"][2], 90.0)


def test_prioritized_escapes_follow_the_retry_order(monkeypatch):
    from shapely.geometry import box
    from haslam.elastic import escape
    from haslam.elastic.model import Body, PadShape

    visited = []

    def groups(body, net, layer):
        visited.append(net)
        return []

    monkeypatch.setattr(escape, "_groups", groups)
    body = Body("part", ("U1",), [
        PadShape("U1", "1", "A", box(0, 0, 0.5, 0.5), ("F.Cu",)),
        PadShape("U1", "2", "B", box(1, 0, 1.5, 0.5), ("F.Cu",)),
    ], box(-0.5, -0.5, 2, 1))
    escape.escapes(body, {}, "F.Cu", [], {"A", "B"}, first=("B", "A"))
    assert visited == ["B", "A"]


def test_compact_does_not_clip_a_verified_interface():
    from copy import deepcopy

    complete = deepcopy(STAGE)
    complete["parts"]["R9"] = [100, 100, 0, "F"]
    assert "R9" not in stages.compact(complete)["parts"]
    complete["interface_complete"] = True
    assert stages.compact(complete) == complete


def test_releases_a_stage_with_an_unserved_external_pad(monkeypatch):
    from haslam.elastic import escape

    escapes = escape.escapes

    def cannot_escape_signal(body, spec, layer, notes, external, **kwargs):
        return escapes(body, spec, layer, notes, external - {"SIG1"}, **kwargs)

    monkeypatch.setattr(escape, "escapes", cannot_escape_signal)
    d = io.load(FIXTURE, modules=[STAGE])
    assert not stages.report(d)
    rejected, = d.stage_rejections
    assert "U1.1" in rejected["missing"]
    assert any(b.refs == ("U1",) for b in d.bodies)
    assert any(b.refs == ("U3",) for b in d.bodies)


def test_walled_pin_escapes_to_a_port():
    """A pin walled in by the stage's copper of another net leaves the module by a track of its own net to a port
    outside the module outline; the pin itself is no longer a pin of the net (the port is)."""
    spec = dict(STAGE, copper=STAGE["copper"] + [
        {"net": "GND", "layers": ["F.Cu"], "outline": [[-3, -2], [-0.5, -2], [-0.5, 0.4], [-3, 0.4]],
         "holes": [[[-2.2, -1.2], [-0.8, -1.2], [-0.8, -0.4], [-2.2, -0.4]]], "priority": 0, "kind": "fill"}])
    d = io.load(FIXTURE, modules=[spec])
    b = _stage_body(d)
    bi = d.bodies.index(b)
    sig = _pad(b, "U1", "1")                                 # SIG1 at (-1.5, -0.8), inside the hole of that pour
    assert "U1.1" in b.stage["escape"]["escaped"]
    port = next(i for i, p in enumerate(b.pads) if p.port == "esc" and p.net == "SIG1")
    assert sig in b.port_closed
    assert [pi for bj, pi in d.nets["SIG1"].pins if bj == bi] == [port]
    tracks = [t for t in b.module_tracks if t[0] == "SIG1"]
    assert tracks and math.dist(tracks[0][3], b.pads[sig].shape.centroid.coords[0]) < 1e-6
    # the track reaches the port, and the port is outside the module's copper
    assert any(Point(t[4]).distance(b.pads[port].shape) < 1e-6 for t in tracks)
    assert not any(c.shape.intersects(b.pads[port].shape) for c in b.copper if c.net != "SIG1")
    # no other-net copper of the module touches the escape
    esc = unary_union([c.shape for c in b.copper if c.track and c.net == "SIG1"])
    assert all(c.shape.distance(esc) > 0.15 for c in b.copper if c.net != "SIG1" and ALL not in c.layers)


def test_synthesis_lanes_and_edge_ports():
    """A stage synthesized with lanes (stage_synth.py, haslam.stage.macro.module_ports): the lane is module copper (a
    track, a via, a track on the other layer), its outer end the net's only pin of the module, and the engine's own
    escape is not run for it. A stage net whose edge port is not exposed falls back to the escape (reported)."""
    spec = dict(STAGE)
    spec["lanes"] = {"tracks": [{"net": "SIG1", "layer": "F.Cu", "width": 0.2, "a": [-1.5, -0.8], "b": [-1.5, -1.6]},
                                {"net": "SIG1", "layer": "B.Cu", "width": 0.2, "a": [-1.5, -1.6], "b": [-3.2, -1.6]}],
                     "vias": [{"net": "SIG1", "x": -1.5, "y": -1.6, "size": 0.6, "drill": 0.3}]}
    spec["ports"] = [dict(STAGE["ports"][0], kind="edge", exposed=False), dict(STAGE["ports"][1], kind="edge"),
                     {"kind": "lane", "net": "SIG1", "role": "lane", "layer": "B.Cu", "x": -3.2, "y": -1.6,
                      "w_mm": 0.2, "current_A": 0.001, "pads": ["U1.1"]}]
    d = io.load(FIXTURE, modules=[spec])
    b = _stage_body(d)
    bi = d.bodies.index(b)
    lane = [i for i, p in enumerate(b.pads) if p.port == "lane"]
    assert len(lane) == 1 and b.pads[lane[0]].layers == ("B.Cu",) and b.pads[lane[0]].net == "SIG1"
    assert _pad(b, "U1", "1") in b.port_closed
    assert [pi for bj, pi in d.nets["SIG1"].pins if bj == bi] == lane
    assert b.stage["lanes"] == 2 and len([t for t in b.module_tracks if t[0] == "SIG1"]) == 2
    assert any(v.net == "SIG1" for v in b.module_vias)
    fb = b.stage["fallback"]
    assert "U1.1" not in fb["escaped"] and "SIG1" not in fb["nets"]
    # VCC: no exposed edge, so no edge port; its pads leave by the engine's escape instead
    assert fb["no_edge"] == ["VCC"] and not any(p.port == "vin" for p in b.pads)
    assert "VCC" in fb["nets"] or any(p.net == "VCC" and p.port == "esc" for p in b.pads)


def test_a_module_sharing_members_with_a_dropped_cell_is_not_used():
    # a buck-boost whose boost cell found no clean layout: the buck's module still holds the shared IC and inductor,
    # so the boost would be placed around parts frozen in the buck's layout; neither cell is held then
    specs = [dict(name="stage:U101", cells=["cell:buck:U101"]), dict(name="stage:U301", cells=["cell:buck:U301"])]
    rep = dict(partial=[dict(cells=["cell:buck:U101", "cell:boost:U101"], dropped="cell:boost:U101")])
    kept, not_held = stages.whole_cells(specs, rep)
    assert [s["name"] for s in kept] == ["stage:U301"] and not_held[0]["name"] == "stage:U101"
    assert stages.whole_cells(specs, {})[0] == specs


def test_stage_cache_tracks_uncommitted_source(tmp_path):
    from haslam.elastic.stages import _key
    board = tmp_path / "board.kicad_pcb"
    board.write_text("same input")
    source = tmp_path / "haslam/src/haslam/stage/copper.py"
    source.parent.mkdir(parents=True)
    source.write_text("v = 1")
    first = _key(board, {}, tmp_path)
    source.write_text("v = 2")
    assert first != _key(board, {}, tmp_path)


def test_board_stage_selection_prefers_a_fit_and_uses_thermal_cost(monkeypatch):
    from types import SimpleNamespace

    spec = dict(STAGE, interface_complete=True, alternatives=[{}, {}])
    scores = [
        dict(violations=1, unrouted=0, routing_mm=1, physics=0, thermal=0),
        dict(violations=0, unrouted=0, routing_mm=2, physics=0, thermal=2),
        dict(violations=0, unrouted=0, routing_mm=4, physics=0, thermal=0.5),
    ]

    def trial(board, specs, seed, ground, use_physics):
        index = specs[0].get("variant", 0)
        body = SimpleNamespace(name=spec["name"], stage={}, refs=("U1",), x=index, y=0, theta=0, side="F")
        score = scores[index]
        n = score["violations"]
        return SimpleNamespace(bodies=[body]), dict(score, stage_violations=n, violations_by_stage={spec["name"]: n})

    monkeypatch.setattr(stages, "_board_trial", trial)
    poses = {}
    selected, report = stages.pick(FIXTURE, [spec], initial_poses=poses, log=lambda _: None)
    assert selected[0]["variant"] == report[0]["chosen"] == 2
    assert poses[("U1",)] == (2, 0, 0, "F")

    scores[1]["violations"] = scores[2]["violations"] = 1
    selected, report = stages.pick(FIXTURE, [spec], log=lambda _: None)
    assert selected == [] and report[0]["chosen"] is None


@pytest.mark.parametrize("order", ["AB", "BA"])
def test_stage_is_kept_when_only_an_unrelated_stage_is_illegal(monkeypatch, order):
    from types import SimpleNamespace
    from haslam.elastic import loop

    def trial(board, specs, seed, ground, use_physics):
        bodies = [SimpleNamespace(name=s["name"], refs=(s["name"],), stage={}) for s in specs]
        design = SimpleNamespace(bodies=bodies, nets={})
        return design, stages._placement_scores(design, None)

    def illegal(design):
        return [("edge", i, -1, 1.) for i, body in enumerate(design.bodies) if body.name == "B"]

    monkeypatch.setattr(loop, "illegal", illegal)
    monkeypatch.setattr(loop, "_summarise", lambda *_: dict(unrouted=0, overflow=0., crossings=0, length=0.))
    monkeypatch.setattr(stages, "_board_trial", trial)
    specs = [dict(name=name, ext=stages.EXT, interface_complete=True) for name in order]
    selected, report = stages.pick(FIXTURE, specs, log=lambda _: None)
    assert [s["name"] for s in selected] == ["A"]
    assert {row["stage"]: row["chosen"] for row in report} == {"A": 0, "B": None}


def test_verified_module_cannot_drop_part():
    spec = dict(STAGE, interface_complete=True, parts=dict(STAGE["parts"], extra=[0, 1, 0, "F"]))
    d = io.load(FIXTURE, modules=[spec])
    assert not stages.stage_bodies(d)
    assert d.stage_rejections[0]["missing_parts"] == ["extra"]


def test_pick_reuses_only_unchanged_complete_layout(monkeypatch):
    from types import SimpleNamespace
    calls = []

    def trial(board, specs, seed, ground, use_physics):
        calls.append([s["name"] for s in specs])
        bodies = [SimpleNamespace(name=s["name"], stage={}) for s in specs]
        return SimpleNamespace(bodies=bodies), dict(violations=0, stage_violations=0, unrouted=0, thermal=0,
                                                     violations_by_stage={s["name"]: 0 for s in specs})
    monkeypatch.setattr(stages, "_board_trial", trial)
    specs = [dict(name=n, ext=stages.EXT, interface_complete=True) for n in ("A", "B")]
    chosen, _ = stages.pick(FIXTURE, specs, log=lambda _: None)
    assert len(chosen) == 2 and calls == [["A", "B"]]


@pytest.mark.parametrize("opens, thermal, released", [(0, .9, True), (1, .5, False), (0, 1.4, False)])
def test_joint_release_can_reduce_overheating_but_not_buy_an_open(monkeypatch, opens, thermal, released):
    from types import SimpleNamespace

    def trial(board, specs, seed, ground, use_physics):
        bodies = [SimpleNamespace(name=s["name"], stage={}) for s in specs]
        score = dict(violations=0, stage_violations=0, violations_by_stage={"stage": 0}, thermal_targets=1,
                     unrouted=0 if specs else opens, thermal=1.3 if specs else thermal, physics=1, overflow_mm=0)
        return SimpleNamespace(bodies=bodies), score

    monkeypatch.setattr(stages, "_board_trial", trial)
    spec = dict(name="stage", ext=stages.EXT, interface_complete=True)
    chosen, report = stages.pick(FIXTURE, [spec], log=lambda _: None)
    assert (not chosen) == released == report[-1]["joint_release"]["released"]
