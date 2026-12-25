# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route repair geometry and DSN ordering (no KiCad needed)."""
import copy
from types import SimpleNamespace

from shapely.geometry import Point, box

from haslam.route import repair, specctra as S, translate

DSN = '''(pcb x
  (placement
    (component R0603 (place R1 0 0 front 0) (place R2 1000 0 front 0) (place R3 2000 0 front 0))
    (component C0402 (place C1 0 1000 front 0) (place C2 1000 1000 front 0))
    (component SOT23 (place Q1 0 2000 front 0))
  )
  (network
    (net A (pins R1-1 C1-1))
    (net B (pins R1-2 R2-1))
    (net C (pins R2-2 R3-1))
    (net D (pins R3-2 Q1-1))
    (class haslam_Default A B C D)
  )
)
'''


def _order(tree):
    pl = S.find(tree, "placement")
    comps = [(c[1], [p[1] for p in S.findall(c, "place")]) for c in S.findall(pl, "component")]
    nets = [n[1] for n in S.findall(S.find(tree, "network"), "net")]
    return comps, nets


def test_permute_is_reproducible_and_keeps_everything():
    t0 = S.parse(DSN)
    t = copy.deepcopy(t0)
    assert not translate.permute(t, 0) and t == t0          # seed 0: KiCad's order
    a, b = copy.deepcopy(t0), copy.deepcopy(t0)
    assert translate.permute(a, 3) and translate.permute(b, 3)
    assert a == b                                            # same seed, same order
    (ca, na), (c0, n0) = _order(a), _order(t0)
    assert sorted(na) == sorted(n0) and sorted(x for _, p in ca for x in p) == sorted(x for _, p in c0 for x in p)
    assert S.find(S.find(a, "network"), "class") == S.find(S.find(t0, "network"), "class")
    orders = set()
    for seed in range(1, 8):
        t = copy.deepcopy(t0)
        translate.permute(t, seed)
        orders.add(repr(_order(t)))
    assert len(orders) > 1
    assert repair.round_seed(0, 1) != 0 and repair.round_seed(5, 1) != repair.round_seed(5, 2)


def _sq(x, y, h):
    return [[[x - h, y - h], [x + h, y - h], [x + h, y + h], [x - h, y + h], [x - h, y - h]]]


def _pad(uuid, net, x, y, h=0.5, layers=("F.Cu",)):
    return dict(uuid=uuid, net=net, pos=[x, y], layers=list(layers), comp="U1", pin=uuid, ref="U1",
                number=uuid, poly_by_layer={l: [_sq(x, y, h)] for l in layers}, thermal_gap=0.5, spoke_angle=0.0)


def _ring(polygon):
    return [[list(c) for c in polygon.exterior.coords]] + [[list(c) for c in h.coords] for h in polygon.interiors]


def test_net_clusters_follow_overlapping_copper_and_join_layers():
    cu = ["F.Cu", "B.Cu"]
    pads = [_pad("p1", "N", 0, 0), _pad("p2", "N", 10, 0), _pad("p3", "N", 20, 0),
            _pad("p4", "N", 30, 0, layers=("B.Cu",)), _pad("m1", "M", 5, 5)]
    info = dict(pads=pads)
    piece_a = box(-1, -2, 11, 2)                 # touches p1 and p2
    piece_b = box(28, 3, 32, 6)                  # holds the via below, not p4
    fills = [dict(uuid="z", net="N", layers={"F.Cu": [_ring(piece_a), _ring(piece_b)]})]
    copper = {"v1": dict(kind="via", net="N", pos=[30, 4], size=0.6),
              "t1": dict(kind="track", net="N", layer="B.Cu", a=[30, 0], b=[30, 4], width=0.2)}
    parts = repair.net_clusters("N", info, copper, fills, cu)
    assert sorted(sorted(c["pads"]) for c in parts) == [["p1", "p2"], ["p3"], ["p4"]]
    main = parts[0]
    assert main["pads"] == {"p1", "p2"} and len(main["pieces"]) == 1
    p4 = next(c for c in parts if "p4" in c["pads"])
    assert p4["routed"] == {"v1", "t1"} and len(p4["pieces"]) == 1   # track -> via -> F.Cu piece


