# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslamres.py: which board physics evaluates, how runs are matched to tasks, report means (stdlib only)."""
import json
import os
import sys

import pytest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import haslamres  # noqa: E402


def _touch(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("(kicad_pcb)\n")
    return p


def test_physics_of_a_place_run_reads_the_probes_routed_board(tmp_path):
    """A place task's score/board.kicad_pcb has no copper: physics read every module as missing."""
    unrouted = _touch(tmp_path / "score" / "board.kicad_pcb")
    probe = _touch(tmp_path / "probe" / "score" / "board.kicad_pcb")
    ok = dict(status="ok", probe=dict(status="ok"))
    assert haslamres.routed_board("route", ok, tmp_path) == unrouted
    for kind in ("place", "place-fixed"):
        assert haslamres.routed_board(kind, ok, tmp_path) == probe
        assert haslamres.routed_board(kind, dict(ok, probe=dict(status="adapter_error")), tmp_path) is None
        assert haslamres.routed_board(kind, dict(status="ok"), tmp_path) is None
    assert haslamres.routed_board("route", dict(status="no_output"), tmp_path) is None
    joint = _touch(tmp_path / "j" / "score" / "routing" / "board.kicad_pcb")
    assert haslamres.routed_board("joint", ok, tmp_path / "j") == joint


def test_method_table_means_over_common_boards():
    """DRC errors and physics are also averaged over the boards every method scored."""
    def row(method, board, errors, phys, status="ok"):
        return dict(method=method, board=board, attempt=0, status=status, clean=errors == 0, completion=1.0, unconnected=0,
                    errors=errors, timed_out=False, partial=False, cpu_s=1.0, attempts=1, runtime_s=1.0,
                    physics_vs_human=None, module_ratio_median=None, physics_open_modules=None if phys is None else 1,
                    _modules=None if phys is None else dict(m=dict(u=phys, open_hops=0), gone=dict(u=0.1, open_hops=method == "a")))
    rows = [row("a", "b1", 0, 1.0), row("a", "hard", 10, 9.0),
            row("b", "b1", 2, 3.0), row("b", "hard", None, None, status="no_output")]
    out = haslamres.method_table(rows, ["a", "b"], "t")
    assert "DRC errors / board, 1 common boards" in out[2] and "modules closed in every method measured alike, 1 boards" in out[2]
    cells = {ln.split(" | ")[0].strip("| "): ln.split(" | ") for ln in out[4:6]}
    assert cells["a"][9:11] == ["5.00 (2)", "0.00"] and cells["b"][9:11] == ["2.00 (1)", "2.00"]
    # `gone` is open in a, where it reads low: it is in neither sum, and it counts as open
    assert cells["a"][17:19] == ["1.00 (2)", "1.000"] and cells["b"][17:19] == ["1.00 (1)", "3.000"]


def _r(method, board, attempt, clean, status="ok", unconnected=None):
    return dict(method=method, board=board, attempt=attempt, status=status, clean=clean, completion=1.0 if clean else 0.5,
                unconnected=0 if clean else (unconnected or 3), errors=0, errors_by_type="{}", timed_out=False, partial=False,
                cpu_s=1.0, attempts=1, runtime_s=1.0, physics_total=None, physics_vs_human=None, module_ratio_median=None)


def test_method_table_reports_k_and_cpk_over_attempts():
    rows = [_r("a", "b1", 0, False), _r("a", "b1", 1, True), _r("a", "b2", 0, False), _r("a", "b2", 1, False)]
    out = haslamres.method_table(rows, ["a"], "t")
    cells = out[4].split(" | ")
    assert cells[1:7] == ["2", "2", "0.000", "—", "2", "0.500"]   # boards, ok, cp1, xc, k, cpk


def test_paired_table_tests_cp1_and_cpk_and_lists_flips():
    rows = []
    for i in range(8):
        rows += [_r("base", f"b{i}", 0, False), _r("new", f"b{i}", 0, True)]
    rows += [_r("base", "x", 0, True), _r("new", "x", 0, False, unconnected=7), _r("base", "pending", 0, True)]
    out = "\n".join(haslamres.paired_table(rows, "base", ["base", "new"], {}))
    line = next(ln for ln in out.splitlines() if ln.startswith("| new | 10 |"))
    assert "| 0 / 1 not finished: not_run 1 |" in line      # the board new has not run counts against it, and is counted
    assert "+8 / −2" in line and "no significant difference" in line   # left out, it read +8 / −1, B better
    assert "| new | x | base | 7 |" in out and "| new | pending | base | not_run |" in out


def test_method_cpu_s_ignores_cpu_lost_in_the_sandbox():
    lost = dict(runtime_s=600, method_usage=dict(cpu_s=0.006, processes=1), adapter_meta=dict(sandboxed=True))
    assert haslamres.method_cpu_s(lost) is None
    assert haslamres.method_cpu_s(dict(lost, job_steps=dict(run=dict(cgroup_cpu_s=2400.0)))) == 2400.0
    assert haslamres.method_cpu_s(dict(lost, work=dict(cpu_s=6198.8))) == 6198.8
    fr = dict(runtime_s=600, method_usage=dict(cpu_s=640.0, processes=3), adapter_meta={})
    assert haslamres.method_cpu_s(fr) == 640.0


def test_runs_of_another_task_are_missing_and_not_reported(tmp_path, monkeypatch):
    """A run made on an older board file, task spec or KiCad satisfied missing() and was reported
    beside fresh ones; only runs on the experiment's own task count now."""
    corpus, code = tmp_path / "corpus", tmp_path / "code"
    (corpus / "boards" / "b1").mkdir(parents=True)
    (corpus / "boards" / "b1" / "board.kicad_pcb").write_text("(kicad_pcb)\n")
    prep = code / "bench" / "src" / "haslambench" / "prepare.py"
    prep.parent.mkdir(parents=True)
    prep.write_text("TASK_SPEC = 8\n")
    monkeypatch.setattr(haslamres, "CORPUS", corpus)
    monkeypatch.setattr(haslamres, "corpus_rows", lambda: {"b1": dict(path="boards/b1")})
    monkeypatch.setattr(haslamres, "code_dir", lambda c: code)
    monkeypatch.setattr(haslamres, "_run_kind", lambda r: "route")
    monkeypatch.setattr(haslamres, "_TASK_SPECS", {})
    monkeypatch.setattr(haslamres, "_BOARD_SHAS", {})
    e = dict(name="x", harness=dict(commit="c" * 40), kicad="10.0.7", attempts=1,
             methods=[dict(id="fresh", name="fresh"), dict(id="old", name="old")])
    tid = haslamres.exp_task_id(e, "b1", "route")
    sha = haslamres.sha256_file(corpus / "boards" / "b1" / "board.kicad_pcb")
    assert tid == haslamres.ident(dict(board_sha256=sha, task_spec=8, kind="route", kicad="10.0.7"))
    runs = [(tmp_path / "r1", dict(method_id="fresh", attempt=0, task_id=tid)),
            (tmp_path / "r2", dict(method_id="old", attempt=0, task_id="0" * 12))]
    monkeypatch.setattr(haslamres, "board_runs", lambda bid: runs)
    assert haslamres.missing(e, "b1") == [("old", 0)]
    monkeypatch.setattr(haslamres, "_TASK_SPECS", {e["harness"]["commit"]: None})  # harness code not here: any task
    assert haslamres.missing(e, "b1") == []


def test_the_experiments_task_of_a_board_with_a_repaired_rules_file_is_the_one_its_jobs_prepare(tmp_path, monkeypatch):
    # spec12-main2: a board whose rules file the corpus repaired (dru_fix) got its run stored on the task the job
    # prepared, which names the repair, while the experiment looked for a task without it: the job failed as lost
    corpus, code = tmp_path / "corpus", tmp_path / "code"
    (corpus / "boards" / "b1").mkdir(parents=True)
    (corpus / "boards" / "b1" / "board.kicad_pcb").write_text("(kicad_pcb)\n")
    prep = code / "bench" / "src" / "haslambench" / "prepare.py"
    prep.parent.mkdir(parents=True)
    prep.write_text("TASK_SPEC = 12\n")
    row = dict(path="boards/b1", dru_fix=dict(sha256_after="d" * 64))
    monkeypatch.setattr(haslamres, "CORPUS", corpus)
    monkeypatch.setattr(haslamres, "corpus_rows", lambda: {"b1": row})
    monkeypatch.setattr(haslamres, "code_dir", lambda c: code)
    monkeypatch.setattr(haslamres, "_TASK_SPECS", {})
    monkeypatch.setattr(haslamres, "_BOARD_SHAS", {})
    e = dict(name="x", harness=dict(commit="c" * 40), kicad="10.0.7", attempts=1, methods=[])
    sha = haslamres.sha256_file(corpus / "boards" / "b1" / "board.kicad_pcb")
    prepared = haslamres.task_recipe(sha, 12, row, None, "route", "10.0.7")
    assert prepared["dru_fix"] == "d" * 64
    assert haslamres.exp_task_id(e, "b1", "route") == haslamres.task_id_of(sha, 12, row, None, "route", "10.0.7")


def test_pin_facts_written_into_the_input_make_another_task(tmp_path, monkeypatch):
    # the schematic's pin types reached the physics evaluator and not the method: from task spec 13 on they are in the
    # task, so a run without them counts only where the prepared files are the same (on_task)
    monkeypatch.setattr(haslamres, "STORE", tmp_path)
    monkeypatch.setattr(haslamres, "CORPUS", tmp_path / "corpus")
    d = haslamres.board_dir("b1")
    d.mkdir(parents=True)
    (tmp_path / "corpus" / "b1").mkdir(parents=True)
    (tmp_path / "corpus" / "b1" / "board.kicad_pcb").write_text("(kicad_pcb)")
    row = dict(path="b1")
    ids = lambda spec: haslamres.task_id_of("s", spec, haslamres.task_row("b1", row, spec), None, "route", "10.0.7")
    old, bare = ids(12), ids(13)
    (d / "pintypes.json").write_text('{"refs": {"U1": {"1": {"type": "power_in", "name": "VIN"}}}}')
    assert ids(12) == old and ids(13) != bare
    (d / "pintypes.json").write_text('{"refs": {}}')
    haslamres.link_board_files("b1", row, tmp_path / "src")
    assert sorted(p.name for p in (tmp_path / "src").iterdir()) == ["board.kicad_pcb", "pintypes.json"]


def _rules_store(tmp_path, monkeypatch, imported=True):
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "store")
    monkeypatch.setattr(haslamres, "CORPUS", tmp_path / "corpus")
    c = tmp_path / "corpus" / "b1"
    c.mkdir(parents=True)
    (c / "board.kicad_pcb").write_text("(kicad_pcb)")
    (c / "drc.json").write_text("{}")
    if imported:
        (c / "source.brd").write_text("<eagle/>")
    d = haslamres.board_dir("b1")
    d.mkdir(parents=True)
    return dict(path="b1"), d / "design-rules.json"


