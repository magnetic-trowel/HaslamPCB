# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""width_check.py's physics verdict: drop at i_max, hottest rise of a 1-D fin network fitted to IPC, current density."""
import importlib.util
import math
from pathlib import Path

import pytest

pytest.importorskip("shapely")
pytest.importorskip("scipy")
P = pytest.importorskip("haslam.route.power_copper")
from haslam.board.model import Track  # noqa: E402
from shapely.geometry import box  # noqa: E402

_spec = importlib.util.spec_from_file_location("width_check", Path(__file__).parents[1] / "scripts/width_check.py")
wc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(wc)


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
