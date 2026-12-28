# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A rail fed through a series part: the part carries the rail's current in the DC solve and its loss is counted once."""
import pytest

from haslam.board import kicad_file
from haslam.excite import dc as DC
from haslam.excite import evaluate as EV
from haslam.excite import heat as H
from haslam.excite import models as M
from haslam.excite import sources as S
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
    """The injections leave the part's pads out; the current the part then carries, put on its pads (element_terminals),
    balances each net: Kirchhoff's current law at both pads."""
    _, b, intent = _series(tmp_path, ref, value, lib)
    bd, pl, cv = DC._nominal_plan(b, intent, None)
    assert [e.kind for e in bd.circuit.elems if e.name == ref] == [kind] and pl.feeds["OUT"]["conducts"]
    lost = []
    solve = DC.injections(pl, cv, lost)
    assert not lost and not DC.imbalance(pl, solve)
    assert solve == pytest.approx({"J1.1": 0.8, "J1.2": -0.8, "J2.1": -0.8, "J2.2": 0.8})
    with_part, _ = DC.element_terminals(pl.pads, bd.circuit.elems, solve)
    assert with_part == pytest.approx({**solve, f"{ref}.1": -0.8, f"{ref}.2": 0.8}, abs=1e-9)


def test_a_series_part_whose_input_has_no_feed_still_carries_the_current(tmp_path):
    """Nothing says what feeds VIN: the current enters the board at L1's input pad and still flows through L1."""
    _, b, intent = _series(tmp_path, "L1", "10uH", L_LIB)
    del intent["nets"]["VIN"]
    bd, pl, cv = DC._nominal_plan(b, intent, None)
    pl.feeds.pop("VIN", None)
    pl.feeds["OUT"].update(flow_external=True, gnd=["J1.2"])
    solve = DC.injections(pl, cv)
    assert solve == pytest.approx({"L1.1": 0.8, "J1.2": -0.8, "J2.1": -0.8, "J2.2": 0.8})
    assert DC.element_terminals(pl.pads, bd.circuit.elems, solve)[0] == pytest.approx({"J1.2": -0.8, "J2.1": -0.8, "J2.2": 0.8, "L1.1": 0.0, "L1.2": 0.8}, abs=1e-9)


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
    assert DC.load_currents(pl, cv) == [1.5] and DC.injections(pl, cv)["J1.1"] == pytest.approx(1.5)
    assert any("1.5 A" in n and "L1 was assumed to deliver at most 1 A" in n and "nothing about it is on the board" in n for n in pl.notes)


def test_the_note_says_which_number_is_printed_and_which_factor_is_assumed(tmp_path):
    _, b, intent = _series(tmp_path, "L1", "10uH 0.5A", L_LIB)
    _, pl, _ = DC._nominal_plan(b, intent, None)
    assert any("at most 0.3 A" in n and "0.6 x the 0.5 A in its value '10uH 0.5A'" in n and "the factor 0.6 is assumed" in n for n in pl.notes)


@pytest.mark.parametrize("stated, assumed, want", [(0.8, 0.1, 0.1), (0.8, 1.2, 0.2), (1.5, 1.2, 1.2)])
def test_assumed_loads_get_what_the_stated_ones_leave_of_an_assumed_rating(tmp_path, stated, assumed, want):
    """L1 is assumed to deliver 1 A. Stated loads above that refute it, and then it cuts nothing: the consumer nobody
    stated a current for exists, the 1 A is a class value."""
    _, b, intent = _series(tmp_path, "L1", "10uH", L_LIB)
    intent["parts"]["J2"]["I_A"] = stated
    _, pl, cv = DC._nominal_plan(b, intent, None)
    pl.loads.append(dict(pl.loads[0], ref="J3", key=("dc:J3", "I_A")))
    pl.params.append(DC.Param("dc:J3", "I_A", assumed, assumed, assumed, "A", "prior", "test"))
    cv = {**cv, ("dc:J3", "I_A"): assumed}
    assert DC.load_currents(pl, cv) == pytest.approx([stated, want])
    pl.feeds["OUT"]["rating_assumed"] = False                   # a rating that is known bounds every load
    k = min(1.0, 1.0 / (stated + assumed))
    assert DC.load_currents(pl, cv) == pytest.approx([stated * k, assumed * k])


