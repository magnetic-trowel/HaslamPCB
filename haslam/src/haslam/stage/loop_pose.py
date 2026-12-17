# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional signed copper impedance for comparing congestion-driven poses."""
from dataclasses import dataclass
import numpy as np


@dataclass(frozen=True)
class Bank:
    names: tuple
    drives: tuple
    parts: tuple
    signature: tuple


def bank(board, cell, elements, shares):
    """Close each member of a declared bank through the same switch path.

    Each consecutive pair is a copper path. Multi-pin packages need explicit
    signed-path fractions (nonnegative by pin, direction from loop order).
    """
    by = {f.uuid: f for f in board.footprints}
    loop = cell["loop"]
    if len(loop) < 4 or len(loop) % 2 or loop[0][0] != loop[-1][0]:
        raise ValueError("need an ordered capacitor-ended commutation loop")

    def terminal(uid, numbers):
        nums = [numbers] if isinstance(numbers, str) else numbers
        fp = by[uid]
        keys = [fp.ref+"."+n for n in nums]
        weights = [1.] if len(keys) == 1 else [shares[k] for k in keys]
        if not np.isfinite(weights).all() or min(weights) < 0 or abs(sum(weights)-1) > 1e-10:
            raise ValueError("invalid contact fractions")
        result = []
        for n, k, w in zip(nums, keys, weights, strict=True):
            lands = [p for p in fp.pads if p.number == n]
            if (len({p.net for p in lands}) != 1 or any(not p.net or not p.uuid for p in lands)
                    or len({p.uuid for p in lands}) != len(lands)):
                raise ValueError("missing physical terminal")
            result.append((k, lands[0].net, w, tuple(sorted(p.uuid for p in lands))))
        return result

    middle = [terminal(*entry) for entry in loop[1:-1]]
    ends = [terminal(*loop[i])[0][1] for i in (0, -1)]
    ids = sorted(set(cell["caps"]))
    if loop[0][0] not in ids or ends[0] == ends[1]:
        raise ValueError("ambiguous capacitor bank")
    names, drives, parts, signature = [], [], [], []
    for uid in ids:
        fp = by[uid]
        e, = [e for e in elements if e.name == fp.ref and e.kind == "C"]
        names.append(fp.ref)
        parts.append(tuple(e.par[k] for k in ("C", "ESR", "ESL")))
        a, b = [[p for p in fp.pads if p.net == n] for n in ends]
        if len(a) != 1 or len(b) != 1:
            raise ValueError("ambiguous capacitor lands")
        path = [terminal(uid, a[0].number), *middle, terminal(uid, b[0].number)]
        if {e.pa, e.pb} != {path[0][0][0], path[-1][0][0]}:
            raise ValueError("capacitor model mismatch")
        flow = {}
        for start, end in zip(path[::2], path[1::2], strict=True):
            if len({t[1] for t in start+end}) != 1:
                raise ValueError("inconsistent loop nets")
            for side, sign in ((start, 1), (end, -1)):
                for token, net, weight, identity in side:
                    flow[token] = flow.get(token, 0.)+sign*weight
                    signature.append((token, net, sign*weight, identity))
        drives.append(flow)
    return Bank(tuple(names), tuple(drives), tuple(parts), tuple(signature))


def drive_basis(drives):
    """Select independent physical drives and a checked reconstruction matrix.

    A rail with N capacitor branches and M switch paths needs at most
    N + M - 1 solves for all N*M loops if every path shares the same bank.
    """
    from scipy.linalg import qr

    drives = tuple(drives)
    keys = sorted({key for d in drives for key in d})
    if not keys:
        raise ValueError("missing physical drives")
    a = np.array([[d.get(k, 0.) for k in keys] for d in drives], float)
    if (not np.isfinite(a).all() or np.any(abs(a.sum(1)) > 1e-11)
            or np.any(abs(a).sum(1) == 0)):
        raise ValueError("invalid drive")
    _, _, order = qr(a.T, pivoting=True, mode="economic")
    ids = order[:np.linalg.matrix_rank(a)]
    if len(ids) == len(drives):
        return drives, np.eye(len(drives))
    transform = np.linalg.lstsq(a[ids].T, a.T, rcond=None)[0].T
    if not np.allclose(transform@a[ids], a, atol=1e-12, rtol=1e-12):
        raise ArithmeticError("lost physical drive")
    return tuple(drives[i] for i in ids), transform
