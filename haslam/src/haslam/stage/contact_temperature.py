# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional adapter for signed ContactSheet and ContactStack solves."""
from copy import copy

import numpy as np
from scipy.sparse import coo_matrix

from haslam import materials
from .cycle_sharing import Field, _array


def _scale(temperature, layer, xy):
    t = np.broadcast_to(_array(temperature(layer, xy.copy())), (len(xy),))
    k = 1 + materials.ALPHA_CU*(t-materials.T_REF_C)
    if np.any(k <= 0):
        raise ValueError("nonpositive copper resistivity")
    return k


def collector(fields, temperature):
    """Stage 08 signed callback. Keep film and lead resistances unchanged.

    Call only on the reference model. Discard fields if solve fails.
    Both halves of each barrel use one series current and are grouped.
    """
    def signed(kind, layer, key, xy, basis):
        if kind not in ("foil", "barrel", "interface", "lead"):
            raise ValueError("unknown loss kind")
        ratio = _scale(temperature, layer, xy) if kind in ("foil", "barrel") else 1.
        owner = kind + "/" + (str(layer) if key is None else repr(key))
        fields.append(Field(owner, basis, ratio))
    return signed


def _heated(model, temperature):
    """Reassemble conductance on the unchanged reference mesh.

    temperature(layer, xy_mm) returns degrees Celsius at triangle centroids
    and both ends of each barrel. Use the returned model only for solve.
    Its reference mesh builder and current-density diagnostic are unchanged.
    """
    if getattr(model, "_hot", False):
        raise ValueError("need original reference model")
    if hasattr(model, "half_ohm"):
        if (any(np.any(_array(b.half_mean_C) != materials.T_REF_C) for b in model.barrels)
                or not np.all(model.half_ohm == model.resistance[:, None]/2)):
            raise ValueError("preheated barrel requires a fresh reference mesh")
    out = copy(model)
    out._hot = True
    out._end_ratios = {}
    out.factor = model.factor.copy()
    for layer, rows in model.faces:
        out.factor[rows] /= _scale(temperature, layer, model.centroids[rows])
    k = (model.grad.transpose(0, 2, 1) @ model.grad)*out.factor[:, None, None]
    i, j = np.broadcast_arrays(model.ids[:, :, None], model.ids[:, None, :])
    shape = model.matrix.shape
    out.matrix = coo_matrix((k.ravel(), (i.ravel(), j.ravel())), shape=shape).tocsc()
    if hasattr(model, "barrels"):
        ratios, halves = [], []
        for b in model.barrels:
            ends = [_scale(temperature, side, np.array([b.xy]))[0] for side in (b.start, b.end)]
            ratios.append(sum(ends)/2)
            halves.append(ends)
            for side, k in zip((b.start, b.end), ends):
                out._end_ratios[(b.key, b.start, b.end), side] = k/ratios[-1]
        out.resistance = model.resistance*np.array(ratios)
        if hasattr(model, "half_ohm"):
            # New stacks emit the two local factors directly. Assign a fresh
            # array because the shallow copy shares the reference storage.
            out.half_ohm = model.half_ohm*np.asarray(halves)
        u, v = model.ends.T
        y = 1/out.resistance
        out.matrix += coo_matrix(
            (np.r_[y, y, -y, -y], (np.r_[u, v, u, v], np.r_[u, v, v, u])), shape=shape
        ).tocsc()
    return out


def resolve(model, temperature, drives, specific, *, groups=None, leads=0.):
    """Return hot terminal matrix, signed spans and correctly divided factors.

    Packet order follows the Stage 08 signed callback. Heat is already
    priced at local temperature. Do not apply a second temperature factor.
    """
    from .cycle_supply import passive
    a = _array(drives)
    packets = []
    hot = _heated(model, temperature)

    def receive(kind, layer, key, xy, f):
        if kind == "barrel" and not hasattr(hot, "half_ohm"):
            f = f*np.sqrt(hot._end_ratios[key, layer])
        packets.append((kind, layer, key, xy, f))

    solution = hot.solve(a, _array(specific), groups=groups, lead_ohm=_array(leads), signed=receive)
    matrix = passive(solution.volts @ a.T, len(a))
    grams = np.zeros_like(matrix)
    for *_, f in packets:
        x = f.reshape(-1, len(a))
        grams += x.T @ x
    if not np.allclose(grams, matrix, rtol=1e-7, atol=1e-12):
        raise ArithmeticError("heat does not match terminal work")
    return matrix, getattr(solution, "spans", {}), packets
