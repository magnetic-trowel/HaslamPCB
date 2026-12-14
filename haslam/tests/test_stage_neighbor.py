# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

from haslam.stage.neighbor import audit, balanced, source_weights


def rows(loss=4):
    return {(p, s): ([[loss, 1, 2], [2, 1, 2]], 4)
            for p in (.32, .16) for s in ("a", "b")}


def check(r):
    return audit(rows(), r, path_limit_K=5, board_limit_K=5)["reasons"]


@pytest.mark.parametrize("index,reason", list(enumerate(["individual loss", "individual drop",
                                                    "individual path rise"])))
def test_hidden(index, reason):
    r = rows(2)
    assert not check(r)
    r[.32, "b"][0][1][index] += .01
    assert check(r) == [reason]


def test_heat_and_resolution():
    r = rows(2)
    r[.16, "a"] = rows(3.9)[.16, "a"][0], 6
    assert check(r) == ["board limit", "state hotter", "unresolved gain"]
    del r[.16, "a"]
    with pytest.raises(ValueError):
        check(r)
    with pytest.raises(ValueError):
        check(rows(None))
    with pytest.raises(ValueError):
        check(rows(np.inf))


def test_relative_minimax():
    def rail(k):
        return SimpleNamespace(solve=lambda w: (np.array([sum(k / w)]), -k[None] / w**2))

    a, b = rail(np.array([4., 1.])), rail(np.array([1., 4.]))
    c = SimpleNamespace(x=[0, 1], total=4, low=1, slew=np.array([2.]), rails=[a, b])
    assert balanced(c) == pytest.approx([8/3, 4/3], abs=1e-5)
    c.rails.reverse()
    assert balanced(c) == pytest.approx([4/3, 8/3], abs=1e-5)
    c.rails = [a, a]
    assert balanced(c) == pytest.approx([2, 2])


def test_peak_weights():
    from haslam import materials as mat

    grid = SimpleNamespace(active=np.array([[True, True, False]]))
    t = np.array([[[4., 4., 7.]]])
    net = SimpleNamespace(solve_shifted=lambda x, y, **kw: (x, y))
    state = dict(converged=True)
    scene = SimpleNamespace(grid=grid, q=t, s=[], plan=dict(ambient=mat.T_REF_C + 1),
                            _network=lambda: net, _steady=lambda n: (t, [], t, [], state))
    np.testing.assert_allclose(source_weights(scene), np.array([[[.5, .5, 0]]]) *
                               (1 + 5 * mat.ALPHA_CU))
    state["converged"] = False
    with pytest.raises(ValueError):
        source_weights(scene)


def test_independent_scope(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_neighbor import rank_within_scope

    moves = [("neck", (n,), i, dict(stress=k)) for n, i, k in
             [("A", 6, "output_stress"), ("B", 5, "dc_screen"),
              ("C", 1, "output_stress"), ("D", 2, "dc_screen"), ("E", 0, "dc_screen")]]
    ranked = rank_within_scope(moves, 4, lambda m: m[2])
    assert [m[2] for m in ranked] == [6, 2, 1, 5, 0]


def test_protected_selection():
    from haslam.stage.neighbor import select

    candidates = dict(balance=rows(3), shape=rows(2), failed=None)
    limits = dict(path_limit_K=5, board_limit_K=5)
    assert select(rows(), candidates, **limits)[0] == "shape"
    candidates["shape"][.16, "a"] = rows(2.9)[.16, "a"]
    winner, records = select(rows(), candidates, **limits)
    assert winner == "balance"
    assert records["failed"]["reasons"]
    assert select(rows(), {"tie": rows()}, **limits)[0] is None


def test_preview_keeps_unknown_neighbor(monkeypatch):
    from shapely.geometry import box
    from haslam.stage import copper, dc_screen, neighbor, thermal

    monkeypatch.setattr(thermal, "Grid", lambda *args: SimpleNamespace(sites={}))
    monkeypatch.setattr(copper, "net_clearance", lambda *args: .2)
    monkeypatch.setattr(dc_screen, "screen", lambda *args, **kw: [])
    board = SimpleNamespace(stackup=SimpleNamespace(copper=["F.Cu"]))
    fills = {"A": {"F.Cu": [box(0, 0, 1, 1)]}, "B": {"F.Cu": [box(2, 0, 3, 1)]}}
    result = neighbor.preview(board, fills, [], {}, "A", "F.Cu", box(0, 0, 1.9, 1))
    assert result["B"]["area_mm2"] == pytest.approx(-.1)
    assert result["B"]["state"] == "unresolved" and "delta_W" not in result["B"]
    assert fills["B"]["F.Cu"][0].area == 1


def test_matched_transfer(monkeypatch):
    from haslam.stage import neighbor

    class Scene:
        grid = SimpleNamespace(spec=(1, 2), names=["F"], active=np.array([True]))
        refs = []
        plan = {"ambient": 25}

        def solve(self):
            return dict(state="estimated", peak_rise_K=self.k * self.q.item())

    a, b = Scene(), Scene()
    a.k, b.k = 4, 3
    a.q, b.q = np.array([1.]), np.array([1.1])
    monkeypatch.setattr(neighbor, "source_weights", lambda scene: scene.k)
    assert neighbor.peak_change(a, b)["delta_K"] == pytest.approx(-.7)
    assert b.q.item() == 1.1
    b.refs = ["U1"]
    with pytest.raises(ValueError):
        neighbor.peak_change(a, b)
