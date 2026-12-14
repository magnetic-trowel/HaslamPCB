# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace

import pytest
from haslam.stage import host_pulse as pulse

CELL = {"class": "buck", "vin": "in"}


def test_second_moment():
    # Simpson integration of squared triangular ramp over the on interval.
    assert pulse.rms(CELL, 1, 2, 1)**2 == pytest.approx(.5 * (1.5**2 + 4*2**2 + 2.5**2)/6)
    assert pulse.rms(CELL, 1, 4, 0) == 2


@pytest.mark.parametrize("args", [(1, 1, 0), (1, 2, -1), (0, 2, 0), (1, 2, 4),
                                  (1, 2, float("nan")), (True, 2, 1)])
def test_bad_point(args):
    with pytest.raises(ValueError):
        pulse.rms(CELL, *args)
    with pytest.raises(ValueError):
        pulse.rms({"class": "boost"}, 1, 2, 1)


def test_two_grids_and_preserved_load(monkeypatch):
    active = []
    def screen(board, fills, ports, flow, pitch):
        active.append((pitch, flow))
        assert sum(flow.values()) == 0
        return [dict(net="in", state="nominal", rise_K=11 if pitch == .125 else 9,
                     rise_delta_K=0., over_limit=pitch == .125, max_via_util=1.5 if pitch == .125 else .9)]
    monkeypatch.setattr(pulse.dc_screen, "screen", screen)
    drive = {"cell": "c", "rail": "vin", "from": "A", "to": "B", "current_A": .8,
             "connector_pulses": [dict(mean_A=1., ripple_pp_A=0.)]}
    board = SimpleNamespace(tracks=[SimpleNamespace(net="in", width=.5)])
    existing = {"c": dict(current_A=.8), "other": .9}
    row, = pulse.examine(board, {}, drive, CELL, 2., existing, [.3, 1.])
    assert row["veto"] and not row["verified"]
    assert [x for x, _ in active] == [.125, .0625]
    assert active[0][1]["A"] == pytest.approx(2**.5)
    assert row["next_feeds"] == {"c": dict(current_A=.8, drill_mm=1., min_width_mm=.525), "other": .9}
    assert existing["c"] == dict(current_A=.8)
    drive["connector_pulses"][0]["mean_A"] = .7
    with pytest.raises(ValueError):
        pulse.examine(board, {}, drive, CELL, 2., existing, [])
