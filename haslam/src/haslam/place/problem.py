# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The placement problem: what moves, what is fixed, and the shapes legality is judged on.

    prob = Problem.build(board)            # haslam.board.model.Board
    prob.parts[i].rots[k]                  # shapes of movable part i at rotation 90*k degrees

Movable parts are the unlocked footprints with pads or graphics; fixed obstacles are the
locked footprints, rule areas that keep out footprints (or pads), and everything outside the
Edge.Cuts outline. Each part keeps its side (v0). Through-hole and NPTH pads block both
sides.

Shapes, per rotation, as rectangles (x0, y0, x1, y1) in mm relative to the footprint origin
(board frame, y down):
- `own`: the occupancy on the part's side: the bounding box of the courtyard (else the body,
  else the pads), grown to cover every pad inflated by half the copper clearance. Two parts
  whose `own` rectangles are disjoint have disjoint courtyards and pads at least the
  clearance apart.
- `opp`: rectangles on the other side: drilled pads (inflated likewise) and the courtyard the
  footprint draws on the opposite side (`Footprint.courtyard_back`).
- `board`: what must lie inside the outline: the pads' copper inflated by the copper-to-edge
  clearance, plus the courtyard when the part fits on the board with it.
- `pins`: every pad's position.
CP-SAT works on these rectangles at the grid `g` (rounded outward, so grid-legal is legal);
the exact check in haslam.place.legalize uses KiCad's polygons.

Grid coordinates: a part's origin is at (ox + X*g, oy + Y*g) for integers X, Y; grid cell
(i, j) covers [ox + i*g, ox + (i+1)*g] x [oy + j*g, oy + (j+1)*g]. A grid rectangle
(a, b, c, d) relative to the origin covers cells X+a .. X+b-1 and Y+c .. Y+d-1.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import box

from haslam.board import transform
from haslam.board.kicad_file import margin_shapes

ROTS = (0.0, 90.0, 180.0, 270.0)
COURTYARD_EXCESS = 0.25   # mm around pads for footprints that draw no courtyard
GRID_LADDER = (0.025, 0.05, 0.1, 0.2, 0.25)
EPS = 1e-6
KEEP_IN_TOL = 0.05   # mm a courtyard may cross its hard keep-in's edge (rounding only; relations.REGION_TOL_MM)
# Placement legality profile (haslam-exact-legality.md, "Severities"). FIXED_ERROR_CHECKS are errors
# whatever the board's project says: a part that collides, sits on another net's copper, crowds
# the board edge or enters a rule area is a defect on any board (DFM-01/02 in dfm-fab-limits.md).
# Per-object waivers still work: custom .kicad_dru rules, KiCad's own exemptions (castellated and
# edge-connector pads at the edge), violations inside one footprint.
#   "level_c" (default): on a project that waives courtyards_overlap, courtyards are kept at
#     IPC-7351 density Level C instead of as drawn: each is taken in by Level B's excess minus
#     Level C's (0.25 - 0.10 mm), so neighbours' margins may overlap (the human layouts of such
#     boards do: half their courtyard overlaps are < 10% of the smaller courtyard) but no part
#     sits on or under another. On every other project it is the same as "strict". KiCad cannot
#     check partial overlap (it skips a negative courtyard_clearance), so the scorer's
#     legal_strict flags those margins; each such placement carries a warn hazard.
#   "strict": drawn courtyards everywhere (a dense waiving board may then not fit: git4dcc d24).
#   "board": the project's severities decide, as before.
#   "strict_then_level_c" (default): haslam.place.pipeline.place runs "strict" and falls back to
#     "level_c" only when strict leaves placement errors (the severity ladder). A single Problem
#     cannot ladder: built with this mode (the joint loop's windows) it is "level_c", the profile
#     that accepts whatever either rung placed.
FIXED_ERROR_CHECKS = ("courtyards_overlap", "copper_edge_clearance", "items_not_allowed", "clearance",
                      "shorting_items", "hole_clearance")
PLACE_SEVERITY = "strict_then_level_c"
LADDER_MODE = "strict_then_level_c"
COURTYARD_LEVEL_C_SHRINK = 0.25 - 0.10
# pads KiCad leaves out of the copper-to-edge check (drc_test_provider_edge_clearance.cpp):
# castellated pads and edge-connector ("connect") pads
EDGE_EXEMPT_FAB = ("castellated",)

_GROUND_RE = re.compile(r"^(A|D|P|S|C|PWR|SIG|CHASSIS|EARTH)?(GND|VSS|GROUND|0V)\w*$|^(EARTH|PE|SHIELD)$", re.I)
_POWER_RE = re.compile(
    r"^([+-]?\d+V\d*|[+-]?\d+V\d*\w*|V(CC|DD|BUS|BAT|IN|SYS|CORE|IO|USB|EE|SS|PP|M|AA|CCA|CCIO|DDA|DDIO)\w*|"
    r"\+\w+|PWR\w*|VPWR\w*|BAT\w*|VBAT\w*|[+-]?\d+V\d*_\w+|\w*_(\d+V\d*|VCC|VDD|PWR))$", re.I)


def clean_net(name):
    """Net name without the sheet path, for name heuristics."""
    n = name.rsplit("/", 1)[-1] if name else ""
    return n.replace("{slash}", "/").strip()


def net_class_guess(name, n_pins, n_parts_total):
    """'ground', 'power' or 'signal' from the name and fan-out (fallback without a brief)."""
    n = clean_net(name)
    if _GROUND_RE.match(n):
        return "ground"
    if _POWER_RE.match(n):
        return "power"
    if n_pins >= max(12, 0.4 * n_parts_total):
        return "power"
    return "signal"


# ----------------------------------------------------------------------------- rectangles
def rect_union(rs):
    rs = [r for r in rs if r is not None]
    if not rs:
        return None
    return (min(r[0] for r in rs), min(r[1] for r in rs), max(r[2] for r in rs), max(r[3] for r in rs))


def rect_grow(r, d):
    return None if r is None else (r[0] - d, r[1] - d, r[2] + d, r[3] + d)


def rect_area(r):
    return max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])


def rot_rect(r, rot, s):
    """The bounding box of a library-frame rectangle at pose rotation `rot` and side sign `s`,
    as offsets from the origin. Exact at multiples of 90 degrees (axis-aligned rectangles stay
    axis-aligned); at other angles the box of the rotated rectangle."""
    x0, y0, x1, y1 = r
    px, py = transform.pads_xy(np.array([x0, x1, x1, x0]), np.array([y0, y0, y1, y1]), 0.0, 0.0, rot, s)
    return (float(px.min()), float(py.min()), float(px.max()), float(py.max()))


def to_grid(r, g):
    """mm offsets -> grid rectangle (a, b, c, d), rounded outward."""
    return (math.floor(r[0] / g + EPS), math.ceil(r[2] / g - EPS), math.floor(r[1] / g + EPS),
            math.ceil(r[3] / g - EPS))


def pad_corners(p):
    """(4, 2) library-frame corners of a pad's copper (its rectangle; circles and ovals by
    their bounding rectangle)."""
    w, h = p.size
    ox, oy = p.offset or (0.0, 0.0)
    u = np.array([-w / 2, w / 2, w / 2, -w / 2]) + ox
    v = np.array([-h / 2, -h / 2, h / 2, h / 2]) + oy
    c, s = transform.cos_sin(p.lrot)
    return np.column_stack([p.lx + u * c + v * s, p.ly - u * s + v * c])


def pad_lib_rect(p, custom=False, layer=None):
    """Library-frame bounding rectangle of a pad's copper and hole. Custom pads: of their anchor
    only (the courtyard is assumed to cover the primitives, see Problem._part), unless `custom`,
    when the rectangle bounds the anchor and its primitives (Pad.outline, as legalize.pad_shape
    draws it; place_custom_pad_copper). A footprint without a courtyard otherwise has no model of
    its primitives at all: dodgeclock's PCB antenna A1 (TI SWRU120B) is 25.6 x 8.6 mm of custom-pad
    copper modelled as two 1-1.5 mm anchors, and the placer put passives on it (chan-ladder).
    A padstack: of its copper on `layer`, or on every layer without one."""
    if getattr(p, "layer_shapes", None):
        from .legalize import pad_shape
        ls = [layer] if layer else [None, *p.layer_shapes]
        return rect_union([tuple(float(v) for v in pad_shape(p, l).bounds) for l in ls])
    c = pad_corners(p)
    r = (float(c[:, 0].min()), float(c[:, 1].min()), float(c[:, 0].max()), float(c[:, 1].max()))
    if custom and p.shape == "custom" and getattr(p, "outline", None) is not None and not p.outline.is_empty:
        from .legalize import pad_shape
        try:
            b = pad_shape(p).bounds
            r = rect_union([r, (float(b[0]), float(b[1]), float(b[2]), float(b[3]))])
        except Exception:       # noqa: BLE001 - the anchor rectangle is the fallback
            pass
    return rect_union([r, hole_lib_rect(p)])


def _custom_inside(p, ucy):
    """A custom pad whose copper (anchor and primitives) lies inside the courtyard polygon ucy (library frame)."""
    if ucy is None or ucy.is_empty or p.shape != "custom" or getattr(p, "outline", None) is None:
        return False
    from .legalize import pad_shape
    try:
        return bool(ucy.buffer(1e-6).covers(pad_shape(p)))
    except Exception:       # noqa: BLE001 - not known to be inside: its box stands
        return False


def hole_lib_rect(p):
    if not p.drill:
        return None
    w, h = p.slot if p.slot else (p.drill, p.drill)
    u = np.array([-w / 2, w / 2, w / 2, -w / 2])
    v = np.array([-h / 2, -h / 2, h / 2, h / 2])
    c, s = transform.cos_sin(p.lrot)
    x = p.lx + u * c + v * s
    y = p.ly - u * s + v * c
    return (float(x.min()), float(y.min()), float(x.max()), float(y.max()))


def polys_lib_rect(polys):
    if not polys:
        return None
    b = shapely.total_bounds(np.asarray(polys, dtype=object))
    if not np.all(np.isfinite(b)):
        return None
    return tuple(float(v) for v in b)


def _cluster_rects(rects, max_n=64):
    """Merge rectangles that touch or overlap into their bounding boxes (rows and columns of
    pads become one rectangle each, the gaps between them stay open), repeated until stable;
    beyond max_n groups, the pair whose union adds the least area merges, repeatedly (many
    groups are first pooled on a coarse grid). Vectorized: a 676-ball BGA takes milliseconds
    (the pairwise Python loop took minutes, 461 s of Problem.build on one board)."""
    rs = [tuple(r) for r in rects if r is not None]
    if len(rs) <= 1:
        return rs
    R = np.array(rs, dtype=float)
    R = _merge_touching(R)
    if len(R) > 4 * max_n:
        # pool on a coarse grid first: k x k cells over the extent
        k = int(math.ceil(math.sqrt(4 * max_n)))
        x0, y0 = R[:, 0].min(), R[:, 1].min()
        w = max(1e-9, R[:, 2].max() - x0)
        h = max(1e-9, R[:, 3].max() - y0)
        cx = np.minimum(k - 1, ((R[:, 0] + R[:, 2]) / 2 - x0) / w * k).astype(int)
        cy = np.minimum(k - 1, ((R[:, 1] + R[:, 3]) / 2 - y0) / h * k).astype(int)
        cell = cx * k + cy
        R = np.array([[R[cell == c, 0].min(), R[cell == c, 1].min(), R[cell == c, 2].max(), R[cell == c, 3].max()]
                      for c in np.unique(cell)])
        R = _merge_touching(R)
    while len(R) > max_n:
        area = (R[:, 2] - R[:, 0]) * (R[:, 3] - R[:, 1])
        ux0 = np.minimum(R[:, None, 0], R[None, :, 0])
        uy0 = np.minimum(R[:, None, 1], R[None, :, 1])
        ux1 = np.maximum(R[:, None, 2], R[None, :, 2])
        uy1 = np.maximum(R[:, None, 3], R[None, :, 3])
        cost = (ux1 - ux0) * (uy1 - uy0) - area[:, None] - area[None, :]
        np.fill_diagonal(cost, np.inf)
        i, j = np.unravel_index(int(np.argmin(cost)), cost.shape)
        u = [ux0[i, j], uy0[i, j], ux1[i, j], uy1[i, j]]
        keep = np.ones(len(R), dtype=bool)
        keep[[i, j]] = False
        R = _merge_touching(np.vstack([R[keep], [u]]))
    return [tuple(float(v) for v in r) for r in R]


def _inside(r, c):
    return c[0] - 1e-9 <= r[0] and c[1] - 1e-9 <= r[1] and r[2] <= c[2] + 1e-9 and r[3] <= c[3] + 1e-9


