# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.width_check's physics verdict: drop at i_max, hottest rise of a 1-D fin network fitted to IPC, current density."""
import math

import pytest

pytest.importorskip("shapely")
pytest.importorskip("scipy")
P = pytest.importorskip("haslam.route.power_copper")
from haslam.board.model import Track  # noqa: E402
from shapely.geometry import box  # noqa: E402

from haslam.physics import width_check as wc  # noqa: E402


def test_report_compares_actual_screen_limits(monkeypatch, capsys):
    limits = wc._screen_limits(.9, 10., 279.7, .05)
    assert limits == pytest.approx(dict(rise_c=9., j_a_mm2=251.73, drop_mv=45.))
    assert wc._screen_limits(1., 10., 279.7)["drop_mv"] is None
    row = dict(verdict="fail", physics_verdict="fail", ipc_verdict="pass",
               physics_fail=["current_density"], i_max=3., j_a_mm2=252.4,
               basis="branch", tier="declared", confidence="high", screen_limits=limits,
               drop_mv=8., drop_load="L1", drop_allow_mv=50., hot_at={"x": 1}, hot_rise_c=8.,
               need_max_mm=.5, min_mm=.5, short_mm=0., total_mm=1., exempt_mm=0., poured_mm=1.)
    monkeypatch.setattr(wc, "check", lambda *a: dict(nets={"SW": row}, unresolved_inputs=[],
                        fail=["SW"], warn=[], fail_physics=["SW"], fail_ipc=[], margin=.9,
                        verdict="physics", rise_limit_c=10, rise_c=10, j_limit_a_mm2=279.7,
                        basis="branch", heat_law="ipc2221"))
    assert wc.main(["example"]) == 1
    text = capsys.readouterr().out
    assert "J 252.4 of 251.73" in text and "8 of 45 mV" in text and "8 of 9 C" in text


def _pad(tok, x, y, w=2.0, h=2.0):
    return (tok, box(x - w / 2, y - h / 2, x + w / 2, y + h / 2), ["F.Cu"])


def _track(a, b, w, net="P"):
    return Track(uuid="", net=net, layer="F.Cu", width=w, start=a, end=b)


def _judge(tracks, pads, amps, v_allow=None, rise=10.0):
    inj = {pads[0][0]: 1.0, pads[-1][0]: -1.0}
    return wc.physics_net("P", tracks, [], pads, {}, inj, amps, rise, v_allow=v_allow)


def test_fin_matches_the_closed_form():
    """One fin, both ends held at 0 by stiff sinks: the middle sits at T_inf (1 - 1 / cosh(L / 2 lambda))."""
    L, kA, G, q = 0.01, 5e-6, 0.2, 2.0
    _T, hot = wc.fin_network(2, [(0, 1, L, kA, G, q)], sinks=[(0, 1e6), (1, 1e6)], samples=201)
    m = L / math.sqrt(kA / G)
    assert hot[0][0] == pytest.approx(q / G * (1 - 1 / math.cosh(m / 2)), rel=1e-3)
    assert hot[0][1] == pytest.approx(0.5, abs=0.01)


def test_film_reproduces_ipc_for_an_infinite_track():
    """At the IPC ampacity an infinitely long track rises exactly the limit: I^2 R' / G' = rise."""
    for w in (0.127, 0.4, 2.0):
        i = wc.ampacity(w, 0.035, 10.0)
        assert w == pytest.approx(wc.ipc2221_width_mm(i, 10.0, 35), rel=1e-6)
        assert i * i * wc.RHO_CU / (w * 1e-3 * 0.035e-3) / wc.film_g(w, 0.035, 10.0) == pytest.approx(10.0)


def test_long_narrow_trace_fails_heat_like_ipc():
    """50 mm of 0.2 mm at 1.2 A: IPC-2221 wants 0.36 mm; the fin model's middle reaches the long-track rise."""
    pads = [_pad("A.1", 0, 0), _pad("B.1", 52, 0)]
    r = _judge([_track((0, 0), (52, 0), 0.2)], pads, 1.2)
    ipc_rise = (1.2 / wc.ampacity(0.2, 0.035, 10.0)) ** 2 * 10.0
    assert wc.ipc2221_width_mm(1.2, 10.0, 35) > 0.2
    assert "heat" in r["physics_fail"]
    assert r["hot_rise_c"] == pytest.approx(ipc_rise, rel=0.03)
    assert r["hot_at"]["width_mm"] == pytest.approx(0.2) and abs(r["hot_at"]["x"] - 26) < 2


