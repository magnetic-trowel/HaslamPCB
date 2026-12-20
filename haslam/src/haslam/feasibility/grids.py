# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ball grids: can every ball that must leave the package leave it under the board's rules, and with which via
technology? Closed-form geometry on the ball lattice (haslam.route.escape's grid, rings and fit), no LP.

For a package whose balls are on one square lattice (pitch p, smallest ball d across the lattice axes):

- tracks between two neighbouring balls: O = fit(p - d) with the smallest legal width w, the track-to-track
  clearance c_tt and the ball-to-track clearance c_pt (haslam.route.escape.fit);
- a ball must leave when its net has copper outside the package (a pad elsewhere or a zone): with O = 0 a ball
  away from the field's edge and from an open void (escape._depths: depth >= 1) cannot leave on the ball layer,
  unless a neighbour of its own net does (same-net balls join on the surface; the cluster then needs one way out);
- a via at the diagonal site (dog-bone) fits when the site's distance to the nearest ball r_site >= D/2 + c_pv
  and >= drill/2 + the hole clearance, its stub when r_site >= w/2 + c_pt; a via in the pad when the distance
  from a ball's centre to its neighbour's copper g_n >= D/2 + c_pv (and drill/2 + hole clearance); two in-pad vias
  of neighbouring balls of different nets need p - D >= c_vv and p - drill >= the hole-to-hole minimum; an empty
  lattice site next to a ball may hold its via (such balls are left out of every proof).

Proofs (severity block), for the balls that must take a via down (depth >= 1, alone in their net on the
surface, no empty site beside them):
1. no via of any type the rules allow fits in the pad or at a site: none of them can leave;
2. through vias fit only in the pads, and neighbouring balls of different nets both need one: their vias are
   closer than the clearance;
3. through vias fit only in the pads, no track passes between two neighbouring vias (fit(p - D) = 0), and the
   balls' through vias wall a ball in on every layer (a flood fill of the lattice: cells without a via connect
   orthogonally, diagonally only where a track fits between two diagonal vias): it cannot leave.
