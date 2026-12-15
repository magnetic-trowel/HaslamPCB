# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamres job: a SIGTERM (haslamq's timeout, cancel or memory kill) passes on to the running step, progress lines reach
the job's own log as they come, and what each method had goes to the store as an incomplete run, not a result."""
import gzip
import json
import os
import sys
import time
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import haslamres  # noqa: E402

STEP = r'''
import signal, sys, time
def term(*_):
    print("haslambench: SIGTERM: stopping", flush=True)
    open(sys.argv[1], "w").write("saved")
    sys.exit(143)
signal.signal(signal.SIGTERM, term)
print("[start] m1 b route #0", flush=True)
print("noise that stays in the step log", flush=True)
time.sleep(60)
'''


def test_sigterm_reaches_the_step_and_progress_is_streamed(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(haslamres, "STOP", {})
    monkeypatch.setenv("HASLAMQ_SCRATCH", str(tmp_path))
    (tmp_path / ".haslamq-stop").write_text("timeout\n")
    (tmp_path / "step.py").write_text(STEP)
    import threading
    log = tmp_path / "job.log"

    def kill_soon():
        end = time.time() + 20
        while time.time() < end and "[start]" not in (log.read_text() if log.exists() else ""):
            time.sleep(0.1)
        haslamres._on_sigterm()
    threading.Thread(target=kill_soon).start()
    t0 = time.monotonic()
    rc, to = haslamres.run_logged([sys.executable, tmp_path / "step.py", tmp_path / "saved"], log, dict(os.environ), 120)
    assert (rc, to) == (143, False) and time.monotonic() - t0 < 30
    assert (tmp_path / "saved").read_text() == "saved"
    assert haslamres.STOP["reason"] == "timeout"
    out = capsys.readouterr().out.splitlines()
    assert "[start] m1 b route #0" in out and "haslambench: SIGTERM: stopping" in out
    assert not any("noise" in line for line in out) and "noise" in log.read_text()


def test_killed_attempts_are_stored_as_incomplete_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "store")
    monkeypatch.setattr(haslamres, "STOP", dict(reason="timeout", at=0, when="2026-11-19T00:00:00Z"))
    monkeypatch.setenv("HASLAMQ_JOB", "42")
    adir = tmp_path / "w" / "attempt-0"
    rs = adir / "work" / "restarts"
    (rs / "a0").mkdir(parents=True)
    (adir / "work" / "method.log").write_text("[restart 00:00:00] start #0\n")
    (rs / "a0" / "log").write_text("routing...\n[haslam.budget.gap] 12.0 poll 1 x.py:1\n[haslam.budget] {}\n")
    (rs / "summary.json").write_text(json.dumps(dict(attempts=1, killed=True)))
    (adir / "work" / "output").mkdir()
    (adir / "work" / "output" / "board.kicad_pcb").write_text("(kicad_pcb)")
    (adir / "attempt.json").write_text(json.dumps(dict(status="killed", stopped_status="ok", runtime_s=5.0)))
    m = dict(id="abcdef0123456789", name="haslam x", slug="haslam-x", recipe=dict(kind="route", runner=dict(type="command")))
    log = tmp_path / "job.log"
    log.write_text("$ haslambench run\n")
    made = haslamres._store_incomplete("brd", [(m, 0)], {(m["id"], 0): adir}, "h" * 40, lambda m: "t1", {},
                                    SimpleNamespace(experiment="e"), log, None)
    d = tmp_path / "store" / "boards" / "brd" / "incomplete" / made[0]
    assert made == ["haslam-x.abcdef01.a0.j42"]
    run = json.loads((d / "run.json").read_text())
    assert run["status"] == "killed_timeout" and run["incomplete"]["reason"] == "timeout"
    assert run["incomplete"]["adapter_status"] == "ok" and not run["incomplete"]["attempt_finished"]
    assert gzip.open(d / "restarts" / "a0.log.gz").read().decode().count("haslam.budget") == 2
    assert gzip.open(d / "method.log.gz").read().startswith(b"[restart")
    assert gzip.open(d / "output.kicad_pcb.gz").read() == b"(kicad_pcb)"
    assert (d / "job.log.gz").exists() and (d / "restarts.json.gz").exists()
    assert haslamres.board_runs("brd") == []      # nothing that reads runs/ sees it


