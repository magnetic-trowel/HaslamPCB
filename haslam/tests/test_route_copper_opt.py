# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the public post-route pass with synthetic KiCad export metadata."""

import importlib.util
import math
import json
from pathlib import Path
import sys

import numpy as np
import pytest
import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.route import copper_opt as opt, power_copper as pc

LIMITS = dict(amps=60 / 10.8, drop_mv=25, rise_c=10, max_width_mm=6, hz=400, detour_mm=3.5)


@pytest.fixture
def board(monkeypatch, tmp_path):
    # The probe builds its own synthetic part list and board size.
    monkeypatch.setattr(F, "PARTS", F.PARTS)
    monkeypatch.setattr(F, "SIZE", F.SIZE)
    monkeypatch.setattr(sys, "path", sys.path.copy())
    path = Path(__file__).resolve().parents[2] / "tools/research/routing/converter/probe.py"
    spec = importlib.util.spec_from_file_location("probe", path)
    probe = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe)

    def make(length=0):
        return probe.fixture(tmp_path, length, 0)

    return make


def planner(p, config, mode="widen"):
    return pc.PowerCopper(
        p,
        dict(optimization=config, mode=mode, vector_out="zones", neck="selective"),
        info=F.synth_info(load(p)),
        fills={},
        brief=dict(nets={"VIN": {"role": "rail"}}),
        log=lambda *a: None,
    )


@pytest.mark.parametrize(
    "key,value", [("objective", "cheap"), ("budget", 0), ("price_per_mm", -1), ("typo", 1), ("nets", {})]
)
def test_invalid_policy_is_explicit(key, value):
    cfg = dict(objective="cheapest", nets={"VIN": LIMITS})
    cfg[key] = value
    with pytest.raises(ValueError):
        opt.parse_policy(cfg, {"VIN"})


def test_mode_and_pricing(board, tmp_path):
    p = board()
    scores = []
    for objective in ("cheapest", "efficiency"):
        config = tmp_path / "policy.json"
        config.write_text(json.dumps(dict(objective=objective, price_per_mm2=0.02, nets={"VIN": LIMITS})))
        obj = planner(p, config, "vector")
        obj.vector_or_widen()
        report = obj.stats["optimization"]["VIN"]
        q = report["selected"]
        assert report["status"] == "pass" and q["cost"] == pytest.approx(0.02 * q["area_mm2"])
        assert len(report["trials"]) <= 7 and obj.edits and not obj.zones
        scores.append(q)
    assert scores[0]["cost"] < scores[1]["cost"]
    assert scores[1]["loss_mw"] < scores[0]["loss_mw"]


def test_parallel_bypass_and_reload(board, tmp_path):
    p = board(16)
    obj = planner(p, dict(objective="efficiency", nets={"VIN": LIMITS}))
    obj.vector_or_widen()
    r = obj.stats["optimization"]["VIN"]
    assert r["status"] == "pass" and r["selected"]["path"] == "parallel"
    dst = tmp_path / "out.kicad_pcb"
    obj.write(dst)
    tracks = [t for t in load(dst).tracks if t.net == "VIN"]
    assert len({t.uuid for t in tracks}) == len(tracks) > 2
    for t in tracks:
        assert not obj.sp.track_violations(t.net, t.layer, t.width, t.start, t.end)
    assert (
        min(min(t.start[1], t.end[1]) for t in tracks) < 106 < max(max(t.start[1], t.end[1]) for t in tracks)
    )


def test_locked_and_infeasible(board):
    p = board(16)
    obj = planner(p, dict(objective="cheapest", budget=1, nets={"VIN": LIMITS}))
    for t in obj.board.tracks:
        t.locked = True
    obj.vector_or_widen()
    assert not obj.edits
    assert obj.stats["optimization"]["VIN"]["status"] == "unmet"


def test_bad_injections(board):
    obj = planner(board(), dict(objective="efficiency", nets={"VIN": dict(LIMITS, injections={"wrong": 1})}))
    with pytest.raises(ValueError, match="injections"):
        obj.vector_or_widen()


def test_objective_defaults_to_efficiency():
    assert opt.parse_policy(dict(nets={"VIN": LIMITS}), {"VIN"})["objective"] == "efficiency"


