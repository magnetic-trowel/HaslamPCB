# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.rankpick: of finished boards of equal KiCad rank, the one with the better routed physics."""
import itertools
import json

from haslam.excite import rankpick as RP
from haslam.excite import rankscore as RS


def _s(*v, logs=None):
    return dict(score=list(v), log=logs or [False] * len(v))


def test_the_first_board_stays_unless_another_is_clearly_better():
    assert RP.pick([_s(10.0), _s(9.8), _s(9.0)]) == 2          # 2 % does not decide, 10 % does
    assert RP.pick([_s(10.0), _s(9.8)]) == 0
    assert RP.pick([_s(10.0), None, _s(None), dict(error="x")]) == 0
    assert RP.pick([None, None]) == 0


def test_small_steps_do_not_add_up_and_the_order_does_not_matter():
    """Rail 20.0 / 20.9 / 21.9 / 22.9 mOhm, each within 5 % of the next, cells a little better each time: compared pair by
    pair the last won, 14.5 % worse on the rail, and which one won changed with the order."""
    boards = dict(A=(20.0, 5.0), B=(20.9, 4.9), C=(21.9, 4.8), D=(22.9, 4.7))
    kept = {o[RP.pick([_s(*boards[x], logs=[False, True]) for x in o])] for o in itertools.permutations(boards)}
    assert kept == {"B"}                                       # A and B are within 5 % of the best rail, B has the better cells
    assert {o[RP.pick([_s(x) for x in o])] for o in itertools.permutations((10.0, 9.4, 8.0))} == {8.0}


def test_a_board_without_a_value_the_others_have_does_not_win():
    a, b = _s(20.0, 5.0, logs=[False, True]), _s(None, 4.0, logs=[False, True])
    assert RP.pick([a, b]) == 0 and RP.pick([b, a]) == 1
    assert RP.pick([None, _s(1.0)]) == 1
    assert RP.pick([_s(None, 5.0), _s(None, 4.0)]) == 1        # neither has it: the next element decides


def test_a_rail_that_does_not_reach_a_load_has_no_value(monkeypatch):
    """The unrouted load was left out of the worst rail, so losing its copper read as a better rail."""
    from haslam.board import kicad_file
    from haslam.circuit import brief
    from haslam.route import critical_recheck
    monkeypatch.setattr(kicad_file, "load", lambda p: None)
    monkeypatch.setattr(brief, "build", lambda b: {})
    rails = dict(routed=dict(U1=12.0, U2=40.0), cut=dict(U1=12.0, U2=None))
    for name, res in rails.items():
        monkeypatch.setattr(critical_recheck, "board_physics", lambda *a, res=res, **k: dict(_rails=dict(V5=res)))
        assert RS.rail_mohm("x") == dict(routed=40.0, cut=None)[name]


def test_a_cell_that_was_not_computed_is_no_score():
    """It counted as 0: better than any real cell above 1 nH and 1 mOhm."""
    from haslam.excite import cellquote
    ok = dict(source="a", state="ok", L_nH=5.0, R_mohm=10.0)
    assert cellquote.score([ok]) > 0
    assert cellquote.score([dict(source="a", state="not_computed")]) is None
    assert cellquote.score([ok, dict(source="b", state="not_computed")]) is None


def test_the_limit_is_counted_work_when_the_run_counts_work(monkeypatch, tmp_path):
    """Two counted seconds per board, a limit of three: two boards are scored, whatever the clock on the wall says."""
    from haslam import budget
    now = [0.0]
    monkeypatch.setattr(budget, "now", lambda: now[0])
    monkeypatch.setattr(RP, "score", lambda b: (now.__setitem__(0, now[0] + 2.0), _s(1.0))[1])
    out = tmp_path / "o.json"
    assert RP.main(["--out", str(out), "--time", "3", "a", "b", "c", "d"]) == 0
    r = json.loads(out.read_text())
    assert list(r["scores"]) == ["a", "b"] and r["done"]


def test_the_command_scores_every_board_and_one_failure_does_not_stop_it(monkeypatch, tmp_path):
    def rail(p):
        if p == "bad":
            raise ValueError("no board")
        return {"a": 40.0, "b": 20.0}[p]
    monkeypatch.setattr(RS, "PARTS", dict(rail=rail, cell=lambda p: 0.0))
    monkeypatch.setattr(RS, "SHARED", (), raising=False)
    out = tmp_path / "o.json"
    assert RP.main(["--out", str(out), "a", "bad", "b"]) == 0
    r = json.loads(out.read_text())
    assert r["pick"] == 2 and r["scores"]["b"]["score"][0] == 20.0 and r["scores"]["bad"]["score"][0] is None


def test_counted_work_never_decides_on_a_scoring_the_wall_clock_cut(monkeypatch, tmp_path):
    from haslam import budget
    real = RP.proc.start
    code = ("import json, sys, time; json.dump(dict(scores={'b': dict(score=[1.0]), 'a': dict(score=[9.0])}, done=False), "
            f"open({str(tmp_path / 'rankpick.json')!r}, 'w')); time.sleep(60)")
    monkeypatch.setattr(RP.proc, "start", lambda argv, **kw: real([RP.sys.executable, "-c", code], **kw))
    for mode, kept in (("time", 1), ("work", 0)):
        monkeypatch.setattr(budget, "work_mode", lambda mode=mode: mode == "work")
        assert RP.choose(["a", "b"], tmp_path, 3)[0] == kept


def test_choose_asks_nothing_for_one_board_or_without_time(tmp_path):
    assert RP.choose(["x"], tmp_path, 100) == (0, [None])
    assert RP.choose(["x", "y"], tmp_path, 0) == (0, [None, None])
    assert not (tmp_path / "rankpick.log").exists()


def test_boards_that_cannot_be_scored_keep_the_first(tmp_path):
    i, recs = RP.choose([tmp_path / "none1.kicad_pcb", tmp_path / "none2.kicad_pcb"], tmp_path, 120)
    assert i == 0 and all((r or {}).get("score", [None])[0] is None for r in recs)
