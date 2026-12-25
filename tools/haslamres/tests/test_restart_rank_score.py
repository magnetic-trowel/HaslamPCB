# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""restart.py --rank-score: attempts of equal KiCad rank ranked by a physics score (obd-solar FRICTION #55: restarts
ranked by KiCad alone; worst_rail_mohm computed and unused)."""
import argparse
import itertools
import json
import math
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import restart  # noqa: E402


def _a(**kw):
    d = dict(alt_env="", tiebreak="", tiebreak_margin=0.1, rank_score="score", rank_score_margin=0.05,
             rank_score_s=60.0, rank_wait=False)
    d.update(kw)
    return argparse.Namespace(**d)


def _info(k, rank):
    return dict(k=k, rank=list(rank), out=f"/tmp/a{k}/out.kicad_pcb")


def best(scores, margin=0.05, logs=None):
    return restart.best_scored(scores, margin, logs)


def test_the_first_element_that_differs_decides():
    assert best([[100.0, 3.0], [80.0, 9.0]]) == 1             # the rail decides first
    assert best([[100.0, 3.0], [102.0, 2.0]]) == 1            # within margin: the cells
    assert best([[100.0, 3.0], [102.0, 3.05]]) == 0
    assert best([[None, 3.0], [None, 2.0]]) == 1              # a value that no board has says nothing
    assert best([None, None]) == 0


def test_log_element_decides_on_its_difference():
    """cellquote's score is a sum of ln L + ln R: four cells each 15 % better must decide and one cell 0.1 %
    better must not, whatever the sum's magnitude (a relative margin decided the other way round)."""
    s0 = 4 * (math.log(5) + math.log(10))
    assert best([[s0], [s0 + 4 * math.log(0.85)]], logs=[True]) == 1
    assert best([[s0], [s0 + 4 * math.log(0.85)]]) == 0                 # unflagged: a ratio
    s1 = math.log(1.0) + math.log(1.02)
    assert best([[s1], [math.log(1.019)]], logs=[True]) == 0
    assert best([[50.0, s1 + 0.2], [50.0, s1]], logs=[False, True]) == 1


FOUR = [[20.0, {"c": 5.0}], [20.9, {"c": 4.9}], [21.9, {"c": 4.8}], [22.9, {"c": 4.7}]]


def _kept(monkeypatch, scores):
    """The attempts that restart.py keeps, over every order in which these boards of one rank can end."""
    monkeypatch.setattr(restart, "rank_score", lambda a, info, cache: scores[info["k"]])
    logs = {"rank:/tmp/a0/out.kicad_pcb:log": [False, True]}
    out = set()
    for order in itertools.permutations(range(len(scores))):
        tied = []
        for k in order:                                       # as the loop does: one more after each judgement
            tied.append(_info(k, (0, 0, 3, 2, 0)))
            kept = restart.pick_tied(_a(), tied, logs, [])
        out.add(kept["k"])
    return out


def test_the_board_kept_does_not_depend_on_the_order(monkeypatch):
    """Each rail within 5 % of the next and the cells a little better each time: pair by pair, each of the four could win,
    up to 14.5 % worse on the rail than the best."""
    assert _kept(monkeypatch, FOUR) == {1}                    # within 5 % of the best rail, and the better cells of those two


def test_a_board_without_a_rail_value_does_not_win_on_its_cells(monkeypatch):
    assert _kept(monkeypatch, [[20.0, {"c": 5.0}], [None, {"c": 4.0}]]) == {0}
    assert best([[20.0, {"c": 5.0}], [None, {"c": 4.0}], [15.0, {"c": 6.0}]], logs=[False, True]) == 2      # nor stops the others


def test_an_unknown_value_decides_neither_way(monkeypatch):
    # the lowest attempt is the one kept unless something measured beats it: a failed score is no evidence against it
    assert _kept(monkeypatch, [[None, {"c": 5.0}], [20.0, {"c": 4.0}]]) == {0}
    assert _kept(monkeypatch, [None, [20.0, {"c": 4.0}]]) == {0} and _kept(monkeypatch, [[20.0, {"c": 4.0}], None]) == {0}


def test_an_open_value_loses_to_any_number():
    """An open connection is known, and worse than any closed one; unlike null it counts against the board."""
    assert best([["open", 4.0], [900.0, 5.0]]) == 1 and best([[900.0, 5.0], ["open", 4.0]]) == 0
    assert best([["open", 5.0], ["open", 4.0]]) == 1          # open on both: the next element