def _hiR(tmp_path, I=None):
    p, b, intent = _series(tmp_path, "R1", "1k", R_LIB)
    intent["parts"] = {"J2": {"I_A": I}} if I else {}
    return (p, b, intent, *DC._nominal_plan(b, intent, None)[1:])


def test_an_assumed_load_behind_a_resistance_draws_at_most_the_current_of_its_greatest_power(tmp_path):
    """1 kohm from 5 V: an assumed 30 mA export read 0.9 W in it, a 30 V drop. No load takes more power there than at 2.5 mA."""
    p, b, intent, pl, cv = _hiR(tmp_path)
    assert cv[pl.loads[0]["key"]] == pytest.approx(0.03) and DC.load_currents(pl, cv) == pytest.approx([0.0025])
    assert DC.left_volts(pl, cv) == pytest.approx({"OUT": 2.5})
    assert any("behind R1 (1000 ohm) from VIN's 5 V takes the most power at 0.0025 A" in n and "cut to 0.0025 A" in n for n in pl.notes)
    r = EV.evaluate(str(p), b=b, pitch=0.5, fills={}, n_corners=2, drc=False, cells=False, scope="losses", log=lambda m: None, intent=intent)
    assert r["part_power_W"]["R1"] == pytest.approx(0.0025 ** 2 * 1000, rel=0.01)


def test_a_rail_named_above_its_inputs_voltage_loses_only_the_parts_drop(tmp_path):
    """A +12V rail behind a choke from an input assumed at 5 V: one of the two voltages is wrong, and the load was booked at 5 V."""
    _, b, intent = _series(tmp_path, "R1", "0.1", R_LIB)
    _, pl, cv = DC._nominal_plan(b, intent, None)
    for own, left in ((12.0, 11.92), (5.0, 4.92), (4.9, 4.9)):          # 0.8 A through 0.1 ohm: 0.08 V
        pl.volts["OUT"] = own
        assert DC.left_volts(pl, cv) == pytest.approx({"OUT": left})


def test_a_stated_load_that_drops_more_than_the_input_stands_and_is_named(tmp_path):
    *_, pl, cv = _hiR(tmp_path, 0.03)
    assert DC.load_currents(pl, cv) == [0.03] and DC.left_volts(pl, cv) == {"OUT": 0.0}
    assert any("a drop of 30 V across R1 (1000 ohm) from VIN's 5 V" in n and "contradict" in n for n in pl.notes)
    *_, pl, cv = _hiR(tmp_path, 0.004)              # 4 V of the 5 V: possible
    assert DC.load_currents(pl, cv) == [0.004] and not any("contradict" in n for n in pl.notes)


@pytest.mark.parametrize("stated, left", [(0.001, 0.0015), (0.0024999, 1e-7), (0.0025001, 0.0), (0.006, 0.0)])
def test_assumed_loads_get_what_the_stated_ones_leave_of_that_current_without_a_jump(tmp_path, stated, left):
    *_, pl, cv = _hiR(tmp_path, stated)
    pl.loads.append(dict(pl.loads[0], ref="J3", key=("dc:J3", "I_A")))
    pl.params.append(DC.Param("dc:J3", "I_A", 0.03, 0.03, 0.03, "A", "prior", "test"))
    assert DC.load_currents(pl, {**cv, ("dc:J3", "I_A"): 0.03}) == pytest.approx([stated, left], abs=1e-12)