def test_spoke_tracks_land_in_fill_and_keep_clear_of_other_nets():
    pad = _pad("p1", "N", 0, 0)
    foreign = _pad("m1", "M", 2.0, 0)            # blocks the 0 degree direction
    info = dict(pads=[pad, foreign], graphics=[])
    fill = box(-6, -6, 6, 6).difference(box(-1.2, -1.2, 1.2, 1.2)).difference(Point(2.0, 0).buffer(0.9))
    zone = dict(uuid="z", net="N", layers={"F.Cu": [_ring(fill)]})
    plan = SimpleNamespace(net_class={"N": "haslam_A", "M": "haslam_A"},
                           classes={"haslam_A": SimpleNamespace(widths={"F.Cu": 0.2})},
                           matrix={("haslam_A", "haslam_A", "F.Cu"): (0.2, 0.2, 0.2)},
                           pin_class={}, obstacle_classes={}, obstacles=[])
    space = repair._Space({}, info, plan)
    got = repair.spoke_tracks(pad, zone, "F.Cu", 2, plan, space)
    assert len(got) == 2
    core = fill.buffer(-(0.1 + 0.01))
    m = box(1.5, -0.5, 2.5, 0.5)
    from shapely.geometry import LineString
    for s in got:
        assert s["net"] == "N" and s["layer"] == "F.Cu" and s["width"] == 0.2
        assert tuple(s["a"]) == (0.0, 0.0)                           # from the pad's centre
        assert core.buffer(1e-6).contains(Point(s["b"]))           # KiCad: the end lies in the fill
        assert LineString([s["a"], s["b"]]).buffer(0.1).distance(m) >= 0.2 - 1e-6


def test_spoke_tracks_lie_in_the_rotated_pads_frame_y_down():
    """Spokes at the pad's orientation, y down like thermal_corridors: a pad at 33.75 degrees
    whose only fill is a narrow wedge at 33.75 degrees (up and right on screen) gets a spoke
    into it; `+ sin` mirrored the candidates 7.5 degrees off either side of it."""
    import math
    from shapely.geometry import Polygon
    pad = dict(_pad("p1", "N", 0, 0), orient=33.75)
    info = dict(pads=[pad], graphics=[])
    a, h = math.radians(33.75), math.radians(4.0)
    wedge = Polygon([(0, 0), (10 * math.cos(a - h), -10 * math.sin(a - h)),
                     (10 * math.cos(a + h), -10 * math.sin(a + h))]).difference(Point(0, 0).buffer(1.0))
    zone = dict(uuid="z", net="N", layers={"F.Cu": [_ring(wedge)]})
    plan = SimpleNamespace(net_class={"N": "haslam_A"}, classes={"haslam_A": SimpleNamespace(widths={"F.Cu": 0.2})},
                           matrix={}, pin_class={}, obstacle_classes={}, obstacles=[])
    got = repair.spoke_tracks(pad, zone, "F.Cu", 1, plan, repair._Space({}, info, plan))
    assert len(got) == 1
    bx, by = got[0]["b"]
    assert bx > 0 and by < 0 and abs(math.degrees(math.atan2(-by, bx)) - 33.75) < 1e-3


def test_pad_cut_off_from_its_zone_gets_a_spoke_into_the_rest_of_the_net():
    """A pad in its own island of fill is joined to the net's other piece, not to its island
    (a spoke into its own island joins nothing)."""
    pad, other = _pad("p1", "N", 0, 0), _pad("q1", "N", 5, 0)
    info = dict(pads=[pad, other], graphics=[], copper=["F.Cu", "B.Cu"])
    island = box(-2, -2, 2, 2).difference(box(-0.9, -0.9, 0.9, 0.9)).union(box(0.4, -0.1, 0.95, 0.1))
    main = box(3, -3, 8, 3)
    zone = dict(uuid="z", net="N", layers={"F.Cu": [_ring(island), _ring(main)]})
    plan = SimpleNamespace(net_class={"N": "haslam_A"}, classes={"haslam_A": SimpleNamespace(widths={"F.Cu": 0.2})},
                           matrix={}, pin_class={}, obstacle_classes={}, obstacles=[], copper=["F.Cu", "B.Cu"])
    report = dict(violations=[], unconnected_items=[dict(items=[
        dict(description="Pad 1 [N] of U1 on F.Cu", uuid="p1", pos=dict(x=0, y=0)),
        dict(description="Zone [N] on F.Cu, priority 0", uuid="z", pos=dict(x=3, y=-3))])])
    a = repair.analyse(report, {}, info, plan, fills=[zone], layer_map={}, copper={})
    assert len(a["spokes"]) == 1 and not a["thermal"]
    end = Point(a["spokes"][0]["b"])
    assert main.contains(end) and not island.buffer(0.05).contains(end)