def test_per_cell_scores_compare_the_cells_the_boards_have():
    """A cell no layout can quote does not switch the other cells' comparison off; a board without a quote that another one
    has is not compared (its sum would lack a term), and never wins by leaving it out."""
    a, b = {"x": 4.0, "y": None}, {"x": 3.0, "y": None}
    assert restart.paired(a, b) == (4.0, 3.0)
    assert best([[None, a], [None, b]], logs=[False, True]) == 1
    for lacks in ({"x": 1.0, "y": None}, {"x": 1.0}):
        assert best([[{"x": 4.0, "y": 4.0}], [lacks]], logs=[True]) == 0
    assert restart.paired({"y": None}, {"y": None}) == (None, None) and restart.paired(1.0, 2.0) == (1.0, 2.0)


def test_an_open_cell_never_beats_a_closed_one():
    """An open cell scored 10.0, a closed one of 80 nH and 400 mOhm 10.37: the open one won."""
    poor, good = round(math.log(80) + math.log(400), 4), 1.0
    for logs in ([True], None):
        assert best([[{"x": "open", "y": good}], [{"x": poor, "y": poor}]], logs=logs) == 1
        assert best([[{"x": poor, "y": poor}], [{"x": "open", "y": good}]], logs=logs) == 0
    # each has one open that the other closed: not comparable; the same one open: the rest decides
    assert best([[{"x": "open", "y": 9.0}], [{"x": 1.0, "y": "open"}]], logs=[True]) == 0
    assert best([[{"x": "open", "y": 4.0}], [{"x": "open", "y": 3.0}]], logs=[True]) == 1
    assert restart.paired({"x": "open", "y": 4.0}, {"x": "open", "y": 3.0}) == (4.0, 3.0)
    assert restart.paired({"x": "open"}, {"x": "open"}) == (None, None)


def test_the_tie_break_keeps_the_closed_board(monkeypatch):
    scores = {0: {"x": "open"}, 1: {"x": 10.37}}
    monkeypatch.setattr(restart, "tiebreak_score", lambda a, info, cache: scores[info["k"]])
    a = _a(alt_env="V=1", tiebreak="score", rank_score="")
    first, second = (dict(_info(k, (0, 0, 0, 0, 0)), arm=arm) for k, arm in ((0, "A"), (1, "B")))
    assert restart.better(a, second, first, {}, []) and not restart.better(a, first, second, {}, [])


def test_the_score_never_overrides_the_rank():
    kept = _info(0, (0, 0, 3, 2, 0))
    assert restart.better(_a(), _info(2, (0, 0, 2, 9, 0)), kept, {}, [])
    for rank in ((0, 0, 4, 0, 0), (0, 0, 3, 2, 0)):           # worse, or equal (pick_tied's business)
        assert not restart.better(_a(), _info(1, rank), kept, {}, [])


def _run(tmp_path, scores, extra=()):
    """restart.py on one attempt at a time, all left with 3 open, scored by a stand-in command: (kept board, summary)."""
    from test_restart import FAKE_CLI
    b = tmp_path / "bin"
    b.mkdir()
    (b / "kicad-cli").write_text(FAKE_CLI)
    (b / "kicad-cli").chmod(0o755)
    inp = tmp_path / "in" / "board.kicad_pcb"
    inp.parent.mkdir()
    inp.write_text("(kicad_pcb OPEN=5)\n")
    (tmp_path / "work").mkdir()
    f = tmp_path / "score.py"
    f.write_text(f"import json, sys\nk = int(open(sys.argv[1]).read().split('BOARD=')[1][0])\n"
                 f"json.dump(dict(score={scores!r}[k], log=[False, True]), open(sys.argv[2], 'w'))\n")
    env = dict(os.environ, PATH=f"{b}:{os.environ['PATH']}", HASLAM_KICAD_WRAP="", HASLAM_BUDGET="work")
    r = subprocess.run([sys.executable, restart.__file__, "--input", str(inp), "--output", str(tmp_path / "out.kicad_pcb"),
                        "--time", "200", "--parallel", "1", "--first-s", "25", "--max-attempts", str(len(scores)), *extra,
                        "--", 'echo "(kicad_pcb OPEN=3 BOARD=@SEED@)" > @OUT@'],
                       cwd=tmp_path / "work", env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stdout + r.stderr
    return (tmp_path / "out.kicad_pcb").read_text(), json.loads((tmp_path / "work/restarts/summary.json").read_text())


@pytest.mark.parametrize("scores, kept", [(FOUR, 1), ([[20.0, {"c": 5.0}], [None, {"c": 4.0}]], 0)])
def test_a_run_keeps_the_best_of_all_its_equal_boards(tmp_path, scores, kept):
    out, s = _run(tmp_path, scores, ("--rank-score", f"{sys.executable} {tmp_path / 'score.py'} @BOARD@ @OUT@"))
    assert f"BOARD={kept}" in out and s["best_attempt"] == kept


def test_without_the_option_the_first_board_stays(tmp_path):
    out, s = _run(tmp_path, FOUR)
    assert "BOARD=0" in out and s["best_attempt"] == 0