def test_a_loads_heat_is_booked_at_the_voltage_the_series_part_leaves_it(tmp_path):
    """The part's loss and its load's heat together are what the source delivers."""
    p, b, intent = _series(tmp_path, "R1", "1k", R_LIB)
    intent["parts"] = {"J2": {"I_A": 0.002}}
    bd, pl, cv = DC._nominal_plan(b, intent, None)
    pl.loads[0]["ref"] = "U9"                       # a consumer on the board, no connector
    w = H.part_heat(bd, pl, cv, {}, DC.injections(pl, cv))
    assert w == pytest.approx({"U9": 0.002 * 3.0}) and w["U9"] + 0.002 ** 2 * 1000 == pytest.approx(5.0 * 0.002)


def _two(tmp_path, parts, nets, segs, intent, jacks=(("J1", 5, "VIN"), ("J2", 35, "OUT")), edits=()):
    """Jacks and two-pin parts [(ref, value, lib, x, y, net a, net b)] with their tracks [(from, to, net)]."""
    names = ["GND"] + nets
    pad = lambda n, x, y, net: _pad(n, x, y, names.index(net) + 1, net, pt="passive")      # noqa: E731
    fps = [_fp(r, "Conn_01x02", HDR, x, 10, [pad("1", 0, 0, net), pad("2", 0, 4, "GND")], k + 1) for k, (r, x, net) in enumerate(jacks)]
    fps += [_fp(r, v, lib, x, y, [pad("1", -1.5, 0, a), pad("2", 1.5, 0, c)], len(jacks) + k + 1) for k, (r, v, lib, x, y, a, c) in enumerate(parts)]
    xs = [x for _, x, _ in jacks]
    p = _board(tmp_path, names, fps, [_seg((min(xs), 14), (max(xs), 14), 2.0, 1)] + [_seg(a, c, 1.0, names.index(n) + 1) for a, c, n in segs])
    r = EV.evaluate(str(p), b=kicad_file.load(p, rules=False), pitch=0.5, fills={}, n_corners=2, drc=False, cells=False, scope="losses",
                    log=lambda m: None, intent=intent, edits=list(edits))
    seen = [(o["scope"]["part"], o["values"][0]) for o in r["observations"] if o["id"] == "loss.part"]
    assert len(seen) == len(dict(seen))                         # each part's loss is observed once
    return r["part_power_W"], dict(seen), r


def _v(source, **kw):
    return dict(V_V=5.0, source=source, **kw)


def test_two_parts_in_series_each_lose_their_own(tmp_path):
    got, seen, _ = _two(tmp_path, [("R1", "0.1", R_LIB, 13, 10, "VIN", "MID"), ("FB1", "600R@100MHz", FB_LIB, 25, 10, "MID", "OUT")],
                        ["VIN", "MID", "OUT"], [((5, 10), (11.5, 10), "VIN"), ((14.5, 10), (23.5, 10), "MID"), ((26.5, 10), (35, 10), "OUT")],
                        {"nets": {"VIN": _v("J1", kind="external"), "MID": _v("R1", **{"from": "VIN"}), "OUT": _v("FB1", **{"from": "MID"})},
                         "parts": {"J2": {"I_A": 0.8}}})
    assert got["R1"] == pytest.approx(0.064, rel=0.01) and got["FB1"] == pytest.approx(0.64 * 0.05, rel=0.01)
    assert seen == pytest.approx({k: got[k] for k in ("R1", "FB1")}, rel=1e-3)


def test_two_parts_side_by_side_share_the_current_by_their_conductance(tmp_path):
    got, seen, _ = _two(tmp_path, [("R1", "0.1", R_LIB, 20, 10, "VIN", "OUT"), ("R2", "0.3", R_LIB, 20, 5, "VIN", "OUT")], ["VIN", "OUT"],
                        [((5, 10), (18.5, 10), "VIN"), ((18.5, 10), (18.5, 5), "VIN"), ((21.5, 10), (35, 10), "OUT"), ((21.5, 10), (21.5, 5), "OUT")],
                        {"nets": {"VIN": _v("J1", kind="external"), "OUT": _v("R1", **{"from": "VIN"})}, "parts": {"J2": {"I_A": 0.8}}})
    # 0.6 A and 0.2 A but for R2's longer copper
    assert got["R1"] == pytest.approx(0.036, rel=0.03) and got["R2"] == pytest.approx(0.012, rel=0.05) and set(seen) == {"R1", "R2"}


