# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operating-point checks, the session mutation stamp and the private board mesh of fixed-copper experiments."""
import hashlib
import pickle
from math import isfinite

from . import thermal


def check_point(kind, op):
    vi, vo = op["V_in"], op.get("V_out")
    if not all(isfinite(x) and x > 0 for x in (vi, op["I"], op["f"])):
        raise ValueError("invalid excitation")
    if kind in ("buck", "boost"):
        if not vo or not isfinite(vo) or vo <= 0 or (vi <= vo if kind == "buck" else vi >= vo):
            raise ValueError("outside conversion region")


def stamp(*items):
    """Ephemeral mutation guard for local model objects. Never deserialize input."""
    return hashlib.sha256(pickle.dumps(items, protocol=5)).digest()


class Mesh:
    """One private, immutable board and refill per session. Never share between designs."""
    def __init__(self, board, fills):
        self.board, self.fills = board, fills
        self.grids = {}
        self._stamp = stamp(board, fills)

    def __call__(self, board, fills, pitch):
        if board is not self.board or fills is not self.fills:
            raise ValueError("new geometry requires new session")
        if stamp(board, fills) != self._stamp:
            raise ValueError("changed board or refill requires new session")
        if pitch not in self.grids:
            self.grids[pitch] = thermal.Grid(board, fills, pitch)
        return self.grids[pitch]