def _merge_touching(R):
    """Rectangles (n, 4) merged into the bounding boxes of their touching groups, until no two
    groups touch."""
    from scipy.sparse.csgraph import connected_components
    while len(R) > 1:
        t = ((R[:, None, 0] <= R[None, :, 2] + 1e-9) & (R[None, :, 0] <= R[:, None, 2] + 1e-9)
             & (R[:, None, 1] <= R[None, :, 3] + 1e-9) & (R[None, :, 1] <= R[:, None, 3] + 1e-9))
        n, lab = connected_components(t, directed=False)
        if n == len(R):
            break
        out = np.empty((n, 4))
        for c in range(n):
            m = lab == c
            out[c] = (R[m, 0].min(), R[m, 1].min(), R[m, 2].max(), R[m, 3].max())
        R = out
    return R


def edge_cut_polys(fp):
    """Closed regions a footprint's Edge.Cuts graphics cut out (library frame)."""
    if not fp.edge_cuts:
        return []
    polys = list(shapely.polygonize(fp.edge_cuts).geoms)
    return [p for p in polys if p.area > 0]


def edge_cut_lib_rect(fp):
    if not fp.edge_cuts:
        return None
    return polys_lib_rect(list(fp.edge_cuts))


def draws_outline(fp, board, tol=0.05):
    """Whether fp's Edge.Cuts lie on the board's outer boundary (it draws the outline rather
    than cutting a hole): most of their length within `tol` of an outline exterior, at the
    footprint's pose in the file."""
    outs = [p for p in (board.outline or []) if p.area > 0]
    if not fp.edge_cuts or not outs or not fp.on_board:
        return False
    from shapely.ops import transform as _map
    from haslam.board import transform
    ext = shapely.union_all([p.exterior for p in outs]).buffer(tol)
    total = on = 0.0
    for ln in fp.edge_cuts:
        g = _map(lambda lx, ly: transform.to_board(lx, ly, fp.x, fp.y, fp.rot, fp.side), ln)
        total += g.length
        on += g.intersection(ext).length
    return total > 0 and on >= 0.5 * total


_HEATSINK_MOUNT = re.compile(r"TO-?(220|247|3P|218|264|126|3)\b|Heatsink|heatsink|HeatSink", re.I)


def right_angles_only(fp):
    """Footprints that keep right angles when every other part may turn freely: heatsink-
    mount packages with a tab hole (TO-220, TO-247, TO-3P, ...) and heatsinks themselves."""
    name = f"{fp.lib_id} {getattr(fp, 'value', '')}"
    if not _HEATSINK_MOUNT.search(name):
        return False
    if "heatsink" in name.lower():
        return True
    return any(p.drill and (p.kind == "np_thru_hole" or max(p.size) >= 3.0) for p in fp.pads)


def _turn_tables(angles):
    """turn[k][q]: the rotation q quarter turns from rotation k (k itself when the set has no
    such angle); ring[k]: (previous, next) rotation in angle order."""
    key = {round(a % 360.0, 6): k for k, a in enumerate(angles)}
    turn = []
    for a in angles:
        turn.append([key.get(round((a + 90.0 * q) % 360.0, 6), None) for q in range(4)])
    for k, row in enumerate(turn):
        for q in range(4):
            if row[q] is None:
                row[q] = k
    order = sorted(range(len(angles)), key=lambda k: angles[k] % 360.0)
    ring = [None] * len(angles)
    for t, k in enumerate(order):
        ring[k] = (order[t - 1], order[(t + 1) % len(order)])
    return turn, ring


def edge_exempt(pad):
    """KiCad's copper-to-edge check skips this pad: a castellated pad (its fabrication
    property) or an edge-connector pad (type 'connect'), drc_test_provider_edge_clearance.cpp."""
    return pad.kind == "connect" or getattr(pad, "fab", "") in EDGE_EXEMPT_FAB


def keepout_sides(ko):
    """Board sides (0 front, 1 back) a rule area applies to: its copper or courtyard layers
    of a side, *.Cu, F&B.Cu and inner copper for both, no layers at all for both; a rule
    area only on other layers (a library's keepout on Dwgs.User) applies to neither."""
    lays = ko.layers or []
    if not lays:
        return {0, 1}
    out = set()
    for ly in lays:
        if ly in ("*.Cu", "F&B.Cu") or (ly.startswith("In") and ly.endswith(".Cu")):
            out |= {0, 1}
        elif ly in ("F.Cu", "F.CrtYd", "F.Courtyard"):
            out.add(0)
        elif ly in ("B.Cu", "B.CrtYd", "B.Courtyard"):
            out.add(1)
    return out


def geom_to_lib(geom, x, y, rot, side):
    """A board-frame shapely geometry in the library frame of a footprint at (x, y, rot,
    side) (the inverse of transform.place_geom)."""
    def f(xy):
        u, v = transform.to_local(xy[:, 0], xy[:, 1], x, y, rot, side)
        return np.column_stack([u, v])
    return shapely.transform(geom, f)


POINT = (-0.05, -0.05, 0.05, 0.05)    # occupancy of a part with nothing on its own side


def _on_own_copper(p, part_side):
    """The pad has copper on its footprint's side (no layers listed counts as yes)."""
    own = "F.Cu" if part_side == "F" else "B.Cu"
    lays = p.layers or []
    if not lays:
        return True
    if not any(ly.endswith(".Cu") for ly in lays):
        return False         # paste-only or technical pads have no copper
    return any(ly == own or ly in ("*.Cu", "F&B.Cu") for ly in lays)


def _on_far_copper(p, part_side):
    """The pad has copper on the side opposite its footprint's (B.Cu under a front part,
    F.Cu under a back part, *.Cu, F&B.Cu, inner layers count as both)."""
    far = "B.Cu" if part_side == "F" else "F.Cu"
    for ly in p.layers or []:
        if ly == far or ly in ("*.Cu", "F&B.Cu") or (ly.startswith("In") and ly.endswith(".Cu")):
            return True
    return False


def is_drilled(p):
    return p.kind in ("thru_hole", "np_thru_hole") or bool(p.drill)


def fixed_mask(board):
    """Solder-mask apertures drawn at board level (F/B.Mask graphics): a pad under one is
    exposed with whatever else the aperture opens (KiCad's solder_mask_bridge). [(side,
    geometry)]."""
    g = getattr(board, "graphics", None)
    if not isinstance(g, dict):
        return []
    return [(0 if ly == "F.Mask" else 1, q) for ly in ("F.Mask", "B.Mask") for q in g.get(ly, ()) if not q.is_empty]


def fixed_copper(board):
    """Copper graphics at board level (gr_line/arc/circle/rect/poly/text on F.Cu or B.Cu):
    fixed copper a place task keeps. [(side, shapely geometry, net)]. From haslam.board's
    Board.graphics (no net: clearance to every net); boards loaded without it are read with
    haslam.board's S-expression parser (with nets, no text)."""
    shapes = _fixed_copper_shapes(board)
    return shapes


def fixed_text(board):
    """Board-level copper the shapes do not cover: copper text, whose haslam.board box is an
    estimate (an unexpanded ${REVISION} makes it longer than KiCad draws it). A grid obstacle
    only: the exact check leaves text to KiCad's DRC in the loop. [(side, geometry, '')]."""
    shapes = _fixed_copper_shapes(board)
    if not isinstance(getattr(board, "graphics", None), dict):
        return []
    out = []
    by_side = {0: [g for s, g, _ in shapes if s == 0], 1: [g for s, g, _ in shapes if s == 1]}
    for ly in ("F.Cu", "B.Cu"):
        side = 0 if ly == "F.Cu" else 1
        cover = shapely.union_all(by_side[side]) if by_side[side] else None
        for g in board.graphics.get(ly, ()):
            if g.is_empty:
                continue
            if cover is not None and g.difference(cover.buffer(0.01)).area < 0.05 * g.area:
                continue
            out.append((side, g, ""))
    return out


def board_texts(board):
    """Board-level copper text by uuid: {uuid: geometry}, the same box as Board.graphics
    (haslam.board.kicad_file._text_box, knockout margin included), read from the board file so a
    KiCad DRC item naming the text ('PCB text ... on B.Cu', with its uuid) finds it."""
    from pathlib import Path

    from haslam.board import sexpr
    from haslam.board.kicad_file import _shape_layers, _text_box, parse_board
    path = getattr(board, "path", "")
    if not path or not Path(path).exists():
        return {}
    try:
        tree = parse_board(Path(path).read_text(encoding="utf-8", errors="replace"))
    except (ValueError, OSError):
        return {}
    out = {}
    for node in tree:
        if type(node) is not list or not node or node[0] != "gr_text":
            continue
        if not any(ly.endswith(".Cu") for ly in _shape_layers(node)):
            continue
        u = sexpr.value(node, "uuid") or sexpr.value(node, "tstamp")
        b = _text_box(node)
        if u and b is not None and not b.is_empty:
            out[u] = b
    return out


def inner_copper(board):
    """Copper graphics at board level on inner layers (In1.Cu ...): [(shapely geometry, net)]. A
    drilled pad or a via reaches every inner layer, so they keep their clearance from it; parts
    without drilled pads sit above it. Read like fixed_copper (empty without the board file)."""
    return [(gm, net) for _, gm, net in _fixed_copper_shapes(board, inner=True)]


def _fixed_copper_shapes(board, inner=False):
    from pathlib import Path

    from haslam.board import sexpr
    from haslam.board.kicad_file import GR_SHAPES, parse_board, shape_pieces
    path = getattr(board, "path", "")
    if not path or not Path(path).exists():
        return []
    try:
        tree = parse_board(Path(path).read_text(encoding="utf-8", errors="replace"))
    except (ValueError, OSError):
        return []
    out = []
    for node in tree:
        if type(node) is not list or not node or node[0] not in GR_SHAPES:
            continue
        layer = sexpr.value(node, "layer")
        if inner != bool(isinstance(layer, str) and re.fullmatch(r"In\d+\.Cu", layer)):
            continue
        if not inner and layer not in ("F.Cu", "B.Cu"):
            continue
        st = sexpr.first(node, "stroke")
        w = sexpr.value(st, "width") if st is not None else sexpr.value(node, "width")
        try:
            w = float(w) if w is not None else 0.0
        except ValueError:
            w = 0.0
        try:
            opens, rings = shape_pieces(node)
        except (TypeError, ValueError, IndexError):
            continue
        fill = sexpr.value(node, "fill")
        geoms = []
        from shapely.geometry import LineString, Polygon
        for pl in opens:
            if len(pl) >= 2:
                geoms.append(LineString(pl).buffer(max(w, 1e-3) / 2))
        for r in rings:
            if len(r) >= 4:
                geoms.append(Polygon(r).buffer(w / 2) if fill in ("yes", "solid") else
                             LineString(r).buffer(max(w, 1e-3) / 2))
        net = ""
        nn = sexpr.first(node, "net")
        if nn is not None and len(nn) > 1:
            net = nn[-1] if len(nn) > 2 else nn[1]
        for gm in geoms:
            if not gm.is_empty:
                out.append((2 if inner else 0 if layer == "F.Cu" else 1, gm, net))
    return out


def geom_cover_rects(geom, tol):
    """Small rectangles covering a geometry: its outline simplified at `tol` and cut into
    one bounding box per piece of a grid of cells (keeps thin arcs from blocking the area
    they enclose)."""
    x0, y0, x1, y1 = geom.bounds
    if geom.area >= 0.9 * max(1e-12, (x1 - x0) * (y1 - y0)):
        return [(x0, y0, x1, y1)]
    step = max(tol * 10, max(x1 - x0, y1 - y0) / 24)
    out = []
    nx = max(1, int(math.ceil((x1 - x0) / step)))
    ny = max(1, int(math.ceil((y1 - y0) / step)))
    for i in range(nx):
        for j in range(ny):
            cell = box(x0 + i * step, y0 + j * step, min(x1, x0 + (i + 1) * step), min(y1, y0 + (j + 1) * step))
            piece = geom.intersection(cell)
            if not piece.is_empty and piece.area > 0:
                out.append(piece.bounds)
    return out


# ----------------------------------------------------------------------------- types
@dataclass
class Rot:
    """One rotation of a part: rectangles in mm (offsets from the origin) and on the grid."""
    rot: float
    own: tuple
    opp: tuple            # tuple of rects on the other side
    board: tuple          # must lie inside the outline
    crt: tuple            # courtyard (or body) only, for reporting
    pins: np.ndarray      # (n_pads, 2) mm offsets
    g_own: tuple = None
    g_opp: tuple = ()
    g_board: tuple = None
    own_rects: tuple = ()        # occupancy on the part's side: courtyard cover, pad groups (own = their box)
    g_own_rects: tuple = ()
    g_own_rects_exact: tuple = ()
    g_own_exact: tuple = None   # g_own without the routing margin
    g_board_exact: tuple = None  # g_board without the routing margin
    boards: tuple = ()           # rectangles that must each lie inside (one, or pad groups)
    g_boards: tuple = ()
    g_boards_exact: tuple = ()
    thru: tuple = ()             # drilled pads (+ clearance) with their table: ((rect mm), t), see _inner_copper
    g_thru: tuple = ()           # the same on the grid: (i0, i1, j0, j1, t), fan-out via sites included
    g_thru_base: tuple = ()      # g_thru without the fan-out via sites (set_margin adds them)