def test_auto_policy_is_the_default(board, monkeypatch):
    p = board(0)
    assert pc.DEFAULTS["optimization"] == "auto"
    off = planner(p, "off")
    off.vector_or_widen()
    assert off.o["optimization"] is None and "optimization" not in off.stats
    # no operating current: the default leaves the board to the normal pass
    assert planner(p, None).o["optimization"] is None
    obj = planner(p, "off")
    obj.current = {"VIN": LIMITS["amps"]}
    import haslam.physics.build as build
    monkeypatch.setattr(build, "_volts", lambda n: 12.0 if n == "VIN" else None)
    policy = opt.auto_policy(obj)
    assert policy["objective"] == "efficiency" and set(policy["nets"]) == {"VIN"}
    assert policy["nets"]["VIN"]["drop_mv"] == pytest.approx(120.0)
    obj.o["optimization"] = policy
    obj.vector_or_widen()
    r = obj.stats["optimization"]["VIN"]
    assert r["objective"] == "efficiency" and r["selected"]["path"] != "original" and obj.edits
    assert r["selected"]["loss_mw"] < r["trials"][0]["loss_mw"]



@pytest.mark.parametrize("auto", [True, False])
def test_optimized_pour_rail_keeps_its_pour_under_auto(board, monkeypatch, auto):
    """A rail grown as a pour (pour_rails) that the optimization also takes: under the automatic policy (no copper
    price) its pour grows from the optimized copper and is not widened again; a prescribed policy decides alone."""
    p = board(0)
    obj = planner(p, "off")
    import haslam.physics.build as build
    monkeypatch.setattr(build, "_volts", lambda n: 12.0 if n == "VIN" else None)
    obj.current = {"VIN": LIMITS["amps"]}
    obj.o["optimization"] = opt.auto_policy(obj) if auto else dict(objective="efficiency", nets={"VIN": LIMITS})
    obj.stranded = {"VIN": ["X.1"]}
    obj.zone_nets = {"VIN"}
    widened = []
    monkeypatch.setattr(obj, "widen", lambda: widened.append(True) or 0)
    grown = []
    monkeypatch.setattr(obj, "grow_vector", lambda nets=None, out=None, dry=False: grown.append((set(nets), out)) or 0)
    obj.vector_or_widen()
    assert "VIN" in obj.optimized and obj.edits
    assert (obj.zone_nets == {"VIN"}) == auto
    assert grown == ([({"VIN"}, "zones")] if auto else [])


def test_auto_policy_return_takes_its_most_sensitive_rail():
    from types import SimpleNamespace as NS

    def part(*nets):
        return NS(pads=[NS(net=n) for n in nets])
    # GND returns a 12 V converter and a 1.8 V core; AGND only a 3.3 V part; PGND a part with no named rail
    board = NS(footprints=[part("+12V", "GND"), part("+1V8", "GND"), part("+3V3", "AGND"), part("VX", "PGND")])
    pc_ = NS(board=board, power={"+12V", "+1V8", "+3V3", "VX"}, ground={"GND", "AGND", "PGND"},
             current={"GND": 3.0, "AGND": 0.2, "PGND": 1.0, "+12V": 2.0}, o=dict(max_width=3.0))
    nets = opt.auto_policy(pc_)["nets"]
    assert nets["GND"]["drop_mv"] == pytest.approx(18.0)     # 1 % of 1.8 V, not of 12 V
    assert nets["AGND"]["drop_mv"] == pytest.approx(33.0)
    assert nets["PGND"]["drop_mv"] == pytest.approx(18.0)    # the board's lowest rail
    assert nets["+12V"]["drop_mv"] == pytest.approx(120.0) and "VX" not in nets



def test_rail_volts_prefer_the_intent_then_the_brief(monkeypatch):
    from types import SimpleNamespace as NS
    import haslam.intent.facts as facts

    monkeypatch.setattr(facts, "for_board", lambda p: ({"nets": {"VCORE": {"V_V": 0.9}}}, None))
    pc_ = NS(path="b.kicad_pcb", power={"VCORE", "VDD", "+5V", "VX"},
             brief={"nets": {"VCORE": {"volts": 1.0}, "VDD": {"volts": 3.3}, "+5V": {"volts": None}}})
    assert opt.rail_volts(pc_) == {"VCORE": 0.9, "VDD": 3.3, "+5V": 5.0}


def test_plan_injections_scale_sources_and_loads_apart():
    from types import SimpleNamespace as NS

    pad = lambda ref, num, net: NS(kind="pad", net=net, owner=(ref, num))
    pc_ = NS(plan_inj={"J1.1": 2.0, "U1.3": -1.5, "U2.1": -0.5, "U3.1": -0.2},
             sp=NS(pads_by_fp={0: [pad("J1", "1", "VIN"), pad("U1", "3", "VIN"), pad("U2", "1", "VIN"),
                                   pad("U3", "1", "OTHER")]}))
    assert opt.plan_injections(pc_, "VIN") == pytest.approx({"J1.1": 1.0, "U1.3": -0.75, "U2.1": -0.25})
    assert opt.plan_injections(pc_, "OTHER") is None