def test_a_part_between_two_sources_carries_only_what_their_copper_leaves(tmp_path):
    """Each rail has its own source, so the plan sends nothing through R1; the solve finds only the millivolts between them."""
    got, seen, _ = _two(tmp_path, [("R1", "0.1", R_LIB, 15, 10, "VIN", "OUT")], ["VIN", "OUT"], [((5, 10), (13.5, 10), "VIN"), ((16.5, 10), (30, 10), "OUT")],
                        {"nets": {"VIN": _v("J1", kind="external"), "OUT": _v("J4", kind="external")}, "parts": {"J2": {"I_A": 0.8}}},
                        (("J1", 5, "VIN"), ("J2", 25, "OUT"), ("J4", 30, "OUT")))
    assert got.get("R1", 0.0) < 1e-4 and seen.get("R1", 0.0) == pytest.approx(got.get("R1", 0.0), abs=1e-6)


def test_a_rated_fuses_resistance_and_its_range_follow_from_its_rating(tmp_path):
    _, b, intent = _series(tmp_path, "F1", "2A", "Fuse:Fuse_1206_3216Metric")
    bd, _, _ = DC._nominal_plan(b, intent, None)
    e = next(e for e in bd.circuit.elems if e.name == "F1")
    assert e.par["R"] == pytest.approx((0.05, 0.03, 0.075)) and e.z(0.0).real == pytest.approx(0.05) and "2 A rating" in e.par["R_basis"]


@pytest.mark.parametrize("out", [5.0, 4.8])
def test_a_fuses_loss_is_its_resistance_once_and_its_class_value_is_in_the_ledger(tmp_path, out):
    """Also with 4.8 V stated behind it: no regulator's 0.2 V x 0.8 A on top."""
    got, seen, r = _two(tmp_path, [("F1", "Fuse", "Fuse:Fuse_1206_3216Metric", 20, 10, "VIN", "OUT")], ["VIN", "OUT"],
                        [((5, 10), (18.5, 10), "VIN"), ((21.5, 10), (35, 10), "OUT")],
                        {"nets": {"VIN": _v("J1", kind="external"), "OUT": dict(_v("F1", **{"from": "VIN"}), V_V=out)}, "parts": {"J2": {"I_A": 0.8}}})
    assert got["F1"] == pytest.approx(0.064, rel=0.01) and seen["F1"] == pytest.approx(0.064, rel=0.01)
    row = [p for p in r["ledger"] if p["subject"] == "heat:F1" and p["name"] == "R_on_ohm"]
    assert len(row) == 1 and (row[0]["typ"], row[0]["lo"], row[0]["hi"], row[0]["source"]) == (0.1, 0.01, 1.0, "prior")
    assert "state parts.F1.R_on_ohm" in row[0]["basis"]
    ws = next(o["values"] for o in r["observations"] if o["id"] == "loss.part" and o["scope"]["part"] == "F1")
    assert min(ws) < 0.3 * ws[0] and max(ws) > 3 * ws[0]                   # the corners span the assumed resistance


def test_a_stated_fuse_resistance_sets_its_loss(tmp_path):
    got, _, r = _two(tmp_path, [("F1", "Fuse", "Fuse:Fuse_1206_3216Metric", 20, 10, "VIN", "OUT")], ["VIN", "OUT"],
                     [((5, 10), (18.5, 10), "VIN"), ((21.5, 10), (35, 10), "OUT")],
                     {"nets": {"VIN": _v("J1", kind="external"), "OUT": _v("F1", **{"from": "VIN"})},
                      "parts": {"J2": {"I_A": 0.8}, "F1": {"R_on_ohm": 0.03}}})
    assert got["F1"] == pytest.approx(0.64 * 0.03, rel=0.01)
    assert [p["source"] for p in r["ledger"] if p["subject"] == "heat:F1" and p["name"] == "R_on_ohm"] == ["intent"]


