# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference and value labels moved off pads once the parts are placed.

A footprint's silkscreen label turns and travels with its part, so where it ends up is decided by the library or by
whatever drew the input, not by the board around it: over the part's own pads, a neighbour's, another label or the board
edge. The fab clips legend off solder mask openings, and a label printed across pads cannot be read. An engineer moves the
labels last, after placement and routing, and this pass does the same. Nothing electrical changes: only the position and
the angle of visible Reference and Value fields on silkscreen, on parts that are not locked.

- A label is moved only when it conflicts where it is: within the board's silk clearance (Board Setup, or a
  `silk_clearance` rule of the .kicad_dru) of a mask opening, on other silkscreen, or over the board edge's clearance.
- Its new spot has none of these, lies outside every other part's courtyard (it would be hidden under that part's body,
  or read as its label) and is nearer to its own part than to any other. Among those the spot nearest to its part wins,
  outside the part's own courtyard first (readable once the part is mounted), level or turned by 90 degrees.
- A label with no such spot stays as it was and is listed (`stuck`). It is never hidden, shrunk or taken off the board.

Shapes are KiCad's own glyph outlines (pcbnew_io.text_shapes), a label's as their bounding box. The written board is read
back the same way, and a label that did not land where it was computed goes back to where it was."""
from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import box
from shapely.ops import unary_union

from . import transform as T

FIELDS = ("Reference", "Value")
LAND_TOL = 0.02       # mm: a label's box as KiCad draws it against the computed one (text position rounding, glyph arcs)


def silk_clearance(rules):
    """The silk clearance (mm) the board asks for: Board Setup's, or a .kicad_dru rule's where one asks for more (its
    condition is not evaluated: a label clear of everything by the largest is legal under each)."""
    v = float(getattr(rules, "silk_clearance", 0.0) or 0.0)
    for r in getattr(rules, "custom", None) or []:
        if str(r.get("severity") or "error").lower() == "ignore":
            continue
        for c in r.get("constraints") or []:
            if c.get("type") == "silk_clearance" and isinstance(c.get("min"), (int, float)):
                v = max(v, float(c["min"]))
    return v


def _blocks(text):
    """{footprint uuid: (start, end)} and, per footprint, its label fields {field uuid: (start, end, name)}."""
    from haslam.route.critical_write import _blocks as top
    out = {}
    for _h, a, b in top(text, ("footprint",)):
        kids, uid, depth, i = {}, None, 0, a
        start = None
        while i < b:
            c = text[i]
            if c == '"':
                i += 1
                while text[i] != '"':
                    i += 2 if text[i] == "\\" else 1
            elif c == "(":
                depth += 1
                if depth == 2:
                    start = i
            elif c == ")":
                if depth == 2:
                    blk = text[start:i + 1]
                    m = re.match(r'\(uuid\s+"?([^")\s]+)', blk)
                    if m:
                        uid = m.group(1)
                    m = re.match(r'\(property\s+"(Reference|Value)"', blk)
                    if m:
                        u = re.search(r'\(uuid\s+"?([^")\s]+)', blk)
                        if u:
                            kids[u.group(1)] = (start, i + 1, m.group(1))
                depth -= 1
            i += 1
        if uid:
            out[uid] = kids
    return out


_AT = re.compile(r"\(at\s+(-?[\d.]+)\s+(-?[\d.]+)(?:\s+(-?[\d.]+))?\s*\)")


class _Scene:
    """What a label must keep clear of, per side, and the parts' extents."""

    def __init__(self, board, texts, clr):
        from haslam.route.critical_recheck import pad_poly
        self.board, self.clr = board, clr
        r = board.rules
        self.edge = max(clr, 0.0)
        self.inside = unary_union(board.outline) if board.outline else None
        hard = {"F": [], "B": []}
        margin = float(getattr(r, "mask_margin", 0.0) or 0.0)
        for fp in board.footprints:
            for p in fp.pads:
                for s in "FB":
                    if not any(l in (f"{s}.Mask", "*.Mask") for l in p.layers or []):
                        continue
                    m = p.mask_margin if p.mask_margin is not None else margin
                    g = pad_poly(fp, p, f"{s}.Cu")
                    hard[s].append(g.buffer(m) if m else g)
            for lib, polys in (fp.silk or {}).items():
                s = lib[0] if T.side_sign(fp.side) > 0 else {"F": "B", "B": "F"}[lib[0]]
                hard[s] += [T.place_geom(g, fp.x, fp.y, fp.rot, fp.side) for g in polys]
        for ly, polys in (board.graphics or {}).items():
            if ly in ("F.Mask", "B.Mask", "F.SilkS", "B.SilkS"):
                hard[ly[0]] += list(polys)
        self.hard = {s: shapely.STRtree(g) for s, g in hard.items()}
        self.texts = {"F": {}, "B": {}}                  # {text uuid: box}, replaced as labels move
        for t in texts:
            if _side(t["layer"]) and t["polys"]:
                self.texts[_side(t["layer"])][t["uuid"]] = _bounds(t["polys"])
        self.yards = {"F": [], "B": []}
        self.yard_of = {}
        for fp in board.footprints:
            g = [q for which in ("extent",) for q in T.courtyard(fp, which=which)]
            if g:
                u = unary_union(g)
                self.yard_of[fp.uuid] = u
                self.yards["F" if T.side_sign(fp.side) > 0 else "B"].append((fp.uuid, u))

    def _far(self, geoms, boxes):
        """Which of `boxes` keep the clearance from every one of `geoms` (a list, or an STRtree of them). Touching
        counts as a hit when no clearance is asked for: silk may not lie on an opening."""
        ok = np.ones(len(boxes), bool)
        tree = geoms if isinstance(geoms, shapely.STRtree) else shapely.STRtree(geoms)
        if len(tree.geometries):
            ok[tree.query(boxes, predicate="dwithin", distance=max(self.clr - 1e-6, 0.0))[0]] = False
        return ok

    def clear_of_board(self, boxes, side):
        """Clear of pad openings, silk graphics and the board edge: what does not change while labels move."""
        ok = self._far(self.hard[side], boxes)
        if self.inside is not None:
            ok &= shapely.covers(self.inside.buffer(-self.edge), boxes)
        return ok

    def clear_of_labels(self, boxes, side, skip):
        """Clear of the other labels, where they are now."""
        return self._far([box(*b) for u, b in self.texts[side].items() if u != skip], boxes)