def _necked(w_neck, bare):
    """2 mm track, a `bare` mm long neck of w_neck beyond the 2 mm tracks' round ends, 2 mm track, pads at the ends."""
    x1 = 10 + bare + 2.0                              # the 2 mm caps cover 1 mm of the neck at each end
    tracks = [_track((0, 0), (10, 0), 2.0), _track((10, 0), (x1, 0), w_neck), _track((x1, 0), (x1 + 10, 0), 2.0)]
    return tracks, [_pad("A.1", 0, 0), _pad("B.1", x1 + 10, 0)]


def test_short_neck_between_wide_copper_passes():
    """A 0.5 mm long, 0.4 mm wide neck between two 2 mm tracks at 3 A (IPC-2221: 59 C as an infinite track,
    1.37 mm needed) stays near the wide copper's own rise; 214 A/mm^2 is under the fusing limit."""
    r = _judge(*_necked(0.4, 0.5), 3.0)
    assert (3.0 / wc.ampacity(0.4, 0.035, 10.0)) ** 2 * 10 > 50
    assert r["physics_fail"] == [], r
    wide = (3.0 / wc.ampacity(2.0, 0.035, 10.0)) ** 2 * 10
    assert r["hot_rise_c"] < 10 and r["hot_rise_c"] < wide + 1.0
    assert r["j_a_mm2"] == pytest.approx(3.0 / (0.4 * 0.035), rel=1e-3)
    # the same neck 10 mm long is a track again: it fails
    r = _judge(*_necked(0.4, 10.0), 3.0)
    assert "heat" in r["physics_fail"]


def test_pin_entry_from_wide_copper_passes():
    """The datasheet layout: a 2 mm track ends, a 0.4 mm entry runs 0.5 mm bare into a 0.4 x 1.0 mm pin (the load)."""
    tracks = [_track((0, 0), (10, 0), 2.0), _track((10, 0), (12, 0), 0.4)]
    pads = [_pad("A.1", 0, 0), _pad("U1.3", 12, 0, w=1.0, h=0.4)]
    r = _judge(tracks, pads, 3.0)
    assert r["physics_fail"] == [], r
    assert r["hot_rise_c"] < 10


def test_a_neck_above_the_fusing_density_fails():
    """0.127 mm at 3 A is 675 A/mm^2: over Onderdonk's 1 s fusing density, however short and well sunk."""
    assert wc.J_MAX == pytest.approx(280, rel=0.02)
    r = _judge(*_necked(0.127, 0.5), 3.0)
    assert r["physics_fail"] == ["current_density"]
    assert r["j_at"]["width_mm"] == pytest.approx(0.127)


def test_long_thin_trace_fails_drop_while_cool():
    """300 mm of 0.5 mm at 0.5 A rises ~1 C but drops 147 mV, over 0.5 x 2 % of 3.3 V = 33 mV."""
    pads = [_pad("A.1", 0, 0), _pad("B.1", 300, 0)]
    r = _judge([_track((0, 0), (300, 0), 0.5)], pads, 0.5, v_allow=0.033)
    assert r["physics_fail"] == ["drop"]
    assert r["hot_rise_c"] < 2
    # the pads are ideal: the drop is the track's length between the pad edges, 298 mm
    assert r["drop_mv"] == pytest.approx(1.72e-5 * 298 / (0.5 * 0.035) * 0.5 * 1e3, rel=0.02)


