# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Submodule search primitives. Each coordinate is minimized in its own units."""
import numpy as np


def prune(vectors,errors=None):
    """Discard a candidate only when a retained candidate dominates its entire box.

    Absolute error radii are per coordinate and per candidate. No supplied
    errors means point ranking, with no guarantee on a different solver.
    Equal vectors survive together. There is no pairwise comparison matrix.
    """
    if errors is not None and vectors.keys()!=errors.keys():
        raise ValueError('missing uncertainty')
    if not vectors:
        return set()
    keys = list(vectors)
    values = np.asarray(list(vectors.values()),float)
    radius = np.zeros_like(values) if errors is None else np.asarray([errors[k] for k in keys],float)
    if (values.ndim!=2 or not values.shape[1] or values.shape!=radius.shape or
            np.any(radius<0) or not np.isfinite(radius).all() or not np.isfinite(values).all()):
        raise ValueError('invalid objective or uncertainty')
    lo,hi = values-radius,values+radius
    # A strict interval dominator has lexicographically smaller upper bounds.
    order = np.lexsort(hi[:,::-1].T)
    kept = []
    for i in order:
        if kept:
            upper = hi[kept]
            if np.any(np.all(upper<=lo[i],axis=1)&np.any(upper<lo[i],axis=1)):
                continue
        kept.append(i)
    return {keys[i] for i in kept}


def shortlist(vectors,layers,errors=None):
    """Peel successive fronts for refinement without scalar performance cutoffs."""
    if not isinstance(layers,int) or layers<1:
        raise ValueError('positive layer count required')
    left = dict(vectors)
    selected = set()
    for _ in range(layers):
        if not left:
            break
        front = prune(left,None if errors is None else {k:errors[k] for k in left})
        selected.update(front)
        for k in front:
            del left[k]
    return selected


def diversify(vectors,groups,capacity):
    """Select distinct parents by Pareto layer and normalized crowding distance."""
    if capacity<0 or capacity>len(set(groups.values())) or groups.keys()!=vectors.keys():
        raise ValueError('invalid parent pool')
    candidates = dict(vectors)
    selected = []
    while len(selected)<capacity:
        keys = sorted(prune(candidates))
        values = np.array([candidates[k] for k in keys],float)
        crowd = np.zeros(len(keys))
        for v in values.T:
            if not np.ptp(v):
                continue
            order = np.argsort(v,kind='stable')
            crowd[order[[0,-1]]] = np.inf
            crowd[order[1:-1]] += (v[order[2:]]-v[order[:-2]])/np.ptp(v)
        for i in np.argsort(-crowd,kind='stable'):
            group = groups[keys[i]]
            if group not in selected:
                selected.append(group)
            if len(selected)==capacity:
                break
        candidates = {k:v for k,v in candidates.items() if groups[k] not in selected}
    return selected
