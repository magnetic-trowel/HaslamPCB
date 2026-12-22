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

    def go(spec, n=None, time_s=1000.0, seed=1):
        monkeypatch.setenv("SPEC", json.dumps({f"start{k}": s for k, s in enumerate(spec)}))
        argv = ["run", "in.kicad_pcb", str(out), "--seed", str(seed), "--time", str(time_s)]
        a = NS(argv=argv, output=str(out), seed=seed, time=time_s, workdir=None, keep=False, start=None)
        budget.set_mode("work", rates={"poll": 0.0})
        budget.set_ceiling(time_s)
        return starts.run(a, n or len(spec), lambda m: None), out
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
    assert starts.count(a, {}) == 16 and starts.count(a, {"loop.starts": 1}) == 1
    assert starts.count(NS(start="placed.kicad_pcb"), {}) == 1
    assert starts.count(a, {"stages.stage_modules": "auto"}) == 1
    monkeypatch.setenv(starts.CHILD, "1")
    assert starts.count(a, {}) == 1
    monkeypatch.delenv(starts.CHILD)
    monkeypatch.setenv("HASLAM_RESUME", "0")
    assert starts.count(a, {}) == 1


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
    monkeypatch.setattr(starts, "run", lambda a, n, log: seen.append(n) or dict(status="ok"))
    monkeypatch.setattr(cli, "run", lambda a: seen.append("single") or 0)
    monkeypatch.setattr(cli, "_start_run", lambda *a, **k: None)
    monkeypatch.setattr(cli, "_run_budget", lambda a: 1.0)
    argv = ["run", str(tmp_path / "in.kicad_pcb"), str(tmp_path / "o.kicad_pcb"), "--report", str(tmp_path / "r.json")]
    assert cli.main(argv) == 0 and seen == [16]
    assert json.loads((tmp_path / "r.json").read_text())["status"] == "ok"
    assert cli.main([*argv, "--set", "starts=1"]) == 0 and seen == [16, "single"]


def test_a_start_is_recorded_in_the_log_and_read_back(tmp_path):
    import io
    import lzma
    import tarfile
    from haslam.joint import starts as ST
    (tmp_path / "work" / "it00" / "drc").mkdir(parents=True)
    (tmp_path / "work" / "it00" / "placed.kicad_pcb").write_text("(kicad_pcb placed)")
    (tmp_path / "work" / "it00" / "drc" / "drc.json").write_text("{}")
    (tmp_path / "board.kicad_pcb").write_text("(kicad_pcb final)" * 2000)
    log = io.StringIO()
    ST.record(dict(k=3, wd=tmp_path / "work", out=tmp_path / "board.kicad_pcb", report=tmp_path / "none.json"), log)
    got = ST.unrecord(["[start 3] x", *log.getvalue().splitlines()])
    with tarfile.open(fileobj=io.BytesIO(lzma.decompress(got[3]))) as t:
        assert sorted(t.getnames()) == ["end/board.kicad_pcb", "it00/drc/drc.json", "it00/placed.kicad_pcb"]
        assert t.extractfile("it00/placed.kicad_pcb").read() == b"(kicad_pcb placed)"