def test_drop_allowance_sources():
    nets = {"V5": {"name": "V5", "v": [0, 5.5], "kind": "power", "i_max": 2},
            "GND": {"name": "GND", "v": [0, 0], "kind": "ground", "i_max": 3},
            "SW": {"name": "SW", "v": [0, 5.5], "kind": "switching", "i_max": 2}}
    term = {"terms": [{"id": "T-DROP", "obs": "drop.rail", "where": {"rail": "V5"}, "max": "150 mV"}]}
    assert wc.drop_allowance("V5", nets, term)[0] == pytest.approx(0.075)
    facts = {"schema": "haslam.intent/1", "facts": {"nets": {"V5": {"V_V": 5.0}}, "requirements": {"drop_share": 0.04}}}
    assert wc.drop_allowance("V5", nets, facts)[0] == pytest.approx(0.5 * 0.04 * 5.0)
    assert wc.drop_allowance("V5", nets, None)[0] == pytest.approx(0.5 * 0.02 * 5.5)
    assert wc.drop_allowance("GND", nets, facts)[0] == pytest.approx(0.5 * 0.04 * 5.0)
    assert wc.drop_allowance("SW", nets, None)[0] is None


# obd-solar-like ground: J1 feeds VIN through fuse F1 to VBAT, U1 (a converter) loads VBAT and sources VOUT into J2;
# U9 -> U8 is a 50 mA side load, all the DC plan knows about the ground
_RAILS = {"VIN": {"J1.1": 3.5, "F1.1": -3.5}, "VBAT": {"F1.2": 3.5, "U1.1": -3.5}, "VOUT": {"U1.5": 2.0, "J2.1": -2.0}}
_PINS = {"J1": {"GND": ["J1.2"]}, "U1": {"GND": ["U1.3", "U1.4"]}, "J2": {"GND": ["J2.2"]}, "F1": {},
         "U9": {"GND": ["U9.2"]}, "U8": {"GND": ["U8.2"]}}
_PLAN = {"U9.2": 0.05, "U8.2": -0.05}


def test_unbalanced_input_cannot_supply_a_derived_return_through_a_fuse():
    rails = {"input": {"J1.1": 3.5, "F1.1": -0.05},
             "filtered": {"F1.2": 3.5, "U1.1": -3.5}}
    omitted = set()
    inj, notes = wc.derive_ground("GND", rails, _PINS, unbalanced=omitted)
    assert omitted == {"input"}
    assert not inj
    assert any("input: unbalanced rail" in note for note in notes)
    assert any("filtered: no ground pin" in note for note in notes)


def test_ground_shield_requires_distinct_named_return_on_same_part_and_net():
    from types import SimpleNamespace as NS
    def pad(fn, number, net="GND"):
        return NS(pinfunction=fn, number=number, net=net)
    pins = [pad("SHIELD_SH", "SH"), pad("SHIELD_SH", "SH"), pad("GND", "1", "ISO")]
    board = NS(footprints=[NS(ref="J", pads=pins)])
    assert not wc._separate_shields(board, {"GND", "ISO"})
    pins.extend([pad("GND_A12", "A12"), pad("S1", "2")])
    assert wc._separate_shields(board, {"GND"}) == {("GND", "J.SH")}
    pins.append(pad("GND", "SH"))
    assert not wc._separate_shields(board, {"GND"})


def test_repeated_undriven_lands_do_not_short_the_sheet():
    from haslam.physics import copper_sheet as sheet
    def solve(tokens, inj, **kw):
        pads = [_pad(k, x, 0, .5, .5) for k, x in zip(tokens, [0, 2, 8, 10])]
        return sheet.evaluate("P", [_track((0, 0), (10, 0), .5)], [], pads, {}, inj,
                              {}, 1.6, {"F.Cu": .0001}, electrical_only=True, **kw)
    flow = {"A": 1, "B": -1}
    reference = solve(["A", "T1", "T2", "B"], flow)
    repeated = ["A", "T", "T", "B"]
    assert solve(repeated, flow) == reference
    # The lands of a driven terminal are one node: from T the current takes the land next to B, and none flows
    # between the two lands.
    near = solve(["A", "T1", "T", "B"], {"T": 1, "B": -1})
    both = solve(repeated, {"T": 1, "B": -1})
    assert both["drop"] == pytest.approx(near["drop"]) and both["power"] == pytest.approx(near["power"])
    with pytest.raises(sheet.Unsupported, match="duplicate"):
        solve(repeated, {"T": 1, "B": -1}, loss_map=True)


