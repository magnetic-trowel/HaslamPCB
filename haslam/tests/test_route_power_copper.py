# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The pure rules of haslam.route.power_copper: width choice, spacing, runs, via candidates, net classes."""
import itertools
import math
import random
from types import SimpleNamespace

import numpy as np

import pytest
from shapely.geometry import Point, box
from shapely.ops import unary_union

from haslam.route import power_copper as pc


def test_ipc_width_monotone_and_known_point():
    # IPC-2221, 1 A, 10 K, 1 oz external: about 0.30 mm (12 mil)
    assert 0.27 < pc.ipc_width(1.0) < 0.33
    assert pc.ipc_width(2.0) > pc.ipc_width(1.0)
    assert pc.ipc_width(1.0, external=False) > pc.ipc_width(1.0)
    assert pc.ipc_width(0.0) == 0.0


def test_width_ladder_never_narrows():
    assert pc.width_ladder(0.25, 1.0) == [1.0, 0.8, 0.6, 0.5, 0.4, 0.3]
    assert pc.width_ladder(0.5, 1.0) == [1.0, 0.8, 0.6]
    assert pc.width_ladder(0.25, 0.55) == [0.5, 0.4, 0.3]
    assert pc.width_ladder(1.2, 1.0) == []          # already wider than the cap: left alone
    assert pc.width_ladder(1.0, 1.0) == []


def test_victim_gap_from_crosstalk_budget():
    # K = 1/(1+(D/h)^2): K 5% at h 0.2 mm -> D = 0.2*sqrt(19) = 0.87 mm
    assert pc.victim_gap(0.2, 0.05, 0.0, 10.0) == pytest.approx(0.2 * math.sqrt(19))
    k = 1.0 / (1.0 + (pc.victim_gap(0.3, 0.02, 0, 10) / 0.3) ** 2)
    assert k == pytest.approx(0.02)
    assert pc.victim_gap(1.5, 0.05, 0.5, 2.0) == 2.0       # 2-layer board: the cap
    assert pc.victim_gap(0.01, 0.05, 0.5, 2.0) == 0.5      # never below the floor


def test_signal_gap_beyond_clearance():
    assert pc.signal_gap(0.2, 0.0) == pytest.approx(0.4)    # pads: twice the clearance
    assert pc.signal_gap(0.15, 0.25) == pytest.approx(0.5)  # 3W centre to centre: 2x the signal's width
    assert pc.signal_gap(0.3, 0.1, clr_mult=1.0, w_mult=0.0) == pytest.approx(0.3)


def test_runs_take_minimum_and_merge_short():
    xs = [i * 0.1 for i in range(31)]                       # 3 mm track
    w = [1.0] * 31
    assert pc.runs(w, xs, 0.25, 1.0) == [(0.0, pytest.approx(3.0), 1.0)]
    # a 0.3 mm pinch in the middle: three runs, the pinch at the original width... widened
    # neighbours are 1.4 mm long, so they stay; the pinch is kept narrow
    w2 = [1.0] * 14 + [0.25] * 3 + [1.0] * 14
    r = pc.runs(w2, xs, 0.25, 1.0)
    assert [x[2] for x in r] == [1.0, 0.25, 1.0]
    assert r[0][0] == 0.0 and r[-1][1] == pytest.approx(3.0)
    for (a0, a1, _), (b0, b1, _) in zip(r, r[1:]):
        assert a1 == pytest.approx(b0)                      # pieces join end to end
    # a short wide run between narrow ones is lowered, never kept wider than its samples
    w3 = [0.25] * 10 + [0.8] * 3 + [0.25] * 18
    r3 = pc.runs(w3, xs, 0.25, 1.0)
    assert all(x[2] == 0.25 for x in r3)
    # every run is at most the minimum width of the samples it covers
    w4 = [0.6] * 12 + [0.4] * 12 + [1.0] * 7
    for x0, x1, wr in pc.runs(w4, xs, 0.25, 1.0):
        cov = [wi for xi, wi in zip(xs, w4) if x0 - 1e-9 <= xi <= x1 + 1e-9]
        assert wr <= min(cov) + 1e-9