@dataclass
class Part:
    i: int
    uuid: str
    ref: str
    value: str
    lib_id: str
    side: str
    s: float              # +1 front, -1 back
    movable: bool
    fp: object            # haslam.board.model.Footprint
    x0: float             # input pose
    y0: float
    rot0: float
    tht: bool             # has drilled pads (blocks both sides)
    decor: bool           # no pads (logo, graphic): never blocks routing
    has_courtyard: bool
    rots: list = field(default_factory=list)   # Rot per allowed rotation (fixed parts: one)
    pad_net: np.ndarray = None                   # net index per pad, -1 = none
    fits: bool = True     # the courtyard fits on the board (else only pads must be inside)
    shape_key: tuple = ()  # parts with equal keys are interchangeable geometrically
    kind: str = ""        # the brief's part kind (connector, capacitor, ic, ...)

    @property
    def area(self):
        return rect_area(self.rots[0].own)


@dataclass
class Net:
    i: int
    name: str
    kind: str             # ground | power | signal (or a brief role)
    weight: float
    pins: list            # [(part index, pad index)]


@dataclass
class Obstacle:
    """A fixed rectangle on one side (0 = front, 1 = back), in mm and on the grid."""
    side: int
    rect: tuple
    g: tuple              # absolute grid rect (i0, i1, j0, j1): cells i0..i1-1, j0..j1-1
    why: str


def margin_for_util(util):
    """The auto margin for a utilization: about 1 mm on an empty board, nothing above 70 %."""
    return float(min(1.0, max(0.0, 2.0 * (0.7 - util))))


