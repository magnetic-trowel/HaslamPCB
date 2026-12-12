# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.resume: a run paused at its safe points and resumed in new processes writes the same board, and
makes the same decisions, as the run without pauses (HASLAM_BUDGET=work)."""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from haslam import budget
from haslam.elastic import resume

BOARD = Path("/var/tmp") / __import__("getpass").getuser() / "elastic/inputs/solar-small/solar-small.kicad_pcb"
ARGS = ["--seed", "0", "--budget-x", "0.05", "--no-judge", "--finish", "negotiate", "--stages", "none",
        "--outline", "fixed", "--ground", "auto"]
DECISIONS = ("rounds", "draws", "stops", "floor", "final", "finish", "stage_s", "need_plan")


def _strip_wall(x):
    """A report without its wall-clock seconds (they differ between any two runs)."""
    wall = {"t", "plan_s", "relax_s", "draw_s", "seconds", "run_s", "timing", "wall_s", "synth_s"}
    if isinstance(x, dict):
        return {k: _strip_wall(v) for k, v in x.items() if k not in wall}
    if isinstance(x, list):
        return [_strip_wall(v) for v in x]
    return x


def _run(tmp, out, env):
    e = dict(os.environ, HASLAM_BUDGET="work", PYTHONHASHSEED="0", **env)
    return subprocess.run([sys.executable, "-m", "haslam.elastic", str(BOARD), str(out), "--report",
                           str(out.with_suffix(".json")), *ARGS], cwd=tmp, env=e, capture_output=True, text=True,
                          timeout=3600)


@pytest.mark.skipif(not BOARD.exists(), reason="solar-small input not on this host")
def test_a_paused_and_resumed_run_writes_the_same_board(tmp_path):
    ref = tmp_path / "ref" / "out.kicad_pcb"
    ref.parent.mkdir()
    r = _run(tmp_path, ref, {})
    assert r.returncode == 0, r.stdout[-2000:] + r.stderr[-2000:]

    out = tmp_path / "res" / "out.kicad_pcb"
    out.parent.mkdir()
    rdir, pause = tmp_path / "resume", tmp_path / "PAUSE"
    env = {resume.ENV_DIR: str(rdir), resume.ENV_PAUSE: str(pause)}
    pause.write_text("pause")
    where = []
    for _ in range(200):                     # pause at every safe point until the run is done
        r = _run(tmp_path, out, env)
        if r.returncode == 0:
            break
        assert r.returncode == resume.PAUSED_RC, r.stdout[-2000:] + r.stderr[-2000:]
        where.append(next(ln for ln in r.stdout.splitlines() if ln.startswith("resume: paused at")).split()[3])
        assert "starting afresh" not in r.stdout, r.stdout[-2000:]     # a save that cannot be read repeats the run
        assert where[-1] not in where[:-1], f"paused twice at {where[-1]}: the run did not resume"
        st = json.loads((rdir / resume.STATUS).read_text())
        assert st["pausable"] is False and st["saved"] == where[-1]
    else:
        pytest.fail("the run never finished")
    assert {w.split(":")[0] for w in where} >= {"plan", "draw", "finish", "write"}, where
    assert len(where) == len(set(where)), "a run paused twice at the same point"
    assert out.read_bytes() == ref.read_bytes()
    a, b = (json.loads(p.with_suffix(".json").read_text()) for p in (ref, out))
    for k in DECISIONS:
        assert _strip_wall(a.get(k)) == _strip_wall(b.get(k)), k
    assert not (rdir / resume.STATE).exists()               # the finished run removed its save
    assert json.loads((rdir / resume.STATUS).read_text())["done"]


@pytest.mark.skipif(not BOARD.exists(), reason="solar-small input not on this host")
def test_a_save_of_another_run_is_not_resumed(tmp_path):
    rdir = tmp_path / "r"
    r1 = resume.Resumer(["a"], BOARD, env={resume.ENV_DIR: str(rdir)})
    r1.context = dict(x=1)
    budget.set_mode("work")
    r1.save("plan:3", None)
    assert resume.Resumer(["b"], BOARD, env={resume.ENV_DIR: str(rdir)}).load() is None   # other arguments
    assert not (rdir / resume.STATE).exists()


def test_without_a_resume_dir_nothing_happens(tmp_path):
    r = resume.Resumer(["a"], None, env={})
    assert not r.on and r.load() is None and not r.requested()
    r.point("plan:0", lambda: 1 / 0)          # never asks for the state
    r.done()


def test_the_clock_resumes_with_the_same_work_and_its_wall_time(monkeypatch):
    c = budget.set_mode("work")
    c.charge("seconds", 12.5)
    budget.set_ceiling(100.0)
    snap = budget.snapshot()
    import pickle
    import cloudpickle
    snap = pickle.loads(cloudpickle.dumps(snap))
    budget.set_mode("work")                   # another process's fresh clock
    monkeypatch.setattr(budget, "_exit_on_sigterm", lambda: None)
    c2 = budget.resume(snap)
    assert budget.clock() is c2 and c2.spent == 12.5
    assert c2.wall() == pytest.approx(snap["wall"], abs=1.0)
    assert c2.ceiling == c.ceiling and c2.hard is not None