def test_runs_climb_a_corridor_that_opens_gradually():
    # each width holds for less than min_run: the wide end stays wide, in steps of min_run
    w = [0.2] * 7 + [0.3] * 2 + [0.4] * 2 + [0.5] * 2 + [0.6] * 4 + [0.8] * 3 + [1.0] * 2 + [1.2] * 4 + [1.5] * 7
    xs = [i * 0.1 for i in range(len(w))]
    r = pc.runs(w, xs, 0.2, 1.0)
    assert r[0][2] == 0.2 and r[-1][2] >= 1.0
    assert all(b - a >= 1.0 - 1e-9 for a, b, wr in r if wr > 0.2)


def test_runs_have_the_least_resistance_of_all_partitions():
    rng = random.Random(1)
    levels = [0.2, 0.4, 0.6, 1.0]
    for _ in range(100):
        n, m = rng.randint(2, 7), rng.randint(0, 4)
        w = [rng.choice(levels) for _ in range(n)]

        def legal(seg):
            near = [[seg[j][1] for j in (i - 1, i + 1) if 0 <= j < len(seg)] for i in range(len(seg))]
            return all(wr <= 0.2 or k - 1 >= m or all(wr < x for x in nb) for (k, wr), nb in zip(seg, near))
        best = min(sum(1 / x for x in c) for c in itertools.product(*[[v for v in levels if v <= x] for x in w])
                   if legal([(len(list(g)), k) for k, g in itertools.groupby(c)]))
        r = pc.runs(w, [float(i) for i in range(n)], 0.2, m)
        got = [next(wr for a, b, wr in r if a <= i <= b) for i in range(n)]
        assert all(a <= b for a, b in zip(got, w))
        assert sum(1 / x for x in got) == pytest.approx(best)


def test_runs_short_track_widened_whole():
    xs = [0.0, 0.1, 0.2, 0.3]
    assert pc.runs([0.6] * 4, xs, 0.25, 1.0) == [(0.0, 0.3, 0.6)]


def test_ring_candidates_outside_pad_within_reach():
    pad = box(-0.5, -0.3, 0.5, 0.3)
    rv = 0.3
    c = pc.ring_candidates(pad, rv, 1.0)
    assert c, "no candidates"
    ds = [d for d, _, _ in c]
    assert ds == sorted(ds)                                  # nearest first
    for d, x, y in c:
        p = Point(x, y)
        assert p.distance(pad) >= rv - 1e-6                  # the via clears the pad
        assert p.distance(pad) <= 1.0 + rv + 1e-6            # within reach of the pad edge


def test_classify_switch_nodes_never_power():
    brief = dict(
        nets={"+3V3": dict(role="rail"), "GND": dict(role="ground"), "SW": dict(role="switch_node"),
              "XIN": dict(role="clock"), "FB": dict(role="signal"), "D0": dict(role="signal"),
              "VSW": dict(role="rail")},
        structures=[dict(kind="victim", nets=["FB"]), dict(kind="commutation_cell", sw="VSW")])
    power, ground, switch, victims = pc.classify(brief, ["+3V3", "GND", "SW", "XIN", "FB", "D0", "VSW"])
    assert power == {"+3V3"}
    assert ground == {"GND"}
    assert {"SW", "VSW"} <= switch
    assert victims == {"XIN", "FB"}


def test_net_currents_from_operating_facts():
    op = dict(parts={"U1": dict(I_A=[0.01, 0.2], I_sustained_A=0.05), "U2": dict(I_sustained_A=0.3),
                     "R1": dict(I_A=[0.0, 0.0])})
    nets = {"U1": {"+3V3", "GND", "SDA"}, "U2": {"+5V", "GND"}, "R1": {"+3V3", "X"}}
    cur = pc.net_currents(op, nets, {"+3V3", "+5V"}, {"GND"})
    assert cur["+3V3"] == pytest.approx(0.2)        # upper end of I_A
    assert cur["+5V"] == pytest.approx(0.3)         # I_sustained_A when no I_A
    assert cur["GND"] == pytest.approx(0.5)         # every powered part's return
    assert "SDA" not in cur


