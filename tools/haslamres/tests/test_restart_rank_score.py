# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""restart.py --rank-score: attempts of equal KiCad rank ranked by a physics score (obd-solar FRICTION #55: restarts
ranked by KiCad alone; worst_rail_mohm computed and unused)."""
import argparse
import itertools
import json
import os
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import restart  # noqa: E402


def _a(**kw):
    d = dict(alt_env="", tiebreak="", tiebreak_margin=0.1, rank_score="score", rank_score_margin=0.05,
             rank_score_s=60.0, rank_wait=False)
    d.update(kw)
    return argparse.Namespace(**d)


def _info(k, rank):
    return dict(k=k, rank=list(rank), out=f"/tmp/a{k}/out.kicad_pcb")


def BEST(*a):  # noqa: N802
    return restart.RANK.best_scored(*a)


def test_the_first_element_that_differs_decides():
    assert BEST([[100.0, 3.0], [80.0, 9.0]], 0.05) == 1        # the rail decides first
    assert BEST([[100.0, 3.0], [102.0, 2.0]], 0.05) == 1       # within margin: the cells
    assert BEST([[100.0, 3.0], [102.0, 3.05]], 0.05) == 0
    assert BEST([[50.0, 4.0], [None, 3.0]], 0.05) == 0         # what it lacks it cannot make up for later
    assert BEST([None, [1.0]], 0.05) == 1 and BEST([None, None], 0.05) == 0


def test_log_element_decides_on_its_difference():
    """cellquote's score is a sum of ln L + ln R: four cells each 15 % better must decide and one cell 0.1 %
    better must not, whatever the sum's magnitude (a relative margin decided the other way round)."""
    import math
    s0 = 4 * (math.log(5) + math.log(10))
    assert BEST([[s0], [s0 + 4 * math.log(0.85)]], 0.05, [True]) == 1
    assert BEST([[s0], [s0 + 4 * math.log(0.85)]], 0.05) == 0        # unflagged: a ratio
    s1 = math.log(1.0) + math.log(1.02)
    assert BEST([[s1], [math.log(1.019)]], 0.05, [True]) == 0
    assert BEST([[50.0, s1 + 0.2], [50.0, s1]], 0.05, [False, True]) == 1


def test_settle_does_not_depend_on_the_order_of_the_attempts(monkeypatch):
    scores = {0: [20.0, 5.0], 1: [20.9, 4.9], 2: [21.9, 4.8], 3: [22.9, 4.7], 4: None}
    monkeypatch.setattr(restart, "rank_score", lambda a, info, cache: scores[info["k"]])
    infos = [_info(k, (0, 0, 3, 2, 0)) for k in scores]
    for o in itertools.permutations(infos):
        ties = []
        logs = {"rank:/tmp/a0/out.kicad_pcb:log": [False, True]}
        assert restart.settle(_a(), sorted(o, key=lambda i: i["k"]), logs, ties)["k"] == 1
        assert ties[-1]["kept"] == 1 and ties[-1]["attempts"] == [0, 1, 2, 3, 4]


def test_the_score_never_overrides_the_rank():
    best = _info(0, (0, 0, 3, 2, 0))
    assert restart.better(_a(), _info(2, (0, 0, 2, 9, 0)), best, {}, [])
    for rank in ((0, 0, 4, 0, 0), (0, 0, 3, 2, 0)):            # worse, or equal: settle's business
        assert not restart.better(_a(), _info(1, rank), best, {}, [])


def _py(tmp_path, scores):
    """A stand-in for `python -m haslam.excite.rankpick --out OUT BOARD...`: scores by the board's text; logs its calls."""
    f = tmp_path / "rankpy"
    f.write_text(f"""#!{sys.executable}
import json, sys
i = sys.argv.index("--out")
bs = [x for x in sys.argv[i + 2:] if x.endswith(".kicad_pcb")]
open({str(tmp_path / 'calls')!r}, "a").write(json.dumps(len(bs)) + "\\n")
S = {scores!r}
json.dump(dict(done=True, scores={{b: dict(score=S.get(open(b).read().split("BOARD=")[1][0])) for b in bs}}), open(sys.argv[i + 1], "w"))
""")
    f.chmod(0o755)
    return f