class Problem:
    """Everything the seed, annealer and legalizer need, derived once from a Board."""

    def __init__(self):
        self.board = None
        self.parts = []
        self.nets = []
        self.obstacles = []
        self.g = 0.1
        self.ox = self.oy = 0.0
        self.ncx = self.ncy = 0
        self.outline = None
        self.inside = None          # bool (ncx, ncy): cell fully inside the outline
        self.sat_out = None         # summed-area table of cells NOT inside, shape (ncx+1, ncy+1)
        self.cover = []             # grid rects (i0, i1, j0, j1) inside the outline, overlapping
        self.held = set()
        self.kin, self.kin_tabs, self.kin_cover, self.kin_names, self.kin_ok = {}, [], [], [], []   # set_keep_in
        self.kin_geom = []
        self.clearance = 0.0
        self.edge_clearance = 0.0
        self.notes = []

    # ------------------------------------------------------------------ construction
    @classmethod
    def build(cls, board, grid=None, net_kinds=None, rotations=ROTS, held=(), angle_step=None, severity=None,
              part_rotations=None, custom_pad_copper=False):
        """net_kinds: optional {net name: 'ground'|'power'|'signal'|role} (from the brief).
        held: footprint uuids kept where they are and left out of the nets (e.g. staged parts
        that carry Edge.Cuts, whose place on the board the task does not tell).
        angle_step: also offer every multiple of this many degrees to parts that may turn
        freely (not heatsink-mount packages); the right angles stay the first rotations.
        severity: 'level_c' (FIXED_ERROR_CHECKS are errors whatever the project says, with
        courtyards at IPC Level C where the project waives them), 'strict' (drawn courtyards
        everywhere), 'board' (the project's severities) or 'strict_then_level_c' (here the same
        as 'level_c'; the ladder is haslam.place.pipeline.place's); None: the project's
        HASLAM_PLACE_SEVERITY text variable, else the HASLAM_PLACE_SEVERITY environment variable,
        else PLACE_SEVERITY.
        part_rotations: {uuid: [angles]} the only rotations of those movable parts (an intent's orient
        relation, haslam.place.relations; no angle_step extras for them).
        custom_pad_copper: model custom pads by their anchor and primitives (pad_lib_rect)."""
        P = cls()
        P.board = board
        P.custom_pad_copper = bool(custom_pad_copper)
        P.held = set(held)
        P.angle_step = angle_step
        P._rules(board)
        P._severities(board, severity)
        if not P.is_error("copper_edge_clearance"):
            P.edge_clearance = 0.0              # the project does not check copper against the edge
        # Margin-layer shapes: KiCad's DRC tests copper against them as board edges (at their stroke
        # width), wherever they lie inside the outline (an enclosure's or a card guide's keep-back line)
        P.margin_edges = margin_shapes(board) if P.is_error("copper_edge_clearance") else None
        # rule areas a footprint owns move with it (occupancy pieces of the part, see _part);
        # only board-level ones are fixed obstacles
        P._owned_keepouts = {}
        if P.is_error("items_not_allowed"):
            for ko in board.keepouts:
                if ko.footprint and (ko.pads or ko.footprints):
                    P._owned_keepouts.setdefault(ko.footprint, []).append(ko)
        P._domain(board, grid)
        name_to_net = P._nets(board, net_kinds)
        own_rots = part_rotations or {}
        for i, fp in enumerate(board.footprints):
            P.parts.append(P._part(i, fp, name_to_net, own_rots.get(fp.uuid, rotations), own=fp.uuid in own_rots))
        P._fit_check()
        P._grid_shapes()
        P._fixed_obstacles(board)
        P._inner_copper(board)
        P.mov = [p.i for p in P.parts if p.movable]
        P._straddle_check()
        P._pad_reach()
        return P

    def _severities(self, board, mode=None):
        """DRC rule severities of the board's project (haslam.board Rules.severities, from the
        .kicad_pro). In the 'board' mode a check the project sets to 'warning' or 'ignore' is no
        error, so legality does not need it (courtyards_overlap: ignore lets courtyards overlap
        and only copper counts). In 'level_c' and 'strict' FIXED_ERROR_CHECKS stay
        errors; `downgraded` lists the ones the project had downgraded (reported as hazards)."""
        r = getattr(board, "rules", None)
        self.severity = dict(getattr(r, "severities", None) or {}) if r is not None else {}
        if mode is None:
            # every Problem.build without an explicit mode (the joint loop's window re-placement)
            # follows the project's variable, else the environment, else the default
            import os
            mode = (getattr(r, "haslam_vars", None) or {}).get("HASLAM_PLACE_SEVERITY") or \
                os.environ.get("HASLAM_PLACE_SEVERITY") or PLACE_SEVERITY
        mode = str(mode).strip().lower()
        mode = mode.replace("-", "_")
        if mode == LADDER_MODE:
            mode = "level_c"        # one Problem cannot ladder (pipeline.place does)
        if mode not in ("strict", "level_c", "board"):
            raise ValueError(f"place severity {mode!r}: '{LADDER_MODE}', 'strict', 'level_c' or 'board'")
        self.severity_mode = mode
        self.downgraded = {c: self.severity[c] for c in FIXED_ERROR_CHECKS
                           if self.severity.get(c, "error") != "error"}
        self.cy_shrink = COURTYARD_LEVEL_C_SHRINK if (mode == "level_c" and "courtyards_overlap" in self.downgraded) \
            else 0.0
        if mode in ("strict", "level_c"):
            for c in FIXED_ERROR_CHECKS:
                self.severity[c] = "error"

    def is_error(self, check):
        """Legality needs `check`: the project reports it as an error (KiCad's default when the
        project is silent), or the strict or level_c profile makes it one (_severities)."""
        return (getattr(self, "severity", {}) or {}).get(check, "error") == "error"

    def severity_hazards(self):
        """Hazards (shared schema) for the checks the board's project downgrades: in the strict
        and level_c modes haslam kept them as errors (info: the placement may differ from what the project
        allows); in the board mode haslam dropped them (warn: parts may collide, crowd the edge or
        sit in a rule area, and nothing in haslam or KiCad's DRC with these settings says so)."""
        out = []
        what = {"courtyards_overlap": ("assembly", "parts may overlap one another (courtyards and bodies)"),
                "copper_edge_clearance": ("manufacturing", "pads may come closer to the board edge than the "
                                          "edge clearance, where routing or v-scoring can cut them"),
                "items_not_allowed": ("manufacturing", "parts may sit inside rule areas (keepouts)"),
                "clearance": ("electrical", "pads of different nets may sit closer than the clearance"),
                "shorting_items": ("electrical", "pads of different nets may touch"),
                "hole_clearance": ("manufacturing", "drilled holes may come closer to other copper than "
                                   "the hole clearance")}
        for c, sev in sorted(getattr(self, "downgraded", {}).items()):
            cat, risk = what[c]
            if self.severity_mode in ("strict", "level_c"):
                shrink = c == "courtyards_overlap" and self.cy_shrink > 0
                out.append(dict(code="project_check_kept_strict", severity="warn" if shrink else "info", category=cat,
                                message=(f"The board's project sets {c} to '{sev}'; haslam kept courtyards as obstacles "
                                         f"but at IPC-7351 Level C density: each courtyard taken in by "
                                         f"{self.cy_shrink:.2f} mm, so neighbouring courtyards may overlap by up to "
                                         f"{2 * self.cy_shrink:.2f} mm (KiCad would flag them were the check on)."
                                         if shrink else
                                         f"The board's project sets {c} to '{sev}'; haslam placed with it as an error "
                                         "anyway, so the placement is legal under either setting."),
                                objects=[c], evidence=dict(check=c, project=sev, used="error",
                                                           courtyard_shrink_mm=self.cy_shrink if shrink else 0.0,
                                                           source="haslam.place.problem.FIXED_ERROR_CHECKS; IPC-7351 "
                                                                  "courtyard excess B 0.25 / C 0.10 mm"),
                                fix=("Re-place with --severity strict for full courtyards, or "
                                     "--severity board to follow the project (parts may then sit on one another)."
                                     if shrink else
                                     "If the project's waiver is intended (stacked alternates, parts under a "
                                     "module), re-place with HASLAM_PLACE_SEVERITY=board (haslam place --severity board).")))
            elif c in ("clearance", "shorting_items"):
                continue        # the exact model checks pad clearance in both modes (exact._pair)
            else:
                out.append(dict(code="project_check_ignored", severity="warn", category=cat,
                                message=f"The board's project sets {c} to '{sev}', so haslam did not check it: {risk}.",
                                objects=[c], evidence=dict(check=c, project=sev, used=sev,
                                                           source=".kicad_pro rule_severities"),
                                fix="Re-place with the default profile (haslam place --severity level_c or strict), "
                                    "or confirm every such case is intended."))
        return out

    def _rules(self, board):
        r = board.rules
        # the setup's min_clearance is a floor under every netclass in KiCad's DRC (the exact
        # check floors with it too, legalize._net_clr); taking the smaller of the two let a
        # floor above a netclass *shrink* the pad inflation (0.15 -> 0.5 mm moved pads 0.1 mm
        # closer), so grid-disjoint pads sat closer than the board allows
        floor = float(r.clearance or 0.0) if r else 0.0
        clr = [floor]
        if r:
            for nc in r.netclasses.values():
                if nc.clearance:
                    clr.append(max(floor, float(nc.clearance)))
        self.clr_min = min(clr[1:] or [floor if floor > 0 else 0.2])
        self.clr_max = max(clr + [0.0])
        self.clearance = self.clr_max
        e = (r.edge_clearance if r else 0.0) or 0.0
        if r:
            self.edge_by_ref = {}
            pad_rule = None
            for rule in r.custom or []:
                # only a rule for everything: a conditional one names tracks or one footprint
                # (rocket-pcb's mounting holes, kobold's routed edge), not every pad; a rule for
                # one footprint's items applies to that part
                cond = (rule.get("condition") or "").strip()
                if re.fullmatch(r"A\.Type\s*==\s*'[Pp]ad'", cond):
                    # a rule for every pad replaces the board's edge clearance for them
                    for c in rule.get("constraints", []):
                        if c.get("type") == "edge_clearance" and isinstance(c.get("min"), (int, float)):
                            pad_rule = float(c["min"])
                    continue
                if cond:
                    m = re.fullmatch(r"A\.(?:intersectsCourtyard|memberOfFootprint)\('([^']+)'\)|A\.Reference\s*==\s*'([^']+)'",
                                     cond)
                    if m:
                        for c in rule.get("constraints", []):
                            if c.get("type") == "edge_clearance" and isinstance(c.get("min"), (int, float)):
                                self.edge_by_ref[m.group(1) or m.group(2)] = max(0.0, float(c["min"]))
                    continue
                for c in rule.get("constraints", []):
                    if c.get("type") == "edge_clearance" and isinstance(c.get("min"), (int, float)):
                        e = max(e, float(c["min"]))
        if r and pad_rule is not None:
            e = pad_rule
        self.edge_clearance = e
        self.max_error = (r.max_error if r else 0.005) or 0.005
        self.netclass_clr = {}
        if r:
            for name, nc in r.netclasses.items():
                self.netclass_clr[name] = max(floor, float(nc.clearance)) if nc.clearance else self.clr_min

    def _domain(self, board, grid):
        polys = [p for p in board.outline if p.area > 0]
        if polys:
            outline = shapely.union_all(polys)
        else:
            # no closed outline: the box around locked parts, else around everything
            fps = [f for f in board.footprints if f.locked] or board.footprints
            pts = np.array([[f.x, f.y] for f in fps]) if fps else np.zeros((1, 2))
            area = sum(rect_area(polys_lib_rect(f.courtyard or f.body) or (0, 0, 1, 1)) for f in board.footprints)
            half = max(10.0, math.sqrt(max(area, 1.0) * 2.5) / 2)
            c = pts.mean(axis=0)
            outline = box(c[0] - half, c[1] - half, c[0] + half, c[1] + half)
            self.notes.append("no closed Edge.Cuts outline: placing in a box")
        self.outline = outline
        x0, y0, x1, y1 = outline.bounds
        span = max(x1 - x0, y1 - y0)
        if grid is None:
            grid = next((g for g in GRID_LADDER if span / g <= 1000), GRID_LADDER[-1])
        self.g = g = float(grid)
        self.ox, self.oy = x0, y0
        self.ncx = max(1, int(math.ceil((x1 - x0) / g - EPS)))
        self.ncy = max(1, int(math.ceil((y1 - y0) / g - EPS)))
        # a cell is inside when its whole square is: test centres against the outline
        # shrunk by the half-diagonal
        shrunk = outline.buffer(-g * 0.70711, join_style="mitre")
        cx = x0 + (np.arange(self.ncx) + 0.5) * g
        cy = y0 + (np.arange(self.ncy) + 0.5) * g
        XX, YY = np.meshgrid(cx, cy, indexing="ij")
        if shrunk.is_empty:
            inside = np.zeros((self.ncx, self.ncy), dtype=bool)
        else:
            inside = shapely.contains_xy(shrunk, XX, YY)
        self.inside = inside
        self.sat_out = sat(~inside)
        self.cover = cover_rects(inside)
        self.rect_board = abs(outline.area - (x1 - x0) * (y1 - y0)) < 1e-6 * max(1.0, outline.area)

    def _nets(self, board, net_kinds):
        pins = {}
        for i, fp in enumerate(board.footprints):
            if fp.uuid in self.held and not fp.on_board:
                continue      # a staged part held off the board: its pins would only mislead
            for k, p in enumerate(fp.pads):
                if p.net:
                    pins.setdefault(p.net, []).append((i, k))
        n_parts = max(1, len(board.footprints))
        name_to_net = {}
        for name in sorted(pins):
            pl = pins[name]
            kind = (net_kinds or {}).get(name) or net_class_guess(name, len(pl), n_parts)
            w = {"ground": 0.1, "power": 0.2}.get(kind, 1.0)
            net = Net(i=len(self.nets), name=name, kind=kind, weight=w, pins=pl)
            name_to_net[name] = net.i
            self.nets.append(net)
        return name_to_net

    def _min_part_area(self):
        """The smallest box any part takes (its courtyard's, else its body's), mm2: space a cover frees in pieces
        smaller than this holds no part."""
        if getattr(self, "_min_part_area_v", None) is None:
            a = [(r[2] - r[0]) * (r[3] - r[1]) for r in (polys_lib_rect(fp.courtyard) or polys_lib_rect(fp.body)
                                                         for fp in self.board.footprints) if r is not None]
            self._min_part_area_v = min((x for x in a if x > 0), default=0.0)
        return self._min_part_area_v

    def _part(self, i, fp, name_to_net, rotations, own=False):
        s = transform.side_sign(fp.side)
        has_cy = bool(fp.courtyard)
        fcy, fcy_back = self._courtyards(fp)
        # without a courtyard the body stands in, pads or not: a logo's copper and mask
        # graphics bridge other parts' pads (stickhub); relax_bodies frees it when the board is
        # too full (a mechanical lid's body covered a whole interposer)
        cy = polys_lib_rect(fcy) or polys_lib_rect(fp.body)
        pads = fp.pads
        # a custom pad's primitives as its box only where no drawn courtyard covers them: inside one, the
        # courtyard's cover models them (a meander antenna folded into a module, 64 x 41 mm, was one box over the
        # parts the module's own courtyard leaves room for)
        custom = getattr(self, "custom_pad_copper", False)
        ucy = shapely.union_all(fcy) if custom and has_cy else None
        own_cu = [custom and p.shape == "custom" and not _custom_inside(p, ucy) for p in pads]
        pad_rects = [pad_lib_rect(p, custom=o) for p, o in zip(pads, own_cu)]
        # pads inflated by the clearance they need from other copper (see module docstring)
        infl, grow = [], []
        # a footprint without a courtyard gets the courtyard excess IPC-7351 would have drawn
        # (0.25 mm): pads closer than that bridge solder mask and starve routing
        excess = 0.0 if has_cy else COURTYARD_EXCESS
        for p, r in zip(pads, pad_rects):
            c = self.clr_min / 2
            if p.net and self.board.nets.get(p.net) is not None:
                nc = self.board.nets[p.net].netclass or "Default"
                cn = self.netclass_clr.get(nc, self.netclass_clr.get(nc.split(",")[0], self.clr_min))
                c = max(self.clr_min / 2, cn - self.clr_min / 2)
            # a mask opening (pad + expansion) keeps half the minimum mask web from others
            if self.is_error("solder_mask_bridge") and any(ly.endswith(".Mask") for ly in p.layers or []):
                from .exact import mask_margin
                rr = self.board.rules
                c = max(c, mask_margin(self, p) + float(getattr(rr, "mask_min_width", 0.0) or 0.0) / 2 + 0.001)
            infl.append(rect_grow(r, max(c, excess)))
            grow.append(max(c, excess))
        # a padstack's copper differs by layer: the rectangle on the part's own and on the other side
        faces = {k: [rect_grow(pad_lib_rect(p, layer=ly), grow[k])
                     for ly in (("F.Cu", "B.Cu") if fp.side == "F" else ("B.Cu", "F.Cu"))]
                 for k, p in enumerate(pads) if getattr(p, "layer_shapes", None)}
        own_infl = [faces[k][0] if k in faces else r for k, r in enumerate(infl)]
        far_infl = [faces[k][1] if k in faces else r for k, r in enumerate(infl)]
        # occupancy pieces: the courtyard (only when the project checks courtyard overlap as an
        # error; a cover of its polygon when it is not a rectangle) or the body of a part that
        # has none, and the pad groups outside it (+ clearance). One box around everything would
        # swallow the space a module leaves between its pin rows (an Arduino footprint on a
        # shield covered 37% of the board) or inside an L-shaped courtyard.
        # pads with copper on the part's own side (an LGA footprint on F whose lands are all on
        # B.Cu, an interposer's, takes room on the back only: see lib_opp)
        near = [k for k, q in enumerate(pads) if is_drilled(q) or _on_own_copper(q, fp.side)]
        # a footprint drawing the board outline (held where it is) keeps every pad: clustered,
        # a castellated module's ring of edge pads became one box over the whole board
        frame = bool(fp.edge_cuts) and draws_outline(fp, self.board)
        # a custom pad's copper outside any drawn courtyard by the cover of its own shape (+ clearance), as a
        # courtyard is covered, not its box: a module's RF trace folded in as one pad, 45 mm across the board
        # between mounting holes, was one box over the holes at every pose, so the module had no spot
        cu_cover = {}
        for k in near:
            if own_cu[k]:
                try:
                    from .legalize import pad_shape
                    g = pad_shape(pads[k]).buffer(grow[k], join_style=2)
                    cv = poly_min_cover_rects(g, self._min_part_area())
                    if cv and _union_area(cv) < _rect_area(infl[k]) - self._min_part_area():
                        cu_cover[k] = cv     # only where it frees at least a part's box over the pad's box
                except Exception:       # noqa: BLE001 - its box stands
                    pass
        plain = [own_infl[k] for k in near if k not in cu_cover]
        pad_pieces = plain if frame else _cluster_rects(plain, max_n=6)
        cu_pieces = [r for k in near if k in cu_cover for r in cu_cover[k]]
        pad_pieces = pad_pieces + cu_pieces
        # copper and mask graphics (logos, mask apertures): copper keeps clearance from other
        # copper, a mask aperture may not expose another part's pads (solder_mask_bridge)
        gr = getattr(fp, "graphics", None) or {}
        g_near = _cluster_rects([rect_grow(polys_lib_rect([g]), self.clr_min / 2)
                                 for ly in ("F.Cu", "F.Mask") for g in gr.get(ly, ()) if not g.is_empty], max_n=4)
        g_far = _cluster_rects([rect_grow(polys_lib_rect([g]), self.clr_min / 2)
                                for ly in ("B.Cu", "B.Mask") for g in gr.get(ly, ()) if not g.is_empty], max_n=4)
        pad_pieces = pad_pieces + [r for r in g_near if not any(_inside(r, q) for q in pad_pieces)]
        cy_pieces = []
        if cy is not None and self.is_error("courtyards_overlap"):
            if has_cy:
                # the cover that leaves free the most of the space its box would block: of the courtyard,
                # beside its pad groups outside it, or of the courtyard and the pad groups together, whichever
                # takes less (a mounting hole's ring past its round courtyard is tighter as a piece of its own)
                u = shapely.union_all(fcy)
                mg = self._min_part_area()
                out = [r for r in pad_pieces if not u.covers(box(*r))]
                cy_pieces = poly_min_cover_rects(u, mg) or [cy]
                if out and not frame:
                    joint = poly_min_cover_rects(shapely.union_all([u] + [box(*r) for r in pad_pieces]), mg)
                    if joint and _union_area(joint) < _union_area(cy_pieces + out) - 1e-9:
                        cy_pieces = joint
            else:
                cy_pieces = [cy]
        cu = shapely.union_all([box(*c) for c in cy_pieces]) if len(cy_pieces) > 1 else None
        rest = [r for r in pad_pieces if not any(_inside(r, c) for c in cy_pieces)
                and not (cu is not None and cu.covers(box(*r)))]
        # the courtyard's cover stays as it is (merging its pieces gives back the space it freed); the pad and
        # graphic pieces past it merge as before
        if len(rest) > 8 and not frame:
            keep = [r for r in rest if r in cu_pieces]
            rest = _cluster_rects([r for r in rest if r not in cu_pieces], max_n=8) + keep
        own_pieces = cy_pieces + rest
        # rule areas the footprint owns (an antenna or sensor keepout): no other part's pads
        # or courtyard inside, on the sides of their layers; KiCad moves them with the part
        # and does not apply them to its own items
        si = 0 if s > 0 else 1
        ko_own, ko_opp = [], []
        for ko in getattr(self, "_owned_keepouts", {}).get(fp.uuid, ()):
            sides = keepout_sides(ko)
            if not sides:
                continue
            lib = geom_to_lib(ko.outline, fp.x, fp.y, fp.rot, fp.side)
            bx0, by0, bx1, by1 = lib.bounds
            rects = poly_cover_rects(lib, max(1e-3, (bx1 - bx0) / 4.0))
            if si in sides:
                ko_own += rects
            if 1 - si in sides:
                ko_opp += rects
        own_pieces = own_pieces + ko_own
        lib_own = rect_union(own_pieces)
        if lib_own is None:   # nothing on its own side: a point
            lib_own = POINT
            own_pieces = [lib_own]
        drilled = [k for k, p in enumerate(pads) if is_drilled(p)]
        # SMD copper on the other side too (a back-side thermal pad under a front part, pads on
        # *.Cu): other parts' copper on that side keeps clear of it
        far = [k for k, p in enumerate(pads) if not is_drilled(p) and _on_far_copper(p, fp.side)]
        lib_opp = _cluster_rects([rect_union([far_infl[k], rect_grow(hole_lib_rect(pads[k]), self.clr_min / 2)])
                                  for k in drilled] + [far_infl[k] for k in far])
        if fcy_back and self.is_error("courtyards_overlap"):
            lib_opp += poly_min_cover_rects(shapely.union_all(fcy_back), self._min_part_area()) or \
                [polys_lib_rect(fcy_back)]
        lib_opp = [r for r in lib_opp if r is not None] + ko_opp + g_far
        cut = edge_cut_lib_rect(fp)
        if cut is not None and frame:
            # the footprint draws the board's own outline (a HAT, bonnet or Feather template, a
            # castellated module's edge): its box is the board, not a hole in it. As a cut it
            # took the whole board on both sides, and every other part collided with it
            cut = None
        if cut is not None:
            # the footprint cuts the board (a lens hole, a window): nothing on either side may
            # come within the copper-to-edge clearance of the cut, and the cut stays inside the
            # outline (a hole across the edge would turn it into a notch)
            lib_cut = cut
            cut = rect_grow(cut, self.edge_clearance + 0.002)
            lib_own = rect_union([lib_own, cut])
            own_pieces = own_pieces + [cut]
            lib_opp.append(cut)
        else:
            lib_cut = None
        # every pad, bare NPTH holes included, keeps the copper-to-edge clearance (conservative:
        # whether KiCad exempts bare holes is unverified, and agreement with KiCad comes first)
        # (KiCad skips castellated and edge-connector pads in that check: they only stay inside)
        exempt = [r for r, q in zip(pad_rects, pads) if edge_exempt(q)]
        cu_rects = [r for r, q in zip(pad_rects, pads) if not edge_exempt(q)] + \
            [polys_lib_rect([q]) for ly in ("F.Cu", "B.Cu") for q in gr.get(ly, ()) if not q.is_empty]
        holes = []
        copper = rect_union(cu_rects)
        if any(p.shape == "custom" for p in pads) and cy is not None:
            copper = rect_union([copper, cy])   # primitives are not in the model: assume the courtyard
        lib_edge = rect_union([rect_grow(copper, self.edge_clearance + 0.002) if copper is not None else None,
                               rect_union(holes), rect_union(exempt)])
        lib_board_full = rect_union([lib_edge, cy if cy is not None else lib_own, lib_cut])
        lib_board_pads = rect_union([lib_edge if lib_edge is not None else lib_own, lib_cut])
        # pad groups that must each lie inside (a module may bridge a cut-out with its pad rows)
        # a custom pad covered by its own shape (cu_cover) lies inside by that cover too, not by its box
        e_cov = []
        for k in cu_cover:
            if not edge_exempt(pads[k]):
                try:
                    from .legalize import pad_shape
                    g = pad_shape(pads[k]).buffer(self.edge_clearance + 0.002, join_style=2)
                    e_cov += poly_min_cover_rects(g, self._min_part_area()) or [rect_grow(pad_rects[k], self.edge_clearance + 0.002)]
                except Exception:       # noqa: BLE001 - its box stands
                    e_cov.append(rect_grow(pad_rects[k], self.edge_clearance + 0.002))
        boxed = [r for k, (r, q) in enumerate(zip(pad_rects, pads)) if not edge_exempt(q) and k not in cu_cover] + \
            [polys_lib_rect([q]) for ly in ("F.Cu", "B.Cu") for q in gr.get(ly, ()) if not q.is_empty]
        groups = _cluster_rects([rect_grow(r, self.edge_clearance + 0.002) for r in boxed] + exempt +
                                [h for h in holes if h is not None], max_n=4) + e_cov
        if lib_cut is not None:
            groups.append(lib_cut)
        lib_board_groups = groups or [lib_board_pads]
        # with custom copper covered by its shape, the part lies inside by its pieces (courtyard or body, and
        # the copper groups with the edge clearance), not by the box around them all: on a board that is no
        # rectangle the box of a trace across it reaches outside
        board_pieces = None
        if cu_cover:
            base = list(cy_pieces) if cy_pieces else ([cy] if cy is not None else [lib_own])
            board_pieces = [r for r in base + groups if r is not None]
        pad_net = np.array([name_to_net.get(p.net, -1) if p.net else -1 for p in pads], dtype=int)
        local = transform.local_pads(fp)
        movable = not fp.locked and fp.uuid not in self.held
        part = Part(i=i, uuid=fp.uuid, ref=fp.ref, value=fp.value, lib_id=fp.lib_id, side=fp.side, s=s,
                    movable=movable, fp=fp, x0=fp.x, y0=fp.y, rot0=fp.rot, tht=bool(drilled),
                    decor=not pads, has_courtyard=has_cy, pad_net=pad_net)
        own_parts = ([cy] if (cy is not None and self.is_error("courtyards_overlap")) else []) + \
            [own_infl[k] for k in near] + \
            ([cut] if cut is not None else []) + ko_own
        part._lib = dict(own=lib_own, opp=lib_opp, board_full=lib_board_full, board_pads=lib_board_pads,
                         board_groups=lib_board_groups, board_pieces=board_pieces,
                         crt=cy if cy is not None else lib_own,
                         own_pads=rect_union([own_infl[k] for k in near] + ([cut] if cut is not None else [])) or POINT,
                         own_parts=[r for r in own_parts if r is not None] or [lib_own],
                         own_pieces=own_pieces,
                         own_pads_pieces=(pad_pieces + ([cut] if cut is not None else []) + ko_own) or [POINT],
                         thru=[(rect_union([infl[k], rect_grow(hole_lib_rect(pads[k]), self.clr_min / 2)]), pads[k].net or "")
                               for k in drilled])
        rots = list(rotations) if movable else [fp.rot]
        part.n_ortho = len(rots)
        if movable and self.angle_step and not own and not right_angles_only(fp):
            step = float(self.angle_step)
            rots += [a for a in np.arange(0.0, 360.0, step).tolist() if a % 90.0 > 1e-9]
        for rot in rots:
            part.rots.append(self._rot(part, rot, local, lib_board_full))
        part.turn, part.ring = _turn_tables([r.rot for r in part.rots])
        # the rotation set too: equal parts swap poses by rotation index (an intent's orient relation
        # can give one of them fewer rotations)
        part.shape_key = (fp.lib_id, fp.side, tuple(np.round(local.ravel(), 4)),
                          tuple(round(v, 4) for v in lib_own), tuple(round(r.rot, 4) for r in part.rots))
        return part

    def _courtyards(self, fp):
        """The footprint's courtyards (own side, other side) as legality uses them: drawn, or
        taken in by cy_shrink (level_c profile on a project that waives courtyards_overlap)."""
        d = getattr(self, "cy_shrink", 0.0)
        if not d:
            return fp.courtyard, fp.courtyard_back
        def take_in(polys):
            out = []
            for p in polys or ():
                q = p.buffer(-d, join_style="mitre")
                out += [g for g in getattr(q, "geoms", [q]) if not g.is_empty]
            return out or list(polys or ())    # a courtyard thinner than 2 d stays as drawn
        return take_in(fp.courtyard), take_in(fp.courtyard_back)

    def _rot(self, part, rot, local, lib_board):
        s = part.s
        L = part._lib
        rr = lambda r: rot_rect(r, rot, s)  # noqa: E731
        own_rects = tuple(rr(r) for r in L.get("own_pieces") or [L["own"]])
        if rot % 90.0 == 0.0:
            own = rr(L["own"])
        else:
            # an odd angle: bounding boxes of each rotated piece (courtyard, every pad), so the
            # grid stays conservative (grid-legal implies legal at the actual angle) without
            # boxing the box of the whole footprint
            own = rect_union([rr(r) for r in L.get("own_parts") or [L["own"]]] + list(own_rects))
        if len(local):
            px, py = transform.pads_xy(local[:, 0], local[:, 1], 0.0, 0.0, rot, s)
            pins = np.column_stack([px, py])
        else:
            pins = np.zeros((0, 2))
        board = rr(lib_board)
        boards = tuple(rr(r) for r in L["board_pieces"]) if L.get("board_pieces") else (board,)
        return Rot(rot=float(rot), own=own, opp=tuple(rr(r) for r in L["opp"]), board=board,
                   crt=rr(L["crt"]), pins=pins, boards=boards, own_rects=own_rects)

    def _fit_check(self):
        """A part whose courtyard cannot fit inside the outline in any rotation only keeps
        its pads inside (e.g. a sensor overhanging the board edge)."""
        for p in self.parts:
            if not p.movable:
                continue
            ok = False
            for r in p.rots:
                if self._fits_somewhere(to_grid(r.board, self.g)):
                    ok = True
                    break
            if not ok:
                p.fits = False
                for r in p.rots:
                    r.board = rot_rect(p._lib["board_pads"], r.rot, p.s)
                    r.boards = tuple(rot_rect(gr, r.rot, p.s) for gr in p._lib["board_groups"])
                self.notes.append(f"{p.ref}: courtyard does not fit on the board; only its pads are kept inside")

    def allow_overhang(self, parts):
        """Let parts' courtyards overhang the board edge (only their pads, with the copper-to-
        edge clearance, stay inside): KiCad checks copper against the edge, not courtyards (a
        radio module's courtyard, keepout and antenna hang over the edge on purpose). An
        escalation step of the closed loop. Returns the refs switched."""
        out = []
        for i in parts:
            p = self.parts[i]
            if not p.movable or getattr(p, "overhang", False) or getattr(p, "outside_ok", None):
                continue
            p.overhang = True
            for r in p.rots:
                r.board = rot_rect(p._lib["board_pads"], r.rot, p.s)
                r.boards = tuple(rot_rect(gr, r.rot, p.s) for gr in p._lib["board_groups"])
                r.g_board = r.g_board_exact = to_grid(r.board, self.g)
                r.g_boards = r.g_boards_exact = tuple(to_grid(b, self.g) for b in r.boards)
            out.append(p.ref)
        if out:
            self.notes.append(f"courtyards may overhang the edge: {', '.join(out[:10])}")
        return out

    def _straddle_check(self):
        """A part that fits nowhere even with only its pads inside (outline, locked parts and
        rule areas considered), whose pins have several pads each (a castellated header:
        a hole on the board and a half hole on the edge per pin), keeps one pad per pin
        inside: the pad row that fits; the others may hang over the edge (part.outside_ok,
        honoured by the exact check). The human design of such a board has them outside too
        (mitayi-pico: 20 of 40 pads of each header)."""
        from .exact import _candidates, _tables
        from .state import State
        todo = [p for p in self.parts if p.movable and not getattr(p, "fits", True)]
        if not todo:
            return
        st = State(self)
        S, pad = _tables(self, st, set(self.mov))
        for p in todo:
            ks = list(range(len(p.rots)))
            if _candidates(self, st, p.i, S, pad, ks, 0.0, 1):
                continue
            pads = p.fp.pads
            by_num = {}
            for k, q in enumerate(pads):
                by_num.setdefault(q.number, []).append(k)
            if not by_num or max(len(v) for v in by_num.values()) < 2:
                continue
            n_rows = max(len(v) for v in by_num.values())
            for row in range(n_rows):
                keep = [sorted(v, key=lambda k: (pads[k].lx, pads[k].ly))[min(row, len(v) - 1)] for v in by_num.values()]
                lib = rect_grow(rect_union([pad_lib_rect(pads[k]) for k in keep]), self.edge_clearance + 0.002)
                saved = [(r.board, r.boards, r.g_board, r.g_boards) for r in p.rots]
                for r in p.rots:
                    r.board = rot_rect(lib, r.rot, p.s)
                    r.boards = (r.board,)
                    r.g_board = to_grid(r.board, self.g)
                    r.g_boards = (r.g_board,)
                    r.g_board_exact, r.g_boards_exact = r.g_board, r.g_boards
                if _candidates(self, st, p.i, S, pad, ks, 0.0, 1):
                    p.outside_ok = set(range(len(pads))) - set(keep)
                    self.notes.append(f"{p.ref}: fits only straddling the edge; one pad per pin kept inside "
                                      f"({len(p.outside_ok)} pads may hang over)")
                    break
                for r, sv in zip(p.rots, saved):
                    r.board, r.boards, r.g_board, r.g_boards = sv
                    r.g_board_exact, r.g_boards_exact = r.g_board, r.g_boards

    def _fits_somewhere(self, gr):
        a, b, c, d = gr
        w, h = b - a, d - c
        return any(i1 - i0 >= w and j1 - j0 >= h for (i0, i1, j0, j1) in self.cover)

    def _grid_shapes(self):
        g = self.g
        for p in self.parts:
            for r in p.rots:
                r.g_own = to_grid(r.own, g)
                r.g_own_rects = tuple(to_grid(o, g) for o in (r.own_rects or (r.own,)))
                r.g_own_rects_exact = r.g_own_rects
                r.g_opp = tuple(to_grid(o, g) for o in r.opp)
                r.g_board = to_grid(r.board, g)
                r.g_boards = tuple(to_grid(b, g) for b in r.boards)
                r.g_own_exact = r.g_own
                r.g_board_exact = r.g_board
                r.g_boards_exact = r.g_boards
        self.margin = 0.0

    def relax_bodies(self):
        """Footprints without a courtyard keep only their pads (plus the courtyard excess) as
        occupancy: KiCad does not check bodies, and on a full board a body standing above
        others (a display on headers) must be allowed to. Surface-mount parts keep their body:
        it sits on the board. Returns the parts relaxed."""
        out = []
        g = self.g
        fixed_relaxed = False
        for p in self.parts:
            if p.has_courtyard or getattr(p, "relaxed", False):
                continue
            if p.fp.pads and all(pd.kind in ("smd", "connect") for pd in p.fp.pads):
                continue                 # a surface-mount body sits on the board: nothing goes under it
            if not p.movable:
                fixed_relaxed = True     # a locked module's body (an Arduino under its shield)
            p.relaxed = True
            for r in p.rots:
                r.own_rects = tuple(rot_rect(x, r.rot, p.s) for x in p._lib["own_pads_pieces"])
                r.own = rect_union(list(r.own_rects))
                r.g_own_exact = to_grid(r.own, g)
                r.g_own_rects_exact = tuple(to_grid(x, g) for x in r.own_rects)
            out.append(p.ref)
        if out:
            if fixed_relaxed:
                self.obstacles = []
                self._fixed_obstacles(self.board)
            self.set_margin(self.margin)
            self.notes.append(f"bodies relaxed to pads: {', '.join(out[:10])}")
        return out

    def relaxed_body_hazards(self, st, min_area=0.05):
        """Hazards (shared schema) for the parts relax_bodies freed: one per relaxed part, 'block'
        when its body (the box of its fab drawing and pads) overlaps another part's courtyard or
        body on its side at the final poses (a USB receptacle over 0402s cannot be assembled; a
        display on headers can, and haslam cannot tell them apart), else 'info'."""
        relaxed = [p for p in self.parts if getattr(p, "relaxed", False)]
        if not relaxed:
            return []

        def extent(p):
            x, y, rot, side = st.pose(p.i) if p.movable else (p.x0, p.y0, p.rot0, p.side)
            g = p.fp.courtyard or p.fp.body
            if not g:
                return None
            return shapely.union_all([transform.place_geom(q, x, y, rot, side) for q in g])
        ext = {p.i: extent(p) for p in self.parts if not p.decor}
        out = []
        for p in relaxed:
            a = ext.get(p.i)
            hits = []
            for q in self.parts:
                b = ext.get(q.i)
                if q.i == p.i or a is None or b is None:
                    continue
                if q.side != p.side and not q.tht:
                    continue
                ov = a.intersection(b).area
                if ov > min_area:
                    hits.append((q.ref, round(float(ov), 2)))
            if hits:
                out.append(dict(code="body_overlap", severity="block", category="assembly",
                                message=f"{p.ref} ({p.fp.lib_id}) has no courtyard; to fit the board haslam let its body "
                                        f"overlap {', '.join(r for r, _ in hits[:8])}. That is buildable only if "
                                        f"{p.ref} stands off the board above them (a display or module on headers).",
                                objects=[p.ref] + [r for r, _ in hits],
                                evidence=dict(overlap_mm2=dict(hits), body_mm2=round(float(a.area), 2),
                                              source="footprint F.Fab box and pads (no courtyard)"),
                                fix=f"If {p.ref} sits on the board, re-place with relax_bodies off and "
                                    "accept fewer parts placed, or give its footprint a courtyard; otherwise "
                                    "confirm the stand-off height clears the parts below."))
            else:
                out.append(dict(code="body_relaxed", severity="info", category="assembly",
                                message=f"{p.ref} has no courtyard and its body was not treated as an obstacle; "
                                        "no other part ended up under it.",
                                objects=[p.ref], evidence=dict(body_mm2=round(float(a.area), 2) if a is not None else None),
                                fix="None needed; re-place with relax_bodies off to keep the body as an obstacle."))
        return out

    def bump(self, i, mm):
        """Grow part i's occupancy rectangle by `mm` more on every side, for good (a KiCad
        violation the rectangles missed becomes a constraint the model keeps)."""
        if not hasattr(self, "extra_cells"):
            self.extra_cells = {}
        self.extra_cells[i] = self.extra_cells.get(i, 0) + max(1, int(math.ceil(mm / self.g - EPS)))
        self.set_margin(self.margin)

    def utilization(self):
        """Per side: the area the parts on (or drilling through) the side occupy, over the
        board area. A part's occupancy rectangles overlap (its body and its pad pieces), so
        each part counts their union; a locked part counts only what lies on the board (a
        castellated pad is half outside it). Summing the rectangles counted circuitmonkey
        chips-0123 (a 6.3 mm electrolytic, its body and pads) 101 % full, so the placer took
        the bodies of parts without a courtyard off and put a capacitor under the electrolytic."""
        from shapely.affinity import translate
        from shapely.geometry import box
        from shapely.ops import unary_union
        area = max(1e-9, float(self.outline.area))
        u = [0.0, 0.0]
        for p in self.parts:
            r = p.rots[0]
            si = 0 if p.s > 0 else 1
            for side, rects in ((si, r.own_rects or (r.own,)), (1 - si, r.opp)):
                if not rects:
                    continue
                g = unary_union([box(*x) for x in rects])
                if not p.movable:
                    g = translate(g, p.x0, p.y0).intersection(self.outline)
                u[side] += g.area
        return [x / area for x in u]

    def auto_margin(self):
        """Routing room between movable parts, from how full the board is: about 1 mm on an
        empty board, nothing above 70% utilization (part rectangles are mutually exclusive
        inflated by half the margin each)."""
        return margin_for_util(max(self.utilization()))

    def set_margin(self, m):
        """Grow every movable part's occupancy and board rectangles by m/2 on each side (0
        restores the exact rectangles): routing room between parts and towards the board edge.
        A part in self.margin_cap ({part index: mm}) gets at most its cap.
        Parts with many pins get more (escape space: m * min(0.8, 0.1 sqrt(pins)) extra, so a
        32-pin QFN on an empty board keeps about 0.6 mm more around it than a resistor).
        Legality does not need any of it; routability does."""
        g = self.g
        self.margin = float(m)
        extra = getattr(self, "extra_cells", {})
        # room for a track between a pad and the edge (beyond the copper-to-edge clearance), as
        # far as the board's slack allows: Freerouting narrows tracks it squeezes in there
        r = self.board.rules
        track = (r.track_min if r and r.track_min else 0.2)
        cap = getattr(self, "margin_cap", None) or {}
        bands = getattr(self, "escape", {}) if getattr(self, "escape_on", False) else {}
        fan = getattr(self, "fanout", {}) if getattr(self, "escape_on", False) else {}
        for p in self.parts:
            if not p.movable:
                continue
            mp = min(m, cap.get(p.i, m))      # a region's own room (haslam.place.margin_gate.caps)
            er = min(1.0, mp / 0.5) * (track + self.clr_min) if mp > 0 else 0.0
            esc = mp * min(0.8, 0.1 * math.sqrt(len(p.fp.pads))) if mp > 0 else 0.0
            k = (int(round((mp + esc) / 2 / g)) if mp > 0 else 0) + extra.get(p.i, 0)
            kb = int(round((mp / 2 + er) / g)) if mp > 0 else 0
            for r in p.rots:
                kl, kt, kr, kd = self._band_cells(p, r) if p.i in bands else (0, 0, 0, 0)
                a, b, c, d = r.g_own_exact
                r.g_own = (a - k - kl, b + k + kr, c - k - kt, d + k + kd)
                r.g_own_rects = tuple((a - k - kl, b + k + kr, c - k - kt, d + k + kd)
                                      for (a, b, c, d) in r.g_own_rects_exact)
                if not hasattr(r, "g_opp_base"):
                    r.g_opp_base = r.g_opp
                r.g_opp = r.g_opp_base + (tuple(to_grid(rot_rect(x, r.rot, p.s), g) for x in fan[p.i])
                                          if p.i in fan else ())
                if getattr(self, "inner_copper", None) and p.movable:
                    # a via reaches every inner layer: its site keeps off the inner copper (net-less table)
                    r.g_thru = r.g_thru_base + (tuple(to_grid(rot_rect(x, r.rot, p.s), g) + (0,)
                                                                      for x in fan[p.i]) if p.i in fan else ())
                a, b, c, d = r.g_board_exact          # room to route between parts and the edge
                r.g_board = (a - kb, b + kb, c - kb, d + kb)
                r.g_boards = tuple((a - kb, b + kb, c - kb, d + kb) for (a, b, c, d) in r.g_boards_exact)
        return int(round(m / 2 / g)) if m > 0 else 0

    def set_escape(self, bands, on=True, fanout=None):
        """Escape bands (haslam.place.escape_band): {part index: (left, top, right, bottom) mm, library
        frame}. Movable packages carry them in their occupancy (set_margin); a locked one's become
        fixed obstacles on its side. fanout: {part index: [library-frame via-site rectangles]}, kept
        free on the package's other side the same way. on=False drops both (legality before wishes)."""
        self.escape = dict(bands)
        if fanout is not None:
            self.fanout = {i: _cluster_rects(list(rs), max_n=64) for i, rs in fanout.items()}
        self.escape_on = bool(on) and bool(bands or getattr(self, "fanout", None))
        self.obstacles = [o for o in self.obstacles if not o.why.startswith("escape band")]
        if self.escape_on:
            self._band_obstacles()
        self.set_margin(self.margin)

    def _band_mm(self, p, r):
        """Board-frame (left, top, right, bottom) growth of part p's band at rotation r."""
        gl, gt, gr, gb = self.escape[p.i]
        x0, y0, x1, y1 = rot_rect((-gl, -gt, gr, gb), r.rot, p.s)
        return max(0.0, -x0), max(0.0, -y0), max(0.0, x1), max(0.0, y1)

    def _band_cells(self, p, r):
        g = self.g
        return tuple(int(math.ceil(v / g - EPS)) if v > 0 else 0 for v in self._band_mm(p, r))

    def _band_obstacles(self):
        for i, rs in (getattr(self, "fanout", None) or {}).items():
            p = self.parts[i]
            if p.movable or (p.uuid in self.held and not p.fp.on_board):
                continue
            r = p.rots[0]
            for x in rs:
                self._add_obstacle(1 if p.s > 0 else 0, shift(rot_rect(x, r.rot, p.s), p.x0, p.y0),
                                   f"escape band {p.ref} (dog-bone vias)")
        for i, _ in self.escape.items():
            p = self.parts[i]
            if p.movable or (p.uuid in self.held and not p.fp.on_board):
                continue
            r = p.rots[0]
            l, t, rr, b = self._band_mm(p, r)
            x0, y0, x1, y1 = shift(r.own, p.x0, p.y0)
            si = 0 if p.s > 0 else 1
            for band in ((x0 - l, y0, x0, y1), (x1, y0, x1 + rr, y1), (x0, y0 - t, x1, y0), (x0, y1, x1, y1 + b)):
                if band[2] - band[0] > 1e-6 and band[3] - band[1] > 1e-6:
                    self._add_obstacle(si, band, f"escape band {p.ref}")

    def _fixed_obstacles(self, board):
        g = self.g
        for p in self.parts:
            if p.movable or (p.uuid in self.held and not p.fp.on_board):
                continue
            r = p.rots[0]
            si = 0 if p.s > 0 else 1
            for piece in (r.own_rects or (r.own,)):
                self._add_obstacle(si, shift(piece, p.x0, p.y0), f"locked {p.ref}")
            for o in r.opp:
                self._add_obstacle(1 - si, shift(o, p.x0, p.y0), f"locked {p.ref} (through)")
        self.fixed_copper = fixed_copper(board)
        for side, gm, net in self.fixed_copper + fixed_text(board):
            for r in geom_cover_rects(gm.buffer(self.clr_max / 2), g):
                self._add_obstacle(side, r, f"fixed copper {net or '(no net)'}")
        # board-level mask apertures bridge only over two nets (exact check), not a grid obstacle
        self.fixed_mask = fixed_mask(board) if self.is_error("solder_mask_bridge") else []
        owners = {p.uuid for p in self.parts}
        for ko in board.keepouts if self.is_error("items_not_allowed") else ():
            if not (ko.footprints or ko.pads) or (ko.footprint and ko.footprint in owners):
                continue      # a footprint's own rule area moves with it (its occupancy pieces)
            sides = keepout_sides(ko)
            for r in poly_cover_rects(ko.outline, g * 2):
                for si in sides:
                    self._add_obstacle(si, r, f"keepout {ko.name or ko.uuid[:8]}")
        if getattr(self, "escape_on", False):
            self._band_obstacles()
        _ = g

    def _inner_copper(self, board):
        """Board-level copper on inner layers (inner_copper) as a region the drilled pads of movable
        parts stay out of: one table per copper net a drilled pad carries (that net's own copper may
        touch it; a net-less graphic touches no pad), each the outline minus the other copper grown
        by half the largest clearance, a cell forbidden when its square reaches the copper (like a
        grid obstacle). Rot.g_thru holds each rotation's drilled-pad pieces with their table; every
        stage reads them like the outline (region_cells, the annealers' legality term, the
        legalizers, the CP-SAT boxes, the exact check). A board without such copper gets no tables
        and no pieces: nothing else changes."""
        self.inner_copper = inner_copper(board)
        self.thru_tabs, self.thru_ok, self.thru_cover, self.thru_key = [], [], [], {}
        self.__dict__.pop("_region_both", None)
        if not self.inner_copper:
            return
        g = self.g
        nets = {n for _, n in self.inner_copper if n}

        def table(key):
            if key not in self.thru_key:
                ok = self.inside.copy()
                gs = [gm for gm, n in self.inner_copper if not (key and n == key)]
                u = shapely.union_all(gs).buffer(self.clr_max / 2) if gs else None
                for (x0, y0, x1, y1) in (geom_cover_rects(u, g) if u is not None and not u.is_empty else ()):
                    i0 = max(0, math.floor((x0 - self.ox) / g + EPS))
                    i1 = min(self.ncx, math.ceil((x1 - self.ox) / g - EPS))
                    j0 = max(0, math.floor((y0 - self.oy) / g + EPS))
                    j1 = min(self.ncy, math.ceil((y1 - self.oy) / g - EPS))
                    if i0 < i1 and j0 < j1:
                        ok[i0:i1, j0:j1] = False
                self.thru_key[key] = len(self.thru_tabs)
                self.thru_tabs.append(sat(~ok))
                self.thru_ok.append(ok)
                self.thru_cover.append(cover_rects(ok, max_rects=16))
            return self.thru_key[key]

        table("")                       # net-less: every inner graphic (fan-out via sites, pads without a net)
        for p in self.parts:
            pieces = p._lib.get("thru") or []
            if not p.movable or not pieces:
                continue
            by_t = {}
            for rect, net in pieces:
                by_t.setdefault(table(net if net in nets else ""), []).append(rect)
            lib = [(r, t) for t, rs in sorted(by_t.items()) for r in _cluster_rects(rs, max_n=4)]
            for r in p.rots:
                r.thru = tuple((rot_rect(x, r.rot, p.s), t) for x, t in lib)
                r.g_thru = r.g_thru_base = tuple(to_grid(x, g) + (t,) for x, t in r.thru)
            # interchangeable only with parts whose drilled pads read the same tables (swaps)
            p.shape_key = p._key_base = tuple(p.shape_key[:5]) + (("thru", tuple(t for _, t in lib)),)

    def _pad_reach(self):
        """Pads stay where a track can end on them (haslam.place.reach): a netted pad inside a rule area
        that forbids tracks, or on a part of the board a Margin line or such areas cut off, leaves its
        net open whatever the router does. Each conductor of a movable part gets a square that must lie
        in the region its net can use, one table per region: more tables and pieces of the _inner_copper
        kind, so every stage that moves parts reads them, and the annealer prices the cells outside. A part
        with no legal pose under the rule on the empty board keeps none (`reach_waived`, noted). A board
        without a track-forbidding area or a Margin shape gets nothing."""
        from .legalize import _part_origins
        from .reach import Reach
        self.reach = R = Reach(self)
        self.reach_waived = set()
        if not R.on:
            return
        g = self.g
        cx = self.ox + (np.arange(self.ncx) + 0.5) * g
        cy = self.oy + (np.arange(self.ncy) + 0.5) * g
        XX, YY = np.meshgrid(cx, cy, indexing="ij")
        tabs, same = {}, {}

        def table(key, net):
            if key not in tabs:
                shrunk = R.table_geom(key, net).buffer(-g * 0.70711)      # a cell counts when its whole square is in
                ok = np.zeros((self.ncx, self.ncy), bool) if shrunk.is_empty else shapely.contains_xy(shrunk, XX, YY)
                if not (self.inside & ~ok).any():
                    tabs[key] = None                     # no place on the board is out of reach
                elif ok.tobytes() in same:
                    tabs[key] = same[ok.tobytes()]
                else:
                    tabs[key] = same[ok.tobytes()] = len(self.thru_tabs)
                    self.thru_tabs.append(sat(~ok))
                    self.thru_ok.append(ok)
                    self.thru_cover.append(cover_rects(ok, max_rects=16))
            return tabs[key]

        def fits(p):
            return any(_part_origins(self, p.i, k, 0, self.ncx - 1, 0, self.ncy - 1).any() for k in range(len(p.rots)))

        for p in self.parts:
            if not p.movable:
                continue
            by_t = {}
            for rect, key, net in R.pieces(p, g, skip=getattr(p, "outside_ok", None) or ()):
                t = table(key, net)
                if t is not None:
                    by_t.setdefault(t, []).append(rect)
            if not by_t:
                continue
            base = [r.g_thru_base for r in p.rots]
            could = fits(p)
            for n in (4, None):                       # a box per pad group, else one per pad
                lib = [(r, t) for t, rs in sorted(by_t.items()) for r in (_cluster_rects(rs, max_n=n) if n else rs)]
                for r, b in zip(p.rots, base):
                    r.g_thru = r.g_thru_base = b + tuple(to_grid(rot_rect(x, r.rot, p.s), g) + (t,) for x, t in lib)
                if not could or fits(p):
                    break
            else:
                for r, b in zip(p.rots, base):
                    r.g_thru = r.g_thru_base = b
                self.reach_waived.add(p.i)
                self.notes.append(f"{p.ref}: no place on the board lets a track reach all its pads (rule areas that "
                                  "forbid tracks, or a Margin line); placed without that rule")
                continue
            # interchangeable only with parts whose pads read the same tables (swaps)
            p.shape_key = p._key_base = tuple(p.shape_key) + (("reach", tuple(t for _, t in lib)),)
        self.__dict__.pop("_region_both", None)

    def thru_sat_in_outline(self, i):
        """SAT of the cells outside the outline or forbidden by any of part i's drilled-pad tables
        (kernels that test every board rect against one table: conservative, its board rects then
        also stay off the inner copper)."""
        ts = tuple(sorted({rect[4] for r in self.parts[i].rots for rect in r.g_thru}))
        cache = self.__dict__.setdefault("_region_both", {})
        if ts not in cache:
            ok = self.inside.copy()
            for t in ts:
                ok &= self.thru_ok[t]
            cache[ts] = sat(~ok)
        return cache[ts]

    def _add_obstacle(self, side, rect, why):
        g = self.g
        gi = (math.floor((rect[0] - self.ox) / g + EPS), math.ceil((rect[2] - self.ox) / g - EPS),
              math.floor((rect[1] - self.oy) / g + EPS), math.ceil((rect[3] - self.oy) / g - EPS))
        self.obstacles.append(Obstacle(side=side, rect=rect, g=gi, why=why))

    # ------------------------------------------------------------------ helpers
    def xy(self, X, Y):
        """Grid origin -> board mm."""
        return self.ox + X * self.g, self.oy + Y * self.g

    def grid_of(self, x, y):
        return int(round((x - self.ox) / self.g)), int(round((y - self.oy) / self.g))

    def outside_cells(self, X, Y, gr):
        """Cells of grid rect gr (relative to origin X, Y) not inside the outline."""
        a, b, c, d = gr
        return sat_query(self.sat_out, X + a, X + b, Y + c, Y + d, self.ncx, self.ncy)

    def outside_cells_all(self, X, Y, grs):
        return sum(self.outside_cells(X, Y, gr) for gr in grs)

    # ------------------------------------------------------------------ keep-ins (hard regions)
    def set_keep_in(self, regions, tol=KEEP_IN_TOL):
        """Hard keep-ins: {part index: (shapely geometry, name)} (an intent's required regions,
        haslam.place.relations.Bundle.keep_in). A movable part's courtyard box (the drawn courtyard,
        else its body, at each rotation; Rot.g_kin) must lie in its geometry grown by `tol` mm, which
        only absorbs courtyard rounding. Every stage that moves parts reads it as the outline: the grid
        verdict (state.grid_violations reason 'region'), both annealers' legality term, the greedy
        legalizer, the CP-SAT floorplan and windows (cpsat.allowed_boxes), the exact repair's
        candidates and the repack. Parts with a keep-in swap only with parts of the same one
        (shape_key). Returns the parts it applies to; {} clears every keep-in."""
        self.kin, self.kin_tabs, self.kin_cover, self.kin_names, self.kin_ok = {}, [], [], [], []
        self.kin_geom = []
        self.__dict__.pop("_kin_both", None)
        g = self.g
        cx = self.ox + (np.arange(self.ncx) + 0.5) * g
        cy = self.oy + (np.arange(self.ncy) + 0.5) * g
        XX, YY = np.meshgrid(cx, cy, indexing="ij")
        by_geom = {}
        for i, (geom, name) in sorted(regions.items()):
            p = self.parts[i]
            if not p.movable or geom is None or geom.is_empty:
                continue
            key = geom.wkb
            if key not in by_geom:
                # a cell is allowed when its whole square is inside (the outline's rule, _domain)
                shrunk = geom.buffer(tol - g * 0.70711, join_style="mitre")
                ok = np.zeros((self.ncx, self.ncy), bool) if shrunk.is_empty else shapely.contains_xy(shrunk, XX, YY)
                by_geom[key] = len(self.kin_tabs)
                self.kin_tabs.append(sat(~ok))
                self.kin_ok.append(ok)
                self.kin_geom.append(geom.buffer(tol, join_style="mitre"))
                self.kin_cover.append(cover_rects(ok, max_rects=16))
                self.kin_names.append(name)
            t = by_geom[key]
            self.kin[i] = t
            fp = p.fp
            lib = polys_lib_rect(fp.courtyard or fp.body) or p._lib["crt"]
            for r in p.rots:
                r.kin_mm = rot_rect(lib, r.rot, p.s)
                r.g_kin = to_grid(r.kin_mm, g)
            # interchangeable only with parts of the same keep-in (swaps: crossings, the annealers)
            p.shape_key = getattr(p, "_key_base", tuple(p.shape_key[:5])) + (("kin", t),)
        for p in self.parts:
            if p.i not in self.kin and len(p.shape_key) > 5:
                p.shape_key = getattr(p, "_key_base", tuple(p.shape_key[:5]))
        return sorted(self.kin)

    def kin_of(self, i):
        """(SAT of the cells part i's keep-in forbids, cover rects) or None."""
        t = getattr(self, "kin", {}).get(i)
        return None if t is None else (self.kin_tabs[t], self.kin_cover[t])

    def kin_sat_in_outline(self, i):
        """SAT of the cells outside the outline or outside part i's keep-in (for kernels that test every
        rect against one table: conservative, the board rects then stay in the keep-in too)."""
        t = self.kin[i]
        cache = self.__dict__.setdefault("_kin_both", {})
        if t not in cache:
            cache[t] = sat(~(self.inside & self.kin_ok[t]))
        return cache[t]

    def region_cells(self, i, X, Y, k):
        """Grid cells of part i at origin (X, Y), rotation k, outside its regions: its courtyard box outside
        its keep-in, its drilled pads and via sites on other nets' inner copper (0 without either)."""
        r = self.parts[i].rots[k]
        n = 0
        for (a, b, c, d, t) in r.g_thru:
            n += sat_query(self.thru_tabs[t], X + a, X + b, Y + c, Y + d, self.ncx, self.ncy)
        t = getattr(self, "kin", {}).get(i)
        if t is None:
            return n
        a, b, c, d = r.g_kin
        return n + sat_query(self.kin_tabs[t], X + a, X + b, Y + c, Y + d, self.ncx, self.ncy)

    def has_region(self, i):
        """Part i has a region besides the outline: a hard keep-in or drilled pads near inner copper."""
        return getattr(self, "kin", {}).get(i) is not None or any(r.g_thru for r in self.parts[i].rots)

    def part_outside(self, i, X, Y, k):
        """Cells of part i (origin X, Y, rotation k) outside the outline plus outside its keep-in."""
        r = self.parts[i].rots[k]
        return self.outside_cells_all(X, Y, r.g_boards or (r.g_board,)) + self.region_cells(i, X, Y, k)

    def summary(self):
        mov = [p for p in self.parts if p.movable]
        return dict(parts=len(self.parts), movable=len(mov), fixed=len(self.parts) - len(mov),
                    nets=len(self.nets), grid_mm=self.g, margin_mm=self.margin,
                    utilization=[round(u, 3) for u in self.utilization()], cells=[self.ncx, self.ncy], cover_rects=len(self.cover),
                    rectangular=self.rect_board, obstacles=len(self.obstacles),
                    clearance=self.clearance, edge_clearance=self.edge_clearance,
                    not_fitting=[p.ref for p in mov if not p.fits], notes=self.notes)


