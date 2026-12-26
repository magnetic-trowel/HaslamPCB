# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Footprints that are only silkscreen (a logo, a label, a certification mark): which they are, and where they go.

Such a drawing joins no net and can break no copper, courtyard or hole rule, so it takes no room from parts or tracks:
the placer leaves it out (haslam.place.problem) and `settle` places it last, on the finished board, where it can be read.

- A drawing (`is_drawing`) is known by what the footprint holds: silkscreen, and no pad, courtyard, board edge, copper or
  mask graphic, rule area or zone. Library and reference names are not looked at. A footprint that draws
  on another layer too (a body on a fab or user layer: a lid, the outline of a module that plugs into sockets) is a
  part, as before.
- Clear means, at the board's silk clearance: off every solder mask opening of its side (pads, untented vias, mask
  graphics and zones: the fab clips legend there), off all other silkscreen (either could not be read), inside the board
  edge and off Margin lines.
- A drawing the input has on the board stays there while what the run placed leaves it clear. What the designer drew
  over it (a caption in its frame, a part or board text that has not moved) is no conflict: it was so in the input.
  Else it goes to the nearest clear spot. Drawings that lay in one another in the input move as one.
- A drawing the input has beside the board with the unplaced parts has no place yet. When its text names one part (its
  reference, or a pin or net of a connector), it goes to the clear spot nearest to what it names; else to the spot that
  leaves the most space around it.
- Of the clear spots, one no part's body hides and no other thing stands within the drawing's hull comes first. It keeps
  its side of the board and its angle (upright as its side is read, when it had no place yet); it is turned by 90
  degrees only when it is clear at no spot unturned. Size and text never change.
- Without a clear spot it goes where the least of its ink is lost, and is reported (`drawing_no_room`); so is one a part partly
  covers (`drawing_under_part`). One larger than the board stays where the input has it (`drawing_off_board`). None is
  deleted, hidden or shrunk.
- A locked drawing never moves, and one beside a board whose parts are all placed is a note the designer left there.