def test_profile_keeps_the_original_width_where_it_already_violates(board, monkeypatch):
    obj = planner(board(0), "off")
    t = next(t for t in obj.board.tracks if t.net == "VIN")
    it = next(i for i in obj.sp.existing if i.kind == "track" and i.uuid == t.uuid)
    monkeypatch.setattr(obj, "_legal", lambda *a: False)       # nothing is legal, not even the routed width
    got = opt._profile(obj, t, it, [t.start, t.end], 3.0)
    assert got and all(p.width == t.width for p in got)


def test_sided_strip_grows_away_from_a_one_sided_neighbour(board, monkeypatch):
    obj = planner(board(0), "off")
    t = next(t for t in obj.board.tracks if t.net == "VIN" and math.dist(t.start, t.end) > 2 * obj.o["min_run"])
    it = next(i for i in obj.sp.existing if i.kind == "track" and i.uuid == t.uuid)
    pa, pb = np.array(t.start), np.array(t.end)
    n = np.array([-(pb - pa)[1], (pb - pa)[0]]) / math.dist(t.start, t.end)

    def legal(net, layer, w, a, b, ignore):     # a neighbour on the -n side at the original's edge
        return all(np.dot(np.array(q) - pa, n) - w / 2 >= -t.width / 2 - 1e-9 for q in (a, b))

    monkeypatch.setattr(obj, "_legal", legal)
    steps = sorted({w for w in obj.o["ladder"] if t.width < w <= 1.0} | {1.0, t.width}, reverse=True)
    got = opt._sided(obj, t, it, t.start, t.end, t.width, steps)
    assert got and len(got) == 3
    jog1, strip, jog2 = got
    assert strip.width == 1.0 and jog1.start == t.start and jog2.end == t.end
    assert jog1.end == strip.start and strip.end == jog2.start
    assert np.dot(np.array(strip.start) - pa, n) > 0                 # grown to the free side
    monkeypatch.setattr(obj, "_legal", lambda *a: False)
    assert opt._sided(obj, t, it, t.start, t.end, t.width, steps) is None


def test_elastic_envelope_and_local_return(board):
    from haslam.elastic import io, power, price
    p = board(16)
    parts = dict(J1=dict(I_A=[.1, 1.5, 60 / 10.8]), J2=dict(I_A=3))
    d = io.load(p, intent=dict(parts=parts))
    assert d.nets["VIN"].current == d.nets["PGND"].current == pytest.approx(60 / 10.8)
    assert d.nets["VBUS"].current == d.nets["GND"].current == 3
    spec = dict(LIMITS, injections={"U1.2": 1, "J1.2": -1})
    d = io.load(p, optimization=dict(nets={"PGND": spec}))
    ns = d.nets["PGND"]
    assert d.pad_currents["J1.2"] == pytest.approx(-spec["amps"])
    assert d.pad_currents["U1.2"] == pytest.approx(spec["amps"])
    ns.width = power.target(ns, 30)
    assert ns.width == pytest.approx(3.64021, abs=.0001)
    assert ns.seed_width == .25
    assert price.of(d).via_mm("PGND") >= 29.99
    assert power.via_equivalent(ns, 1.6, .6) < power.via_equivalent(ns, 1.6, .3)
    with pytest.raises(ValueError, match="injections"):
        io.load(p, optimization=dict(nets={"PGND": dict(spec, injections={"U1.2": 1})}))


@pytest.mark.parametrize("locked", [False, True])
def test_replace_via_detour_atomically(board, tmp_path, locked):
    from haslam.route import critical_write as W
    p = board()
    text = p.read_text()
    _, a, b = next(x for x in W._blocks(text, ("segment",)) if '(net "VIN")' in text[x[1]:x[2]])
    path = "".join(W.track_sexpr("VIN", layer, .25, (x, 106), (z, 106), locked=False)
                   for layer, x, z in [("F.Cu", 104, 108), ("B.Cu", 108, 130), ("F.Cu", 130, 134)])
    path += "".join(W.via_sexpr("VIN", x, 106, .6, .3, locked=locked) for x in (108, 130))
    p.write_text(text[:a] + path + text[b:])
    obj = planner(p, dict(nets={"VIN": LIMITS}))
    obj.vector_or_widen()
    dst = tmp_path / "via.kicad_pcb"
    obj.write(dst)
    if locked:
        assert not obj.replacements and len(load(dst).vias) == 2
        return
    assert not load(dst).vias
    assert obj.stats["optimization"]["VIN"]["status"] == "pass"
    assert all(t.layer == "F.Cu" for t in load(dst).tracks)
    assert len(set(pc.journal_keys(obj, ("widen",)).values())) == 1
    obj.write(dst, skip={obj.board.vias[0].uuid})
    assert dst.read_text() == p.read_text()