def shift(r, x, y):
    return (r[0] + x, r[1] + y, r[2] + x, r[3] + y)


# ----------------------------------------------------------------------------- raster
def sat(mask):
    """Summed-area table with a zero first row and column: S[i, j] = sum(mask[:i, :j])."""
    S = np.zeros((mask.shape[0] + 1, mask.shape[1] + 1), dtype=np.int64)
    S[1:, 1:] = np.cumsum(np.cumsum(mask.astype(np.int64), axis=0), axis=1)
    return S


def sat_query(S, i0, i1, j0, j1, ni, nj):
    """Count of mask cells in [i0, i1) x [j0, j1); cells beyond the grid count as set."""
    area = max(0, i1 - i0) * max(0, j1 - j0)
    if area == 0:
        return 0
    a0, a1 = min(max(i0, 0), ni), min(max(i1, 0), ni)
    b0, b1 = min(max(j0, 0), nj), min(max(j1, 0), nj)
    inside_grid = max(0, a1 - a0) * max(0, b1 - b0)
    cnt = int(S[a1, b1] - S[a0, b1] - S[a1, b0] + S[a0, b0]) if inside_grid else 0
    return cnt + (area - inside_grid)


def _best_rect(mask, weight_sat=None):
    """The all-True rectangle of a bool matrix with the highest score, among the maximal
    rectangles the histogram method enumerates. Score = area, or the count of cells of a
    weight mask (given by its summed-area table) inside the rectangle.
    Returns (score, i0, i1, j0, j1) with i1, j1 exclusive."""
    ni, nj = mask.shape
    h = np.zeros(nj, dtype=np.int64)
    best = (0, 0, 0, 0, 0)
    for i in range(ni):
        h = np.where(mask[i], h + 1, 0)
        stack = []
        hl = h.tolist()
        for j in range(nj + 1):
            cur = hl[j] if j < nj else 0
            start = j
            while stack and stack[-1][1] >= cur:
                sj, sh = stack.pop()
                if sh > 0:
                    i0, i1 = i - sh + 1, i + 1
                    if weight_sat is None:
                        score = sh * (j - sj)
                    else:
                        S = weight_sat
                        score = int(S[i1, j] - S[i0, j] - S[i1, sj] + S[i0, sj])
                    if score > best[0]:
                        best = (score, i0, i1, sj, j)
                start = sj
            if not stack or stack[-1][1] < cur:
                stack.append((start, cur))
    return best