Every value is the loosest the rules allow and every via or track the proof leaves out is in the layout's
favour, so a proof holds for any layout under the rules. Where a dog-bone via fits, nothing is proved here:
the route stage's LP certificate (haslam.route.escape.certificate) bounds the escape count.
"""
from __future__ import annotations

import math
from collections import deque

from shapely.geometry import Point

from haslam.route.escape import MIN_BALLS, LATTICE_TOL, _depths, _fit2, _grid

UM = 1e-3


def _floor_um(x):
    return math.floor(x / UM + 1e-6) * UM


def packages(board, polys):
    """[{fp, pads: [(pad, poly)], pitch, ang, idx, nx, ny, layer}] of the board's ball grids on one square
    lattice (as haslam.route.escape.find_packages: single-layer SMD pads, balls up to 4x the median area)."""
    out = []
    for fi, fp in enumerate(board.footprints):
        smd = [(p, polys.get((fi, k))) for k, p in enumerate(fp.pads)
               if p.kind == "smd" and polys.get((fi, k)) is not None and
               len([l for l in p.layers if l.endswith(".Cu")]) == 1]
        if len(smd) < MIN_BALLS:
            continue
        areas = sorted(g.area for _, g in smd)
        med = areas[len(areas) // 2]
        balls = [(p, g) for p, g in smd if g.area <= 4 * med]
        if len(balls) < MIN_BALLS:
            continue
        g = _grid([(p.x, p.y) for p, _ in balls])
        if g is None:
            continue
        pitch, ang, loc, _rings = g
        umin, wmin = min(u for u, _ in loc), min(w for _, w in loc)
        idx = [(round((u - umin) / pitch), round((w - wmin) / pitch)) for u, w in loc]
        if len(set(idx)) != len(idx) or any(abs((u - umin) / pitch - i) > LATTICE_TOL or
                                            abs((w - wmin) / pitch - j) > LATTICE_TOL
                                            for (u, w), (i, j) in zip(loc, idx)):
            continue     # not one square lattice: its empty sites are not known
        layer = next(l for l in balls[0][0].layers if l.endswith(".Cu"))
        out.append(dict(fi=fi, fp=fp, pads=balls, pitch=pitch, ang=ang, idx=idx,
                        nx=max(i for i, _ in idx) + 1, ny=max(j for _, j in idx) + 1, layer=layer))
    return out


def _axes(ang, p):
    ca, sa = math.cos(ang), math.sin(ang)
    return (ca * p, sa * p), (-sa * p, ca * p)


def geometry(pkg):
    """dict(p, d, r_site, g_n): the pitch, the smallest ball across the lattice axes, the largest distance from
    a diagonal site to the nearest ball's copper, the largest distance from a ball's centre to a neighbour's
    copper (the most room any ball offers: the bound's side)."""
    p, ang = pkg["pitch"], pkg["ang"]
    (ux, uy), (vx, vy) = _axes(ang, 1.0)
    d, r_site, g_n = math.inf, 0.0, 0.0
    for pad, g in pkg["pads"]:
        cx, cy = pad.x, pad.y
        us = [(x - cx) * ux + (y - cy) * uy for x, y in g.exterior.coords]
        ws = [(x - cx) * vx + (y - cy) * vy for x, y in g.exterior.coords]
        d = min(d, max(us) - min(us), max(ws) - min(ws))
        # this ball's copper seen from the four diagonal sites and from the four neighbours' centres
        r_site = max(r_site, min(g.distance(Point(cx + p / 2 * (a * ux + b * vx), cy + p / 2 * (a * uy + b * vy)))
                                 for a in (-1, 1) for b in (-1, 1)))
        g_n = max(g_n, min(g.distance(Point(cx + p * a, cy + p * b))
                           for a, b in ((ux, uy), (-ux, -uy), (vx, vy), (-vx, -vy))))
    return dict(p=p, d=d, r_site=r_site, g_n=g_n)


def demand(pkg, outside_nets, zone_nets):
    """{(i, j): net} of the balls that must leave the package: a net with copper outside it."""
    return {ij: pad.net for (pad, _), ij in zip(pkg["pads"], pkg["idx"])
            if pad.net and (pad.net in outside_nets or pad.net in zone_nets)}


def _surface_clusters(net_at, stub_ok):
    """{(i, j): cluster id} of balls joined on the ball layer to a neighbour of their own net (orthogonal
    neighbours always: no other ball between them; diagonal ones where a track passes the two balls beside)."""
    cid, k = {}, 0
    for s in net_at:
        if s in cid:
            continue
        cid[s] = k
        q = [s]
        while q:
            i, j = q.pop()
            nb = [(i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)]
            if stub_ok:
                nb += [(i + 1, j + 1), (i - 1, j - 1), (i + 1, j - 1), (i - 1, j + 1)]
            for t in nb:
                if t in net_at and t not in cid and net_at[t] == net_at[(i, j)]:
                    cid[t] = k
                    q.append(t)
        k += 1
    return cid


def evaluate(pkg, geo, need, r, via_types):
    """The proof for one set of rule values `r` (w, c_pt, c_tt, c_pv, c_vv, c_tv, hole_clr, h2h) and the via
    types `via_types` [(name, D, drill, in_pad_allowed)]: dict(blocked, short, why, case, ...)."""
    p, d, r_site, g_n = geo["p"], geo["d"], geo["r_site"], geo["g_n"]
    nx, ny = pkg["nx"], pkg["ny"]
    occ = set(pkg["idx"])
    O = _fit2(p - d, r["w"], r["c_tt"], r["c_pt"], r["c_pt"])
    out = dict(O_ball=O, blocked=False, short=0)
    if O >= 1:
        out.update(case="tracks pass between balls", why=f"{O} track(s) fit between two balls")
        return out
    stub_ok = r_site >= r["w"] / 2 + r["c_pt"] - 1e-9
    ring, _voids, _free = _depths(list(occ), nx, ny, p, room=lambda g: _fit2(g - d, r["w"], r["c_tt"], r["c_pt"],
                                                                             r["c_pt"]),
                                  weight=[1 if ij in need else 0 for ij in pkg["idx"]])
    net_at = {ij: n for ij, n in need.items()}
    cl = _surface_clusters(net_at, stub_ok)
    members = {}
    for s, k in cl.items():
        members.setdefault(k, []).append(s)
    # a cluster with a ball at depth 0 leaves on the surface; one with an empty site beside a member may put its
    # via there: neither is in any proof
    empty_near = {s for s in net_at if any((s[0] + a, s[1] + b) not in occ and 0 <= s[0] + a < nx and
                                           0 <= s[1] + b < ny for a in (-1, 0, 1) for b in (-1, 0, 1))}
    must = [ms for ms in members.values() if all(ring[s] >= 1 for s in ms) and not any(s in empty_near for s in ms)]
    must_balls = sum(len(ms) for ms in must)
    out.update(must_via=len(must), must_via_balls=must_balls)
    if not must:
        out.update(case="every ball leaves on the surface or by an empty site", why="")
        return out
    fits = []
    for name, D, drill, vip in via_types:
        site = (r_site >= D / 2 + r["c_pv"] - 1e-9 and r_site >= drill / 2 + r["hole_clr"] - 1e-9 and stub_ok)
        pad = vip and g_n >= D / 2 + r["c_pv"] - 1e-9 and g_n >= drill / 2 + r["hole_clr"] - 1e-9
        fits.append(dict(via=name, D=D, drill=drill, site=site, pad=pad))
    out["vias"] = fits
    if any(f["site"] for f in fits):
        out.update(case="dog-bone via fits at the diagonal site",
                   why="nothing proved here (the route stage's LP certificate bounds the escapes)")
        return out
    if not any(f["pad"] for f in fits):
        out.update(blocked=True, short=must_balls, case="no via fits",
                   why=f"{must_balls} ball(s) in {len(must)} net group(s) must take a via down, and no via the rules "
                       f"allow fits at a diagonal site or in a pad")
        return out
    # through vias in the pads only (the only kind haslam's routers lay is through; a microvia is a stack-up change)
    thr = [f for f in fits if f["pad"] and f["via"] == "through"]
    if not thr:
        out.update(case="only a non-through via fits", why="")
        return out
    D, drill = thr[0]["D"], thr[0]["drill"]
    clash_o = p - D < r["c_vv"] - 1e-9 or p - drill < r["h2h"] - 1e-9
    clash_d = math.sqrt(2) * p - D < r["c_vv"] - 1e-9 or math.sqrt(2) * p - drill < r["h2h"] - 1e-9
    single = {ms[0]: net_at[ms[0]] for ms in must if len(ms) == 1}
    clashes = []
    if clash_o or clash_d:
        for (i, j), n in single.items():
            nb = ([(i + 1, j), (i, j + 1)] if clash_o else []) + ([(i + 1, j + 1), (i + 1, j - 1)] if clash_d else [])
            clashes += [((i, j), t) for t in nb if t in single and single[t] != n]
    if clashes:
        out.update(blocked=True, short=len({s for c in clashes for s in c}), clashes=len(clashes),
                   case="in-pad through vias of neighbouring balls clash",
                   why=f"{len(clashes)} pair(s) of neighbouring balls of different nets must both take a through via "
                       f"in the pad (no via fits at a site); {D:.3f} mm vias at {p:.3f} mm pitch keep "
                       f"{p - D:.3f} mm < {r['c_vv']:.3f} mm" + (f" (holes {p - drill:.3f} < {r['h2h']:.3f} mm)"
                                                                   if p - drill < r['h2h'] - 1e-9 else ""))
        return out
    Ov = _fit2(p - D, r["w"], r["c_tt"], r["c_tv"], r["c_tv"])
    Dv = _fit2(math.sqrt(2) * p - D, r["w"], r["c_tt"], r["c_tv"], r["c_tv"])
    out.update(O_via=Ov, D_via=Dv)
    if Ov >= 1:
        out.update(case="tracks pass between in-pad vias", why="")
        return out
    walled = _walled(set(single), nx, ny, diag=Dv >= 1)
    if walled:
        out.update(blocked=True, short=len(walled), case="in-pad through vias wall balls in",
                   why=f"{len(walled)} ball(s) cannot leave on any layer: each needs a through via in its pad, no "
                       f"track passes between two of them ({p - D:.3f} mm < {r['w']:.3f} mm + 2 x {r['c_tv']:.3f} mm)"
                       + ("" if Dv >= 1 else " nor diagonally") + ", and the vias round them close a ring")
        return out
    out.update(case="in-pad through vias leave a way out", why="")
    return out


def _walled(obst, nx, ny, diag):
    """The obstacles (lattice cells with a through via) with no free neighbour reachable from outside the
    lattice box: free cells connect orthogonally, and diagonally unless both cells beside the step are
    obstacles and `diag` is False."""
    seen = set()
    q = deque()
    for i in range(-1, nx + 1):
        for j in range(-1, ny + 1):
            if not (0 <= i < nx and 0 <= j < ny):
                seen.add((i, j))
                q.append((i, j))

    def free(c):
        return c not in obst and -1 <= c[0] <= nx and -1 <= c[1] <= ny
    while q:
        i, j = q.popleft()
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            t = (i + a, j + b)
            if t in seen or not free(t):
                continue
            if a and b and not diag and (i + a, j) in obst and (i, j + b) in obst:
                continue
            seen.add(t)
            q.append(t)
    out = []
    for (i, j) in obst:
        ok = False
        for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            t = (i + a, j + b)
            if t not in seen:
                continue
            if a and b and not diag and (i + a, j) in obst and (i, j + b) in obst:
                continue
            ok = True
            break
        if not ok:
            out.append((i, j))
    return out
