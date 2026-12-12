# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import time, resource, numpy as np, sys
from haslam.stage.copper import _graph
from scipy.sparse.csgraph import dijkstra
import hashlib

rng = np.random.default_rng(192)
a = rng.random((300, 450)) > 0.03
cost = rng.uniform(1.0, 5.0, a.shape)
ts = []
td = []
for i in range(10):
    start = time.process_time()
    g, flat, idx = _graph(a, cost)
    ts.append(time.process_time() - start)
    start = time.process_time()
    dist, prev, _ = dijkstra(
        g, directed=True, indices=np.arange(30), min_only=True, return_predecessors=True
    )
    td.append(time.process_time() - start)
    del g
print(
    sys.argv[1],
    ts[0],
    np.median(ts[2:]),
    np.median(td[2:]),
    resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024,
    hashlib.sha256(dist.tobytes() + prev.tobytes()).hexdigest(),
)