def test_width_cap_grows_with_current_only():
    assert pc.width_cap(1.0, 0.1) == 1.0            # small currents: the free-space default
    assert pc.width_cap(1.0, None) == 1.0
    w = pc.width_cap(1.0, 3.0)                      # 9 A design current: IPC asks for more
    assert w == pytest.approx(min(3.0, pc.ipc_width(9.0)))
    assert w > 1.0
    assert pc.width_cap(1.0, 100.0) == 3.0          # capped


def test_runs_short_pinch_between_wider_terminates():
    xs = [i * 0.1 for i in range(31)]
    w = [1.0] * 14 + [0.6] * 3 + [1.0] * 14             # a short 0.6 pinch, wider than the original
    r = pc.runs(w, xs, 0.25, 1.0)
    assert [x[2] for x in r] == [1.0, 0.6, 1.0]


def test_share_proportional_to_current():
    assert pc.share(1.0, 1.0) == pytest.approx(0.5)      # a supply and its return: equal
    assert pc.share(3.0, 1.0) == pytest.approx(0.75)     # the larger current takes more
    assert pc.share(None, 2.0) == pytest.approx(0.5)     # without both currents: equal
    # the share minimises I1^2/w1 + I2^2/w2 at w1 + w2 fixed
    i1, i2, room = 3.0, 1.0, 2.0
    best = min((i1 ** 2 / w + i2 ** 2 / (room - w), w) for w in [k * room / 1000 for k in range(1, 1000)])[1]
    assert best / room == pytest.approx(pc.share(i1, i2), abs=2e-3)


def test_process_of_assembly():
    assert pc.process_of({"process": "unknown"}) == "reflow"         # unknown: the common case
    assert pc.process_of(None) == "reflow"
    assert pc.process_of({"hand_solder_ok": True}) == "hand"
    assert pc.process_of({"process": "vapour phase"}) == "vapour_phase"
    assert pc.process_of({"process": "wave"}) == "wave"


def test_neck_rule_by_class_process_and_current():
    assert pc.pkg_class(0.3) == "0201" and pc.pkg_class(0.6) == "0402"
    assert pc.pkg_class(0.95) == "0603-0805" and pc.pkg_class(1.6) == "1206+"
    assert pc.neck_rule(0.6, "reflow") == pytest.approx(0.25)        # 0402 land
    assert pc.neck_rule(0.3, "reflow") == pytest.approx(0.15)        # 0201
    assert pc.neck_rule(1.6, "reflow") == pytest.approx(1.6)         # 1206 and up: no copper wider than the land
    assert pc.neck_rule(1.6, "hand") == pytest.approx(0.5)
    assert pc.neck_rule(1.6, "vapour_phase") == pytest.approx(0.5)
    assert pc.neck_rule(0.6, "wave") == pytest.approx(0.6)
    # a series part in a rail keeps the width its current needs
    w = pc.neck_rule(0.95, "reflow", series_current_a=0.5)
    assert w == pytest.approx(max(0.3, pc.ipc_width(1.5)))
    assert pc.neck_rule(0.6, "reflow", series_current_a=5.0) is None  # needs more than the land: no neck


def test_neck_half_keeps_wide_copper_off_the_land():
    d = np.array([0.0, 0.3, 0.5, 1.0, 2.0])
    h = pc.neck_half(d, 0.25, 0.5)
    assert h[0] == pytest.approx(0.125) and h[2] == pytest.approx(0.125)
    assert h[3] == pytest.approx(0.5) and h[4] == pytest.approx(1.5)
    # copper of half-width h centred at d keeps d - h >= neck_len wherever it is wider than the neck
    assert all(di - hi >= 0.5 - 1e-9 for di, hi in zip(d, h) if hi > 0.125 + 1e-9)