def cover_rects(inside, max_rects=8, coarse=120, min_gain=0.004):
    """A few overlapping rectangles inside the mask that together cover most of it: greedy
    on a coarse copy (each next rectangle holds the most still-uncovered cells), then every
    rectangle grown back to full resolution."""
    ni, nj = inside.shape
    if not inside.any():
        return []
    if inside.all():
        return [(0, ni, 0, nj)]
    f = max(1, int(math.ceil(max(ni, nj) / coarse)))
    ci, cj = (ni + f - 1) // f, (nj + f - 1) // f
    pad = np.zeros((ci * f, cj * f), dtype=bool)
    pad[:ni, :nj] = inside
    coarse_m = pad.reshape(ci, f, cj, f).all(axis=(1, 3))
    S = sat(~inside)
    total = int(inside.sum())
    covered = np.zeros_like(inside)
    rects = []
    uncov = coarse_m.copy()
    for _ in range(max_rects):
        if not uncov.any():
            break
        score, i0, i1, j0, j1 = _best_rect(coarse_m, sat(uncov) if rects else None)
        if score <= 0:
            break
        r = _grow_rect([i0 * f, min(i1 * f, ni), j0 * f, min(j1 * f, nj)], S, ni, nj)
        gain = int((~covered[r[0]:r[1], r[2]:r[3]]).sum())
        if rects and gain < min_gain * total:
            break
        rects.append(tuple(r))
        covered[r[0]:r[1], r[2]:r[3]] = True
        uncov[i0:i1, j0:j1] = False
    return rects


