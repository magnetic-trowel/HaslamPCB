# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""tools/research/power/m3_compare.py: the M3 gate's watts on the stage, the stage with its own nets' copper, and the
whole board, reported side by side."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "tools", "research", "power"))
import m3_compare as MC  # noqa: E402


def _cell(stage, feed, rest, **kw):
    return dict(cost_W=stage + feed + rest, split_W=dict(stage_W=stage, feed_W=feed, rest_W=rest,
                                                         total_W=stage + feed + rest), limit_u={"overshoot": 0.5}, **kw)


def test_a_better_stage_is_not_hidden_by_the_routers_copper():
    """The arm halves the stage's own loss on both boards while the router's power paths elsewhere get worse: the
    total says worse, the stage metric says better. Reported apart, the reader sees which it is."""
    ctl = {("b1", "0"): {"c": _cell(0.010, 0.004, 0.020)}, ("b2", "0"): {"c": _cell(0.020, 0.002, 0.010)}}
    arm = {("b1", "0"): {"c": _cell(0.005, 0.004, 0.040)}, ("b2", "0"): {"c": _cell(0.010, 0.001, 0.030)}}
    r = MC.watts_ratios(ctl, arm)["metrics"]
    assert r["stage"]["geo"] == pytest.approx(0.5) and r["stage"]["n"] == 2
    assert r["stage+own"]["geo"] == pytest.approx(((0.009 / 0.014) * (0.011 / 0.022)) ** 0.5)
    assert r["total"]["geo"] == pytest.approx(((0.049 / 0.034) * (0.041 / 0.032)) ** 0.5) and r["total"]["geo"] > 1


def test_rows_without_a_split_count_only_in_the_total_and_open_cells_apart():
    old = dict(cost_W=0.03, limit_u={"overshoot": 0.5})                     # scored before the split existed
    ctl = {("b1", "0"): {"c": _cell(0.010, 0.004, 0.020), "d": old, "e": _cell(0.01, 0.0, 0.0)}}
    arm = {("b1", "0"): {"c": dict(_cell(0.010, 0.004, 0.020), limit_u={"overshoot": 0.9}), "d": dict(old, cost_W=0.06),
                         "e": dict(cost_W=None, split_W=dict(stage_W=None, feed_W=None), limit_u={})}}
    r = MC.watts_ratios(ctl, arm)
    assert r["metrics"]["total"]["n"] == 2 and r["metrics"]["stage"]["n"] == 1 and r["metrics"]["stage+own"]["n"] == 1
    assert (r["open_arm"], r["open_control"], r["limits_worse"]) == (1, 0, 1)
    assert MC.metric_W(old, "stage") is None and MC.metric_W(old, "total") == 0.03
    # a split whose copper could not be told by net has a stage figure but no stage+own
    assert MC.metric_W(dict(cost_W=1.0, split_W=dict(stage_W=0.4, feed_W=None)), "stage+own") is None


def test_held_and_dropped_cells_are_two_populations(tmp_path):
    """A run's stage report says which cells' stages it held; on the others the arm is the default flow. Their watts
    are never averaged: the held cells halve their loss here, the dropped one is unchanged."""
    import json
    rep = tmp_path / "b1" / "r0-s0"
    rep.mkdir(parents=True)
    (rep / "report.json").write_text(json.dumps(dict(stage=dict(summary=dict(
        cells=["c", "d", "e"], held=["c", "d"], not_held={"e": dict(why="no legal pose", variants_tried=3)})))))
    ctl = {("b1", "0"): {x: _cell(0.010, 0.002, 0.01) for x in "cde"}, ("b2", "0"): {"c": _cell(0.01, 0.0, 0.0)}}
    arm = {("b1", "0"): {"c": _cell(0.005, 0.001, 0.005), "d": _cell(0.005, 0.001, 0.005), "e": _cell(0.010, 0.002, 0.01)},
           ("b2", "0"): {"c": _cell(0.02, 0.0, 0.0)}}
    held = MC.held_cells(str(tmp_path / "{board}" / "r0-s{attempt}" / "report.json"), list(arm))
    assert held == {("b1", "0"): {"e"}}                                          # b2's run has no report: unknown
    h, n, u = (MC.subset(arm, held, w) for w in (True, False, None))
    assert MC.watts_ratios(ctl, h)["metrics"]["stage"] == dict(geo=pytest.approx(0.5), lo=pytest.approx(0.5),
                                                               hi=pytest.approx(0.5), n=2)
    assert MC.watts_ratios(ctl, n)["metrics"]["total"]["geo"] == pytest.approx(1.0)
    assert MC.watts_ratios(ctl, n)["metrics"]["total"]["n"] == 1 and list(u) == [("b2", "0")]
    assert MC.watts_ratios(ctl, u)["metrics"]["total"]["geo"] == pytest.approx(2.0)