def test_the_designs_rules_are_the_tasks_by_default_and_the_original_is_another_task(tmp_path, monkeypatch):
    # an import ran under KiCad's defaults unless an experiment asked for --overrides, which `sprint` cannot
    row, own = _rules_store(tmp_path, monkeypatch)
    tid = lambda spec, rules=None: haslamres.task_id_of("s", spec, haslamres.task_row("b1", row, spec, rules), None, "route", "10.0.7")
    read_from_source = tid(13)
    assert tid(12) == tid(12, "original") and tid(13, "original") != read_from_source
    own.write_text('{"changes": []}')
    recorded = tid(13)
    assert len({read_from_source, recorded, tid(13, "original")}) == 3
    recipe = haslamres.task_recipe("s", 13, haslamres.task_row("b1", row, 13, "original"), None, "route", "10.0.7")
    assert haslamres.task_rules(recipe) == "original" and haslamres.facts_changed("b1", row, recipe) == []
    recipe = haslamres.task_recipe("s", 13, haslamres.task_row("b1", row, 13), None, "route", "10.0.7")
    assert haslamres.task_rules(recipe) is None and haslamres.facts_changed("b1", row, recipe) == []
    own.write_text('{"changes": [], "note": "decided anew"}')
    assert haslamres.facts_changed("b1", row, recipe) == ["design_rules"]


def test_a_kicad_board_without_recorded_rules_is_one_task_either_way(tmp_path, monkeypatch):
    row, _own = _rules_store(tmp_path, monkeypatch, imported=False)
    assert haslamres.task_row("b1", row, 13, "original") == haslamres.task_row("b1", row, 13) == row


def test_the_folder_a_job_prepares_from_holds_the_source_and_the_recorded_rules(tmp_path, monkeypatch):
    import json
    row, own = _rules_store(tmp_path, monkeypatch)
    own.write_text('{"changes": []}')
    ws = tmp_path / "ws"
    haslamres.link_board_files("b1", row, ws / "src" / "b1")
    assert sorted(p.name for p in (ws / "src" / "b1").iterdir()) == ["board.kicad_pcb", "design-rules.json", "source.brd"]
    assert haslamres.rules_workspace(ws, "b1", row, None) == ws      # the job's own rules
    w = haslamres.rules_workspace(ws, "b1", row, "original")
    assert w != ws and json.loads((w / "src" / "b1" / "design-rules.json").read_text()) == dict(rules="original")
    assert own.read_text() == '{"changes": []}'                     # the store is not written through a link
    # two tasks of one board never share a cached preparation
    monkeypatch.setattr(haslamres, "harness_task_spec", lambda c: 13)
    monkeypatch.setattr(haslamres, "kicad_version", lambda: "10.0.7")
    monkeypatch.setenv("HASLAMRES_TASK_CACHE", str(tmp_path / "cache"))
    dirs = {haslamres.task_cache_dir("b1", "h", ["route"], x / "src" / "b1") for x in (ws, w)}
    assert len(dirs) == 2


def test_a_place_run_is_clean_only_if_its_placement_is_legal(tmp_path):
    """Parts left off the outline are no DRC error: a clean probe route did not make an illegal placement clean."""
    import json
    (tmp_path / "evals").mkdir()
    r = dict(method_name="p", method_id="p", run="p.a0", attempt=0, task_id="t", status="ok")
    probe = dict(valid=True, clean=True, completion=1.0, errors=0, unconnected=0)
    for legal in (True, False):
        place = dict(valid=True, legal=legal, outside=0 if legal else 2)
        (tmp_path / "evals" / "drc1.json").write_text(json.dumps(dict(score=place, probe=dict(score=probe))))
        v = haslamres.run_view("b", tmp_path, r, dict(drc="drc1", physics="ph"))
        assert (v["clean"], v["legal"], v["valid"]) == (legal, legal, True)


def test_exp_create_refuses_a_method_prepared_on_another_task_spec(monkeypatch, tmp_path):
    import pytest
    K = haslamres
    specs = {"h9": 9, "h8": 8}
    monkeypatch.setattr(K, "harness_task_spec", lambda c: specs[c])
    monkeypatch.setattr(K, "exp_dir", lambda n: tmp_path / n)
    monkeypatch.setattr(K, "main_repo", lambda: str(tmp_path))
    monkeypatch.setattr(K, "git", lambda repo, *a: a[-1])
    monkeypatch.setattr(K, "on_remote", lambda repo, c: True)
    monkeypatch.setattr(K, "ensure_harness", lambda *a, **k: None)
    monkeypatch.setattr(K, "ensure_method_code", lambda m: None)
    monkeypatch.setattr(K, "corpus_rows", lambda: {"b1": {}})
    meth = {"fr": dict(id="fr0000000000", name="freerouting", code=dict(harness=dict(commit="h8")))}
    monkeypatch.setattr(K, "find_method", lambda k: meth[k])
    a = type("A", (), dict(name="x", method=["fr"], harness="h9", haslam="h9", boards=None, attempts=1, description=""))
    with pytest.raises(SystemExit, match="another task spec"):
        K.cmd_exp_create(a)


def _task_dir(root, board_text="(kicad_pcb)\n", repo="local:/a"):
    """A haslambench tasks/<board> directory with a route input."""
    import json
    t = root / "b1"
    for sub in ("reference", "route/input"):
        (t / sub).mkdir(parents=True, exist_ok=True)
        (t / sub / "board.kicad_pcb").write_text(board_text)
        (t / sub / "drc.json").write_text(json.dumps({"date": str(root)}))  # dated: not content
    rec = dict(id="b1", repo=repo, task_spec=9, pcb_sha256="s", split="A", reference=dict(stats={"pads": 2}),
               tasks=dict(route=dict(input_stats={"tracks": 0})), roundtrip=dict(route=dict(ok=True)))
    (t / "task.json").write_text(json.dumps(rec))
    return t


def test_task_content_covers_inputs_not_paths_or_reports(tmp_path):
    a = haslamres.task_content(_task_dir(tmp_path / "a", repo="local:/a"), "route")
    b = haslamres.task_content(_task_dir(tmp_path / "b", repo="local:/b"), "route")
    c = haslamres.task_content(_task_dir(tmp_path / "c", board_text="(kicad_pcb (uuid x))\n"), "route")
    assert a and a == b and a != c
    assert haslamres.task_content(_task_dir(tmp_path / "d"), "place") is None


def test_task_content_leaves_out_the_scorers_strict_report_cached_beside_the_input(tmp_path):
    # the scorer caches drc-strict.json beside the input at the first score: a task copied after one job scored
    # it must have the content of one copied before (spec12-main: the second job of a board refused its task)
    a = _task_dir(tmp_path / "a")
    before = haslamres.task_content(a, "route")
    (a / "route" / "input" / "drc-strict.json").write_text('{"date": "now"}')
    assert haslamres.task_content(a, "route") == before


def _store(tmp_path, monkeypatch, old_content, new_content):
    """A board with a spec-9 route task (a run of method m on it, prepared by harness h9) and a spec-10
    route task of the same board file and KiCad, each with the recorded content."""
    import json
    monkeypatch.setattr(haslamres, "STORE", tmp_path)
    bd = tmp_path / "boards" / "b1"
    for tid, spec, hc, content in (("old000000000", 9, "h9", old_content), ("new000000000", 10, "h10", new_content)):
        (bd / "tasks" / tid).mkdir(parents=True)
        (bd / "tasks" / tid / "task.json").write_text(json.dumps(dict(
            id=tid, prepared_by=hc, recipe=dict(board_sha256="s", task_spec=spec, kind="route", kicad="10.0.7"))))
        (bd / "tasks" / tid / "content.json").write_text(json.dumps({hc: content}))
    (bd / "runs" / "m.a0").mkdir(parents=True)
    (bd / "runs" / "m.a0" / "run.json").write_text(json.dumps(dict(
        run="m.a0", method_id="m", attempt=0, task_id="old000000000", harness_commit="h9")))


def test_a_run_on_a_task_of_equal_content_is_reused(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "v1:same", "v1:same")
    d, r = haslamres.find_run("b1", "m", 0, "new000000000")
    assert r is not None and r["task_id"] == "old000000000"


def test_a_run_on_a_task_of_other_content_is_not_reused(tmp_path, monkeypatch):
    _store(tmp_path, monkeypatch, "v1:random-uuids", "v1:seeded")
    assert haslamres.find_run("b1", "m", 0, "new000000000") == (None, None)
    assert haslamres.find_run("b1", "m", 0, "old000000000")[1] is not None  # still on its own task


def test_the_human_is_scored_again_on_a_task_of_new_content(tmp_path, monkeypatch):
    """A job added the human reference only when the board had no human run at all, so after a task spec
    whose inputs changed (spec 12 stripped the human's pours) the old run blocked a fresh one and the
    experiment's human stayed unscored on its task. Now the experiment's route task decides."""
    human = dict(id="m", name="human")
    monkeypatch.setattr(haslamres, "exp_task_id", lambda e, bid, kind: "new000000000")
    _store(tmp_path, monkeypatch, "v1:with-pours", "v1:stripped")
    assert haslamres.human_missing({}, "b1", human)          # an old run exists, but on other content
    _store(tmp_path / "eq", monkeypatch, "v1:same", "v1:same")
    assert not haslamres.human_missing({}, "b1", human)      # equal content: the old run counts


def test_content_of_another_harness_or_board_file_is_not_an_alias(tmp_path, monkeypatch):
    import json
    _store(tmp_path, monkeypatch, "v1:same", "v1:same")
    old = tmp_path / "boards" / "b1" / "tasks" / "old000000000"
    # the content recorded for the old task came from a harness that did not make the run
    (old / "content.json").write_text(json.dumps({"h9-other": "v1:same"}))
    assert haslamres.find_run("b1", "m", 0, "new000000000") == (None, None)
    (old / "content.json").write_text(json.dumps({"h9": "v1:same"}))
    tj = json.loads((old / "task.json").read_text())
    tj["recipe"]["board_sha256"] = "t"  # another board file
    (old / "task.json").write_text(json.dumps(tj))
    assert haslamres.find_run("b1", "m", 0, "new000000000") == (None, None)


def test_older_spec_methods_prepare_with_the_experiments_harness_from_spec_10(monkeypatch):
    specs = {"h8": 8, "h9": 9, "h10": 10, "h10b": 10}
    monkeypatch.setattr(haslamres, "harness_task_spec", lambda c: specs.get(c))
    assert haslamres.prep_harness("h9", "h10") == "h10"
    assert haslamres.prep_harness("h10b", "h10") == "h10b"
    assert haslamres.prep_harness("h8", "h9") == "h8"  # before spec 10 a method keeps its own tasks
    assert haslamres.prep_harness("h9", "unknown") == "h9"


def _human_store(tmp_path, monkeypatch, evals):
    """A board whose human run on task t1 has these evaluations ({evaluator: errors_by_type or None}, in age order)."""
    run = tmp_path / "human.a0"
    (run / "evals").mkdir(parents=True)
    for i, (ev, types) in enumerate(evals.items()):
        haslamres.write_json(run / "evals" / f"{ev}.json", dict(evaluator=ev, at=f"2026-11-0{i + 1}T00:00:00+00:00",
                                                             score=dict(errors_by_type=types) if types is not None else None))
    monkeypatch.setattr(haslamres, "board_runs", lambda bid: [(run, dict(method_id="h", attempt=0, task_id="t1"))])
    monkeypatch.setattr(haslamres, "on_task", lambda bid, r, tid: tid == r["task_id"])
    return dict(id="h")


