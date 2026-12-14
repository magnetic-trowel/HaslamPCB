# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rail physics in haslamres: rails_board.summarize (extraction, limit pass/fail, assumed limits), the rail evaluator's
id, its store and report columns (stdlib only: no haslam import)."""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import haslamres  # noqa: E402
import rails_board as R  # noqa: E402

N = 3   # corners in these synthetic evaluations: index 0 is the typical point


def _obs(oid, values, us, scope, ref, unit="V"):
    return dict(id=oid, unit=unit, values=values, u=us, scope=scope, reference=dict(value=ref, basis=f"{oid} limit"))


def _eval(drop_u=0.5, heat_u=0.2, loss_u=0.1, tj_u=0.5, open_rails=None, extra_obs=(), questions=None, not_computed=()):
    obs = [
        _obs("drop.rail", [0.05 * drop_u, 0.04, 0.06], [drop_u, 0.4, 1.2],
             dict(kind="dc_drop", load="U2", rail="+3V3", parts=["U2"], nets=["+3V3"]), 0.066),
        _obs("drop.rail", [0.01, 0.01, 0.02], [0.1, 0.1, 0.2],
             dict(kind="dc_drop", load="U3", rail="+5V", parts=["U3"], nets=["+5V"]), 0.1),
        _obs("heat.track", [10 * heat_u, 1.0, 3.0], [heat_u, 0.1, 0.3],
             dict(kind="dc_heat", nets=["+5V"], layer="F.Cu", width_mm=0.3), 10.0, unit="K"),
        _obs("loss.copper", [0.004, 0.002, 0.008], [loss_u, 0.05, 0.3],
             dict(kind="dc_loss", nets=["+3V3", "+5V", "GND"], by_net={"+3V3": 0.002, "+5V": 0.001, "GND": 0.001}),
             0.04, unit="W"),
        _obs("loss.copper_ac", [0.001, 0.001, 0.001], [0, 0, 0], dict(), None, unit="W"),
        _obs("loss.part", [0.2, 0.1, 0.3], [0, 0, 0], dict(part="U1"), None, unit="W"),
        _obs("temp.junction", [60.0, 50.0, 90.0], [tj_u, 0.3, 0.9], dict(kind="heat", part="U1", parts=["U1"]), 125.0,
             unit="C"),
        *extra_obs]
    return dict(observations=obs, questions=questions if questions is not None else [
        dict(subject="cell:buck:U1", name="I_A", kind="assumed_load", rail="+3V3", basis="0.6 x rating of U1"),
        dict(subject="heat", name="T_amb_C", basis="ambient unknown"),
        dict(subject="victim:feedback:U1.3", name="rx_budget_V", basis="class prior")],
        dc_open_rails=open_rails or {}, total=dict(complete=not not_computed, not_computed=list(not_computed)),
        notes=[], seconds=12.0, pitch=0.25)


REQ = {"drop_share": dict(value=0.02, source="prior"), "dT_max_K": dict(value=10.0, source="intent"),
       "copper_loss_share": dict(value=0.01, source="prior")}


def test_extraction_values():
    s = R.summarize(_eval(), dict(tiers=dict(cost=7.5)), REQ)
    # rail / return copper: the typical split by net scaled to the median corner (0.004 W)
    assert abs(s["rail_W"] - 0.003) < 1e-12 and abs(s["return_W"] - 0.001) < 1e-12
    assert s["rails"] == ["+3V3", "+5V"] and s["returns"] == ["GND"]
    assert s["copper_W"] == 0.004 and s["copper_ac_W"] == 0.001 and s["loss_W"]["loss.part"] == 0.2
    assert abs(s["drop_sum_V"] - (0.04 + 0.01)) < 1e-12 and s["drop_max_V"] == 0.04
    assert s["heat_track_K"] == 2.0 and s["tj_max_C"] == 60.0 and s["mW_eq"] == 7.5
    assert s["n_checks"] == 5 and s["limit_fail"] == 0 and s["dc_band"] == "ok"
    # some corner is over its limit (the +3V3 drop at u 1.2): counted apart, not as a failure
    assert s["limit_fail_worst"] == 1


def test_limit_failures_and_kinds():
    s = R.summarize(_eval(drop_u=1.3, heat_u=1.1, tj_u=1.05), None, REQ)
    assert s["fail_by_kind"] == {"drop": 1, "track_heat": 1, "junction": 1}
    assert s["rail_fail"] == 2 and s["junction_fail"] == 1 and s["limit_fail"] == 3
    drop = next(c for c in s["checks"] if c["kind"] == "drop" and c["ok"] is False)
    assert drop["subject"] == "+3V3->U2" and drop["limit"] == 0.066 and drop["u"] == 1.3


def test_assumed_marks_priors_and_intent_limits():
    s = R.summarize(_eval(drop_u=1.3, heat_u=1.1), None, REQ)
    drop = next(c for c in s["checks"] if c["subject"] == "+3V3->U2")
    # the drop's limit is a prior and its rail's current an assumed load: both listed
    assert drop["limit_source"] == "prior" and drop["n_assumed"] == 2
    assert drop["assumed"][0].startswith("limit:") and "I_A" in drop["assumed"][1]
    heat = next(c for c in s["checks"] if c["kind"] == "track_heat")
    # the rise limit is stated by the intent and nothing about +5V is asked: a failure on stated facts
    assert heat["limit_source"] == "intent" and heat["n_assumed"] == 0 and heat["ok"] is False
    assert s["limit_fail_assumed"] == 1
    tj = next(c for c in s["checks"] if c["kind"] == "junction")
    assert tj["limit_source"] == "class rating" and any("T_amb_C" in x for x in tj["assumed"])
    # with no questions and every limit stated, nothing is assumed
    req = {k: dict(v, source="intent") for k, v in REQ.items()}
    s2 = R.summarize(_eval(drop_u=1.3, questions=[]), None, req)
    assert all(c["n_assumed"] == 0 for c in s2["checks"] if c["kind"] != "junction")


def test_open_rail_and_dc_not_computed():
    s = R.summarize(_eval(open_rails={"+12V": dict(note="pad J1.1 open", loads=["U5@+12V"])}), None, REQ)
    assert s["fail_by_kind"] == {"open": 1} and s["rail_fail"] == 1 and s["dc_band"] == "partial"
    assert "+12V" in s["rails"] and s["open_rails"] == ["+12V"]
    s = R.summarize(dict(_eval(), observations=[]), None, REQ) | {}
    assert s["n_checks"] == 0 and s["drop_sum_V"] is None
    s = R.summarize(_eval(not_computed=["dc"]), None, REQ)
    assert s["dc_band"] == "not_computed" and s["limit_unknown"] == 1


def test_invalid_observation_is_unknown_not_pass():
    bad = _obs("drop.rail", [9.0, 9.0, 9.0], [5.0, 5.0, 5.0], dict(load="U9", rail="+1V8"), 0.036)
    bad["invalid_why"] = "type violation"
    s = R.summarize(_eval(extra_obs=[bad]), None, REQ)
    c = next(c for c in s["checks"] if c["subject"] == "+1V8->U9")
    assert c["ok"] is None and s["limit_unknown"] == 1 and s["limit_fail"] == 0


def test_rails_evaluator_id_follows_code(monkeypatch, tmp_path):
    monkeypatch.setattr(haslamres, "STORE", tmp_path)
    ids = {"haslam/src": "tree1", haslamres.RAILS_SCRIPT: "blob1", "tools/haslamres/physics_board.py": "pb"}
    monkeypatch.setattr(haslamres, "tree_ids", lambda c, ps: {p: ids.get(p, "x") for p in ps})
    monkeypatch.setattr(haslamres, "github_link", lambda repo, c: repo)
    a = haslamres.evaluators_for("h" * 40, "k" * 40, "10.0.7")
    assert set(a) == {"drc", "physics", "rails"} and len({a["drc"], a["physics"], a["rails"]}) == 3
    rec = json.loads((tmp_path / "evaluators" / f"{a['rails']}.json").read_text())
    assert rec["recipe"]["type"] == "haslam-rails" and rec["recipe"]["code"] == dict(haslam="tree1", script="blob1")
    ids[haslamres.RAILS_SCRIPT] = "blob2"           # a change to the extraction or the pass/fail: a new evaluator
    b = haslamres.evaluators_for("h" * 40, "k" * 40, "10.0.7")
    assert b["rails"] != a["rails"] and b["physics"] == a["physics"]
    ids["haslam/src"] = "tree2"                     # a change to the evaluator or its priors: new rails and physics
    c = haslamres.evaluators_for("h" * 40, "k" * 40, "10.0.7")
    assert c["rails"] not in (a["rails"], b["rails"])
    assert haslamres.evaluators_for("h" * 40, "k" * 40, "10.0.8")["rails"] != c["rails"]   # KiCad version too

    def no_script(c, ps):
        if haslamres.RAILS_SCRIPT in ps:
            raise subprocess.CalledProcessError(128, "git")
        return {p: ids.get(p, "x") for p in ps}
    monkeypatch.setattr(haslamres, "tree_ids", no_script)   # a harness from before rails_board.py: no rail evaluator
    assert "rails" not in haslamres.evaluators_for("h" * 40, "k" * 40, "10.0.7")


def test_store_rails_and_history(tmp_path, monkeypatch):
    run = tmp_path / "boards" / "b1" / "runs" / "r1"
    (run / "evals").mkdir(parents=True)
    raw = tmp_path / "r1.eval.json"
    raw.write_text("{}")
    s = dict(R.summarize(_eval(drop_u=1.3), None, REQ), wall_s=100.0, peak_rss_gb=3.0)
    assert haslamres.store_rails(run, "rid1", s, raw, requirements=REQ)
    assert not haslamres.store_rails(run, "rid1", s, raw)          # never overwrites
    assert (run / "evals" / "rid1.eval.json.gz").exists()
    ev = json.loads((run / "evals" / "rid1.json").read_text())
    assert ev["evaluator"] == "rid1" and ev["rails"]["rail_fail"] == 1 and ev["requirements"] == REQ
    # evals_of reads the summary, not the raw evaluation
    assert set(haslamres.evals_of(run)) == {"rid1"}
    run2 = run.with_name("r2")
    (run2 / "evals").mkdir(parents=True)
    haslamres.store_rails(run2, "rid1", dict(s, wall_s=300.0, peak_rss_gb=5.0), None)
    run3 = run.with_name("r3")
    (run3 / "evals").mkdir(parents=True)
    haslamres.store_rails(run3, "rid1", dict(s, wall_s=50.0, peak_rss_gb=40.0), None)
    monkeypatch.setattr(haslamres, "board_runs", lambda bid: [(d, {}) for d in (run, run2, run3)])
    assert haslamres.rails_history("b1") == (5.0, 300.0)       # median memory, longest time


def _row(method, board, rl, clean=True, completion=1.0):
    r = dict(method=method, board=board, attempt=0, status="ok", clean=clean, completion=completion)
    r.update(haslamres.rails_columns(rl))
    return r


def test_report_columns_and_tables():
    good = dict(R.summarize(_eval(), dict(tiers=dict(cost=1.0)), REQ))
    bad = dict(R.summarize(_eval(drop_u=1.3, heat_u=1.2), None, REQ))
    cols = haslamres.rails_columns(good)
    for c in ("rail_W", "return_W", "rail_drop_sum_V", "rail_drop_max_V", "rail_heat_K", "rail_fail",
              "rail_fail_assumed", "rail_limit_fail", "rail_mW_eq"):
        assert c in cols
    assert cols["rails_scored"] and cols["rail_fail"] == 0 and cols["rail_mW_eq"] == 1.0
    err = haslamres.rails_columns(dict(error="haslam.excite.evaluate exit 1"))
    assert not err["rails_scored"] and err["rail_W"] is None and err["rail_error"].startswith("haslam")
    assert haslamres.rails_columns({})["rails_scored"] is False
    rows = [_row("A", f"b{i}", good) for i in range(4)] + [_row("B", f"b{i}", bad, completion=1.0) for i in range(4)]
    rows[4]["completion"] = 1.0
    t = "\n".join(haslamres.rails_table(rows, ["A", "B"]))
    assert "| A | 4 | 0 | 0 | 0 (0) |" in t and "| B | 4 | 0 | 4 | 8 (4) |" in t
    g = haslamres.rails_guard_table(rows, "A", ["A", "B"], {})
    line = next(x for x in g if x.startswith("| B | rail limit failures |"))
    assert "| 4 | 0.0000 → 2.0000 |" in line and "| 4 / 0 |" in line
    assert not any("FLAG" in x for x in g)                       # no gain in cp1 or completion: no flag
    for r in rows[:4]:
        r["clean"] = False
    assert any("FLAG" in x for x in haslamres.rails_guard_table(rows, "A", ["A", "B"], {}))
    assert haslamres.rails_table([_row("A", "b0", {})], ["A"]) == []   # nothing measured: no section


def test_eval_env_is_the_boards_alone():
    env = R.eval_env({"PATH": "/bin", "HASLAM_CELL_MAX_CELLS": "1e6", "HASLAM_HOTLOOP_OWN_WINDOW": "1",
                      "HASLAM_CELL_WINDOW_GB": "12", "HASLAM_DEADLINE": "123", "HASLAM_HOME": "/h"})
    assert env == {"PATH": "/bin", "HASLAM_DEADLINE": "123", "HASLAM_HOME": "/h", "HASLAM_CELL_WINDOW_GB": "0"}
