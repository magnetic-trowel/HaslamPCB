# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Spend a bounded magnetic mesh on port-current gradients, not empty plane area."""
import numpy as np
from amr10 import predictor,indicators,condition
from mesh2 import topology


def estimate(mesh):
    # Same single-depth allocation gate as prism.constraints, without
    # materializing its dense incidence array.
    n = len(mesh.xyz)
    e = topology(mesh)[1].shape[1]
    return max(8192*n,(64<<20)+176*e*e+48*n*n)


def adapt(build,drives,band,grant,span,levels=3,*,resolved_mm=0.):
    """Start with coarse interiors. Conforming splits preserve all true boundaries."""
    if not np.isfinite(span) or span<=0 or type(grant)!=int or grant<=0 or type(levels)!=int or levels<1:
        raise ValueError('invalid refinement settings')
    pitch = span
    for _ in range(8):
        mesh = build(pitch)
        cost = estimate(mesh)
        if cost<grant*.65 or pitch>=12:
            break
        pitch = min(12.,pitch*1.4)
    if cost>grant:
        raise MemoryError('board boundaries exceed field budget')
    history = [dict(faces=len(mesh.xyz),estimate=cost,span_mm=pitch)]
    for level in range(levels):
        fields = predictor(mesh,drives,band,grant,4.2)
        features,length = indicators(mesh,*fields)
        # Normalize each port separately. Include tangential jumps, heating
        # at folds and contacts, high aspect ratio branches and total heat.
        score = features.max(axis=1)*length
        # For plane-only recovery, retain features already within the
        # reference pitch. Subdivide long routes and broad sheets first.
        score[length<=resolved_mm*.001] = 0.
        order = np.argsort(-score,kind='stable')
        target = int(np.searchsorted(np.cumsum(score[order]),score.sum()*.75))+1
        budget = int(len(score)*(np.sqrt(grant/cost)-1))
        count = min(target,budget//2,np.count_nonzero(score))
        while count:
            marked = order[:count]
            child = condition(mesh.refine(marked,longest=True))
            need = estimate(child)
            if need<=grant:
                mesh,cost = child,need
                history.append(dict(faces=len(mesh.xyz),estimate=need,
                        marks=np.bincount(features[marked].argmax(axis=1),minlength=4).tolist()))
                break
            count //= 2
        if not count:
            break
    return mesh,history
