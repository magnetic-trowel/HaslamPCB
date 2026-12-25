#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Does a vendor's stated capacitor distance carry the loop budget its stated current implies?

Usage: python3 vendor_distance.py
Each row is one datasheet family that states both a maximum capacitor-to-pin distance and the current of that pin.
L_d = inductance of a 0.3 mm track of that length over a plane (no datasheet states its board's height, so 0.2 and
1.5 mm are both shown; one common height does not change ranks). L_t = 5 % V / (I 2 pi 100 MHz), the target of
haslam.physics.priors.decap_budget for one power pin. Decision rule: docs/topics/rules/decoupling-pdn.md.
"""
import math
import random
import statistics as st

# family, class, distance mm, V, stated current of the pin (A), where the current comes from
ROWS = [
    ("LP2985", "ldo", 10, 5.0, 0.150, "rated output current"),
    ("LP5907", "ldo", 10, 5.0, 0.250, "rated output current"),
    ("LP5912", "ldo", 10, 5.0, 0.500, "rated output current"),
    ("LP5951", "ldo", 10, 5.0, 0.150, "rated output current"),
    ("TPS5430", "power", 1, 12.0, 3.0, "rated output current"),
    ("RT8010", "power", 2, 5.0, 1.0, "rated output current"),
    ("UCC27444", "power", 1, 14.0, 4.0, "peak source current"),
    ("TPA2005D1", "signal", 2, 5.0, 0.59, "peak load current at 1.4 W, 8 ohm"),
    ("TPA2012D2", "signal", 2, 5.0, 2.05, "peak load current at 2 x 2.1 W, 4 ohm"),
    ("TPA6205A1", "signal", 2, 5.0, 0.56, "peak load current at 1.25 W, 8 ohm"),
    ("TPA6132A2", "signal", 5, 3.6, 0.112, "peak load current at 2 x 25 mW, 16 ohm"),
    ("LME49720", "signal", 2, 30.0, 0.012, "maximum supply current"),
    ("MCP6001", "signal", 2, 5.5, 0.00017, "maximum supply current"),
    ("MCP6022", "signal", 2, 5.5, 0.0027, "maximum supply current, 2 amplifiers"),
    ("TLV2372", "signal", 2.54, 5.0, 0.00132, "maximum supply current, 2 amplifiers"),
    ("MCP4725", "signal", 4, 5.5, 0.0004, "maximum supply current"),
    ("MCP4728", "signal", 4, 5.5, 0.0014, "maximum supply current"),
    ("TLP2361", "signal", 10, 5.0, 0.001, "maximum supply current"),
]


def l_track(d, h, w=0.3, t=0.035):
    """nH of a track of length d over a plane h below (IPC-2141 microstrip Z0, delay cancelled)."""
    return 0.2 * d * math.log(5.98 * h / (0.8 * w + t))


def l_target(v, i):
    return 0.05 * v / i / (2 * math.pi * 0.1)


def ranks(x):
    return [sum(b < a for b in x) + (sum(b == a for b in x) + 1) / 2 for a in x]


def rho(x, y):
    return st.correlation(ranks(x), ranks(y))


def test(rows, n=20000, seed=0):
    x, y = [r[2] for r in rows], [l_target(r[3], r[4]) for r in rows]
    if len(set(x)) < 2:
        return None, None
    r0, rng, hit = rho(x, y), random.Random(seed), 0
    for _ in range(n):
        rng.shuffle(y)
        hit += rho(x, y) >= r0 - 1e-12
    return r0, (hit + 1) / (n + 1)


def main():
    print("| Family | Distance (mm) | Current (A) | L_t (nH) | L_d at 0.2 mm (nH) | L_d at 1.5 mm (nH) |\n|---|---|---|---|---|---|")
    for f, _, d, v, i, _ in ROWS:
        print(f"| {f} | {d:g} | {i:g} | {l_target(v, i):.2g} | {l_track(d, .2):.2g} | {l_track(d, 1.5):.2g} |")
    quiet = "maximum supply current"               # no load current stated: a lower bound on what the pin draws
    for name in ("all", "ldo", "power", "signal", "load current stated (post hoc)"):
        rows = [r for r in ROWS if name in ("all", r[1]) or "load" in name and not r[5].startswith(quiet)]
        r, p = test(rows)
        ratio = [l_track(q[2], .2) / l_target(q[3], q[4]) for q in rows]
        print(f"{name}: n {len(rows)}, rho {'undefined (one distance)' if r is None else f'{r:.2f}, one-sided p {p:.3f}'}, "
              f"median L_d/L_t {st.median(ratio):.2g}, range {min(ratio):.2g} to {max(ratio):.2g}")


if __name__ == "__main__":
    main()
