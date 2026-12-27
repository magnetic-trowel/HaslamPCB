# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.joint.starts: several independent starts of one run, the best finished board delivered. The starts here are a
small stand-in process that writes a board and a report."""
import json
import sys
import time
from types import SimpleNamespace as NS

import pytest

from haslam import budget, proc
from haslam.joint import cli, starts

CHILD = """
import json, os, sys, time
spec = json.loads(os.environ["SPEC"])
a = sys.argv[1:]
seed, rep, out = int(a[len(a) - 1 - a[::-1].index("--seed") + 1]), a[len(a) - 1 - a[::-1].index("--report") + 1], a[2]
s = spec[os.path.basename(os.path.dirname(out))]
assert os.environ["HASLAM_START_CHILD"] == "1"
if s.get("early"):
    open(out, "w").write("partial " + str(seed))
time.sleep(s.get("sleep", 0))
if s.get("crash"):
    sys.exit(3)
if s.get("status") == "infeasible":
    json.dump(dict(status="infeasible"), open(rep, "w")); sys.exit(2)
open(out, "w").write("board " + str(seed))
json.dump(dict(status="ok", output=out, budget=dict(charged_s=1.0), final=dict(unconnected=s["u"], errors=s["e"],
          placement_errors=0, modules={"m": s["p"]}, method="recheck")), open(rep, "w"))