def _side(layer):
    """"F" or "B" of a silkscreen layer by either of its names (KiCad 10's standard name is F.Silkscreen, the file's
    F.SilkS), else None."""
    return layer[0] if layer in ("F.SilkS", "B.SilkS", "F.Silkscreen", "B.Silkscreen") else None


def _bounds(polys):
    xs = [q[0] for p in polys for q in p[0]]
    ys = [q[1] for p in polys for q in p[0]]
    return min(xs), min(ys), max(xs), max(ys)


def _spots(sc, fp, side, bb, anchor, angle):
    """(boxes, anchors, angles) of a label's possible spots clear of everything but the other labels, best first."""
    own = sc.yard_of.get(fp.uuid)
    if own is None:
        return np.empty(0, object), [], []
    others = [g for u, g in sc.yards[side] if u != fp.uuid]
    tree = shapely.STRtree(others) if others else None
    x0, y0, x1, y1 = own.bounds
    level = round(angle) % 180 == 0
    rank, out = [], []
    for turn in (0, 90):
        b = bb
        if turn:                                          # about the anchor, as KiCad turns a text
            c = [T.rotate(x - anchor[0], y - anchor[1], 90 if level else -90) for x, y in
                 ((bb[0], bb[1]), (bb[2], bb[3]))]
            xs, ys = sorted(q[0] + anchor[0] for q in c), sorted(q[1] + anchor[1] for q in c)
            b = (xs[0], ys[0], xs[1], ys[1])
        w, h = b[2] - b[0], b[3] - b[1]
        # every position whose box touches the part's box or lies over it, plus one label height around: farther out
        # a label no longer reads as its part's. The raster is a quarter of the glyph height, finer than the gaps
        # between labels an eye can tell
        lh = min(w, h)
        step = max(lh / 4.0, 0.05)
        X = np.arange(x0 - w - lh, x1 + lh + step, step)
        Y = np.arange(y0 - h - lh, y1 + lh + step, step)
        gx, gy = (a.ravel() for a in np.meshgrid(X, Y))
        boxes = shapely.box(gx, gy, gx + w, gy + h)
        keep = np.ones(len(boxes), bool)
        d_own = shapely.distance(boxes, own)
        if tree is not None:
            keep[tree.query(boxes, predicate="intersects")[0]] = False
            i = np.flatnonzero(keep)
            if len(i):
                (src, _t), d = tree.query_nearest(boxes[i], return_distance=True, all_matches=False)
                keep[i[src[d < d_own[i][src]]]] = False
        i = np.flatnonzero(keep)
        if len(i):
            i = i[sc.clear_of_board(boxes[i], side)]
        new = angle if not turn else (90.0 if level else 0.0)
        for k in i:
            x, y, d = float(gx[k]), float(gy[k]), float(d_own[k])
            # over its own part (hidden once it is mounted) last; then the distance to the part, then level before
            # turned, then centred on the part
            rank.append((d <= 0, round(d, 2), turn, round(math.hypot(x + w / 2 - (x0 + x1) / 2, y + h / 2 - (y0 + y1) / 2), 4),
                         y, x))
            out.append((boxes[k], (anchor[0] + x - b[0], anchor[1] + y - b[1]), new))
    out = [out[k] for k in sorted(range(len(out)), key=rank.__getitem__)]
    bs = np.empty(len(out), object)
    bs[:] = [o[0] for o in out]
    return bs, [o[1] for o in out], [o[2] for o in out]