def test_derive_ground_mirrors_the_rails():
    """Loads return their current at their ground pins; the source takes it out, through the fuse to J1; the
    converter's pins carry input minus output (3.5 - 2 A)."""
    inj, notes = wc.derive_ground("GND", _RAILS, _PINS)
    assert inj["J1.2"] == pytest.approx(-3.5)
    assert inj["U1.3"] + inj["U1.4"] == pytest.approx(1.5)
    assert inj["J2.2"] == pytest.approx(2.0)
    assert sum(inj.values()) == pytest.approx(0.0)
    inj, src, absolute, _n = wc.ground_injections("GND", 4.0, {}, _PLAN, _RAILS, _PINS)
    assert src == "derived" and absolute
    assert sum(v for v in inj.values() if v > 0) == pytest.approx(4.0)      # 3.5 A returned, scaled up to i_max
    assert wc.ground_injections("GND", 4.0, {"J1.2": -1, "J2.2": 1}, _PLAN, _RAILS, _PINS)[1] == "given"
    assert wc.ground_injections("GND", 4.0, {}, _PLAN, {}, _PINS)[1] == "plan (partial)"


def _ground_board(w_return):
    pads = [_pad("J1.2", 0, 0), _pad("U1.3", 20, 0, 0.6, 0.6), _pad("U1.4", 20, 1.0, 0.6, 0.6), _pad("J2.2", 40, 0),
            _pad("U9.2", 20, 6, 0.6, 0.6), _pad("U8.2", 26, 6, 0.6, 0.6)]
    tracks = [_track((0, 0), (20, 0), w_return, "GND"), _track((20, 0), (40, 0), 2.0, "GND"),
              _track((20, 0), (20, 1.0), 0.4, "GND"), _track((20, 1.0), (20, 6), 0.127, "GND"),
              _track((20, 6), (26, 6), 0.127, "GND")]
    return tracks, pads


def _judge_gnd(tracks, pads, inj, absolute):
    return wc.physics_net("GND", tracks, [], pads, {}, inj, 4.0, 10.0, absolute=absolute)


def test_derived_ground_return_passes_a_wide_return():
    """With the plan's 50 mA side flow scaled to 4 A the thin side tracks fail; the derived return puts the current
    in the wide copper and the side stubs at the 10 % floor."""
    tracks, pads = _ground_board(2.0)
    assert _judge_gnd(tracks, pads, _PLAN, False)["physics_fail"]
    inj, _src, absolute, _n = wc.ground_injections("GND", 4.0, {}, _PLAN, _RAILS, _PINS)
    assert _judge_gnd(tracks, pads, inj, absolute)["physics_fail"] == []


def test_derived_ground_still_fails_a_thin_return():
    """20 mm of 0.127 mm carrying the 3.5 A input return (scaled up to 4 A) from U1 to J1 fails."""
    tracks, pads = _ground_board(0.127)
    inj, _src, absolute, _n = wc.ground_injections("GND", 4.0, {}, _PLAN, _RAILS, _PINS)
    r = _judge_gnd(tracks, pads, inj, absolute)
    assert "heat" in r["physics_fail"] and "current_density" in r["physics_fail"]


def test_ipc_rise_inverts_the_ampacity_law():
    """The printed IPC rise at current I is the rise whose ampacity is I: under IPC-2221 (I ~ dT^0.44) twice the
    ampacity for 10 C is 48.3 C, not the 40 C an I^2 law gives; IPC-2152's fit is I^2."""
    w, t = 0.5, 0.035
    for law in ("ipc2221", "ipc2152"):
        i = 2 * wc.ampacity(w, t, 10.0, True, law)
        assert wc.ampacity(w, t, wc.ipc_rise(i, w, t, 10.0, True, law), True, law) == pytest.approx(i, rel=1e-9)
    assert wc.ipc_rise(2 * wc.ampacity(w, t, 10.0), w, t, 10.0) == pytest.approx(10 * 2 ** (1 / 0.44))
    assert wc.ipc_rise(2 * wc.ampacity(w, t, 10.0, True, "ipc2152"), w, t, 10.0, True, "ipc2152") == pytest.approx(40.0)