"""


@pytest.fixture
def run(monkeypatch, tmp_path):
    real = proc.start
    child = tmp_path / "child.py"
    child.write_text(CHILD)
    monkeypatch.setattr(starts, "POLL_S", 0.02)
    monkeypatch.setattr(proc, "start", lambda argv, **kw: real([sys.executable, str(child), *argv[3:]], **kw))
    monkeypatch.delenv("HASLAM_RESUME", raising=False)
    monkeypatch.delenv(starts.CHILD, raising=False)
    out = tmp_path / "out" / "board.kicad_pcb"

    def go(spec, n=None, time_s=1000.0, seed=1, most=None):
        monkeypatch.setenv("SPEC", json.dumps({f"start{k}": s for k, s in enumerate(spec)}))
        argv = ["run", "in.kicad_pcb", str(out), "--seed", str(seed), "--time", str(time_s)]
        a = NS(argv=argv, input=str(tmp_path / "in.kicad_pcb"), output=str(out), seed=seed, time=time_s, workdir=None, keep=False, start=None)
        budget.set_mode("work", rates={"poll": 0.0})
        budget.set_ceiling(time_s)
        return starts.run(a, n or len(spec), lambda m: None, most), out
    yield go
    budget.set_mode("time")


def B(u=0, e=0, p=1.0, **kw):
    return dict(u=u, e=e, p=p, **kw)


def test_the_best_finished_board_is_delivered_with_its_own_report(run):
    rep, out = run([B(p=2.0), B(u=1, p=0.1), B(p=1.0), B(p=1.5)])
    assert rep["start"] == 2 and out.read_text() == f"board {starts.seed_of(1, 2)}"
    assert rep["output"] == str(out)                                 # not the start's own folder
    assert [r["start"] for r in rep["starts"]] == [0, 1, 2, 3]
    assert [r["final"]["unconnected"] for r in rep["starts"]] == [0, 1, 0, 0]
    assert rep["starts"][0]["seed"] == 1                             # start 0 is the board a single start gives
    assert sorted(p.name for p in out.parent.iterdir()) == ["board.kicad_pcb"]


def test_the_choice_does_not_depend_on_which_start_finishes_first(run):
    a = run([B(p=1.0, sleep=0.4), B(p=1.0)])[0]["start"]
    b = run([B(p=1.0), B(p=1.0, sleep=0.4)])[0]["start"]
    assert a == b == 0                                               # equal boards: the earlier start


def test_a_crashed_start_costs_that_start_only(run):
    rep, out = run([dict(crash=1), B(u=3), dict(crash=1, early=1)])
    assert rep["status"] == "ok" and rep["start"] == 1 and out.read_text().startswith("board")
    assert rep["starts"][0]["status"] == "no report (exit 3)"


def test_with_no_start_finished_a_partial_board_is_delivered(run):
    rep, out = run([dict(crash=1), dict(crash=1, early=1)])
    assert rep["status"] == "partial" and rep["start"] == 1 and out.read_text().startswith("partial")


def test_no_board_at_all_is_an_error(run):
    rep, out = run([dict(crash=1), dict(crash=1)])
    assert rep["status"] == "error" and not out.exists()


def test_an_infeasible_board_is_not_tried_again(run):
    rep, out = run([dict(status="infeasible")] * 6)
    assert rep["status"] == "infeasible" and len(rep["starts"]) <= starts.PARALLEL and not out.exists()


def test_no_start_is_begun_that_would_not_fit_the_wall_limit(run, monkeypatch):
    monkeypatch.setattr(starts, "_room", lambda a: 10.3)             # 0.3 s beside the margin
    rep, _ = run([B(sleep=0.6), B(sleep=0.6), B(), B()])
    assert len(rep["starts"]) == 2


def test_stopped_from_outside_the_children_end_and_the_best_board_stays(run, monkeypatch):
    live = []
    real = starts._begin
    monkeypatch.setattr(starts, "_begin", lambda *a: live.append(real(*a)) or live[-1])
    t0, real_sleep, sent = time.monotonic(), time.sleep, []

    def sleep(s):                          # a SIGTERM, once (haslam.budget turns it into SystemExit)
        real_sleep(s)
        if not sent and time.monotonic() - t0 > 1.5:
            sent.append(1)
            raise SystemExit(143)
    monkeypatch.setattr(time, "sleep", sleep)
    with pytest.raises(SystemExit):
        run([B(p=3.0), B(sleep=60), B(sleep=60)])
    assert all(s["p"].poll() is not None for s in live)
    assert live[0]["out"].name == "board.kicad_pcb" and (live[0]["out"].parents[2] / "board.kicad_pcb").read_text() == "board 1"


def test_one_start_where_something_else_restarts_or_the_placement_is_given(monkeypatch):
    monkeypatch.delenv("HASLAM_RESUME", raising=False)
    monkeypatch.delenv(starts.CHILD, raising=False)
    a = NS(start=None)
    assert starts.count(a, {}) == (2, 8) and starts.count(a, {"loop.starts": 1}) == (1, 1)
    assert starts.count(a, {"loop.starts": 4}) == (4, 4) and starts.count(a, {"loop.starts": 2, "loop.starts_max": 6}) == (2, 6)
    assert starts.count(NS(start="placed.kicad_pcb"), {}) == (1, 1)
    assert starts.count(a, {"stages.stage_modules": "auto"}) == (1, 1)
    monkeypatch.setenv(starts.CHILD, "1")
    assert starts.count(a, {}) == (1, 1)
    monkeypatch.delenv(starts.CHILD)
    monkeypatch.setenv("HASLAM_RESUME", "0")
    assert starts.count(a, {}) == (1, 1)


def test_starts_of_different_attempts_have_different_seeds():
    s = [starts.seed_of(a, k) for a in range(4) for k in range(8)]
    assert len(set(s)) == len(s)


def test_a_starts_arguments_are_the_runs_with_its_own_output_seed_and_report():
    got = starts.argv_of(["run", "in", "out", "--seed", "0", "--set", "x=1"], "out", 7, "d/out", "d/r.json")
    assert got == ["run", "in", "d/out", "--seed", "0", "--set", "x=1", "--seed", "7", "--report", "d/r.json"]
    assert starts.argv_of(["run", "in", "out"], "elsewhere", 7, "a", "b") is None


def test_the_command_line_hands_over_to_the_starts(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("HASLAM_RESUME", raising=False)
    monkeypatch.delenv(starts.CHILD, raising=False)
    seen = []
    monkeypatch.setattr(starts, "run", lambda a, n, log, most: seen.append((n, most)) or dict(status="ok"))
    monkeypatch.setattr(cli, "run", lambda a: seen.append("single") or 0)
    monkeypatch.setattr(cli, "_start_run", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_run_budget", lambda a: 1.0)
    argv = ["run", str(tmp_path / "in.kicad_pcb"), str(tmp_path / "o.kicad_pcb"), "--report", str(tmp_path / "r.json")]
    assert cli.main(argv) == 0 and seen == [(2, 8)]
    assert json.loads((tmp_path / "r.json").read_text())["status"] == "ok"
    assert cli.main([*argv, "--set", "starts=1"]) == 0 and seen == [(2, 8), "single"]


def test_a_clean_board_in_the_first_round_ends_the_starts(run):
    rep, _ = run([B(u=2), B(p=9.0), B(), B()], n=2, most=4)
    assert [r["start"] for r in rep["starts"]] == [0, 1] and rep["start"] == 1


def test_more_rounds_only_while_no_board_is_clean(run):
    rep, _ = run([B(u=1), B(u=2), B(u=1), B(p=3.0), B(p=0.1), B(p=0.1)], n=2, most=6)
    assert len(rep["starts"]) == 4 and rep["start"] == 3             # the round with the first clean board is the last
    rep, _ = run([B(u=3)] * 5, n=2, most=5)
    assert len(rep["starts"]) == 5


def test_the_number_of_starts_does_not_depend_on_which_one_finishes_first(run):
    for slow in (0, 1):
        spec = [B(u=1), B(), B(), B()]
        spec[slow]["sleep"] = 0.4
        assert len(run(spec, n=2, most=4)[0]["starts"]) == 2


def _err(*items, type="clearance"):
    return dict(type=type, severity="error", description="", items=[dict(uuid=u, description=d) for u, d in items])


def test_errors_of_the_input_board_ask_for_no_further_start(run, monkeypatch):
    lib = _err(("a", "Pad 1 [A] of J1 on F.Cu"), ("b", "Pad 2 [B] of J1 on F.Cu"))
    new = _err(("a", "Pad 1 [A] of J1 on F.Cu"), ("c", "Track [B] on F.Cu, length 1 mm"))
    monkeypatch.setattr(starts._Input, "get", lambda self: (dict(violations=[lib]), {"J1": [False]}))
    for vs, made in (([lib], 2), ([lib, new], 4)):
        monkeypatch.setattr(starts, "_drc", lambda *a, vs=vs: dict(violations=vs))
        assert len(run([B(e=len(vs))] * 4, n=2, most=4)[0]["starts"]) == made


def test_a_clean_check_that_fails_asks_for_another_round(run, monkeypatch):
    def boom(self):
        raise RuntimeError("no KiCad")
    monkeypatch.setattr(starts._Input, "get", boom)
    assert len(run([B(e=1)] * 4, n=2, most=4)[0]["starts"]) == 4


def test_a_card_is_counted_again_once_the_artwork_it_judged_has_moved(monkeypatch, tmp_path):
    """Starts are compared by their final cards: errors of artwork the loop still had where the input has it do not stay."""
    out = tmp_path / "out.kicad_pcb"
    out.write_text("board")
    asked = []

    def drc(board, project, d):
        asked.append(board)
        return dict(violations=[dict(type="silk_overlap", severity="error"), dict(type="silk_overlap", severity="warning")],
                    unconnected_items=[])
    monkeypatch.setattr(starts, "_drc", drc)

    def card(by, **drawings):
        rep = dict(final=dict(unconnected=0, errors=sum(by.values()), errors_by_type=by), drawings=drawings)
        cli._recount(rep, out, "in.kicad_pcb")
        return rep["final"]["errors"], rep["final"]["errors_by_type"]
    assert card(dict(silk_overlap=4, silk_over_copper=3), placed=1, crowded={}) == (1, dict(silk_overlap=1))
    assert len(asked) == 1
    assert card(dict(silk_overlap=4), placed=0, crowded={})[0] == 4                # nothing moved
    assert card(dict(clearance=2), placed=1, crowded={})[0] == 2                   # no artwork's error among them
    assert card({}, placed=0, crowded=dict(G1=0.4))[0] == 0                        # clean: artwork makes no board unclean
    assert len(asked) == 1
    monkeypatch.setattr(starts, "_drc", lambda *a: 1 / 0)
    assert card(dict(silk_overlap=4), placed=1, crowded={})[0] == 4                # a failed check: the loop's count
