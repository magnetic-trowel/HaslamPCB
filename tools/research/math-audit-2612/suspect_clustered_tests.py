# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""stats.paired under the null with boards clustered by repository: every repository shifts all of its boards the
same way (B better or worse, at random, mean zero), so there is no method effect. The share of trials with p < 0.05
is the false-positive rate: 0.05 when the test's unit matches the data's, far above it when boards of one
repository are counted as independent."""
import os
import random
import sys

_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))
sys.path.insert(0, os.path.join(_ROOT, 'bench/src'))
from haslambench import stats  # noqa: E402


def trial(rng, repos, per, binary):
    a, b, cl = {}, {}, {}
    for r in range(repos):
        s = rng.choice((1, -1))
        for k in range(per):
            bd = f"r{r}b{k}"
            cl[bd] = f"r{r}"
            moved = rng.random() < 0.5
            if binary:
                a[bd], b[bd] = (not moved or s < 0), (not moved or s > 0)
            else:
                a[bd] = 0.5
                b[bd] = 0.5 + (s * rng.uniform(0.05, 0.3) if moved else rng.uniform(-0.02, 0.02))
    return a, b, cl


if __name__ == '__main__':
    rng = random.Random(1)
    n = 400
    for repos, per in ((12, 8), (16, 1), (16, 3)):
        for binary in (True, False):
            hit_cl = hit_bd = 0
            for t in range(n):
                a, b, cl = trial(rng, repos, per, binary)
                hit_cl += stats.paired(a, b, clusters=cl, binary=binary, seed=t)['p'] < 0.05
                hit_bd += stats.paired(a, b, binary=binary, seed=t)['p'] < 0.05
            print(f"{repos} repos x {per} boards, {'binary' if binary else 'fractional'}: p < 0.05 in "
                  f"{hit_cl / n:.3f} of trials with clusters, {hit_bd / n:.3f} with the board as unit")
