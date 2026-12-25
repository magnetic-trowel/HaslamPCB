# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pad vias: an exposed pad on a plane net gets a via array into that plane before routing.

    from haslam.route import pad_vias
    rep = pad_vias.lay(staged, info, plan, out)      # `out` = the board with the arrays, locked

The pad under a leadless or power package is that chip's ground return (often its only ground pin) and its way out for
heat. To the router it is one more pad: one thin track to one via closes the net, and the inductance and the thermal
resistance of that single path are the whole chip's. No operating facts are needed to know the pad wants the plane: its
size and its net say so. (haslam.route.thermal_vias adds to this, after routing, for parts whose watts are stated.)

Which pads (`exposed_pads`; geometry and net only, no part names). The surface-mount copper of one pad number of a part
(one land, or the windows of one), at least EP_RATIO times the part's next-largest pad, its centre inside the hull of the part's other pads: a pad the leads
surround, which a stub on the part's own layer reaches only between them. The net must have a plane on another layer: a
zone of the net there, or the reference pour the finish stage will draw (haslam.route.ref_planes.fill_layers). A pad with
plated holes of its own (a footprint that brings its vias) or with vias already in it keeps those, and gets an array only
when they are fewer than the pad needs.

Human practice agrees with that choice. On 299 random corpus boards the ground pads of 4 mm2 and more that the leads
surround have vias or holes in 79 of 118 cases; without the 30 whose footprint brings the holes, 49 of 88 (32 of 45 on
four layers, 17 of 43 on two), median pitch 1.19 mm, commonest drill 0.3 mm. A tab beside the leads (SOT-89, SOT-223, 4-8 mm2)
has none in 59 of 59: its vias stand next to it, and it is left alone here.