The search is exhaustive: the ink against everything it must miss, for every position on a 0.1 mm grid, as correlations
of two rasters; the pose taken is then checked on the shapes themselves."""
from __future__ import annotations

import math
import os
import shutil
from pathlib import Path

import numpy as np
import shapely
from shapely.ops import unary_union

from haslam.budget import now as clock_now

from . import transform as T

STEP = 0.1          # mm: grid of the search
TOUCH = 1e-5        # mm2 of ink over something that is a conflict where the board asks for no clearance (exact.SILK_AREA)
SILK = {"F.SilkS": 0, "F.Silkscreen": 0, "B.SilkS": 1, "B.Silkscreen": 1}


# ----------------------------------------------------------------------------- what is a drawing
def _areas(board):
    """uuids of the footprints that own a rule area or a zone."""
    return {k.footprint for k in board.keepouts or [] if k.footprint} | \
        {z.footprint for z in board.zones or [] if getattr(z, "footprint", "")}


def is_drawing(fp, area_owners=()):
    """fp holds silkscreen and nothing a part or a rule could meet."""
    return bool(any((fp.silk or {}).values()) or any((fp.silk_text or {}).values())) and not (
        fp.pads or fp.courtyard or fp.courtyard_back or fp.edge_cuts or set(fp.draws or ()) - set(SILK)
        or any((fp.graphics or {}).values()) or any((fp.cu_text or {}).values())
        or fp.uuid in area_owners)


def drawings(board):
    """The footprints of `board` that are drawings, in file order."""
    own = _areas(board)
    return [f for f in board.footprints if is_drawing(f, own)]


def silk_clearance(rules):
    """The silk clearance (mm) the board asks for: Board Setup's, or a .kicad_dru rule's where one asks for more (its
    condition is not read: clear by the largest is legal under each)."""
    v = float(getattr(rules, "silk_clearance", 0.0) or 0.0)
    for r in getattr(rules, "custom", None) or []:
        if str(r.get("severity") or "error").lower() != "ignore":
            v = max([v] + [float(c["min"]) for c in r.get("constraints") or []
                           if c.get("type") == "silk_clearance" and isinstance(c.get("min"), (int, float))])
    return v


# ----------------------------------------------------------------------------- the finished board, as silkscreen sees it
def _polys(rings):
    ps = [shapely.Polygon(r[0], [h for h in r[1:] if len(h) >= 3]) for r in rings or [] if r and len(r[0]) >= 3]
    return [q for q in (p if p.is_valid else p.buffer(0) for p in ps) if not q.is_empty]


def _texts(board, path):
    """The board's visible silkscreen texts as KiCad draws them (pcbnew_io.text_shapes); without a pcbnew, their
    estimated boxes, which are larger (`fp.silk_text`; no `text`, so none names a part)."""
    from . import pcbnew_io
    try:
        return pcbnew_io.text_shapes(path)["texts"]
    except pcbnew_io.PcbnewError:
        out = []

    def rec(owner, ly, g):
        out.append(dict(owner=owner, layer=ly, text="", polys=[[list(p.exterior.coords)] for p in getattr(g, "geoms", [g])]))
    for fp in board.footprints:
        for ly, polys in (fp.silk_text or {}).items():
            for g in polys:
                rec(fp.uuid, ly if T.side_sign(fp.side) > 0 else T.flip_layer(ly), T.place_geom(g, fp.x, fp.y, fp.rot, fp.side))
    for ly in ("F.SilkS", "B.SilkS"):
        for g in (board.graphics or {}).get(ly + ":text") or []:
            rec("", ly, g)
    return out


def _open_vias(board):
    """[(side, disc)] of the vias whose ring the solder mask leaves open: the board's setting (tented unless it says
    otherwise, KiCad's default) and each via's own."""
    from . import sexpr
    from .kicad_file import parse_board
    if not board.vias:
        return []

    def tented(node, base):
        t = sexpr.first(node, "tenting")
        if t is None:
            return base
        flat = [x for x in t[1:] if type(x) is str]
        if flat:                                       # (tenting front back) | (tenting none)
            return "front" in flat, "back" in flat
        return tuple(b if sexpr.value(t, k) is None else sexpr.value(t, k) == "yes" for k, b in zip(("front", "back"), base))
    tree = parse_board(Path(board.path).read_text(encoding="utf-8", errors="replace"))
    base = tented(sexpr.first(tree, "setup") or ["setup"], (True, True))
    m = float(getattr(board.rules, "mask_margin", 0.0) or 0.0)
    out = []
    for n in sexpr.kids(tree, "via"):
        at, size, ls = sexpr.first(n, "at"), sexpr.value(n, "size"), sexpr.first(n, "layers") or []
        for side, (open_, cu) in enumerate(zip((not t for t in tented(n, base)), ("F.Cu", "B.Cu"))):
            if open_ and at is not None and size and cu in ls:
                out.append((side, shapely.Point(float(at[1]), float(at[2])).buffer(float(size) / 2 + m)))
    return out


class _Scene:
    """Per side: what a drawing's ink must miss, [(geometry, owner uuid or '')], and the parts' bodies that hide it."""

    def __init__(self, board, texts, skip, clr):
        """texts: pcbnew_io.text_shapes' list; skip: uuids of the drawings still to place."""
        from haslam.place.exact import mask_sides
        from haslam.place.legalize import pad_shape

        from .kicad_file import margin_shapes
        self.board, self.clr = board, clr
        self.keep = {0: [], 1: []}
        self.bodies = {0: [], 1: []}
        self.edge = unary_union(board.outline).buffer(-clr) if clr > 0 else unary_union(board.outline)
        base = float(getattr(board.rules, "mask_margin", 0.0) or 0.0)
        for fp in board.footprints:
            if fp.uuid in skip:
                continue
            own = 0 if T.side_sign(fp.side) > 0 else 1

            def at(g):
                return T.place_geom(g, fp.x, fp.y, fp.rot, fp.side)
            for p in fp.pads:
                m = p.mask_margin if p.mask_margin is not None else base
                g = at(pad_shape(p))
                for s in mask_sides(p):
                    self.keep[s].append((g.buffer(m) if m else g, fp.uuid))
            for ly, polys in list((fp.silk or {}).items()) + [kv for kv in (fp.graphics or {}).items() if kv[0].endswith(".Mask")]:
                self.keep[own if ly.startswith("F.") else 1 - own] += [(at(g), fp.uuid) for g in polys if not g.is_empty]
            if fp.pads:
                self.bodies[own] += T.courtyard(fp, which="extent")
                self.bodies[1 - own] += T.courtyard(fp, which="opposite")
        for ly, polys in (board.graphics or {}).items():
            if ly in ("F.Mask", "B.Mask", "F.SilkS", "B.SilkS"):
                self.keep[0 if ly[0] == "F" else 1] += [(g, "") for g in polys if not g.is_empty]
        for t in texts:
            if t["layer"] in SILK and t["owner"] not in skip:
                self.keep[SILK[t["layer"]]] += [(g, t["owner"]) for g in _polys(t["polys"])]
        for z in board.zones or []:                    # a zone on a mask layer opens it
            for side, ly in enumerate(("F.Mask", "B.Mask")):
                if ly in z.layers and z.outline is not None and not z.outline.is_empty:
                    self.keep[side].append((z.outline, z.footprint or ""))
        margin = margin_shapes(board)                  # KiCad holds silkscreen to these as to the board's edge
        if margin is not None and not margin.is_empty:
            for side in (0, 1):
                self.keep[side] += [(g, "") for g in getattr(margin, "geoms", [margin])]
        for side, g in _open_vias(board):
            self.keep[side].append((g, "via"))

    def add(self, ink, uuid):
        for s in (0, 1):
            self.keep[s] += [(g, uuid) for g in ink[s]]

    def lost(self, ink, ignore=()):
        """mm2 of `ink` ({side: [polygon]}) over (or within the clearance of) what it must miss or past the board's
        edge, but for the owners in `ignore`; 0.0 = clear."""
        tot = 0.0
        for s in (0, 1):
            if not ink[s]:
                continue
            u = unary_union(ink[s])
            near = [g for g, o in self.keep[s] if o not in ignore]
            bad = []
            if near:
                tree = shapely.STRtree(near)
                bad = [near[k].buffer(self.clr) if self.clr > 0 else near[k]
                       for k in tree.query(u, predicate="dwithin", distance=self.clr)]
            a = u.intersection(unary_union(bad)).area if bad else 0.0
            a += u.difference(self.edge).area
            tot += a if a > TOUCH else 0.0
        return tot