def tidy(path, project=None, log=print):
    """Move the conflicting labels of the board file at `path`, in place. project: the board whose project files hold
    the rules (default `path` itself; an output file has none beside it). Returns {conflicts, moved, stuck,
    reverted}."""
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    path = Path(path)
    board = load(path)
    rules = board.rules if project is None else load(project).rules
    texts = pcbnew_io.text_shapes(path)["texts"]
    text = path.read_text(encoding="utf-8")
    fields = _blocks(text)
    sc = _Scene(board, texts, silk_clearance(rules))
    fps = {f.uuid: f for f in board.footprints}
    todo = []
    for t in texts:
        fp, side = fps.get(t["owner"]), _side(t["layer"])
        span = (fields.get(t["owner"]) or {}).get(t["uuid"])
        if fp is None or fp.locked or span is None or side is None or not t["polys"]:
            continue
        bb = sc.texts[side][t["uuid"]]
        # the glyphs themselves decide whether it conflicts where it is; a new spot keeps its whole box clear
        glyphs = shapely.union_all([shapely.Polygon(p[0]).buffer(0) for p in t["polys"]])
        one = np.array([glyphs])
        if sc.clear_of_board(one, side)[0] and sc.clear_of_labels(one, side, t["uuid"])[0]:
            continue
        m = _AT.search(text, span[0], span[1])
        if not m:
            continue
        u, v, ang = float(m.group(1)), float(m.group(2)), float(m.group(3) or 0.0)
        ox, oy = T.rotate(u, v, fp.rot)
        spots = _spots(sc, fp, side, bb, (fp.x + ox, fp.y + oy), ang)
        todo.append((len(spots[0]), fp.ref, t["uuid"], fp, side, span[2], m.span(), spots))
    rep = dict(conflicts=len(todo), moved=0, stuck=[], reverted=[])
    edits, want = {}, {}
    # the label with the fewest spots first: the others still have one after it
    for _n, _r, uid, fp, side, name, (a, b), (boxes, anchors, angles) in sorted(todo, key=lambda t: t[:3]):
        k = np.flatnonzero(sc.clear_of_labels(boxes, side, uid)) if len(boxes) else ()
        if not len(k):
            rep["stuck"].append(f"{fp.ref} {name}")
            continue
        (x, y), ang = anchors[k[0]], angles[k[0]]
        u, v = T.rotate(x - fp.x, y - fp.y, -fp.rot)
        edits[uid] = (a, b, f"(at {u:.6f} {v:.6f} {ang:g})")
        want[uid] = sc.texts[side][uid] = boxes[k[0]].bounds
        rep["moved"] += 1

    def written(skip=()):
        out, pos = [], 0
        for s, e, new in sorted(v for k, v in edits.items() if k not in skip):
            out += [text[pos:s], new]
            pos = e
        return "".join(out) + text[pos:]
    if edits:
        path.write_text(written(), encoding="utf-8")
        try:
            now = {t["uuid"]: _bounds(t["polys"]) for t in pcbnew_io.text_shapes(path)["texts"] if t["polys"]}
        except Exception:                                 # not read back: nothing is known of the moved labels
            path.write_text(text, encoding="utf-8")
            raise
        off = {u for u, b in want.items() if u not in now or max(abs(p - q) for p, q in zip(now[u], b)) > LAND_TOL}
        if off:
            path.write_text(written(off), encoding="utf-8")
            rep["reverted"] = sorted(off)
            rep["moved"] -= len(off)
    log(f"labels: {rep['conflicts']} over pads, silk or the edge; {rep['moved']} moved, {len(rep['stuck'])} with no "
        f"free spot" + (f", {len(rep['reverted'])} not drawn as computed" if rep["reverted"] else ""))
    return rep


def main(argv=None):
    import argparse
    import json
    ap = argparse.ArgumentParser(description="Move the silkscreen labels of BOARD off pads, silk and the edge, in place.")
    ap.add_argument("board")
    ap.add_argument("--project", help="the board whose project files hold the rules (default BOARD itself)")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = tidy(a.board, project=a.project)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