def _drc_records(base, types):
    bugs = haslamres.Bugs("b1")
    haslamres._drc_bugs(bugs, "m", types, base)
    return bugs.items


def test_drc_bugs_without_the_experiments_human_eval_use_the_newest_and_say_so(tmp_path, monkeypatch):
    """baseline-2611b: no human eval under its evaluator read as an empty human layout, so every
    method error was reported as beyond the human layout's 0."""
    human = _human_store(tmp_path, monkeypatch, {"zz-old": dict(drill_out_of_range=9), "aa-new": dict(drill_out_of_range=4)})
    base = haslamres.human_drc_baseline("b1", human, "t1", "exp-eval")
    assert (base["source"], base["evaluator"]) == ("fallback", "aa-new")  # newest by time, not by file name
    assert _drc_records(base, dict(drill_out_of_range=4)) == []
    [rec] = _drc_records(base, dict(drill_out_of_range=6))
    assert rec["count"] == 2 and rec["signature"] == "m:drc:drill_out_of_range:human-fallback"
    assert "beyond the human layout's 4" in rec["detail"] and "aa-new" in rec["detail"]
    assert rec["human_baseline"] == dict(source="fallback", evaluator="aa-new")


def test_drc_bugs_against_the_experiments_own_human_eval_keep_their_signature(tmp_path, monkeypatch):
    human = _human_store(tmp_path, monkeypatch, {"exp-eval": dict(clearance=1), "newer": dict(clearance=7)})
    base = haslamres.human_drc_baseline("b1", human, "t1", "exp-eval")
    assert base["source"] == "exact" and base["types"] == dict(clearance=1)
    [rec] = _drc_records(base, dict(clearance=3))
    assert rec["signature"] == "m:drc:clearance" and rec["detail"] == "2 clearance error(s) beyond the human layout's 1"


def test_a_clean_human_eval_is_a_real_zero_and_another_task_is_a_fallback(tmp_path, monkeypatch):
    human = _human_store(tmp_path, monkeypatch, {"exp-eval": {}})
    assert haslamres.human_drc_baseline("b1", human, "t1", "exp-eval")["source"] == "exact"
    base = haslamres.human_drc_baseline("b1", human, "other-task", "exp-eval")
    assert base["source"] == "fallback" and base["evaluator"] == "exp-eval"
    assert "on another task" in _drc_records(base, dict(clearance=1))[0]["detail"]


def test_no_scored_human_run_is_no_baseline_and_not_zero(tmp_path, monkeypatch):
    human = _human_store(tmp_path, monkeypatch, {"exp-eval": None})
    base = haslamres.human_drc_baseline("b1", human, "t1", "exp-eval")
    assert base["source"] == "none"
    [rec] = _drc_records(base, dict(clearance=3))
    assert rec["count"] == 3 and rec["signature"] == "m:drc:clearance:no-human-baseline"
    assert "no human baseline" in rec["detail"] and "beyond" not in rec["detail"]
    monkeypatch.setattr(haslamres, "board_runs", lambda bid: [])
    assert haslamres.human_drc_baseline("b1", human, "t1", "e")["source"] == "none"
    assert haslamres.human_drc_baseline("b1", None, "t1", "e")["source"] == "none"


def test_exp_rows_rebases_stored_drc_records_without_writing_them(tmp_path, monkeypatch):
    """Reports are made from each run's bugs.json, which holds what its job knew; they must not
    repeat a stale comparison, and a report must not rewrite those files."""
    store = tmp_path / "s"
    monkeypatch.setattr(haslamres, "STORE", store)
    human = dict(id="h", name="human", recipe=dict(runner=dict(type="reference")))
    monkeypatch.setattr(haslamres, "methods", lambda: {"h": human})
    e = dict(name="x", harness=dict(commit="c" * 40), evaluators=dict(drc="exp", physics="p"), attempts=1, methods=[dict(id="m", name="meth")])
    haslamres.exp_dir("x").mkdir(parents=True)
    (haslamres.exp_dir("x") / "boards.txt").write_text("b1\n")
    hd, md = haslamres.board_dir("b1") / "runs" / "h", haslamres.board_dir("b1") / "runs" / "m"
    haslamres.write_json(hd / "evals" / "old.json", dict(at="2026-11-01", score=dict(errors_by_type=dict(drill=4))))
    haslamres.write_json(md / "evals" / "exp.json", dict(at="2026-11-02", score=dict(errors_by_type=dict(drill=4, track=1))))
    stale = [dict(board="b1", method="meth", category="drc", signature="meth:drc:drill", detail="4 drill error(s) beyond the human layout's 0",
                  drc_type="drill", count=4, evidence=[]),
             dict(board="b1", method="meth", category="over_time", signature="meth:over_time", detail="slow", evidence=[])]
    haslamres.write_json(md / "bugs.json", stale)
    before = (md / "bugs.json").read_bytes()
    runs = dict(h=(hd, dict(method_id="h", attempt=0, task_id="t")), m=(md, dict(method_id="m", attempt=0, task_id="t")))
    monkeypatch.setattr(haslamres, "find_run", lambda b, mid, att=0, tid=None: runs[mid] if att == 0 else (None, None))
    monkeypatch.setattr(haslamres, "exp_task_id", lambda *a: "t")
    monkeypatch.setattr(haslamres, "_run_kind", lambda r: "route")
    monkeypatch.setattr(haslamres, "human_physics", lambda *a: None)
    monkeypatch.setattr(haslamres, "run_view", lambda *a, **k: dict(board="b1"))
    _, bugs, _ = haslamres.exp_rows(e)
    assert sorted(b["signature"] for b in bugs) == ["meth:drc:track:human-fallback", "meth:over_time"]
    assert (md / "bugs.json").read_bytes() == before


def test_restart_reports_are_kept_with_the_run(tmp_path):
    """J13: the kept attempt's report survives the deleted work directory; haslambench keeps it as an artifact."""
    art, tmp = tmp_path / "artifacts", tmp_path / "run"
    art.mkdir()
    tmp.mkdir()
    (art / "summary.json").write_text('{"attempt_log": []}')
    (art / "report.json").write_text('{"iterations": []}')
    haslamres._keep_restart_files(art, tmp)
    assert (tmp / "restarts.json").read_text() == '{"attempt_log": []}'
    assert (tmp / "restart-report.json").read_text() == '{"iterations": []}'
    assert not (tmp / "restart-report-origin.json").exists()


