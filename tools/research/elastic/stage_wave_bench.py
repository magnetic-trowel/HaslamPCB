# SPDX-License-Identifier: GPL-3.0-or-later
"""Cost and memory of one masked, weighted, multilayer terminal search in a fresh process."""
import argparse
import json
import resource
import time

import numpy as np
from scipy.sparse.csgraph import dijkstra
from haslam.stage.escape import _grid3
from haslam.stage.wave import nearest


def run(arm):
    rng = np.random.default_rng(103)
    masks = np.ones((4, 200, 240), dtype=bool)
    masks[:, 12:182:18, 30:185] = False
    via = rng.random(masks.shape[1:]) > .4
    cost = 1. + .2 * rng.random(masks.shape)
    seeds = np.arange(8)
    goal = 3 * via.size + 121 * masks.shape[2] + 110
    target = np.full(masks.size, np.inf)
    target[goal] = 0.
    # Warm the compiler in both processes.
    nearest(masks, via, cost, 12., seeds, target)
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    times = []
    for _ in range(5):
        start = time.process_time()
        if arm == "sparse":
            graph, offs, ids, _ = _grid3(dict(enumerate(masks)), via, dict(enumerate(cost)), 12.)
            dist, pred, src = dijkstra(graph, directed=True, indices=seeds, min_only=True, return_predecessors=True)
            price = dist[offs[3] + ids[3][121, 110]]
            del graph, dist, pred, src
        else:
            end, pred, price = nearest(masks, via, cost, 12., seeds, target)
            assert end == goal
            del pred
        times.append(time.process_time() - start)
    print(json.dumps(dict(arm=arm, price=price, cpu_s=times, median_s=np.median(times),
                          warmed_peak_kib=before, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=("sparse", "implicit"))
    run(parser.parse_args().arm)