@pytest.mark.parametrize("vertical", [False, True])
@pytest.mark.parametrize("split", [False, True])
def test_fill_drop_floor(vertical, split):
    """A continuous 0.4 mm zone is not a short circuit. Its inner 28 mm alone exceed 100 mV."""
    def xy(x):
        return (0, x) if vertical else (x, 0)
    pads = [_pad("A", *xy(0)), _pad("B", *xy(30))]
    points = [0, 2, 28, 30] if split else [0, 30]
    tracks = [_track(xy(x), xy(y), .25) for x, y in zip(points, points[1:])]
    fill = box(-.2, 0, .2, 30) if vertical else box(0, -.2, 30, .2)
    args = ("P", tracks, [], pads, {"F.Cu": [fill]}, {"A": 1, "B": -1})
    r = wc.physics_net(*args, 3, 10, v_allow=0.025)
    assert r["drop_floor_mv"] == pytest.approx(103.2)
    assert "drop" in r["physics_fail"]
    assert wc.fill_drop_floor_mv(*args, 3, {"F.Cu": 0.07}) == pytest.approx(51.6)
    assert wc.fill_drop_floor_mv(*args[:4], {"B.Cu": [fill]}, args[5], 3, {}) is None


@pytest.mark.parametrize("hz", [0, 50, 60, 400, 1e6, 10e6])
def test_sheet_sine_and_dc_closed_form(hz):
    """One-sided field, slab surface impedance in independent real-valued form."""
    thickness = 35e-6
    d = thickness * math.sqrt(math.pi * hz * 4e-7 * math.pi / wc.RHO_CU)
    multiplier = (
        (d * (math.sinh(2 * d) + math.sin(2 * d)) / (math.cosh(2 * d) - math.cos(2 * d))) if hz else 1
    )
    expected = 28 / 0.4 * wc.RHO_CU / thickness * multiplier
    pads = [_pad("A", 0, 0), _pad("B", 30, 0)]
    for split in (False, True):
        xs = [0, 3, 18, 30] if split else [0, 30]
        tracks = [_track((x, 0), (y, 0), 0.25) for x, y in zip(xs, xs[1:])]
        r = wc.physics_net(
            "P",
            tracks,
            [],
            pads,
            {"F.Cu": [box(0, -0.2, 30, 0.2)]},
            {"A": 1, "B": -1},
            3,
            10,
            frequency_hz=hz,
        )
        assert r["resistance_model"] == "sheet"
        assert r["resistance_ohm"] == pytest.approx(expected, rel=1e-8)
        assert r["loss_w"] == pytest.approx(9 * expected)
        assert r["drop_mv"] == pytest.approx(3000 * expected)


def test_sheet_parallel_paths_and_open():
    pads = [_pad("A", 0, 0), _pad("B", 12, 0)]
    paths = [box(0, -0.9, 12, -0.4), box(0, 0.2, 12, 0.7)]

    def solve(shapes):
        return wc.physics_net("P", [], [], pads, {"F.Cu": shapes}, {"A": 2, "B": -2}, 1, 10)

    assert solve(paths)["resistance_ohm"] == pytest.approx(10 * wc.RHO_CU / 35e-6)
    assert solve(paths[:1])["resistance_ohm"] == pytest.approx(20 * wc.RHO_CU / 35e-6)
    assert solve([box(0, -0.5, 5, 0.5), box(6, -0.5, 12, 0.5)])["physics_fail"] == ["open_circuit"]
    assert wc.physics_net("P", [], [], pads, {"F.Cu": paths}, {}, 1, 10)["physics_fail"] == ["unresolved"]