def _rebuild_boards():
    import importlib.util
    spec = importlib.util.spec_from_file_location("rebuild_boards", Path(__file__).resolve().parent.parent / "rebuild_boards.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_rebuild_call_matches_the_harness_scorers_signature():
    rb = _rebuild_boards()

    class New:
        @staticmethod
        def _rebuild(op, out, inp, rules, work, ref=None, flags=()):
            return flags

    class Old:
        @staticmethod
        def _rebuild(op, out, inp, rules, work, ref=None):
            return "no flags"
    assert rb.rebuild_call(New, "transplant-routing", 1, 2, 3, 4, 5) == ("--zones",)
    assert rb.rebuild_call(Old, "transplant-routing", 1, 2, 3, 4, 5) == "no flags"


def test_rephysics_job_fails_when_no_run_could_be_rebuilt(tmp_path, monkeypatch, capsys):
    """A rephysics job whose every rebuild failed exited 0 with 0 evaluations (a harness venv without _rebuild(flags=)):
    the queue saw it done, nothing was measured."""
    import json
    d = tmp_path / "runs" / "r1"
    d.mkdir(parents=True)
    r = dict(run="r1", harness_commit="h" * 40, task_id="t", attempt=0, method_id="m")
    monkeypatch.setattr(haslamres, "corpus_rows", lambda: {"b1": dict(path="boards/b1")})
    monkeypatch.setattr(haslamres, "CORPUS", tmp_path / "corpus")
    (tmp_path / "corpus" / "boards" / "b1").mkdir(parents=True)
    monkeypatch.setattr(haslamres, "evaluators_for", lambda h, k, kc: dict(physics="pid"))
    monkeypatch.setattr(haslamres, "kicad_version", lambda: "10.0.7")
    monkeypatch.setattr(haslamres, "_rephysics_todo", lambda bid, mids, pid: [(d, r)])
    monkeypatch.setattr(haslamres, "board_size_mb", lambda row: 1.0)
    monkeypatch.setattr(haslamres, "env_sh", dict)
    monkeypatch.setattr(haslamres, "code_dir", lambda c: tmp_path / "code")
    monkeypatch.setattr(haslamres, "board_dir", lambda bid: tmp_path)
    monkeypatch.setattr(haslamres, "_run_kind", lambda r: "route")
    monkeypatch.setenv("HASLAMQ_SCRATCH", str(tmp_path))

    def fake_run(cmd, log, env, timeout):
        out = Path(cmd[cmd.index("--out") + 1])
        out.write_text(json.dumps(dict(input="i", board_sha256=None, runs=dict(
            r1=dict(error="TypeError: _rebuild() got an unexpected keyword argument 'flags'")))))
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", fake_run)
    a = type("A", (), dict(board="b1", harness="h" * 40, haslam="k" * 40, methods="m"))()
    assert haslamres.cmd_rephysics_job(a) == 1
    out = capsys.readouterr().out
    assert "0 physics evaluation(s)" in out and "unexpected keyword" in out and "no run could be rebuilt" in out



def test_rebuild_boards_measures_a_reference_run_on_the_reference_it_rebuilt(tmp_path, monkeypatch):
    """--reference-run: the human layout's output is the reference rebuilt from the board here, not a stored file."""
    import json
    import types
    rb = _rebuild_boards()
    seen = []

    def run_ops(op, src, dst):
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_text(f"{op} of {Path(src).name}\n")

    def _rebuild(op, src, onto, rules, work, ref, flags=()):
        seen.append((op, Path(src).read_text()))
        Path(work).mkdir(parents=True, exist_ok=True)
        return Path(work) / "board.kicad_pcb", dict(loadable=True)

    board = _touch(tmp_path / "corpus" / "b1" / "board.kicad_pcb")
    mods = dict(prepare=types.SimpleNamespace(TASK_SPEC=11), score=types.SimpleNamespace(_rebuild=_rebuild),
                tools=types.SimpleNamespace(run_ops=run_ops),
                boardfiles=types.SimpleNamespace(STEM="board", board_path=lambda d: Path(d) / "board.kicad_pcb",
                                                 install_rules=lambda ref, inp: None),
                cli=types.SimpleNamespace(_local_boards=lambda root, glob, ids: [(None, dict(kicad_pcb=board, pcb_sha256="s"))]))
    pkg = types.ModuleType("haslambench")
    for k, v in mods.items():
        setattr(pkg, k, v)
        monkeypatch.setitem(sys.modules, f"haslambench.{k}", v)
    monkeypatch.setitem(sys.modules, "haslambench", pkg)
    out = tmp_path / "man.json"
    monkeypatch.setattr(sys, "argv", ["rebuild_boards.py", "--board-dir", str(board.parent), "--work", str(tmp_path / "w"),
                                      "--reference-run", "human-reference", "--out", str(out)])
    assert rb.main() == 0
    man = json.loads(out.read_text())
    assert list(man["runs"]) == ["human-reference"] and man["runs"]["human-reference"]["board"]
    assert seen == [("transplant-routing", "convert of board.kicad_pcb\n")]   # the reference just rebuilt


def _remeasure_env(tmp_path, monkeypatch, runs):
    """A board b1 with runs [(name, method id, harness)] in tmp_path/runs; method "h" is the human reference."""
    import json
    monkeypatch.setattr(haslamres, "corpus_rows", lambda: {"b1": dict(path="b1")})
    monkeypatch.setattr(haslamres, "kicad_version", lambda: "10.0.7")
    monkeypatch.setattr(haslamres, "board_size_mb", lambda row: 1.0)
    monkeypatch.setattr(haslamres, "env_sh", dict)
    monkeypatch.setattr(haslamres, "code_dir", lambda c: tmp_path / "code" / c[:8])
    monkeypatch.setattr(haslamres, "board_dir", lambda bid: tmp_path)
    monkeypatch.setattr(haslamres, "CORPUS", tmp_path / "corpus")
    monkeypatch.setattr(haslamres, "_run_kind", lambda r: "route")
    monkeypatch.setattr(haslamres, "methods", lambda: {"h": dict(recipe=dict(runner=dict(type="reference"))),
                                                       "m": dict(recipe=dict(runner=dict(type="command")))})
    monkeypatch.setattr(haslamres, "_REFERENCE_IDS", set())
    monkeypatch.setenv("HASLAMQ_SCRATCH", str(tmp_path / "ws"))
    (tmp_path / "ws").mkdir()
    (tmp_path / "corpus" / "b1").mkdir(parents=True)
    (tmp_path / "tasks" / "old").mkdir(parents=True)
    (tmp_path / "tasks" / "old" / "task.json").write_text(json.dumps(dict(recipe=dict(board_sha256="sha"))))
    todo = []
    for name, mid, hc in runs:
        d = tmp_path / "runs" / name
        (d / "evals").mkdir(parents=True)
        todo.append((d, dict(run=name, method_id=mid, harness_commit=hc * 40, task_id="old", attempt=0, status="ok")))
    return todo


def test_rephysics_job_rebuilds_the_human_layout_with_its_own_harness(tmp_path, monkeypatch):
    """The human runs were rebuilt by their registration harness (pre-rename 99761c5e, no venv): the job failed."""
    import json
    todo = _remeasure_env(tmp_path, monkeypatch, [("human.a0", "h", "9"), ("human.a0.t1", "h", "4"), ("m.a0", "m", "d")])
    monkeypatch.setattr(haslamres, "evaluators_for", lambda h, k, kc: dict(physics="pid"))
    monkeypatch.setattr(haslamres, "_rephysics_todo", lambda bid, mids, pid: todo)
    calls = []

    def fake_run(cmd, log, env, timeout):
        cmd = [str(x) for x in cmd]
        out = Path(cmd[cmd.index("--out") + 1])
        if cmd[1].endswith("rebuild_boards.py"):
            calls.append(cmd)
            names = [x.split("=")[0] for i, x in enumerate(cmd) if cmd[i - 1] == "--run"]
            names += [x for i, x in enumerate(cmd) if cmd[i - 1] == "--reference-run"]
            out.write_text(json.dumps(dict(input="in", board_sha256="sha", runs={n: dict(board=f"/{n}") for n in names})))
        else:
            names = [x.split("=")[0] for i, x in enumerate(cmd) if cmd[i - 1] == "--board"]
            out.write_text(json.dumps(dict(boards={n: dict(total=len(n)) for n in names})))
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", fake_run)
    a = type("A", (), dict(board="b1", harness="c" * 40, haslam="k" * 40, methods="h,m"))()
    assert haslamres.cmd_rephysics_job(a) == 0
    pys = sorted((c[0], c[c.index("--run") + 1] if "--run" in c else c[c.index("--reference-run") + 1]) for c in calls)
    assert pys == [(str(tmp_path / "code" / "cccccccc.venv" / "bin" / "python"), haslamres.HUMAN_REF),
                   (str(tmp_path / "code" / "dddddddd.venv" / "bin" / "python"), f"m.a0={tmp_path / 'runs' / 'm.a0' / 'output.kicad_pcb.gz'}")]
    for name in ("human.a0", "human.a0.t1"):
        ev = json.loads((tmp_path / "runs" / name / "evals" / "pid.json").read_text())
        assert (ev["run"], ev["rebuilt_with"], ev["human_from"], ev["physics"]) == (name, "c" * 40, "board", dict(total=15))
    ev = json.loads((tmp_path / "runs" / "m.a0" / "evals" / "pid.json").read_text())
    assert ev["rebuilt_with"] == "d" * 40 and "human_from" not in ev


def test_rescore_job_scores_the_human_layout_on_its_own_harnesss_task(tmp_path, monkeypatch):
    import json
    todo = _remeasure_env(tmp_path, monkeypatch, [("human.a0", "h", "9"), ("human.a0.t1", "h", "4"), ("m.a0", "m", "d")])
    monkeypatch.setattr(haslamres, "evaluators_for", lambda h, k, kc: dict(drc="eid"))
    monkeypatch.setattr(haslamres, "_rescore_todo", lambda bid, mids, eid: todo)
    prepared = []

    def fake_prepare(bid, phc, inputs, ws, env, log, steps, step="prepare"):
        prepared.append(phc[:1])
        task = tmp_path / "ws" / f"task-{phc[:1]}"
        task.mkdir(parents=True, exist_ok=True)
        (task / "task.json").write_text(json.dumps(dict(pcb_sha256="sha", task_spec=11)))
        return task, 0, False, False
    monkeypatch.setattr(haslamres, "_prepare", fake_prepare)
    specs = []

    def fake_run(cmd, log, env, timeout):
        cmd = [str(x) for x in cmd]
        got = [x for i, x in enumerate(cmd) if cmd[i - 1] == "--run"]
        specs.extend(got)
        Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(dict(score_version=10, runs={
            x.split("=")[0]: dict(status="ok", score=dict(errors=len(x.split("=")[0])), drc={}) for x in got})))
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", fake_run)
    a = type("A", (), dict(board="b1", harness="c" * 40, methods="h,m"))()
    assert haslamres.cmd_rescore_job(a) == 0
    assert sorted(prepared) == ["c", "d"]            # the human runs' old harnesses (9..., 4...) prepare nothing
    assert sorted(specs) == sorted([f"{haslamres.HUMAN_REF}={tmp_path / 'ws' / 'task-c' / 'reference' / 'board.kicad_pcb'}:route:1",
                                    f"m.a0={tmp_path / 'runs' / 'm.a0' / 'output.kicad_pcb.gz'}:route:0"])
    tid = haslamres.ident(dict(board_sha256="sha", task_spec=11, kind="route", kicad="10.0.7"))
    for name in ("human.a0", "human.a0.t1"):
        ev = json.loads((tmp_path / "runs" / name / "evals" / "eid.json").read_text())
        assert (ev["task_prepared_by"], ev["human_from"], ev["task_id"], ev["score"]) == ("c" * 40, "board", tid, dict(errors=15))
    ev = json.loads((tmp_path / "runs" / "m.a0" / "evals" / "eid.json").read_text())
    assert ev["task_prepared_by"] == "d" * 40 and "human_from" not in ev

def test_rescore_job_scores_a_run_made_under_a_change_set_on_that_task(tmp_path, monkeypatch):
    """A run made under an experiment's rule changes (run.json constraint_override) is re-scored on the task with
    the same change set applied again, in a task copy of its own (runs without it keep the plain task); a change set
    that changed since, or is gone, is not re-scored on the wrong rules."""
    import json
    import hashlib
    todo = _remeasure_env(tmp_path, monkeypatch, [("human.a0", "h", "9"), ("human.a1", "h", "9"), ("m.a0", "m", "d"),
                                                  ("m.a1", "m", "d"), ("m.a2", "m", "d")])
    ch = tmp_path / "boards" / "b1" / "overrides" / "relaxed.json"
    ch.parent.mkdir(parents=True)
    ch.write_text(json.dumps({"changes": [{"rule": "clearance", "value": 0.1}]}))
    sha = hashlib.sha256(ch.read_bytes()).hexdigest()
    ov = dict(name="relaxed", path=str(ch), sha256=sha)
    gone = dict(name="old", path=str(tmp_path / "nope.json"), sha256="0" * 64)
    for d, r in todo:
        if r["run"] in ("human.a1", "m.a1"):
            r["constraint_override"] = ov
        if r["run"] == "m.a2":
            r["constraint_override"] = gone
    monkeypatch.setattr(haslamres, "evaluators_for", lambda h, k, kc: dict(drc="eid"))
    monkeypatch.setattr(haslamres, "_rescore_todo", lambda bid, mids, eid: todo)

    def fake_prepare(bid, phc, inputs, ws, env, log, steps, step="prepare"):
        task = ws / f"task-{phc[:1]}"
        task.mkdir(parents=True, exist_ok=True)
        (task / "task.json").write_text(json.dumps(dict(pcb_sha256="sha", task_spec=11)))
        return task, 0, False, False
    monkeypatch.setattr(haslamres, "_prepare", fake_prepare)
    applied = []
    monkeypatch.setattr(haslamres, "apply_override", lambda o, task, haslam: applied.append((o["sha256"], task, haslam)))
    specs = []

    def fake_run(cmd, log, env, timeout):
        cmd = [str(x) for x in cmd]
        got = [x for i, x in enumerate(cmd) if cmd[i - 1] == "--run"]
        specs.append((cmd[cmd.index("--task") + 1], sorted(got)))
        Path(cmd[cmd.index("--out") + 1]).write_text(json.dumps(dict(score_version=10, runs={
            x.split("=")[0]: dict(status="ok", score=dict(errors=1), drc={}) for x in got})))
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", fake_run)
    a = type("A", (), dict(board="b1", harness="c" * 40, methods="h,m", haslam="k" * 40))()
    assert haslamres.cmd_rescore_job(a) == 0
    ws, ows = tmp_path / "ws", tmp_path / "ws" / f"ov-{sha[:12]}"
    assert sorted(applied) == sorted([(sha, ows / "task-c", "k" * 40), (sha, ows / "task-d", "k" * 40)])
    out = lambda n: f"{n}={tmp_path / 'runs' / n / 'output.kicad_pcb.gz'}:route:0"
    ref = lambda t: f"{haslamres.HUMAN_REF}={t / 'reference' / 'board.kicad_pcb'}:route:1"
    assert sorted(specs) == sorted([(str(ws / "task-c"), [ref(ws / "task-c")]), (str(ws / "task-d"), [out("m.a0")]),
                                    (str(ows / "task-c"), [ref(ows / "task-c")]), (str(ows / "task-d"), [out("m.a1")])])
    plain = haslamres.ident(dict(board_sha256="sha", task_spec=11, kind="route", kicad="10.0.7"))
    changed = haslamres.ident(dict(board_sha256="sha", task_spec=11, kind="route", kicad="10.0.7", constraint_override=sha))
    ev = lambda n: json.loads((tmp_path / "runs" / n / "evals" / "eid.json").read_text())
    assert ev("human.a0")["task_id"] == plain and "constraint_override" not in ev("human.a0")
    assert ev("human.a1")["task_id"] == changed and ev("human.a1")["constraint_override"] == sha
    assert ev("m.a1")["constraint_override"] == sha and "constraint_override" not in ev("m.a0")
    assert not (tmp_path / "runs" / "m.a2" / "evals" / "eid.json").exists()      # its change set is gone
    ch.write_text(json.dumps({"changes": []}))                                    # changed since the run
    for n in ("human.a1", "m.a1"):
        (tmp_path / "runs" / n / "evals" / "eid.json").unlink()
    applied.clear()
    assert haslamres.cmd_rescore_job(a) == 1                                      # nothing re-scored: failed
    assert applied == [] and not (tmp_path / "runs" / "m.a1" / "evals" / "eid.json").exists()


