# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage pose candidates (PST3 steps 1-2, phase P2-full of docs/topics/architecture/power-stage-synthesis.md).

The anchor (controller IC, else the high-side switch) stays where it is; on a human board its signal pins carry
routing this phase keeps. The stage's movable members are its parts whose every pad is on a stage net (input rail,
switch node, ground, output) or none: input caps, rectifier, inductor, output caps. Their copper is re-drawn by
haslam.stage.copper afterwards, so moving them breaks nothing the pours do not reconnect (the caller's DRC gate
checks it).

Candidates come from the pinout, not from a general placer: members are placed in loop order (input caps by
ownership, then the rectifier / low-side switch, the inductor, the output caps), each at the legal poses (grid
`step` mm within `radius` mm of the anchor, rotations 0/90/180/270 and its own) that bring each of its pads closest
to the pads of the same net already fixed (the anchor, the parts not in the stage, members placed before it):
cost = sum over its pads of weight(net role) x distance to the nearest such pad, hot-loop terminals weighted 3, the
switch node 2, the rest 1. A beam of `beam` partial assignments survives each member. This cost only proposes
candidates; each candidate's copper is synthesized and judged before anything is kept (PST3: no pose is scored with
assumed copper). The human pose of every member is always one candidate, so the search contains the copper-only
case.