def test_split_planes_keep_the_windows_that_matter():
    """The main part's fill becomes a plane: the hole around a cut-off pad of the net stays a
    window (else the router counts the pad as connected), a large hole stays, a small hole
    around foreign copper goes (it only slows the router)."""
    p1, p2 = _pad("p1", "N", 2, 2, h=0.3), _pad("p2", "N", 4.4, 4.4, h=0.1)
    info = dict(pads=[p1, p2], graphics=[])
    piece = (box(0, 0, 20, 20).difference(box(12, 12, 16, 16)).difference(box(4, 4, 4.8, 4.8))
             .difference(box(8, 8, 8.7, 8.7)))
    fills = [dict(uuid="z", net="N", layers={"F.Cu": [_ring(piece)]})]
    tree = S.parse('(pcb x (structure (layer F.Cu (type signal)) (plane N (polygon F.Cu 0 0 0 1 0 1 -1 0 -1))))')
    out = repair._fill_planes(tree, fills, {"N"}, lambda l: l, info, {}, ["F.Cu"])
    assert out["removed"] == 1 and out["added"] == 1 and out["parts"] == 2
    plane = S.findall(S.find(tree, "structure"), "plane")[0]
    windows = []
    for w in S.findall(plane, "window"):
        xs = [float(v) / 1000 for v in w[1][3::2]]
        windows.append((min(xs), max(xs)))
    assert len(windows) == 2
    assert any(lo < 4.1 and hi > 4.7 for lo, hi in windows)     # the cut-off pad's hole
    assert any(lo < 12.1 and hi > 15.9 for lo, hi in windows)   # the large hole


def test_router_budget_scales_only_past_the_old_split():
    """router_share "auto" gives the first routing 0.6 of the time up to 1,500 s (as the
    fixed 0.6 did) and all but repair_reserve_s beyond; repair rounds "auto" are bounded only
    by the no-improvement rule and the time."""
    from haslam.route import bridge, repair
    fixed = dict(bridge.DEFAULT_OPTS)
    auto = dict(fixed, router_share="auto")
    for left in (100.0, 600.0, 880.0, 1500.0):
        assert abs(bridge.router_budget(left, auto) - bridge.router_budget(left, fixed)) < 1e-9
    assert abs(bridge.router_budget(3580.0, auto) - 2980.0) < 1e-9
    assert bridge.router_budget(3580.0, fixed) == 3580.0 * 0.6
    assert bridge.router_budget(1000.0, dict(fixed, repair=False)) == 900.0
    assert repair.max_rounds(fixed) == 5 and repair.max_rounds(dict(fixed, rounds="auto")) == repair.AUTO_ROUNDS


def test_critical_cli_passes_bridge_options():
    from haslam.route.critical_cli import _bridge_opts
    assert _bridge_opts(["rounds=auto", "router-share=0.8", "repair_reserve_s=900"]) == dict(
        rounds="auto", router_share=0.8, repair_reserve_s=900)


