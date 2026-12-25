# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamres.py's tier guard: the CPU estimate from board history and the sprint tier's per-board limit (stdlib only)."""
import json
import sqlite3
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import haslamres as K  # noqa: E402
from test_suites import make_index  # noqa: E402


@pytest.fixture
def store(tmp_path, monkeypatch):
    """A store whose index knows cheap (0.1 CPU-h per run), dear (2 CPU-h) and, by size only, new."""
    make_index(tmp_path / "index.sqlite", [("cheap", "A", 0, "e", 360, 0, True), ("dear", "A", 0, "e", 7200, 0, True)])
    c = sqlite3.connect(tmp_path / "index.sqlite")
    c.executemany("INSERT INTO boards VALUES(?,?,?,?,?,?)", [("cheap", 2, 10, 5, "", ""), ("dear", 4, 300, 90, "", ""),
                                                             ("new", 4, 310, 90, "", "")])
    c.commit()
    c.close()
    monkeypatch.setattr(K, "STORE", tmp_path)
    return tmp_path


def test_sprint_passes_a_small_campaign_and_prints_its_estimate(store, capsys):
    K.tier_guard("sprint", dict(cheap=8), "experiment x")
    assert "experiment x: estimated 0.8 CPU-h (8 method-runs on 1 boards: 1 from board history); tier sprint" in capsys.readouterr().out


def test_sprint_has_no_total_limit_only_the_estimate(store, capsys):
    assert K.tier_guard("sprint", dict(cheap=4001), "experiment x")["cpu_h"] == 400.1
    assert "estimated 400.1 CPU-h" in capsys.readouterr().out


def test_sprint_refuses_a_board_whose_history_is_over_half_a_cpu_hour_in_two_lines(store):
    with pytest.raises(SystemExit) as r:
        K.tier_guard("sprint", dict(cheap=1, dear=1), "experiment x")
    msg = str(r.value).split("\n")
    assert len(msg) == 2 and "1 boards are over (dear 2.0)" in msg[0]
    assert msg[1].startswith("Do this: ") and "sprint-frontier.txt" in msg[1] and "--tier ladder" in msg[1]
    K.tier_guard("sprint", dict(cheap=1, dear=0), "submit x")   # nothing left to run on it
    with pytest.raises(SystemExit, match=r"1 boards are over \(new 2.0\)"):   # no history: priced by its size, and limited by it
        K.tier_guard("sprint", dict(new=1), "experiment x")


def test_ladder_and_canary_lift_the_limits(store, capsys):
    for tier in ("ladder", "canary"):
        K.tier_guard(tier, dict(cheap=1000, dear=50), "experiment x")
    assert "estimated 200.0 CPU-h" in capsys.readouterr().out


