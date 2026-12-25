# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve a board.json whose mechanical items are anchored to edges into absolute KiCad coordinates.

Absolute coordinates tie every connector, hole and keepout to one outline, so changing the board size meant
recomputing them by hand (obd-solar FRICTION.md #40). With anchors the same board.json serves any outline, which the
size search (size_search.py) relies on. Absolute entries still work unchanged.

  "outline": [W, H]
  "holes": {"inset": 3.5}                                   # one hole per corner, 3.5 mm in from both edges
           or [[x, y], ...] / [{"corner": "nw", "inset": 3.5}, ...]
  "fixed": {"J1": {"edge": "west", "along": 0.3, "inset": 5.2, "rot": 90}}
           edge north|south|east|west; along: fraction of that edge (0 = its first corner: north/south from x = 0,
           east/west from y = 0), "along_mm" (mm from the first corner) or "along_end_mm" (mm from the second);
           inset: mm from the edge to the footprint origin; or absolute x/y. An entry with both keeps the anchor.
           haslamsynth.boardgeom writes the anchor of a d.place.fixed part that sits on an edge (edge_anchor)
           "face": "west" instead of "rot": the way the connector's mating face / wire entry points; sch_to_board.py
           computes rot from the footprint (face_from_gaps; "face_at_rot0" states it when the footprint does not
           show it) and refuses when it cannot tell (obd-solar FRICTION.md #23)
  "seed_area": {"margin": 8}                                # or [x0, y0, x1, y1]
  "keepouts": [{"edge": "east", "depth": 6, "from": 0.4, "to": 0.6, ...}] or [{"rect": [...]}]
              "layers": "all" (every copper layer of the board) or a list of layer names
  "layers": 4                                               # copper layers (even, 2..32; default 2)
  "stackup": {...}                                          # overrides of the fab's stackup (`stackup`)
  "layer_types": {"In1.Cu": "power"}                        # KiCad layer types of inner layers (`layer_types`)
Lengths in mm, y down, origin at the outline's top-left corner.

Stackup. A board gets its fab's standard stackup for its layer count (`stackup`): JLCPCB's 2-layer 1.6 mm FR-4
(JLC_2L) or 4-layer JLC04161H-7628 (JLC_4L); "stackup" in board.json overrides it key by key. `stackup_text`
writes it as the board file's (stackup ...) block, which haslam.board.kicad_file.load reads back (copper order,
thicknesses, dielectric gaps and er per gap).
"""
from __future__ import annotations

import copy
import re

CORNERS = {"nw": (0, 0), "ne": (1, 0), "sw": (0, 1), "se": (1, 1)}


def _place(edge, along, inset, W, H, along_mm=None, along_end_mm=None):
    if along_end_mm is not None:
        along_mm = (W if edge in ("north", "south") else H) - along_end_mm
    if edge in ("north", "south"):
        x = along_mm if along_mm is not None else along * W
        y = inset if edge == "north" else H - inset
    elif edge in ("west", "east"):
        y = along_mm if along_mm is not None else along * H
        x = inset if edge == "west" else W - inset
    else:
        raise ValueError(f"edge must be north/south/east/west, not {edge!r}")
    return round(x, 4), round(y, 4)


def resolve(spec, outline=None):
    """A copy of spec with every anchor turned into absolute x/y for `outline` (default spec["outline"]), "layers"
    set (default 2) and keep-out layers "all" made the board's copper layers. Raises ValueError for a layer count
    KiCad cannot make or a zone, keep-out or layer type on a copper layer the board does not have."""
    s = copy.deepcopy(spec)
    if outline:
        s["outline"] = list(outline)
    W, H = s["outline"]
    n = s["layers"] = int(s.get("layers", 2))
    cu = copper_layers(n)
    for z in s.get("zones", []):
        if z["layer"] not in cu:
            raise ValueError(f"zone {z.get('name') or z['net']}: layer {z['layer']} is not one of the board's {cu}")
    for k in s.get("keepouts", []):
        if k.get("layers", "all") == "all":
            k["layers"] = list(cu)
        bad = [L for L in k["layers"] if L.endswith(".Cu") and L not in cu]
        if bad:
            raise ValueError(f"keep-out {k.get('name') or k.get('rect')}: layers {bad} are not on a {n}-layer board")
    layer_types(s)
    holes = s.get("holes", [])
    if isinstance(holes, dict):
        holes = [{"corner": c, "inset": holes["inset"]} for c in ("nw", "ne", "sw", "se")]
    out = []
    for h in holes:
        if isinstance(h, dict):
            fx, fy = CORNERS[h["corner"]]
            i = h["inset"]
            out.append([round(W - i if fx else i, 4), round(H - i if fy else i, 4)])
        else:
            out.append(list(h))
    s["holes"] = out
    for ref, f in s.get("fixed", {}).items():
        if "edge" in f:
            f["x"], f["y"] = _place(f["edge"], f.get("along", 0.5), f.get("inset", 0.0), W, H, f.get("along_mm"),
                                      f.get("along_end_mm"))
    sa = s.get("seed_area")
    if isinstance(sa, dict):
        m = sa.get("margin", 2)
        s["seed_area"] = [m, m, W - m, H - m]
    for k in s.get("keepouts", []):
        if "edge" in k and "rect" not in k:
            e, d, a, b = k["edge"], k["depth"], k.get("from", 0.0), k.get("to", 1.0)
            k["rect"] = {"north": [a * W, 0, b * W, d], "south": [a * W, H - d, b * W, H],
                         "west": [0, a * H, d, b * H], "east": [W - d, a * H, W, b * H]}[e]
    return s


# ------------------------------------------------------------------------------------------- connector facing
# directions as KiCad angles: KiCad's rotation is counter-clockwise as seen on screen (y down), so a footprint whose
# face points DIRS[d0] at rot 0 points DIRS[d0] + rot at rot
DIRS = {"east": 0, "north": 90, "west": 180, "south": 270}


def face_from_gaps(gaps, min_ratio=1.15, min_diff=0.5):
    """The side a connector's mating face / wire entry points to at rot 0, from the gap (mm) between its pads' box
    and its courtyard on each side ({"north": .., "south": .., "east": .., "west": ..}): the body overhangs the pins
    toward the face (a USB receptacle's shell, a terminal block's wire entry). None when no side stands out (largest
    gap below min_ratio x the next one, or less than min_diff mm more): a pin header shows no face."""
    order = sorted(gaps.items(), key=lambda kv: -kv[1])
    (d, g), (_, g2) = order[0], order[1]
    return d if g >= min_ratio * g2 and g - g2 >= min_diff else None


def rot_for_face(face_at_rot0, face):
    """The rotation (degrees, 0..360) that turns a footprint facing face_at_rot0 at rot 0 to face `face`."""
    return (DIRS[face] - DIRS[face_at_rot0]) % 360


def facing(face_at_rot0, rot):
    """The direction a footprint facing face_at_rot0 at rot 0 faces at `rot` (multiples of 90), else None."""
    a = (DIRS[face_at_rot0] + rot) % 360
    return next((d for d, v in DIRS.items() if abs(a - v) < 1e-6), None)


EDGE_TOL_MM = 1.0         # haslam's on_edge tolerance (haslam.place.edge_check.EDGE_TOL): courtyard to board edge
EDGE_TEXT = re.compile(r"\s*(pcb|board)\s+edges?\s*", re.I)


def edge_mark(texts, lines, pads):
    """The board edge a footprint's own drawing shows, (side at rot 0, coordinate mm), or None. KiCad's libraries draw
    it for parts made to sit there: one straight line on Dwgs.User beside a "PCB Edge" text. texts: the footprint's
    texts; lines: its Dwgs.User segments [(x0, y0, x1, y1)]; pads: [(x, y)]. None unless exactly one line fits."""
    if not pads or not any(EDGE_TEXT.fullmatch(t or "") for t in texts):
        return None
    hv = [ln for ln in lines if abs(ln[0] - ln[2]) < 1e-6 or abs(ln[1] - ln[3]) < 1e-6]
    if len(hv) != 1:
        return None
    x0, y0, x1, y1 = hv[0]
    k = 1 if abs(y0 - y1) < 1e-6 else 0                   # a horizontal line is a north or south edge
    at, mid = (y0 if k else x0), sum(p[k] for p in pads) / len(pads)
    return ((("west", "east"), ("north", "south"))[k][at > mid], at) if abs(at - mid) > 1e-6 else None


def edge_gaps(box, W, H):
    """{side: mm from a box (x0, y0, x1, y1) to that side of the outline}; negative past the edge."""
    return {"west": box[0], "north": box[1], "east": W - box[2], "south": H - box[3]}


def edge_anchor(x, y, box, W, H, faces=None, connector=False):
    """The edge a part fixed at (x, y) sits on, as board.json keys (edge, inset, along...), or {}: its courtyard `box`
    is within EDGE_TOL_MM of that edge or past it, and the part belongs there: it faces that edge (`faces`: from the
    footprint), it hangs over the edge, or it is a connector. A part in a corner keeps
    its distance from both edges; any other keeps its share of the edge's length."""
    gaps = edge_gaps(box, W, H)
    at = sorted((s for s, g in gaps.items() if g <= EDGE_TOL_MM), key=gaps.get)
    if faces in at:
        at.sort(key=lambda s: s != faces)
    elif not connector:
        at = at if at and gaps[at[0]] < 0 else []
    if not at:
        return {}
    e = at[0]
    out = {"edge": e, "inset": round({"west": x, "north": y, "east": W - x, "south": H - y}[e], 4)}
    v, L, ends = (x, W, ("west", "east")) if e in ("north", "south") else (y, H, ("north", "south"))
    if ends[0] in at:
        out["along_mm"] = v
    elif ends[1] in at:
        out["along_end_mm"] = round(L - v, 4)
    else:
        out["along"] = v / L
    return out


# ------------------------------------------------------------------------------------------- layers and stackup
def copper_layers(n):
    """KiCad's copper layer names of an n-layer board, top to bottom."""
    if n < 2 or n > 32 or n % 2:
        raise ValueError(f"layers must be an even number from 2 to 32, not {n}")
    return ["F.Cu"] + [f"In{i}.Cu" for i in range(1, n - 1)] + ["B.Cu"]


KICAD_LAYER_TYPES = ("signal", "power", "mixed", "jumper")


def layer_types(spec):
    """{inner layer: KiCad layer type} of a resolved spec: board.json "layer_types", else "power" for an inner
    layer poured whole by one net (a zone without "rect"), else "signal". Outer layers stay KiCad's "signal"."""
    cu = copper_layers(int(spec.get("layers", 2)))
    given = dict(spec.get("layer_types") or {})
    for L, t in given.items():
        if L not in cu[1:-1]:
            raise ValueError(f"layer_types: {L} is not an inner layer of a {len(cu)}-layer board")
        if t not in KICAD_LAYER_TYPES:
            raise ValueError(f"layer_types: {L} type {t!r} is not one of {KICAD_LAYER_TYPES}")
    whole = {z["layer"] for z in spec.get("zones", []) if "rect" not in z}
    return {L: given.get(L, "power" if L in whole else "signal") for L in cu[1:-1]}


# JLCPCB's standard 2-layer FR-4 board (jlcpcb.com/capabilities/pcb-capabilities: 1.6 mm, 1 oz outer copper, FR-4
# dielectric constant 4.5 on 2 layers). JLC publishes no 2-layer core thickness: it is the rest of the finished
# 1.6 mm after the copper and a 10 um mask per side; the loss tangent is FR-4's usual 0.02 (assumed, unpublished)
JLC_2L = dict(thickness_mm=1.6, copper_mm=0.035, mask_mm=0.01, er=4.5, loss_tangent=0.02, material="FR4",
              finish="HAL lead-free", source="JLCPCB standard 2-layer FR-4 (core derived from the 1.6 mm total)")

# JLCPCB's default 4-layer 1.6 mm stackup JLC04161H-7628 (jlcpcb.com/impedance, read 2026-12): 1 oz outer copper
# (0.035 mm), 7628x1 prepreg 0.2104 mm, 0.5 oz inner copper (JLC: 15.2 um, not the nominal 17.5), core 1.065 mm
# "with copper" (so 1.065 - 2 x 0.0152 = 1.0346 mm of dielectric). er: 7628 prepreg 4.4 (JLC's impedance guide), core
# 4.6 (the impedance page's FR-4 core figure; JLC's per-core tables give 4.38 for this core, the sources disagree).
# Mask 10 um per side and loss tangent 0.02 are assumed as on JLC_2L. Copper sums to about 1.58 mm (JLC: 1.6 nominal).
JLC_4L = dict(copper_mm=0.035, inner_copper_mm=0.0152, mask_mm=0.01, loss_tangent=0.02, finish="HAL lead-free",
              dielectrics=[dict(type="prepreg", thickness_mm=0.2104, er=4.4, material="7628"),
                           dict(type="core", thickness_mm=1.0346, er=4.6, material="FR4"),
                           dict(type="prepreg", thickness_mm=0.2104, er=4.4, material="7628")],
              source="JLCPCB JLC04161H-7628 4-layer 1.6 mm (7628 prepreg, 1.065 mm core with 0.5 oz inner copper)")

FAB_STACKUPS = {2: JLC_2L, 4: JLC_4L}


def stackup(spec):
    """The stackup of a (resolved) spec: the fab default for its layer count, board.json "stackup" key by key on top.

    2 layers: JLC_2L's keys (thickness_mm, copper_mm, mask_mm, er, ...); the core is what the thickness leaves.
    4+ layers: copper_mm (outer, mm), inner_copper_mm, or "copper": [mm per layer, top to bottom]; "dielectrics":
    [{type prepreg|core, thickness_mm, er, material[, loss_tangent]}] one per gap; "thickness_mm" scales the core(s)
    to that finished thickness. A layer count without a fab default needs "dielectrics"."""
    n = int(spec.get("layers", 2))
    over = dict(spec.get("stackup") or {})
    if n == 2:
        return {**JLC_2L, **over, "layers": 2}
    base = FAB_STACKUPS.get(n)
    if base is None and "dielectrics" not in over:
        raise ValueError(f"no fab stackup known for {n} layers: give board.json \"stackup\": {{\"dielectrics\": [...]}}")
    st = {**(base or JLC_4L), **over, "layers": n}
    if "dielectrics" in over or base is None:
        st["source"] = over.get("source", "board.json stackup")
    cu = st.get("copper") or [st["copper_mm"]] + [st["inner_copper_mm"]] * (n - 2) + [st["copper_mm"]]
    if len(cu) != n:
        raise ValueError(f"stackup copper lists {len(cu)} layers for a {n}-layer board")
    diel = [dict(d) for d in st["dielectrics"]]
    if len(diel) != n - 1:
        raise ValueError(f"stackup has {len(diel)} dielectrics for a {n}-layer board (needs {n - 1})")
    if "thickness_mm" in over:            # finished thickness asked: the cores take up the difference
        cores = [d for d in diel if d["type"] == "core"] or diel
        rest = over["thickness_mm"] - sum(cu) - 2 * st["mask_mm"] - sum(d["thickness_mm"] for d in diel if d not in cores)
        tot = sum(d["thickness_mm"] for d in cores)
        if rest <= 0:
            raise ValueError(f"stackup: copper, mask and prepreg leave no core in {over['thickness_mm']} mm")
        for d in cores:
            d["thickness_mm"] = round(d["thickness_mm"] * rest / tot, 4)
    st["copper"], st["dielectrics"] = [float(c) for c in cu], diel
    st["thickness_mm"] = round(sum(cu) + sum(d["thickness_mm"] for d in diel) + 2 * st["mask_mm"], 4)
    return st


def stackup_text(st):
    """The board file's (stackup ...) block, KiCad 10 syntax (as KiCad's own demos write it), for `stackup(...)`."""
    t = lambda name, typ, extra="": f'\t\t\t(layer "{name}"\n\t\t\t\t(type "{typ}")\n{extra}\t\t\t)\n'
    th = lambda v: f"\t\t\t\t(thickness {v:g})\n"
    diel = lambda d, lt: (th(d["thickness_mm"]) + f'\t\t\t\t(material "{d["material"]}")\n'
                          f'\t\t\t\t(epsilon_r {d["er"]:g})\n\t\t\t\t(loss_tangent {d.get("loss_tangent", lt):g})\n')
    n = int(st.get("layers", 2))
    if n == 2:
        core = round(st["thickness_mm"] - 2 * st["copper_mm"] - 2 * st["mask_mm"], 4)
        if core <= 0:
            raise ValueError(f"stackup: copper and mask leave no core in {st['thickness_mm']} mm")
        cu, dl = [st["copper_mm"]] * 2, [dict(type="core", thickness_mm=core, er=st["er"], material=st["material"])]
    else:
        cu, dl = st["copper"], st["dielectrics"]
    names = copper_layers(n)
    body = (t("F.SilkS", "Top Silk Screen") + t("F.Paste", "Top Solder Paste")
            + t("F.Mask", "Top Solder Mask", th(st["mask_mm"])))
    for i, L in enumerate(names):
        body += t(L, "copper", th(cu[i]))
        if i < n - 1:
            body += t(f"dielectric {i + 1}", dl[i]["type"], diel(dl[i], st["loss_tangent"]))
    body += (t("B.Mask", "Bottom Solder Mask", th(st["mask_mm"])) + t("B.Paste", "Bottom Solder Paste")
             + t("B.SilkS", "Bottom Silk Screen"))
    return ("\t\t(stackup\n" + body
            + f'\t\t\t(copper_finish "{st["finish"]}")\n\t\t\t(dielectric_constraints no)\n\t\t)\n')
