# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Breakout stubs for small power pads: where a class-width track can start next to a pad that is
too small (or too crowded) to be entered at class width.

    python -m haslam.route.pad_stubs IN.kicad_pcb OUT.kicad_pcb [--json FILE]

The Freerouting fork enters a pin only at its centre; when a power net's class width does not fit
there between the neighbouring pads, the connection fails at class width and the fork retries the
whole connection at the board minimum (docs/research/routing/power-net-track-width.md W2). On
packages whose power pins sit singly between foreign pins (obd-solar's LTC3115 FE20: VBAT, SW1,
SW2, VBUS each between other nets' pins at 0.65 mm pitch) its pin neck-down (automatic_neckdown) does
not help either: the class width must stay narrow for ~1 mm beyond the pin ends, not only in the
pin's own expansion room.

`plan(board)` finds, for each pad of a power net (class >= WIDE x Default, >= 2 pads, no zone)
whose centre cannot hold a disk of the class width clear of foreign copper, the shortest straight
run (<= MAX_LEN) from the pad centre to a point E where it can, in DIRS directions, and the widest
width (<= class, >= MIN_SHARE x the pad's narrower side) that clears the neighbours along that run. Clearances: the larger class clearance of the
two nets, at least the board minimum, plus MARGIN (custom .kicad_dru rules are not read: DRC
judges). Stubs planned earlier (wider classes first) and their end disks are obstacles for later
ones. Two users:

1. `write(src, dst, stubs)` (power_width_bench arm "stubs"): the stubs as locked tracks in a copy of
   the board, so Freerouting gets them as fixed wiring and starts its class-width route at E.
2. `fatten_dsn(tree, stubs)` (bridge option fat_pins, arm "fatpads"): in the DSN only, each such pin's
   padstack becomes the convex hull of pad + stub corridor (a landing polygon; only where that hull
   clears the neighbours, `hull_ok`: the fork splits non-convex pins and then lets other nets cross them), so the class-width search can end at
   E and the pin neck-down covers the run inside; KiCad's import keeps the real pads.
"""
from __future__ import annotations

import argparse
import json
import math
import shutil
import uuid as _uuid
from collections import Counter
from pathlib import Path

WIDE = 1.2          # a power net: class width >= WIDE x Default (power_width_bench's definition)
MARGIN = 0.01       # mm over the clearance
DIRS = 24           # candidate directions
STEP = 0.025        # mm along a direction
MAX_LEN = 2.5       # mm from the pad centre
MIN_SHARE = 0.9     # a stub is at least this share of min(pad's narrower side, class width) wide: no stub
                    # that is itself a neck below the pad


def _copper_layers(pad):
    return [l for l in pad.layers if l.endswith(".Cu")]


def _clearance(rules, a, b):
    from haslam.board.kicad_file import netclass_of
    ncs = rules.netclasses

    def cl(net):
        if not net:
            return 0.0
        name = netclass_of(rules, net)
        c = ncs.get(name)
        if c is not None and c.clearance is not None:
            return c.clearance
        vals = [ncs[n].clearance for n in name.split(",") if n in ncs and ncs[n].clearance is not None]
        return vals[0] if vals else 0.0
    return max(cl(a), cl(b), rules.clearance or 0.0) + MARGIN


def power_nets(board):
    """{net: class width} for nets whose class is >= WIDE x Default, with >= 2 pads and no zone."""
    from .width_human import class_width
    ncs = board.rules.netclasses
    w0 = ncs["Default"].track_width
    pads = Counter(p.net for f in board.footprints for p in f.pads if p.net)
    zoned = {z.net for z in board.zones if z.net}
    out = {}
    for net, n in pads.items():
        w = class_width(board, net) or w0
        if n >= 2 and w >= WIDE * w0 - 1e-9 and net not in zoned:
            out[net] = w
    return out


def plan(board, nets=None, min_share=MIN_SHARE, max_len=MAX_LEN, fallback_len=0.0):
    """[dict(net, ref, pad, layer, start, end, width, w_class, length, hull_ok, kind)] in board mm (see the
    module doc). With `fallback_len`, a pad that has no stub of at least `min_share` x its width within `max_len`
    gets the shortest run within `fallback_len` at any width down to the board minimum (kind "neck")."""
    from shapely import STRtree
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from .critical_recheck import pad_poly
    rules = board.rules
    nets = power_nets(board) if nets is None else nets
    wmin = max(rules.track_min or 0.0, 0.0)
    obst = {}           # layer -> [(geometry, net)]
    pads = []
    for f in board.footprints:
        for p in f.pads:
            for l in _copper_layers(p):
                try:
                    g = pad_poly(f, p, l)
                except Exception:   # noqa: BLE001 - an odd pad: no stub there, still an obstacle if it loads
                    continue
                if g is None or g.is_empty:
                    continue
                obst.setdefault(l, []).append((g, p.net))
                pads.append((f, p, l, g))
    for t in board.tracks:
        obst.setdefault(t.layer, []).append((LineString([t.start, t.end]).buffer(t.width / 2), t.net))
    for v in board.vias:
        for l in v.layers:
            obst.setdefault(l, []).append((Point(v.x, v.y).buffer(v.size / 2), v.net))
    outline = unary_union(board.outline) if board.outline else None
    edge = (rules.edge_clearance or 0.0) + MARGIN
    todo = []
    for f, p, l, g in pads:
        w = nets.get(p.net)
        if not w:
            continue
        todo.append((f, p, l, g, w))
    todo.sort(key=lambda x: (-x[4], x[0].ref, x[1].number, x[2]))
    out = []
    planned = {}        # layer -> [(geometry, net)] stubs and their end disks
    for f, p, l, g, w in todo:
        c = (p.x, p.y)
        items = [(geo, n) for geo, n in obst.get(l, []) + planned.get(l, []) if n != p.net]
        if not items:
            continue
        tree = STRtree([geo for geo, _ in items])
        clr = [_clearance(rules, p.net, n) for _, n in items]

        def fits(pt, r):
            q = Point(pt)
            for i in tree.query(q.buffer(r + 1.0)):
                if items[i][0].distance(q) < r + clr[i] - 1e-9:
                    return False
            if outline is not None and (not outline.contains(q) or outline.boundary.distance(q) < r + edge):
                return False
            return True
        if fits(c, w / 2):
            continue                     # the class width fits at the centre: no stub
        def search(floor, max_len):
            best = None
            for k in range(DIRS):
                a = 2 * math.pi * k / DIRS
                d = (math.cos(a), math.sin(a))
                for s in range(1, int(max_len / STEP + 1e-9) + 1):
                    L = s * STEP
                    e = (c[0] + d[0] * L, c[1] + d[1] * L)
                    if not fits(e, w / 2):
                        continue
                    seg = LineString([c, e])
                    ws = w
                    for i in tree.query(seg.buffer(w / 2 + 1.0)):
                        ws = min(ws, 2 * (items[i][0].distance(seg) - clr[i]))
                    ws = math.floor(ws * 1000 + 1e-6) / 1000
                    if ws >= floor - 1e-9 and ws > 0:
                        cand = (round(L / 0.05), -ws, k, e, ws, L)
                        if best is None or cand[:2] < best[:2]:
                            best = cand
                    break                    # the shortest fit in this direction (longer runs are no wider)
            return best
        best = search(max(wmin, min_share * min(min(p.size), w)), max_len)
        kind = "stub"
        if best is None and fallback_len:
            # no breakout at the pad's width: a short neck at whatever width clears (>= the board minimum), so
            # the neck stays this long instead of the fork's whole-connection retry
            best, kind = search(max(wmin, 1e-3), fallback_len), "neck"
        if best is None:
            continue
        _, _, _, e, ws, L = best
        seg = LineString([c, e]).buffer(ws / 2)
        # fatten_dsn's landing polygon is the convex hull of pad and corridor (the fork splits a non-convex
        # padstack into a core pin and auxiliary copper, and lets other nets through the pad: buck_tssop EN
        # over VIN's U1.3): usable only where that hull clears the neighbours too
        hull = unary_union([g, seg]).convex_hull
        hull_ok = all(items[i][0].distance(hull) >= clr[i] - 1e-9 for i in tree.query(hull.buffer(1.0)))
        out.append(dict(net=p.net, ref=f.ref, pad=p.number, layer=l, start=[round(c[0], 4), round(c[1], 4)],
                        end=[round(e[0], 4), round(e[1], 4)], width=ws, w_class=w, length=round(L, 3),
                        hull_ok=hull_ok, kind=kind))
        planned.setdefault(l, []).extend([(seg, p.net), (Point(e).buffer(w / 2), p.net)])
    return out


def write(src, dst, stubs):
    """A copy of board `src` at `dst` with `stubs` as locked tracks, the project files beside it under
    dst's name."""
    src, dst = Path(src), Path(dst)
    text = src.read_text(encoding="utf-8")
    body = []
    for s in stubs:
        u = _uuid.uuid5(_uuid.NAMESPACE_URL, f"haslam-stub:{s['ref']}:{s['pad']}:{s['layer']}")
        body.append(f'\t(segment\n\t\t(start {s["start"][0]:.4f} {s["start"][1]:.4f})\n'
                    f'\t\t(end {s["end"][0]:.4f} {s["end"][1]:.4f})\n\t\t(width {s["width"]:.4f})\n'
                    f'\t\t(locked yes)\n\t\t(layer "{s["layer"]}")\n\t\t(net "{s["net"]}")\n\t\t(uuid "{u}")\n\t)\n')
    i = text.rstrip().rfind(")")
    dst.write_text(text[:i] + "".join(body) + text[i:], encoding="utf-8")
    if src.resolve() != dst.resolve():
        for ext in ("kicad_pro", "kicad_dru"):
            p = src.with_suffix("." + ext)
            if p.exists():
                shutil.copy(p, dst.with_suffix("." + ext))
    return dst


def fatten_dsn(tree, stubs, info):
    """Give each stubbed pin (DSN pin of stub ref/pad) a padstack of its own whose shape on the stub's
    layer is the convex hull of the pad's polygon and the stub corridor (width = stub width), in place;
    stubs whose hull is not `hull_ok` are skipped. Pins of a
    shared image are moved to a per-component copy of the image. Returns a summary."""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    from . import specctra as S
    from .specctra import find, findall, fmt
    from .translate import _apply_affine, _inverse, dsn_pins
    if not stubs:
        return dict(fat_pins=0)
    lib, struct, place = find(tree, "library"), find(tree, "structure"), find(tree, "placement")
    dsn_l = [str(l[1]) for l in findall(struct, "layer")]
    cu = list(info.get("copper") or [])
    want = {(s["ref"], str(s["pad"])): s for s in stubs}
    stacks = {str(ps[1]): ps for ps in findall(lib, "padstack") if len(ps) > 1}
    images = {str(im[1]): im for im in findall(lib, "image") if len(im) > 1}
    # the image each component uses
    comp_img = {}
    for comp in findall(place, "component"):
        for pl in findall(comp, "place"):
            comp_img[str(pl[1])] = (str(comp[1]), comp, pl)
    done, skipped = 0, 0
    cloned = {}
    for ref, num, psn, side, m in dsn_pins(tree):
        s = want.get((ref, str(num)))
        if s is None or psn not in stacks:
            continue
        li = cu.index(s["layer"]) if s["layer"] in cu else None
        if li is None:
            skipped += 1
            continue
        if side == "back":
            li = len(cu) - 1 - li
        lname = dsn_l[li]
        ps = stacks[psn]
        shp = [sh for sh in findall(ps, "shape") if len(sh) > 1 and isinstance(sh[1], list) and str(sh[1][1]) == lname]
        if not shp:
            skipped += 1
            continue
        # the stub corridor (board mm) in the padstack frame (m: padstack DSN units -> board mm)
        corr = LineString([s["start"], s["end"]]).buffer(s["width"] / 2, quad_segs=4)
        corr = _apply_affine(corr, _inverse(m))
        node = shp[0][1]
        try:
            pad_g = _dsn_shape(node)
        except ValueError:
            skipped += 1
            continue
        if not s.get("hull_ok", True):
            skipped += 1
            continue
        fat = unary_union([pad_g, corr]).convex_hull
        if fat.geom_type != "Polygon":
            skipped += 1
            continue
        pts = list(fat.exterior.coords)
        if not Polygon(pts).exterior.is_ccw:
            pts = pts[::-1]
        flat = []
        for x, y in pts[:-1] + [pts[0]]:
            flat += [fmt(x), fmt(y)]
        new_ps = f"{psn}_haslamfat_{ref}_{num}"
        cp = json.loads(json.dumps(ps))
        cp[1] = S.Q(new_ps) if isinstance(ps[1], S.Q) else new_ps
        for sh in findall(cp, "shape"):
            if len(sh) > 1 and isinstance(sh[1], list) and str(sh[1][1]) == lname:
                sh[1] = ["polygon", lname, "0", *flat]
        lib.append(cp)
        # a per-component image copy holding the pin with the new padstack
        img_name, comp, pl = comp_img[ref]
        if ref not in cloned:
            im = json.loads(json.dumps(images[img_name]))
            nm = f"{img_name}::haslamfat_{ref}"
            im[1] = S.Q(nm) if isinstance(images[img_name][1], S.Q) else nm
            lib.append(im)
            comp.remove(pl)
            place.append(["component", im[1], pl])
            if len(comp) <= 2:
                place.remove(comp)
            cloned[ref] = im
        for pin in findall(cloned[ref], "pin"):
            if len(pin) > 2 and str(pin[1]) == psn and _pin_name(pin) == str(num):
                pin[1] = cp[1]
        done += 1
    return dict(fat_pins=done, fat_skipped=skipped)


def _pin_name(pin):
    # (pin PADSTACK [(rotate r)] NAME x y)
    rest = [t for t in pin[2:] if not isinstance(t, list)]
    return str(rest[0]) if rest else ""


def _dsn_shape(node):
    from shapely.geometry import LineString, Point, Polygon
    kind = node[0]
    v = [float(t) for t in node[2:] if not isinstance(t, list)]
    if kind == "polygon":
        g = Polygon(list(zip(v[1::2], v[2::2])))
        return g if g.is_valid else g.buffer(0)
    if kind == "circle":
        d = v[0]
        x, y = (v[1], v[2]) if len(v) >= 3 else (0.0, 0.0)
        return Point(x, y).buffer(d / 2, quad_segs=8)
    if kind == "rect":
        x1, y1, x2, y2 = v[:4]
        return Polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)])
    if kind == "path":
        w = v[0]
        return LineString(list(zip(v[1::2], v[2::2]))).buffer(w / 2, quad_segs=8)
    raise ValueError(kind)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--json")
    ap.add_argument("--min-share", type=float, default=MIN_SHARE)
    ap.add_argument("--max-len", type=float, default=MAX_LEN)
    ap.add_argument("--fallback-len", type=float, default=0.0,
                    help="pads with no stub: a neck run at any legal width up to this long (0: none)")
    a = ap.parse_args(argv)
    from haslam.board.kicad_file import load
    b = load(a.input, rules=True)
    st = plan(b, min_share=a.min_share, max_len=a.max_len, fallback_len=a.fallback_len)
    write(a.input, a.output, st)
    if a.json:
        Path(a.json).write_text(json.dumps(dict(stubs=st), indent=1) + "\n")
    print(f"pad_stubs: {len(st)} stubs on {len({s['net'] for s in st})} nets -> {a.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