def test_no_index_refuses_what_it_cannot_price(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(K, "STORE", tmp_path)
    with pytest.raises(SystemExit) as r:
        K.tier_guard("sprint", dict(dear=100), "experiment x")
    assert "1 boards are over (dear ?)" in str(r.value) and "`haslamres index` builds the index" in str(r.value)
    assert "(100 method-runs on 1 boards: 1 unpriced)" in capsys.readouterr().out
    K.tier_guard("sprint", dict(dear=1), "experiment x", costs=dict(dear=0.2))    # the control's own runs need no index
    K.tier_guard("ladder", dict(dear=100), "experiment x")                        # no limits to check


def test_a_board_whose_jobs_were_killed_is_priced_by_them_not_exempt(store, monkeypatch):
    def killed(b, **run):
        d = store / "boards" / b / "incomplete" / "m.a0.j1"
        d.mkdir(parents=True, exist_ok=True)
        (d / "run.json").write_text(json.dumps(dict(status="killed_timeout", **run)))
    killed("gone", runtime_s=3600)                                          # no CPU recorded: its wall time
    with pytest.raises(SystemExit, match=r"1 boards are over \(gone 1.0\)"):
        K.tier_guard("sprint", dict(gone=1), "experiment x")
    killed("quiet")                                                         # no time at all: unknown counts as over
    with pytest.raises(SystemExit, match=r"1 boards are over \(quiet \?\)"):
        K.tier_guard("sprint", dict(quiet=1), "experiment x")
    killed("short", work=dict(cpu_s=36))                                     # preempted early: at least its size's estimate
    assert K.board_pricer()("short") == (pytest.approx(0.1), "killed")        # the band of cheap (no footprints known)


def _create(monkeypatch, store, **kw):
    monkeypatch.setattr(K, "exp_dir", lambda n: store / "experiments" / n)
    monkeypatch.setattr(K, "main_repo", lambda: str(store))
    monkeypatch.setattr(K, "git", lambda repo, *a: a[-1])
    monkeypatch.setattr(K, "on_remote", lambda repo, c: True)
    monkeypatch.setattr(K, "ensure_harness", lambda *a, **k: None)
    monkeypatch.setattr(K, "ensure_method_code", lambda m: None)
    monkeypatch.setattr(K, "harness_task_spec", lambda c: 11)
    monkeypatch.setattr(K, "kicad_version", lambda: "10.0.7")
    monkeypatch.setattr(K, "evaluators_for", lambda *a: {})
    monkeypatch.setattr(K, "CORPUS", store)
    (store / "manifest.jsonl").write_text("")
    recipe = lambda t: dict(runner=dict(type=t))  # noqa: E731
    meth = dict(m=dict(id="m" * 12, name="m", code={}, recipe=recipe("command")),
                human=dict(id="h" * 12, name="human", code={}, recipe=recipe("reference")))
    meth.update(kw.pop("meth", {}))
    monkeypatch.setattr(K, "find_method", lambda k: meth[k])
    a = dict(name="x", method=["m", "human"], harness="h", haslam="h", boards="cheap,dear", attempts=2, description="",
             reuse_runs=False, env=None, tier="sprint")
    a.update(kw)
    K.cmd_exp_create(type("A", (), a))
    return json.loads((store / "experiments" / a["name"] / "experiment.json").read_text())


def test_exp_create_checks_the_tier_and_records_it(monkeypatch, store, capsys):
    with pytest.raises(SystemExit, match="refused: tier sprint allows 0.5 CPU-h per method-run"):
        _create(monkeypatch, store)
    assert "estimated 4.2 CPU-h (4 method-runs on 2 boards: 2 from board history)" in capsys.readouterr().out   # the human reference is not counted
    assert not (store / "experiments").exists()
    assert _create(monkeypatch, store, boards="cheap")["tier"] == "sprint"
    assert _create(monkeypatch, store, name="y", tier="ladder")["tier"] == "ladder"
    assert "rules" not in _create(monkeypatch, store, name="z", boards="cheap", rules="design")
    assert _create(monkeypatch, store, name="w", boards="cheap", rules="original")["rules"] == "original"


def test_exp_submit_checks_what_is_left_to_run_and_can_change_the_tier(monkeypatch, store):
    e = _create(monkeypatch, store, tier="ladder")
    recipe = dict(runner=dict(type="command"), params={})
    monkeypatch.setattr(K, "find_method", lambda k: dict(id=k, name=k, recipe=recipe))
    monkeypatch.setattr(K, "corpus_rows", lambda: dict(cheap=dict(path="p"), dear=dict(path="p")))
    left = dict(cheap=[("m" * 12, 0)], dear=[("m" * 12, 0), ("m" * 12, 1)])
    monkeypatch.setattr(K, "missing", lambda e, bid: left[bid])
    monkeypatch.setattr(K, "prepare_failed", lambda e, bid: False)
    monkeypatch.setattr(K, "code_dir", lambda c: store / "code")
    exp = store / "experiments" / "x" / "experiment.json"
    exp.write_text(json.dumps({k: v for k, v in e.items() if k != "tier"}))   # an experiment from before the tiers
    a = dict(name="x", only=None, limit=None, redo=False, dry_run=True, tier=None)
    with pytest.raises(SystemExit, match=r"1 boards are over \(dear 2.0\)"):
        K.cmd_exp_submit(type("A", (), a))
    left["dear"] = []                                                        # its runs exist: only the cheap board is left
    K.cmd_exp_submit(type("A", (), a))
    left["dear"] = [("m" * 12, 1)]
    monkeypatch.setattr(K.subprocess, "run", lambda *a, **k: None)
    K.cmd_exp_submit(type("A", (), dict(a, tier="canary", dry_run=False)))
    assert json.loads(exp.read_text())["tier"] == "canary"
    K.cmd_exp_submit(type("A", (), dict(a, prio=5)))                         # the queue priority goes into each job
    jobs = [json.loads(ln) for f in sorted(exp.parent.glob("jobs-*.jsonl")) for ln in f.read_text().splitlines()]
    assert jobs and jobs[-1]["prio"] == 5


def test_exp_submit_from_another_session_changes_nothing_without_override(monkeypatch, store):
    monkeypatch.delenv("HASLAMQ_SESSION", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "session_A")
    _create(monkeypatch, store, tier="ladder", boards="cheap")
    monkeypatch.setattr(K, "find_method", lambda k: dict(id=k, name=k, recipe=dict(runner=dict(type="command"), params={})))
    monkeypatch.setattr(K, "corpus_rows", lambda: dict(cheap=dict(path="p")))
    monkeypatch.setattr(K, "missing", lambda e, bid: [("m" * 12, 0)])
    monkeypatch.setattr(K, "prepare_failed", lambda e, bid: False)
    monkeypatch.setattr(K, "code_dir", lambda c: store / "code")
    monkeypatch.setattr(K.subprocess, "run", lambda *a, **k: None)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "session_B")
    a = dict(name="x", only=None, limit=None, redo=False, dry_run=False, tier=None)
    K.cmd_exp_submit(type("A", (), a))                                       # resuming it as it is: allowed
    with pytest.raises(SystemExit, match="belongs to session session_A"):
        K.cmd_exp_submit(type("A", (), dict(a, tier="canary", cpu_cap=1e9)))
    e = K.load_exp("x")
    assert e["tier"] == "ladder" and "cpu_cap" not in e
    K.cmd_exp_submit(type("A", (), dict(a, tier="canary", cpu_cap=1e9, override_session=True)))
    e = K.load_exp("x")
    assert e["tier"] == "canary" and e["cpu_cap"]["cpu_h"] == 1e9