def _grow_rect(r, S_out, ni, nj):
    """Grow a grid rectangle edge by edge while it stays free of outside cells."""
    i0, i1, j0, j1 = r
    changed = True
    while changed:
        changed = False
        if i0 > 0 and sat_query(S_out, i0 - 1, i0, j0, j1, ni, nj) == 0:
            i0 -= 1
            changed = True
        if i1 < ni and sat_query(S_out, i1, i1 + 1, j0, j1, ni, nj) == 0:
            i1 += 1
            changed = True
        if j0 > 0 and sat_query(S_out, i0, i1, j0 - 1, j0, ni, nj) == 0:
            j0 -= 1
            changed = True
        if j1 < nj and sat_query(S_out, i0, i1, j1, j1 + 1, ni, nj) == 0:
            j1 += 1
            changed = True
    return (i0, i1, j0, j1)


def _ring_coords(g):
    """Every boundary vertex of a polygon or multipolygon, (n, 2), and its edges as (a, b) index pairs."""
    pts, ea = [], []
    k = 0
    for pg in getattr(g, "geoms", [g]):
        if pg.is_empty or pg.geom_type != "Polygon":
            continue
        for ring in [pg.exterior, *pg.interiors]:
            c = np.asarray(ring.coords, dtype=float)[:-1]
            n = len(c)
            if n < 2:
                continue
            pts.append(c)
            ea.append(np.stack([k + np.arange(n), k + (np.arange(n) + 1) % n], axis=1))
            k += n
    if not pts:
        return np.zeros((0, 2)), np.zeros((0, 2), dtype=int)
    return np.concatenate(pts), np.concatenate(ea)


