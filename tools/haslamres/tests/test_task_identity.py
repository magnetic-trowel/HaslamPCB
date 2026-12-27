# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A task's identity has one source (haslamres.task_recipe): the id an experiment looks for its runs under is the id the
job's preparation stores them under, for every kind of corpus row; exp submit refuses to queue a job whose tasks would
not be the experiment's, and a job whose prepared task is not the experiment's stops before it runs anything.

Earlier, the recipe was built in more than one place and the copies drifted: exp_task_id left out the corpus's
dru_fix, so on such a board a job ran 30 minutes, stored its runs under one id, the experiment looked under another, the
job failed as lost and the queue ran it again, with the same result."""
import ast
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import haslamres  # noqa: E402

SRC = Path(haslamres.__file__)
# the functions that may call ident(): each names one kind of thing (a method, an evaluator, a task); a task id is
# ident(task_recipe(...)) in task_id_of alone
IDENT_CALLERS = {"cmd_method_add", "evaluators_for", "mfg_evaluator", "task_id_of"}
RECIPE_KEYS = {"board_sha256", "dru_fix", "pintypes", "design_rules", "constraint_override"}


def recipe_constructions(source):
    """[(function, line, what)] of the places in `source` that build a task recipe or hash something with ident()
    outside the functions allowed to: a dict literal or dict(...) with a board_sha256 key, a recipe key
    (RECIPE_KEYS) stored into a subscript, an ident() call outside IDENT_CALLERS."""
    out = []

    def walk(node, fn):
        for ch in ast.iter_child_nodes(node):
            walk(ch, ch.name if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)) else fn)
        if fn == "task_recipe":
            return
        if isinstance(node, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "board_sha256" for k in node.keys):
            out.append((fn, node.lineno, "dict literal with board_sha256"))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if node.func.id == "dict" and any(k.arg == "board_sha256" for k in node.keywords):
                out.append((fn, node.lineno, "dict(board_sha256=...)"))
            if node.func.id == "ident" and fn not in IDENT_CALLERS:
                out.append((fn, node.lineno, "ident() call"))
        if isinstance(node, (ast.Assign, ast.AugAssign)):
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                if isinstance(t, ast.Subscript) and isinstance(t.slice, ast.Constant) and t.slice.value in RECIPE_KEYS:
                    out.append((fn, node.lineno, f"[{t.slice.value!r}] = ..."))
    walk(ast.parse(source), "<module>")
    return out


def test_only_task_recipe_builds_a_task_recipe():
    """Any second construction of a task recipe (or a task id hashed outside task_id_of) is the drift this guards
    against: build it with task_recipe / task_id instead. A new kind of id (ident() in a new function) is added to
    IDENT_CALLERS on purpose."""
    assert recipe_constructions(SRC.read_text()) == []
    assert not hasattr(haslamres, "task_recipe_of")


def test_the_guard_finds_a_second_recipe():
    """The scan sees what exp_task_id did before it was made to share the job's recipe: its own recipe dict."""
    drift = '''
def exp_task_id(e, bid, kind):
    return ident(dict(board_sha256=sha, task_spec=spec, kind=kind, kicad=e["kicad"]))

def _job_group(record, row, kind, kicad):
    task_recipe = {"board_sha256": record["pcb_sha256"], "kind": kind}
    task_recipe["dru_fix"] = row["dru_fix"]["sha256_after"]
    return ident(task_recipe)
'''
    got = {(fn, what) for fn, _, what in recipe_constructions(drift)}
    assert got == {("exp_task_id", "ident() call"), ("exp_task_id", "dict(board_sha256=...)"),
                   ("_job_group", "dict literal with board_sha256"), ("_job_group", "['dru_fix'] = ..."),
                   ("_job_group", "ident() call")}