def test_a_killed_job_keeps_its_finished_attempts_as_runs(tmp_path, monkeypatch):
    """Attempt 0 had finished when the job was killed during attempt 1: attempt 0 is a run (its retry is no second draw)
    and only attempt 1 goes to incomplete/, to run again."""
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "store")
    monkeypatch.setattr(haslamres, "STOP", {})
    monkeypatch.setenv("HASLAMQ_JOB", "9")
    m = dict(id="abcdef0123456789", name="haslam x", slug="haslam-x", code={},
             recipe=dict(kind="route", runner=dict(type="command", template="t"), params={}))
    monkeypatch.setattr(haslamres, "find_method", lambda i: m)
    task = tmp_path / "task"
    task.mkdir()
    (task / "task.json").write_text(json.dumps(dict(pcb_sha256="x", task_spec=10)))
    for f, v in (("_venv", lambda hc: (tmp_path, tmp_path)), ("_prepare", lambda *a, **k: (task, 0, False, False)),
                 ("record_content", lambda *a: None), ("task_content", lambda *a: None), ("fill_old_contents", lambda *a: None),
                 ("evaluators_for", lambda *a: dict(drc="e1", physics="p1")), ("command_template", lambda m, t=None: ("t", []))):
        monkeypatch.setattr(haslamres, f, v)
    res = tmp_path / "ws" / "w-hhhhhhhh" / "results" / f"cmd-{m['id']}" / f"m{m['id']}" / "route" / "brd"

    def run(cmd, log, env, timeout):
        haslamres.write_json(res / "attempt-0" / "attempt.json", dict(status="ok", runtime_s=1.0, score=dict(clean=True, errors_by_type={})))
        haslamres.write_json(res / "attempt-1" / "attempt.json", dict(status="killed", stopped_status="no_output", runtime_s=1.0))
        haslamres.STOP.update(reason="timeout", when="now")
        return 143, False
    monkeypatch.setattr(haslamres, "run_logged", run)
    log = tmp_path / "job.log"
    log.write_text("log\n")
    a = SimpleNamespace(method=None, experiment="e", repro=False, content_only=False)
    made = haslamres._job_group("brd", {}, "h" * 40, "k" * 40, [(m, 0), (m, 1)], None, tmp_path / "ws", {}, log, "9", a, 1.0)
    assert sorted(made) == ["haslam-x.abcdef01.a0", "haslam-x.abcdef01.a1.j9"]
    assert [(r["attempt"], r["status"]) for _, r in haslamres.board_runs("brd")] == [(0, "ok")]
    inc = json.loads((tmp_path / "store" / "boards" / "brd" / "incomplete" / "haslam-x.abcdef01.a1.j9" / "run.json").read_text())
    assert inc["status"] == "killed_timeout"


def _fake_prepare(tmp_path, body):
    """A harness whose haslambench is a script: `body` runs as its prepare-dir."""
    venv = tmp_path / "venv"
    (venv / "bin").mkdir(parents=True)
    hb = venv / "bin" / "haslambench"
    hb.write_text(f"#!{sys.executable}\nimport sys, time\n{body}\n")
    hb.chmod(0o755)
    return venv


def test_a_prepare_stopped_by_the_jobs_deadline_is_starved_not_failed(tmp_path, monkeypatch):
    """A job whose earlier groups used its time left the prepare seconds (it ran out at the deadline): starved. A
    prepare that fails within its own budget is not."""
    monkeypatch.setattr(haslamres, "STOP", {})
    venv = _fake_prepare(tmp_path, "time.sleep(60)")
    monkeypatch.setattr(haslamres, "_venv", lambda hc: (tmp_path, venv))
    monkeypatch.setattr(haslamres, "task_cache_dir", lambda *a: None)
    monkeypatch.setenv("HASLAM_DEADLINE", f"{time.time() + 2:.0f}")
    t0 = time.monotonic()
    task, rc, to, starved = haslamres._prepare("brd", "h" * 40, ["route"], tmp_path / "ws", dict(os.environ),
                                               tmp_path / "job.log", {})
    assert (task, rc, to, starved) == (None, None, True, True) and time.monotonic() - t0 < 30

    monkeypatch.delenv("HASLAM_DEADLINE")
    (venv / "bin" / "haslambench").write_text(f"#!{sys.executable}\nimport sys\nsys.exit(1)\n")
    task, rc, to, starved = haslamres._prepare("brd", "h" * 40, ["route"], tmp_path / "ws", dict(os.environ),
                                               tmp_path / "job.log", {})
    assert (task, rc, to, starved) == (None, 1, False, False)