def _best_cut(g, r):
    """(area saved, axis, coordinate) of the axis-parallel cut of polygon g (inside rectangle r) whose two sides'
    bounding boxes cover least: every vertex coordinate is a candidate, and each side's box is read from the
    vertices strictly on that side and the points where edges from that side reach the cut (a polygon's box is
    its boundary's; a vertex on the cut with no edge from a side bounds only a zero-area sliver of it)."""
    P, E = _ring_coords(g)
    if len(P) < 3:
        return 0.0, 0, 0.0
    area = _rect_area(r)
    best = (0.0, 0, 0.0)
    A, B = P[E[:, 0]], P[E[:, 1]]
    inf = np.inf
    for ax in (0, 1):
        o = 1 - ax
        cs = np.unique(P[:, ax])
        cs = cs[(cs > r[ax] + 1e-9) & (cs < r[ax + 2] - 1e-9)]
        if not len(cs):
            continue
        c = cs[:, None]
        v, w = P[:, ax][None, :], P[:, o][None, :]
        a, b = A[:, ax][None, :], B[:, ax][None, :]
        t = (c - a) / np.where(b == a, 1.0, b - a)
        y = A[:, o][None, :] + t * (B[:, o] - A[:, o])[None, :]
        ext = []
        for sgn in (-1.0, 1.0):
            m = sgn * (v - c) > 0
            reach = ((sgn * (a - c) > 0) & (sgn * (b - c) <= 0)) | ((sgn * (b - c) > 0) & (sgn * (a - c) <= 0))
            hit = reach.any(axis=1)
            vmin = np.minimum(np.where(m, v, inf).min(axis=1), np.where(hit, cs, inf))
            vmax = np.maximum(np.where(m, v, -inf).max(axis=1), np.where(hit, cs, -inf))
            omin = np.minimum(np.where(m, w, inf).min(axis=1), np.where(reach, y, inf).min(axis=1))
            omax = np.maximum(np.where(m, w, -inf).max(axis=1), np.where(reach, y, -inf).max(axis=1))
            ok = np.isfinite(vmin) & np.isfinite(omin)
            ext.append(np.where(ok, np.maximum(vmax - vmin, 0.0) * np.maximum(omax - omin, 0.0), 0.0))
        saved = area - ext[0] - ext[1]
        k = int(np.argmax(saved))
        if saved[k] > best[0]:
            best = (float(saved[k]), ax, float(cs[k]))
    return best


def _clip(g, q):
    """[(box, part)]: the polygon parts of g inside rectangle q, with their bounding boxes (a clip's
    zero-area slivers along the cut are dropped). An intersection, not shapely.clip_by_rect: that lost the
    body of a courtyard whose arcs left two vertices 2 um apart (sidstuff robot's D1)."""
    h = g.intersection(box(*q))
    parts = [x for x in getattr(h, "geoms", [h]) if x.geom_type == "Polygon" and x.area > 0]
    return [(tuple(float(v) for v in x.bounds), x) for x in parts]


def _rect_area(r):
    return (r[2] - r[0]) * (r[3] - r[1])


def _strip_split(g, r, ax, k=None, at=None):
    """Polygon g (inside rectangle r) cut across axis ax into k equal strips, or at the coordinates `at`:
    [(box, part)], one per separate part of the polygon in each strip."""
    out = []
    xs = np.linspace(r[ax], r[ax + 2], k + 1) if at is None else [r[ax], *at, r[ax + 2]]
    for a, b in zip(xs[:-1], xs[1:]):
        q = list(r)
        q[ax], q[ax + 2] = float(a), float(b)
        out += _clip(g, q)
    return out


def _best_split(g, r, min_gain):
    """The split of piece g (box r) that frees the most area per added rectangle, freeing at least min_gain per
    added rectangle: (area freed, children [(box, part)]) or (0, None). Two kinds: one cut at a vertex coordinate (an L, a frame,
    a module with a tab) and k equal strips (a round or many-sided courtyard, which no single cut shrinks); one
    strip more is tried while it frees at least min_gain more."""
    best, kids = 0.0, None
    area = _rect_area(r)

    def take(ch):
        nonlocal best, kids
        freed = area - sum(_rect_area(q) for q, _ in ch)
        if len(ch) > 1 and freed >= min_gain * (len(ch) - 1) and (kids is None or freed / (len(ch) - 1) > best / (len(kids) - 1)):
            best, kids = freed, ch
        return freed

    gain, ax, c = _best_cut(g, r)
    if gain >= min_gain:
        ch = []
        for lo, hi in ((r[ax], c), (c, r[ax + 2])):
            q = list(r)
            q[ax], q[ax + 2] = lo, hi
            side = _clip(g, q)
            if side:
                part = shapely.union_all([x for _, x in side])
                ch.append((tuple(float(v) for v in part.bounds), part))
        if len(ch) == 2:
            take(ch)
    P, _ = _ring_coords(g)
    for ax in (0, 1):
        # strips between every vertex coordinate (a frame: its two sides and the top and bottom between them)
        at = [float(x) for x in np.unique(P[:, ax]) if r[ax] + 1e-9 < x < r[ax + 2] - 1e-9]
        if len(at) > 1:
            take(_strip_split(g, r, ax, at=at))
        prev, k = 0.0, 2
        while True:
            freed = take(_strip_split(g, r, ax, k))
            if freed - prev < min_gain:
                break
            prev, k = freed, k + 1
    return (best, kids) if kids is not None and best > 0 else (0.0, None)


def poly_min_cover_rects(poly, min_gain):
    """Rectangles whose union covers a polygon with little else: best-first, the piece whose split frees the most
    area per added rectangle is split (one cut at a vertex coordinate, or equal strips), while each rectangle a
    split adds frees at least min_gain of area (space smaller than any part holds none), so the cover has at most
    one rectangle more than its pieces per min_gain of its box outside the polygon.
    A meander antenna's copper folded into a module's courtyard (lionv3's E80 module, 861 mm2) took 2248 mm2
    under four vertical strips, the space beside and below the module with it; a rectangle gives itself, an L
    two rectangles, a frame four."""
    if poly is None or poly.is_empty:
        return []
    pieces = [(tuple(float(v) for v in g.bounds), g) for g in getattr(poly, "geoms", [poly]) if g.area > 0]
    if not pieces:
        return []
    floor = max(min_gain, 1e-9)
    cache = {}
    while True:
        best = None
        for idx, (r, g) in enumerate(pieces):
            if r not in cache:
                cache[r] = _best_split(g, r, floor)
            freed, ch = cache[r]
            if ch is None:
                continue
            score = freed / (len(ch) - 1)
            if best is None or score > best[0]:
                best = (score, idx, ch)
        if best is None:
            break
        _, idx, ch = best
        pieces[idx:idx + 1] = ch
    out = [r for r, _ in pieces]
    # four equal strips (the cover before this one) where they cover less: slivers below min_gain at a round
    # courtyard's corners still let a neighbour's corner in
    x0, y0, x1, y1 = poly.bounds
    st = poly_cover_rects(poly, max(1e-3, (x1 - x0) / 4.0))
    if st and _union_area(st) < _union_area(out) - 1e-9:
        return st
    return out


def _union_area(rects):
    return shapely.union_all([box(*r) for r in rects]).area


def poly_cover_rects(poly, step):
    """Rectangles whose union covers a polygon (vertical strips of width ~step, each the
    extent of every separate part of the polygon within the strip, so a frame-shaped courtyard
    does not cover the inside of the frame); a rectangle polygon gives itself."""
    if poly is None or poly.is_empty:
        return []
    x0, y0, x1, y1 = poly.bounds
    if abs(poly.area - (x1 - x0) * (y1 - y0)) < 1e-6 * max(poly.area, 1e-9):
        return [(x0, y0, x1, y1)]
    n = max(1, min(64, int(math.ceil((x1 - x0) / max(step, 1e-3)))))
    xs = np.linspace(x0, x1, n + 1)
    out = []
    for a, b in zip(xs[:-1], xs[1:]):
        piece = poly.intersection(box(a, y0 - 1, b, y1 + 1))
        if piece.is_empty or piece.area <= 0:
            continue
        for g in getattr(piece, "geoms", [piece]):
            if g.area > 0:
                px0, py0, px1, py1 = g.bounds
                out.append((max(a, px0), py0, min(b, px1), py1))
    return out