def test_elastic_power_rejects_worse_drc(board, monkeypatch):
    from haslam.elastic import io, power
    p = board()
    d = io.load(p, optimization=dict(nets={"VIN": LIMITS}))
    initial = p.read_bytes()
    monkeypatch.setattr(io, "judge", lambda *a, **kw: dict(counts={"clearance": 1}, unconnected=[]))
    baseline = dict(counts={}, unconnected=[])
    result, kept = power.finish(p, d, baseline, info=F.synth_info(load(p)), fills={})
    assert not result["accepted"] and kept is baseline and p.read_bytes() == initial


def opposite_side(board):
    """Force one series transition. Only one terminal is on the front."""
    from haslam.route import critical_write as W
    p = board()
    s = p.read_text()
    _, a, b = next(x for x in W._blocks(s, ("segment",)) if '(net "VIN")' in s[x[1]:x[2]])
    s = (s[:a] + W.track_sexpr("VIN", "F.Cu", .25, (104, 106), (119, 106), locked=False)
         + W.track_sexpr("VIN", "B.Cu", .25, (119, 106), (134, 106), locked=False)
         + W.via_sexpr("VIN", 119, 106, .6, .3, locked=False) + s[b:])
    index = s.index("(at 134 106)")
    p.write_text(s[:index] + s[index:].replace('"F.Cu" "F.Mask" "F.Paste"', '"B.Cu" "B.Mask" "B.Paste"', 1))
    return p


@pytest.mark.parametrize("mode", ["efficiency", "cheapest"])
def test_parallel_vias(board, tmp_path, mode):
    p = opposite_side(board)
    config = dict(nets={"VIN": dict(LIMITS, drop_mv=35)}, objective=mode, budget=8,
                  price_per_via=.05, price_per_mm2=.001)
    obj = planner(p, config)
    receipt = pc.plan_operations(obj,dict(widen=True,vias=False,stitch=False))
    evidence = receipt['operators']['widen']['evidence']['search']['VIN']
    assert evidence['array_calls'] and evidence['proposed_arrays'] >= evidence['evaluated_arrays'] > 0
    assert evidence['selected_array']
    result = obj.stats["optimization"]["VIN"]
    assert result["status"] == "pass"
    selected = result["selected"]
    flows = [b["amps"] for b in selected["barrel_currents"]]
    assert sum(flows) == pytest.approx(LIMITS["amps"])
    assert max(flows) > min(flows)
    from haslam.route.critical_physics import vias_needed
    if mode == "efficiency":                                       # as many as the current needs and the track holds
        assert 4 <= len(flows) <= vias_needed(LIMITS["amps"], .3)
    else:
        assert len(flows) == 2
    dst = tmp_path / "array.kicad_pcb"
    groups = obj.write(dst)
    b = load(dst)
    assert len(b.vias) == len(flows) and len(set(groups.values())) == 1      # the vias stand on the widened tracks
    assert len(set(pc.journal_keys(obj, ("widen",)).values())) == 1
    obj.write(dst, skip=set(groups.values()))
    assert dst.read_bytes() == p.read_bytes()


def _row(obj, flows, spec=None):
    """The largest row _arrays offers on the board's own tracks and the planner's fills of VIN."""
    ts = [t for t in obj.board.tracks if t.net == "VIN"]
    own = opt._own(obj, "VIN", ts, [])
    rows = list(opt._arrays(obj, own, ts, [v for v in obj.board.vias if v.net == "VIN"], flows, spec or {}))
    return own, rows[-1] if rows else []


def _relaid(p, tracks, vias):
    """The probe's VIN path replaced by tracks [(layer, width, a, b)] and vias [(x, y)]."""
    from haslam.route import critical_write as W
    s = p.read_text()
    _, a, b = next(x for x in W._blocks(s, ("segment",)) if '(net "VIN")' in s[x[1]:x[2]])
    p.write_text(s[:a] + "".join(W.track_sexpr("VIN", l, w, u, v, locked=False) for l, w, u, v in tracks)
                 + "".join(W.via_sexpr("VIN", x, y, .6, .3, locked=False) for x, y in vias) + s[b:])
    return p


