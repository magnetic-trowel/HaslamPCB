# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/research/power/rejudge.py: the arithmetic that rebuilds feasible sets and Pareto fronts from re-judged trials."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "research", "power"))
import rejudge as RJ  # noqa: E402
import search as S  # noqa: E402

def test_rejudge_tables_and_stored_facts(tmp_path):
    row = lambda t, w, loop, u, res, **kw: dict(trial=t, fidelity="full", cost_W=w, board="b", drc_excess=0,  # noqa: E731
                                                terms={"loss.loop": loop, "loss.copper": w - loop}, limit_u=u,
                                                emission_u=0.0, resources=dict(objective_mm2=res), **kw)
    yard = dict(cost_W=0.010, limit_u={"overshoot": 2.0, "pickup": 300.0},
                cost_terms={"loss.loop": [0.004]}, board_terms={"loss.copper": [dict(typ=0.006)]})
    rows = [row(0, 0.008, 0.001, {"overshoot": 1.5, "pickup": 200.0}, 5.0),
            row(1, 0.006, 0.005, {"overshoot": 2.5, "pickup": 10.0}, 9.0),          # over the human's overshoot
            row(2, 0.009, 0.001, {"overshoot": 0.5, "pickup": 0.5}, 2.0)]
    t = RJ.cell_table(rows, yard, list(RJ.BINARY), 0.02)
    assert (t["judged"], t["feasible"], t["best_trial"]) == (3, 2, 0) and t["pareto"] == [0, 2]
    assert t["ratio"] == pytest.approx(0.8) and t["infeasible_by"]["overshoot"] == 1
    assert t["binding"] == {"overshoot": 3}                                  # u / max(1, human u): pickup is far inside
    # the same trials with every limit capped at 1 (no human term): only trial 2 stands
    t1 = RJ.cell_table(rows, yard, list(RJ.BINARY), 0.02, human_cap=False)
    assert t1["feasible"] == 1 and t1["best_trial"] == 2 and t1["binding"] == {"pickup": 2, "overshoot": 1}
    # K_DEV re-prices loss.loop on trials and yardstick alike
    t2 = RJ.cell_table(rows, yard, list(RJ.BINARY), 0.02, k_dev=2.0)
    assert t2["best_W"] == pytest.approx(0.009) and t2["human_W"] == pytest.approx(0.014)
    assert RJ.exchange_rate(t["pareto_rows"]) == pytest.approx((0.009 - 0.008) / (5.0 - 2.0))
    # the trials that can be on the front once pickup is re-read: dominated ones are left out
    rows.append(row(3, 0.02, 0.001, {"overshoot": 1.9, "pickup": 0.1}, 20.0))
    assert RJ.front_without_pickup(rows, yard["limit_u"], list(RJ.BINARY)) == {0, 1, 2}
    # the facts a stored search judged with: its Pareto files' facts and operating points, one dict per board
    (tmp_path / "bd.cell_buck_U1.pareto.json").write_text(json.dumps(dict(
        board="bd", cell="cell:buck:U1", facts={"parts": {"U1": {"R_on_ohm": 0.1}}},
        operating_point=dict(I=1.2, V=12.0, V_out=5.0, f=1e6, D=0.4))))
    f, src = RJ.stored_facts(tmp_path, "bd")
    assert src == "stored search" and f["parts"]["U1"]["R_on_ohm"] == 0.1
    assert {k: f["cells"]["cell:buck:U1"][k] for k in ("I_out_A", "V_in_V", "V_out_V", "f_sw_Hz")} == \
        dict(I_out_A=1.2, V_in_V=12.0, V_out_V=5.0, f_sw_Hz=1e6)
    assert RJ.stored_facts(tmp_path, "other")[0] is None