def test_exp_create_with_reuse_runs_counts_only_the_runs_to_make(monkeypatch, store, capsys):
    stored = [(None, dict(method_id="m" * 12, attempt=0)), (None, dict(method_id="other", attempt=1))]
    monkeypatch.setattr(K, "board_runs", lambda b: stored)
    monkeypatch.setattr(K, "board_dir", lambda b: store)
    (store / "experiments" / "x").mkdir(parents=True)                     # the folder with its PLAN.md is there already
    _create(monkeypatch, store, boards="cheap", reuse_runs=True)
    assert "(1 method-runs on 1 boards" in capsys.readouterr().out      # attempt 0 is stored; attempt 1 is to make


MAIN, FORK = "t" * 40, "f0f0f0f"


def _sprint(monkeypatch, store, plan=True, **kw):
    """cmd_sprint with origin/main at MAIN pinning fork FORK, the store's writers recorded instead of run. The control
    registers as br (bridge), st (staged) or, from --control-method hy, hy2; the first arm as `new`."""
    calls = {}
    fr = f"$HOME/.cache/haslambench/haslam-freerouting-fork-{FORK}/bin/freerouting"
    ctl = dict(br=dict(id="br", name="control bridge", code=dict(haslam=dict(commit=MAIN)),
                       recipe=dict(kind="route", params=dict(timeout_s="3600"), environment=dict(kicad_threads=2),
                                   runner=dict(type="command", template=f"cp numba-default-ttttttt numba; F={fr} haslam route"))),
               st=dict(id="st", name="control staged", code=dict(haslam=dict(commit=MAIN)),
                       recipe=dict(kind="joint-fixed", params={}, environment=dict(kicad_threads=2),
                                   runner=dict(type="command", template="haslam joint"))),
               hy=dict(id="hy", name="stored hybrid", code=dict(haslam=dict(commit="h" * 40)),
                       recipe=dict(kind="route", params=dict(timeout_s="3600", parallel="8"), environment=dict(kicad_threads=2),
                                   runner=dict(type="command", template="cp numba-default-hhhhhhh numba; F=$HOME/.cache/haslambench/"
                                               "haslam-freerouting-fork-37b1a8b/bin/freerouting haslam route --set first_router=tracemaker"))))
    if "control_code" in kw:
        ctl["br"]["code"] = kw.pop("control_code")
    ctl["hy2"] = dict(ctl["hy"], id="hy2")   # the hybrid registered at main
    monkeypatch.setattr(K, "exp_dir", lambda n: store / "experiments" / n)
    monkeypatch.setattr(K, "find_method", lambda k: ctl[k])
    monkeypatch.setattr(K, "main_repo", lambda: "/repo")
    monkeypatch.setattr(K, "main_commit", lambda repo: MAIN)
    forks = kw.pop("forks", {})        # commit -> the fork its bench/freerouting.ref names (default FORK)
    monkeypatch.setattr(K, "fork_pin", lambda repo, c: forks.get(c, FORK))
    on_main = kw.pop("on_main", True)

    def git(repo, *a):
        if a[0] == "merge-base" and not on_main:
            raise K.subprocess.CalledProcessError(1, "git merge-base")
        return "2 files changed, 9 insertions(+), 1 deletion(-)" if a[0] == "diff" else MAIN if a[-1].startswith("MAIN") else "c" * 40
    monkeypatch.setattr(K, "git", git)
    arm_add = kw.pop("method_add", lambda a: calls.setdefault("method", a) and "new")

    def method_add(a):
        if a.description.startswith("control at main"):
            calls["control"] = a
            return "hy2" if "stored hybrid" in a.description else "br" if a.kind == "route" else "st"
        return arm_add(a)
    monkeypatch.setattr(K, "cmd_method_add", method_add)
    monkeypatch.setattr(K, "cmd_exp_create", lambda a: calls.setdefault("create", a))
    monkeypatch.setattr(K, "cmd_exp_submit", lambda a: calls.setdefault("submit", a))
    # the arms' --set keys are checked by the arm's haslam (test_haslamres covers it); none is built here
    monkeypatch.setattr(K, "check_arm_settings", lambda commit, sets: calls.setdefault("settings", (commit, sets)))
    if plan:
        (store / "experiments" / "x").mkdir(parents=True, exist_ok=True)
        (store / "experiments" / "x" / "PLAN.md").write_text("plan\n")
    runs = kw.pop("runs", None)
    monkeypatch.setattr(K, "board_dir", lambda b: store)
    if runs is not None:   # board -> [(method id, attempt, cpu_s)] stored; default: the control ran everywhere
        monkeypatch.setattr(K, "board_runs", lambda b: [(None, dict(method_id=m, attempt=k, work=dict(cpu_s=cpu)))
                                                        for m, k, cpu in runs.get(b, [])])
    else:
        monkeypatch.setattr(K, "board_runs", lambda b: [(None, dict(method_id=m, attempt=k, work=dict(cpu_s=360)))
                                                        for m in ("br", "st") for k in (0, 1)])
    a = dict(name="x", base="bridge", commit="abc", set=None, dry_run=False, arm=None, suite=None,
             attempts=None, skip_over_cap=False, allow_over_cap=None, smoke=None)
    a.update(kw)
    K.cmd_sprint(type("A", (), a))
    return calls


