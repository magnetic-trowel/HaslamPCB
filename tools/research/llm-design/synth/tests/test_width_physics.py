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