def test_strips_cover_and_stay_inside():
    from shapely.geometry import LineString
    region = box(0, 0, 5, 2).union(box(0, 0, 1, 6))
    w = 0.5
    segs = pc.strips(region, w)
    cov = unary_union([LineString([a, b]).buffer(w / 2) for a, b in segs])
    assert cov.difference(region).area < 1e-3             # nothing outside the region
    assert cov.area > 0.95 * region.area                   # and it is (almost) covered


def test_share_room_splits_by_current():
    from shapely.geometry import LineString

    class Sp:
        max_need = 0.2

        def _pair(self, a, b, layer):
            return None

    obj = pc.PowerCopper.__new__(pc.PowerCopper)
    obj.sp = Sp()
    obj.o = dict(pc.DEFAULTS)
    obj.current = {"A": 3.0, "B": 1.0}
    free = box(-1, -10, 5, 10)
    cand = {"A": dict(seeds=LineString([(0, -10), (0, 10)]), free=free, cap=20.0),
            "B": dict(seeds=LineString([(4, -10), (4, 10)]), free=free, cap=20.0)}
    claim = obj._share_room(cand, "F.Cu", steps=60)
    xa = claim["A"].intersection(box(0, -1, 5, 1)).bounds[2]       # A's reach toward B
    xb = claim["B"].intersection(box(-1, -1, 4, 1)).bounds[0]
    assert xa == pytest.approx(0.75 * 4.0, abs=0.25)                # w ~ I: A takes 3/4 of the room
    assert xb - xa == pytest.approx(0.2 + pc.VTOL, abs=0.02)        # the clearance between them
    obj.current = {}
    claim = obj._share_room(cand, "F.Cu", steps=60)
    assert claim["A"].intersection(box(0, -1, 5, 1)).bounds[2] == pytest.approx(2.0, abs=0.25)   # equal
    obj.o = dict(pc.DEFAULTS, share=False)                          # first come: the larger current takes all
    obj.current = {"A": 3.0, "B": 1.0}
    claim = obj._share_room(cand, "F.Cu", steps=60)
    assert claim["A"].intersection(box(0, -1, 5, 1)).bounds[2] > 3.5


def test_via_on_tracks_keeps_neck_clear():
    from shapely.geometry import LineString

    class It:
        geom = LineString([(0, 0), (3, 0)])
        r = 0.1
    land = box(-0.3, -0.25, 0.3, 0.25)
    c = pc._via_on_tracks([It()], land, 0.3, 0.5, 1.0)
    assert c and c == sorted(c)
    for d, x, y in c:
        assert y == pytest.approx(0.0)                        # on the routed track: no second entry
        assert 0.8 - 1e-6 <= Point(x, y).distance(land) <= 1.3 + 1e-6


def test_a_series_part_is_found_by_its_nets_not_its_pad_count():
    """pad_currents took 'series with a rail' as exactly two pads: a 4-pad fuse holder (VIN, VIN, +5V, +5V) and a
    P-FET switch with its drain tab (VIN, GATE, +5V, +5V) carried 0 A. Now: no ground pad and two nets (one power),
    or two power nets beside a gate; the rail current shared over each net's pads, none on the gate."""
    from haslam.route.power_copper import pad_currents
    op = {"parts": {"U1": {"I_A": 2.0}}}
    pads = [("U1", "+5V"), ("U1", "GND"), ("F1", "VIN"), ("F1", "VIN"), ("F1", "+5V"), ("F1", "+5V"),
            ("Q1", "VIN"), ("Q1", "GATE"), ("Q1", "+5V"), ("Q1", "+5V")]
    cur = pad_currents(op, pads, {"VIN", "+5V"}, {"GND"})
    assert cur[("F1", "VIN")] == pytest.approx(1.0) and cur[("F1", "+5V")] == pytest.approx(1.0)
    assert cur[("Q1", "VIN")] == pytest.approx(2.0) and cur[("Q1", "+5V")] == pytest.approx(1.0)
    assert cur[("Q1", "GATE")] == 0.0