def test_sprint_needs_a_plan(monkeypatch, store):
    with pytest.raises(SystemExit, match=r"no .*PLAN.md.*\nDo this: write it"):
        _sprint(monkeypatch, store, plan=False)


def test_sprint_control_is_main_now_and_the_arm_is_main_plus_the_change(monkeypatch, store, capsys):
    c = _sprint(monkeypatch, store, set=["a.b=1", "c=2"])
    ctl, m, e, s = c["control"], c["method"], c["create"], c["submit"]
    assert ctl.command == K.control_template("bridge", MAIN, FORK) and ctl.kind == "route"
    assert ctl.code == ["haslam=/repo@" + MAIN] and ctl.harness == MAIN and ctl.param == list(K.SPRINT_PARAMS)
    assert ctl.name == f"control bridge single ttttttt fr{FORK}"
    assert m.command == f"cp numba-default-ccccccc numba; F=$HOME/.cache/haslambench/haslam-freerouting-fork-{FORK}/bin/freerouting haslam route --set a.b=1 --set c=2"
    assert m.code == ["haslam=/repo@" + "c" * 40] and m.harness == "c" * 40 and m.param == ["timeout_s=3600"] and m.kind == "route"
    assert e.method == ["br", "new"] and e.reuse_runs and e.tier == "sprint" and e.attempts == 2
    assert e.harness == e.haslam == MAIN                          # prepared and evaluated at main
    assert e.record["control"] == dict(method="br", name="control bridge", main=MAIN, fork=FORK)
    assert e.record["change"] == dict(base=MAIN, commit="c" * 40, diffstat="2 files changed, 9 insertions(+), 1 deletion(-)")
    suites = Path(K.__file__).resolve().parents[2] / "bench" / "suites"
    boards = (suites / "sprint-frontier.txt").read_text().split() + (suites / "sprint-quality.txt").read_text().split()
    assert e.boards.split(",") == boards
    assert s.prio == 5 and s.tier is None and not s.dry_run
    assert "verdict, once the jobs are done:\n  haslamres exp report x\n" in capsys.readouterr().out


def test_sprint_passes_the_rules_choice_to_the_experiment(monkeypatch, store):
    assert _sprint(monkeypatch, store, set=["k=v"])["create"].rules is None        # the designs' own
    assert _sprint(monkeypatch, store, set=["k=v"], rules="original")["create"].rules == "original"