@pytest.mark.parametrize("ends", ["two", "three", "pour"])
def test_vias_join_whatever_copper_meets_at_the_loaded_one(board, ends):
    """Two track ends, a third track or a pour in place of a track: the shared copper decides, not the count of ends."""
    from shapely.geometry import Point, box
    tracks = [("F.Cu", 3., (108, 106), (119, 106)), ("B.Cu", 3., (119, 106), (130, 106))]
    if ends == "three":
        tracks.append(("F.Cu", 3., (119, 106), (119, 109)))
    if ends == "pour":
        tracks.pop()
    obj = planner(_relaid(board(), tracks, [(119, 106)]), dict(nets={"VIN": LIMITS}))
    if ends == "pour":
        obj.fills["VIN"] = {"B.Cu": [box(117, 104, 130, 108)]}
    own, row = _row(obj, {(119., 106.): 15.})
    assert len(row) >= 8                       # 15 A: far more than the four a fixed limit gave
    for v in row:
        assert all(own[l].covers(Point(v.x, v.y).buffer(v.size / 2)) for l in ("F.Cu", "B.Cu"))
    assert min(math.dist((u.x, u.y), (v.x, v.y)) for u in row for v in row if u is not v) >= .55


def test_a_second_via_close_by_does_not_stop_the_net(board):
    tracks = [("F.Cu", 3., (108, 106), (119, 106)), ("B.Cu", 3., (119, 106), (130, 106))]
    obj = planner(_relaid(board(), tracks, [(119, 106), (118.44, 106)]), dict(nets={"VIN": LIMITS}))
    assert _row(obj, {(119., 106.): 10., (118.44, 106.): 5.})[1]


def test_a_via_within_its_share_or_without_current_asks_for_no_more(board):
    obj = planner(opposite_side(board), dict(nets={"VIN": LIMITS}))
    assert not _row(obj, {})[1]
    assert not _row(obj, {(119., 106.): .5})[1]
    assert not _row(obj, {(119., 106.): 5.}, dict(max_parallel_vias=1))[1]


def test_unquoted_layer_names_are_kept(board, tmp_path):
    """KiCad 5 files write (layer F.Cu); the writer looked for quotes only and stopped."""
    p = board()
    from haslam.route import critical_write as W
    text = p.read_text()
    _, a, b = next(x for x in W._blocks(text, ("segment",)) if '(net "VIN")' in text[x[1]:x[2]])
    old = text[a:b].replace('(layer "F.Cu")', "(layer F.Cu)")
    assert old != text[a:b]
    p.write_text(text[:a] + old + text[b:])
    obj = planner(p, dict(nets={"VIN": LIMITS}))
    obj.vector_or_widen()
    assert obj.edits
    dst = tmp_path / "old.kicad_pcb"
    obj.write(dst)
    assert {t.layer for t in load(dst).tracks if t.net == "VIN"} == {"F.Cu"}


def test_a_rejected_via_leaves_the_rest_of_the_net_widened(board, tmp_path):
    """Tracks away from the row keep their own groups: one rejected via took every widened track of the net along."""
    tracks = [("F.Cu", .25, (104, 106), (110, 106)), ("F.Cu", 3., (110, 106), (119, 106)),
              ("B.Cu", 3., (119, 106), (128, 106)), ("F.Cu", 3., (128, 106), (130, 106)),
              ("F.Cu", .25, (130, 106), (134, 106))]
    obj = planner(_relaid(board(), tracks, [(119, 106), (128, 106)]),
                  dict(nets={"VIN": dict(LIMITS, amps=15.)}, budget=12))
    obj.vector_or_widen()
    assert obj.array_vias and len(obj.edits) >= 2
    dst = tmp_path / "part.kicad_pcb"
    groups = obj.write(dst)
    assert len(set(groups.values())) == len(set(obj.replacements.get(u, u) for u in obj.edits)
                                            | {v[6] for v in obj.array_vias})
    drop = obj.array_vias[0]
    after = obj.write(dst, skip={drop[6]})
    assert len(load(dst).vias) == 2 + len(obj.array_vias) - sum(v[6] == drop[6] for v in obj.array_vias)
    assert any(t.width > .25 for t in load(dst).tracks if t.net == "VIN" and min(t.start[0], t.end[0]) < 110)
    assert after


def test_doubling_offers_few_different_counts():
    assert [len(r) for r in opt.doubling([list(range(9))], lambda s, chosen: True)] == [1, 2, 4, 8, 9]
    assert [len(r) for r in opt.doubling([[1, 2], [1, 3]], lambda s, chosen: s not in chosen)] == [1, 3]


@pytest.mark.parametrize("reason", ["locked", "blocked", "off"])
def test_parallel_via_restrictions(board, reason, monkeypatch):
    obj = planner(opposite_side(board), dict(nets={"VIN": dict(LIMITS, drop_mv=35)}))
    if reason == "locked":
        obj.board.vias[0].locked = True
    if reason == "blocked":
        monkeypatch.setattr(obj.sp, "via_violations", lambda *a, **kw: ["keepout"])
    if reason == "off":
        obj.o["optimization"]["nets"]["VIN"]["max_parallel_vias"] = 1
    obj.vector_or_widen()
    assert not obj.array_vias
    assert "current_density" in obj.stats["optimization"]["VIN"]["selected"]["fail"]