def _row(board, method, attempt, status="ok", unconnected="0", errors="0", clean="True", cpu="100"):
    return dict(board=board, method_id=method, attempt=attempt, status=status, unconnected=unconnected, errors=errors,
                clean=clean, cpu_s=cpu, errors_by_type="{}")


def _write_exp(tmp_path, rows):
    import csv as _csv
    exp = tmp_path / "experiments" / "e1"
    exp.mkdir(parents=True)
    (exp / "boards.txt").write_text("\n".join(sorted({r["board"] for r in rows})) + "\n")
    with open(exp / "results.csv", "w", newline="") as f:
        w = _csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return exp / "results.csv"


def test_a_run_without_a_board_is_a_guard_failure_not_a_clean_board(tmp_path, capsys):
    """pst-m3-r2: r0 delivered no board on 4 runs where the control did. Their empty unconnected read as 0, a clean
    board, and the pairing dropped their cells; the table showed the arm with fewer unconnected than def."""
    rows = [_row("b1", "ctl", "0", unconnected="2", clean="False"), _row("b1", "arm", "0", status="no_output",
                                                                         unconnected="", errors="", clean="")]
    rows += [_row("b2", "ctl", "0", unconnected="1", clean="False"), _row("b2", "arm", "0", unconnected="3",
                                                                        clean="False")]
    res = _write_exp(tmp_path, rows)
    assert MC.no_board({(r["board"], r["attempt"]): r for r in rows if r["method_id"] == "ctl"},
                       {(r["board"], r["attempt"]): r for r in rows if r["method_id"] == "arm"}) == ([("b1", "0")], [])
    sc = tmp_path / "s.jsonl"
    sc.write_text("\n".join(json.dumps(dict(board=b, arm=m, attempt="0", cells={"c": _cell(0.01, 0.0, 0.0)}))
                            for b, m in (("b1", "ctl"), ("b2", "ctl"), ("b2", "arm"))) + "\n")
    MC.main(["--scores", str(sc), "--results", str(res), "--control", "ctl", "--arm", "a=arm", "--loads", "x"])
    out = capsys.readouterr().out
    line = next(ln for ln in out.splitlines() if ln.startswith("| a |"))
    cols = [c.strip() for c in line.split("|")[1:-1]]
    assert cols[4] == "1 / 0"           # the control's cell on b1 is open in the arm
    assert cols[6] == "1 / 0"           # no board: arm only / control only
    assert cols[11].startswith("+2.00")  # d unconnected over b2 alone (+2), not (0 - 2 + 3 - 1) / 2 = 0
    assert "a: no board on 1 runs where the control delivered one** (b1 a0)" in out


def test_a_results_csv_older_than_the_runs_is_refused(tmp_path):
    rows = [_row("b1", "ctl", "0"), _row("b1", "arm", "0")]
    res = _write_exp(tmp_path, rows)
    assert MC.stale_reasons(res) == []
    rd = tmp_path / "boards" / "b1" / "runs" / "r1"
    rd.mkdir(parents=True)
    (rd / "run.json").write_text(json.dumps(dict(experiment="e1")))
    os.utime(rd / "run.json", (res.stat().st_mtime + 60,) * 2)
    assert MC.stale_reasons(res) == ["1 runs of the experiment finished after it was written"]
    (res.parent / "results.state.json").write_text(json.dumps(dict(campaign=dict(pending=4))))
    assert MC.stale_reasons(res)[0] == "written while 4 of the campaign's jobs were queued or running"
    sc = tmp_path / "s.jsonl"
    sc.write_text("")
    args = ["--scores", str(sc), "--results", str(res), "--control", "ctl", "--arm", "a=arm", "--loads", "x"]
    with pytest.raises(SystemExit, match="may lack runs"):
        MC.main(args)
    MC.main(args + ["--allow-stale"])
