# SPDX-License-Identifier: GPL-3.0-or-later
"""The directed search over the symmetric grid preserves distances and paths."""
import numpy as np
import pytest
from scipy.sparse.csgraph import dijkstra
from haslam.stage.copper import _graph, _geodesic, _route, _route_cost, _route_many, _route_pts


@pytest.mark.parametrize("weighted", [True, False])
def test_grid_symmetry_and_paths(weighted):
    rng = np.random.default_rng(931)
    for _ in range(10):
        mask = rng.random((31, 47)) > 0.23
        mask[1, :5] = mask[-2, -3] = True
        cost = rng.uniform(1, 5, mask.shape) if weighted else None
        graph, _, index = _graph(mask, cost)
        assert (graph != graph.T).nnz == 0
        keys = dict(indices=index[1, :5], min_only=True, return_predecessors=True)
        reference = dijkstra(graph, directed=False, **keys)
        for new, old in zip(dijkstra(graph, directed=True, **keys), reference):
            np.testing.assert_array_equal(new, old)


def test_grid_wall():
    allowed = np.ones((20, 30), dtype=bool)
    allowed[:, 12] = False
    start = np.zeros_like(allowed)
    end = np.zeros_like(allowed)
    start[6, 2] = end[6, 19] = True
    assert _route(allowed, start, end) is None
    assert _route_pts(allowed, start, end) is None
    assert _route_many(allowed, start, [end]) == [None]
    assert _route_cost(allowed, start, [end], np.ones(allowed.shape)) == [None]
    assert np.isinf(_geodesic(allowed, start)[end]).all()
    allowed[6, 12] = True
    assert _route(allowed, start, end).sum() == 18
    assert _geodesic(allowed, start)[end].item() == 17


def test_weighted_target_cannot_bridge_wall():
    mask = np.ones((5, 11), bool)
    mask[:, 5] = False
    src, blocker, end = [np.zeros_like(mask) for _ in range(3)]
    src[2, 0] = blocker[2, 5] = end[2, 10] = True
    a, b = _route_cost(mask, src, [blocker, end], np.ones(mask.shape))
    assert a[1] == 5 and b is None
    mask[0, 5] = True
    cost = np.ones(mask.shape)
    _, second = _route_cost(mask, src, [blocker, end], cost)
    assert second[0][0, 5] and not second[0][2, 5]
    assert second[1] == _route_cost(mask, src, [end], cost)[0][1]


def test_weighted_nearest_agrees_with_independent_searches():
    rng = np.random.default_rng(421)
    for _ in range(16):
        mask = rng.random((31, 28)) > .3
        cost = rng.integers(0, 4, mask.shape).astype(float)
        src = rng.random(mask.shape) < .005
        targets = [rng.random(mask.shape) < .015 for _ in range(5)]
        options = _route_cost(mask, src, targets, cost, nearest=True)
        single = [_route_cost(mask, src, [t], cost)[0] for t in targets]
        def best(rows):
            return min(((r[1], i) for i, r in enumerate(rows) if r is not None), default=None)
        assert best(options) == best(single)


@pytest.mark.parametrize("weighted", [True, False])
def test_large_grid_csr_exact(weighted, monkeypatch):
    pytest.importorskip("numba")
    monkeypatch.delenv("HASLAM_NO_NUMBA", raising=False)
    from haslam.stage import grid_csr
    from haslam.stage.copper import _graph_coo
    calls = []
    build = grid_csr.build
    monkeypatch.setattr(grid_csr, "build", lambda *args: calls.append(1) or build(*args))
    rng = np.random.default_rng(176)
    mask = rng.random((160, 180)) > .18
    cost = rng.uniform(.25, 3., mask.shape) if weighted else None
    graph, flat, index = _graph(mask, cost)
    assert calls, "the numba build was not used"
    ref = _graph_coo(index, cost, len(flat))
    for part in ("indptr", "indices", "data"):
        np.testing.assert_array_equal(getattr(graph, part), getattr(ref, part))


def test_large_grid_respects_no_numba(monkeypatch):
    from haslam.stage import copper
    monkeypatch.setenv("HASLAM_NO_NUMBA", "1")
    marker = object()
    monkeypatch.setattr(copper, "_graph_coo", lambda *args: marker)
    assert _graph(np.ones((160, 160), bool))[0] is marker


def test_large_grid_uses_numba_by_default(monkeypatch):
    """With numba installed, a large grid is built by the numba kernel, not the plain COO build."""
    pytest.importorskip("numba")
    from haslam.stage import copper
    monkeypatch.delenv("HASLAM_NO_NUMBA", raising=False)
    monkeypatch.setattr(copper, "_graph_coo", lambda *args: pytest.fail("plain build used"))
    assert _graph(np.ones((160, 160), bool))[0].shape == (160 * 160, 160 * 160)


def test_large_grid_without_numba_uses_the_plain_build(monkeypatch):
    """numba is an optional dependency: when it cannot be imported, the plain build."""
    import builtins
    from haslam.stage import copper
    monkeypatch.delenv("HASLAM_NO_NUMBA", raising=False)
    monkeypatch.delitem(__import__("sys").modules, "haslam.stage.grid_csr", raising=False)
    real = builtins.__import__

    def no_numba(name, *args, **kw):
        if name == "numba" or name.startswith("numba."):
            raise ImportError("no numba")
        return real(name, *args, **kw)
    monkeypatch.setattr(builtins, "__import__", no_numba)
    marker = object()
    monkeypatch.setattr(copper, "_graph_coo", lambda *args: marker)
    assert _graph(np.ones((160, 160), bool))[0] is marker