def test_series_via_barrel():
    from haslam.board.model import Via
    from haslam.materials import barrel_area_mm2

    layers = ["F.Cu", "B.Cu"]
    pads = [_pad("A", 0, 0), ("B", box(19, -1, 21, 1), ["B.Cu"])]
    via = Via("via", "P", 10, 0, 0.8, 0.3, layers)
    fills = {"F.Cu": [box(0, -0.3, 10, 0.3)], "B.Cu": [box(10, -0.3, 20, 0.3)]}

    def solve(h):
        return wc.physics_net("P", [], [via], pads, fills, {"A": 1, "B": -1}, 2, 10, board_h=h)

    assert solve(2)["resistance_ohm"] - solve(1)["resistance_ohm"] == pytest.approx(
        wc.RHO_CU * 1000 / barrel_area_mm2(0.3), rel=1e-6
    )


def test_sheet_cache_and_load_scaling():
    from haslam.physics.copper_sheet import _solve

    pads = [_pad("A", 0, 0), _pad("B", 12, 0)]

    def load(i, hz, t):
        return wc.physics_net(
            "P",
            [_track((0, 0), (12, 0), 0.5)],
            [],
            pads,
            {},
            {"A": 1, "B": -1},
            i,
            10,
            frequency_hz=hz,
            t_of={"F.Cu": t},
        )

    a = load(1, 0, 0.035)
    hits = _solve.cache_info().hits
    b = load(2, 400, 0.035)
    assert _solve.cache_info().hits > hits
    assert b["loss_w"] == pytest.approx(4 * a["loss_w"])
    assert load(1, 0, 0.07)["resistance_ohm"] == pytest.approx(0.5 * a["resistance_ohm"])
    with pytest.raises(ValueError):
        load(1, -1, 0.035)


def test_tangent_via_roundoff_keeps_barrel():
    from haslam.board.model import Via
    from haslam.physics.copper_sheet import evaluate

    # A nominally tangent pad missed the via by 4.4e-16 mm on a rotated buck.
    via = Via("v", "P", 0, 0, 0.6, 0.3, ["F.Cu", "B.Cu"])
    fills = {"F.Cu": [box(-2, -1, 1, 1)], "B.Cu": [box(-1, -1, 4, 1)]}

    def loss(edge):
        pads = [("A", box(-1, -.5, edge, .5), ["F.Cu"]), ("B", box(3, -.5, 4, .5), ["B.Cu"])]
        return evaluate("P", [], [via], pads, fills, {"A": 1, "B": -1}, {}, 1.6,
                        dict.fromkeys(fills, .001), electrical_only=True)["power"]

    assert loss(-.3 - 4.44e-16) == pytest.approx(loss(-.3), rel=1e-6)


def test_via_in_pad_and_multiple_loads():
    from haslam.board.model import Via

    pads = [_pad("A", 0, 0), ("B", box(11, -1, 13, 1), ["B.Cu"]), ("C", box(-13, -1, -11, 1), ["B.Cu"])]
    via = Via("v", "P", 0, 0, 0.6, 0.3, ["F.Cu", "B.Cu"])
    pours = {"F.Cu": [box(-2, -2, 2, 2)], "B.Cu": [box(-12, -0.5, 12, 0.5)]}
    r = wc.physics_net("P", [], [via], pads, pours, {"A": 1, "B": -0.5, "C": -0.5}, 2, 10)
    assert r["resistance_model"] == "sheet"
    assert r["loss_w"] == pytest.approx(2 * r["drop_mv"] / 1000, rel=1e-4)


def test_pad_entrance_and_neck_with_one_continuous_pour():
    from shapely.ops import unary_union

    pads = [_pad("A", 0, 0), _pad("B", 30, 0)]
    zone = unary_union([box(0, -2, 7, 2), box(7, -0.125, 23, 0.125), box(23, -2, 30, 2)])
    result = []
    for xs in ([0, 30], [0, 2, 28, 30]):
        ts = [_track((a, 0), (b, 0), 0.25) for a, b in zip(xs, xs[1:])]
        r = wc.physics_net("P", ts, [], pads, {"F.Cu": [zone]}, {"A": 1, "B": -1}, 3, 10, v_allow=0.025)
        assert "drop" in r["physics_fail"] and "current_density" in r["physics_fail"]
        assert r["drop_mv"] > 16 / 0.25 * wc.RHO_CU / 35e-6 * 3000
        result.append(r["drop_mv"])
    assert result[0] == pytest.approx(result[1], rel=1e-5)


