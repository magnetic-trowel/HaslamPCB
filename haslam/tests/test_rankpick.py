# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.rankpick: of finished boards of equal KiCad rank, the one with the better routed physics."""
import json

from haslam.excite import rankpick as RP
from haslam.excite import rankscore as RS


def test_the_first_board_stays_unless_a_later_one_is_clearly_better():
    s = lambda *v: dict(score=list(v), log=[False] * len(v))  # noqa: E731
    assert RP.pick([s(10.0), s(9.8), s(9.0)]) == 2          # 2 % does not decide, 10 % does
    assert RP.pick([s(10.0), s(9.8)]) == 0
    assert RP.pick([s(10.0), None, s(None), dict(error="x")]) == 0
    assert RP.pick([None, s(1.0)]) == 0                      # an unscored first board: nothing decides against it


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


def test_choose_asks_nothing_for_one_board_or_without_time(tmp_path):
    assert RP.choose(["x"], tmp_path, 100) == (0, [None])
    assert RP.choose(["x", "y"], tmp_path, 0) == (0, [None, None])
    assert not (tmp_path / "rankpick.log").exists()


def test_boards_that_cannot_be_scored_keep_the_first(tmp_path):
    i, recs = RP.choose([tmp_path / "none1.kicad_pcb", tmp_path / "none2.kicad_pcb"], tmp_path, 120)
    assert i == 0 and all((r or {}).get("score", [None])[0] is None for r in recs)
