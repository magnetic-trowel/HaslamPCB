# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional two-strip site benchmark. Requires the Stage 08 ContactSheet."""
import argparse
import json
import resource
import time

import numpy as np
from shapely.geometry import box

from haslam.stage.contact_sheet import ContactSheet
from haslam.stage.port_moves import SiteBank, buck_spectrum, impedances, resistance, solve


def fixture(family, seed):
    rng = np.random.default_rng(seed)
    positions = [(x, y) for x in (3, 5, 7, 9, 11, 13) for y in (1, 3)]
    specific = 10.**rng.uniform(*((-5.5, -3.4) if family == "slots" else (-5., -3.)))
    sheets = []
    for side in [0, 1]:
        metal = box(0, 0, 16, 4)
        for x in rng.choice([3.9, 5.9, 7.9, 9.9, 11.9, 13.9], 3, replace=False):
            y = rng.uniform(1, 3.6)
            metal -= box(x-.29, 0, x+.29, y) if rng.integers(2) else box(x-.29, 4-y, x+.29, 4)
        if family == "slots":
            for x in [4.9, 8.9, 12.9]:
                metal -= box(x-.26, 1.48, x+.26, 2.52)
        pins = [(.9, 2), (15, 2), (2, 2)]
        if family != "parallel":
            pins = [(.9, 1+2*side), (15, 1+2*side), (2, 2)]
            if side and seed % 2:
                pins[0], pins[1] = pins[1], pins[0]
        masks = [box(x-.35, y-.32, x+.35, y+.32) for x, y in pins+positions]
        sheets.append((metal, masks, rng.choice([.018, .035, .07])))
    return sheets, specific


def scenarios(slots):
    n, hz = (128, 180000) if slots else (64, 400000)
    ac, tail = buck_spectrum(1.2, 3., .6, n)
    sources = [(.003, 1e-9, None), (.03, 150e-9, None)]
    caps = [(.02, 3e-9, 47e-6), (.003, .7e-9, 4.7e-6)]
    if slots:
        sources.append((.001, 67e-9, None))
        caps = [(.25, 8e-9, 220e-6), (.002, 2e-9, 10e-6)]
    cases = [([1.2, 0., 0.], ac[:, 0], impedances(hz*np.arange(1, n+1), [s, *caps]),
              np.empty((n, 0))) for s in sources]
    return cases, tail[0]


def trial(family, seed, pitch):
    sheets, rho = fixture(family, seed)
    d = np.array([[1, -1, 0, 0], [0, -1, 1, 0], [0, -1, 0, 1]])
    args, tail = scenarios(family == "slots")

    def make(m, w, t):
        return ContactSheet(m, w, pitch_mm=pitch, thickness_mm=t)

    start = time.perf_counter()
    banks = [SiteBank(make(*m), 3, d, specific=rho) for m in sheets]
    times = dict(setup=time.perf_counter()-start)
    predictions = {}
    matrices = {}
    for name, settings in [("uniform", {}), ("one", dict(steps=1)), ("two", dict(steps=2)),
                           ("exact", dict(exact=True)), ("direct", None)]:
        t = time.perf_counter()
        if settings is None:
            rows = [[resistance(make(m, w[:3]+[w[j]], th), d, groups=list(range(4)),
                                specific=rho, leads=0.)[0] for m, w, th in sheets] for j in range(3, 15)]
        else:
            rows = [[b.project((None, j), **settings) for b in banks] for j in range(3, 15)]
        times[name] = time.perf_counter()-t
        matrices[name] = np.array(rows)
        predictions[name] = [max(solve(sum(pair), *case).loss_W for case in args) for pair in rows]
    initial = [solve(sum(matrices["uniform"][4]), *case) for case in args]
    for frozen, key in [(True, "frozen"), (False, "gradient")]:
        predictions[key] = [
            max(b.loss_W + b.predict(sum(pair), gained_mm2=0., lost_mm2=0.,
                                     matched=True, frozen=frozen).delta["loss"] for b in initial)
            for pair in matrices["uniform"]]
    error = abs(matrices["direct"]-matrices["exact"]).max()
    if error > 1e-8:
        raise ArithmeticError("inconsistent contact solve")
    return dict(loss_W=predictions, seconds=times, error_ohm=error, omitted_A2=tail,
                maxrss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("family", choices=["parallel", "flip", "slots"])
    p.add_argument("seeds", nargs="+", type=int)
    opt = p.parse_args()
    for i in opt.seeds:
        for h in (.25, .125):
            row = dict(family=opt.family, seed=i, pitch_mm=h)
            try:
                row.update(trial(opt.family, i, h))
            except (ArithmeticError, ValueError, RuntimeError) as exc:
                row["unsupported"] = str(exc)
            print(json.dumps(row), flush=True)
