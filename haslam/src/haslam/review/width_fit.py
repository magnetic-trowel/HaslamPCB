# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Minimal-scope counterproposals on a refused edit, in editor nanometres.

Only touch widths named by binding violations. A failed fit never deletes
a path. Enumerate independent and coupled constraints, share remaining
room, then recover unused headroom at shared bottlenecks. The caller
must run the entire original-request screen again on the new geometry.
"""
from collections import defaultdict
from copy import deepcopy
from math import ceil

from .refine import _GRID


def _key(item):
    return tuple(sorted(item.items()))


def _fit(nodes, lower, single, pairs):
    """A monotone contraction with an integer floor and a slack recovery pass."""
    bounds = dict(nodes)
    for key,cap in single:
        bounds[key] = min(bounds[key],cap)
    if any(w<lower[k] for k,w in bounds.items()):
        return None
    neighbors = defaultdict(list)
    result = dict(bounds)
    for a,b,cap in sorted(pairs):
        neighbors[a].append((b,cap))
        neighbors[b].append((a,cap))
        if result[a]+result[b]<=cap:
            continue
        extra = cap-lower[a]-lower[b]
        if extra<0:
            return None
        # Simultaneous additions have no solved branch currents. Respect
        # requested expansion ratios above the immutable width floors.
        xa,xb = result[a]-lower[a],result[b]-lower[b]
        result[a] = lower[a]+extra*xa//(xa+xb)
        result[b] = cap-result[a]
    for key in sorted(neighbors):
        result[key] = min(bounds[key],min(cap-result[peer] for peer,cap in neighbors[key]))
    return result


def counterproposal(snapshot, edit, items, conflicts, compact):
    """Return an additive sketch or abstain. Protected and curved items are ineligible."""
    original = {t.uuid:t for t in snapshot.board.tracks if t.uuid}
    original.update({uid[:8]:t for uid,t in list(original.items()) if len(uid)>8})
    floor = max(1,ceil(snapshot.board.rules.track_min*_GRID-1e-8))
    widths,minimum = {},{}
    for group in items.values():
        for obj in group:
            ref = obj.ref
            k = _key(ref)
            requested = widths[k] = round(obj.width*_GRID)
            lower = requested
            if obj.net not in compact and not obj.pour and not obj.drill:
                if "uuid" in ref:
                    t = original[ref["uuid"]]
                    lower = min(requested,round(t.width*_GRID))
                elif ref["kind"]=="tracks":
                    lower = floor
            minimum[k] = max(floor,lower) if not obj.pour else requested
    single,pairs = [],[]
    for issue in conflicts:
        k = _key(issue["item"])
        kind = issue["kind"]
        if k not in widths:
            return None
        # Two nanometres reserve one grid step on each opposing wall.
        if kind=="combined width":
            other = _key(issue["other"])
            if other not in widths:
                return None
            a,b = sorted((k,other))
            pairs.append((a,b,round(issue["sum_limit_mm"]*_GRID)-4))
        elif kind in ("solid clearance","board edge","existing hole","other drill"):
            single.append((k,round(issue["limit_mm"]*_GRID)-2))
        else:
            return None
    fitted = _fit(widths,minimum,single,pairs)
    if fitted is None:
        return None
    alternative = deepcopy(edit)
    changes = []
    for k,w in sorted(fitted.items()):
        if w==widths[k]:
            continue
        ref = dict(k)
        mm = w/_GRID
        if "uuid" in ref:
            alternative.setdefault("tracks",{})[ref["uuid"]] = mm
        else:
            alternative["geometry"]["tracks"][ref["index"]]["width"] = mm
        changes.append(dict(item=ref,requested_mm=widths[k]/_GRID,alternative_mm=mm))
    if changes:
        return alternative,changes