def _xr(method, board, xc, kind="route"):
    return dict(_r(method, board, 0, False), xc=xc, kind=kind)


def test_legal_h_asks_the_methods_placement_errors_to_be_the_humans_item_by_item():
    # score 16 lists the method's own placement-type errors the human layout does not have (placement_errors_beyond_human)
    row = dict(valid=True, unconnected=7, errors_by_type='{"courtyards_overlap": 2}', placement_errors_beyond_human="{}")
    assert haslamres.legal_vs_human(row) is True                            # unconnected items do not matter
    # as many overlaps as the human has, but between other parts: worse, whatever the counts say
    assert haslamres.legal_vs_human(dict(row, placement_errors_beyond_human='{"courtyards_overlap": 1}')) is False
    assert haslamres.legal_vs_human(dict(row, valid=False)) is False
    assert haslamres.legal_vs_human(dict(row, placement_errors_beyond_human=None)) is None   # a score before 16: unknown
    assert haslamres.legal_vs_human(dict(valid=True)) is None


def test_legal_h_table_is_empty_without_legal_h():
    rows = [dict(attempt=0, method="m", board="b", legal=True, legal_h=None)]
    assert haslamres.legal_h_table(rows, ["m"]) == []
    rows = [dict(attempt=0, method="m", board="b", legal=False, legal_h=True)]
    out = "\n".join(haslamres.legal_h_table(rows, ["m"]))
    assert "| m | 1 | 0.000 | 1.000 | 0 |" in out


def test_xc_is_clean_but_for_the_errors_the_input_already_has():
    # score 16: errors are the method's own; the input's (by item) are errors_inherited
    row = dict(valid=True, unconnected=0, errors=0, errors_by_type="{}", errors_inherited=28)
    assert haslamres.clean_net_of_input(row) is True
    assert haslamres.clean_net_of_input(dict(row, errors=1, errors_by_type='{"courtyards_overlap": 1}')) is False
    assert haslamres.clean_net_of_input(dict(row, unconnected=1)) is False
    assert haslamres.clean_net_of_input(dict(row, valid=False)) is False
    assert haslamres.clean_net_of_input(dict(row, errors_inherited=0)) is True
    assert haslamres.clean_net_of_input(dict(row, errors_inherited=None)) is None     # a score before 16: unknown


def test_method_table_shows_xc_where_known():
    rows = [_xr("router", "b1", True), _xr("router", "b2", False), _xr("placer", "b1", True, "joint-fixed"),
            _xr("placer", "b2", True, "joint-fixed"), _xr("unknown", "b1", None)]
    out = haslamres.method_table(rows, ["router", "placer", "unknown"], "t")
    assert "xc (clean net of input)" in out[2]
    assert out[4].split(" | ")[4] == "0.500" and out[5].split(" | ")[4] == "1.000" and out[6].split(" | ")[4] == "—"


def test_winnable_table_counts_the_sets_and_cp1_on_winnable_boards():
    def r(m, b, clean, win):
        return dict(_r(m, b, 0, clean), winnable=win)
    rows = [r("a", "w1", True, True), r("a", "w2", False, True), r("a", "w3", True, True), r("a", "lost", False, False), r("a", "u", True, None),
            r("b", "w1", False, True), r("b", "w2", False, True), r("b", "lost", True, False)]
    out = haslamres.winnable_table(rows, ["a", "b"], 9)
    assert "Winnable: 3 of 5 boards. 1 have" in out[2] and "(9)" in out[2]
    assert out[6].split(" | ")[1:] == ["5", "0.600", "3", "0.667", "0 of 1 |"]
    assert out[7].split(" | ")[1:] == ["3", "0.333", "2", "0.000", "1 of 1 |"]    # b: only the two winnable boards it ran
    assert haslamres.winnable_table([r("a", "x", True, None)], ["a"]) == []


def test_fixed_input_placement_errors_reads_the_stored_input_record(monkeypatch, tmp_path):
    monkeypatch.setattr(haslamres, "exp_task_id", lambda e, b, kind: f"{kind}-{b}" if kind == "joint-fixed" else None)
    monkeypatch.setattr(haslamres, "board_dir", lambda b: tmp_path / b)
    for b, blocking in (("bad", dict(clearance=2)), ("ok", {})):
        d = tmp_path / b / "tasks" / f"joint-fixed-{b}"
        d.mkdir(parents=True)
        (d / haslamres.INPUT_BLOCKING).write_text(json.dumps(dict(blocking=blocking, score_version=16)))
    assert haslamres.fixed_input_placement_errors({}, "bad") == dict(clearance=2)
    assert haslamres.fixed_input_placement_errors({}, "ok") == {}
    assert haslamres.fixed_input_placement_errors({}, "absent") is None      # no record kept yet: unknown


def test_placement_error_types_match_the_scorer():
    import ast
    src = (Path(__file__).resolve().parents[3] / "bench" / "src" / "haslambench" / "score.py").read_text()
    node = next(n for n in ast.parse(src).body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "PLACEMENT_ERROR_TYPES")
    assert ast.literal_eval(node.value) == haslamres.PLACEMENT_ERROR_TYPES


def test_physics_valued_excludes_flat_three_modules_and_caps_u():
    ph = dict(modules=dict(a=dict(u=0.5), b=dict(u=None), c=dict(u=7.0)))
    assert haslamres.physics_valued(ph) == (5.5, 2)
    assert haslamres.physics_valued(dict(modules=dict(a=dict(u=None)))) == (None, 0)
    assert haslamres.physics_valued({}) == (None, 0)


def test_u_cap_matches_the_scorecard():
    import re as _re
    src = (Path(__file__).resolve().parents[3] / "haslam" / "src" / "haslam" / "joint" / "scorecard.py").read_text()
    assert float(_re.search(r"^U_CAP = ([0-9.]+)", src, _re.M).group(1)) == haslamres.PHYSICS_U_CAP


def test_physics_table_shows_coverage_and_no_sum():
    """A method's own Σu falls when its copper goes missing, so it is not shown as a number to compare."""
    def r(m, b, obs, opened, vs=None):
        return dict(method=m, board=b, attempt=0, physics_observations=obs, physics_open_modules=opened, physics_missing=1, physics_vs_human=vs)
    out = haslamres.physics_table([r("a", "b1", 2, 1, 2.0), r("a", "b2", 0, 0), r("human", "b1", 2, 0, 1.0)], ["human", "a"])
    assert out[6].startswith("| human | 1 | 0 | 2.0 | 0.00 | 1.0 | 1.000 |") and out[7].startswith("| a | 2 | 1 | 1.0 | 0.50 | 1.0 | 2.000 |")


def test_a_run_against_the_human_counts_modules_closed_on_both(tmp_path):
    (tmp_path / "evals").mkdir()
    import json
    r = dict(method_name="p", method_id="p", run="p.a0", attempt=0, task_id="t", status="ok")
    ph = dict(physics_total=1.1, modules=dict(x=dict(u=1.0, open_hops=0), y=dict(u=0.1, open_hops=1)))
    (tmp_path / "evals" / "ph.json").write_text(json.dumps(dict(physics=ph)))
    (tmp_path / "evals" / "drc1.json").write_text(json.dumps(dict(score=dict(valid=True, clean=False, unconnected=1))))
    human = dict(physics_total=4.0, modules=dict(x=dict(u=1.0, open_hops=0), y=dict(u=3.0, open_hops=0)))
    v = haslamres.run_view("b", tmp_path, r, dict(drc="drc1", physics="ph"), human)
    assert v["physics_vs_human"] == 1.0 and v["physics_open_modules"] == 1       # 0.275 with the open loop's strip value


def test_intent_totals_leave_out_loss_part_and_count_observations(tmp_path):
    status = dict(tiers=dict(cost=30.0), terms=[dict(tier="cost", obs="loss.copper", contribution=20.0),
                                                dict(tier="cost", obs="loss.part", contribution=10.0)])
    assert haslamres.intent_totals(status, dict(observations=[1, 2])) == (30.0, 20.0, 2)
    assert haslamres.intent_totals(dict(tiers=None), {}) == (None, None, 0)
    (tmp_path / "b1").mkdir(); (tmp_path / "b2").mkdir()
    import json
    (tmp_path / "b1" / "human.status.json").write_text(json.dumps(status))
    (tmp_path / "b1" / "human.ev.json").write_text(json.dumps(dict(observations=[1])))
    (tmp_path / "b1" / "abcdef012345.status.json").write_text(json.dumps(dict(status, tiers=dict(cost=40.0))))
    (tmp_path / "b1" / "abcdef012345.ev.json").write_text(json.dumps(dict(observations=[1])))
    (tmp_path / "b2" / "human.status.json").write_text(json.dumps(dict(tiers=dict(cost=0.0), terms=[])))
    (tmp_path / "b2" / "human.ev.json").write_text(json.dumps(dict(observations=[])))
    rows = [dict(attempt=0, board="b1", run="x", method_id="m", method="human"), dict(attempt=0, board="b2", run="x", method_id="m", method="human"),
            dict(attempt=0, board="b1", run="r", method_id="abcdef012345", method="arm")]
    out = haslamres.intent_table(rows, ["human", "arm"], tmp_path)
    assert out[6].split(" | ")[:6] == ["| human", "2", "1", "30.0", "20.0", "1.000 |"]
    assert out[7].split(" | ")[:6] == ["| arm", "1", "0", "40.0", "30.0", "1.500 |"]


def test_mfg_of_prefers_a_refilled_measurement():
    ed = dict(a=dict(mfg=dict(refilled=False, fab_class_jlcpcb="hdi"), at="2026-11-09"),
              b=dict(mfg=dict(refilled=True, fab_class_jlcpcb="standard"), at="2026-11-01"), c=dict(score=dict(clean=True)))
    assert haslamres.mfg_of(ed)["fab_class_jlcpcb"] == "standard"
    assert haslamres.mfg_of(dict(c=dict(score={}))) == {}


