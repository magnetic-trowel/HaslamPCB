# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce a two-electrode, two-layer comparison with Stage 08 installed."""
import argparse
import itertools
import json
import time
import sys

import numpy as np
from shapely.geometry import box

from haslam.stage.contact_stack import Barrel, ContactStack
from haslam.stage.joint_ports import JointBank, prioritize
from haslam.stage.port_moves import buck_spectrum, impedances, resistance, solve


def _peak_rss():
    if sys.platform != "linux":
        return None
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def fixture(seed, pitch):
    rng = np.random.default_rng(seed)
    sheets = {s: (box(0, 0, 8, 4), float(rng.choice([.018, .035, .07]))) for s in 'AB'}
    vias = [Barrel(str(i), (x, y), .3, float(rng.uniform(.015, .03)), 1.5, 'A', 'B')
            for i, (x, y) in enumerate([(2, .55), (4, 3.45), (6, .55)])]
    points = [(0.5, 2), (7.5, 2), (2, 2), (4, 1), (6, 2), (3, 3), (5, 1), (5, 3)]
    tags = list(zip('ABAABABB', '01234567'))
    wet = {k: (s, box(x-.34, y-.34, x+.34, y+.34))
           for (s, k), (x, y) in zip(tags, points)}

    def make(keys):
        return ContactStack(sheets, {k: wet[k] for _, k in keys}, vias, pitch_mm=pitch)

    drives = np.array([[1, -1, 0, 0], [0, -1, 1, 0], [0, -1, 0, 1]])
    ac, _ = buck_spectrum(1.2, 3, .6, 64)
    cases = [([1.2, 0, 0], ac[:, 0], impedances(180000*np.arange(1, 65), [
        (.01, l, None), (rng.uniform(.001, .01), 1e-9, 10e-6),
        (rng.uniform(.001, .01), 2e-9, 22e-6)]), np.zeros((64, 0))) for l in [1e-9, 90e-9]]
    specific = 10.**rng.uniform(-5, -3)
    poses = {p: {'foil': tuple(tags[i] for i in p)}
             for p in itertools.product(range(2, 5), range(5, 8))}
    return make, tags, drives, cases, specific, poses


def benchmark(seed, pitch, ceiling):
    make, tags, drives, cases, specific, poses = fixture(seed, pitch)
    base = (2, 5)
    start = time.monotonic()
    bank = JointBank(make(tags), 2, drives, specific=specific)
    ready = time.monotonic()
    limits = {('foil', s): ceiling for s in bank.spans}
    rows = prioritize({'foil': bank}, poses, base, cases, limits)
    done = time.monotonic()
    predicted = {k: bank.project(v['foil']) for k, v in poses.items()}
    reference_start = time.monotonic()
    errors, amps, costs, pressure = [], [], {}, {}
    for key, pose in poses.items():
        sites = pose['foil']
        r, result = resistance(make(tags[:2]+list(sites)), drives, groups=range(4),
                               specific=specific, leads=0.)
        p = predicted[key]
        errors.append(abs(p.matrix-r).max())
        amps.append(abs(p.transfer-result.barrel_A).max())
        responses = [solve(r, *case) for case in cases]
        costs[key] = np.array([response.loss_W for response in responses])
        pressure[key] = max(max(response.rms(result.barrel_A)) for response in responses)
    direct = time.monotonic()-reference_start
    additive = {k: costs[k[0], 5]+costs[2, k[1]]-costs[base] for k in costs}
    best = min(costs, key=lambda k: max(costs[k]))
    blind = min(costs, key=lambda k: max(additive[k]))
    first = next(iter(rows))
    return dict(seed=seed, peak_rss_KiB=_peak_rss(),
                setup=ready-start, screen=done-ready, reference=direct,
                error_ohm=float(max(errors)), error_A=float(max(amps)),
                additive_regret_W=float(max(costs[blind])-max(costs[best])),
                blocked=bool(pressure[first] > ceiling), first=first, minimum=best, additive=blind, peak_A=float(pressure[first]),
                overload_count=sum(bool(r['overloaded']) for r in rows.values()),
                correct=first == min(costs, key=lambda k: (pressure[k] > ceiling, max(costs[k]))))


def films(seed, pitch):
    """Two independent, mirrored stacks. Vary only the contact film."""
    from haslam.stage.joint_ports import periodic

    make, tags, d, _, _, poses = fixture(seed, pitch)
    model = make(tags)
    for rho in [1e-6, 5e-5, 1e-3]:
        rail = JointBank(model, 2, d, specific=rho)
        ground = JointBank(make(tags), 2, -d, specific=rho)
        rows = {}
        for key, sites in poses.items():
            a = rail.project(sites['foil'])
            b = ground.project(sites['foil'])
            values = []
            for inductance in [1e-9, 90e-9]:
                case = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000.,
                            resistance_ohm=np.diag([0, .01, .003, .005]),
                            inductance_H=np.diag([0, inductance, 1e-9, 2e-9]),
                            capacitance_F=[10e-6, 22e-6])
                out = periodic(a, b, case, buck=True, pulse_only=True, omitted_cell_caps=[])
                values.append([sum(out['partition']['sheet_W'].values()),
                               max(out['barrel_rms_A']['rail'].values())])
            rows[key] = np.max(values, axis=0)
        first = min(rows, key=lambda k: rows[k][0])
        yield dict(seed=seed, rho=rho, first=first, cost=rows[first][0],
                   peak=rows[first][1], low=min(x[1] for x in rows.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=8)
    parser.add_argument('--pitch', type=float, default=.25)
    parser.add_argument('--ceiling', type=float, default=1.)
    parser.add_argument('--films', action='store_true')
    args = parser.parse_args()
    for i in range(args.count):
        if args.films:
            for row in films(i, args.pitch):
                print(json.dumps(row), flush=True)
        else:
            print(json.dumps(benchmark(i, args.pitch, args.ceiling)), flush=True)