# ----------------------------------------------------------------------------- the search
def _raster(geoms, x0, y0, nx, ny):
    """Cells of the STEP grid at (x0, y0) that any of `geoms` touches."""
    out = np.zeros((nx, ny), bool)
    r = STEP * math.sqrt(0.5)
    for g in geoms:
        g = g.buffer(r, quad_segs=2)
        a, b, c, d = g.bounds
        i0, i1 = max(0, int((a - x0) / STEP) - 1), min(nx, int((c - x0) / STEP) + 2)
        j0, j1 = max(0, int((b - y0) / STEP) - 1), min(ny, int((d - y0) / STEP) + 2)
        if i0 >= i1 or j0 >= j1:
            continue
        shapely.prepare(g)
        X, Y = np.meshgrid(x0 + (np.arange(i0, i1) + 0.5) * STEP, y0 + (np.arange(j0, j1) + 0.5) * STEP, indexing="ij")
        out[i0:i1, j0:j1] |= shapely.contains_xy(g, X, Y)
    return out


class _Field:
    """The scene's rasters: `keep` (what ink must miss, the outside included) and `stand` (those and the bodies)."""

    def __init__(self, sc):
        self.sc = sc
        x0, y0, x1, y1 = sc.edge.bounds
        self.x0, self.y0 = x0, y0
        self.nx, self.ny = int(math.ceil((x1 - x0) / STEP)), int(math.ceil((y1 - y0) / STEP))
        X, Y = np.meshgrid(x0 + (np.arange(self.nx) + 0.5) * STEP, y0 + (np.arange(self.ny) + 0.5) * STEP, indexing="ij")
        inner = sc.edge.buffer(-STEP * math.sqrt(0.5))
        out = ~shapely.contains_xy(inner, X, Y) if not inner.is_empty else np.ones((self.nx, self.ny), bool)
        self.keep = {s: out | self._of([g for g, _ in sc.keep[s]]) for s in (0, 1)}
        self.hide = {s: _raster(sc.bodies[s], x0, y0, self.nx, self.ny) for s in (0, 1)}

    def _of(self, geoms):
        c = self.sc.clr
        return _raster([g.buffer(c) if c > 0 else g for g in geoms], self.x0, self.y0, self.nx, self.ny)

    def add(self, ink):
        for s in (0, 1):
            if ink[s]:
                self.keep[s] |= self._of(ink[s])


def _over(field, pattern):
    """Cells of `pattern` on set cells of `field`, for every position the pattern lies wholly on it."""
    from scipy.signal import fftconvolve
    return np.rint(fftconvolve(field.astype(np.float32), pattern[::-1, ::-1].astype(np.float32), mode="valid")).astype(np.int64)