def _run(tmp_path, monkeypatch, attempt, extra=(), work=True):
    from test_restart import FAKE_CLI
    b = tmp_path / "bin"
    b.mkdir()
    (b / "kicad-cli").write_text(FAKE_CLI)
    (b / "kicad-cli").chmod(0o755)
    inp = tmp_path / "in" / "board.kicad_pcb"
    inp.parent.mkdir()
    inp.write_text("(kicad_pcb OPEN=5)\n")
    (tmp_path / "work").mkdir()
    env = dict(os.environ, PATH=f"{b}:{os.environ['PATH']}", HASLAM_KICAD_WRAP="", **({"HASLAM_BUDGET": "work"} if work else {}))
    r = subprocess.run([sys.executable, str(Path(restart.__file__)), "--input", str(inp), "--output", str(tmp_path / "out.kicad_pcb"),
                        "--time", "200", "--parallel", "3", "--first-s", "25", "--max-attempts", "3", *extra, "--", attempt],
                       cwd=tmp_path / "work", env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    return (tmp_path / "out.kicad_pcb").read_text(), json.loads((tmp_path / "work/restarts/summary.json").read_text())


ONE_EACH = ": python -m haslam.route.cli; echo \"(kicad_pcb OPEN=0 BOARD=@SEED@)\" > @OUT@"


def test_a_batch_of_equal_boards_is_scored_once_by_default(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_RANK_PY", str(_py(tmp_path, {"0": [9.0], "1": [3.0], "2": [5.0]})))
    out, s = _run(tmp_path, monkeypatch, ONE_EACH)
    assert "BOARD=1" in out and s["best_attempt"] == 1
    assert (tmp_path / "calls").read_text().split() == ["3"]              # one process for the three boards
    assert [t["attempts"] for t in s["rank_ties"]] == [[0, 1, 2]] and s["rank_score_cpu_s"] >= 0


def test_a_board_that_a_better_rank_replaces_is_not_scored(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_RANK_PY", str(_py(tmp_path, {})))
    out, s = _run(tmp_path, monkeypatch, ': haslam.route.cli; n=@SEED@; echo "(kicad_pcb OPEN=$(( n == 2 ? 0 : 3 )) BOARD=$n)" > @OUT@')
    assert "BOARD=2" in out and not (tmp_path / "calls").exists() and "rank_ties" not in s


def test_without_a_working_haslam_or_switched_off_the_first_board_stays(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_RANK_PY", "/bin/false")
    out, _ = _run(tmp_path, monkeypatch, ONE_EACH)
    assert "BOARD=0" in out


def test_off_scores_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_RANK_PY", str(_py(tmp_path, {"1": [1.0], "0": [2.0]})))
    out, _ = _run(tmp_path, monkeypatch, ONE_EACH, extra=("--rank-score", "off"))
    assert "BOARD=0" in out and not (tmp_path / "calls").exists()


def test_another_routers_attempts_are_not_scored(tmp_path, monkeypatch):
    monkeypatch.setenv("HASLAM_RANK_PY", str(_py(tmp_path, {"1": [1.0], "0": [2.0]})))
    out, _ = _run(tmp_path, monkeypatch, ONE_EACH.replace("haslam.route.cli", "freerouting"))
    assert "BOARD=0" in out and not (tmp_path / "calls").exists()


def test_a_completion_first_run_chooses_between_its_phases_by_the_score(tmp_path, monkeypatch):
    # phase 1 and the module stage's phase 2 are both clean: phase 2 was kept whatever its copper
    monkeypatch.setenv("HASLAM_RANK_PY", str(_py(tmp_path, {"0": [1.0], "7": [2.0]})))
    out, s = _run(tmp_path, monkeypatch, ONE_EACH, extra=("--alt", ": haslam.joint.cli; echo \"(kicad_pcb OPEN=0 BOARD=7)\" > @OUT@"))
    assert "BOARD=0" in out and s["kept"] == 1 and s["rank_ties"]


def test_steps_within_the_margin_do_not_add_up_over_the_batches(tmp_path, monkeypatch):
    # three batches of one attempt, all left with 3 open: each 4 % worse on the rail than the kept one before, better cells
    monkeypatch.setenv("HASLAM_RANK_PY", str(_py(tmp_path, {"0": [20.0, 5.0], "1": [20.8, 4.0], "2": [21.6, 3.0]})))
    out, s = _run(tmp_path, monkeypatch, ONE_EACH.replace("OPEN=0", "OPEN=3"), extra=("--parallel", "1"))
    assert "BOARD=1" in out and s["rank_ties"][-1]["attempts"] == [0, 1, 2]
    assert (tmp_path / "calls").read_text().split() == ["2", "1"]         # what was scored is not scored again