STRAIGHT = [((5, 10), (18.5, 10), "VIN"), ((21.5, 10), (35, 10), "OUT")]
FUSE_LIB = "Fuse:Fuse_1206_3216Metric"


def test_a_stated_resistance_is_the_circuits(tmp_path):
    """0.1 ohm printed on R1, 1 ohm stated: the loss, the plan's limit and what the load gets all follow the stated one."""
    intent = {"nets": {"VIN": _v("J1", kind="external"), "OUT": _v("R1", **{"from": "VIN"})}, "parts": {"J2": {"I_A": 0.8}, "R1": {"R_on_ohm": 1.0}}}
    got, seen, _ = _two(tmp_path, [("R1", "0.1", R_LIB, 20, 10, "VIN", "OUT")], ["VIN", "OUT"], STRAIGHT, intent)
    assert got["R1"] == pytest.approx(0.64, rel=0.01) and seen["R1"] == pytest.approx(0.64, rel=0.01)
    bd, pl, cv = DC._nominal_plan(kicad_file.load(next(tmp_path.glob("*.kicad_pcb")), rules=False), intent, None)
    assert next(e.z(1.0).real for e in bd.circuit.elems if e.name == "R1") == 1.0 and DC.left_volts(pl, cv) == pytest.approx({"OUT": 4.2})


def test_a_stated_fuse_shares_the_current_with_the_one_beside_it(tmp_path):
    got, _, _ = _two(tmp_path, [("F1", "Fuse", FUSE_LIB, 20, 10, "VIN", "OUT"), ("F2", "Fuse", FUSE_LIB, 20, 5, "VIN", "OUT")], ["VIN", "OUT"],
                     STRAIGHT + [((18.5, 10), (18.5, 5), "VIN"), ((21.5, 10), (21.5, 5), "OUT")],
                     {"nets": {"VIN": _v("J1", kind="external"), "OUT": _v("F1", **{"from": "VIN"})},
                      "parts": {"J2": {"I_A": 0.8}, "F1": {"R_on_ohm": 0.2}}})
    # 0.267 A in F1, 0.533 A in F2 but for some 5 mOhm of copper on the way to F2
    assert got["F1"] == pytest.approx(0.8 ** 2 / 9 * 0.2, rel=0.08) and got["F2"] == pytest.approx(0.8 ** 2 * 4 / 9 * 0.1, rel=0.08)


@pytest.mark.parametrize("key", ["R_on_ohm", "DCR_ohm"])
def test_a_stated_winding_resistance_is_the_inductors(tmp_path, key):
    _, b, intent = _series(tmp_path, "L1", "10uH", L_LIB)
    intent["parts"]["L1"] = {key: 0.03}
    bd, _, _ = DC._nominal_plan(b, intent, None)
    assert H.winding_R(bd, "L1") == pytest.approx(0.03) and bd.inductors["L1"]["source"] == "intent"


@pytest.mark.parametrize("ohm", [0.01, 0.1, 1.0])
def test_part_and_load_take_what_the_source_delivers_at_every_corner_of_an_assumed_resistance(tmp_path, ohm):
    _, b, intent = _series(tmp_path, "F1", "Fuse", FUSE_LIB)
    bd, pl, cv = DC._nominal_plan(b, intent, None)
    pl.loads[0]["ref"] = "U9"                       # a consumer on the board, no connector
    val = {("heat:F1", "R_on_ohm"): ohm}
    cv = {**cv, **val}
    w = H.part_heat(bd, pl, cv, val, DC.injections(pl, cv))["U9"]
    loss = 0.8 ** 2 * 0.1 * H.lumped_ratios(pl, val)["F1"]                      # the circuit is solved with 0.1 ohm
    assert loss == pytest.approx(0.8 ** 2 * ohm) and w + loss == pytest.approx(5.0 * 0.8)
    assert DC._passes(pl, "OUT", cv) == pytest.approx(5.0 / 2 / ohm)