def test_a_starved_prepare_leaves_no_prepare_failure(tmp_path, monkeypatch):
    """prepare-failures/<harness>.json keeps a board out of every experiment of that harness (exp submit), so only a
    preparation that failed on its own may write it; a starved one leaves the methods missing, to run in a later job."""
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "store")
    monkeypatch.setattr(haslamres, "STOP", {})
    m = dict(id="abcdef0123456789", name="haslam x", slug="haslam-x", code={},
             recipe=dict(kind="route", runner=dict(type="command", template="t"), params={}))
    monkeypatch.setattr(haslamres, "_venv", lambda hc: (tmp_path, tmp_path))
    monkeypatch.setattr(haslamres, "_board_json", lambda *a: None)
    log = tmp_path / "job.log"
    log.write_text("log\n")
    a = SimpleNamespace(method=None, experiment="e", repro=False, content_only=False)
    fails = tmp_path / "store" / "boards" / "brd" / "prepare-failures" / f"{'h' * 12}.json"
    monkeypatch.setattr(haslamres, "_prepare", lambda *a, **k: (None, None, True, True))
    assert haslamres._job_group("brd", {}, "h" * 40, "k" * 40, [(m, 0)], None, tmp_path / "ws", {}, log, "9", a, 1.0) == []
    assert not fails.exists()
    monkeypatch.setattr(haslamres, "_prepare", lambda *a, **k: (None, None, True, False))
    assert haslamres._job_group("brd", {}, "h" * 40, "k" * 40, [(m, 0)], None, tmp_path / "ws", {}, log, "9", a, 1.0) == []
    assert json.loads(fails.read_text())["bugs"][0]["category"] == "prepare_timeout"


def test_an_attempt_starved_by_the_job_deadline_is_no_run(tmp_path, monkeypatch):
    """haslambench marks an attempt the job's deadline cut short `starved`: no run (so no no_output_at_deadline bug) and
    no incomplete run; it stays missing for a later job. The attempt that finished before it is a run."""
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "store")
    monkeypatch.setattr(haslamres, "STOP", {})
    m = dict(id="abcdef0123456789", name="haslam x", slug="haslam-x", code={},
             recipe=dict(kind="route", runner=dict(type="command", template="t"), params={}))
    monkeypatch.setattr(haslamres, "find_method", lambda i: m)
    task = tmp_path / "task"
    task.mkdir()
    (task / "task.json").write_text(json.dumps(dict(pcb_sha256="x", task_spec=10)))
    for f, v in (("_venv", lambda hc: (tmp_path, tmp_path)), ("_prepare", lambda *a, **k: (task, 0, False, False)),
                 ("record_content", lambda *a: None), ("task_content", lambda *a: None), ("fill_old_contents", lambda *a: None),
                 ("evaluators_for", lambda *a: dict(drc="e1", physics="p1")), ("command_template", lambda m, t=None: ("t", []))):
        monkeypatch.setattr(haslamres, f, v)
    res = tmp_path / "ws" / "w-hhhhhhhh" / "results" / f"cmd-{m['id']}" / f"m{m['id']}" / "route" / "brd"

    def run(cmd, log, env, timeout):
        haslamres.write_json(res / "attempt-0" / "attempt.json", dict(status="ok", runtime_s=1.0, score=dict(clean=True, errors_by_type={})))
        haslamres.write_json(res / "attempt-1" / "attempt.json", dict(status="killed", stopped_status="no_output", runtime_s=6.3,
                                                                     starved=dict(budget_s=9000, limit_s=6.3)))
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", run)
    log = tmp_path / "job.log"
    log.write_text("log\n")
    a = SimpleNamespace(method=None, experiment="e", repro=False, content_only=False)
    made = haslamres._job_group("brd", {}, "h" * 40, "k" * 40, [(m, 0), (m, 1)], None, tmp_path / "ws", {}, log, "9", a, 1.0)
    assert made == ["haslam-x.abcdef01.a0"]
    assert [(r["attempt"], r["status"]) for _, r in haslamres.board_runs("brd")] == [(0, "ok")]
    assert not (tmp_path / "store" / "boards" / "brd" / "incomplete").exists()
