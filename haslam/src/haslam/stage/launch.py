# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Routing goals for solder lands made of overlapping KiCad primitives."""

from collections import defaultdict
from copy import copy

from haslam.route.critical_recheck import pad_poly
from .escape import _on


def terminal_faces(board, fps):
    """Drop only redundant search goals. Never change the physical board.

    A sub-grid companion pad entirely within a larger same-terminal pad
    need not receive a second track endpoint. A bare centre search over
    each primitive otherwise adds an impossible empty goal. Keep the
    original board for all obstacle, emission and post-refill checks.
    """
    views = []
    for fp in fps:
        groups = defaultdict(list)
        for i, p in enumerate(fp.pads):
            if p.kind != "smd" or p.drill or not p.number or not p.net:
                continue
            layers = tuple(l for l in board.stackup.copper if _on(p, l))
            if layers:
                groups[p.number, p.net, layers].append(i)
        redundant = set()
        for (_, _, layers), indices in groups.items():
            if len(indices) < 2:
                continue
            shapes = {i: [pad_poly(fp, fp.pads[i], l) for l in layers] for i in indices}
            area = {i: sum(g.area for g in gs) for i, gs in shapes.items()}
            for i in indices:
                if any(
                    (area[j], -j) > (area[i], -i)
                    and all(outer.covers(inner) for outer, inner in zip(shapes[j], shapes[i]))
                    for j in indices
                ):
                    redundant.add(i)
        if redundant:
            fp = copy(fp)
            fp.pads = [p for i, p in enumerate(fp.pads) if i not in redundant]
        views.append(fp)
    return views
