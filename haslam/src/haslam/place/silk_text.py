# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Silkscreen fields of a placed board: move the reference designators (and other visible fields) that lie on pads or on
other silk to a free place beside their own part. Only text moves: no part, no copper, no board text, no part outline.

    from haslam.place import silk_text
    rep = silk_text.tidy("board.kicad_pcb", "out.kicad_pcb")
    python -m haslam.place.silk_text IN OUT [--report R.json]

A placed footprint keeps its field where the designer of another layout (or the library) put it: beside the part there, on a
neighbour's pads here. The fab clips silk on pads, and what is left cannot be read.

- What conflicts, as KiCad's DRC sees it (silk_over_copper, silk_overlap, silk_edge_clearance): a field's glyph outlines
  (pcbnew's own, pcbnew_io.text_shapes) against pads' solder-mask openings and drawn mask openings, silk of other parts and
  of the board, other texts, the outline's edge, each at the board's silk clearance. The own part's silk counts too: a
  field on its own outline is as unreadable.
- Where a field may go. A reader gives a label to the nearest part, so a spot counts only where the text is nearer to its own
  part than to any other on that side. That bounds the search without a distance of our own: it ends where no spot of a ring
  round the part is the part's own.
- Which spot: the least conflicting glyph area, then the nearest to the part, then the least moved. A field with no better
  spot stays. Size, angle and visibility stay as the design has them; a text no spot fits is reported, not shrunk or hidden.

The smallest part's field goes first (its own surroundings are the scarcest), and each later one sees where those before it
went. Only `(property ...)` fields move: the texts of KiCad 5-7 footprints (fp_text) stay, as board texts do.

Not part of any flow: the benchmark's integrity check counts a moved field as a change of the input
(haslambench pcbnew_ops `_foreign`), so a benchmark output tidied by this would be refused."""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path

from shapely import STRtree, affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from haslam.board import transform
from haslam.budget import now as clock_now

STEP = 0.1        # mm: the grid of the search (KiCad's usual text grid)
TOUCH = 1e-5      # mm2 of overlap that is a conflict (exact.SILK_AREA)


# ----------------------------------------------------------------------------- the board as silk sees it
def _side(layer):
    return 0 if str(layer).startswith("F.") else 1


def _body(fp):
    """What a reader takes for the part on the board: its pads and drawn silk, else its courtyard (board frame)."""
    from .legalize import pad_shape
    gs = [transform.place_geom(pad_shape(p), fp.x, fp.y, fp.rot, fp.side) for p in fp.pads]
    for ly, polys in (fp.silk or {}).items():
        if ly == "F.SilkS":
            gs += [transform.place_geom(g, fp.x, fp.y, fp.rot, fp.side) for g in polys if not g.is_empty]
    gs = [g for g in gs if not g.is_empty]
    if not gs:
        gs = transform.courtyard(fp)
    return unary_union(gs).convex_hull if gs else Point(fp.x, fp.y)


def _obstacles(board):
    """{side: [(geometry, owner uuid or '')]}: mask openings and silk drawings, without texts."""
    from .exact import mask_sides
    from .legalize import pad_shape
    out = {0: [], 1: []}
    base = float(getattr(board.rules, "mask_margin", 0.0) or 0.0) if board.rules is not None else 0.0
    for fp in board.footprints:
        def at(g):
            return transform.place_geom(g, fp.x, fp.y, fp.rot, fp.side)
        for p in fp.pads:
            m = p.mask_margin if p.mask_margin is not None else base
            g = at(pad_shape(p))
            for s in mask_sides(p):
                out[s].append((g.buffer(m) if m else g, ""))
        own = 0 if fp.side == "F" else 1
        for ly, polys in list((fp.silk or {}).items()) + [kv for kv in (fp.graphics or {}).items() if kv[0].endswith(".Mask")]:
            s = own if ly.startswith("F.") else 1 - own
            out[s] += [(at(g), fp.uuid) for g in polys if not g.is_empty]
    for ly in ("F.SilkS", "B.SilkS", "F.Mask", "B.Mask"):
        out[_side(ly)] += [(g, "") for g in (board.graphics or {}).get(ly) or [] if not g.is_empty]
    return out


_PROP = re.compile(r'\(property "((?:[^"\\]|\\.)*)"')


def _fields(text):
    """{uuid: (span of the '(at ...)' numbers, field name)} of the footprints' fields in a .kicad_pcb text."""
    from haslam.board import sexpr
    out = {}
    for m in _PROP.finditer(text):
        a = m.start()
        b = sexpr.block_end(text, a)
        blk = text[a:b]
        u = re.search(r'\((?:uuid|tstamp) "?([0-9a-fA-F-]+)"?\)', blk)
        at = re.search(r"\(at (-?[\d.]+) (-?[\d.]+)", blk)
        if u and at:
            out[u.group(1)] = ((a + at.start(1), a + at.end(2)), m.group(1), (float(at.group(1)), float(at.group(2))))
    return out


# ----------------------------------------------------------------------------- the pass
def plan(board, texts):
    """([(field uuid, dx, dy)] in board mm, report) for `board` (haslam.board Board) and its `texts` (text_shapes)."""
    clr = max(0.0, float(getattr(board.rules, "silk_clearance", 0.0) or 0.0)) if board.rules is not None else 0.0
    obst = _obstacles(board)
    parts = {fp.uuid: fp for fp in board.footprints}
    body = {u: _body(fp) for u, fp in parts.items()}
    side_of = {u: 0 if fp.side == "F" else 1 for u, fp in parts.items()}
    outline = unary_union(board.outline) if board.outline else None
    edge = outline.buffer(-max(clr, 1e-6)) if outline is not None else None
    glyph, mine = {}, []
    for t in texts:
        ps = [Polygon(r[0], r[1:]) for r in t.get("polys") or [] if r and len(r[0]) >= 3]
        ps = [p if p.is_valid else p.buffer(0) for p in ps]
        if not ps or t.get("layer") not in ("F.Silkscreen", "B.Silkscreen", "F.SilkS", "B.SilkS"):
            continue
        g, s = unary_union(ps), _side(t["layer"])
        if t.get("field") and t.get("owner") in parts:
            glyph[t["uuid"]] = g
            mine.append((t["uuid"], t["owner"], s, t.get("text", "")))
        else:
            obst[s].append((g, ""))
    trees = {s: (STRtree([g for g, _o in v]) if v else None) for s, v in obst.items()}
    near = {s: [u for u in parts if side_of[u] == s] for s in (0, 1)}
    btree = {s: STRtree([body[u] for u in near[s]]) if near[s] else None for s in (0, 1)}
    now = dict(glyph)

    def cost(uid, s, g):
        """Glyph area in conflict (at the silk clearance), the edge's share included."""
        q = g.buffer(clr) if clr else g
        c = 0.0
        if trees[s] is not None:
            for i in trees[s].query(q):
                a = q.intersection(obst[s][i][0]).area
                c += a if a > TOUCH else 0.0
        for u, _o, s2, _t in mine:
            if u != uid and s2 == s and now[u].intersects(q):
                a = q.intersection(now[u]).area
                c += a if a > TOUCH else 0.0
        if edge is not None:
            a = g.difference(edge).area
            c += a if a > TOUCH else 0.0
        return c

    moves, rep = [], dict(fields=len(mine), conflicts=0, moved=0, cleared=0, left=[])
    order = sorted(mine, key=lambda m: (body[m[1]].area, m[3], m[0]))
    for uid, owner, s, name in order:
        g0 = now[uid]
        c0 = cost(uid, s, g0)
        if c0 <= 0.0:
            continue
        rep["conflicts"] += 1
        x0, y0, x1, y1 = g0.bounds
        w, h = x1 - x0, y1 - y0
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        bx0, by0, bx1, by1 = body[owner].bounds
        best = (c0, 0.0, 0.0, None)
        d = max(clr, STEP)
        while True:
            # the ring of text boxes at distance d from the part's box
            X0, X1, Y0, Y1 = bx0 - d - w / 2, bx1 + d + w / 2, by0 - d - h / 2, by1 + d + h / 2
            nx, ny = max(1, math.ceil((X1 - X0) / STEP)), max(1, math.ceil((Y1 - Y0) / STEP))
            ring = [(X0 + (X1 - X0) * i / nx, y) for i in range(nx + 1) for y in (Y0, Y1)] + \
                   [(x, Y0 + (Y1 - Y0) * j / ny) for j in range(1, ny) for x in (X0, X1)]
            own_spots, found = 0, []
            for x, y in ring:
                b = box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
                k = int(btree[s].nearest(b)) if btree[s] is not None and side_of[owner] == s else None
                if k is not None and near[s][k] != owner and body[near[s][k]].distance(b) < body[owner].distance(b) - 1e-9:
                    continue
                own_spots += 1
                found.append((math.hypot(x - cx, y - cy), x, y))
            for m, x, y in sorted(found):
                g = affinity.translate(g0, x - cx, y - cy)
                c = cost(uid, s, g)
                if (c, d, m) < best[:3]:
                    best = (c, d, m, (x - cx, y - cy, g))
                    if c <= 0.0:
                        break
            if best[0] <= 0.0 or not own_spots or d > max(bx1 - bx0, by1 - by0) + w + h:
                break
            d += STEP
        if best[3] is None:
            rep["left"].append(name)
            continue
        dx, dy, now[uid] = best[3]
        moves.append((uid, dx, dy))
        rep["moved"] += 1
        if best[0] <= 0.0:
            rep["cleared"] += 1
        else:
            rep["left"].append(name)
    return moves, rep


def write(src, dst, moves, board):
    """`dst` = `src` with the fields `moves` [(uuid, dx, dy)] shifted: only the numbers of their (at ...)."""
    text = Path(src).read_text(encoding="utf-8")
    fields = _fields(text)
    pose = {}
    for m in re.finditer(r"^\t\(footprint ", text, re.M):
        from haslam.board import sexpr
        a, b = m.start() + 1, 0
        b = sexpr.block_end(text, a)
        at = re.search(r"\(at (-?[\d.]+) (-?[\d.]+)(?: (-?[\d.]+))?\)", text[a:b])
        pose[(a, b)] = float(at.group(3) or 0.0) if at else 0.0
    spans = sorted(pose)
    out, edits = [], []
    for uid, dx, dy in moves:
        if uid not in fields:
            continue
        (a, b), _n, (lx, ly) = fields[uid]
        rot = next(pose[s] for s in spans if s[0] <= a < s[1])
        t = math.radians(rot)
        # KiCad: board = R(rot) local with y down: (u, v) -> (u cos + v sin, -u sin + v cos)
        u, v = dx * math.cos(t) - dy * math.sin(t), dx * math.sin(t) + dy * math.cos(t)
        edits.append((a, b, f"{round(lx + u, 6):g} {round(ly + v, 6):g}"))
    pos = 0
    for a, b, new in sorted(edits):
        out += [text[pos:a], new]
        pos = b
    Path(dst).write_text("".join(out) + text[pos:], encoding="utf-8")
    return len(edits)


def tidy(src, dst, log=print):
    """`dst` = `src` with its conflicting fields moved. Returns plan()'s report."""
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    t0 = clock_now()
    board = load(src)
    fields = _fields(Path(src).read_text(encoding="utf-8"))
    texts = pcbnew_io.text_shapes(src)["texts"]
    for t in texts:
        t["field"] = t.get("uuid") in fields
    moves, rep = plan(board, texts)
    rep["written"] = write(src, dst, moves, board)
    rep["seconds"] = round(clock_now() - t0, 2)
    log(f"silk text: {rep['conflicts']} of {rep['fields']} fields in conflict, {rep['moved']} moved, "
        f"{rep['cleared']} of them clear ({rep['seconds']} s)")
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = tidy(a.input, a.output)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