def test_control_template_at_dfbd333_is_the_stored_control_w48_command():
    """Main's control recipe is the former weekly control's: at dfbd333 with fork 37b1a8b it is the command (and so
    the id, 288a499c28d9 / 85993b60a886) of control-w48's methods, whose runs a sprint on that main reuses."""
    kh = "$HOME/.cache/haslambench"
    head = (f"cp -r {kh}/numba-default-dfbd333 numba 2>/dev/null; env HASLAM_BUDGET=work PYTHONHASHSEED=0 HASLAM_WORKERS=1 "
            f"NUMBA_CACHE_DIR=$PWD/numba OMP_NUM_THREADS=1 HASLAM_BRIDGE_FREEROUTING={kh}/haslam-freerouting-fork-37b1a8b/bin/freerouting "
            f"HASLAM_FREEROUTING={kh}/haslam-freerouting-fork-37b1a8b/bin/freerouting {{py:haslam}} ")
    sha = "dfbd333e1d8ec648936555ef3c40ffce5656a0f2"
    assert K.control_template("bridge", sha, "37b1a8b") == head + (
        "-m haslam.route.cli route {input} {output} --seed {attempt} --time $(( {timeout} / 4 ))")
    assert K.control_template("staged", sha, "37b1a8b") == head + (
        "-m haslam.joint.cli run {input} {output} --seed {attempt} --time $(( {timeout} / 4 )) --max-iters 0 --no-modules")


def test_sprint_names_the_arm_code_as_the_control_template_does(monkeypatch, store):
    """A recipe stored before the rename of PR #163 runs {py:kae}: its arm's code is named kae."""
    old = dict(kae=dict(commit=MAIN), harness=dict(commit=MAIN))
    assert _sprint(monkeypatch, store, set=["k=v"], control_code=old)["method"].code == ["kae=/repo@" + "c" * 40]
    assert _sprint(monkeypatch, store, set=["k=v"])["method"].code == ["haslam=/repo@" + "c" * 40]


def test_sprint_params_and_note_go_on_every_arm(monkeypatch, store):
    c = _sprint(monkeypatch, store, set=["k=v"], param=["parallel=8"], note="router on wall clock")
    m = c["method"]
    assert m.param == ["timeout_s=3600", "parallel=8"] and m.description.endswith("; router on wall clock")
    with pytest.raises(SystemExit, match="--param: give K=V"):
        _sprint(monkeypatch, store, set=["k=v"], param=["parallel"])


def test_sprint_staged_takes_the_placing_control_and_refuses_the_control_itself(monkeypatch, store):
    c = _sprint(monkeypatch, store, base="staged", dry_run=True)
    assert c["control"].kind == "joint-fixed" and c["control"].command == K.control_template("staged", MAIN, FORK)
    assert c["method"].kind == "joint-fixed" and c["create"].method == ["st", "new"] and c["submit"].dry_run
    with pytest.raises(SystemExit, match=r"at main \(ttttttt\) without --set the arm is the control itself"):
        _sprint(monkeypatch, store, commit="MAIN")
    assert _sprint(monkeypatch, store, commit="MAIN", set=["k=v"])["method"].command.endswith("haslam route --set k=v")


def test_sprint_arm_runs_the_fork_its_commit_pins_or_fork(monkeypatch, store):
    """A change that moves bench/freerouting.ref runs its fork; the control keeps main's."""
    c = _sprint(monkeypatch, store, forks={"c" * 40: "2a91dc0"})
    assert "haslam-freerouting-fork-2a91dc0/bin" in c["method"].command and FORK not in c["method"].command
    assert c["method"].name == "x bridge ccccccc fr2a91dc0" and FORK in c["control"].command
    c = _sprint(monkeypatch, store, set=["k=v"], fork="abcdef0")
    assert "haslam-freerouting-fork-abcdef0/bin" in c["method"].command and " frabcdef0 " in c["method"].name


def test_control_costs_come_from_the_control_method_own_runs_only(monkeypatch, store):
    runs = {"cheap": [(None, dict(method_id="ctl", attempt=0, work=dict(cpu_s=3600))),
                      (None, dict(method_id="ctl", attempt=1, work=dict(cpu_s=1800))),
                      (None, dict(method_id="ctl", attempt=0, work=dict(cpu_s=99999), repro_of="x")),   # a reproduction
                      (None, dict(method_id="restart", attempt=0, work=dict(cpu_s=50000)))]}            # another recipe
    monkeypatch.setattr(K, "board_dir", lambda b: store if b in runs else store / "none")
    monkeypatch.setattr(K, "board_runs", lambda b: runs.get(b, []))
    assert K.control_costs("ctl", ["cheap", "new"]) == {"cheap": 0.75}


