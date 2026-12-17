# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.menu (the in-run stage-module menu) and the search's Pareto file after every round (search.py)."""
import json
import os
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from haslam import budget as B
from haslam.stage import menu as SM

ROOT = Path(__file__).resolve().parents[2]
POWER = ROOT / "tools" / "research" / "power"

FAKE_SEARCH = r'''
import json, os, sys, time
from pathlib import Path
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
with open(os.environ["FAKE_COUNT"], "a") as f:
    f.write("search %s\n" % sys.argv[sys.argv.index("--seed") + 1])
time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
(out / "board.cell_buck_U1.pareto.json").write_text(json.dumps(dict(pareto=[dict(trial=3)])))
'''
FAKE_MODULES = r'''
import sys
from pathlib import Path
d = Path(sys.argv[2]) / "board"; d.mkdir(parents=True, exist_ok=True)
(d / "cell_buck_U1.t3.module.json").write_text("{}")
'''


@pytest.fixture
def fake(tmp_path, monkeypatch):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "search.py").write_text(FAKE_SEARCH)
    (tools / "m3_modules.py").write_text(FAKE_MODULES)
    board = tmp_path / "in" / "board.kicad_pcb"
    board.parent.mkdir()
    board.write_text("(kicad_pcb (version 20240108))\n")
    count = tmp_path / "count.txt"
    count.write_text("")
    monkeypatch.setattr(SM, "TOOLS", tools)
    monkeypatch.setenv("FAKE_COUNT", str(count))
    monkeypatch.setenv("HASLAM_STAGE_CACHE", str(tmp_path / "cache"))
    monkeypatch.delenv("HASLAM_STAGE_LIBRARY", raising=False)
    return dict(tools=tools, board=board, count=count, tmp=tmp_path)


def test_a_menu_is_built_once_and_then_read_from_the_cache(fake):
    t = fake["tmp"]
    mods, rep = SM.build(fake["board"], t / "w1", seed=0, trials=4, log=lambda m: None)
    assert not rep["cached"] and rep["modules"] == ["cell_buck_U1.t3.module.json"] and rep["built_s"] >= 0
    # another run of the board (any seed of the run: the search's own seed is the same) reads it
    mods2, rep2 = SM.build(fake["board"], t / "w2", seed=0, trials=4, log=lambda m: None)
    assert rep2["cached"] and rep2["seconds"] == 0.0 and mods2 == mods and rep2["modules"] == rep["modules"]
    assert rep2["built_s"] == rep["built_s"]
    assert fake["count"].read_text().splitlines() == ["search 0"]
    # another search seed, trial count, board or code is another menu
    SM.build(fake["board"], t / "w3", seed=1, trials=4, log=lambda m: None)
    SM.build(fake["board"], t / "w4", seed=0, trials=8, log=lambda m: None)
    fake["board"].write_text("(kicad_pcb (version 20240108) (net 1))\n")
    SM.build(fake["board"], t / "w5", seed=0, trials=4, log=lambda m: None)
    (fake["tools"] / "m3_modules.py").write_text(FAKE_MODULES + "\n# changed\n")
    SM.build(fake["board"], t / "w6", seed=0, trials=4, log=lambda m: None)
    assert len(fake["count"].read_text().splitlines()) == 5


def test_runs_that_need_one_menu_at_once_build_it_once(fake, monkeypatch):
    monkeypatch.setenv("FAKE_SLEEP", "1")
    reps = []
    th = [threading.Thread(target=lambda i=i: reps.append(SM.build(fake["board"], fake["tmp"] / f"w{i}", trials=4,
                                                                   log=lambda m: None)[1])) for i in range(3)]
    for x in th:
        x.start()
    for x in th:
        x.join()
    assert len(fake["count"].read_text().splitlines()) == 1
    assert sorted(r["cached"] for r in reps) == [False, True, True]
    assert len({tuple(r["modules"]) for r in reps}) == 1