How many.
- Pitch 1.0 mm (setting thermal_via_pitch), the pitch the sources agree on: TI SLUA271C section 3.4.1 ("approximately
  1,0 mm", drill "0,3 mm ... as a starting point, but a smaller via offers less risk of solder volume loss"), JLCPCB's
  QFN and thermal pad guides (0.30 mm drill, 1.0-1.2 mm grid, vias at least 0.15 mm from the pad's edge). At most
  thermal_via_max vias: a larger pad spreads them over its whole area rather than crowding its middle.
- The need, `vias_needed`: as many barrels as it takes for the array's own resistance to fall to that of the copper it
  feeds. Beyond that the plane limits the path, not the vias. With barrels of length h into the plane (thermal, W/mK):
      R_via = h / (k A_barrel),   R_plane = K0(x) / (2 pi k t x K1(x)),  x = r_pad / lambda, lambda = sqrt(k t / h_air)
  (a fin of the plane's copper shedding heat to air on one face, fed over the pad's radius). The electrical path has the
  same form: the loop inductance of the barrels, mu0 h / (2 pi) ln(s / r_via) / n with s = r_pad / sqrt(n), against the
  plane pair's spreading inductance over one more pad radius, mu0 h / (2 pi) ln 2; h cancels. The larger number counts.
- Where the 1.0 mm grid holds fewer legal sites than that (a small pad, a part on the other side), the grid tightens
  step by step until it holds them, down to what the board's hole-to-hole rule allows.

The via is the net's own when its drill is at most DRILL_MAX, else the smallest the board's rules allow at that drill: an
open hole in a pad drinks solder, and the sources put the limit there. A pad too small for it takes the fab's standard
via, where the board's rules allow it. The holes keep EDGE_MM from the pad's outline and the rings stay inside it, so the
array adds no copper outside the pad. KiCad tents vias on both sides by default: the mouth in the pad stays open (the
pad's own mask opening) and the far side is covered, which is what JLCPCB asks on two layers; resin-filled and capped
vias are free from six layers and an option on four. A board that untents its vias is reported.

When. Before the plane escapes and the router, so the room is there and the pad needs no stub: the arrays are written
locked, which makes them fixed wiring for Freerouting and the repair rounds. The last mile may still take single vias out
as its last tier (repair's `spare_fixed`): a connection outranks one barrel of an array. The bridge unlocks them on the
finished board: they are ordinary routing to whatever comes next.
"""
from __future__ import annotations

import math
from pathlib import Path

from shapely.geometry import MultiPoint, Point
from shapely.ops import unary_union

from haslam import materials as MAT

from . import constraints as CN

EP_RATIO = 2.0      # an exposed pad is at least this many times the part's next-largest pad (as thermal_vias)
DRILL_MAX = 0.30    # mm: the largest drill of an unfilled via in a soldered pad (TI SLUA271C 3.4.1; JLCPCB QFN guide)
EDGE_MM = 0.15      # mm: a hole's edge to the pad's outline (JLCPCB thermal pad guide)
OWNER = "pad-via"


# ----------------------------------------------------------------------------- which pads
def exposed_pads(info):
    """[dict(fp, ref, number, net, layer, geom, own)] of the board's exposed pads (module docstring), from the pads of
    `info` (pcbnew_io.export_dsn). `own`: plated holes of the same number and net in it."""
    cu = list(info["copper"])
    by_fp = {}
    for pd in info.get("pads") or []:
        if pd.get("layers") and pd.get("number") not in (None, ""):
            by_fp.setdefault(pd.get("fp_index"), {}).setdefault(str(pd["number"]), []).append(pd)
    out = []

    def copper(pd):
        dsn, real = CN._pad_shapes(pd)
        gs = [g for g in real.values() if g is not None and not g.is_empty] or ([dsn] if dsn is not None else [])
        return unary_union(gs) if gs else None
    for fp, by in sorted(by_fp.items(), key=lambda kv: str(kv[0])):
        if len(by) < 2:
            continue
        shapes = {n: [(pd, g) for pd in ps if (g := copper(pd)) is not None and not g.is_empty] for n, ps in by.items()}
        smd = {n: unary_union([g for pd, g in v if pd.get("attr") == "smd"]) for n, v in shapes.items()
               if any(pd.get("attr") == "smd" for pd, _g in v)}
        if not smd:
            continue
        # one pad, or a pad in windows: pieces that fill most of their own hull (a button's two far lands of one number
        # are no exposed pad)
        smd = {n: g for n, g in smd.items() if g.area > 0.5 * g.convex_hull.area}
        if not smd:
            continue
        n = max(sorted(smd), key=lambda k: smd[k].area)
        g = smd[n]
        top = next(pd for pd, _g in shapes[n] if pd.get("attr") == "smd")
        rest = [x for m, v in shapes.items() if m != n for _pd, x in v]
        if not top.get("net") or not rest or g.area < EP_RATIO * max(x.area for x in rest):
            continue
        hull = MultiPoint([(x.centroid.x, x.centroid.y) for x in rest]).convex_hull
        if hull.geom_type != "Polygon" or not hull.contains(g.centroid):
            continue
        layer = min(top["layers"], key=cu.index)
        if layer not in (cu[0], cu[-1]):
            continue
        own = sum(1 for pd, x in shapes[n] if pd.get("attr") == "pth" and pd.get("net") == top["net"]
                  and g.convex_hull.contains(x.centroid))        # also those between a windowed pad's lands
        out.append(dict(fp=fp, ref=top.get("ref"), number=n, net=top["net"], layer=layer, geom=g, own=own))
    return out


def coming_pour(board, opts=None):
    """(net, layers) of the reference pour the finish stage draws after routing (ref_planes), (None, []) without one."""
    from . import ref_planes as RP
    layers = RP.fill_layers(board, opts)
    if not layers:
        return None, []
    net, _why = RP.reference_net(RP._brief(board), board.nets)
    return net, (layers if net else [])


# ----------------------------------------------------------------------------- how many
def _bessel_ratio(x):
    """K0(x) / (x K1(x))."""
    from scipy.special import k0, k1
    return float(k0(x) / (x * k1(x)))


def vias_needed(area, drill, h, t_cu=MAT.CU_1OZ_MM):
    """Vias at which the array stops being the larger part of its own path (module docstring). `area` (mm2) of the pad,
    `drill`, `h` (mm, the barrel from the pad to the plane it feeds), `t_cu` the plane's copper (mm)."""
    r = math.sqrt(area / math.pi)
    k = MAT.K_CU * 1e-3                                     # W/(mm K)
    lam = math.sqrt(k * t_cu / (MAT.H_AIR * 1e-6))          # mm
    r_plane = _bessel_ratio(r / lam) / (2 * math.pi * k * t_cu)
    r_via = h / (k * MAT.barrel_area_mm2(drill))
    heat = math.ceil(r_via / r_plane - 1e-9)
    n = 1
    while math.log(max(1.0, r / math.sqrt(n) / (drill / 2.0))) / n > math.log(2.0):
        n += 1
    return max(1, heat, n)


def via_sizes(sp, net):
    """[(diameter, drill)] to try in a pad of `net`: the net's via, its drill cut to DRILL_MAX where the board's rules
    let it; then the smallest the rules and the fab's standard class allow, when that is smaller."""
    from . import fab
    D, d = sp.via_size(net)
    Dm, dm, _r = CN.via_choice(sp.info, sp.rb, net, smallest=True)
    ring = min((D - d) / 2.0, max((Dm - dm) / 2.0, 0.15))
    ann = max((sp.settings or {}).get("min_annular") or 0.0, 0.0)
    if d > DRILL_MAX + 1e-9:
        d = max(DRILL_MAX, dm)
        D = max(Dm, d + 2 * max(ring, ann))
    out = [(round(D, 3), round(d, 3))]
    std = dict(fab.classes(fab.profile(board_path=getattr(sp.board, "path", None)), len(sp.cu))).get("standard") or {}
    if std.get("via"):
        d2 = max(dm, std["via"][1])
        D2 = max(Dm, std["via"][0], d2 + 2 * ann)
        if D2 < D - 1e-9:
            out.append((round(D2, 3), round(min(d2, d), 3)))
    return out


# ----------------------------------------------------------------------------- where
def _grids(region, pitch, centre):
    """The candidate `pitch` grids over `region`: aligned on `centre` or half a pitch off it, in each axis."""
    x0, y0, x1, y1 = region.bounds
    for ox in (0.0, pitch / 2):
        for oy in (0.0, pitch / 2):
            cx, cy = centre[0] + ox, centre[1] + oy
            xs = [cx + i * pitch for i in range(math.floor((x0 - cx) / pitch), math.ceil((x1 - cx) / pitch) + 1)]
            ys = [cy + j * pitch for j in range(math.floor((y0 - cy) / pitch), math.ceil((y1 - cy) / pitch) + 1)]
            yield [(x, y) for x in xs for y in ys if region.buffer(1e-6).contains(Point(x, y))]


def sites(sp, net, pad, under, size, pitch, vmax):
    """The legal via sites of the best grid over `pad`: the most sites, then the most compact. `under`: the plane's copper
    (None: everywhere). A grid of more than `vmax` sites is opened up until it holds no more."""
    D, d = size
    region = pad.buffer(-max(D / 2.0, d / 2.0 + EDGE_MM))
    if under is not None:
        region = region.intersection(under.buffer(-D / 2.0))
    if region.is_empty:
        return []
    c = (pad.centroid.x, pad.centroid.y)

    def best(p):
        got = []
        for pts in _grids(region, p, c):
            ok = [q for q in pts if not sp.via_violations(net, q[0], q[1], size=D, drill=d, first=True)]
            got.append((-len(ok), round(sum(math.dist(q, c) for q in ok), 6), ok))
        return min(got)[2] if got else []
    out = best(pitch)
    while len(out) > vmax:
        pitch *= 1.05
        out = best(pitch)
    return sorted(out, key=lambda q: (round(math.dist(q, c), 6), q))


def place(sp, board, opts=None, log=print):
    """Commit the arrays into `sp`; returns (vias, rows): one row per exposed pad on a plane net."""
    path = getattr(board, "path", None)
    pitch0 = float(CN.setting("thermal_via_pitch", path, opts))
    vmax = int(CN.setting("thermal_via_max", path, opts))
    pads = exposed_pads(sp.info)
    if not pads:
        return [], []
    pour_net, pour_layers = coming_pour(board, None)
    added, rows = [], []
    saved = sp.via_in_pad
    sp.via_in_pad = True
    try:
        for e in pads:
            ref, num, net, own, g = e["ref"], e["number"], e["net"], e["layer"], e["geom"]
            planes = {l: unary_union([z for _l, z in sp.zones_of(net, l)]) for l in sp.cu if l != own and sp.zones_of(net, l)}
            if net == pour_net:
                for l in pour_layers:
                    if l != own and l not in planes:
                        planes[l] = None         # poured round whatever routing leaves there
            row = dict(part=ref, pad=num, net=net, area_mm2=round(g.area, 3), layers=sorted(planes, key=sp.cu.index))
            rows.append(row)
            if not planes:
                row.update(vias=0, skipped="no plane of the net on another layer")
                continue
            to = min(planes, key=lambda l: abs(sp.z[l] - sp.z[own]))
            h = abs(sp.z[to] - sp.z[own])
            under = None if any(p is None for p in planes.values()) else unary_union(list(planes.values()))
            # what the footprint or the board already has in the pad
            have = e["own"]
            have += sum(1 for it in {id(x): x for x in sp.query(own, g.bounds) if x.kind == "via" and x.net == net}.values()
                        if g.contains(it.geom))
            best = []
            for size in via_sizes(sp, net):
                need = vias_needed(g.area, size[1], h, sp.tcu.get(to) or MAT.CU_1OZ_MM)
                row.setdefault("need", need)
                if have >= need:
                    break
                got = sites(sp, net, g, under, size, pitch0, vmax)
                p, floor = pitch0, max(size[0], sp.same_net_via_pitch(net))
                while len(got) < min(need, vmax) and p > floor + 1e-9:
                    p = max(floor, p * 0.9)
                    tight = sites(sp, net, g, under, size, p, vmax)
                    got = tight if len(tight) > len(got) else got
                if len(got) > len(best):
                    best, row["via_mm"] = got, list(size)
                if len(best) >= min(need, vmax):
                    break
            row["have"] = have
            if have >= row["need"]:
                row.update(vias=0, skipped=f"the pad has {have} of its own")
                continue
            for x, y in best:
                # an earlier array's via, or two tight sites, can rule one out
                if sp.via_violations(net, x, y, size=row["via_mm"][0], drill=row["via_mm"][1], first=True):
                    continue
                added.append(sp.add_via(net, x, y, owner=(OWNER, ref, num), size=row["via_mm"][0],
                                        drill=row["via_mm"][1]))
            row["vias"] = sum(1 for v in added if v.owner == (OWNER, ref, num))
            if row["vias"] < row["need"]:
                row["short"] = "no more legal sites in the pad"
            side = "tent_vias_back" if own == sp.cu[0] else "tent_vias_front"
            if row["vias"] and (sp.settings or {}).get(side, True) is False:
                row["note"] = "the board leaves vias untented on the far side: plug or fill them, or the pad loses solder"
    finally:
        sp.via_in_pad = saved
    n = sum(1 for r in rows if r.get("vias"))
    if rows:
        log(f"pad vias: {len(added)} in {n} of {len(rows)} exposed pads ("
            + ", ".join(f"{r['part']}.{r['pad']} {r['vias']}/{r.get('need', '-')}" for r in rows[:12]) + ")")
    return added, rows


def wanted(info, board_path=None, opts=None):
    """Whether the board has an exposed pad and vias are on (setting thermal_vias)."""
    return float(CN.setting("thermal_vias", board_path, opts)) > 0 and bool(exposed_pads(info))


def lay(staged, info, plan, out, sev=None, opts=None, log=print):
    """The arrays on the unrouted board `staged` (its project files beside it), written locked to `out`. Returns
    {pads: rows, vias, uuids}; `out` is written only when there are vias."""
    from haslam.board.kicad_file import load

    from . import critical_write as W
    from .critical_space import Space
    b = load(staged)
    sp = Space(b, info, plan=plan, sev=sev or {})
    vias, rows = place(sp, b, opts, log=log)
    for v in vias:
        v.uuid = W.new_uuid()
    if vias:
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        W.append_items(staged, out, vias=[(v.net, v.geom.x, v.geom.y, v.width, v.drill, v.uuid, True) for v in vias])
    return dict(pads=rows, vias=len(vias), uuids=[v.uuid for v in vias])
