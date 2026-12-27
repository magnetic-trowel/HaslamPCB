# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Continuous line-of-sight alternatives to a routed centerline, before width allocation."""
from collections import Counter
import shapely as sh
from haslam.route.critical_recheck import pad_poly


def straighten(board, lines, vias, eligible, *, wire, gap, voids=()):
    """Bypass degree-two bends only. Preserve terminals, layer changes and branches.

    Use a conservative all-layer mask for lands. Avoid shortcuts through
    current or previously modified copper. The parent remains a separate candidate.
    """
    margin = wire/2+gap+.004
    inside = sh.union_all(board.outline).buffer(-.51-wire/2)
    lands = [(p.net,pad_poly(f,p)) for f in board.footprints for p in f.pads]
    fixed = [*voids, *(g for _,g in lands),
             *(sh.Point(v['x'],v['y']).buffer(v['size']/2+.003) for v in vias)]
    mask = sh.union_all(fixed)
    degree = Counter((n,l,p) for n,l,a,b in lines for p in (a,b))
    out = []
    paths = [sh.LineString(t[2:]) for t in lines]
    index = sh.STRtree(paths)
    moved = []
    for i, (n,l,a,b) in enumerate(lines):
        if (n in eligible and out and out[-1][:2]==(n,l) and out[-1][3]==a
                and degree[n,l,a]==2 and (mask.is_empty or mask.distance(sh.Point(a))>wire/2)):
            start = out[-1][2]
            shortcut = sh.LineString([start,b])
            old = paths[i].length + sh.Point(start).distance(sh.Point(a))
            if (0 < shortcut.length < old-1e-6 and inside.covers(shortcut)
                    and (mask.is_empty or mask.distance(shortcut)>margin)
                    and not any(lines[j][1]==l and lines[j][0]!=n for j in
                                index.query(shortcut,predicate='dwithin',distance=margin+wire/2))
                    and not any(z==l and k!=n and g.distance(shortcut)<=margin+wire/2
                                for k,z,g in moved)):
                out[-1] = n,l,start,b
                moved.append((n,l,shortcut))
                continue
        out.append((n,l,a,b))
    return out