@pytest.mark.parametrize("flag", ["true", 1, None])
def test_via_permission_must_be_boolean(flag):
    for cfg in [dict(via_in_pad=flag, nets={"VIN": LIMITS}), dict(nets={"VIN": dict(LIMITS, via_in_pad=flag)})]:
        with pytest.raises(ValueError, match="via_in_pad"):
            opt.parse_policy(cfg, {"VIN"})
    with pytest.raises(ValueError, match="disallowed"):
        opt.parse_policy(dict(via_in_pad=False, nets={"VIN": dict(LIMITS, via_in_pad=True)}), {"VIN"})


@pytest.mark.parametrize("inside", [False, True])
def test_plane_only_and_via_permission(board, tmp_path, inside):
    from haslam.route import critical_write as W
    from shapely.geometry import box, Point
    p = board()
    text = p.read_text()
    _, a, b = next(x for x in W._blocks(text, ("segment",)) if '(net "VIN")' in text[x[1]:x[2]])
    p.write_text(text[:a] + text[b:])
    cfg = dict(nets={"VIN": dict(LIMITS, max_parallel_vias=2)}, plane_stitching=not inside)
    if inside:
        cfg["nets"]["VIN"]["via_in_pad"] = True
    obj = planner(p, cfg)
    obj.fills["VIN"] = {"F.Cu": [box(102, 105, 136, 107)], "B.Cu": [box(102, 104, 136, 108)]}
    obj.vector_or_widen()
    out = tmp_path / "links.kicad_pcb"
    groups = obj.write(out)
    vs = load(out).vias
    assert len(vs) == 4 and len(set(groups.values())) == 4      # each stands on the board's own copper
    for v in vs:
        assert any(box(x-1, 105, x+1, 107).covers(Point(v.x, v.y)) for x in (104, 134)) == inside
    obj.write(out, skip=set(groups.values()))
    assert out.read_bytes() == p.read_bytes()


@pytest.mark.parametrize("filename,objective,in_pad", [
    ("power-policy.json", "cheapest", set()),
    ("power-efficiency.json", "efficiency", {"GND"}),
])
def test_starter_policy_matches_usb_led(filename, objective, in_pad):
    example = Path(__file__).resolve().parents[2] / "tools/research/llm-design/synth/examples/usb-led"
    netlist = json.loads((example / "out/netlist.json").read_text())
    pads = {}
    for part in netlist["parts"]:
        for number, pin in part["pins"].items():
            pads.setdefault(pin["net"], set()).add(f"{part['ref']}.{number}")
    cfg = opt.parse_policy(example / filename, pads)
    assert cfg["objective"] == objective
    assert set(cfg["nets"]) == {"VBUS", "+5V", "+3V3", "GND"}
    assert {n for n, s in cfg["nets"].items() if s.get("via_in_pad", cfg.get("via_in_pad", False))} == in_pad
    if not in_pad:
        assert cfg["via_in_pad"] is False
    for net, spec in cfg["nets"].items():
        opt.validate_injections(net, spec["injections"], pads[net])


def test_surcharge_alone_does_not_price_area(board):
    obj = planner(board(), dict(nets={"VIN": LIMITS}, objective="cheapest", price_per_via_in_pad=.25))
    obj.vector_or_widen()
    selected = obj.stats["optimization"]["VIN"]["selected"]
    assert selected["area_mm2"] > 0
    assert selected["cost"] == 0


def test_auto_policy_offers_plane_links():
    """The default policy stitches to planes like a supplied one (it goes on to build links: needs the real space);
    a policy can still turn them off."""
    from types import SimpleNamespace as NS
    from haslam.route import plane_links as PL
    pc_ = NS(sp=None, fills={"GND": {"B.Cu": [object()]}}, o={"vias": True})
    assert list(PL.links(pc_, "GND", [], [], {}, {"auto": True, "plane_stitching": False}, {})) == []
    for cfg in ({"auto": True}, {}):
        with pytest.raises(AttributeError):
            list(PL.links(pc_, "GND", [], [], {}, cfg, {}))


def _victim_beside(obj, t, offset, x0=None, x1=None, net="SENSE", w=0.2):
    """A sensitive signal track parallel to the (horizontal) routed track t, `offset` mm off its centreline."""
    y = t.start[1] + offset
    a, b = sorted((t.start[0], t.end[0]))
    it = obj.sp.add_track(net, t.layer, w, (a if x0 is None else x0, y), (b if x1 is None else x1, y))
    obj.victims = set(obj.victims) | {net}
    obj.sp.invalidate(t.layer)
    return it


