# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Can the bench tell the predictions apart? Measurement and fabrication uncertainty of every comparison on the coupon.

    python uncertainty.py PREDICTIONS.json          (the file collect.py writes)

Monte Carlo over the error sources in ERR (1 sigma; each is an assumption stated here, to be replaced by the repeatability
measured first, TEST.md). A comparison discriminates when two predictions differ by more than 3 sigma of the measured
quantity and the independent value's own numerical scatter together. Ratios on one board cancel what the board shares: prepreg height, etch bias, VNA scale, film coefficient.
"""
from __future__ import annotations

import json
import sys

import numpy as np

F, Z0 = 30e6, 50.0
ERR = dict(
    scale=0.015,          # VNA |S21| scale after the 1 ohm on-board reference (1 % part, 0.5 % 4-wire check)
    mate=0.006,           # each connector mating and cable flexure, 0.05 dB
    floor_db=-70.0,       # NanoVNA-H4 below 300 MHz, sellers' figure (unverified): random, averaged over points
    points=50,
    leak_db=-75.0,        # leakage between cables that averaging leaves: assumed, bounded by the SHORT structure
    h_board=0.05,         # prepreg height of a board against nominal (JLC's 10 % impedance tolerance read as 2 sigma)
    h_local=0.015,        # and from place to place on it
    etch=0.020,           # mm, common width bias (JLC's +/-20 % rule read as 2 sigma on a 0.2 mm track)
    etch_local=0.005,     # mm
    via=0.02,             # nH, one via transition (drill, plating)
    amb=0.10, emf=0.5e-6, tcr=0.02, film=0.05, film_board=0.15, cu_t=0.05)   # K, V, rel, rel per run, rel of the day, rel
N = 20000


def lprime(w, h):
    """nH/mm of a strip over a plane (Hammerstad-Jensen, air), the height to the current's centroid (skin depth 12 um)."""
    u = w / (h + 0.010)
    f = 6 + (2 * np.pi - 6) * np.exp(-(30.666 / u) ** 0.7528)
    return 0.2 * np.log(f / u + np.sqrt(1 + 4 / u ** 2))


def loops(pred, rng):
    """{name: (N,) measured nH} for true values at the independent prediction, with every error drawn."""
    common = dict(s=rng.normal(0, ERR["scale"], N), h=rng.normal(0, ERR["h_board"], N), e=rng.normal(0, ERR["etch"], N))
    out = {}
    for n, L in pred.items():
        w = {"S070": 0.7, "S080": 0.8, "S300": 3.0}.get(n, 0.4 if n.startswith("D") and n != "D45" else 0.5)
        h0 = 1.38 if n == "H3" else 0.0994
        body = n[0] in "SH" and n != "SHORT" or n == "D45"
        h = h0 * (1 + common["h"] * (0.0994 / h0) + rng.normal(0, ERR["h_local"], N))
        k = lprime(w + common["e"] + rng.normal(0, ERR["etch_local"], N), h) / lprime(w, h0) if body else np.ones(N)
        L1 = L * k + rng.normal(0, ERR["via"], N)
        x = 2 * np.pi * F * L * 1e-9
        s21 = 2 * x / Z0
        noise = 10 ** (ERR["floor_db"] / 20) / s21 / np.sqrt(ERR["points"])
        leak = 10 ** (ERR["leak_db"] / 20) / s21
        meas = 1 + common["s"] + rng.normal(0, ERR["mate"] * np.sqrt(2), N) + rng.normal(0, noise, N) + rng.normal(0, leak, N)
        out[n] = L1 * meas
    return out


def heat(pred, rng, volts):
    """{name: (N,) measured rise} (K); volts: the taps' drop at the reference current."""
    tcr, day = rng.normal(0, ERR["tcr"], N), rng.normal(0, ERR["film_board"], N)
    cu = rng.normal(0, ERR["cu_t"], N)
    out = {}
    for n, r in pred.items():
        trace = n.startswith("T")
        film = -0.5 * (day + rng.normal(0, ERR["film"], N))            # rise ~ h^-0.5 for a spreading fin
        out[n] = r * (1 + film + tcr - (cu if trace else 0)) + rng.normal(0, ERR["amb"] * np.sqrt(2), N) + rng.normal(0, ERR["emf"] / volts[n[0]] / 0.0039, N)
    return out


PAIRS = [("D45", "S050"), ("S070", "S050"), ("S080", "S050"), ("S080", "S070"), ("S300", "S050"), ("H3", "S050"),
         ("SL03", "S050"), ("S050R", "S050"), ("DFAR", "DEND"), ("DSIDE", "DEND"), ("DBOTH", "DSIDE")]
HEAT_PAIRS = [("T2", "T0"), ("T4", "T0"), ("P2", "P0"), ("P4", "P0")]


def report(p):
    """[row] per comparison: independent, each haslam's range, measured sigma, separation in sigma."""
    rng, rows = np.random.default_rng(0), []
    ind = {n: q["independent"] for n, q in p["em"].items()}
    num = p.get("numerical", {})                       # relative scatter of the independent value over its refinements
    for sim, table, pairs in ((loops(ind, rng), p["em"], PAIRS),
                              (heat({n: q["independent"] for n, q in p["th"].items()}, rng, dict(T=6e-3, P=0.1)), p["th"], HEAT_PAIRS)):
        for a, b in pairs:
            if a not in table or b not in table:
                continue
            q = sim[a] / sim[b]
            row = dict(pair=f"{a}/{b}", independent=table[a]["independent"] / table[b]["independent"], sigma=float(q.std()))
            twins = table[a]["independent"] == table[b]["independent"]
            row["numerical"] = 0.0 if twins else row["independent"] * float(np.hypot(num.get(a, 0.0), num.get(b, 0.0)))
            both = np.hypot(row["sigma"], row["numerical"])
            for k in table[a]:
                if k != "independent" and k in table[b]:
                    va, vb = np.atleast_1d(table[a][k]), np.atleast_1d(table[b][k])
                    r = va / vb if len(va) == len(vb) else va / vb.mean()
                    row[k] = [float(r.min()), float(r.max())]
                    d = np.abs(r - row["independent"]) / both
                    row[k + "_sep"] = [float(d.min()), float(d.max())]
            rows.append(row)
        for n in table:
            rows.append(dict(single=n, independent=table[n]["independent"], sigma=float(sim[n].std())))
    return rows


if __name__ == "__main__":
    for r in report(json.load(open(sys.argv[1]))):
        print({k: np.round(v, 3).tolist() if not isinstance(v, str) else v for k, v in r.items()})
