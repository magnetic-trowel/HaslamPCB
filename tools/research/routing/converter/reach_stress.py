# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare Elastic site clearance on sparse portals and a single long outlier, Linux."""
import hashlib
import resource
import time
from types import SimpleNamespace

import numpy as np
from haslam.elastic.plan import _Graph


def main():
    design = SimpleNamespace(min_width=.2, min_clearance=.15, nets={})
    rng = np.random.default_rng(17)
    for case in ("local", "long"):
        a = rng.uniform(0, 50, (1200, 2))
        b = a + rng.uniform(-2, 2, size=a.shape)
        if case == "long":
            a[0] = 0
            b[0] = 50
        sites = rng.uniform(0, 50, (1200, 2))
        g = SimpleNamespace(vxy=sites, P=len(a), pa=a, pb=b, mid=(a+b)/2)
        start = time.perf_counter()
        _Graph._build_reach(g, design)
        duration = time.perf_counter() - start
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
        digest = hashlib.sha256(b"".join(z.tobytes() for z in [g.vr_ptr, g.vr_p, g.vr_cut]))
        print(case, round(duration, 4), round(peak, 1), len(g.vr_p), digest.hexdigest())


if __name__ == "__main__":
    main()
