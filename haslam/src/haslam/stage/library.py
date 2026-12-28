# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-chip stage library: extraction, retrieval and mapping (PST11 of
docs/topics/architecture/power-stage-human-parity.md).

A template is a symbolic record of one human power stage (one commutation cell of haslam.circuit.structures), in
the anchor's frame: the anchor is the controller IC, else the high-side switch, and the frame is the anchor's
library frame (haslam.board.transform.to_local), so a template applies to any pose and side of the anchor. Layers
are relative: L1 is the anchor's side, Ln the far side.

    extract(board, cell) -> template      JSON-serialisable dict (schema below)
    match(board, cell, library_dir, exclude_projects=()) -> [template]   ranked, best first
    apply(template, board, cell) -> Applied   a dict {fp_uuid: (x, y, rot, side)} with .copper and .report

Template fields: `source` (board id, cell id, project key, DRC tier, content fingerprint), `controller` (part key,
value, pinout signature), `class`, `stackup` (copper layer count), `pins` (anchor pins: number, function, net role,
position), `members` (role, pose relative to the anchor, size, pads with net role, position and the anchor pin
each faces), `pours` (per relative layer and net role: coarse copper polygons in the anchor frame, from zone
outlines less higher-priority zones, plus tracks and pads), `under` (per member and layer: share of its courtyard
covered by each net role, e.g. ground under the inductor), `symmetry` (split input caps), `sw_area_mm2` (switch
node copper per layer), `vias` (stage-net vias relative to the nearest member pad of their net), `copper`
(suggested haslam.stage.copper.synthesize parameters), `context` (context(): the stackup in physical terms and the
operating point the stage was laid out for), `judged` (PST2 terms, filled by a judge; None here).

