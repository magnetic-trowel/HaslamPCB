# SPDX-License-Identifier: GPL-3.0-or-later
"""Movable bypass with two possible load terminals on independent stacks."""
import argparse
import json
import time

import numpy as np

from haslam.stage.joint_ports import JointBank
from haslam.stage.port_moves import resistance
from haslam.stage.share_moves import periodic, rank
from stage_joint_probe import fixture, _peak_rss


def trial(seed, pitch, direct=False, vary=False):
    make, tags, _, _, rho, _ = fixture(seed, pitch)
    if vary:
        perm = np.random.default_rng(seed+5000).permutation(len(tags))
        tags = [tags[i] for i in perm]
    # Remote, local, then transfer from sink 0 to sink 1.
    drives = np.array([[1, -1, 0, 0], [0, -1, 0, 1], [0, 1, -1, 0]])
    maps = np.array([[[0, 0, 0], [1, 0, 0], [0, 1, 0]],
                     [[0, 0, 0], [1, 0, 1], [0, 1, 1]]])
    start = time.monotonic()
    if not direct:
        bank = JointBank(make(tags), 3, drives, specific=rho)
    setup = time.monotonic()
    groups = {}
    for i in range(3, len(tags)):
        if direct:
            matrix, result = resistance(make(tags[:3]+[tags[i]]), drives, groups=range(4),
                                        specific=rho, leads=0.)
            transfer = result.barrel_A
        else:
            p = bank.project([tags[i]])
            matrix, transfer = p.matrix, p.transfer
        # Mirrored supply and return, sign reversed. Each span gets a
        # synthetic 1 A stress ceiling, independent of any design rule.
        sections = {(sign, j): (sign*v, 1.) for sign in [1, -1]
                    for j, v in enumerate(transfer.T)}
        groups[i] = {}
        for ind in [1, 90]:
            case = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000.,
                        resistance_ohm=np.diag([0., .01, .003]),
                        inductance_H=np.diag([0., ind*1e-9, 1e-9]), capacitance_F=[10e-6])
            groups[i][ind] = periodic(matrix, matrix.copy(), maps, sections, case,
                                      buck=True, omitted_cell_caps=[])
    base = 3
    rows = rank(groups, base)
    first = next(iter(rows))
    nominal = min(groups, key=lambda i: groups[i][1].loss[0, 0])
    # Give the nominal comparison the same all-corner section filter.
    safe = [i for i, row in rows.items() if row['overload'] == 'none observed']
    gated = min(safe, key=lambda i: groups[i][1].loss[0, 0]) if safe else None
    return dict(seed=seed, gated=gated, first=first, nominal=nominal, setup=setup-start,
                screen=time.monotonic()-setup, peak_rss_KiB=_peak_rss(),
                gains={i: r['gain_W'] for i, r in rows.items()},
                overload={i: r['overload'] for i, r in rows.items()})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--count', type=int, default=32)
    parser.add_argument('--pitch', type=float, default=.25)
    parser.add_argument('--direct', action='store_true')
    parser.add_argument('--vary', action='store_true')
    parser.add_argument('--start', type=int, default=0)
    args = parser.parse_args()
    for seed in range(args.start, args.start+args.count):
        print(json.dumps(trial(seed, args.pitch, args.direct, args.vary)), flush=True)
