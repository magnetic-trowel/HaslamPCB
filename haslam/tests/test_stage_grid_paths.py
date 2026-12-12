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
