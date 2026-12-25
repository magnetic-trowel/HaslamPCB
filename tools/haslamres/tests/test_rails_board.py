# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Rail physics in haslamres: rails_board.summarize (extraction, limit pass/fail, assumed limits), the rail evaluator's
id, its job, and the report's columns and pairs (stdlib only: no haslam import)."""
import json
import sys
from pathlib import Path

import pytest

sys.path[:0] = [str(Path(__file__).resolve().parent.parent), str(Path(__file__).resolve().parent)]
import haslamres  # noqa: E402
import rails_board as R  # noqa: E402
import rails_report as RR  # noqa: E402
from test_haslamres import _remeasure_env  # noqa: E402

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
    ids = {"haslam/src": "tree1", haslamres.RAILS_SCRIPT: "blob1"}
    monkeypatch.setattr(haslamres, "tree_ids", lambda c, ps: {p: ids[p] for p in ps})
    monkeypatch.setattr(haslamres, "github_link", lambda repo, c: repo)
    ev = lambda kicad="10.0.7": haslamres.rails_evaluator("h" * 40, "k" * 40, kicad)
    a = ev()
    rec = json.loads((tmp_path / "evaluators" / f"{a}.json").read_text())
    assert rec["recipe"]["type"] == "haslam-rails" and rec["recipe"]["code"] == dict(haslam="tree1", script="blob1")
    ids[haslamres.RAILS_SCRIPT] = "blob2"           # the extraction or the pass and fail
    b = ev()
    ids["haslam/src"] = "tree2"                     # the evaluator or its priors
    assert len({a, b, ev(), ev("10.0.8")}) == 4