def _search(fd, ink, want=None):
    """The best shift of `ink` ({side: [polygon]}, anywhere): ((cells lost, cells hidden, cells of its hull that are not
    free), rank, dx, dy), or None when it is larger than the board. Among equals the nearest to the point `want` by its
    centre, else the one with the most free space around its hull."""
    every = [g for s in (0, 1) for g in ink[s]]
    a, b, c, d = shapely.total_bounds(np.array(every, object))
    nx, ny = int(math.ceil((c - a) / STEP)) + 1, int(math.ceil((d - b) / STEP)) + 1
    if nx > fd.nx or ny > fd.ny:
        return None
    lost = hidden = crowd = 0
    hulls = {}
    for s in (0, 1):
        if not ink[s]:
            continue
        pat = _raster(ink[s], a, b, nx, ny)
        hulls[s] = _raster([unary_union(ink[s]).convex_hull], a, b, nx, ny)
        lost = lost + _over(fd.keep[s], pat)
        hidden = hidden + _over(fd.hide[s], pat)
        crowd = crowd + _over(fd.keep[s] | fd.hide[s], hulls[s])
    ok = lost == lost.min()
    ok &= hidden == hidden[ok].min()
    ok &= crowd == crowd[ok].min()
    I, J = np.nonzero(ok)
    key = (int(lost[I[0], J[0]]), int(hidden[I[0], J[0]]), int(crowd[I[0], J[0]]))
    cx, cy = fd.x0 + I * STEP + (c - a) / 2, fd.y0 + J * STEP + (d - b) / 2
    if want is not None:
        rank = np.hypot(cx - want[0], cy - want[1])
    else:
        rank = -_space(fd, hulls, I, J, key[2] == 0)
    k = int(np.lexsort((J, I, np.round(rank, 6)))[0])
    return key, float(rank[k]), fd.x0 + I[k] * STEP - a, fd.y0 + J[k] * STEP - b


def _space(fd, hulls, I, J, free):
    """Free space (mm) between the hull at each position (I, J) and the nearest thing on its side: the smallest distance
    over the hull's outline cells."""
    from scipy.ndimage import binary_erosion, distance_transform_edt
    if not free:
        return np.zeros(len(I))
    out = np.full(len(I), np.inf)
    for s, h in hulls.items():
        full = np.pad(fd.keep[s] | fd.hide[s], 1, constant_values=True)
        dist = distance_transform_edt(~full)[1:-1, 1:-1] * STEP
        for i, j in np.argwhere(h & ~binary_erosion(h)):
            np.minimum(out, dist[I + i, J + j], out=out)
    return out


# ----------------------------------------------------------------------------- the drawings
class _Drawing:
    def __init__(self, fp, texts):
        self.fp = fp
        self.texts = [t for t in texts if t["owner"] == fp.uuid and t["layer"] in SILK]
        self.pose = (fp.x, fp.y, fp.rot, fp.side)

    def ink(self, turn=0):
        """{side: [polygon]} where the file has it, turned by `turn` degrees about its origin. KiCad keeps text upright,
        so a turned drawing's glyphs are KiCad's own at that angle."""
        x, y, rot, side = self.pose
        turn = turn % 360
        own = 0 if T.side_sign(side) > 0 else 1
        out = {0: [], 1: []}
        for ly, polys in (self.fp.silk or {}).items():
            out[own if ly.startswith("F.") else 1 - own] += [T.place_geom(g, x, y, rot + turn, side) for g in polys if not g.is_empty]
        for t in self.texts:
            if turn and not t.get("turns"):
                from shapely.affinity import rotate
                out[SILK[t["layer"]]] += [rotate(g, -turn, origin=(x, y)) for g in _polys(t["polys"])]
            else:
                out[SILK[t["layer"]]] += _polys(t["turns"][str(turn)] if turn else t["polys"])
        return out


def _shift(ink, dx, dy):
    from shapely.affinity import translate
    return {s: [translate(g, dx, dy) for g in ink[s]] for s in ink}


def _named(board, d):
    """The point of the finished board drawing d's text names: the pads of the one part it gives by reference, or whose
    connector pin or net it is (haslam.place.labels.infer). None: its text names nothing, or several parts."""
    from haslam.place import labels as L
    labs = [dict(text=t["text"], tokens=L.tokens(t["text"]), side=SILK[t["layer"]], geom=None, xy=(0.0, 0.0), at=(0.0, 0.0))
            for t in d.texts if t.get("text")]
    hits = [h for h in L.infer(board, labs) if h["how"] in ("ref", "pin")] if labs else []
    if len({h["part"] for h in hits}) != 1:
        return None
    fp = board.by_uuid()[hits[0]["part"]]
    ks = sorted({k for h in hits for k in (h["pads"] or range(len(fp.pads)))})
    return tuple(np.mean([(fp.pads[k].x, fp.pads[k].y) for k in ks], axis=0)) if ks else None