@pytest.mark.parametrize("chain, volts", [
    ("DR", {}), ("RD", {}), ("RDR", {}), ("RU", {"OUT": 3.3}), ("DU", {"OUT": 3.3}), ("DRU", {"OUT": 3.3}), ("RUR", {"N2": 3.3, "OUT": 3.3}),
    ("RU", {"OUT": 11.9}), ("DR", {"N1": 11.6, "OUT": 11.6})])
def test_every_drop_between_source_and_load_is_counted_once(tmp_path, chain, volts):
    """12 V, a load of 0.2 A behind 1 ohm resistors, diodes and linear regulators in any order: what the source delivers is the
    parts' losses and the load's power. The load behind a diode and a resistor was booked at 12 V beside the diode's 0.08 W, a
    regulator's loss at the voltage in front of the resistor. (A 11.9 V regulator behind 0.2 V of drop holds 11.8 V.)"""
    nets = ["VIN", "GND"] + [f"N{k + 1}" for k in range(len(chain) - 1)] + ["OUT"]
    rails = ["VIN"] + nets[2:]
    pad = lambda n, x, net, y=0, fn=None, pt="passive": _pad(n, x, y, nets.index(net) + 1, net, *([fn] if fn else []), pt=pt)      # noqa: E731
    fps = [_fp("J1", "Conn_01x02", HDR, 5, 10, [pad("1", 0, "VIN"), pad("2", 0, "GND", 4)], 1)]
    facts, segs = {"VIN": dict(V_V=12.0, source="J1", kind="external")}, [_seg((5, 14), (15 * len(chain) + 5, 14), 2.0, 2)]
    for k, c in enumerate(chain):
        ref, x, a, b_ = f"{c}{k + 1}", 15 * k + 12, rails[k], rails[k + 1]
        if c == "U":
            fps.append(_fp(ref, "LDO", "Package_TO_SOT_SMD:SOT-23", x, 10, [pad("1", -1.5, a, fn="VIN", pt="power_in"), pad("2", 1.5, b_, fn="VOUT", pt="power_out"),
                                                                              pad("3", 0, "GND", 4, "GND", "power_in")], k + 2))
        elif c == "D":
            fps.append(_fp(ref, "SS14", "Diode_SMD:D_SMA", x, 10, [pad("2", -1.5, a, fn="A"), pad("1", 1.5, b_, fn="K")], k + 2))
        else:
            fps.append(_fp(ref, "1", R_LIB, x, 10, [pad("1", -1.5, a), pad("2", 1.5, b_)], k + 2))
        facts[b_] = {"V_V": volts.get(b_, 12.0), "source": ref, "from": a, "kind": "linear"}
    fps.append(_fp("J2", "Conn_01x02", HDR, 15 * len(chain) + 5, 10, [pad("1", 0, "OUT"), pad("2", 0, "GND", 4)], len(chain) + 2))
    b = kicad_file.load(_board(tmp_path, nets, fps, segs), rules=False)
    bd, pl, cv = DC._nominal_plan(b, {"nets": facts, "parts": {"J2": {"I_A": 0.2}}}, None)
    pl.loads[0]["ref"] = "U9"                       # a consumer on the board, no connector
    inj = DC.injections(pl, cv)
    assert [ld["ref"] for ld in pl.loads] == ["U9"] and inj["J1.1"] == pytest.approx(0.2)
    w = H.part_heat(bd, pl, cv, {}, inj)
    assert {r for r in w if r[0] == "D"} == {f"D{k + 1}" for k, c in enumerate(chain) if c == "D"}
    assert sum(w.values()) + chain.count("R") * 0.2 ** 2 * 1.0 == pytest.approx(12.0 * 0.2)
    if volts == {"OUT": 3.3}:
        assert w["U9"] == pytest.approx(3.3 * 0.2)              # the regulator holds its output