def test_guard_prices_from_the_control_and_falls_back_to_history(store, capsys):
    # dear's history (2 CPU-h, mixed restart runs) is over the limit; its control runs cost 0.2: it passes
    rec = K.tier_guard("sprint", dict(cheap=1, dear=1, new=1), "experiment x", costs=dict(dear=0.2), over_cap="new is the question")
    out = capsys.readouterr().out
    assert "1 from the control's own runs, 1 from board history, 1 by size" in out
    assert rec["over"] == {"new": 2.0} and rec["cpu_h"] == round(0.1 + 0.2 + 2.0, 1)
    with pytest.raises(SystemExit, match=r"1 boards are over \(cheap 0.9\)"):   # the control's cost wins over history
        K.tier_guard("sprint", dict(cheap=1), "experiment x", costs=dict(cheap=0.9))


def test_guard_names_allow_over_cap_and_lifts_the_board_limit_with_a_reason(store, capsys):
    with pytest.raises(SystemExit) as r:
        K.tier_guard("sprint", dict(dear=1), "experiment x")
    assert '--allow-over-cap "REASON"' in str(r.value) and "--skip-over-cap" in str(r.value)
    rec = K.tier_guard("sprint", dict(dear=1), "experiment x", over_cap="the coupling boards are the question")
    assert rec["over"] == {"dear": 2.0} and "lifted for 1 boards (dear 2.00): the coupling boards" in capsys.readouterr().out


def test_an_arm_with_more_threads_than_the_control_is_priced_by_its_cpu_ceiling(monkeypatch, store, capsys):
    rc = lambda **p: dict(runner=dict(type="command"), params=p)  # noqa: E731
    meth = dict(ctl=dict(id="ctl", name="ctl", code={}, recipe=rc(timeout_s="3600")),
                arm=dict(id="arm", name="arm", code={}, recipe=rc(timeout_s="3600", parallel="8")))
    monkeypatch.setattr(K, "control_costs", lambda mid, boards: {"cheap": 0.1})
    _create(monkeypatch, store, method=["ctl", "arm"], boards="cheap", attempts=1, cost_from="ctl", meth=meth)
    assert "estimated 0.9 CPU-h (9 method-runs on 1 boards: 1 from the control's own runs)" in capsys.readouterr().out


def test_exp_create_records_the_suite_cost_source_and_over_cap_reason(monkeypatch, store):
    monkeypatch.setattr(K, "control_costs", lambda mid, boards: {"dear": 0.3} if mid == "ctl" else {})
    e = _create(monkeypatch, store, boards="cheap,dear", cost_from="ctl", suite="mech/x", arms=2,
                record=dict(control_fill=["cheap"]))
    assert (e["suite"], e["cost_from"], e["arms"], e["control_fill"]) == ("mech/x", "ctl", 2, ["cheap"])
    e = _create(monkeypatch, store, name="y", allow_over_cap="needs them")
    assert e["over_cap"] == {"reason": "needs them", "boards": {"dear": 2.0}}


def test_sprint_takes_one_suite_by_name(monkeypatch, store):
    e = _sprint(monkeypatch, store, suite="mech/bga")["create"]
    assert e.suite == "mech/bga" and e.boards.split(",") == K.suite_boards(K.SUITES_DIR / "mech" / "bga.txt")
    assert _sprint(monkeypatch, store, suite="sprint-quality.txt")["create"].suite == "sprint-quality.txt"
    for bad in ("nosuch", "../README.md"):
        with pytest.raises(SystemExit, match="no suite"):
            _sprint(monkeypatch, store, suite=bad)


def test_sprint_runs_the_control_where_it_is_not_stored(monkeypatch, store, capsys):
    boards = K.suite_boards(K.SUITES_DIR / "sprint-quality.txt")
    runs = {b: [("br", 0, 360), ("br", 1, 360)] for b in boards[2:]}
    runs[boards[1]] = [("br", 0, 360)]                                     # seed 1 missing
    c = _sprint(monkeypatch, store, suite="sprint-quality", runs=runs)
    e = c["create"]
    assert e.record["control_fill"] == boards[:2] and e.method[0] == "br" and e.cost_from == "br"
    assert "2 of 80 boards have no stored run of the control 'control bridge' br" in capsys.readouterr().out
    assert _sprint(monkeypatch, store, suite="sprint-quality", runs=runs, attempts=1)["create"].record["control_fill"] == boards[:1]