Net roles: vin, sw, gnd, vout, boot (the bootstrap capacitor's controller side), fb, en, nc, other. Member roles:
hf_cap (the loop's first capacitor), loop_cap (its other capacitors), input_cap, bulk_cap (input capacitors of
10 uF or more), rectifier (diode), low_side (switch), high_side (switch, when the anchor is a controller),
inductor, output_cap, bootstrap_cap, bootstrap_r, snubber.

Origins and variants. A template is `origin` "human" (extracted from a corpus board; the field absent means human)
or "synthesized" (synthesized(): a stage search's winner at a given operating point, with the search's `knobs`, its
copper parameters in `copper` under the search's knob names, the operating facts it was searched for in
`context.facts`, its judged terms, and `variant.won_at`: every operating point at which this same layout was the
judged winner). Synthesized templates live in LIB/synthesized/*.jsonl beside the human LIB/*.jsonl; match() reads
them only when asked (`origins`). Leave-project-out covers lineage: `source.lineage` lists every board whose layout
fed the template (the searched board, and the template a search was seeded from, recursively), and a template is
dropped when any of them is the target's project, board or near-duplicate. A chip's variants (variants()) are its
distinct layouts (layout_key()), each described by the operating points and stackups it stands for; spread() orders
candidates so a compute-bounded pool spans those points (round robin over the distinct points; no similarity
weights). Which one suits a target is the target's physics to decide (the caller quotes and judges them); regimes()
derives where the winner changes from cross-judged data, never from thresholds.

Pour polygons come from zone outlines, not fills (the board loader does not read fills): a coarse ownership map,
not copper to reproduce. Opt-in research code: nothing in haslam calls it. Library data stays local (no
hardware-specific layouts in the repo).
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

from haslam.board import transform

SCHEMA = "haslam-stage-template/1"
ORIGINS = ("human", "synthesized")
SYNTH_DIR = "synthesized"  # LIB/synthesized/<part>.jsonl: synthesized templates beside the human LIB/<part>.jsonl
WINDOW_MM = 3.0            # pour/via window: the members' courtyard hull grown by this
SIMPLIFY_MM = 0.2          # pour polygon simplification tolerance
NEARDUP_JACCARD = 0.75     # corpus near-duplicate threshold (docs/research/data/board-corpus.md)
MINHASH_K = 64
PINOUT_MIN_SIM = 0.6       # least pinout similarity for a match by pinout class
BULK_F = 10e-6

FB_FN = re.compile(r'^(V?FB\w*|VSENSE|VSNS|SENSE|FEEDBACK|VOS)$', re.I)
EN_FN = re.compile(r'^(EN\w*|SHDN\w*|~?SHDN|RUN|ON|CE|UVLO)$', re.I)
PART_RX = re.compile(r'([A-Z]{1,5}\d{3,6})')
MPN_FIELDS = ("MPN", "Manufacturer Part Number", "Manufacturer_Part_Number", "PartNumber", "Part Number", "MFN",
              "MFR_PN", "Mfr. Part #", "LCSC Part", "Part")


# ----------------------------------------------------------------------------------------------- frames
def _sgn(side):
    return transform.side_sign(side)


def rel_pose(anchor, x, y, rot, side):
    """A pose (x, y, rot, side) relative to the anchor footprint: (dx, dy, rel_rot, flip) in the anchor frame.
    Inverse of abs_pose (module docstring of haslam.board.transform for the conventions)."""
    dx, dy = transform.to_local(x, y, anchor.x, anchor.y, anchor.rot, anchor.side)
    rr = transform.norm_deg(_sgn(anchor.side) * (rot - anchor.rot))
    return dx, dy, rr, side != anchor.side


def abs_pose(ax, ay, arot, aside, dx, dy, rel_rot, flip):
    """Board pose of a member at (dx, dy, rel_rot, flip) relative to an anchor at (ax, ay, arot, aside)."""
    x, y = transform.to_board(dx, dy, ax, ay, arot, aside)
    side = ({"F": "B", "B": "F"}[aside]) if flip else aside
    return x, y, transform.norm_deg(arot + _sgn(aside) * rel_rot), side


def _rel_layer(layer, anchor_side, cu):
    """Board copper layer -> relative 'L<k>' (L1 = the anchor's side)."""
    if layer not in cu:
        return None
    k = cu.index(layer)
    return f"L{(k if anchor_side == 'F' else len(cu) - 1 - k) + 1}"


def _abs_layer(rel, anchor_side, cu):
    k = int(rel[1:]) - 1
    if k >= len(cu):
        return None
    return cu[k] if anchor_side == "F" else cu[len(cu) - 1 - k]


def _to_anchor_geom(g, anchor):
    from shapely import affinity
    # inverse of transform.affine(anchor pose): board -> anchor library frame
    m = transform.affine(anchor.x, anchor.y, anchor.rot, anchor.side)
    a, b, d, e, xo, yo = m
    det = a * e - b * d
    ia, ib, id_, ie = e / det, -b / det, -d / det, a / det
    return affinity.affine_transform(g, [ia, ib, id_, ie, -(ia * xo + ib * yo), -(id_ * xo + ie * yo)])


def _to_board_geom(g, ax, ay, arot, aside):
    from shapely import affinity
    return affinity.affine_transform(g, transform.affine(ax, ay, arot, aside))


def _rings(g):
    out = []
    for p in getattr(g, "geoms", [g]):
        if p.geom_type != "Polygon" or p.is_empty or p.area < 0.02:
            continue
        out.append([[[round(x, 2), round(y, 2)] for x, y in p.exterior.coords]]
                   + [[[round(x, 2), round(y, 2)] for x, y in r.coords] for r in p.interiors])
    return out


def rings_to_geom(rings):
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    return unary_union([Polygon(r[0], r[1:]) for r in rings]) if rings else None


# ----------------------------------------------------------------------------------------------- parts and roles
def part_key(fp, number=None) -> str | None:
    """Normalised part family of a footprint: the first 'letters + digits' token of its MPN fields or value
    (TPS5430DDAR -> TPS5430, AP63203WU-7 -> AP63203); None when neither reads as a part number. `number`: the part number
    that the operating facts state for it, which then decides alone, as one that is written into the board already does (haslam.intent.facts)."""
    number = number or fp.fields.get("facts.parts.mpn")
    texts = [str(number)] if number else [str(fp.fields.get(k) or "") for k in MPN_FIELDS] + [fp.value or ""]
    for t in texts:
        m = PART_RX.search(t.upper().replace(" ", ""))
        if m and not re.match(r'^(C|R|L|LCSC)\d', m.group(1)):
            return m.group(1)
    return None


def _farads(fp):
    from haslam.circuit import values as V
    try:
        return V.capacitance(fp.value)
    except Exception:  # noqa: BLE001
        return None


def _is_diode(fp):
    return fp.ref.upper().startswith("D") or "diode" in (fp.lib_id or "").lower()


def anchor_of(cell):
    return cell.get("controller") or (cell.get("switches") or {}).get("high")


def member_roles(board, cell):
    """[(role, fp_uuid)] of the stage members other than the anchor, in loop order."""
    by = {f.uuid: f for f in board.footprints}
    anc = anchor_of(cell)
    out, seen = [], {anc}

    def add(role, u):
        if u and u in by and u not in seen:
            seen.add(u)
            out.append((role, u))
    caps = list(cell.get("caps") or [])
    if caps:
        add("hf_cap", caps[0])
    for u in caps[1:]:
        add("loop_cap", u)
    for u in cell.get("input_caps") or []:
        f = _farads(by[u]) if u in by else None
        add("bulk_cap" if f and f >= BULK_F else "input_cap", u)
    sw = cell.get("switches") or {}
    if sw.get("high") and sw.get("high") != anc:
        add("high_side", sw["high"])
    for k in ("rectifier", "low"):
        u = sw.get(k)
        if u and u in by:
            add("rectifier" if _is_diode(by[u]) else "low_side", u)
    add("inductor", cell.get("inductor"))
    for u in cell.get("output_caps") or []:
        add("output_cap", u)
    add("bootstrap_cap", cell.get("bootstrap_cap"))
    add("bootstrap_r", cell.get("bootstrap_r"))
    for pair in cell.get("snubbers") or []:
        for u in (pair if isinstance(pair, (list, tuple)) else [pair]):
            add("snubber", u)
    return out


def net_roles(board, cell):
    """{net: role} for the stage nets (vin, sw, gnd, vout, boot)."""
    r = {}
    by = {f.uuid: f for f in board.footprints}
    for k, role in (("vout", "vout"), ("gnd", "gnd"), ("vin", "vin"), ("rail", "vin"), ("sw", "sw")):
        if cell.get(k) and cell[k] not in r:
            r[cell[k]] = role
    for n in cell.get("sw_nets") or []:
        r.setdefault(n, "sw")
    bc = by.get(cell.get("bootstrap_cap"))
    if bc:
        for p in bc.pads:
            if p.net and p.net not in r:
                r[p.net] = "boot"
    return r


def _pin_role(pad, roles):
    if pad.net in roles:
        return roles[pad.net]
    fn = (pad.pinfunction or "").strip()
    if not pad.net or "no_connect" in (pad.pintype or "") or pad.net.startswith("unconnected-"):
        return "nc"
    if FB_FN.match(fn):
        return "fb"
    if EN_FN.match(fn):
        return "en"
    return "other"


def _pads_merged(fp):
    """One entry per pad number (centroid of same-numbered pads, e.g. a thermal pad split into pieces)."""
    acc = {}
    for p in fp.pads:
        if p.kind == "np_thru_hole":
            continue
        a = acc.setdefault(p.number, [p, 0.0, 0.0, 0])
        a[1] += p.x
        a[2] += p.y
        a[3] += 1
    return [(p, sx / n, sy / n) for p, sx, sy, n in acc.values()]


def _pads_lib(fp):
    """As _pads_merged, in the footprint's library frame (independent of its current pose)."""
    acc = {}
    for p in fp.pads:
        if p.kind == "np_thru_hole":
            continue
        a = acc.setdefault(p.number, [p, 0.0, 0.0, 0])
        a[1] += p.lx
        a[2] += p.ly
        a[3] += 1
    return [(p, sx / n, sy / n) for p, sx, sy, n in acc.values()]


def pinout_signature(pins):
    """Canonical pinout signature of an anchor: net-role multiset and role pairs of consecutive pin numbers
    (a package's ring order). -> dict(roles={role: n}, pairs={'a|b': n}, n_pins)."""
    roles, pairs = {}, {}
    seq = sorted(pins, key=lambda p: (len(p["number"]), p["number"]))
    for p in seq:
        roles[p["role"]] = roles.get(p["role"], 0) + 1
    for a, b in zip(seq, seq[1:]):
        k = "|".join(sorted((a["role"], b["role"])))
        pairs[k] = pairs.get(k, 0) + 1
    return dict(roles=roles, pairs=pairs, n_pins=len(seq))


def _wjacc(a, b):
    ks = set(a) | set(b)
    if not ks:
        return 1.0
    return sum(min(a.get(k, 0), b.get(k, 0)) for k in ks) / sum(max(a.get(k, 0), b.get(k, 0)) for k in ks)


def pinout_similarity(s1, s2):
    """0..1: weighted Jaccard of the role multisets and of the consecutive-pin role pairs, times a pin-count
    agreement factor."""
    n = min(s1["n_pins"], s2["n_pins"]) / max(s1["n_pins"], s2["n_pins"], 1)
    return round((0.5 * _wjacc(s1["roles"], s2["roles"]) + 0.5 * _wjacc(s1["pairs"], s2["pairs"])) * (0.5 + 0.5 * n), 4)


def pinout_class(sig) -> str:
    return hashlib.blake2b(json.dumps([sig["n_pins"], sorted(sig["roles"].items()), sorted(sig["pairs"].items())])
                           .encode(), digest_size=6).hexdigest()


# ----------------------------------------------------------------------------------------------- fingerprints
def board_features(board):
    """The corpus near-duplicate feature set (docs/research/data/board-corpus.md#near-duplicate-removal):
    footprint library ids and values as multisets, net names as a set. Of the file: a part number that the facts wrote over it is not in it."""
    feats, cnt = set(), {}
    for fp in board.footprints:
        value = getattr(fp, "board_says", (fp.value,))[0]
        for k in (f"fp:{fp.lib_id}", f"v:{value}"):
            cnt[k] = cnt.get(k, 0) + 1
            feats.add(f"{k}#{cnt[k]}")
    feats |= {f"n:{n}" for n in board.nets if n}
    return feats


def minhash(feats, k=MINHASH_K):
    """Stable MinHash (blake2b, salted by index) of a feature set."""
    if not feats:
        return []
    hs = [int.from_bytes(hashlib.blake2b(f.encode(), digest_size=8).digest(), "little") for f in feats]
    out = []
    for i in range(k):
        a = (0x9E3779B97F4A7C15 * (2 * i + 1)) & 0xFFFFFFFFFFFFFFFF
        b_ = (0xC2B2AE3D27D4EB4F * (i + 7)) & 0xFFFFFFFFFFFFFFFF
        out.append(min(((a * h + b_) & 0xFFFFFFFFFFFFFFFF) >> 32 for h in hs))
    return out


def minhash_jaccard(a, b):
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x == y for x, y in zip(a, b)) / len(a)


def jaccard(a, b):
    return len(a & b) / max(len(a | b), 1)


# ----------------------------------------------------------------------------------------------- extract
def _court(fp, x=None, y=None, rot=None, side=None):
    """Courtyard (or body) of `fp` at a trial pose, else the convex hull of its pads there."""
    from shapely.geometry import Point
    from shapely.ops import unary_union
    c = transform.courtyard(fp, x, y, rot, side, which="extent")
    if c:
        return unary_union(list(c))
    x, y, rot, side = transform._pose(fp, x, y, rot, side)
    from haslam.place.legalize import pad_shape
    ps = []
    for p in fp.pads:
        if p.kind == "np_thru_hole":
            continue
        try:
            ps.append(transform.place_geom(pad_shape(p, None), x, y, rot, side))
        except Exception:  # noqa: BLE001
            continue
    return unary_union(ps).convex_hull if ps else Point(x, y).buffer(0.5)


def _local_size(fp):
    """Courtyard extent (w, h) in the footprint's own frame."""
    g = _to_anchor_geom(_court(fp), fp)
    x0, y0, x1, y1 = g.bounds
    return round(x1 - x0, 2), round(y1 - y0, 2)


def _layer_copper(board, layer, window, roles):
    """{role: geometry} of copper on `layer` inside `window`: zone outlines (higher priority first, less what is
    already taken and less other nets' pads and tracks), plus tracks and pads, by net role ('other' for nets
    outside the stage)."""
    from haslam.board.geom import track_line
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    clr = float(getattr(board.rules, "clearance", 0.2) or 0.2) if board.rules else 0.2
    items = {}      # net -> [geom] of tracks and pads
    for t in board.tracks:
        if t.layer != layer or not t.net:
            continue
        g = track_line(t).buffer(t.width / 2, cap_style=1)
        if g.intersects(window):
            items.setdefault(t.net, []).append(g)
    for fp in board.footprints:
        for p in fp.pads:
            if layer in (p.layers or []) and p.net:
                try:
                    g = pad_poly(fp, p, layer)
                except Exception:  # noqa: BLE001
                    continue
                if g.intersects(window):
                    items.setdefault(p.net, []).append(g)
    for n, d in (board.copper or {}).items():
        for g in d.get(layer, []):
            if g.intersects(window):
                items.setdefault(n, []).append(g)
    item_u = {n: unary_union(gs) for n, gs in items.items()}
    taken = None
    zones = sorted([z for z in board.zones if z.net and layer in (z.layers or []) and z.outline is not None],
                   key=lambda z: -int(z.priority or 0))
    per = {}
    for z in zones:
        g = z.outline.intersection(window)
        if g.is_empty:
            continue
        if taken is not None:
            g = g.difference(taken)
        foes = [gg.buffer(max(z.clearance or 0.0, clr)) for n, gg in item_u.items() if n != z.net]
        if foes:
            g = g.difference(unary_union(foes))
        taken = g if taken is None else taken.union(g)
        per.setdefault(z.net, []).append(g)
    for n, g in item_u.items():
        per.setdefault(n, []).append(g.intersection(window))
    out = {}
    for n, gs in per.items():
        role = roles.get(n, "other")
        out.setdefault(role, []).extend(gs)
    return {r: unary_union(gs) for r, gs in out.items()}


def extract(board, cell, source=None):
    """Template of `cell` on `board` (module docstring). `source`: provenance merged into template['source']
    (board_id, project, repo, collection, drc_tier, ...)."""
    from shapely.geometry import Point
    from shapely.ops import unary_union
    by = {f.uuid: f for f in board.footprints}
    anc = by.get(anchor_of(cell))
    if anc is None:
        raise ValueError(f"cell {cell.get('id')}: no anchor footprint")
    cu = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    roles = net_roles(board, cell)
    # anchor pins
    pins = []
    for p, x, y in _pads_merged(anc):
        lx, ly = transform.to_local(x, y, anc.x, anc.y, anc.rot, anc.side)
        pins.append(dict(number=p.number, fn=(p.pinfunction or ""), role=_pin_role(p, roles), x=round(lx, 3),
                         y=round(ly, 3)))
    sig = pinout_signature(pins)
    mr = member_roles(board, cell)
    members = []
    stage_fps = [anc] + [by[u] for _r, u in mr]
    for role, u in mr:
        fp = by[u]
        dx, dy, rr, flip = rel_pose(anc, fp.x, fp.y, fp.rot, fp.side)
        pads = []
        for p, x, y in _pads_merged(fp):
            lx, ly = transform.to_local(x, y, anc.x, anc.y, anc.rot, anc.side)
            nr = roles.get(p.net, "other" if p.net else "nc")
            # pin-level adjacency: the nearest anchor pin on the same net, else the nearest anchor pin
            same = [q for q in pins if q["role"] == nr and nr not in ("other", "nc")]
            cand = same or pins
            q = min(cand, key=lambda q: math.hypot(q["x"] - lx, q["y"] - ly)) if cand else None
            pads.append(dict(number=p.number, role=nr, x=round(lx, 3), y=round(ly, 3),
                             face=(dict(pin=q["number"], fn=q["fn"], role=q["role"], same_net=bool(same),
                                        dx=round(lx - q["x"], 3), dy=round(ly - q["y"], 3),
                                        d=round(math.hypot(lx - q["x"], ly - q["y"]), 3)) if q else None)))
        w, h = _local_size(fp)
        members.append(dict(role=role, ref=fp.ref, value=fp.value, lib_id=fp.lib_id, farads=_farads(fp)
                            if role.endswith("cap") else None, size=[w, h], n_pads=len(pads),
                            dx=round(dx, 3), dy=round(dy, 3), rot=round(rr, 2), flip=flip, pads=pads))
    hull = unary_union([_court(f) for f in stage_fps]).convex_hull
    window = hull.buffer(WINDOW_MM, join_style=2)
    # pours, SW area and the copper under each member, per relative layer
    pours, sw_area, under = {}, {}, {}
    member_courts = {m["ref"]: _court(by[u]) for (_r, u), m in zip(mr, members)}
    stage_copper_anchor_layer = None
    for L in cu:
        rl = _rel_layer(L, anc.side, cu)
        geo = _layer_copper(board, L, window, roles)
        pours[rl] = {r: _rings(_to_anchor_geom(g, anc).simplify(SIMPLIFY_MM)) for r, g in geo.items()
                     if not g.is_empty}
        sw_area[rl] = round(geo["sw"].area, 2) if "sw" in geo else 0.0
        for ref, c in member_courts.items():
            if c.area <= 0:
                continue
            fr = {r: round(g.intersection(c).area / c.area, 3) for r, g in geo.items()}
            under.setdefault(ref, {})[rl] = {r: v for r, v in fr.items() if v >= 0.01}
        if rl == "L1":
            stage_copper_anchor_layer = unary_union([g for r, g in geo.items() if r in ("vin", "sw", "gnd", "vout")]
                                                    or [Point(0, 0).buffer(0)])
    # vias of stage nets in the window, relative to the nearest member pad of their net
    vias = []
    for v in board.vias:
        if v.net not in roles or not window.contains(Point(v.x, v.y)):
            continue
        lx, ly = transform.to_local(v.x, v.y, anc.x, anc.y, anc.rot, anc.side)
        best = None
        for f in stage_fps:
            role_f = "anchor" if f is anc else next(m["role"] for m in members if m["ref"] == f.ref)
            for p, x, y in _pads_merged(f):
                if p.net == v.net:
                    d = math.hypot(x - v.x, y - v.y)
                    if best is None or d < best[0]:
                        best = (d, role_f, f.ref, p.number, x, y)
        rec = dict(role=roles[v.net], x=round(lx, 3), y=round(ly, 3), size=v.size, drill=v.drill)
        if best:
            px, py = transform.to_local(best[4], best[5], anc.x, anc.y, anc.rot, anc.side)
            rec["near"] = dict(member=best[1], ref=best[2], pad=best[3], dx=round(lx - px, 3), dy=round(ly - py, 3),
                               d=round(best[0], 3))
        vias.append(rec)
    # symmetry: two input-side capacitors mirrored about the anchor's x or y axis (1 mm)
    inc = [m for m in members if m["role"] in ("hf_cap", "loop_cap", "input_cap")]
    sym = dict(split_input=False, axis=None, pairs=[])
    for i in range(len(inc)):
        for j in range(i + 1, len(inc)):
            a, b_ = inc[i], inc[j]
            if abs(a["dx"] + b_["dx"]) < 1.0 and abs(a["dy"] - b_["dy"]) < 1.0 and abs(a["dx"]) > 0.5:
                sym["pairs"].append([a["ref"], b_["ref"], "y"])
            elif abs(a["dy"] + b_["dy"]) < 1.0 and abs(a["dx"] - b_["dx"]) < 1.0 and abs(a["dy"]) > 0.5:
                sym["pairs"].append([a["ref"], b_["ref"], "x"])
    if sym["pairs"]:
        sym.update(split_input=True, axis=sym["pairs"][0][2])
    # suggested copper parameters for haslam.stage.copper.synthesize
    margin = None
    if stage_copper_anchor_layer is not None and stage_copper_anchor_layer.area > 0:
        tot = stage_copper_anchor_layer.area
        for m_ in (0.5, 1.0, 1.5, 2.0, 2.5, 3.0):
            if stage_copper_anchor_layer.intersection(hull.buffer(m_, join_style=2)).area >= 0.9 * tot:
                margin = m_
                break
        margin = margin or WINDOW_MM
    near_g = [v for v in vias if v["role"] == "gnd" and hull.buffer(margin or 1.0).contains(
        Point(*transform.to_board(v["x"], v["y"], anc.x, anc.y, anc.rot, anc.side)))]
    sw_tracks = [t.width for t in board.tracks if t.net == cell.get("sw") and window.intersects(Point(t.start))]
    src = dict(board_id=None, cell_id=cell.get("id"), project=None, drc_tier=None)
    src.update(source or {})
    src.setdefault("fingerprint", minhash(board_features(board)))
    pk = part_key(anc) if cell.get("controller") else None
    return dict(
        schema=SCHEMA, source=src,
        controller=dict(part=pk or (f"discrete:{cell.get('class')}" if not cell.get("controller") else None),
                        ref=anc.ref, value=anc.value, lib_id=anc.lib_id, anchor="controller" if cell.get("controller")
                        else "high_side", pinout=sig, pinout_class=pinout_class(sig)),
        **{"class": cell.get("class")},
        integrated_switches=bool(cell.get("integrated_switches")),
        stackup=dict(n_copper=len(cu), source=getattr(board.stackup, "source", None),
                     thickness=getattr(board.stackup, "thickness", None)),
        anchor_side_layer="L1", pins=pins, members=members, pours=pours, under=under, symmetry=sym,
        sw_area_mm2=sw_area, vias=vias,
        copper=dict(margin=margin, n_vias=len(near_g), sw_width=round(min(sw_tracks), 3) if sw_tracks else None),
        excite={k: (cell.get("excite") or {}).get(k) for k in ("V", "I", "f_sw_Hz")},
        context=context(board, cell),
        judged=None)


def context(board, cell, facts=None):
    """The physical circumstances a stage was laid out for (what a template carries to another board): the stackup
    seen from the anchor's side (copper thickness per layer, L1 first; dielectric from L1 to the next copper, its
    reference plane; relative permittivity there) and the operating point (haslam.stage.cells._operating_point: the
    stage ledger's typical values, else the cell's excite estimate; `facts`: the haslam.intent operating facts a
    search was given, read as the ledger's intent source, as the search's evaluator read them)."""
    st = board.stackup
    by = {f.uuid: f for f in board.footprints}
    anc = by.get(anchor_of(cell))
    side = getattr(anc, "side", "F") if anc is not None else "F"
    cu_t, gaps, er = [], [], []
    if st is not None and st.copper:
        cu_t, gaps, er = list(st.cu_thickness or []), list(st.gaps or []), list(st.er or [])
        if side == "B":                                   # anchor-relative: L1 is the anchor's side
            cu_t, gaps, er = cu_t[::-1], gaps[::-1], er[::-1]
    from haslam.stage.cells import _operating_point
    try:
        op = _operating_point(board, cell, facts)
    except Exception:  # noqa: BLE001
        op = {}
    return dict(stackup=dict(n_copper=len(st.copper) if st is not None and st.copper else None,
                             source=getattr(st, "source", None), thickness_mm=getattr(st, "thickness", None),
                             cu_thickness_mm=cu_t, h_ref_mm=gaps[0] if gaps else None, er_ref=er[0] if er else None),
                operating={k: op.get(k) for k in ("V", "I", "f", "D", "V_out", "dI", "L_ind")})


def template_key(t):
    """File stem a template is stored under: its part key, else its pinout class."""
    p = (t.get("controller") or {}).get("part")
    return re.sub(r'[^A-Za-z0-9_.-]+', '_', p) if p else f"pinout-{t['controller']['pinout_class']}"


# ----------------------------------------------------------------------------------------------- match
_CACHE = {}


def load_library(library_dir):
    """All templates under `library_dir` (*.jsonl, and synthesized/*.jsonl), cached by the files' mtimes."""
    d = Path(library_dir)
    files = sorted(d.glob("*.jsonl")) + sorted((d / SYNTH_DIR).glob("*.jsonl"))
    key = (str(d), tuple((str(f), f.stat().st_mtime_ns) for f in files))
    if key not in _CACHE:
        out = []
        for f in files:
            with open(f) as fh:
                out += [json.loads(line) for line in fh if line.strip()]
        _CACHE.clear()
        _CACHE[key] = out
    return _CACHE[key]


def _query(board, cell, facts=None):
    from haslam.intent.facts import facts_of
    by = {f.uuid: f for f in board.footprints}
    anc = by.get(anchor_of(cell))
    roles = net_roles(board, cell)
    pins = [dict(number=p.number, role=_pin_role(p, roles)) for p, _x, _y in _pads_merged(anc)] if anc else []
    sig = pinout_signature(pins)
    said = ((facts_of(facts).get("parts") or {}).get(anc.ref) or {}) if anc is not None else {}
    return anc, (part_key(anc, said.get("mpn")) if anc is not None and cell.get("controller") else None), sig


def match(board, cell, library_dir, exclude_projects=(), *, exclude_boards=(), tiers=("board", "stage"),
          min_similarity=PINOUT_MIN_SIM, near_dup=NEARDUP_JACCARD, limit=None, origins=("human",), facts=None):
    """Templates for `cell` on `board`, best first: same part key first, then same class by pinout similarity
    (>= min_similarity). Leave-project-out over the whole lineage (lineage()): a template is dropped when any board
    whose layout fed it has its project in `exclude_projects`, is in `exclude_boards`, or is a near-duplicate of
    `board` (MinHash Jaccard >= near_dup). `origins`: which templates to read ("human", "synthesized"); `tiers` (the
    source board's DRC tier) applies to human templates (a synthesized one passed its search's DRC constraint).
    `facts`: the operating facts, whose part number for the anchor goes before the board's.
    Each returned template carries `_match` = dict(by, similarity, role_cover, same_layers, origin). The order is
    compatibility only, not suitability: a template from another stackup, current or voltage is ranked by the caller
    on the target's own physics."""
    anc, pk, sig = _query(board, cell, facts)
    fp_q = minhash(board_features(board))
    ex_p, ex_b = set(exclude_projects or ()), set(exclude_boards or ())
    roles_q = {}
    for r, _u in member_roles(board, cell):
        roles_q[r] = roles_q.get(r, 0) + 1
    n_cu = len(board.stackup.copper) if board.stackup else 2
    out = []
    for t in load_library(library_dir):
        s = t.get("source") or {}
        og = origin(t)
        if og not in origins or (og == "human" and s.get("drc_tier") not in tiers):
            continue
        lin = lineage(t)
        if any(x.get("project") in ex_p or x.get("board_id") in ex_b for x in lin):
            continue
        if near_dup and any(minhash_jaccard(fp_q, x.get("fingerprint") or []) >= near_dup for x in lin):
            continue
        if t.get("class") != cell.get("class"):
            continue
        sim = pinout_similarity(sig, t["controller"]["pinout"])
        if pk and t["controller"].get("part") == pk:
            by_ = "part"
        elif sim >= min_similarity:
            by_ = "pinout"
        else:
            continue
        roles_t = {}
        for m in t["members"]:
            roles_t[m["role"]] = roles_t.get(m["role"], 0) + 1
        cover = _wjacc(roles_q, roles_t)
        tt = dict(t)
        tt["_match"] = dict(by=by_, similarity=sim, role_cover=round(cover, 3),
                            same_layers=t["stackup"]["n_copper"] == n_cu, origin=og)
        out.append(tt)
    # compatibility order only (the same part, then the members it covers, then pinout similarity); which template
    # suits this board is the target's physics to decide (the caller quotes and judges them on the target)
    out.sort(key=lambda t: (t["_match"]["by"] != "part", -t["_match"]["role_cover"], -t["_match"]["similarity"],
                            t["source"].get("board_id") or "", t["source"].get("cell_id") or ""))
    return out[:limit] if limit else out


# ----------------------------------------------------------------------------------------------- variants
def origin(t):
    """"human" or "synthesized" (module docstring); a template without the field is human."""
    return t.get("origin") or "human"


def lineage(t):
    """Every board whose layout fed template `t`: [{board_id, project, fingerprint}], its source board first, then
    source.lineage (a synthesized template: the templates its search was seeded from, recursively)."""
    s = t.get("source") or {}
    out = [dict(board_id=s.get("board_id"), project=s.get("project"), fingerprint=s.get("fingerprint"))]
    return out + [dict(x) for x in s.get("lineage") or []]


def synthesized(board, cell, *, source, knobs, copper_keys=(), facts=None, facts_doc=None, judged=None,
                seeded_from=None, run=None):
    """Template of a search winner: extract() of the winning board (`board`, `cell`: the search's board with the
    winner's poses and synthesized copper) with `origin` "synthesized", the search's `knobs` (private keys dropped),
    `copper` = the extracted parameters overridden by the knobs named in `copper_keys` (the search's copper knobs,
    so a seed reproduces the synthesis settings rather than a measurement of them), `context` at the operating facts
    the search was given (`facts`, parsed; `facts_doc`: the facts document, kept in context.facts), `judged` (the
    evaluator's terms of the winning trial), `source.lineage` from `seeded_from` (the library template the winning
    layout came from, if any: its own lineage is inherited), `source.run` (where the trial is logged) and
    `variant.won_at` = [this point]. `source` needs board_id and project of the searched board."""
    t = extract(board, cell, source)
    t["origin"] = "synthesized"
    t["knobs"] = {k: v for k, v in (knobs or {}).items() if not str(k).startswith("_")}
    t["copper"] = dict(t["copper"], **{k: knobs[k] for k in copper_keys if k in (knobs or {})})
    t["context"] = context(board, cell, facts)
    t["context"]["facts"] = facts_doc
    t["judged"] = judged
    lin, seen = [], {(t["source"].get("board_id"), t["source"].get("project"))}
    for x in (lineage(seeded_from) if seeded_from else []):
        k = (x.get("board_id"), x.get("project"))
        if k not in seen:
            seen.add(k)
            lin.append(x)
    t["source"]["lineage"] = lin
    t["source"]["run"] = run
    t["variant"] = dict(won_at=[dict(point=(run or {}).get("point"), operating=t["context"]["operating"],
                                     stackup=t["context"]["stackup"], judged=judged)])
    return t


def _sig(x, n=3):
    """`x` to n significant figures: the key's representation of a measured value, not a tolerance."""
    if not isinstance(x, (int, float)) or isinstance(x, bool) or x == 0 or not math.isfinite(x):
        return x
    return round(x, n - 1 - int(math.floor(math.log10(abs(x)))))


OP_KEYS = ("V", "I", "f", "V_out", "L_ind")     # the independent operating values (D and dI follow from them)


def operating_key(operating, stackup=None):
    """Identity of an operating point and stackup (values to 3 significant figures; equality, no distance)."""
    op, st = operating or {}, stackup or {}
    return tuple(_sig(op.get(k)) for k in OP_KEYS) + (st.get("n_copper"), _sig(st.get("h_ref_mm")))


def points(t):
    """The (operating, stackup) points template `t` stands for: variant.won_at when synthesized, else its context."""
    w = (t.get("variant") or {}).get("won_at")
    if w:
        return [(x.get("operating"), x.get("stackup")) for x in w]
    c = t.get("context") or {}
    return [(c.get("operating"), c.get("stackup"))]


def layout_key(t):
    """Identity of a template's layout: its member poses in the anchor frame, its copper parameters and its stage
    vias, exactly as recorded (two searches that reach the same layout give the same key)."""
    mem = tuple(sorted((m["role"], m["dx"], m["dy"], m["rot"], bool(m["flip"])) for m in t.get("members") or []))
    cop = tuple(sorted((k, v) for k, v in (t.get("copper") or {}).items() if v is not None))
    via = tuple(sorted((v["role"], v["x"], v["y"]) for v in t.get("vias") or []))
    return hashlib.sha1(json.dumps([mem, cop, via], default=str).encode()).hexdigest()[:16]


def merge(templates):
    """Templates with the same chip and layout merged into one: the first record, its variant.won_at extended by the
    others' (a layout that wins at several operating points is one variant standing for all of them)."""
    out, by = [], {}
    for t in templates:
        k = (template_key(t), layout_key(t))
        if k in by:
            w = by[k].setdefault("variant", {}).setdefault("won_at", [])
            w += [x for x in (t.get("variant") or {}).get("won_at") or [] if x not in w]
            continue
        t = json.loads(json.dumps(t))
        by[k] = t
        out.append(t)
    return out


def variants(templates):
    """Per chip (template_key): its distinct layouts, each described by origin, source, the operating points and
    stackups it stands for and their judged terms: {chip: [dict(layout, origin, source, points=[...])]}."""
    out = {}
    for t in merge(templates):
        s = t.get("source") or {}
        pts = []
        for (op, st), w in zip(points(t), (t.get("variant") or {}).get("won_at") or [None] * len(points(t))):
            pts.append(dict(point=(w or {}).get("point"), operating=op, stackup=st,
                            judged=(w or {}).get("judged") if w else t.get("judged")))
        out.setdefault(template_key(t), []).append(dict(layout=layout_key(t), origin=origin(t),
                                                        source="{}:{}".format(s.get("board_id"), s.get("cell_id")),
                                                        project=s.get("project"), points=pts))
    return out


def spread(templates):
    """`templates` (compatibility order) reordered so that any prefix spans the operating space they cover: round
    robin over the distinct (operating point, stackup) groups (operating_key; groups in order of first appearance),
    each turn taking a group's next template in compatibility order; a template standing for several points is
    listed once, a layout already listed (layout_key) is dropped. No distances or weights: a compute bound k on the
    result takes one candidate from each of the first k groups before a second from any."""
    groups, order = {}, []
    for i, t in enumerate(templates):
        for op, st in points(t):
            k = operating_key(op, st)
            if k not in groups:
                groups[k] = []
                order.append(k)
            if i not in groups[k]:
                groups[k].append(i)
    out, taken, layouts = [], set(), set()
    while any(groups[k] for k in order):
        for k in order:
            g = groups[k]
            while g:
                i = g.pop(0)
                if i in taken:
                    continue
                taken.add(i)
                lk = layout_key(templates[i])
                if lk in layouts:
                    continue
                layouts.add(lk)
                out.append(templates[i])
                break
    return out


def retrieve(board, cell, library_dir, exclude_projects=(), *, limit=None, **kw):
    """match() in spread() order: the candidates a search quotes on `board` (the first `limit`, a compute bound)."""
    got = spread(match(board, cell, library_dir, exclude_projects, **kw))
    return got[:limit] if limit else got


def regimes(cross):
    """Operating regimes from cross-judged data: `cross` = [dict(layout, point, cost_W, feasible)] (every layout
    judged by the same evaluator at the points where it was re-judged). Returns (winner, regions): winner = {point:
    the feasible layout of least cost_W there, else None}; regions = {layout: [points it wins]}. A regime is where a
    layout wins; its boundary is where the winner changes, read from the data."""
    best = {}
    for r in cross:
        p = r["point"]
        best.setdefault(p, None)
        if not r.get("feasible", True) or r.get("cost_W") is None:
            continue
        if best[p] is None or r["cost_W"] < best[p][1]:
            best[p] = (r["layout"], r["cost_W"])
    winner = {p: (b[0] if b else None) for p, b in best.items()}
    regions = {}
    for p, lay in winner.items():
        if lay is not None:
            regions.setdefault(lay, []).append(p)
    return winner, regions


# ----------------------------------------------------------------------------------------------- apply
class Applied(dict):
    """apply()'s result: {fp_uuid: (x, y, rot, side)} for the mapped members, with `.copper` (suggested
    synthesize parameters) and `.report` (role mapping, collisions, unplaced members)."""

    def __init__(self, poses, copper, report):
        super().__init__(poses)
        self.copper = copper
        self.report = report

    def to_json(self):
        return dict(poses={k: list(v) for k, v in self.items()}, copper=self.copper, report=self.report)


def _pair_members(t_members, q_members, by):
    """Pair template members with this board's members, role by role: in order, the closer footprint size first."""
    pairs, unplaced = [], []
    for role in dict.fromkeys([r for r, _u in q_members]):
        qs = [u for r, u in q_members if r == role]
        ts = [m for m in t_members if m["role"] == role]
        free = list(ts)
        for u in qs:
            if not free:
                unplaced.append((role, u))
                continue
            w, h = _local_size(by[u])
            m = min(free, key=lambda m: (abs(m["size"][0] * m["size"][1] - w * h), free.index(m)))
            free.remove(m)
            pairs.append((role, u, m))
    return pairs, unplaced


def _targets(m, pins_q):
    """Board-independent pad targets of template member `m` in the query anchor's frame: each pad at the same
    offset from the query anchor pin of the same number (same part) or role (pinout class) as in the template,
    else at its template position."""
    out = {}
    by_num = {p["number"]: p for p in pins_q}
    for p in m["pads"]:
        f = p.get("face")
        q = None
        if f:
            q = by_num.get(f["pin"]) if by_num.get(f["pin"], {}).get("role") == f["role"] else None
            if q is None and f["role"] not in ("other", "nc"):
                cand = [x for x in pins_q if x["role"] == f["role"]]
                q = min(cand, key=lambda x: math.hypot(x["x"] - p["x"] + f["dx"], x["y"] - p["y"] + f["dy"])) \
                    if cand else None
        out.setdefault(p["role"], []).append((q["x"] + f["dx"], q["y"] + f["dy"]) if q else (p["x"], p["y"]))
    return out


def _fit(fp, m, targets, anc_pose):
    """Pose of `fp` that best puts its pads on the template pads of the same net role: rotations 0/90/180/270
    plus the template's own, the template's side; translation by least squares. -> (x, y, rot, side, rms)."""
    ax, ay, arot, aside = anc_pose
    flip = m["flip"]
    side = ({"F": "B", "B": "F"}[aside]) if flip else aside
    pads = _pads_lib(fp)
    best = None
    rots = list(dict.fromkeys([m["rot"]] + [(m["rot"] + k) % 360 for k in (90, 180, 270)]))
    for rr in rots:
        rot = transform.norm_deg(arot + _sgn(aside) * rr)
        # pads of fp at pose (0, 0, rot, side), in the anchor frame (rotation only)
        pts, tgs = [], []
        for p, x, y in pads:
            lx, ly = x, y
            bx, by_ = transform.to_board(lx, ly, 0.0, 0.0, rot, side)
            u, v = transform.to_local(bx + ax, by_ + ay, ax, ay, arot, aside)
            pts.append((u, v, p))
        # assign template targets by role, nearest-in-order
        used = {}
        for u, v, p in pts:
            role = p.net
            tl = targets.get(role) or []
            k = used.get(role, 0)
            if k < len(tl):
                tgs.append((u, v, tl[k][0], tl[k][1]))
                used[role] = k + 1
        if not tgs:
            tgs = [(sum(u for u, _v, _p in pts) / max(len(pts), 1), sum(v for _u, v, _p in pts) / max(len(pts), 1),
                    m["dx"], m["dy"])]
        dx = sum(t[2] - t[0] for t in tgs) / len(tgs)
        dy = sum(t[3] - t[1] for t in tgs) / len(tgs)
        rms = math.sqrt(sum((t[0] + dx - t[2]) ** 2 + (t[1] + dy - t[3]) ** 2 for t in tgs) / len(tgs))
        cost = rms + (0.0 if rr == m["rot"] else 1e-3)
        if best is None or cost < best[0]:
            # origin of fp at (dx, dy) in the anchor frame (pads were computed for origin at the anchor)
            x, y = transform.to_board(dx, dy, ax, ay, arot, aside)
            best = (cost, x, y, rot, side, rms, len(tgs))
    _c, x, y, rot, side, rms, n = best
    return round(x, 4), round(y, 4), rot, side, round(rms, 3), n


def apply(template, board, cell, *, legalize=True, step=0.25, max_shift=2.0):
    """Map `template` onto `cell` of `board` (module docstring). The anchor stays where it is; each member of this
    board is paired with a template member of the same role and posed so its pads sit where the template's pads
    of the same net role sit relative to the anchor's pins. legalize: a member whose courtyard overlaps another
    part's courtyard (same side), another mapped member or leaves the board outline is shifted by the smallest
    grid offset (`step`, up to `max_shift` mm) that clears it, else left out of the mapping; every collision is
    reported in .report['collisions'] with its resolution."""
    from shapely.ops import unary_union
    by = {f.uuid: f for f in board.footprints}
    anc = by[anchor_of(cell)]
    anc_pose = (anc.x, anc.y, anc.rot, anc.side)
    roles = net_roles(board, cell)
    pins_q = []
    for p, x, y in _pads_merged(anc):
        lx, ly = transform.to_local(x, y, anc.x, anc.y, anc.rot, anc.side)
        pins_q.append(dict(number=p.number, role=_pin_role(p, roles), x=lx, y=ly))
    qm = member_roles(board, cell)
    pairs, unplaced = _pair_members(template["members"], qm, by)
    poses, mapping = {}, []
    for role, u, m in pairs:
        fp = by[u]
        tg = _targets(m, pins_q)
        # the fitter keys targets by this board's net names: translate template net roles to them
        inv = {}
        for n, r in roles.items():
            inv.setdefault(r, n)
        tg_n = {}
        for r, pts in tg.items():
            n = inv.get(r)
            if n is not None:
                tg_n.setdefault(n, []).extend(pts)
        x, y, rot, side, rms, n = _fit(fp, m, tg_n, anc_pose)
        poses[u] = (x, y, rot, side)
        mapping.append(dict(role=role, uuid=u, ref=fp.ref, template_ref=m["ref"], fit_rms_mm=rms, fit_pads=n))
    collisions = []
    outline = unary_union(board.outline) if board.outline else None
    inner = outline      # courtyards stay inside the outline (copper edge clearance is the copper's, checked by DRC)
    moved = set(poses)
    fixed = {f.uuid: (_court(f), f.side) for f in board.footprints if f.uuid not in moved and f.on_board}
    placed = {}
    for rec in mapping:
        u = rec["uuid"]
        fp = by[u]
        x, y, rot, side = poses[u]

        def hits(xx, yy):
            g = _court(fp, xx, yy, rot, side)
            h = [by[k].ref for k, (c, s) in fixed.items() if s == side and c.area > 0 and g.intersection(c).area > 1e-3]
            h += [by[k].ref for k, (c, s) in placed.items() if s == side and g.intersection(c).area > 1e-3]
            if inner is not None and not inner.buffer(1e-3).contains(g):
                h.append("outline")
            return h, g
        h, g = hits(x, y)
        if h:
            res = dict(role=rec["role"], ref=fp.ref, collides_with=h)
            done = False
            if legalize:
                k = int(round(max_shift / step))
                offs = sorted({(i * step, j * step) for i in range(-k, k + 1) for j in range(-k, k + 1)
                               if 0 < math.hypot(i, j) * step <= max_shift}, key=lambda o: (math.hypot(*o), o))
                for ox, oy in offs:
                    h2, g2 = hits(x + ox, y + oy)
                    if not h2:
                        poses[u] = (round(x + ox, 4), round(y + oy, 4), rot, side)
                        g = g2
                        res["resolved"] = dict(shift_mm=[ox, oy])
                        done = True
                        break
                if not done:
                    res["resolved"] = "skipped"
                    poses.pop(u)
                    rec["skipped"] = True
            else:
                res["resolved"] = None
            collisions.append(res)
            if legalize and not done:
                fixed[u] = (_court(fp), fp.side)
                continue
        placed[u] = (g, side)
    tc = template.get("copper") or {}
    copper = {k: v for k, v in tc.items() if v is not None}
    report = dict(template=dict(board_id=template["source"].get("board_id"), cell_id=template["source"].get("cell_id"),
                                project=template["source"].get("project"), part=template["controller"].get("part")),
                  mapped=mapping, unplaced=[dict(role=r, ref=by[u].ref) for r, u in unplaced],
                  template_unused=len(template["members"]) - len(pairs), collisions=collisions,
                  n_collisions=len(collisions), n_skipped=sum(1 for c in collisions if c.get("resolved") == "skipped"),
                  pours=template.get("pours"), symmetry=template.get("symmetry"))
    return Applied(poses, copper, report)