@pytest.mark.parametrize("ref, value, lib, stated, edit, ohm, lo_hi", [
    ("F1", "Fuse", FUSE_LIB, None, "value:F1:0.5", 0.5, (0.5, 0.5)), ("F1", "Fuse", FUSE_LIB, None, "series:F1:0.4", 0.5, (0.41, 1.4)),
    ("FB1", "600R@100MHz", FB_LIB, None, "value:FB1:0.5", 0.5, (0.5, 0.5)), ("FB1", "600R@100MHz", FB_LIB, None, "series:FB1:0.4", 0.45, (0.45, 0.45)),
    ("R1", "0.1", R_LIB, {"R_on_ohm": 0.2}, "value:R1:0.5", 0.5, (0.5, 0.5)), ("R1", "0.1", R_LIB, {"R_on_ohm": 0.2}, "series:R1:0.3", 0.5, (0.5, 0.5)),
    ("R1", "0.1", R_LIB, None, "value:R1:0.5", 0.5, None), ("R1", "0.1", R_LIB, None, "series:R1:0.4", 0.5, None),
    ("L1", "10uH", L_LIB, {"DCR_ohm": 0.2}, "value:L1:0.5", 0.5, (0.5, 0.5)), ("L1", "10uH", L_LIB, {"DCR_ohm": 0.2}, "series:L1:0.3", 0.5, (0.5, 0.5))])
def test_an_edited_part_loses_by_its_new_resistance(tmp_path, ref, value, lib, stated, edit, ohm, lo_hi):
    """value: takes the place of the part's resistance and its range, series: adds to both."""
    intent = {"nets": {"VIN": _v("J1", kind="external"), "OUT": _v(ref, **{"from": "VIN"})}, "parts": {"J2": {"I_A": 0.8}, **({ref: stated} if stated else {})}}
    got, _, r = _two(tmp_path, [(ref, value, lib, 20, 10, "VIN", "OUT")], ["VIN", "OUT"], STRAIGHT, intent, edits=[edit])
    # (a winding's resistance rises with its temperature)
    assert got[ref] == pytest.approx(0.64 * ohm, rel=0.01) if ref != "L1" else 1.0 <= got[ref] / (0.64 * ohm) < 2.0
    row = [(p["lo"], p["hi"]) for p in r["ledger"] if p["subject"] == f"heat:{ref}" and p["name"] == "R_on_ohm"]
    assert row == ([pytest.approx(lo_hi)] if lo_hi else [])


@pytest.mark.parametrize("edit, ohm", [("value:F1:0.5", 0.5), ("series:F1:0.4", 0.5)])
def test_the_loads_voltage_and_limit_follow_an_edit(tmp_path, edit, ohm):
    _, b, intent = _series(tmp_path, "F1", "Fuse", FUSE_LIB)
    bd, _, _ = DC._nominal_plan(b, intent, None)
    before = next(e for e in bd.circuit.elems if e.name == "F1")
    par = before.par
    EV.apply_edit(bd, b, edit)
    assert par["R"] == (0.1, 0.01, 1.0) and before.par is not par            # a what-if's copy leaves the original alone
    from haslam.circuit import brief as B
    brief = B.build(b, facts=intent)
    srcs = S.add_all(bd, brief, intent=intent)
    pl = DC.plan(b, brief, bd, EV.ledger_for(bd, brief, srcs, intent)[0], srcs, intent)
    val = {(p.subject, p.name): p.typ for p in H.params(bd, pl, {}, intent)}
    cv = {**{(p.subject, p.name): p.typ for p in pl.params}, **{k: v for k, v in val.items() if k[1] == "R_on_ohm"}}
    assert DC.left_volts(pl, cv) == pytest.approx({"OUT": 5.0 - 0.8 * ohm}) and DC._passes(pl, "OUT", cv) == pytest.approx(5.0 / 2 / ohm)


def test_a_stated_zero_is_the_circuits_least_resistance_and_said(tmp_path):
    _, b, intent = _series(tmp_path, "F1", "Fuse", FUSE_LIB)
    intent["parts"]["F1"] = {"R_on_ohm": 0}
    bd, _, _ = DC._nominal_plan(b, intent, None)
    assert next(e.z(1.0).real for e in bd.circuit.elems if e.name == "F1") == M.R_MIN
    assert any("F1: 0 ohm stated" in a for a in bd.assumptions)