def test_the_cache_key_is_the_same_in_every_process(fake):
    """The menu's key (board files, arguments, code) does not depend on the process: hash seeds, order of files."""
    code = ("import sys; from pathlib import Path; from haslam.stage import menu as SM; "
            f"SM.TOOLS = Path({str(fake['tools'])!r}); print(SM._key({str(fake['board'])!r}, dict(seed=0, trials=4)))")
    keys = {subprocess.run([sys.executable, "-c", code], env=dict(os.environ, PYTHONHASHSEED=h), capture_output=True,
                           text=True, check=True).stdout.strip() for h in ("0", "1", "12345")}
    assert len(keys) == 1 and SM._key(fake["board"], dict(seed=0, trials=4)) in keys


def test_a_stopped_menu_is_reported_and_kept(fake):
    (fake["tools"] / "search.py").write_text(FAKE_SEARCH + "\nprint('board.cell_buck_U1: search stopped at its budget "
                                                           "(6 of 16 trials asked)')\n")
    _, rep = SM.build(fake["board"], fake["tmp"] / "w", trials=16, budget_s=1.0, log=lambda m: None)
    assert rep["stopped"] and rep["budget_s"] == 1.0 and rep["modules"]
    _, rep2 = SM.build(fake["board"], fake["tmp"] / "w2", trials=16, budget_s=1.0, log=lambda m: None)
    assert rep2["cached"] and rep2["stopped"]


def test_workers_follow_the_declared_cpus(monkeypatch):
    monkeypatch.delenv("HASLAMQ_CPUS", raising=False)
    assert SM._workers(2, 3) == 2
    monkeypatch.setenv("HASLAMQ_CPUS", "4")
    assert SM._workers(2, 3) == 4
    monkeypatch.setenv("HASLAMQ_CPUS", "64")
    assert SM._workers(2, 3) == 6          # a round stages batch x oversample trials


def test_the_need_row_gives_the_budget(monkeypatch):
    monkeypatch.setattr(SM, "MENU_NEED", (100.0, "cells", 1.0, 1.5))
    assert SM.need_s("x", dict(cells=2)) == pytest.approx(300.0)
    monkeypatch.setattr(SM, "MENU_NEED", None)
    assert SM.need_s("x", dict(cells=2)) is None


def test_the_run_limits_start_after_the_menu():
    B.set_mode("work")
    try:
        B.set_ceiling(100.0, after_s=50.0)
        c = B.clock()
        assert c.ceiling == pytest.approx(50.0 + B.CEILING_FACTOR * 100.0)
    finally:
        B.set_mode("time")


def test_menu_auto_is_read_from_the_settings():
    from haslam.joint.cli import _menu_auto
    assert _menu_auto(["stage_modules=auto"]) and _menu_auto(["x=1", 'stages.stage_modules="auto"'])
    assert not _menu_auto(["stage_modules=/some/dir"]) and not _menu_auto(None)


# ---- search.py: the Pareto file after every round ----------------------------------------------------------------

def _stage(job):
    """A staged trial (stands in for search.trial_stage): its number from the work path, a quote."""
    n = int(str(job[3]).rsplit(".w", 1)[1])
    k = job[2]
    return dict(n=n, quote_W=0.01 + 0.001 * (k["margin"] - 1.0) + 1e-4 * n, drc_excess=0,
                resources=dict(area_taken_mm2=10.0 + n, taken_mm2={"F.Cu": 5.0 + n, "B.Cu": 5.0}))


def _judge(args):
    """A judged trial (stands in for search.trial_judge); FAKE_FAIL_FROM: trials from that number on fail."""
    r = dict(args[0])
    if r["n"] >= int(os.environ.get("FAKE_FAIL_FROM", "1000000")):
        raise RuntimeError("the evaluator died")
    r.update(fidelity="full", cost_W=0.02 - 0.0005 * r["n"], emission_u=1.0 + 0.1 * (r["n"] % 3), other_excess=0.0,
             limit_price=0.1 * (r["n"] % 2), limit_u={"overshoot": 0.5}, ports={"port_class": "vin+x/vout-x"})
    return r