def test_slot_wait_comes_out_of_freeroutings_deadline(tmp_path, monkeypatch, capsys):
    """A wait for a host-wide Freerouting slot is spent from the caller's budget: the job
    timeout Freerouting gets is the budget less its start-up margin and the wait, and a wait
    over SLOT_WARN of the budget is logged."""
    import fcntl
    import threading
    import time as _t
    from haslam.route import freerouting as FR
    fake = tmp_path / "fake-freerouting"
    fake.write_text("#!/usr/bin/env python3\nimport sys\nopen(sys.argv[sys.argv.index('-do') + 1], 'w')"
                    ".write(' '.join(sys.argv))\n")
    fake.chmod(0o755)
    monkeypatch.setenv("HASLAM_BRIDGE_FREEROUTING", str(fake))
    monkeypatch.setenv("HASLAM_FR_SLOTS", "1")
    monkeypatch.setenv("HASLAM_FR_LOCKDIR", str(tmp_path / "slots"))
    (tmp_path / "slots").mkdir()
    held = open(tmp_path / "slots" / "slot0", "a")
    fcntl.flock(held, fcntl.LOCK_EX)
    threading.Timer(4.0, lambda: (fcntl.flock(held, fcntl.LOCK_UN), held.close())).start()
    t0 = _t.monotonic()
    run = FR.route(tmp_path / "board.dsn", tmp_path / "board.ses", tmp_path, budget_s=30.0)
    assert _t.monotonic() - t0 >= 3.5
    w = run.report["slot_wait_s"]
    assert w >= 3.0
    assert abs(run.report["job_timeout_s"] - (30.0 - 3.0 - w)) < 0.2          # margin min(15, 10 %) = 3 s
    assert "--router.job_timeout=00:00:2" in run.ses.read_text()               # 23-24 s, not 27
    assert "warning: waited" in capsys.readouterr().out


def test_slot_wait_ends_with_the_budget(tmp_path, monkeypatch):
    """With every slot held for good, route() runs without one once the budget is spent
    waiting, instead of hanging its caller."""
    import fcntl
    from haslam.route import freerouting as FR
    fake = tmp_path / "fake-freerouting"
    fake.write_text("#!/usr/bin/env python3\nimport sys\nopen(sys.argv[sys.argv.index('-do') + 1], 'w')"
                    ".write(' '.join(sys.argv))\n")
    fake.chmod(0o755)
    monkeypatch.setenv("HASLAM_BRIDGE_FREEROUTING", str(fake))
    monkeypatch.setenv("HASLAM_FR_SLOTS", "1")
    monkeypatch.setenv("HASLAM_FR_LOCKDIR", str(tmp_path / "slots"))
    (tmp_path / "slots").mkdir()
    held = open(tmp_path / "slots" / "slot0", "a")
    fcntl.flock(held, fcntl.LOCK_EX)
    run = FR.route(tmp_path / "board.dsn", tmp_path / "board.ses", tmp_path, budget_s=10.0)
    assert run.report.get("slot_gave_up") and run.ses is not None
    assert run.report["slot_wait_s"] < 10.0
    held.close()


def test_excess_counts_only_errors_beyond_the_input():
    from haslam.route import drc
    s = dict(errors=7, unconnected=2, by_type={"copper_edge_clearance": 4, "solder_mask_bridge": 2, "clearance": 1})
    base = {"copper_edge_clearance": 4, "solder_mask_bridge": 3}
    assert drc.excess(s, base) == 1          # the clearance error is the router's
    assert drc.excess(s, {}) == 7            # no baseline: every error counts, as before
    assert drc.excess(dict(by_type={}), base) == 0


