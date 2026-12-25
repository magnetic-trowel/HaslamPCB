# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.excite.rankscore ranks layouts by what their copper does with the board's currents: open, limit, watts."""
import json
from types import SimpleNamespace

import pytest

from hotloop_fixtures import plane_fills, write_hotloop_board
from haslam.excite import cellquote as CQ
from haslam.excite import rankscore as RS
from haslam.route import critical_recheck as CR


def _rb(refs):
    return SimpleNamespace(fp={r: SimpleNamespace(ref=r) for r in refs},
                           graph=lambda net: SimpleNamespace(pad_node={(r, "1"): [0] for r in refs}))


def _flow(monkeypatch, paths, inj):
    monkeypatch.setattr(CR, "_rail_paths", lambda rb, brief: [("V5", "J1", paths)])
    return CR.rail_flow(_rb(["J1", *paths]), {}, inj)["V5"]


def test_a_shared_piece_carries_both_loads_and_a_capacitor_none(monkeypatch):
    trunk, a, b, c = ("t", 0.010), ("a", 0.020), ("b", 0.030), ("c", 5.0)
    f = _flow(monkeypatch, {"U1": [trunk, a], "U2": [trunk, b], "C1": [trunk, c]}, {"J1.1": 3.0, "U1.1": -2.0, "U2.1": -1.0})
    assert set(f["loads"]) == {"U1", "U2"}
    assert f["loads"]["U1"]["drop_V"] == pytest.approx(0.010 * 3 + 0.020 * 2)
    assert f["loss_W"] == pytest.approx(0.010 * 9 + 0.020 * 4 + 0.030 * 1)


def test_a_load_without_copper_is_open_and_a_negative_rail_reads_the_same(monkeypatch):
    f = _flow(monkeypatch, {"U1": [("a", 0.02)], "U2": None, "C1": None}, {"J1.1": -3.0, "U1.1": 2.0, "U2.1": 1.0})
    assert f["open"] == ["U2"] and f["loads"]["U1"]["drop_V"] == pytest.approx(0.04)


def test_the_rail_that_carries_the_current_decides(monkeypatch, tmp_path):
    """Rail A feeds 3 A, rail B a 1 mA reference. X: A 40 mOhm, B 300; Y: A 80, B 280. The largest mOhm chose Y,
    which burns twice the watts."""
    part = dict(X=dict(open=0, limit=0.4, watts=9 * 0.040 + 1e-6 * 0.3), Y=dict(open=0, limit=0.8, watts=9 * 0.080 + 1e-6 * 0.28))
    monkeypatch.setitem(RS.PARTS, "rail", part.get)
    monkeypatch.setitem(RS.PARTS, "cell", lambda p: dict(open=0, limit=0.0, watts=0.0))
    s = {}
    for k in part:
        assert RS.main([k, "--score-out", str(tmp_path / k)]) == 0
        s[k] = json.loads((tmp_path / k).read_text())["score"]
    assert s["X"][:2] == s["Y"][:2] == [0, 1.0] and s["X"][2] < s["Y"][2]


def test_a_failed_quote_leaves_no_score_and_a_cell_no_copper_can_quote_none_out(monkeypatch):
    ok = dict(source="a", state="ok", loss_W=0.1, overshoot_u=1.5)
    rows = []
    monkeypatch.setattr(CQ, "quote_cells", lambda *a, **k: rows)
    rows[:] = [ok, dict(source="b", state="not_computed", any_copper=True), dict(source="c", state="open")]
    assert RS.cell("x.kicad_pcb") == dict(open=1, limit=1.5, watts=0.1)
    for state in ("invalid", "not_computed"):
        rows[:] = [ok, dict(source="b", state=state)]
        assert RS.cell("x.kicad_pcb") is None
    assert RS.shared([None, dict(open=0, limit=0, watts=0)]) == [None] * 3


def test_a_quotes_watts_are_the_evaluators(monkeypatch, tmp_path):
    from haslam.excite.evaluate import evaluate
    monkeypatch.setattr(CR, "fills_of", lambda p: plane_fills())
    p = str(write_hotloop_board(tmp_path, "closed"))
    (q,) = CQ.quote_cells(p, pitch=0.125, log=lambda *a: None)
    ev = evaluate(p, pitch=0.25, fills=plane_fills(), log=lambda *a: None, dc=False, cell_pitch=0.125)
    w = {o["id"]: o["values"][0] for o in ev["observations"] if o["id"] in ("loss.loop", "loss.loop_ac")}
    assert q["loss_W"] == pytest.approx(sum(w.values()), rel=0.25)
    assert q["overshoot_u"] == pytest.approx(next(h["u"] for h in ev["harms"] if h["kind"] == "overshoot"), rel=0.25)