def _vin(obj):
    t = next(t for t in obj.board.tracks if t.net == "VIN" and math.dist(t.start, t.end) > 2 * obj.o["min_run"])
    it = next(i for i in obj.sp.existing if i.kind == "track" and i.uuid == t.uuid)
    return t, it


def test_soft_gap_held_at_the_routed_copper_grows_away_from_a_victim(board):
    """A rail the router laid inside the crosstalk gap of a sensitive net: copper grown away from it keeps the routed
    edge gap (the coupling is unchanged) and is taken; copper coming closer than the routed track is not."""
    obj = planner(board(0), "off")
    t, it = _vin(obj)
    gap = obj._extra(_victim_beside(obj, t, 0.6), t.layer, t.layer)
    edge = 0.6 - t.width / 2 - 0.1
    assert obj.sp.need(next(i for i in obj.sp.items[t.layer] if i.net == "SENSE"), "VIN", "track", t.layer) < edge < gap
    steps = sorted({w for w in obj.o["ladder"] if t.width < w <= 1.0} | {1.0, t.width}, reverse=True)
    got = opt._sided(obj, t, it, t.start, t.end, t.width, steps)
    assert got, "the side away from the victim has room"
    wide = [p for p in got if p.width > t.width]
    assert wide and all(p.start[1] < t.start[1] for p in wide)          # grown away (victim at +y)
    for p in got:                                                         # never closer than the routed edge
        assert t.start[1] + 0.6 - 0.1 - (p.start[1] + p.width / 2) >= edge - 1e-6
    # symmetric growth, or a strip toward the victim, comes closer than the routed track: refused
    assert not obj._legal("VIN", t.layer, 0.5, t.start, t.end, {it})
    up = tuple((q[0], q[1] + 0.2) for q in (t.start, t.end))
    assert not obj._legal("VIN", t.layer, 0.5, *up, {it})


def test_soft_gap_kept_in_full_where_the_routed_copper_is_clear_of_it(board):
    """A victim beyond its gap from the routed track keeps the whole gap from grown copper (nothing held there)."""
    obj = planner(board(0), "off")
    t, it = _vin(obj)
    v = _victim_beside(obj, t, -3.0)
    gap = obj._extra(v, t.layer, t.layer)
    far = 3.0 - 0.1
    assert far - t.width / 2 > gap
    w_ok, w_bad = 2 * (far - gap) - 0.05, 2 * (far - gap) + 0.05
    assert obj._legal("VIN", t.layer, w_ok, t.start, t.end, {it})
    assert not obj._legal("VIN", t.layer, w_bad, t.start, t.end, {it})


def test_sided_strip_covers_the_stretch_with_room_not_only_a_whole_run(board):
    """A victim along one side and a second one on the other side over part of the run: the strip is laid over the
    stretch where the free side has room, not refused for the whole run."""
    obj = planner(board(0), "off")
    t, it = _vin(obj)
    a, b = sorted((t.start[0], t.end[0]))
    _victim_beside(obj, t, 0.6)
    _victim_beside(obj, t, -0.6, x0=a + (b - a) / 2, net="SENSE2")
    steps = sorted({w for w in obj.o["ladder"] if t.width < w <= 1.0} | {1.0, t.width}, reverse=True)
    got = opt._sided(obj, t, it, t.start, t.end, t.width, steps)
    assert got
    wide = [p for p in got if p.width > t.width]
    assert wide and all(max(p.start[0], p.end[0]) <= a + (b - a) / 2 for p in wide)
    # the pieces form one chain from the run's start to its end
    assert got[0].start == t.start and got[-1].end == t.end
    assert all(p.end == q.start for p, q in zip(got, got[1:]))


def test_sided_strip_on_a_short_run_is_not_charged_for_its_jogs(board, monkeypatch):
    """A strip one min_run long: its jogs cross from the centreline into the strip, inside both, so they add no
    squares along the run; the strip (fewer squares) is taken, not the narrower symmetric run."""
    obj = planner(board(0), "off")
    t, it = _vin(obj)
    pa, pb = np.array(t.start), np.array(t.end)
    ax = (pb - pa) / math.dist(t.start, t.end)
    n = np.array([-ax[1], ax[0]])
    b = tuple(float(v) for v in pa + ax * obj.o["min_run"])

    def legal(net, layer, w, a, b_, ignore):     # a neighbour on the -n side at the original's edge
        return all(np.dot(np.array(q) - pa, n) - w / 2 >= -t.width / 2 - 1e-9 for q in (a, b_))

    monkeypatch.setattr(obj, "_legal", legal)
    steps = sorted({w for w in obj.o["ladder"] if t.width < w <= 1.0} | {1.0, t.width}, reverse=True)
    got = opt._sided(obj, t, it, t.start, b, t.width, steps)
    assert got and max(p.width for p in got) == 1.0



