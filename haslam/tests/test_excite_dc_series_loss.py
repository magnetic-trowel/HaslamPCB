# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A rail fed through a series part: the part carries the rail's current in the DC solve and its loss is counted once."""
import pytest

from haslam.board import kicad_file
from haslam.excite import dc as DC
from haslam.excite import evaluate as EV
from test_evaluator_ground_truth import HDR, _board, _fp, _pad, _seg

L_LIB, FB_LIB, R_LIB = "Inductor_SMD:L_4.0x4.0mm_H1.8mm", "Inductor_SMD:L_0805_2012Metric", "Resistor_SMD:R_1206_3216Metric"
PARTS = [("L1", "10uH", L_LIB, "L"), ("FB1", "600R@100MHz", FB_LIB, "FB"), ("R1", "0.1", R_LIB, "R")]


def _series(tmp_path, ref, value, lib):
    """5 V in at J1, one series part, out at J2."""
    nets, two = ["VIN", "GND", "OUT"], lambda n, x, net: _pad(n, x, 0, net, ("VIN", "GND", "OUT")[net - 1], pt="passive")
    jack = lambda j, x, net, k: _fp(j, "Conn_01x02", HDR, x, 10, [two("1", 0, net), _pad("2", 0, 4, 2, "GND", pt="passive")], k)
    fps = [jack("J1", 5, 1, 1), _fp(ref, value, lib, 15, 10, [two("1", -1.5, 1), two("2", 1.5, 3)], 2), jack("J2", 25, 3, 3)]
    segs = [_seg((5, 14), (25, 14), 2.0, 2), _seg((5, 10), (13.5, 10), 1.0, 1), _seg((16.5, 10), (25, 10), 1.0, 3)]
    p = _board(tmp_path, nets, fps, segs)
    intent = {"nets": {"VIN": {"V_V": 5.0, "source": "J1", "kind": "external"}, "OUT": {"V_V": 5.0, "source": ref, "from": "VIN"}},
              "parts": {"J2": {"I_A": 0.8}}}
    return p, kicad_file.load(p, rules=False), intent


@pytest.mark.parametrize("ref, value, lib, kind", PARTS)
def test_the_series_part_carries_the_rails_current_once(tmp_path, ref, value, lib, kind):
    """The solve's injections leave the part's pads out; the current the part then carries, put on its pads
    (element_terminals), is what the net-by-net injections say: Kirchhoff's current law at both pads."""
    _, b, intent = _series(tmp_path, ref, value, lib)
    bd, pl, cv = DC._nominal_plan(b, intent, None)
    assert [e.kind for e in bd.circuit.elems if e.name == ref] == [kind] and pl.feeds["OUT"]["conducts"]
    lost = []
    solve, by_net = DC.injections(pl, cv, lost, solve=True), DC.injections(pl, cv)
    assert not lost and not DC.imbalance(pl, solve)
    assert solve == pytest.approx({"J1.1": 0.8, "J1.2": -0.8, "J2.1": -0.8, "J2.2": 0.8})
    assert by_net == pytest.approx({**solve, f"{ref}.1": -0.8, f"{ref}.2": 0.8})
    with_part, _ = DC.element_terminals(pl.pads, bd.circuit.elems, solve)
    assert with_part == pytest.approx(by_net, abs=1e-9)


def test_a_series_part_whose_input_has_no_feed_still_carries_the_current(tmp_path):
    """Nothing says what feeds VIN: the current enters the board at L1's input pad and still flows through L1."""
    _, b, intent = _series(tmp_path, "L1", "10uH", L_LIB)
    del intent["nets"]["VIN"]
    bd, pl, cv = DC._nominal_plan(b, intent, None)
    pl.feeds.pop("VIN", None)
    pl.feeds["OUT"].update(flow_external=True, gnd=["J1.2"])
    solve, by_net = DC.injections(pl, cv, solve=True), DC.injections(pl, cv)
    assert solve == pytest.approx({"L1.1": 0.8, "J1.2": -0.8, "J2.1": -0.8, "J2.2": 0.8})
    assert DC.element_terminals(pl.pads, bd.circuit.elems, solve)[0] == pytest.approx(dict(by_net, **{"L1.1": 0.0}), abs=1e-9)


@pytest.mark.parametrize("ref, value, lib, kind", PARTS)
def test_the_loss_of_a_rails_series_part_is_its_resistance_times_the_current_squared(tmp_path, ref, value, lib, kind):
    """The part's pads took the current out and in, so the copper solve left the part without any and its loss was 0 W."""
    p, b, intent = _series(tmp_path, ref, value, lib)
    bd, _, _ = DC._nominal_plan(b, intent, None)
    R = next(e.z(1.0).real for e in bd.circuit.elems if e.name == ref)
    r = EV.evaluate(str(p), b=b, pitch=0.5, fills={}, n_corners=2, drc=False, cells=False, scope="losses", log=lambda m: None, intent=intent)
    got = r["part_power_W"][ref]
    assert got == pytest.approx(0.8 ** 2 * R, rel=0.01) if kind != "L" else 1.0 <= got / (0.8 ** 2 * R) < 1.3      # copper heats up
    drop = [o for o in r["observations"] if o["id"] == "drop.rail"]
    assert drop and max(drop[0]["values"]) < 0.05          # the rail's drop is read from the part's pad on it, as before


def test_an_assumed_rating_never_cuts_a_stated_load(tmp_path):
    """L1 has no record, so it is assumed to deliver 1 A: a load of 1.5 A the facts state ran at 1 A, without a word."""
    _, b, intent = _series(tmp_path, "L1", "10uH", L_LIB)
    intent["parts"]["J2"]["I_A"] = 1.5
    _, pl, cv = DC._nominal_plan(b, intent, None)
    assert pl.feeds["OUT"]["rating"] == 1.0 and pl.feeds["OUT"]["rating_assumed"]
    assert DC.load_currents(pl, cv) == [1.5] and DC.injections(pl, cv, solve=True)["J1.1"] == pytest.approx(1.5)
    assert any("1.5 A" in n and "L1 was assumed to deliver at most 1 A" in n for n in pl.notes)


def test_an_assumed_rating_still_bounds_the_loads_that_are_assumed(tmp_path):
    """A second, unstated load on the rail keeps the share the rating leaves it; a rating that is known bounds every load."""
    _, b, intent = _series(tmp_path, "L1", "10uH", L_LIB)
    _, pl, cv = DC._nominal_plan(b, intent, None)
    pl.loads.append(dict(pl.loads[0], ref="J3", key=("dc:J3", "I_A")))
    pl.params.append(DC.Param("dc:J3", "I_A", 1.2, 1.2, 1.2, "A", "prior", "test"))
    cv = {**cv, ("dc:J3", "I_A"): 1.2}
    assert DC.load_currents(pl, cv) == pytest.approx([0.8, 1.2 * 1.0 / 2.0])
    pl.feeds["OUT"]["rating_assumed"] = False
    assert DC.load_currents(pl, cv) == pytest.approx([0.8 / 2.0, 1.2 / 2.0])
    assert not any("assumed to deliver" in n for n in pl.notes)