# ------------------------------------------------------------------ the experiment's id is the job's id
ROWS = {
    "plain": dict(),
    "dru_fix": dict(dru_fix=dict(sha256_after="d" * 64)),
    "dru_removed": dict(dru_fix=dict(sha256_after=None)),
    "override": dict(),
    "dru_fix+override": dict(dru_fix=dict(sha256_after="d" * 64)),
    "facts": dict(),
    "facts+original": dict(),
}
KINDS = ("route", "joint-fixed")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A corpus board, a harness of task spec 12, a store; the job's preparation faked (a task.json with the board's
    sha256 and that spec) and every step after storing the tasks a no-op."""
    corpus, code = tmp_path / "corpus", tmp_path / "code"
    (corpus / "boards" / "b1").mkdir(parents=True)
    (corpus / "boards" / "b1" / "board.kicad_pcb").write_text("(kicad_pcb)\n")
    prep = code / "bench" / "src" / "haslambench" / "prepare.py"
    prep.parent.mkdir(parents=True)
    prep.write_text("TASK_SPEC = 12\n")
    sha = haslamres.sha256_file(corpus / "boards" / "b1" / "board.kicad_pcb")
    task = tmp_path / "task"
    task.mkdir()
    (task / "task.json").write_text(json.dumps(dict(pcb_sha256=sha, task_spec=12)))
    ran = []
    for name, v in (("CORPUS", corpus), ("STORE", tmp_path / "store"), ("code_dir", lambda c: code),
                    ("_TASK_SPECS", {}), ("_BOARD_SHAS", {}), ("_OVERRIDE", {}), ("STOP", {}),
                    ("_venv", lambda hc: (tmp_path, tmp_path)), ("_prepare", lambda *a, **k: (task, 0, False, False)),
                    ("apply_override", lambda ov, t, h: dict(changes=[])), ("record_content", lambda *a: None),
                    ("task_content", lambda *a: None), ("store_input_drc", lambda *a: None),
                    ("fill_old_contents", lambda *a: None),
                    ("run_logged", lambda *a, **k: ran.append(a) or (0, False))):
        monkeypatch.setattr(haslamres, name, v)
    return SimpleNamespace(tmp=tmp_path, ran=ran)


def _setup(world, monkeypatch, case):
    row = dict(ROWS[case], path="boards/b1")
    monkeypatch.setattr(haslamres, "corpus_rows", lambda: {"b1": row})
    e = dict(name="x", harness=dict(commit="c" * 40), kicad="10.0.7", attempts=1, methods=[])
    if "override" in case:
        d = haslamres.board_dir("b1") / "overrides"
        d.mkdir(parents=True)
        (d / "fab-min.json").write_text(json.dumps({"changes": [{"rule": "clearance", "value": 0.1}]}))
        e["constraint_overrides"] = "fab-min"
        # as cmd_job: the experiment's change set on this board, applied to the task the job prepares
        haslamres._OVERRIDE.update(haslamres.override_of(e, "b1"), haslam="k" * 40)
    if "facts" in case:   # what a harness of task spec 13 puts into the task: another task than the corpus board alone
        monkeypatch.setattr(haslamres, "_TASK_SPECS", {"c" * 40: 13})
        (world.tmp / "task" / "task.json").write_text(json.dumps(dict(pcb_sha256=haslamres.corpus_board_sha("b1"), task_spec=13)))
        haslamres.board_dir("b1").mkdir(parents=True, exist_ok=True)
        (haslamres.board_dir("b1") / "pintypes.json").write_text("{}")
        (haslamres.board_dir("b1") / "design-rules.json").write_text('{"changes": []}')
        if "original" in case:
            e["rules"] = "original"
    return row, e


def _job(world, row, e, content_only=True, rules=None):
    m = dict(id="abcdef0123456789", name="m", slug="m", code={},
             recipe=dict(kind="joint-fixed", runner=dict(type="command", template="t"), params={}))
    log = world.tmp / "job.log"
    log.write_text("")
    a = SimpleNamespace(method=None, experiment="x", repro=False, content_only=content_only, _rules=rules)
    return haslamres._job_group("b1", row, "c" * 40, "k" * 40, [(m, 0)], None, world.tmp / "ws", {}, log, "10.0.7", a,
                                1.0, e=e)


@pytest.mark.parametrize("case", sorted(ROWS))
def test_the_experiment_looks_for_runs_under_the_id_the_job_stores_them_under(world, monkeypatch, case):
    row, e = _setup(world, monkeypatch, case)
    _job(world, row, None, rules=e.get("rules"))   # the job's preparation alone, without the experiment's check: what it stores tasks under
    stored = {haslamres.read_json(p)["recipe"]["kind"]: p.parent.name
              for p in (haslamres.board_dir("b1") / "tasks").glob("*/task.json")}
    assert stored == {k: haslamres.exp_task_id(e, "b1", k) for k in KINDS}
    recipe = haslamres.task_meta("b1", stored["route"])["recipe"]
    assert ("dru_fix" in recipe) == ("dru" in case) and ("constraint_override" in recipe) == ("override" in case)
    assert len(set(stored.values()) | {haslamres.exp_task_id(dict(e, constraint_overrides=None), "b1", "route")}) == \
        3 - ("override" not in case)   # an override is another task than the board's original one
    assert ("design_rules" in recipe) == ("facts" in case) and (recipe.get("design_rules") == "original") == ("original" in case)
    _job(world, row, e, rules=e.get("rules"))      # and the job's check agrees: nothing to stop for


def test_a_job_whose_task_is_not_the_experiments_stops_before_running(world, monkeypatch):
    """Drift reintroduced (the experiment's side leaves out the corpus row, as before the fix): the job stops after
    preparing, before any method runs or a task is stored, naming both recipes and the differing field."""
    row, e = _setup(world, monkeypatch, "dru_fix")
    real = haslamres._exp_task_args
    monkeypatch.setattr(haslamres, "_exp_task_args", lambda e, bid, kind: (lambda a: a[:2] + ({},) + a[3:])(real(e, bid, kind)))
    with pytest.raises(SystemExit) as x:
        _job(world, row, e, content_only=False)
    assert "task mismatch" in str(x.value.code) and "dru_fix: experiment None, job 'ddd" in str(x.value.code)
    assert world.ran == [] and not (haslamres.board_dir("b1") / "tasks").exists()


def test_a_kicad_other_than_the_experiments_stops_the_job(world, monkeypatch):
    """The host's KiCad changed since the experiment was made: its runs would be on another task, never counted."""
    row, e = _setup(world, monkeypatch, "plain")
    with pytest.raises(SystemExit) as x:
        _job(world, row, dict(e, kicad="10.0.6"), content_only=False)
    assert world.ran == [] and "kicad: experiment '10.0.6', job '10.0.7'" in str(x.value.code)


def test_an_older_harness_prepares_another_task_spec_by_design(world, monkeypatch):
    """A method run with an older harness prepares its tasks with it (prep_harness) and counts through equal content
    (on_task): the task spec is not compared then, every other field is."""
    row, e = _setup(world, monkeypatch, "dru_fix")
    args = ("s" * 64, 11, row, None, "route", "10.0.7")
    monkeypatch.setattr(haslamres, "_BOARD_SHAS", {"b1": "s" * 64})
    monkeypatch.setattr(haslamres, "_TASK_SPECS", {"c" * 40: 12, "o" * 40: 11})
    assert haslamres.task_mismatch(e, "b1", "o" * 40, args) is None
    assert "task_spec: experiment 12, job 11" in haslamres.task_mismatch(e, "b1", "c" * 40, args)
    assert "dru_fix" in haslamres.task_mismatch(e, "b1", "o" * 40, args[:2] + ({},) + args[3:])


# ------------------------------------------------------------------ exp submit checks before queuing
def _method(kind="joint-fixed", harness=None):
    return dict(id="abcdef0123456789", name="m", code=dict(harness=dict(commit=harness)) if harness else {},
                recipe=dict(kind=kind, runner=dict(type="command", template="t"), params={}))


@pytest.mark.parametrize("case", sorted(ROWS))
def test_submit_predicts_the_tasks_the_job_prepares(world, monkeypatch, case):
    """What exp submit predicts for a job (no preparation, no KiCad run) is what the job then prepares and stores."""
    row, e = _setup(world, monkeypatch, case)
    monkeypatch.setattr(haslamres, "kicad_version", lambda: "10.0.7")
    assert haslamres.job_tasks(e, "b1", [_method()]) == {("c" * 40, "route"), ("c" * 40, "joint-fixed")}
    assert haslamres.submit_task_mismatches(e, "b1", [_method()], human=dict(id="h")) == []
    _job(world, row, None, rules=e.get("rules"))
    stored = {p.parent.name for p in (haslamres.board_dir("b1") / "tasks").glob("*/task.json")}
    assert stored == {haslamres.exp_task_id(e, "b1", k) for k in KINDS}


def test_submit_names_board_kind_and_field_of_a_mismatch(world, monkeypatch):
    row, e = _setup(world, monkeypatch, "dru_fix")
    monkeypatch.setattr(haslamres, "kicad_version", lambda: "10.0.8")     # the host's KiCad moved on
    got = haslamres.submit_task_mismatches(e, "b1", [_method()])
    assert len(got) == 2 and all(g.startswith("b1: task mismatch: the job's ") for g in got)
    assert any("joint-fixed task" in g for g in got) and any("route task" in g for g in got)
    assert all("kicad: experiment '10.0.7', job '10.0.8'" in g for g in got)
    monkeypatch.setattr(haslamres, "kicad_version", lambda: None)         # kicad-cli not here: KiCad not compared
    assert haslamres.submit_task_mismatches(e, "b1", [_method()]) == []


def test_exp_submit_refuses_to_queue_anything_on_a_mismatch(world, monkeypatch):
    """exp submit (and --dry-run) checks every board before writing or queuing a job: one board whose task would not be
    the experiment's refuses the whole submit."""
    row, e = _setup(world, monkeypatch, "dru_fix")
    rows = {"b1": row, "b2": dict(path="boards/b1")}
    monkeypatch.setattr(haslamres, "corpus_rows", lambda: rows)
    exp = world.tmp / "store" / "experiments" / "x"
    exp.mkdir(parents=True)
    (exp / "boards.txt").write_text("b1\nb2\n")
    m = _method()
    e = dict(e, methods=[dict(id=m["id"], name="m")], tier="ladder")
    monkeypatch.setattr(haslamres, "load_exp", lambda name: e)
    monkeypatch.setattr(haslamres, "find_method", lambda k: m)
    monkeypatch.setattr(haslamres, "methods", lambda: {})
    monkeypatch.setattr(haslamres, "missing", lambda e, bid: [(m["id"], 0)])
    monkeypatch.setattr(haslamres, "prepare_failed", lambda e, bid: False)
    monkeypatch.setattr(haslamres, "kicad_version", lambda: "10.0.8")
    queued = []
    monkeypatch.setattr(haslamres.subprocess, "run", lambda *a, **k: queued.append(a))
    for dry in (True, False):
        with pytest.raises(SystemExit) as x:
            haslamres.cmd_exp_submit(SimpleNamespace(name="x", only=None, limit=None, redo=False, dry_run=dry,
                                                     tier=None, cpu_cap=None, prio=None))
        msg = str(x.value.code)
        assert msg.startswith("refused: 4 task(s)") and "nothing queued" in msg
        assert "b1: task mismatch" in msg and "b2: task mismatch" in msg and "kicad: experiment '10.0.7', job '10.0.8'" in msg
    assert queued == [] and not list(exp.glob("jobs-*.jsonl"))