@pytest.mark.parametrize("hz", [0, 400, 1e6])
def test_fin_path_preserves_full_sheet_electrical_solution(hz):
    from haslam.physics import copper_sheet as sheet

    pads = [_pad("A", 0, 0), _pad("B", 12, 0)]
    tracks = [_track((0, 0), (5, .15), 1.0), _track((5, .15), (12, 0), .5)]
    args = ("P", tracks, [], pads, {}, {"A": 1, "B": -1}, {}, 1.6, {"F.Cu": .0001}, hz)
    full = sheet.evaluate(*args)
    fast = sheet.evaluate(*args, electrical_only=True)
    assert fast == {k: full[k] for k in ("drop", "power", "load", "nodes")}
    assert "rise" in full and "j" in full


def test_unrouted_declared_rail_is_not_silently_omitted(tmp_path, monkeypatch):
    import json
    from types import SimpleNamespace as NS
    pads = [NS(kind="pad", owner=(ref, "1"), net="VBUS", geom=box(x, 0, x + 1, 1), layers=["F.Cu"])
            for ref, x in [("J1", 0), ("J2", 5)]]
    sp = NS(pads_by_fp={"all": pads}, cu=["F.Cu", "B.Cu"], tcu={}, thickness=1.6, z={})
    pc = NS(sp=sp, board=NS(tracks=[], vias=[]), op={}, o={}, fills={})
    monkeypatch.setattr(P, "PowerCopper", lambda *a, **kw: pc)
    nl = tmp_path / "netlist.json"
    nl.write_text(json.dumps({"nets": [{"name": "VBUS", "kind": "power", "i_max": 3}]}))
    verdict = wc.check(tmp_path / "fixture.kicad_pcb", nl, basis="net", estimate=False)
    assert verdict["fail"] == ["VBUS"]
    assert verdict["nets"]["VBUS"]["physics_fail"] == ["open_circuit"]


def test_bare_pad_connectivity_includes_layers_and_disconnected_groups():
    pads = [_pad("a", 0, 0), _pad("b", 1, 0), _pad("c", 6, 0), _pad("d", 7, 0)]
    def opened(ps):
        return "open_circuit" in wc.physics_net("P", [], [], ps, {}, {}, 1, 10)["physics_fail"]

    assert opened(pads)
    assert not opened(pads[:2])
    assert opened([pads[0], ("b", pads[1][1], ["B.Cu"])])


def test_width_check_ipc2221():
    # IPC-2221 chart point: 1 A, 10 C rise, 1 oz outer ~ 0.3 mm (12 mil); 3.5 A at 20 C ~ 1.1 mm
    assert 0.25 < wc.ipc2221_width_mm(1.0, 10, 35) < 0.35
    assert 1.0 < wc.ipc2221_width_mm(3.5, 20, 35) < 1.2
    assert wc.ipc2221_width_mm(3.5, 20, 35, outer=False) > 2 * wc.ipc2221_width_mm(3.5, 20, 35)
    assert wc.ipc2221_width_mm(0.0, 10, 35) == 0.0                   # a zero-current stub needs nothing


def test_width_check_judges_length_piecewise():
    """A long pad-to-pad run is not exempt just because both ends sit in pads; a track half under a pour gets
    credit for that half (obd-solar width gate)."""
    from shapely.geometry import LineString, Point
    seg = LineString([(0, 0), (20, 0)])
    reach = Point(0, 0).buffer(1.0).union(Point(20, 0).buffer(1.0))          # pads at both ends, 1 mm neck reach
    under, near, short = wc.split_narrow(seg, None, reach)
    assert under == 0 and abs(near - 2.0) < 0.01 and abs(short - 18.0) < 0.01
    under, near, short = wc.split_narrow(seg, box(5, -1, 15, 1), reach)     # middle 10 mm under a pour
    assert abs(under - 10.0) < 0.01 and abs(near - 2.0) < 0.01 and abs(short - 8.0) < 0.01