def test_the_job_stores_each_board_and_shares_the_human_one(tmp_path, monkeypatch):
    todo = _remeasure_env(tmp_path, monkeypatch, [("human.a0", "h", "9"), ("human.a0.t1", "h", "4"), ("m.a0", "m", "d")])
    monkeypatch.setattr(haslamres, "rails_evaluator", lambda h, k, kc: "rid")
    monkeypatch.setattr(haslamres, "_rephysics_todo", lambda bid, mids, pid: todo if pid == "rid" else [])
    monkeypatch.setattr(haslamres, "board_runs", lambda bid: todo)
    seen = []

    def fake_run(cmd, log, env, timeout, limit_as=True):
        cmd = [str(x) for x in cmd]
        out = Path(cmd[cmd.index("--out") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        if cmd[1].endswith("rebuild_boards.py"):
            names = [x.split("=")[0] for i, x in enumerate(cmd) if cmd[i - 1] == "--run"]
            names += [x for i, x in enumerate(cmd) if cmd[i - 1] == "--reference-run"]
            out.write_text(json.dumps(dict(input="/t/input/board.kicad_pcb", board_sha256="sha", runs={n: dict(board=f"/{n}") for n in names})))
        else:
            assert cmd[1].endswith("rails_board.py") and not limit_as
            seen.append(cmd[cmd.index("--board") + 1])
            raw = Path(cmd[cmd.index("--raw") + 1])
            raw.mkdir(parents=True)
            (raw / "b.eval.json").write_text("{}")
            out.write_text(json.dumps(dict(boards=dict(b=dict(rail_W=1.0, peak_rss_gb=3.0)), requirements=REQ)))
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", fake_run)
    a = type("A", (), dict(board="b1", harness="c" * 40, haslam="k" * 40, methods="h,m", rails=True))()
    assert haslamres.cmd_rephysics_job(a) == 0
    assert sorted(seen) == sorted([f"b=/{haslamres.HUMAN_REF}", "b=/m.a0"])          # the human layout once
    for d, r in todo:
        ev = json.loads((d / "evals" / "rid.json").read_text())
        assert ev["rails"]["rail_W"] == 1.0 and ev["run"] == r["run"] and (d / "evals" / "rid.eval.json.gz").exists()
    assert haslamres.rails_memory("b1") == 3.0


def _sum(**kw):
    return dict(dict(rails=["+3V3", "+5V"], by_net_W={"+3V3": 0.002, "+5V": 0.001, "GND": 0.001}, open_rails=[], dc_band="ok",
                     return_W=0.001, heat_track_K=2.0, checks=[], evaluator="e", tj_max_C=60.0, rail_fail=0,
                     drops=[dict(rail="+3V3", load="U2", V=0.04), dict(rail="+5V", load="U3", V=0.01)]), **kw)


def test_missing_copper_does_not_win():
    """B leaves +3V3 open: it loses and drops nothing there. Only +5V is compared, and it is worse; no board-wide sum."""
    a = _sum()
    b = _sum(open_rails=["+3V3"], dc_band="partial", by_net_W={"+3V3": 0.0, "+5V": 0.0015, "GND": 0.0004}, return_W=0.0004,
             heat_track_K=0.5, rail_fail=1, open_loads=1, drops=[dict(rail="+5V", load="U3", V=0.012)])
    got, why = RR.pair(a, b)
    assert why is None and got["open"] == (0, 1) and got["fail"] == (0, 0)
    assert got["rail_mW"] == pytest.approx((1.0, 1.5)) and got["drop_sum_mV"] == pytest.approx((10.0, 12.0))
    assert not {"return_mW", "heat_K", "tj_C"} & set(got)
    assert set(RR.pair(a, a)[0]) == {k for k, _ in RR.METRICS}


def _five_loads(is_open):
    """+3V3 feeds five loads, each 1.5 times over its drop limit, or is open and feeds none; +5V is fine."""
    obs = [] if is_open else [_obs("drop.rail", [0.2], [1.5], dict(rail="+3V3", load=f"U{i}"), 0.1) for i in range(5)]
    obs += [_obs("drop.rail", [0.01], [0.1], dict(rail="+5V", load="U9"), 0.1),
            _obs("loss.copper", [0.01], [0.2], dict(nets=["+3V3", "+5V"], by_net={"+5V": 0.01, "+3V3": 0.0 if is_open else 0.01}), 1.0)]
    return R.summarize(dict(observations=obs, questions=[], notes=[], total={},
                            dc_open_rails={"+3V3": dict(loads=[f"U{i}@+3V3" for i in range(5)])} if is_open else {}), None, REQ)


def test_an_open_rail_does_not_have_fewer_failures():
    closed, opened = _five_loads(False), _five_loads(True)
    assert opened["open_loads"] == 5 and opened["rail_fail"] >= closed["rail_fail"] == 5     # each load it cuts has failed
    got, _ = RR.pair(closed, opened)
    assert got["fail"] == (0, 0)                                # over what both close: +5V
    assert got["open"] == (0, 1) and got["open_loads"] == (0, 5)
    t = "\n".join(RR.report([dict(board="b")], ["A", "B"], {("A", "b", 0): closed, ("B", "b", 0): opened}, "A"))
    assert "| 0 / 1 |" not in t                                 # better on nothing


def test_two_evaluators_are_not_compared():
    a, b = dict(_sum(), evaluator="old"), dict(_sum(rail_fail=3), evaluator="new")
    t = "\n".join(RR.report([dict(board="b0"), dict(board="b1")], ["A", "B"],
                            {("A", "b0", 0): a, ("B", "b0", 0): b, ("A", "b1", 0): b, ("B", "b1", 0): b}, "A"))
    assert "| B | open rails | 1 |" in t and "left out: measured by two evaluators | 1 |" in t and "b0" in t


def test_a_failed_evaluation_is_not_stored_and_is_measured_again(tmp_path, monkeypatch):
    """Runs of two harnesses: the second evaluation dies. It must not read the first one's result, nor count as done."""
    todo = _remeasure_env(tmp_path, monkeypatch, [("m.a0", "m", "d"), ("m.a1", "m", "e")])
    monkeypatch.setattr(haslamres, "rails_evaluator", lambda h, k, kc: "rid")
    monkeypatch.setattr(haslamres, "_rephysics_todo", lambda bid, mids, pid: todo)
    n = []

    def fake_run(cmd, log, env, timeout, limit_as=True):
        cmd = [str(x) for x in cmd]
        out = Path(cmd[cmd.index("--out") + 1])
        out.parent.mkdir(parents=True, exist_ok=True)
        if cmd[1].endswith("rebuild_boards.py"):
            names = [x.split("=")[0] for i, x in enumerate(cmd) if cmd[i - 1] == "--run"]
            out.write_text(json.dumps(dict(input="/t/input/board.kicad_pcb", board_sha256="sha", runs={x: dict(board=f"/{x}") for x in names})))
            return 0, False
        n.append(1)
        if len(n) > 1:
            return 137, False
        out.write_text(json.dumps(dict(boards=dict(b=dict(rail_W=1.0)))))
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", fake_run)
    a = type("A", (), dict(board="b1", harness="c" * 40, haslam="k" * 40, methods="m", rails=True))()
    assert haslamres.cmd_rephysics_job(a) == 1                       # something is left: the queue retries it
    assert [(d / "evals" / "rid.json").exists() for d, _ in todo] == [True, False]


def test_a_dc_solve_not_computed_is_no_value():
    got, why = RR.pair(_sum(), _sum(dc_band="not_computed", by_net_W={}, drops=[]))
    assert got == {} and why


def test_report_columns_and_tables():
    good = dict(R.summarize(_eval(), dict(tiers=dict(cost=1.0)), REQ))
    bad = dict(R.summarize(_eval(drop_u=1.3, heat_u=1.2), None, REQ))
    cols = RR.columns(good)
    assert cols["rails_scored"] and cols["rail_fail"] == 0 and cols["rail_mW_eq"] == 1.0 and cols["rail_open"] == 0
    err = RR.columns(dict(error="haslam.excite.evaluate exit 1"))
    assert not err["rails_scored"] and err["rail_W"] is None and err["rail_error"].startswith("haslam")
    assert set(RR.columns({})) == set(cols) == set(err)
    s = {("A", f"b{i}", 0): good for i in range(4)} | {("B", f"b{i}", 0): bad for i in range(4)}
    rows = [dict(board=f"b{i}") for i in range(4)]
    t = "\n".join(RR.report(rows, ["A", "B"], s, "A"))
    assert "| A | 4 | 0 | 0 | 0 | 0 (0) |" in t and "| B | 4 | 0 | 0 | 4 | 8 (4) |" in t
    assert "| B | failed limits, closed in both | 4 | 0.000 → 2.000 |" in t and "| 4 / 0 |" in t
    assert RR.report(rows, ["A"], {}, "A") == []


def test_newest_prefers_the_current_evaluator():
    evs = {"x": dict(rails=dict(n=1), at="2026-01-02"), "y": dict(rails=dict(n=2), at="2026-01-01"), "z": dict(score={})}
    assert RR.newest(evs)[0] == "x" and RR.newest(evs, "y")[0] == "y" and RR.newest({"z": evs["z"]}) == (None, {})


def test_eval_env_is_the_boards_alone():
    env = R.eval_env({"PATH": "/bin", "HASLAM_CELL_MAX_CELLS": "1e6", "HASLAM_HOTLOOP_OWN_WINDOW": "1",
                      "HASLAM_CELL_WINDOW_GB": "12", "HASLAM_DEADLINE": "123", "HASLAM_HOME": "/h"})
    assert env == {"PATH": "/bin", "HASLAM_DEADLINE": "123", "HASLAM_HOME": "/h", "HASLAM_CELL_WINDOW_GB": "0"}