def test_mfg_table_is_silent_without_measurements_and_labels_not_targets():
    r0 = dict(_r("a", "b1", 0, True), mfg_fab_class_jlcpcb=None, mfg_acute_per_m=None)
    assert haslamres.mfg_table([r0], ["a"]) == []
    c = {f"mfg_{k}": v for k, v in dict(ca_short_per_m_pours=2.0, width_at_class_min=0.9, copper_pair_diff_pp=30.0, copper_flag=True, vip_small_signal=2,
                                        fab_class_jlcpcb="standard", phantom_share=0.1, exp_breakout_40um=0.001, acute_per_m=1.5).items()}
    out = haslamres.mfg_table([dict(_r("a", "b1", 0, True), **c)], ["a", "absent"])
    assert "not targets" in out[0] and "Manufacturability" in out[0]
    assert out[6].split(" | ")[1:6] == ["1", "2.000", "0.900", "30.0", "1"] and "1 / 0 / 0 / 0" in out[6]


def test_method_timeout_cap_is_a_method_param():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("haslamres_cap", Path(__file__).resolve().parents[1] / "haslamres.py")
    K = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(K)
    m = lambda **p: dict(recipe=dict(params=dict(timeout_s="7200", timeout_scale="sqrt-fp40", **p)))  # noqa: E731
    row = dict(footprints=360)                     # sqrt(9) = 3: 21,600 s uncapped
    assert K.method_timeout(m(), row) == 4 * 3600
    assert K.method_timeout(m(timeout_cap_s="30000"), row) == 21600
    assert K.method_timeout(m(timeout_cap_s="30000"), dict(footprints=20)) == 7200


def _fake_prepare(tmp_path, monkeypatch, spec=11):
    """_prepare with a fake harness of task spec `spec`; returns (call, number of haslambench runs)."""
    runs = []
    monkeypatch.setattr(haslamres, "_venv", lambda hc: (tmp_path / "code", tmp_path / "venv"))
    monkeypatch.setattr(haslamres, "harness_task_spec", lambda hc: spec)
    monkeypatch.setattr(haslamres, "kicad_version", lambda: "10.0.7")
    monkeypatch.setenv("HASLAMRES_TASK_CACHE", str(tmp_path / "cache"))

    def fake_run(cmd, log, env, timeout):
        work = Path(cmd[cmd.index("--workdir") + 1])
        task = work / "tasks" / cmd[cmd.index("--only") + 1]
        _touch(task / "route" / "input" / "board.kicad_pcb")
        (task / "task.json").write_text('{"tasks": {"route": {}}}')
        runs.append(cmd)
        return 0, False
    monkeypatch.setattr(haslamres, "run_logged", fake_run)

    def call(job, board_text="(kicad_pcb a)"):
        ws = tmp_path / job
        src = ws / "src" / "b1"
        src.mkdir(parents=True, exist_ok=True)
        (src / "board.kicad_pcb").write_text(board_text)
        steps = {}
        task, rc, to, _ = haslamres._prepare("b1", "h" * 40, ["route"], ws, {}, ws / "log", steps)
        return task, steps
    return call, runs


def test_a_second_job_copies_the_preparation_of_the_same_board_files(tmp_path, monkeypatch):
    """Jobs of one board prepared the same task again and again (each 20-340 s of KiCad DRCs)."""
    call, runs = _fake_prepare(tmp_path, monkeypatch)
    t1, s1 = call("job1")
    t2, s2 = call("job2")
    assert len(runs) == 1 and "cached" not in s1["prepare"] and s2["prepare"]["cached"]
    assert (t2 / "task.json").read_text() == (t1 / "task.json").read_text()
    assert (t2 / "route" / "input" / "board.kicad_pcb").exists()
    call("job3", board_text="(kicad_pcb b)")      # other board bytes: prepared afresh
    assert len(runs) == 2


def test_no_task_cache_before_deterministic_preparation(tmp_path, monkeypatch):
    """Before task spec 10 prepare drew random uuids: a copy is not what the job would prepare."""
    call, runs = _fake_prepare(tmp_path, monkeypatch, spec=9)
    call("job1")
    call("job2")
    assert len(runs) == 2 and not (tmp_path / "cache").exists()
    call2, runs2 = _fake_prepare(tmp_path / "off", monkeypatch)
    monkeypatch.setenv("HASLAMRES_TASK_CACHE", "off")
    call2("job1")
    call2("job2")
    assert len(runs2) == 2


def test_a_task_cache_entry_that_does_not_match_its_stamp_is_not_used(tmp_path, monkeypatch):
    """A cached task was copied whenever its folder had a task.json: a planted or altered entry (another input
    board) was used as it stood, the step shown as `cached`."""
    call, runs = _fake_prepare(tmp_path, monkeypatch)
    call("job1")
    entry = next((tmp_path / "cache").iterdir())
    (entry / "route" / "input" / "board.kicad_pcb").write_text("(kicad_pcb planted)")
    t2, s2 = call("job2")
    assert len(runs) == 2 and "cached" not in s2["prepare"]
    assert (t2 / "route" / "input" / "board.kicad_pcb").read_text() == "(kicad_pcb)\n"
    (entry / haslamres.CACHE_STAMP).unlink()       # an entry nobody stamped
    t3, s3 = call("job3")
    assert len(runs) == 3 and "cached" not in s3["prepare"]
    t4, s4 = call("job4")                          # prepared afresh, stamped again: copied
    assert len(runs) == 3 and s4["prepare"]["cached"] and not (t4 / haslamres.CACHE_STAMP).exists()


def test_a_different_content_for_a_recorded_task_fails_instead_of_overwriting(tmp_path, monkeypatch):
    import json
    import pytest
    monkeypatch.setattr(haslamres, "STORE", tmp_path)
    (tmp_path / "boards" / "b1" / "tasks" / "t1").mkdir(parents=True)
    monkeypatch.setattr(haslamres, "harness_task_spec", lambda hc: 11)
    haslamres.record_content("b1", "t1", "h" * 40, "v1:aaa")
    haslamres.record_content("b1", "t1", "h" * 40, "v1:aaa")
    with pytest.raises(SystemExit, match="tampered"):
        haslamres.record_content("b1", "t1", "h" * 40, "v1:bbb")
    assert json.loads((tmp_path / "boards" / "b1" / "tasks" / "t1" / "content.json").read_text()) == {"h" * 40: "v1:aaa"}
    monkeypatch.setattr(haslamres, "harness_task_spec", lambda hc: 9)   # random uuids: a new preparation differs
    haslamres.record_content("b1", "t1", "h" * 40, "v1:bbb")
    assert haslamres.contents_of("b1", "t1") == {"h" * 40: "v1:bbb"}


def test_user_tmp_is_refused_unless_this_users_own_private_directory(tmp_path, monkeypatch):
    """/var/tmp is shared: another user could make /var/tmp/$USER (or a link there) first and own the task cache."""
    import os
    import pytest
    monkeypatch.setattr(haslamres, "VAR_TMP", tmp_path)
    monkeypatch.setenv("USER", "u")
    monkeypatch.delenv("HASLAMRES_TASK_CACHE", raising=False)
    d = haslamres.task_cache_root()
    assert d == tmp_path / "u" / "haslamres-task-cache"
    assert all(p.stat().st_mode & 0o777 == 0o700 for p in (d, d.parent))
    assert haslamres.user_tmp("haslamres-task-cache") == d     # again: as it is
    d.chmod(0o755)                                             # readable by others: harmless
    assert haslamres.user_tmp("haslamres-task-cache") == d
    d.chmod(0o777)
    with pytest.raises(SystemExit, match="refused"):
        haslamres.user_tmp("haslamres-task-cache")
    d.rmdir()
    (tmp_path / "elsewhere").mkdir(mode=0o700)
    d.symlink_to(tmp_path / "elsewhere")
    with pytest.raises(SystemExit, match="refused"):
        haslamres.user_tmp("haslamres-task-cache")
    monkeypatch.setenv("USER", "v")
    (tmp_path / "v").symlink_to(tmp_path / "elsewhere")       # another user's link at /var/tmp/$USER
    with pytest.raises(SystemExit, match="refused"):
        haslamres.user_tmp("x")
    if os.getuid() == 0:                                       # made by another user first
        monkeypatch.setenv("USER", "w")
        (tmp_path / "w").mkdir(mode=0o700)
        os.chown(tmp_path / "w", 12345, 12345)
        with pytest.raises(SystemExit, match="refused"):
            haslamres.user_tmp("x")
    monkeypatch.setenv("HASLAMRES_TASK_CACHE", "off")
    assert haslamres.task_cache_root() is None


def test_jobs_never_fill_a_numba_cache_from_method_output():
    """haslamres copied the numba kernels (.nbi/.nbc: pickles plus native code) a sandboxed method left in its kept work
    dirs into the shared cache its template named, which later jobs of other methods load outside the sandbox. Caches
    come from experiments/warm-numba.sh only; jobs neither keep work dirs nor read kernels from them."""
    src = Path(haslamres.__file__).read_text()
    assert ".nbi" not in src and ".nbc" not in src and "--keep-work" not in src


def test_plan_chunks_fits_each_job_in_the_queues_timeout():
    K = haslamres
    # loop-win polarfire (2026-11-17): 6 methods x 2 attempts of 38,995 s each went out as 5 jobs of
    # 2-3 arms; a 3-arm job (117,000 s of timeouts) got haslamq's 24 h cap and kept nothing
    need = [(f"m{i}", a) for i in range(6) for a in (0, 1)]
    cost = {f"m{i}": 38995 for i in range(6)}
    over = K.job_overhead_s(43.0)
    chunks = K.plan_chunks(need, cost, over)
    assert sorted(p for ch in chunks for p in ch) == sorted(need)
    assert all(sum(cost[m] for m, _ in ch) + over <= K.JOB_TIMEOUT_MAX_S for ch in chunks)
    assert len(chunks) == 12                     # 2 arms (78,000 s) + overhead do not fit 24 h either
    # small boards keep the 2-5 jobs of before
    small = {f"m{i}": 900 for i in range(6)}
    assert len(K.plan_chunks(need, small, 3600)) == K.CHUNKS_MIN


def test_keep_drc_reports_keeps_placement_and_routing_reports_and_never_overwrites(tmp_path):
    import gzip
    sc, ev = tmp_path / "score", tmp_path / "evals"
    (sc / "placement").mkdir(parents=True)
    (sc / "routing").mkdir()
    ev.mkdir()
    (sc / "placement" / "drc.json").write_text('{"violations": []}')
    (sc / "routing" / "drc.json").write_text('{"violations": [1]}')
    assert sorted(haslamres.keep_drc_reports(sc, ev, "e1")) == ["e1.placement-drc.json.gz", "e1.routing-drc.json.gz"]
    assert gzip.open(ev / "e1.routing-drc.json.gz").read() == b'{"violations": [1]}'
    (sc / "routing" / "drc.json").write_text('{"changed": true}')
    assert haslamres.keep_drc_reports(sc, ev, "e1") == []            # never overwritten
    assert gzip.open(ev / "e1.routing-drc.json.gz").read() == b'{"violations": [1]}'
    (sc / "drc.json").write_text("{}")                            # a route or place task's single report
    assert haslamres.keep_drc_reports(sc, ev, "e2") == ["e2.drc.json.gz", "e2.placement-drc.json.gz", "e2.routing-drc.json.gz"]