def _together(ds, given):
    """The drawings in sets that move as one: those the input has on the board one within another's hull."""
    hull = {}
    for d in ds:
        ink = d.ink()
        hull[d.fp.uuid] = {s: unary_union(ink[s]).convex_hull if ink[s] else None for s in (0, 1)}
    sets = [[d] for d in ds]
    for k, d in enumerate(ds):
        for e in ds[:k]:
            a, b = (next(q for q in sets if x in q) for x in (d, e))
            if a is not b and d.fp.uuid in given and e.fp.uuid in given and any(
                    hull[d.fp.uuid][s] is not None and hull[e.fp.uuid][s] is not None
                    and hull[d.fp.uuid][s].intersects(hull[e.fp.uuid][s]) for s in (0, 1)):
                a += b
                sets = [q for q in sets if q is not b]
    return sets


def settle(path, project, placed=(), log=None):
    """Place the drawings of the finished board at `path`, in place. project: the run's input (its rules, and where the
    designer had each drawing); placed: uuids of the drawings an intent places. Only the other drawings move.
    Returns {n, kept, placed, crowded: {ref: mm2 of ink lost}, hidden: [refs under a part], off_board: [refs],
    moved_mm: {ref: how far from where the designer had it}, seconds}, or None when the board has no unlocked drawing
    (the file is not touched)."""
    from haslam.place.writer import write_sexpr

    from .kicad_file import load
    t0 = clock_now()
    path = Path(path)
    board, src = load(path), load(project)
    was = src.by_uuid()
    todo = [f for f in drawings(board) if not f.locked and f.uuid not in placed and f.uuid in was
            and not _moved(f, was)]
    if not todo:
        return None
    rep = dict(n=len(todo), kept=0, placed=0, crowded={}, hidden=[], off_board=[], moved_mm={})
    if not board.outline:
        rep["off_board"] = sorted(f.ref for f in todo)
        rep["why"] = "the board has no closed outline"
        return rep
    unplaced = any(f.pads and not f.locked and not f.on_board for f in src.footprints)
    texts = _texts(board, path)
    ds = [_Drawing(f, texts) for f in todo]
    given = {f.uuid for f in todo if was[f.uuid].on_board}
    if not unplaced:
        ds = [d for d in ds if d.fp.uuid in given]          # a note beside a finished layout
    sc = _Scene(board, texts, {d.fp.uuid for d in ds}, silk_clearance(src.rules))
    still = {""} | {f.uuid for f in board.footprints if f.uuid in was and was[f.uuid].on_board and not _moved(f, was)}
    poses, go = {}, []
    for q in _together(ds, given):
        inks = [d.ink() for d in q]
        ink = {s: [g for i in inks for g in i[s]] for s in (0, 1)}
        if not (ink[0] or ink[1]):
            continue
        if all(d.fp.uuid in given for d in q) and sc.lost(_inside(ink, sc), still) == 0.0:
            sc.add(ink, "")
            rep["kept"] += len(q)
        else:
            go.append((q, ink))
    fd = _Field(sc) if go else None
    # the largest first: what is left of the board holds a small one, not the other way round
    for q, ink in sorted(go, key=lambda t: (-_size(t[1]), t[0][0].fp.uuid)):
        refs = [d.fp.ref for d in q]
        on = q[0].fp.uuid in given
        c = shapely.total_bounds(np.array(ink[0] + ink[1], object))
        want = ((c[0] + c[2]) / 2, (c[1] + c[3]) / 2) if on else (_named(board, q[0]) if len(q) == 1 else None)
        # what the input has beside the board has no angle of its own either: upright, as its side is read
        turn = 0 if on or len(q) > 1 else int(round(((0.0 if q[0].pose[3] == "F" else 180.0) - q[0].pose[2]) / 90.0)) * 90 % 360
        if turn:
            ink = q[0].ink(turn)
        best = _search(fd, ink, want)
        if len(q) == 1 and (best is None or best[0][0] > 0):
            for a in (turn + 90, turn + 270):
                i2 = q[0].ink(a)
                alt = _search(fd, i2, want)
                if alt is not None and (best is None or alt[0] < best[0]):
                    best, turn, ink = alt, a % 360, i2
        if best is None:
            rep["off_board"] += refs
            continue
        dx, dy = best[2], best[3]
        new = _shift(ink, dx, dy)
        lost = sc.lost(new)
        if on and lost > 0 and not turn and sc.lost(ink) <= lost:
            dx = dy = 0.0                                    # nowhere better than where the designer had it
            new, lost = ink, sc.lost(ink)
        if lost > 0:
            rep["crowded"].update({r: round(lost, 5) for r in refs})
        else:
            rep["placed"] += len(q)
        if best[0][1] > 0:
            rep["hidden"] += refs
        if on:
            rep["moved_mm"].update({r: round(math.hypot(dx, dy), 2) for r in refs})
        for d in q:
            x, y, rot, side = d.pose
            poses[d.fp.uuid] = (round(x + dx, 6), round(y + dy, 6), (rot + turn) % 360.0, side)
        sc.add(new, "")
        fd.add(new)
    if poses:
        tmp = path.with_name(path.name + ".draw")
        write_sexpr(path, tmp, poses)
        os.replace(tmp, path)
    rep["seconds"] = round(clock_now() - t0, 2)
    if log:
        log(f"drawings: {rep['n']}: {rep['kept']} where the input has them, {rep['placed']} placed clear, "
            f"{len(rep['crowded'])} with no clear spot, {len(rep['off_board'])} larger than the board ({rep['seconds']} s)")
    return rep