def test_auto_policy_grows_priced_via_rows(board, monkeypatch):
    """The default policy grows a row of parallel vias where its sheet solve lowers the loss; a via is a candidate
    like any copper change, and the row's report carries the price of its holes (none here: it cuts no other net)."""
    obj = planner(opposite_side(board), "off")
    import haslam.physics.build as build
    monkeypatch.setattr(build, "_volts", lambda n: 12.0 if n == "VIN" else None)
    obj.current = {"VIN": LIMITS["amps"]}
    obj.o["optimization"] = opt.auto_policy(obj)
    obj.vector_or_widen()
    r = obj.stats["optimization"]["VIN"]
    assert obj.array_vias and r["selected"]["path"] == "via array"
    assert r["selected"]["side_mw"] >= 0
    assert r["selected"]["loss_mw"] < min(t["loss_mw"] for t in r["trials"] if "added_vias" not in t)


def test_holes_price_or_refuse_cuts_in_other_nets(board):
    """_Holes: a via's antipad in another net's fill is priced by that net's sheet solves when it carries a known
    current, costs nothing in a net without current, and is refused under a third net's track on the next layer or
    in a loaded net with no DC plan. Where the via's own copper holds the land, nothing is cut."""
    from shapely.geometry import box
    from haslam.board.model import Via
    obj = planner(opposite_side(board), dict(nets={"VIN": LIMITS}))
    v = Via("", "VIN", 125.0, 100.0, .6, .3, ["F.Cu", "B.Cu"])
    obj.fills = {"SHIELD": {"B.Cu": [box(120, 95, 130, 105)]}}
    h = opt._Holes(obj, "VIN", obj.o["optimization"])
    cut = h.cuts(v, {})
    assert set(cut) == {("SHIELD", "B.Cu")}
    assert h.price([v], {}, 10.0) == 0.0                                    # no current: no DC loss
    assert h.cuts(v, {"B.Cu": box(124, 99, 126, 101)}) == {}                # its own copper holds the land
    obj.adj = {"B.Cu": ["F.Cu"], "F.Cu": ["B.Cu"]}
    obj.sp.add_track("SIG", "F.Cu", .2, (120, 100), (130, 100), owner="test")
    assert opt._Holes(obj, "VIN", obj.o["optimization"]).cuts(v, {}) is None   # a return path cut
    obj.ground = set(obj.ground) | {"SHIELD"}
    obj.sp.remove([it for it in obj.sp.query("F.Cu", (120, 99, 130, 101)) if it.net == "SIG"])
    obj.current["SHIELD"] = 1.0
    assert opt._Holes(obj, "VIN", obj.o["optimization"]).cuts(v, {}) is None   # loaded, no DC plan


def test_holes_price_is_the_loaded_nets_extra_loss():
    """A hole in a loaded net's copper costs the difference of its two sheet solves, never below zero; the drill's
    disc in the net's own copper costs 2 A rho J^2 t."""
    from types import SimpleNamespace as NS
    from shapely.geometry import box, Point
    from haslam.board.model import Via
    import haslam.route.copper_opt as m
    h = m._Holes.__new__(m._Holes)
    sp = NS(tcu={"F.Cu": .035})
    h.pc = NS(fills={"GND": {"B.Cu": [box(0, 0, 10, 2)]}}, sp=sp)
    h.base = {"GND": (1.0, {}, 5.0)}
    h.cuts = lambda v, own: {("GND", "B.Cu"): Point(v.x, v.y).buffer(.5)}
    solved = []
    h._solve = lambda n, fills: solved.append(fills) or 7.5
    v = Via("", "VIN", 5.0, 1.0, .6, .3, ["F.Cu", "B.Cu"])
    own = {"F.Cu": box(4, 0, 6, 2)}
    drill = 2 * math.pi * .15 ** 2 * m.materials.RHO_CU_OHM_MM * 10.0 ** 2 * .035 * 1e3
    assert h.price([v], own, 10.0) == pytest.approx(2.5 + drill)
    assert solved[0]["B.Cu"][0].area == pytest.approx(20 - Point(0, 0).buffer(.5).area)
    h._solve = lambda n, fills: 4.0
    assert h.price([v], {}, 10.0) == 0.0
    h._solve = lambda n, fills: None
    assert h.price([v], {}, 10.0) is None