def test_rescore_todo_skips_runs_already_scored_by_the_scorer_and_runs_without_output(tmp_path, monkeypatch):
    import json
    monkeypatch.setattr(haslamres, "STORE", tmp_path)
    runs = tmp_path / "boards" / "b1" / "runs"
    for name, status, out, ev in (("m.a0", "ok", True, None), ("m.a1", "ok", True, "new"), ("m.a2", "ok", False, None),
                                  ("m.a3", "score_error", True, None), ("x.a0", "ok", True, None), ("m.a4", "error", True, None)):
        (runs / name / "evals").mkdir(parents=True)
        (runs / name / "run.json").write_text(json.dumps(dict(run=name, method_id=name[0], attempt=0, status=status)))
        if out:
            (runs / name / "output.kicad_pcb.gz").write_bytes(b"")
        if ev:
            (runs / name / "evals" / f"{ev}.json").write_text("{}")
    todo = sorted(r["run"] for _, r in haslamres._rescore_todo("b1", {"m"}, "new"))
    assert todo == ["m.a0", "m.a3"]


def test_rescore_runs_finds_each_task_kinds_drc_reports(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("rescore_runs", Path(haslamres.__file__).with_name("rescore_runs.py"))
    try:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    except ImportError:
        import pytest
        pytest.skip("haslambench not importable here")
    (tmp_path / "score" / "placement").mkdir(parents=True)
    (tmp_path / "score" / "placement" / "drc.json").write_text("{}")
    (tmp_path / "score" / "drc.json").write_text("{}")
    assert set(mod.drc_reports(tmp_path, "joint-fixed")) == {"placement"}
    assert set(mod.drc_reports(tmp_path, "place-fixed")) == {"placement"}
    assert set(mod.drc_reports(tmp_path, "route")) == {"drc"}


def test_work_reads_the_last_work_line_under_the_new_and_the_pre_rename_tag(tmp_path):
    """restart.py's last `HASLAM_WORK {json}` line (`KAE_WORK` from code pinned before the rename of PR #163)."""
    log = tmp_path / "adapter.log"
    log.write_text('noise\nHASLAM_WORK {"attempts": 1}\nHASLAM_WORK {"attempts": 3, "cpu_s": 12.5}\n')
    assert haslamres._work(tmp_path) == {"attempts": 3, "cpu_s": 12.5}
    log.write_text('KAE_WORK {"attempts": 2}\n')
    assert haslamres._work(tmp_path) == {"attempts": 2}
    log.write_text("HASLAM_WORK {not json\n")
    assert haslamres._work(tmp_path) is None


# ------------------------------------------------------------------ honest denominators: nothing an arm did not finish is dropped
def test_paired_table_counts_scorer_errors_against_the_arm():
    """PoC: A clean on 6 of 10 boards; B clean on 2 and its scorer failed on the 4 others where A is clean. Leaving those 4
    out read 6 boards, 0.333 → 0.333, +0 / −0: B lost exactly its worst boards."""
    rows = [_r("a", f"b{i}", 0, i < 6) for i in range(10)]
    rows += [_r("b", f"b{i}", 0, i < 2) for i in range(2)] + [_r("b", f"b{i}", 0, False, status="score_error") for i in range(2, 6)]
    rows += [_r("b", f"b{i}", 0, False) for i in range(6, 10)]
    line = next(ln for ln in haslamres.paired_table(rows, "a", ["a", "b"], {}) if ln.startswith("| b |"))
    assert line.startswith("| b | 10 | 0 / 4 not finished: score_error 4 | 1 |")
    assert "| 0.600 → 0.200 | +0 / −4 |" in line
    cells = haslamres.method_table(rows, ["a", "b"], "t")[5].split(" | ")
    assert cells[1:4] == ["10 (4 not finished: score_error 4)", "6", "0.200"]   # boards, ok, cp1


def _exp_store(tmp_path, monkeypatch, ms, boards, runs, killed=()):
    """An experiment over `boards` with methods `ms` ({id: name}, no human) and stored runs {(board, method id): clean},
    each a scored attempt 0 on task t; `killed`: (board, method id) whose job was killed (an incomplete/ record)."""
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "s")
    reg = {i: dict(id=i, name=n, recipe=dict(kind="route", runner=dict(type="command"))) for i, n in ms.items()}
    monkeypatch.setattr(haslamres, "methods", lambda: reg)
    monkeypatch.setattr(haslamres, "_KINDS", {})
    monkeypatch.setattr(haslamres, "exp_task_id", lambda *a: "t")
    e = dict(name="x", harness=dict(commit="c" * 40), evaluators=dict(drc="exp", physics="p"), attempts=1,
             methods=[dict(id=i, name=n) for i, n in ms.items()])
    haslamres.exp_dir("x").mkdir(parents=True)
    (haslamres.exp_dir("x") / "boards.txt").write_text("\n".join(boards) + "\n")
    for (b, i), clean in runs.items():
        d = haslamres.board_dir(b) / "runs" / f"{i}.a0"
        haslamres.write_json(d / "run.json", dict(run=d.name, board=b, method_id=i, method_name=ms[i], attempt=0, task_id="t", status="ok"))
        haslamres.write_json(d / "evals" / "exp.json", dict(score=dict(valid=True, clean=clean, completion=1.0, unconnected=0 if clean else 2,
                                                                       errors=0, errors_by_type={})))
    for b, i in killed:
        haslamres.write_json(haslamres.board_dir(b) / "incomplete" / f"{i}.a0.j7" / "run.json",
                             dict(board=b, method_id=i, attempt=0, task_id="t", status="killed_oom", incomplete=dict(reason="oom")))
    return e


def test_replicates_that_share_a_name_are_not_pooled(tmp_path, monkeypatch):
    """PoC: two replicates both named "new", each clean on one board of two, pooled by name read k = 2 and cpk 1.000 (the
    best of the replicates) against the control's 0.500."""
    ms = {"ctl00000aa": "ctl", "rep1aaaaaa": "new", "rep2bbbbbb": "new"}
    e = _exp_store(tmp_path, monkeypatch, ms, ["b0", "b1"], {("b0", "ctl00000aa"): True, ("b1", "ctl00000aa"): False,
                   ("b0", "rep1aaaaaa"): True, ("b1", "rep1aaaaaa"): False, ("b0", "rep2bbbbbb"): False, ("b1", "rep2bbbbbb"): True})
    names = [n for _, n in haslamres.exp_arms(e)]
    assert names == ["ctl", "new (rep1aaaa)", "new (rep2bbbb)"]
    rows, _, _ = haslamres.exp_rows(e)
    out = haslamres.method_table(rows, names, "t")
    for ln in out[5:7]:
        assert ln.split(" | ")[1:7] == ["2", "2", "0.500", "—", "1", "0.500"]   # boards, ok, cp1, xc, k, cpk
    paired = [ln for ln in haslamres.paired_table(rows, "ctl", names, {}) if ln.split(" | ")[1:3] == ["2", "0 / 0"]]
    assert [ln.split(" | ")[0] for ln in paired] == ["| new (rep1aaaa)", "| new (rep2bbbb)"]


def test_a_killed_or_never_run_board_counts_against_its_arm(tmp_path, monkeypatch):
    """A killed job leaves no run, only boards/<id>/incomplete/: its board stays in every table's denominator as not
    clean (killed_<reason>), as does a board an arm never ran (not_run); the paired table keeps every board."""
    ms = {"aaaaaaaa00": "a", "bbbbbbbb00": "b"}
    runs = {(b, i): True for b in ("b0", "b1", "b2") for i in ms}
    del runs[("b1", "bbbbbbbb00")], runs[("b2", "bbbbbbbb00")]
    e = _exp_store(tmp_path, monkeypatch, ms, ["b0", "b1", "b2", "b3"], runs, killed=[("b1", "bbbbbbbb00")])
    rows, _, _ = haslamres.exp_rows(e)
    assert {(r["board"], r["method"]): r["status"] for r in rows if r["status"] != "ok"} == {
        ("b1", "b"): "killed_oom", ("b2", "b"): "not_run", ("b3", "a"): "not_run", ("b3", "b"): "not_run"}
    out = haslamres.method_table(rows, ["a", "b"], "t")
    assert out[4].split(" | ")[1:4] == ["4 (1 not finished: not_run 1)", "3", "0.750"]
    assert out[5].split(" | ")[1:4] == ["4 (3 not finished: killed_oom 1, not_run 2)", "1", "0.250"]
    line = next(ln for ln in haslamres.paired_table(rows, "a", ["a", "b"], {}) if ln.startswith("| b |"))
    assert line.startswith("| b | 4 | 1 not finished: not_run 1 / 3 not finished: killed_oom 1, not_run 2 | 1 |")
    assert "| 0.750 → 0.250 | +0 / −2 |" in line


def test_an_experiment_name_is_a_plain_directory_name(tmp_path, monkeypatch):
    """PoC: `exp create '../../escaped; touch PWNED #'` wrote experiment.json outside the store and queued
    '; touch PWNED #' in every job's command line. A name is checked where it becomes a path, before anything is written."""
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "s")
    for bad in ("../../escaped; touch PWNED #", "..", "-x", "a/b", "a b", "a\nb", ""):
        try:
            haslamres.exp_dir(bad)
            raise AssertionError(bad)
        except SystemExit:
            pass
    for ok in ("control-w48", "legality-ab-place", "hotloop-choose-smoke-1a2b3c4", "j10-joint-window2", "v1.2_x"):
        assert haslamres.exp_dir(ok) == tmp_path / "s" / "experiments" / ok
    try:
        haslamres.cmd_exp_create(type("A", (), dict(name="../../escaped; touch PWNED #"))())
        raise AssertionError("created")
    except SystemExit:
        pass
    assert not list(tmp_path.rglob("experiment.json"))


def test_physics_guard_flags_a_completion_gain_bought_with_worse_physics():
    """The guard compares the modules closed on both boards and flags an arm that is better on cp1/completion but worse
    on physics; an arm better on both is not flagged. An arm that leaves loops open does not read as better physics."""
    def ph(r, v, opened=False, ev="p"):
        return dict(r, evaluator_physics=ev, _modules=dict(a=dict(u=v, open_hops=0), b=dict(u=0.1 if opened else 2.0, open_hops=int(opened))))
    rows = []
    for i in range(10):
        rows += [ph(_r("base", f"b{i}", 0, False), 1.0), ph(_r("worse", f"b{i}", 0, True), 1.5 + 0.01 * i),
                 ph(_r("better", f"b{i}", 0, True), 0.8), ph(_r("open", f"b{i}", 0, True), 1.0, opened=True)]
    rows += [ph(_r("base", "m", 0, False), 1.0), ph(_r("worse", "m", 0, True), 9.0, ev="other"),
             ph(_r("better", "m", 0, True), 0.8), ph(_r("open", "m", 0, True), 1.0)]
    out = "\n".join(haslamres.physics_guard_table(rows, "base", ["base", "worse", "better", "open"], {}))
    worse = next(ln for ln in out.splitlines() if ln.startswith("| worse | 10 | 0 / 1 |"))   # m: another evaluator
    assert "FLAG: physics worse" in worse and "cp1" in worse and "10 / 0" in worse
    better = next(ln for ln in out.splitlines() if ln.startswith("| better | 11 | 0 / 0 |"))
    assert "FLAG" not in better and "physics worse" not in better
    opened = next(ln for ln in out.splitlines() if ln.startswith("| open | 11 |"))
    assert "1.182 → 1.182" in opened and "FLAG: more modules open" in opened
    assert "| worse | b9 |" in out