def test_planes_on_renamed_layers_are_dropped():
    """analyse() names the open layers canonically (In1.Cu); KiCad writes the DSN plane on the
    layer's user name (GND_PLANE), and the plane was never dropped."""
    dsn = ('(pcb x (structure (layer F.Cu (type signal)) (layer GND_PLANE (type power)) '
           '(layer In2.Cu (type signal)) (layer B.Cu (type signal))'
           ' (plane GND (polygon GND_PLANE 0 0 0 100 0 100 100 0 100))'
           ' (plane VCC (polygon In2.Cu 0 0 0 100 0 100 100 0 100))))')
    lmap, _ = repair.layer_names(S.parse(dsn), ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"])
    t = S.parse(dsn)
    assert repair._drop_planes(t, {"GND": {"In1.Cu"}, "VCC": {"B.Cu"}}, lmap) == 1
    assert [str(p[1]) for p in S.findall(S.find(t, "structure"), "plane")] == ["VCC"]


def test_thermal_all_keeps_every_pads_corridors_after_a_starved_thermal(monkeypatch):
    """A repair round that finds a starved pad re-plans with the starved pads' corridors; under
    --thermal-all that dropped every other pad's corridors."""
    calls = []

    def fake_plan(info, path, opts):
        calls.append(opts["thermal_pads"])
        return SimpleNamespace()
    monkeypatch.setattr(repair.constraints, "plan", fake_plan)
    base = SimpleNamespace(plane_policy="keep")
    assert repair._thermal_plan(base, {}, "b.kicad_pcb", {"thermal_pads": "all"}, {}, {"p1"}) is base
    got = repair._thermal_plan(base, {}, "b.kicad_pcb", {"thermal_pads": ["p0"]}, {}, {"p0", "p1"})
    assert calls == [["p0", "p1"]] and got.plane_policy == "keep"


def test_no_time_for_a_routed_round_still_draws_the_spokes(tmp_path, monkeypatch):
    """With too little time left for a routed repair round (counted budgets: the router spends its
    whole share) and no last mile, the starved thermals of round 0 still get their spoke tracks,
    without the router, and the board with them is kept when KiCad's DRC finds it better."""
    starved = dict(violations=[dict(type="starved_thermal", severity="error", items=[]) for _ in range(3)],
                   unconnected_items=[])
    clean = dict(violations=[], unconnected_items=[])
    reports = [starved, clean]
    monkeypatch.setattr(repair.drc, "run", lambda board, out, timeout=900, cache=True: reports.pop(0))
    edits = []

    def edit_routing(path, dst, **kw):
        edits.append(kw)
        if path != dst:
            dst.write_text(path.read_text())
        else:
            dst.write_text(path.read_text() + "+spokes")
        return {"routing": []}
    monkeypatch.setattr(repair.pcbnew_io, "edit_routing", edit_routing)
    monkeypatch.setattr(repair.pcbnew_io, "zone_fills", lambda p: {"zones": []})
    spoke = dict(net="GND", layer="F.Cu", a=[0, 0], b=[1, 0], width=0.3)
    monkeypatch.setattr(repair, "analyse", lambda *a, **k: dict(
        widen={}, items=set(), nets=set(), spokes=[spoke], connect=set(), open={}, thermal=set(), unattributed=[]))
    monkeypatch.setattr(repair.freerouting, "route", lambda *a, **k: (_ for _ in ()).throw(AssertionError("router")))
    monkeypatch.setattr(repair, "clock_now", lambda: 1000.0)
    monkeypatch.setattr(repair, "time_left", lambda deadline: deadline - 1000.0)
    inp, out = tmp_path / "in.kicad_pcb", tmp_path / "out.kicad_pcb"
    inp.write_text("board")
    out.write_text("routed")
    rep = repair.loop(inp, out, tmp_path / "wd", SimpleNamespace(), {}, {}, deadline=1030.0, log=lambda m: None)
    assert rep["final"]["errors"] == 0
    assert rep["rounds"][1]["stopped"] == "time" and rep["rounds"][1]["spokes_only"]["kept"]
    assert out.read_text() == "routed+spokes"
    assert edits[-1] == dict(add=[spoke])
    # below SPOKES_MIN_S nothing is tried
    reports[:] = [starved]
    out.write_text("routed")
    rep = repair.loop(inp, out, tmp_path / "wd2", SimpleNamespace(), {}, {}, deadline=1010.0, log=lambda m: None)
    assert rep["final"]["errors"] == 3 and "spokes_only" not in rep["rounds"][1] and out.read_text() == "routed"


import pytest


@pytest.mark.parametrize("joined", [1, 0])
def test_spokes_with_no_routed_round_go_into_the_last_miles_first_round(tmp_path, monkeypatch, joined):
    """With the last mile on, the spoke tracks no routed round had time for are added to the last
    mile's first board before its joins and judged by that round's DRC (also when it joins
    nothing); there is no spokes-only round taking the last mile's time."""
    from haslam.route import lastmile
    starved = dict(violations=[dict(type="starved_thermal", severity="error", items=[]) for _ in range(3)],
                   unconnected_items=[{"items": []}, {"items": []}])
    after = dict(violations=[], unconnected_items=[{"items": []}] * (2 - joined))
    reports = [starved]
    monkeypatch.setattr(repair.drc, "run",
                        lambda board, out, timeout=900, cache=True: reports.pop(0) if reports else after)
    edits = []

    def edit_routing(path, dst, **kw):
        edits.append(kw)
        dst.write_text(path.read_text() + ("+spokes" if kw.get("add") else ""))
        return {"routing": []}
    monkeypatch.setattr(repair.pcbnew_io, "edit_routing", edit_routing)
    monkeypatch.setattr(repair.pcbnew_io, "zone_fills", lambda p: {"zones": []})
    spoke = dict(net="GND", layer="F.Cu", a=[0, 0], b=[1, 0], width=0.3)
    monkeypatch.setattr(repair, "analyse", lambda *a, **k: dict(
        widen={}, items=set(), nets=set(), spokes=[spoke], connect=set(), open={}, thermal=set(), unattributed=[]))
    monkeypatch.setattr(repair, "input_errors", lambda *a: {})
    seen = []

    def close(board, info, plan, fills, out, **kw):
        seen.append(board.read_text())
        if joined:
            out.write_text(board.read_text() + "+join")
        return dict(joined=joined, failed=0, ripped=[], added=["j"] * joined, nets={})
    monkeypatch.setattr(lastmile, "close", close)
    monkeypatch.setattr(lastmile, "open_nets", lambda rep: [])   # a list, as open_nets returns: round_robin sorts it
    monkeypatch.setattr(repair, "clock_now", lambda: 1000.0)
    monkeypatch.setattr(repair, "time_left", lambda deadline: deadline - 1000.0)
    inp, out = tmp_path / "in.kicad_pcb", tmp_path / "out.kicad_pcb"
    inp.write_text("board")
    out.write_text("routed")
    rep = repair.loop(inp, out, tmp_path / "wd", SimpleNamespace(), {}, {"last_mile": True}, deadline=1100.0,
                      log=lambda m: None)
    assert seen[0] == "routed+spokes"                 # the spokes were on the board the last mile joined on
    assert sum(1 for e in edits if e.get("add")) == 1   # once: later rounds build on that board
    assert rep["rounds"][1]["stopped"] == "time" and rep["rounds"][1]["spokes_pending"] == 1
    assert not any("spokes_only" in r for r in rep["rounds"])
    lm = next(r for r in rep["rounds"] if r["round"] == "lm1")
    assert lm["spokes"] == 1 and lm["kept"]
    assert rep["final"]["errors"] == 0 and rep["final"]["unconnected"] == 2 - joined
    assert out.read_text() == "routed+spokes" + ("+join" if joined else "")


def test_a_zone_nets_repair_does_not_depend_on_which_pair_kicad_names():
    """KiCad's DRC names a net's cut-off fill island as the zone in one run and as pads of its island in
    the next (atrivatech ch32v003, one input: 2 of 6 runs, at 2 threads as at 16), and analyse() spoked or
    split the plane by those names. Judged by the net's parts, both reports ask for the same repair."""
    pad, other = _pad("p1", "N", 0, 0), _pad("q1", "N", 5, 0)
    info = dict(pads=[pad, other], graphics=[], copper=["F.Cu", "B.Cu"], zones=[dict(uuid="z", net="N")])
    island = box(-2, -2, 2, 2).difference(box(-0.9, -0.9, 0.9, 0.9)).union(box(0.4, -0.1, 0.95, 0.1))
    main = box(3, -3, 8, 3)
    zone = dict(uuid="z", net="N", layers={"F.Cu": [_ring(island), _ring(main)]})
    plan = SimpleNamespace(net_class={"N": "haslam_A"}, classes={"haslam_A": SimpleNamespace(widths={"F.Cu": 0.2})},
                           matrix={}, pin_class={}, obstacle_classes={}, obstacles=[], copper=["F.Cu", "B.Cu"])
    as_zones = dict(violations=[], unconnected_items=[dict(items=[
        dict(description="Zone [N] on F.Cu, priority 0", uuid="z", pos=dict(x=-2, y=-2)),
        dict(description="Zone [N] on F.Cu, priority 0", uuid="z", pos=dict(x=3, y=-3))])])
    as_pads = dict(violations=[], unconnected_items=[dict(items=[
        dict(description="Pad 1 [N] of U1 on F.Cu", uuid="p1", pos=dict(x=0, y=0)),
        dict(description="Pad 1 [N] of U2 on F.Cu", uuid="q1", pos=dict(x=5, y=0))])])
    got = [repair.analyse(r, {}, info, plan, fills=[zone], layer_map={}, copper={}) for r in (as_zones, as_pads)]
    for a in got:
        assert len(a["spokes"]) == 1 and not a["connect"] and not a["open"]
        assert main.contains(Point(a["spokes"][0]["b"]))
    assert got[0]["spokes"] == got[1]["spokes"]
    # the fill geometry is fetched for both: the open net has a zone on the board
    assert repair.needs_fills(as_pads, info) and not repair.needs_fills(as_pads)


def test_a_zone_nets_cut_off_fill_without_a_spoke_splits_the_plane():
    """A fill island no spoke can join (no pad in it) makes the net's planes its pieces (`connect`) and
    re-routes it on the fill's layers, whichever items KiCad names."""
    other = _pad("q1", "N", 5, 0)
    info = dict(pads=[other], graphics=[], copper=["F.Cu", "B.Cu"], zones=[dict(uuid="z", net="N")])
    island, main = box(-2, -2, 1, 1), box(3, -3, 8, 3)
    zone = dict(uuid="z", net="N", layers={"F.Cu": [_ring(island), _ring(main)]})
    plan = SimpleNamespace(net_class={"N": "haslam_A"}, classes={"haslam_A": SimpleNamespace(widths={"F.Cu": 0.2})},
                           matrix={}, pin_class={}, obstacle_classes={}, obstacles=[], copper=["F.Cu", "B.Cu"])
    rep = dict(violations=[], unconnected_items=[dict(items=[
        dict(description="Zone [N] on F.Cu, priority 0", uuid="z", pos=dict(x=-2, y=-2)),
        dict(description="Pad 1 [N] of U2 on F.Cu", uuid="q1", pos=dict(x=5, y=0))])])
    a = repair.analyse(rep, {}, info, plan, fills=[zone], layer_map={}, copper={})
    assert a["connect"] == {"N"} and a["open"] == {"N": {"F.Cu"}} and not a["spokes"]


def test_round_0_has_its_drc_when_routing_spent_the_wall_time_kept_for_finish(tmp_path, monkeypatch):
    """With the keep spent now() is infinite, so the loop's deadline was inf, left() nan, its time stops never held, and
    haslam.proc gave the round-0 DRC 0.01 s: no verdict, no repair, and nothing said so. Finish starts from the same
    DRC, so round 0 may use the time kept for it; the loop's later steps stop."""
    from haslam import budget
    from haslam.route import bridge
    monkeypatch.delenv("HASLAM_DEADLINE", raising=False)
    rooms = []

    def run(board, out, timeout=900, cache=True):
        rooms.append(budget.kept_room())
        return dict(violations=[], unconnected_items=[{"items": []}])
    monkeypatch.setattr(repair.drc, "run", run)
    monkeypatch.setattr(repair.freerouting, "route", lambda *a, **k: (_ for _ in ()).throw(AssertionError("router")))
    inp, out = tmp_path / "in.kicad_pcb", tmp_path / "out.kicad_pcb"
    inp.write_text("board")
    out.write_text("routed")
    try:
        budget.set_mode("work")
        budget.set_ceiling(100.0)
        with budget.keep_wall(lambda: 1e6):
            assert budget.now() == float("inf")
            need = repair.round0_wall_s(out)
            rep = repair.loop(inp, out, tmp_path / "wd", SimpleNamespace(), {}, {"last_mile": True},
                              deadline=float("inf"), log=lambda m: None)
    finally:
        budget.set_mode("time")
    assert len(rooms) == 1 and need - 1.0 < rooms[0] <= need
    assert rep["final"]["unconnected"] == 1 and rep["rounds"][1]["stopped"] == "time"
    assert not bridge.no_verdict(dict(repair=rep), dict(repair=True), 100.0, 5.0)


def test_a_repair_stage_without_a_verdict_is_a_hazard():
    from haslam.route import bridge
    assert not bridge.no_verdict({}, dict(repair=False), 1.0, 5.0)
    skipped, = bridge.no_verdict({}, dict(repair=True), 1.0, 5.0)
    failed, = bridge.no_verdict(dict(repair=dict(rounds=[dict(round=0, drc_error="timed out")], final=None)),
                                dict(repair=True), 100.0, 5.0)
    assert skipped["code"] == failed["code"] == "repair_not_run"
    assert "5 s needed" in skipped["message"] and "timed out" in failed["message"]