def _moved(f, was):
    o = was[f.uuid]
    return math.dist((f.x, f.y), (o.x, o.y)) > 1e-4 or abs((f.rot - o.rot + 180.0) % 360.0 - 180.0) > 1e-3 or f.side != o.side


def _size(ink):
    a, b, c, d = shapely.total_bounds(np.array(ink[0] + ink[1], object))
    return (c - a) * (d - b)


def _inside(ink, sc):
    """The ink within the board's edge: what a drawing the designer let run past the edge loses there is not the run's."""
    return {s: [q for g in ink[s] for q in [g.intersection(sc.edge)] if not q.is_empty] for s in ink}


def hazards(rep):
    """The report's hazards for the drawings no clear spot holds."""
    out = []
    if not rep:
        return out
    if rep.get("crowded"):
        refs = sorted(rep["crowded"])
        out.append(dict(
            code="drawing_no_room", severity="warn", category="manufacturing",
            message=(f"{', '.join(refs[:8])}: silkscreen artwork with no spot on its side clear of pads, other silkscreen "
                     "and the board edge. It is where the least of it is lost, not fully readable."),
            objects=refs, evidence=dict(ink_lost_mm2=rep["crowded"]),
            fix="Make the artwork smaller, move it to the other side, or take it off the board."))
    if rep.get("hidden"):
        refs = sorted(rep["hidden"])
        out.append(dict(
            code="drawing_under_part", severity="info", category="manufacturing",
            message=(f"{', '.join(refs[:8])}: silkscreen artwork partly under a part: its side has no spot that is clear "
                     "and open. It prints, but the assembled board covers some of it."),
            objects=refs, evidence=dict(), fix="Make the artwork smaller, or move it to the other side."))
    if rep.get("off_board"):
        refs = sorted(rep["off_board"])
        out.append(dict(
            code="drawing_off_board", severity="warn", category="manufacturing",
            message=(f"{', '.join(refs[:8])}: silkscreen artwork left where the input has it: "
                     + (rep.get("why") or "it is larger than the board") + "."),
            objects=refs, evidence=dict(), fix="Make the artwork smaller, or remove it if it is not meant to be printed."))
    return out


def finish(rep, out, project, placed=(), log=None):
    """`settle` for a run's report `rep` (its `drawings` and hazards). A failure is reported and leaves OUT as it was."""
    keep = Path(str(out) + ".predraw")
    try:
        shutil.copy2(out, keep)
        d = settle(out, project, placed=placed, log=log)
        if d is not None:
            rep["drawings"] = d
            rep.setdefault("hazards", []).extend(hazards(d))
    except Exception as e:      # noqa: BLE001 - artwork never costs a run its board
        if keep.exists():
            shutil.copy2(keep, out)
        rep["drawings"] = dict(error=f"{type(e).__name__}: {e}"[:200])
        if log:
            log(f"drawings: left as they are ({rep['drawings']['error']})")
    finally:
        keep.unlink(missing_ok=True)