def test_separate_returns_and_ambiguous_return_fallback():
    op = {"parts": {"J1": {"I_A": [1, 5]}, "J2": {"I_A": 3}, "U1": {"I_A": 0.1}}}
    nets = {"J1": {"VIN", "PGND"}, "J2": {"VBUS", "GND"}, "U1": {"VIN"}}
    for unknown in ({"VIN"}, {"VIN", "PGND", "GND"}):
        nets["U1"] = unknown
        cur = pc.net_currents(op, nets, {"VIN", "VBUS"}, {"PGND", "GND"})
        assert cur == pytest.approx({"VIN": 5.1, "PGND": 5.1, "VBUS": 3, "GND": 3.1})


def test_design_currents_use_staged_netlist_without_weakening_part_loads(tmp_path, monkeypatch):
    nl = tmp_path / "source.json"
    nl.write_text('{"nets":[{"name":"VIN","i_max":3},{"name":"CC","i_max":1}]}')
    monkeypatch.setenv("HASLAM_POWER_NETLIST", str(nl))
    board = tmp_path / "stage" / "test.kicad_pcb"
    nets = {"J": {"VIN", "GND"}}
    assert pc.design_currents(board, None, nets, {"VIN"}, {"GND"}) == {"VIN": 3}
    op = {"parts": {"J": {"I_A": 4}}}
    assert pc.design_currents(board, op, nets, {"VIN"}, {"GND"}) == {"VIN": 4, "GND": 4}


# ---- one current per net for power copper and the width gate (F7 audit, 2026-12-24: +3V3 sized at the DC plan's 0.072 A
# and judged at 0.5 A; the switch node judged at 1 A and never sized)
def _netlist(tmp_path, monkeypatch, *nets):
    import json
    d = tmp_path / "out"
    d.mkdir()
    (d / "netlist.json").write_text(json.dumps({"board": {}, "nets": list(nets)}))
    monkeypatch.delenv("HASLAM_POWER_NETLIST", raising=False)
    monkeypatch.delenv("HASLAM_WIDTH_INJECTIONS", raising=False)
    return d / "b.kicad_pcb"


def _bare(project, tracks=(), power=(), ground=(), switch=()):
    from types import SimpleNamespace as NS
    p = object.__new__(pc.PowerCopper)
    p.path = p.project = project
    p.o = dict(pc.DEFAULTS)
    p.log = lambda *a: None
    p.board = NS(tracks=list(tracks), vias=[])
    p.power, p.ground, p.current, p.current_src = set(power), set(ground), {}, {}
    p.edits, p.rated, p.switch = {}, {}, set(switch)
    return p


def test_run_sizes_the_staged_board_with_the_projects_netlist(tmp_path, monkeypatch):
    seen = {}

    class Stop(Exception):
        pass

    def fake(path, opts=None, log=print, project=None):
        seen.update(path=path, project=project)
        raise Stop
    project = _netlist(tmp_path, monkeypatch, {"name": "+3V3", "i_max": 0.5})
    routed = tmp_path / "s1" / "b.kicad_pcb"
    routed.parent.mkdir()
    routed.write_text("(kicad_pcb)")
    monkeypatch.setattr(pc, "PowerCopper", fake)
    with pytest.raises(Stop):
        pc.run(routed, tmp_path / "o.kicad_pcb", workdir=tmp_path / "w", project=project)
    assert pc.design_currents(seen["project"], None, {}, {"+3V3"}, set()) == {"+3V3": 0.5}
    assert pc.design_currents(seen["path"], None, {}, {"+3V3"}, set()) == {}         # what it read before