Legal: the member's courtyard (or body) does not overlap any other courtyard, stays inside the outline less the edge
clearance, and its pads keep `clearance` from every other net's copper on its layer and from rule areas that keep
out footprints.
"""
from __future__ import annotations

import math

from haslam.board import transform

W_LOOP, W_SW, W_OTHER = 3.0, 2.0, 1.0


def _pad_geom(fp, pad, x, y, rot, layer):
    from haslam.place.legalize import pad_shape
    return transform.place_geom(pad_shape(pad, layer), x, y, rot, fp.side)


def _court(fp, x, y, rot):
    from shapely.ops import unary_union
    c = transform.courtyard(fp, x, y, rot, which="extent")
    return unary_union(list(c)) if c else None


def movable(board, cell, info):
    """Stage members that may move: every pad on a stage net or none, not the anchor, not locked."""
    nets = set(info["nets"]) | {""}
    anchor = cell.get("controller") or (cell.get("switches") or {}).get("high")
    out = []
    for fp in info["fps"]:
        if fp.uuid == anchor or fp.locked or len(fp.pads) > 6:
            continue
        if all((p.net or "") in nets for p in fp.pads):
            out.append(fp)
    return out


def _order(cell, members):
    caps_p = cell.get("caps_p") or {}
    inc = set(cell.get("caps") or []) | set(cell.get("input_caps") or [])
    rect = {v for k, v in (cell.get("switches") or {}).items() if k in ("low", "rectifier") and v}
    outc = set(cell.get("output_caps") or [])
    ind = cell.get("inductor")

    def key(fp):
        if fp.uuid in inc:
            return (0, -caps_p.get(fp.uuid, 0.0))
        if fp.uuid in rect:
            return (1, 0)
        if fp.uuid == ind:
            return (2, 0)
        if fp.uuid in outc:
            return (3, 0)
        return (4, 0)
    return sorted(members, key=key)


class Scene:
    """Obstacles and net targets for placing the movable members of one stage."""

    def __init__(self, board, cell, info, members, clearance, fills=None, via_in_pad="warn"):
        from shapely.geometry import LineString, Point
        from shapely.ops import unary_union
        from shapely.prepared import prep
        from haslam.route.critical_recheck import pad_poly
        self.board, self.cell, self.info, self.layer = board, cell, info, info["layer"]
        self.via_in_pad = via_in_pad
        self.members = {fp.uuid for fp in members}
        self.clearance = clearance
        courts = []
        side = "F" if self.layer == "F.Cu" else "B"
        from shapely.ops import unary_union as _uu
        for fp in board.footprints:
            if fp.uuid in self.members or not fp.on_board:
                continue
            if fp.side == side:                   # a part on the stage's side: its own courtyard
                c = _court(fp, fp.x, fp.y, fp.rot)
            else:                                 # the other side: only its opposite-side courtyard (a through-hole
                cc = transform.courtyard(fp, which="opposite")    # part's), never its body
                c = _uu(list(cc)) if cc else None
            if c is not None:
                courts.append(c)
        for k in board.keepouts:
            if (k.footprints or k.pads) and k.outline is not None and (not k.layers or self.layer in k.layers
                                                           or any("*" in x for x in k.layers)):
                courts.append(k.outline)
        self.courts = unary_union(courts) if courts else None
        self.courts_p = prep(self.courts) if self.courts is not None else None
        edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
        self.inside = unary_union(board.outline).buffer(-max(edge, 0.3)) if board.outline else None
        self.inside_p = prep(self.inside) if self.inside is not None else None
        # copper a moved pad must keep clear of unless it is the pad's own net: every non-moving part's pads on the
        # layer, tracks on the layer, all vias, through holes; the stage nets' tracks and ground vias that the cut
        # will delete (inside the human stage region, as haslam.stage.copper cuts it) are not counted
        from shapely.strtree import STRtree
        from haslam.stage.copper import region_of
        nets = set(info["nets"])
        cut_region = region_of(board, info, 1.5)
        r = board.rules
        self.hclr = max(clearance, float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0)
        items, item_net = [], []
        for fp in board.footprints:
            if fp.uuid in self.members:
                continue
            for p in fp.pads:
                on = self.layer in (p.layers or []) or any("*" in x for x in p.layers or [])
                if on:
                    items.append(pad_poly(fp, p, self.layer).buffer(clearance))
                    item_net.append(p.net or "")
                if p.drill:
                    items.append(Point(p.x, p.y).buffer(p.drill / 2 + self.hclr))
                    item_net.append(None)          # a hole: no pad may touch it, whatever its net
        for t in board.tracks:
            if t.layer != self.layer:
                continue
            g = LineString([t.start, t.end]).buffer(t.width / 2)
            if t.net in nets and cut_region.contains(g):
                continue
            items.append(g.buffer(clearance))
            item_net.append(t.net)
        for v in board.vias:
            if v.net == info["gnd"] and cut_region.contains(Point(v.x, v.y)):
                continue
            items.append(Point(v.x, v.y).buffer(v.size / 2 + clearance))
            item_net.append(v.net)
            items.append(Point(v.x, v.y).buffer(v.drill / 2 + self.hclr))
            item_net.append(("via-hole", v.net))      # a via of the pad's own net may sit in the pad (via-in-pad)
        for n, by_layer in (board.copper or {}).items():
            for g in (by_layer or {}).get(self.layer) or []:
                items.append(g.buffer(clearance))
                item_net.append(n)
        # other nets' zones: a moved pad must not land on another net's pour; their KiCad fill when given (an outline
        # overstates a zone that higher-priority zones cut), else their outline
        if fills is not None:
            for n, by_layer in fills.items():
                if n not in nets:
                    for g in (by_layer or {}).get(self.layer) or []:
                        items.append(g)
                        item_net.append(n)
        else:
            for z in board.zones:
                if z.outline is not None and self.layer in (z.layers or []) and z.net and z.net not in nets:
                    items.append(z.outline)
                    item_net.append(z.net)
        from haslam.stage.copper import margin_edges
        me = margin_edges(board)                  # Margin-layer lines count as board edges (KiCad edge clearance)
        if me is not None:
            items.append(me)
            item_net.append(None)
        self.items, self.item_net = items, item_net
        self.tree = STRtree(items) if items else None
        edge = float(getattr(r, "edge_clearance", 0.0) or 0.0) if r else 0.0
        self.pad_inside = prep(unary_union(board.outline).buffer(-max(edge, 0.3))) if board.outline else None
        # fixed targets per net: pads of stage nets on parts that do not move (the anchor, others in the stage)
        self.loop_pads = {(fp.uuid, p.number) for fp, p in info["terms"]}
        self.targets = {}
        for fp in board.footprints:
            if fp.uuid in self.members:
                continue
            for p in fp.pads:
                if p.net in nets:
                    self.targets.setdefault(p.net, []).append(((p.x, p.y), (fp.uuid, p.number) in self.loop_pads))
        self.placed = []          # [(uuid, court polygon)]

    def weight(self, fp, pad, is_loop_target):
        if is_loop_target and (fp.uuid, pad.number) in self.loop_pads:
            return W_LOOP
        if pad.net == self.info["sw"]:
            return W_SW
        return W_OTHER

    def legal(self, fp, x, y, rot, placed):
        c = _court(fp, x, y, rot)
        if c is None:
            return False
        if self.inside_p is not None and not self.inside_p.contains(c):
            return False
        if self.courts_p is not None and self.courts_p.intersects(c) and self.courts.intersection(c).area > 1e-4:
            return False
        for _u, pc in placed:
            if pc.intersects(c) and pc.intersection(c).area > 1e-4:
                return False
        for p in fp.pads:
            g = _pad_geom(fp, p, x, y, rot, self.layer)
            if self.pad_inside is not None and not self.pad_inside.contains(g):
                return False
            if self.tree is None:
                continue
            for k in self.tree.query(g, predicate="intersects"):
                n = self.item_net[int(k)]
                if isinstance(n, tuple):                 # a via hole: allowed only under a pad of its own net
                    if not p.net or n[1] != p.net or self.via_in_pad == "forbid":
                        return False
                    continue
                if n is None or n != (p.net or "") or not p.net:
                    return False
        return True

    def cost(self, fp, x, y, rot, targets):
        import numpy as np
        return float(self.costs(fp, np.array([x]), np.array([y]), rot, targets)[0])

    def costs(self, fp, X, Y, rot, targets):
        """Proposal cost at many positions (arrays X, Y) for one rotation."""
        import numpy as np
        tot = np.zeros(len(X))
        for p in fp.pads:
            if not p.net or p.net not in targets or not targets[p.net]:
                continue
            ox, oy = transform.pad_xy(fp, p, 0.0, 0.0, rot, fp.side)
            T = np.array([t[0] for t in targets[p.net]])
            w = np.array([self.weight(fp, p, t[1]) for t in targets[p.net]])
            d = np.hypot((X + ox)[:, None] - T[None, :, 0], (Y + oy)[:, None] - T[None, :, 1]) * w[None, :]
            tot += d.min(axis=1)
        return tot

    def centre(self, fp, targets):
        """Mean of the member's targets (where its pads want to be)."""
        pts = [t[0] for p in fp.pads if p.net in targets for t in targets[p.net]
               if t[1] and (fp.uuid, p.number) in self.loop_pads]
        pts = pts or [t[0] for p in fp.pads if p.net in targets and p.net != self.info["gnd"] for t in targets[p.net]]
        if not pts:
            return fp.x, fp.y
        return sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)


