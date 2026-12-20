# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare CSR build and Dijkstra CPU times on a weighted grid."""

import numpy as np
import time
import statistics
from haslam.stage.copper import _graph
from scipy.sparse.csgraph import dijkstra


def main():
    allow = np.ones((300, 450), bool)
    allow[90:280:15, 50:390] = False
    cost = np.ones(allow.shape)
    cost[20:270, 220:225] = 2.25
    timings = [[], [], []]
    for i in range(8):
        t = time.process_time()
        G, flat, idx = _graph(allow, cost)
        timings[0].append(time.process_time() - t)
        for direct in [False, True]:
            t = time.process_time()
            sol = dijkstra(
                G, directed=direct, indices=idx[12, 80:90], min_only=True, return_predecessors=True
            )
            timings[int(direct) + 1].append(time.process_time() - t)
            if not direct:
                baseline = sol
            else:
                assert all(np.array_equal(a, b) for a, b in zip(sol, baseline))
    print(G.shape, G.nnz, [statistics.median(row) for row in timings])


if __name__ == "__main__":
    main()