@pytest.fixture
def search(tmp_path, monkeypatch):
    pytest.importorskip("optuna")
    monkeypatch.syspath_prepend(str(POWER))
    import search as S
    import p2_stage
    from haslam.board import kicad_file, pcbnew_io
    from haslam.circuit import brief
    from haslam.stage import alone, library

    cell = dict(kind="commutation_cell", id="cell:buck:U1")
    monkeypatch.setenv("HASLAMQ_SCRATCH", str(tmp_path / "scratch"))
    monkeypatch.setattr(S, "CORPUS", tmp_path)
    project = tmp_path / "boards" / "board"
    project.mkdir(parents=True)
    (project / "board.haslam_intent.json").write_text(json.dumps({"knobs": {"stage": {"via_in_pad": "allow"}}}))
    (tmp_path / "scratch").mkdir()
    monkeypatch.setattr(pcbnew_io, "resave", lambda a, b: Path(b).write_text("(kicad_pcb)\n"))
    monkeypatch.setattr(p2_stage, "set_project", lambda *a: None)
    monkeypatch.setattr(p2_stage, "with_project", lambda *a: None)
    monkeypatch.setattr(p2_stage, "drc_counts", lambda *a: {})
    monkeypatch.setattr(kicad_file, "load", lambda p: object())
    monkeypatch.setattr(brief, "build", lambda b, facts=False: dict(structures=[cell]))
    monkeypatch.setattr(S, "alone_board", lambda src, b, c, work, a: (src, b, c, {}, src, None))
    monkeypatch.setattr(alone, "port_facts", lambda b, c, f: (None, []))
    monkeypatch.setattr(library, "context", lambda b, c: {})
    monkeypatch.setattr(S, "trial_stage", _stage)
    monkeypatch.setattr(S, "trial_judge", _judge)
    return S, tmp_path / "out"


ARGS = ["board", "--context", "free", "--batch", "2", "--oversample", "3", "--library", "0", "--via-in-pad", "allow"]


def test_the_search_writes_its_pareto_file_after_every_round(search, monkeypatch):
    S, out = search
    monkeypatch.setenv("FAKE_FAIL_FROM", "6")          # the second round's evaluations die (the job killed then)
    with pytest.raises(RuntimeError):
        S.main([str(out)] + ARGS + ["--trials", "12"])
    p = json.loads((out / "board.cell_buck_U1.pareto.json").read_text())
    assert p["judged"] == 2 and p["pareto"] and {m["trial"] for m in p["pareto"]} <= set(range(6))
    assert not list(out.glob("*.part"))


def test_a_search_that_ends_has_every_round_in_its_pareto_file(search, monkeypatch):
    S, out = search
    S.main([str(out)] + ARGS + ["--trials", "12", "--workers", "6"])
    p = json.loads((out / "board.cell_buck_U1.pareto.json").read_text())
    assert p["judged"] == 4 and any(m["trial"] >= 6 for m in p["pareto"])


def test_a_cache_it_cannot_write_leaves_the_menu_in_the_work_directory(fake, monkeypatch):
    ro = fake["tmp"] / "ro"
    ro.mkdir()
    ro.chmod(0o555)
    try:
        monkeypatch.setenv("HASLAM_STAGE_CACHE", str(ro / "cache"))
        mods, rep = SM.build(fake["board"], fake["tmp"] / "w", trials=4, log=lambda m: None)
        assert rep["cache_error"] and rep["root"] == str(fake["tmp"] / "w") and rep["modules"]
    finally:
        ro.chmod(0o755)


def test_search_cli_cannot_upgrade_fabrication(search):
    S, out = search
    (S.CORPUS / "boards" / "board" / "board.haslam_intent.json").write_text("{}")
    with pytest.raises(SystemExit) as error:
        S.main([str(out)] + ARGS)
    assert error.value.code == 2


def test_the_run_holds_stages_unless_a_set_replaces_the_default():
    from haslam.joint.cli import with_stage_defaults
    from haslam.joint.stages import STAGE_DEFAULTS
    on = with_stage_defaults(None)
    assert _menu_from(on) == "auto" and len(on) == len(STAGE_DEFAULTS)
    off = with_stage_defaults(["stages.stage_modules=0", "seed=3"])
    assert _menu_from(off) == "0" and off[-2:] == ["stages.stage_modules=0", "seed=3"]
    assert "stage_pick_axes=W,displaced" in off            # the other defaults stay
    from haslam import settings as S
    S.parse(with_stage_defaults(["stage_pick_axes=W"]))     # every default is a key the settings accept


def _menu_from(sets):
    last = None
    for kv in sets:
        k, _, v = kv.partition("=")
        if k.rsplit(".", 1)[-1] == "stage_modules":
            last = v
    return last