def test_reprice_retakes_the_front_under_another_k_dev():
    """Trial 0 has the lower watts at K_DEV 1 on a large loop loss; at 2.5 trial 1 overtakes it and, using less area
    too, dominates it. No limit is a gate: trial 2, over its old limit constraint but DRC-clean, is a candidate."""
    rec = lambda t, loop, cu, res, cons=(0.0, 0.0): dict(  # noqa: E731
        trial=t, fidelity="full", terms={"loss.loop": loop, "loss.copper": cu}, constraints=list(cons), emission_u=0.0,
        margin_u=0.5, resources=dict(objective_mm2=res, taken_mm2={"F.Cu": res}), limit_u={"overshoot": 0.5},
        knobs={"margin": 1.0}, board=f"t{t}.kicad_pcb")
    rows = [rec(0, 0.010, 0.000, 12.0), rec(1, 0.002, 0.010, 10.0), rec(2, 0.0, 0.001, 1.0, cons=(0.0, 0.3)),
            dict(trial=3, fidelity="quote")]
    par = dict(objectives=list(RJ.BINARY), pareto=[dict(trial=0, knobs={"a": 1}, dominates_library=None)],
               best_margin=None)
    at1 = RJ.reprice(par, [dict(r) for r in rows], 1.0)
    assert [m["trial"] for m in at1["pareto"]] == [2] and at1["pareto"][0]["watts"] == pytest.approx(0.001)
    rows = rows[:2] + rows[3:]
    at1 = RJ.reprice(par, [dict(r) for r in rows], 1.0)
    assert [m["trial"] for m in at1["pareto"]] == [0, 1] and at1["pareto"][0]["watts"] == pytest.approx(0.010)
    assert at1["pareto"][0]["limit_price"] == pytest.approx(0.5) and "phi(u_worst)" in at1["pareto"][0]["limit_price_basis"]
    at25 = RJ.reprice(par, [dict(r) for r in rows], 2.5)
    assert [m["trial"] for m in at25["pareto"]] == [1] and at25["pareto"][0]["watts"] == pytest.approx(0.015)
    assert at25["pareto"][0]["area_mm2"] == {"F.Cu": 10.0} and at25["k_dev"]["typ"] == 2.5
    assert at25["repriced"]["pareto_before"] == [0] and at1["pareto"][0]["knobs"] == {"a": 1}


def test_reprice_gives_a_context_free_file_its_own_objective_name():
    """A context-free Pareto file written when the area sat under objective_mm2 comes out with the area under its own
    name, objective_mm2 empty, and the objective called "area": no exchange rate in displaced-routing units."""
    rec = lambda t, loop, area: dict(  # noqa: E731
        trial=t, fidelity="full", terms={"loss.loop": loop}, constraints=[0.0, 0.0], emission_u=0.0, margin_u=0.5,
        resources=dict(objective_mm2=area, objective_kind="area taken, all copper layers", taken_mm2={"F.Cu": area}),
        limit_u={}, knobs={}, board="b")
    par = dict(context="free", objectives=list(RJ.BINARY), pareto=[])
    out = RJ.reprice(par, [rec(0, 0.010, 100.0), rec(1, 0.020, 50.0)], 2.0)
    assert out["objectives"] == ["watts", "emission", "area", "limits"] and out["resources_objective"]["name"] == "area"
    m = {x["trial"]: x for x in out["pareto"]}
    assert set(m) == {0, 1} and m[0]["objectives"]["area"] == 100.0 and "resources" not in m[0]["objectives"]
    assert m[0]["resources"]["objective_mm2"] is None and m[0]["resources"]["area_taken_mm2"] == 100.0


def test_the_own_pin_supply_observer_can_be_left_out_of_stored_records():
    rec = dict(limit_u={"supply": 5.7, "overshoot": 2.9, "cable_cm": 0.3}, emission_u=5.7, limits={"supply": [
        dict(u=5.7, label="supply:U2:Net-(D2-K) <- cell:cell:buck:U2"), dict(u=0.11, label="supply:U6:+Vin <- cell:cell:buck:U2")]})
    RJ.drop_supply(rec, {"supply:U2:Net-(D2-K)"})
    assert rec["limit_u"]["supply"] == 0.11 and rec["emission_u"] == 0.3 and len(rec["limits"]["supply"]) == 1
    only = dict(limit_u={"supply": 5.7}, limits={"supply": [dict(u=5.7, label="supply:U2:Net-(D2-K) <- x")]})
    RJ.drop_supply(only, {"supply:U2:Net-(D2-K)"})
    assert "supply" not in only["limit_u"]