def test_sprint_reuses_only_runs_of_the_exact_control_method(monkeypatch, store):
    """Runs of the control at an older main (or another fork build, harness or recipe: another method id) are not
    reused: on every board the control runs fresh."""
    boards = K.suite_boards(K.SUITES_DIR / "sprint-quality.txt")
    runs = {b: [("old-main-control", 0, 360), ("old-main-control", 1, 360)] for b in boards}
    runs[boards[0]] += [("br", 0, 360), ("br", 1, 360)]
    e = _sprint(monkeypatch, store, suite="sprint-quality", runs=runs)["create"]
    assert e.record["control_fill"] == boards[1:] and e.reuse_runs and e.method[0] == "br"


def test_sprint_with_two_arms_is_one_campaign(monkeypatch, store):
    added = []
    c = _sprint(monkeypatch, store, set=["c=2"], arm=["t07:place_phys_hinge=0.7", "t10:place_phys_hinge=1.0,b=3"],
                method_add=lambda a: added.append(a) or f"id{len(added)}")
    assert [a.command.split("haslam route")[1] for a in added] == [" --set c=2 --set place_phys_hinge=0.7",
                                                                 " --set c=2 --set place_phys_hinge=1.0 --set b=3"]
    assert added[0].name.startswith("x-t07 bridge ccccccc") and added[1].name.startswith("x-t10 bridge")
    e = c["create"]
    assert e.method == ["br", "id1", "id2"] and e.arms == 2 and e.record["arm_methods"] == {"t07": "id1", "t10": "id2"}
    for bad in (["noset"], ["a:k"], ["a:k=1", "a:k=2"]):
        with pytest.raises(SystemExit, match="--arm"):
            _sprint(monkeypatch, store, arm=bad)


def test_sprint_skips_boards_over_the_cap_or_records_why_they_stay(monkeypatch, store, capsys):
    boards = K.suite_boards(K.SUITES_DIR / "sprint-quality.txt")
    runs = {b: [("br", 0, 360), ("br", 1, 360)] for b in boards}
    runs[boards[0]] = [("br", 0, 3600), ("br", 1, 3600)]                   # 1 CPU-h per run
    e = _sprint(monkeypatch, store, suite="sprint-quality", runs=runs, skip_over_cap=True)["create"]
    assert boards[0] not in e.boards.split(",") and e.record["skipped_over_cap"] == {boards[0]: 1.0}
    e = _sprint(monkeypatch, store, suite="sprint-quality", runs=runs, allow_over_cap="needed")["create"]
    assert boards[0] in e.boards.split(",") and e.allow_over_cap == "needed"
    with pytest.raises(K.argparse.ArgumentTypeError, match="needs the reason"):
        K.reason_arg(" ")


def test_sprint_smoke_submits_two_cheap_boards_one_of_them_a_control_fill(monkeypatch, store, capsys):
    boards = K.suite_boards(K.SUITES_DIR / "sprint-quality.txt")
    runs = {b: [("br", 0, 100 + i), ("br", 1, 100 + i)] for i, b in enumerate(boards[1:])}
    s = _sprint(monkeypatch, store, suite="sprint-quality", runs=runs, smoke=2)["submit"]
    assert s.only == f"{boards[0]},{boards[1]}" and s.prio == 5
    assert f"the rest: haslamres exp submit x --prio 5" in capsys.readouterr().out


def test_sprint_control_method_runs_a_stored_recipe_at_main(monkeypatch, store):
    """The BGA baseline: the stored TraceMaker hybrid's recipe, run at main (its haslam, numba cache and fork build),
    is the control; the arm is that recipe at the commit."""
    c = _sprint(monkeypatch, store, set=["k=v"], control_method="hy", runs={})
    ctl = c["control"]
    assert ctl.code == ["haslam=/repo@" + MAIN] and ctl.harness == MAIN and "parallel=8" in ctl.param
    assert ctl.command == ("cp numba-default-ttttttt numba; F=$HOME/.cache/haslambench/"
                           f"haslam-freerouting-fork-{FORK}/bin/freerouting haslam route --set first_router=tracemaker")
    assert c["create"].method == ["hy2", "new"] and c["create"].record["control_fill"]
    assert c["method"].command.startswith("cp numba-default-ccccccc numba;")
    assert c["method"].command.endswith("haslam route --set first_router=tracemaker --set k=v")
    with pytest.raises(SystemExit, match="not --base staged"):
        _sprint(monkeypatch, store, base="staged", set=["k=v"], control_method="hy")