def candidates(board, cell, info, step=0.25, radius=10.0, beam=6, per_member=5, clearance=None, spread=1.0,
               fills=None):
    """[{uuid: (x, y, rot, side)}] pose sets for the movable members, best proposal cost first, plus the human
    poses. Each member is searched within `radius` of where its targets are (plus its own size); picks of one member
    differ by >= `spread` mm or rotation, and the beam keeps states that differ by >= `spread` in some member."""
    import numpy as np
    members = _order(cell, movable(board, cell, info))
    if not members:
        return [dict()]
    if clearance is None:
        clearance = max(0.15, float(getattr(board.rules, "clearance", 0.0) or 0.0)) if board.rules else 0.2
    sc = Scene(board, cell, info, members, clearance, fills=fills)
    states = [(0.0, {}, [], {n: list(v) for n, v in sc.targets.items()})]
    for fp in members:
        nxt = []
        for cost0, poses, placed, targets in states:
            cx, cy = sc.centre(fp, targets)
            c0 = _court(fp, fp.x, fp.y, fp.rot)
            size = 0.5 * math.hypot(c0.bounds[2] - c0.bounds[0], c0.bounds[3] - c0.bounds[1]) if c0 is not None else 1
            rad = radius + size
            n = int(rad / step)
            g = np.arange(-n, n + 1) * step
            GX, GY = np.meshgrid(cx + g, cy + g)
            ok = np.hypot(GX - cx, GY - cy) <= rad
            X, Y = GX[ok], GY[ok]
            opts = []
            for r in sorted({0.0, 90.0, 180.0, 270.0, transform.norm_deg(fp.rot)}):
                C = sc.costs(fp, X, Y, r, targets)
                k = np.argsort(C)
                opts += [(float(C[q]), float(X[q]), float(Y[q]), r) for q in k]
            opts.sort()
            picked = []
            for c, x, y, r in opts:
                if any(r == r2 and math.hypot(x - x2, y - y2) < spread for _c, x2, y2, r2 in picked):
                    continue
                if sc.legal(fp, x, y, r, placed):
                    picked.append((c, x, y, r))
                    if len(picked) >= per_member:
                        break
            if sc.legal(fp, fp.x, fp.y, fp.rot, placed) and not any(
                    r == fp.rot and math.hypot(x - fp.x, y - fp.y) < 1e-6 for _c, x, y, r in picked):
                picked.append((sc.cost(fp, fp.x, fp.y, fp.rot, targets), fp.x, fp.y, fp.rot))
            for c, x, y, r in picked:
                t2 = {k2: list(v) for k2, v in targets.items()}
                for p in fp.pads:
                    if p.net:
                        t2.setdefault(p.net, []).append((transform.pad_xy(fp, p, x, y, r, fp.side), False))
                nxt.append((cost0 + c, dict(poses, **{fp.uuid: (x, y, r, fp.side)}),
                            placed + [(fp.uuid, _court(fp, x, y, r))], t2))
        nxt.sort(key=lambda s: s[0])
        keep = []
        for s in nxt:
            if all(any(math.hypot(s[1][u][0] - k[1][u][0], s[1][u][1] - k[1][u][1]) >= spread
                       or s[1][u][2] != k[1][u][2] for u in s[1]) for k in keep):
                keep.append(s)
            if len(keep) >= beam:
                break
        states = keep
    out = [s[1] for s in states]
    human = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in members}
    if human not in out:
        out.append(human)
    return out