def test_rails_take_the_width_gates_current_not_the_assumed_plan(tmp_path, monkeypatch):
    from haslam.physics import width_check as WC
    p = _bare(_netlist(tmp_path, monkeypatch, {"name": "+3V3", "i_max": 0.5}), power={"+3V3", "VX"}, ground={"GND"})
    p.current, p.current_src = {"+3V3": 0.072, "GND": 0.066}, {"+3V3": "plan (assumed)", "GND": "plan (assumed)"}
    monkeypatch.setattr(WC, "netlist_with_estimates", lambda path, nl, *a, **k: {"nets": nl["nets"] + [
        dict(name="GND", i_max=0.198, tier="dc_plan", confidence="high"),
        dict(name="VX", i_max=9.0, tier="part_rating", confidence="low")]})
    p._gate_currents()
    assert p.current == {"+3V3": 0.5, "GND": 0.198}
    assert "VX" not in p.current                       # the gate only warns there


def test_a_declared_switch_node_gets_the_narrowest_width_that_passes(tmp_path, monkeypatch):
    from haslam.board.model import Track
    from haslam.physics import width_check as WC
    tr = [Track("a", "SW", "F.Cu", 0.35, (0, 0), (5, 0)), Track("b", "OK", "F.Cu", 0.35, (0, 2), (5, 2))]
    p = _bare(_netlist(tmp_path, monkeypatch, {"name": "SW", "i_max": 1.0}, {"name": "OK", "i_max": 0.1},
                       {"name": "+3V3", "i_max": 0.5}), tr, power={"+3V3"}, switch={"SW", "OK"})

    def gate(path, nl, injections=None, pc=None, nets=None):
        w = min(t.width for t in pc.board.tracks if t.net == "SW")
        return {"fail": ["SW"] if "SW" in nets and w < need else []}
    monkeypatch.setattr(WC, "check", gate)
    need = 0.45
    assert p.rated_widths() == {"SW": dict(amps=1.0, from_mm=0.35, to_mm=0.5)}
    assert p.board.tracks == tr                        # the board itself is untouched
    need = 99.0
    assert p.rated_widths()["SW"]["to_mm"] is None


def test_a_width_that_still_fails_names_net_place_and_what_was_tried(tmp_path, monkeypatch):
    from haslam.board.model import Track
    p = _bare(_netlist(tmp_path, monkeypatch), [Track("a", "SW", "F.Cu", 0.35, (0, 0), (5, 0))])
    p.rated = {"SW": dict(amps=1.0, from_mm=0.35, to_mm=0.5)}
    p.edits = {"a": [((0, 0), (3, 0), 0.5, "a"), ((3, 0), (5, 0), 0.35, "x")]}
    p.beside = lambda *a: ("track of ADC_IN", 0.2)
    row = dict(i_max=1.0, physics_fail=["heat"], hot_at=dict(x=4.0, y=0.0, layer="F.Cu"))
    r = pc.width_report(p, dict(accepted=True, after_rows={"SW": row}), set())
    assert r["rated"]["SW"]["widened_mm"] == 3 and len(r["lines"]) == 1
    for s in ("SW: still fails", "1 A", "routed 0.35 mm, needs 0.5 mm", "(4.00, 0.00) F.Cu", "0.2 mm from track of ADC_IN"):
        assert s in r["lines"][0]


def test_ground_keeps_no_crosstalk_gap_from_a_switch_node_or_an_ordinary_signal():
    me = SimpleNamespace(o=pc.DEFAULTS, power={"VIN"}, ground={"GND"}, switch={"SW"}, victims={"FB"}, paired={"D+", "D-"}, antenna_fps={"ANT"},
                         h={"F.Cu": 0.2}, sp=SimpleNamespace(need=lambda *a: 0.2))

    def gap(own, net, fp=None, kind="track"):
        it = SimpleNamespace(kind=kind, net=net, fp=fp, width=0.25)
        return pc.PowerCopper._extra(me, it, "F.Cu", "F.Cu", own)
    for net in ("SW", "DRV"):
        assert gap("GND", net) is None and gap("VIN", net) > 0.2
    for net in ("FB", "D+"):
        assert gap("GND", net) == gap("VIN", net) > 0.2
    assert gap("GND", "", "ANT", "pad") == pc.DEFAULTS["antenna_gap"]