def test_sprint_refuses_an_arm_not_built_on_main_unless_told_why(monkeypatch, store):
    with pytest.raises(SystemExit, match=r"refused: c{7} is not built on main \(t{7}, origin/main now\).*\nDo this: merge origin/main"):
        _sprint(monkeypatch, store, set=["k=v"], on_main=False)
    ch = _sprint(monkeypatch, store, set=["k=v"], on_main=False, allow_off_main="needs the fix of PR 200")["create"].record["change"]
    assert ch == dict(base=MAIN, commit="c" * 40, diffstat="2 files changed, 9 insertions(+), 1 deletion(-)",
                      off_main="needs the fix of PR 200")
    assert "off_main" not in _sprint(monkeypatch, store, set=["k=v"])["create"].record["change"]   # on main: the diffstat only


def test_main_commit_and_fork_pin_read_origin_main(tmp_path):
    """main_commit fetches origin's main (not a stale local ref); fork_pin reads bench/freerouting.ref at a commit."""
    def g(*a, cwd):
        return K.subprocess.run(["git", "-c", "gc.auto=0", "-c", "user.name=t", "-c", "user.email=t@t", *a], cwd=cwd,
                                check=True, capture_output=True, text=True).stdout.strip()
    up, here = tmp_path / "up", tmp_path / "here"
    up.mkdir()
    g("init", "-q", "-b", "main", cwd=up)
    (up / "bench").mkdir()
    (up / "bench" / "freerouting.ref").write_text("# the fork\n\n37b1a8b  # pinned\n")
    g("add", ".", cwd=up), g("commit", "-qm", "one", cwd=up)
    g("clone", "-q", str(up), str(here), cwd=tmp_path)
    (up / "bench" / "freerouting.ref").write_text("2a91dc0\n")
    g("commit", "-qam", "two", cwd=up)
    head = g("rev-parse", "HEAD", cwd=up)
    assert K.main_commit(str(here)) == head                       # the clone's own origin/main was one commit behind
    assert K.fork_pin(str(here), head) == "2a91dc0" and K.fork_pin(str(here), head + "~1") == "37b1a8b"
    (up / "bench" / "freerouting.ref").unlink()
    g("commit", "-qam", "three", cwd=up)
    with pytest.raises(SystemExit, match="no bench/freerouting.ref"):
        K.fork_pin(str(here), K.main_commit(str(here)))


def test_lifted_tiers_are_recorded_with_the_session_and_a_cap_is_the_session_s_own(monkeypatch, store, capsys):
    monkeypatch.delenv("HASLAMQ_SESSION", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "session_A")
    e = _create(monkeypatch, store, tier="ladder")
    assert [(o["what"], o["session"]) for o in e["overrides"]] == [("tier ladder", "session_A")]
    assert "that it passed sprint first is not checked" in capsys.readouterr().out
    e = _create(monkeypatch, store, name="y", boards="cheap")
    assert "overrides" not in e
    monkeypatch.setattr(K, "find_method", lambda k: dict(id=k, name=k, recipe=dict(runner=dict(type="command"), params={})))
    monkeypatch.setattr(K, "corpus_rows", lambda: dict(cheap=dict(path="p")))
    monkeypatch.setattr(K, "missing", lambda e, bid: [("m" * 12, 0)])
    monkeypatch.setattr(K, "prepare_failed", lambda e, bid: False)
    monkeypatch.setattr(K, "code_dir", lambda c: store / "code")
    monkeypatch.setattr(K.subprocess, "run", lambda *a, **k: None)
    a = dict(name="y", only=None, limit=None, redo=False, dry_run=False, tier=None)
    K.cmd_exp_submit(type("A", (), a))
    assert "cpu_cap" not in K.load_exp("y")                                  # no cap unless the session gives one
    K.cmd_exp_submit(type("A", (), dict(a, cpu_cap=100)))                    # the session's own budget: no override
    assert "overrides" not in K.load_exp("y") and K.load_exp("y")["cpu_cap"]["cpu_h"] == 100
    K.cmd_exp_submit(type("A", (), dict(a, tier="canary")))
    e = K.load_exp("y")
    assert [(o["what"], o["session"]) for o in e["overrides"]] == [("tier canary", "session_A")] and e["cpu_cap"]["cpu_h"] == 100


def test_method_add_on_the_command_line_exits_0(tmp_path, monkeypatch):
    """cmd_method_add returns the method id (for sprint); `haslamres method add` must still exit 0, or a script
    registering several methods (set -e) stops after its first."""
    monkeypatch.setattr(K, "cmd_method_add", lambda a: "0123456789ab")
    monkeypatch.setattr(sys, "argv", ["haslamres", "method", "add", "x", "--kind", "route", "--command", "true {input} {output}"])
    with pytest.raises(SystemExit) as r:
        K.main()
    assert r.value.code in (0, None)