def test_p90_of_a_few_values_is_not_their_maximum():
    """_q interpolates between order statistics: p90 of 1..10 is 9.1 (xs[int(0.9 n)] gave 10, the maximum, for
    every n <= 10), and p50 agrees with the median."""
    assert abs(haslamres._q(list(range(1, 11)), 0.9) - 9.1) < 1e-9
    assert abs(haslamres._q([1.0, 2.0, 3.0, 100.0], 0.9) - (3.0 + 0.7 * 97.0)) < 1e-9
    assert haslamres._q([4, 1, 3, 2], 0.5) == 2.5 and haslamres._q([7], 0.9) == 7 and haslamres._q([], 0.9) is None
    assert haslamres._q([1, None, 3], 1.0) == 3


def test_sprint_checks_arm_settings_with_the_arms_haslam(monkeypatch):
    """A misspelt or ambiguous --set key stops a sprint before anything is registered (haslam.settings of the arm's code)."""
    import sys

    import pytest
    from pathlib import Path
    repo = Path(__file__).resolve().parents[3]
    monkeypatch.setattr(haslamres, "ensure_harness", lambda commit, haslam=False, venv=True: (repo, Path(sys.executable).parent.parent))
    haslamres.check_arm_settings("c0ffee", [["bridge.neckdown=1"], ["limits.width_role_floor=1.5"]])
    for bad in (["neckdwon=1"], ["passes=3"], ["bridge.neckdown=maybe"]):
        with pytest.raises(SystemExit, match="refused"):
            haslamres.check_arm_settings("c0ffee", [["bridge.neckdown=1"], bad])


def test_method_cpu_s_splits_the_job_steps_cpu_over_its_runs():
    # One haslamq job ran def, r0 and r0p on a board; r0 and r0p were killed at the deadline with their CPU lost.
    # The step's cgroup CPU is the three runs' together: each lost run gets an even share of what def did not use.
    step = dict(run=dict(cgroup_cpu_s=19842.9))
    lost = lambda n: dict(run=n, runtime_s=5339, method_usage=dict(cpu_s=0.05, processes=1),  # noqa: E731
                          adapter_meta=dict(sandboxed=True), haslamq_job="160541", job_steps=step)
    d = dict(run="def", runtime_s=1094, method_usage=dict(cpu_s=1261.1, processes=1), adapter_meta=dict(sandboxed=True),
             haslamq_job="160541", job_steps=step)
    runs = [d, lost("r0"), lost("r0p")]
    assert haslamres.method_cpu_s(d, runs) == 1261.1
    assert haslamres.method_cpu_s(runs[1], runs) == pytest.approx((19842.9 - 1261.1) / 2, abs=0.01)
    # summed over the job, the runs' CPU is the step's: no run is charged the others' CPU
    assert sum(haslamres.method_cpu_s(x, runs) for x in runs) == pytest.approx(19842.9, abs=0.02)


def test_results_freshness_flags_a_results_csv_older_than_the_runs(tmp_path, monkeypatch):
    exp = tmp_path / "experiments" / "e1"
    exp.mkdir(parents=True)
    (exp / "boards.txt").write_text("b1\n")
    csvf = exp / "results.csv"
    csvf.write_text("board\n")
    monkeypatch.setattr(haslamres, "board_dir", lambda b: tmp_path / "boards" / b)
    assert haslamres.results_freshness(csvf, "e1", state=None) == []
    # written while two jobs were pending
    (exp / "results.state.json").write_text(json.dumps(dict(campaign=dict(pending=2))))
    assert haslamres.results_freshness(csvf, "e1", state=None) == [
        "written while 2 of the campaign's jobs were queued or running"]
    (exp / "results.state.json").unlink()
    # a run of this experiment finished after it (another experiment's later run does not count)
    for n, e in (("r1", "e1"), ("r2", "other")):
        rd = tmp_path / "boards" / "b1" / "runs" / n
        rd.mkdir(parents=True)
        (rd / "run.json").write_text(json.dumps(dict(experiment=e)))
        os.utime(rd / "run.json", (csvf.stat().st_mtime + 60,) * 2)
    assert haslamres.results_freshness(csvf, "e1", state=None) == [
        "1 runs of the experiment finished after it was written"]
    # jobs still queued or running now
    why = haslamres.results_freshness(csvf, "e1", state=lambda n: dict(pending=3))
    assert why[-1] == "3 of the campaign's jobs are queued or running now"


def test_store_reads_memo_is_scoped(monkeypatch):
    """Inside _store_reads a board's run records are read once; outside it every call reads the store again."""
    calls = []
    monkeypatch.setattr(haslamres, "_board_runs", lambda bid: calls.append(bid) or [("d", {"method_id": "m"})])
    with haslamres._store_reads():
        a = haslamres.board_runs("b")
        a.append("x")                       # a caller's list is its own
        assert haslamres.board_runs("b") == [("d", {"method_id": "m"})]
    assert calls == ["b"]
    haslamres.board_runs("b")
    assert calls == ["b", "b"]


def test_store_reads_memo_covers_methods_scoped(tmp_path, monkeypatch):
    """Inside _store_reads the methods folder is read once (a report asked per row); outside it a new method shows."""
    monkeypatch.setattr(haslamres, "STORE", tmp_path)
    (tmp_path / "methods").mkdir()
    (tmp_path / "methods" / "m1.json").write_text('{"id": "m1"}')
    with haslamres._store_reads():
        assert list(haslamres.methods()) == ["m1"]
        (tmp_path / "methods" / "m2.json").write_text('{"id": "m2"}')
        ms = haslamres.methods()
        ms["x"] = {}                        # a caller's dict is its own
        assert list(haslamres.methods()) == ["m1"]
    assert list(haslamres.methods()) == ["m1", "m2"]


def test_constraint_override_is_another_task_and_only_where_the_board_has_one(tmp_path, monkeypatch):
    """An experiment's `constraint_overrides` name picks boards/<id>/overrides/<name>.json (haslam.feasibility.overrides):
    such a board runs a task of its own id, every other board its original task."""
    monkeypatch.setattr(haslamres, "STORE", tmp_path)
    d = tmp_path / "boards" / "b1" / "overrides"
    d.mkdir(parents=True)
    (d / "fab-min.json").write_text(json.dumps({"changes": [{"rule": "clearance", "value": 0.1}]}))
    e = dict(constraint_overrides="fab-min", overrides=[dict(what="tier ladder")])   # beside the tier records
    ov = haslamres.override_of(e, "b1")
    assert ov["name"] == "fab-min" and len(ov["sha256"]) == 64
    assert haslamres.override_of(e, "b2") is None and haslamres.override_of({}, "b1") is None
    rec = dict(pcb_sha256="x", task_spec=11)
    plain = haslamres.task_recipe(rec["pcb_sha256"], rec["task_spec"], {}, None, "route", "10.0.7")
    changed = haslamres.task_recipe(rec["pcb_sha256"], rec["task_spec"], {}, ov, "route", "10.0.7")
    assert "constraint_override" not in plain and changed["constraint_override"] == ov["sha256"]
    assert haslamres.ident(plain) != haslamres.ident(changed)


def test_constraint_override_goes_into_every_board_folder_of_a_prepared_task(tmp_path, monkeypatch):
    """A prepared task (haslambench prepare-dir) holds the rules a method routes under (its input's project) and the
    ones it is scored under (the reference's): the change set goes into every board folder, the same bytes every
    time (record_content refuses a task whose content changes), and the original task is not touched."""
    import shutil
    import subprocess
    repo = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(repo / "haslam" / "tests"))
    from test_feasibility import write_board
    code = tmp_path / "code" / "HaslamPCB@x"
    (code / "haslam").mkdir(parents=True)
    (code / "haslam" / "src").symlink_to(repo / "haslam" / "src")
    (code.with_name(code.name + ".venv-haslam") / "bin").mkdir(parents=True)
    py = code.with_name(code.name + ".venv-haslam") / "bin" / "python"
    py.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n')       # this interpreter, with its own site-packages
    py.chmod(0o755)
    monkeypatch.setattr(haslamres, "code_dir", lambda c: code)
    task0 = tmp_path / "w" / "tasks" / "b1"
    dirs = ["reference", "route/input", "place-fixed/input", "place-fixed/reference", "place-fixed/human-placement"]
    for d in dirs:
        (task0 / d).mkdir(parents=True)
        write_board(task0 / d / "board.kicad_pcb", [("R1", 10, 10, True, [("1", 0, 0, 1, 1, "A", "rect")])])
    (task0 / "task.json").write_text("{}")
    ch = tmp_path / "jlc.json"
    ch.write_text(json.dumps({"changes": [{"rule": "clearance", "value": 0.092, "reason": "test"}]}))
    ov = dict(name="jlc", path=str(ch), sha256="ab" * 32)
    outs = []
    for k in range(2):
        task = tmp_path / f"copy{k}" / "b1"
        shutil.copytree(task0, task)
        rec = haslamres.apply_override(ov, task, "x")
        assert rec["changes"][0]["edits"] == [["Default.clearance", 0.2, 0.092]]
        assert [str(d.relative_to(task)) for d in haslamres.override_dirs(task)] == sorted(dirs)
        outs.append({d: (task / d / "board.kicad_pro").read_bytes() for d in dirs})
        assert not any((task / d / "haslam-overrides.json").exists() for d in dirs)
        assert haslamres.apply_override(ov, task, "x") == rec          # once per task
    assert outs[0] == outs[1]
    for d in dirs:
        assert json.loads(outs[0][d])["net_settings"]["classes"][0]["clearance"] == 0.092
        assert json.loads((task0 / d / "board.kicad_pro").read_text())["net_settings"]["classes"][0]["clearance"] == 0.2


def test_a_run_stopped_as_infeasible_keeps_its_findings(tmp_path, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setattr(haslamres, "STORE", tmp_path / "store")
    adir = tmp_path / "attempt"
    (adir / "artifacts").mkdir(parents=True)
    (adir / "artifacts" / "feasibility.json").write_text('{"schema": "haslam.feasibility/1", "blocked": true}')
    m = dict(id="abcdef123456", name="m", slug="m", recipe=dict(runner=dict(type="command")))
    aj = dict(status="infeasible", adapter_meta=dict(rc=2, infeasible=True, artifacts_kept=["feasibility.json"]))
    a = SimpleNamespace(repro=False, experiment="e")
    haslamres._write_run("b1", m, 0, "t" * 16, "h" * 40, aj, adir, None, dict(drc="d", physics="p"), [], {}, a,
                         None, {})
    d = haslamres.board_dir("b1") / "runs"
    run = next(d.iterdir())
    assert json.loads((run / "feasibility.json").read_text())["blocked"]
    assert json.loads((run / "run.json").read_text())["status"] == "infeasible"
    assert not list((run / "evals").iterdir())                      # nothing routed, nothing scored
