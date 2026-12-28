# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure-Python reader for .kicad_pcb files: KiCad 10, tolerant of KiCad 6-9 (and 5).

    board = load("board.kicad_pcb")   # also reads board.kicad_pro and board.kicad_dru

No KiCad needed. Zone fills and embedded files are skipped unread (haslam.board.sexpr).

Format facts this relies on (checked against pcbnew 10, see haslam.board.pcbnew_io.verify):
- Footprint children are stored in the footprint's placed frame: board =
  (x, y) + R(rot) (u, v); for a back-side footprint (u, v) is already mirrored, so the
  library frame is (u, -v) with layers flipped.
- A pad's `(at u v a)` angle is absolute (footprint angle included).
- Zones inside footprints are stored in board coordinates.
- Boards stamped above 20241229 (KiCad 10) name nets in place, `(net "GND")`, and have
  no net table; older boards use `(net 3 "GND")` in pads and `(net 3)` elsewhere.
- Locks: `(locked yes)` (KiCad 9+) or a bare `locked` atom (KiCad 6-8).

`on_board`: a footprint is on the board when its extent (courtyard, else body, else
pads) touches the region inside the board-level Edge.Cuts outline (or, without a closed
outline, its bounding box). haslambench place tasks stage unplaced parts 10 mm right of the
board's bounding box, so those load with on_board=False. Board.outline adds the Edge.Cuts
graphics of on-board footprints (as pcbnew does); off-board footprints keep theirs in
`Footprint.edge_cuts`.
"""
from haslam.budget import charge, span, work_mode
import functools
import json
import math
import re
import sys
import uuid as _uuid
from pathlib import Path

from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import unary_union

from . import geom, sexpr, stackup as STACK
from .model import Board, Footprint, Keepout, Net, NetClass, Pad, Rules, Stackup, Track, Via, Zone
from .sexpr import first, flag, kids, value
from .transform import courtyard, flip_layer, fp_pads_xy, norm_deg, rotate, transform_coords

NAMED_NETS_AFTER = 20241229   # KiCad 10 boards (stamp > this) name nets in place
CHAIN_EPS = 0.01              # mm: Edge.Cuts endpoints closer than this are joined
COURTYARD_CHAIN_EPS = 0.02    # mm: the same for courtyards (FOOTPRINT::BuildCourtyardCaches)
FP_SHAPES = ("fp_line", "fp_arc", "fp_circle", "fp_rect", "fp_poly", "fp_curve")
GR_SHAPES = ("gr_line", "gr_arc", "gr_circle", "gr_rect", "gr_poly", "gr_curve")
_NUM = re.compile(r"^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$")


def trapezoid(w, h, dx, dy):
    """KiCad's trapezoid pad (PAD::BuildEffectiveShapes): size w x h with rect_delta (dx, dy),
    pad frame (y down)."""
    hx, hy, tx, ty = w / 2, h / 2, dx / 2, dy / 2
    return Polygon([(-hx - ty, hy + tx), (hx + ty, hy - tx), (hx - ty, -hy + tx), (-hx + ty, -hy - tx)])


_CORNER = {"top_left": (-1, -1), "top_right": (1, -1), "bottom_left": (-1, 1), "bottom_right": (1, 1)}


def round_chamfer_rect(w, h, r, c, corners, quad_segs=16):
    """KiCad's chamfered rectangle (TransformRoundChamferedRectToPolygon): corners named in
    `corners` cut by c along both edges, the other corners rounded with radius r; pad frame (y down)."""
    rect = box(-w / 2, -h / 2, w / 2, h / 2)
    shape = box(-w / 2 + r, -h / 2 + r, w / 2 - r, h / 2 - r).buffer(r, quad_segs=quad_segs) if r > 0 else rect
    for name in corners:
        sx, sy = _CORNER.get(name, (0, 0))
        if not sx:
            continue
        cx, cy = sx * w / 2, sy * h / 2
        if r > 0:      # a chamfered corner is not rounded first
            shape = shape.union(box(min(cx, cx - sx * r), min(cy, cy - sy * r), max(cx, cx - sx * r), max(cy, cy - sy * r)))
        if c > 0:
            shape = shape.difference(Polygon([(cx, cy), (cx - sx * c, cy), (cx, cy - sy * c)]))
    out = shape.intersection(rect)
    # the overlay can leave zero-area LineStrings along a chamfer cut (a GeometryCollection:
    # buffered, they grew copper into the cut by up to 0.064 mm; Board.to_dict crashed on it)
    if out.geom_type == "GeometryCollection":
        out = unary_union([g for g in out.geoms if g.geom_type in ("Polygon", "MultiPolygon")])
    return out


def _shape_layers(g):
    """Layers a graphic shape is on: (layer "X"), or (layers "X" "Y") (KiCad 9+ copper logos
    with their mask opening)."""
    ly = value(g, "layer")
    if ly is not None:
        return [ly]
    ls = first(g, "layers")
    return [x for x in (ls or [])[1:] if type(x) is str]


def _f(v, default=0.0):
    try:
        return float(v)
    except (TypeError, ValueError):
        return default


def _pad_fab(pd):
    """A pad's fabrication property, `(property pad_prop_castellated)` -> 'castellated'
    ('' when it has none). KiCad's copper-to-edge check skips castellated pads
    (drc_test_provider_edge_clearance.cpp)."""
    for node in pd[1:]:
        if type(node) is list and node and node[0] == "property" and len(node) > 1 and type(node[1]) is str \
                and node[1].startswith("pad_prop_"):
            return node[1][len("pad_prop_"):]
    return ""


def _xy(node):
    return float(node[1]), float(node[2])


def _pts(node, tol):
    """Points of a (pts (xy ..) (arc (start) (mid) (end)) ..) list."""
    out = []
    for e in node[1:] if node else ():
        if type(e) is list and e:
            if e[0] == "xy":
                out.append((float(e[1]), float(e[2])))
            elif e[0] == "arc":
                a = geom.arc_points(_xy(first(e, "start")), _xy(first(e, "mid")), _xy(first(e, "end")), tol)
                if out and out[-1] == a[0]:
                    a = a[1:]
                out.extend(a)
    return out


def shape_pieces(node, tol=geom.ARC_TOL):
    """A graphic shape as (open polylines, closed rings), in its stored coordinates."""
    kind = node[0][3:]   # fp_line -> line, gr_arc -> arc
    if kind == "line":
        return [[_xy(first(node, "start")), _xy(first(node, "end"))]], []
    if kind == "arc":
        if first(node, "mid") is not None:
            mid = _xy(first(node, "mid"))
            return [geom.ArcPiece(geom.arc_points(_xy(first(node, "start")), mid, _xy(first(node, "end")), tol),
                                  mid, tol)], []
        ang = first(node, "angle")   # KiCad 5: (start center) (end arc-start) (angle sweep)
        if ang is not None:
            return [geom.arc_center_points(_xy(first(node, "start")), _xy(first(node, "end")),
                                           float(ang[1]), tol)], []
        return [], []
    if kind == "circle":
        c = _xy(first(node, "center"))
        e = _xy(first(node, "end"))
        r = math.hypot(e[0] - c[0], e[1] - c[1])
        return ([], [geom.circle_points(c, r, tol)]) if r > 0 else ([], [])
    if kind == "rect":
        (x1, y1), (x2, y2) = _xy(first(node, "start")), _xy(first(node, "end"))
        if x1 == x2 or y1 == y2:
            return [], []
        return [], [[(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]]
    if kind == "poly":
        p = _pts(first(node, "pts"), tol)
        if len(p) >= 3:
            if p[0] != p[-1]:
                p.append(p[0])
            return [], [p]
        return [], []
    if kind == "curve":
        p = _pts(first(node, "pts"), tol)
        if len(p) == 4:
            return [geom.bezier_points(*p, tol=tol)], []
        return ([p], []) if len(p) >= 2 else ([], [])
    return [], []


def _split_clashing_refs(fps, warnings):
    """Give footprints that share a reference but are not one part references of their own, in place.

    Footprints that share a reference are one part to everything downstream (a module's edge and back pins, a
    split symbol): its pins are the pad tokens REF.NUM (haslam.em.kicad's terminals, haslam.excite.dc's plan), and
    a number they share sits on one net. Where two such footprints have a pad number on two different nets they
    are two parts with a repeated designator (feastorg's 10-pin J1 with +12V on pin 2 and a 4-pin J1 with +5V on
    pin 2): the token J1.2 named both, and the DC plan's +12V feed delivered half its current into the +5V copper
    (its current balanced on neither rail). Each footprint, taken in uuid order, joins the first part of its
    reference whose pads it does not contradict, else starts one named REF#k (k = 2, 3, ...; elastic.io's form).
    The file's Reference field is untouched (writers find footprints by uuid); the flag ref_duplicate:<REF> says
    so."""
    by_ref = {}
    for fp in fps:
        by_ref.setdefault(fp.ref, []).append(fp)
    taken = set(by_ref)
    for ref, group in by_ref.items():
        if len(group) < 2:
            continue
        parts = []                       # [(name, {pad number: net})]
        for fp in sorted(group, key=lambda f: f.uuid):
            mine = {p.number: p.net for p in fp.pads if p.net and p.number}     # an unnumbered pad is no pin
            for name, nets in parts:
                if all(nets.get(n, net) == net for n, net in mine.items()):
                    nets.update(mine)
                    break
            else:
                name, k = ref, 2
                if parts:
                    while f"{ref}#{k}" in taken:
                        k += 1
                    name = f"{ref}#{k}"
                    taken.add(name)
                parts.append((name, dict(mine)))
            if name != ref:
                fp.ref = name
                fp.flags.append(f"ref_duplicate:{ref}")
        if len(parts) > 1:
            warnings.append(f"reference {ref} names {len(parts)} parts (a pad number on different nets): "
                            f"read as {', '.join(n for n, _ in parts)}")


def synth_uuid(lib_id, x, y, rot, side, index):
    """Stable key for a footprint without a usable uuid (missing, or repeating an earlier
    footprint's): a hash of lib_id, pose (nm, millidegrees) and file index. pcbnew_bridge
    computes the same key, so write_poses accepts it."""
    xn, yn = int(round(x * 1e6)), int(round(y * 1e6))
    rm = int(round((rot % 360.0) * 1000)) % 360000
    return str(_uuid.uuid5(_uuid.NAMESPACE_URL, f"haslam-footprint:{lib_id}:{xn}:{yn}:{rm}:{side}:{index}"))


def footprint_keys(nodes):
    """The part key of each footprint node (`footprint`/`module` S-expression), in file
    order, exactly as `load` assigns Footprint.uuid: the uuid, a KiCad 5 tstamp as a KIID,
    or synth_uuid when the footprint has none or repeats an earlier one. Returns [(key,
    flag)], flag "" or "uuid_synthesized" / "uuid_duplicate". Writers that find footprints
    by key (haslam.place.writer.write_sexpr) use this, so they accept every key the loader
    hands out."""
    out, seen = [], set()
    for i, node in enumerate(nodes):
        u = value(node, "uuid") or _kiid(value(node, "tstamp")) or ""
        flag_ = ""
        if not u or u in seen:
            flag_ = "uuid_synthesized" if not u else "uuid_duplicate"
            lib_id = node[1] if len(node) > 1 and type(node[1]) is str else ""
            at = first(node, "at")
            fx, fy = (float(at[1]), float(at[2])) if at else (0.0, 0.0)
            frot = float(at[3]) if at is not None and len(at) > 3 else 0.0
            side = "B" if value(node, "layer", "F.Cu") == "B.Cu" else "F"
            u = synth_uuid(lib_id, fx, fy, norm_deg(frot), side, i)
        seen.add(u)
        out.append((u, flag_))
    return out


def _kiid(v):
    """KiCad 5 tstamps (8 hex digits) become KIIDs as pcbnew reads them."""
    if v and len(v) == 8 and re.fullmatch(r"[0-9A-Fa-f]{8}", v):
        return "00000000-0000-0000-0000-0000" + v.lower()
    return v


def _map_pieces(pieces, fn):
    opens, rings = pieces
    return ([pl.mapped(fn) if isinstance(pl, geom.ArcPiece) else [fn(*p) for p in pl] for pl in opens],
            [[fn(*p) for p in r] for r in rings])


GRAPHIC_LAYERS = ("F.Cu", "B.Cu", "F.Mask", "B.Mask")
SILK_LAYERS = ("F.SilkS", "B.SilkS")


# ----------------------------------------------------------------------------- legacy names
# What KiCad 10's reader (PCB_IO_KICAD_SEXPR_PARSER, 10.0 branch) renames when it loads an
# old board, so haslam sees the names pcbnew does. Files KiCad 6+ wrote are untouched: their
# layer names are canonical and their stamps are past the overbar change.
OVERBAR_BEFORE = 20210606     # older files write overbars as ~RTS~ (or ~RTS), KiCad 10 as ~{RTS}
_COPPER_TYPES = ("signal", "power", "mixed", "jumper", "auxiliary", "front", "back")   # LAYER::ParseType
_CANONICAL_CU = re.compile(r"^(?:F\.Cu|B\.Cu|In(?:[1-9]|[12]\d|30)\.Cu)$")
# createOldLayerMapping: translated non-copper names some KiCad 4/5 versions wrote
_TRANSLATED_LAYERS = {
    "Adesivo.Retro": "B.Adhes", "Adesivo.Fronte": "F.Adhes", "Pasta.Retro": "B.Paste",
    "Pasta.Fronte": "F.Paste", "Serigrafia.Retro": "B.SilkS", "Serigrafia.Fronte": "F.SilkS",
    "Maschera.Retro": "B.Mask", "Maschera.Fronte": "F.Mask", "Grafica": "Dwgs.User",
    "Commenti": "Cmts.User", "Eco1": "Eco1.User", "Eco2": "Eco2.User", "Contorno.scheda": "Edge.Cuts",
    "Kleju_Dolna": "B.Adhes", "Kleju_Gorna": "F.Adhes", "Pasty_Dolna": "B.Paste", "Pasty_Gorna": "F.Paste",
    "Opisowa_Dolna": "B.SilkS", "Opisowa_Gorna": "F.SilkS", "Maski_Dolna": "B.Mask", "Maski_Gorna": "F.Mask",
    "Rysunkowa": "Dwgs.User", "Komentarzy": "Cmts.User", "ECO1": "Eco1.User", "ECO2": "Eco2.User",
    "Krawedziowa": "Edge.Cuts",
    "Dessous.Adhes": "B.Adhes", "Dessus.Adhes": "F.Adhes", "Dessous.Pate": "B.Paste", "Dessus.Pate": "F.Paste",
    "Dessous.SilkS": "B.SilkS", "Dessus.SilkS": "F.SilkS", "Dessous.Masque": "B.Mask", "Dessus.Masque": "F.Mask",
    "Dessin.User": "Dwgs.User", "Contours.Ci": "Edge.Cuts",
}


def new_overbar(s):
    """KiCad's ConvertToNewOverbarNotation (common/string_utils.cpp), step for step:
    `~RTS~` and `~RTS` (ended by a space, '}', ')' or the end) become `~{RTS}`, `~~` is
    a tilde, and a string that already holds `~{` (or `~~{`) is returned unchanged."""
    if s == "~":
        return s
    out, over, i, n = [], False, 0, len(s)
    while i < n:
        ch = s[i]
        if ch == "~":
            nxt = s[i + 1] if i + 1 < n else ""
            if nxt == "~":
                if i + 2 < n and s[i + 2] == "{":
                    # KiCad appends "~~{}", steps one character and meets "~{": unchanged
                    return s
                out.append("~")
                i += 2
                continue
            if nxt == "{":
                return s
            out.append("}" if over else "~{")
            over = not over
            i += 1
            continue
        if ch in " })" and over:
            out.append("}")
            over = False
        out.append(ch)
        i += 1
    if over:
        out.append("}")
    return "".join(out)


def layer_aliases(tree):
    """{file layer name: KiCad's name} for the names KiCad 10 renames (parseLayers): the
    leading copper entries of the layer table are F.Cu, In1.Cu, ... B.Cu by position (a
    KiCad 5 board writes a renamed layer under its user name, `(1 GND power)`), and some
    KiCad 4/5 versions wrote translated non-copper names. Canonical names keep their
    meaning, so a KiCad 6+ table gives {}."""
    lay = first(tree, "layers")
    entries = [e for e in (lay[1:] if lay else []) if type(e) is list and len(e) >= 3 and type(e[1]) is str]
    cu = []
    for e in entries:
        if e[2] not in _COPPER_TYPES:
            break
        cu.append(e[1])
    alias = {}
    for i, name in enumerate(cu):
        if _CANONICAL_CU.match(name):
            continue
        alias[name] = "F.Cu" if i == 0 else "B.Cu" if i == len(cu) - 1 else f"In{i}.Cu"
    for e in entries[len(cu):]:
        if e[1] in _TRANSLATED_LAYERS:
            alias[e[1]] = _TRANSLATED_LAYERS[e[1]]
    return alias


def legacy_names(tree):
    """Rename, in place, what KiCad 10 renames when it loads an old board: layer names
    (layer_aliases) everywhere, and for files stamped before OVERBAR_BEFORE the overbar
    notation of net names (net table, pads, net-class add_net; KiCad leaves a zone's
    net_name as written). Returns the tree."""
    alias = layer_aliases(tree)
    overbar = int(_f(value(tree, "version"), 0)) < OVERBAR_BEFORE
    if not alias and not overbar:
        return tree
    lay = first(tree, "layers")
    for e in (lay[1:] if lay else []):
        if type(e) is list and len(e) >= 2 and e[1] in alias:
            e[1] = alias[e[1]]
    stack = [tree]
    while stack:
        node = stack.pop()
        head = node[0] if node else None
        if alias and head in ("layer", "layers"):
            for i in range(1, len(node)):
                if type(node[i]) is str and node[i] in alias:
                    node[i] = alias[node[i]]
        elif overbar and head == "net" and len(node) >= 3 and type(node[2]) is str:
            node[2] = new_overbar(node[2])
        elif overbar and head == "add_net" and len(node) >= 2 and type(node[1]) is str:
            node[1] = new_overbar(node[1])
        stack.extend(c for c in node if type(c) is list)
    return tree


def parse_board(text):
    """A .kicad_pcb's text as a tree, zone fills and embedded files skipped
    (sexpr.strip_blocks), with legacy names as KiCad 10 reads them (legacy_names)."""
    return legacy_names(sexpr.parse(sexpr.strip_blocks(text)))


class _Reader:
    def __init__(self, tree, path, arc_tol, *, explicit_stack=False):
        self.tree = tree
        self.path = str(path)
        self.tol = arc_tol
        self.warnings = []
        self.version = int(_f(value(tree, "version"), 0))
        self.named_nets = self.version > NAMED_NETS_AFTER
        self.netname = {}
        for n in kids(tree, "net"):
            if len(n) >= 3:
                self.netname[n[1]] = n[2]
        self._layers()
        self.stackup = self._stackup(explicit_stack)
        self.ncu = len(self.cu)

    # ------------------------------------------------------------------ layers, stackup
    def _layers(self):
        self.layer_types = {}
        lay = first(self.tree, "layers")
        for e in (lay[1:] if lay else []):
            if type(e) is list and len(e) >= 3:
                self.layer_types[e[1]] = e[2]
        names = [n for n in self.layer_types if n.endswith(".Cu")]
        if not names:
            names = ["F.Cu", "B.Cu"]
            self.warnings.append("no copper layers in the layer table; assuming F.Cu, B.Cu")

        def order(nm):
            return -1 if nm == "F.Cu" else 10**6 if nm == "B.Cu" else int(re.sub(r"\D", "", nm) or 0)
        self.cu = sorted(names, key=order)
        self.cu_set = set(self.cu)

    def _stackup(self, explicit=False):
        thickness = _f(value(first(self.tree, "general") or [], "thickness"), 1.6)
        su = first(first(self.tree, "setup") or [], "stackup")
        order, tcu, gaps, ers = [], [], [], []
        diel = []   # (thickness, er) since the last copper layer
        if su is not None:
            for e in kids(su, "layer"):
                name = e[1] if len(e) > 1 else ""
                typ = value(e, "type", "")
                groups, cur = [], []
                for c in e[2:]:
                    if c == "addsublayer":
                        groups.append(cur)
                        cur = []
                    elif type(c) is list:
                        cur.append(c)
                groups.append(cur)

                def th(g):
                    t = next((c for c in g if c[0] == "thickness"), None)
                    return _f(t[1]) if t is not None and len(t) > 1 and _NUM.match(t[1]) else 0.0
                if name.endswith(".Cu"):
                    if order:
                        tot = sum(t for t, _ in diel)
                        gaps.append(tot)
                        ers.append(sum(t * x for t, x in diel) / tot if tot > 0 else 4.5)
                    order.append(name)
                    tcu.append(th(groups[0]) or 0.035)
                    diel = []
                elif typ in ("core", "prepreg") or "dielectric" in name:
                    for g in groups:
                        er = next((_f(c[1], 4.5) for c in g if c[0] == "epsilon_r" and len(c) > 1), 4.5)
                        diel.append((th(g), er))
        if order and sorted(order) == sorted(self.cu) and all(g > 0 for g in gaps):
            self.cu = order
            unedited = None if explicit else STACK.untouched_default(gaps, ers, thickness)
            if unedited is None:
                return Stackup(copper=order, cu_thickness=tcu, gaps=gaps, er=ers, thickness=thickness, source="file")
            why, thickness = unedited
            if STACK.edited_copper(tcu):
                self.warnings.append(f"the stackup's dielectrics are KiCad's unedited default ({why}); assuming the fab's "
                                     "standard build for them and keeping the copper thicknesses the file states")
                return STACK.fab_default(order, thickness, tcu)
            self.warnings.append(f"the stackup is KiCad's unedited default ({why}); assuming the fab's standard build")
        elif su is not None and order:
            self.warnings.append("stackup does not match the copper layers; assuming the fab's standard build")
        return STACK.fab_default(self.cu, thickness)

    def expand_layers(self, names):
        out = []
        for nm in names:
            if not isinstance(nm, str):
                continue
            if nm == "*.Cu":
                out += self.cu
            elif nm == "F&B.Cu":
                out += ["F.Cu", "B.Cu"]
            elif nm.startswith("*."):
                out += ["F." + nm[2:], "B." + nm[2:]]
            elif nm.startswith("F&B."):
                out += ["F." + nm[4:], "B." + nm[4:]]
            else:
                out.append(nm)
        seen = set()
        return [x for x in out if not (x in seen or seen.add(x))]

    def span(self, a, b):
        """Copper layers from a to b inclusive, in stackup order."""
        if a not in self.cu_set or b not in self.cu_set:
            return list(self.cu)
        i, j = sorted((self.cu.index(a), self.cu.index(b)))
        return self.cu[i:j + 1]

    def net(self, node):
        n = first(node, "net")
        if n is None or len(n) < 2:
            return ""
        if self.named_nets:
            return n[1]
        if len(n) >= 3:
            return n[2]
        if n[1] in self.netname:
            return self.netname[n[1]]
        # (net "name") in a numbered-net file (KiCad 6/7): items written in KiCad 8's form, which KiCad reads
        if not hasattr(self, "_netnames"):
            self._netnames = set(self.netname.values())
        return n[1] if n[1] in self._netnames else ""

    # ------------------------------------------------------------------ footprints
    def footprint(self, node):
        lib_id = node[1] if len(node) > 1 and type(node[1]) is str else ""
        layer = value(node, "layer", "F.Cu")
        side = "B" if layer == "B.Cu" else "F"
        s = -1.0 if side == "B" else 1.0
        at = first(node, "at")
        fx, fy = (float(at[1]), float(at[2])) if at else (0.0, 0.0)
        frot = float(at[3]) if at is not None and len(at) > 3 else 0.0
        fields = {}
        for p in kids(node, "property"):
            if len(p) > 1 and type(p[1]) is str:
                fields[p[1]] = p[2] if len(p) > 2 and type(p[2]) is str else ""
        for t in kids(node, "fp_text"):
            if len(t) > 2 and t[1] in ("reference", "value"):
                fields.setdefault(t[1].capitalize(), t[2])
        descr = value(node, "descr")
        if descr:
            fields.setdefault("Footprint_descr", descr)      # the library description (pcbnew GetLibDescription)
        attrs = [a for a in (first(node, "attr") or [])[1:] if type(a) is str]
        uuid = value(node, "uuid") or _kiid(value(node, "tstamp")) or ""
        fp = Footprint(ref=fields.get("Reference", ""), value=fields.get("Value", ""), lib_id=lib_id,
                       uuid=uuid, x=fx, y=fy, rot=norm_deg(frot), side=side,
                       locked=flag(node, "locked"), attrs=attrs, fields=fields,
                       path=value(node, "path", "") or "", sheet=value(node, "sheetname", "") or "")
        if flag(node, "dnp") and "dnp" not in fp.attrs:
            fp.attrs.append("dnp")
        cr, sr = rotate(1.0, 0.0, frot)   # (cos, -sin)
        c, sn = cr, -sr
        fp_clear = _f(value(node, "clearance"), 0.0)
        fp_mask = _f(value(node, "solder_mask_margin"), None)

        for pd in kids(node, "pad"):
            fp.pads.append(self.pad(pd, fx, fy, frot, c, sn, s, fp_clear))
            pm = _f(value(pd, "solder_mask_margin"), None)
            fp.pads[-1].mask_margin = pm if pm is not None else fp_mask
        # pads bonded inside the part: KiCad connects them (jumper_pad_groups, KiCad 9+)
        jg = first(node, "jumper_pad_groups")
        for g in (jg[1:] if jg else ()):
            if isinstance(g, list):
                nums = [x for x in g if type(x) is str]
                if len(nums) > 1:
                    fp.jumpers.append(nums)
        nt = first(node, "net_tie_pad_groups")
        for g in (nt[1:] if nt else ()):
            nums = [x.strip() for x in g.split(",") if x.strip()] if type(g) is str else []
            if len(nums) > 1:
                fp.net_ties.append(nums)
        if value(node, "duplicate_pad_numbers_are_jumpers") == "yes":
            seen = {}
            for p in fp.pads:
                seen.setdefault(p.number, 0)
                seen[p.number] += 1
            fp.jumpers += [[n] for n, k in seen.items() if k > 1 and n]

        # graphics in the library frame: (u, v) stored -> (u, s*v), layers flipped on the back
        by_layer = {}
        for g in node:
            if type(g) is not list or not g or g[0] not in FP_SHAPES:
                continue
            # one layer, or several: KiCad 9+ writes a copper logo as (layers "F.Cu" "F.Mask")
            lys = _shape_layers(g)
            for ly in lys:
                if s < 0:
                    ly = flip_layer(ly, self.ncu)
                by_layer.setdefault(ly, []).append(g)
        if s < 0:
            def lib(u, v):
                return (u, -v)
        else:
            lib = None

        def pieces_on(ly):
            opens, rings = [], []
            for g in by_layer.get(ly, ()):
                try:
                    o, r = shape_pieces(g, self.tol)
                except (TypeError, ValueError, IndexError):
                    fp.flags.append(f"bad_graphic:{g[0]}")
                    continue
                opens += o
                rings += r
            if lib is not None:
                opens, rings = _map_pieces((opens, rings), lib)
            return opens, rings

        for ly, attr in (("F.CrtYd", "courtyard"), ("B.CrtYd", "courtyard_back")):
            if ly in by_layer:
                polys, info = geom.polygons(*pieces_on(ly), eps=COURTYARD_CHAIN_EPS)
                setattr(fp, attr, polys)
                if info["open_ends"] or not polys:
                    fp.flags.append(f"courtyard_malformed:{ly}")
                if info["overlap"]:
                    fp.flags.append(f"courtyard_overlap:{ly}")
                if info["gap"] > 1e-6:
                    fp.flags.append(f"courtyard_gap:{ly}")
                if info["degenerate"]:
                    fp.flags.append(f"courtyard_degenerate:{ly}")
        if "Edge.Cuts" in by_layer:
            opens, rings = pieces_on("Edge.Cuts")
            fp.edge_cuts = [LineString(p) for p in opens + rings if len(p) >= 2]
        fp.graphics = self._graphics(fp, by_layer, lib)
        fp.silk, texts = self._silk(fp, node, by_layer, lib, frot, s)
        fp.silk_text = {ly: t for ly, t in texts.items() if not ly.endswith(".Cu")}
        fp.cu_text = {ly: t for ly, t in texts.items() if ly.endswith(".Cu")}
        fp.draws = sorted(by_layer)
        if not fp.courtyard:
            fp.body = self._body(fp, pieces_on, by_layer)
        k0, z0 = len(self.keepouts), len(self.zones)
        for z in kids(node, "zone"):
            self.zone(z, fp.uuid)
        # load() makes footprint uuids unique only after every footprint is read: it gives
        # these areas their owner's final uuid then (a missing uuid made a part's own keepout
        # board-level, a repeated one handed it to the earlier part)
        self.fp_areas.append((fp, self.keepouts[k0:] + self.zones[z0:]))
        return fp

    def pad(self, pd, fx, fy, frot, c, sn, s, fp_clear=0.0):
        number = pd[1] if len(pd) > 1 and type(pd[1]) is str else ""
        kind = pd[2] if len(pd) > 2 and type(pd[2]) is str else "smd"
        shape = pd[3] if len(pd) > 3 and type(pd[3]) is str else "rect"
        at = first(pd, "at")
        u, v = float(at[1]), float(at[2])
        arot = float(at[3]) if len(at) > 3 else 0.0
        size = first(pd, "size")
        sx = float(size[1]) if size else 0.0
        sy = float(size[2]) if size is not None and len(size) > 2 else sx
        drill, slot, offset = 0.0, None, (0.0, 0.0)
        dr = first(pd, "drill")
        if dr is not None:
            nums = [float(t) for t in dr[1:] if type(t) is str and _NUM.match(t)]
            if "oval" in dr[1:] and len(nums) >= 2:
                slot = (nums[0], nums[1])
                drill = min(nums[0], nums[1])
            elif nums:
                drill = nums[0]
            off = first(dr, "offset")
            if off is not None:
                offset = (float(off[1]), s * float(off[2]))
        # absolute position: KiCad's SetFPRelativePosition = pos + RotatePoint(local, angle)
        px = fx + u * c + v * sn
        py = fy - u * sn + v * c
        layers = self.expand_layers((first(pd, "layers") or ["layers"])[1:])
        on_cu = any(ly.endswith(".Cu") for ly in layers)
        if kind == "np_thru_hole" or not on_cu:
            number = ""   # PAD::CanHaveNumber: KiCad clears NPTH and aperture pads' numbers on load
        if kind == "np_thru_hole" and shape in ("circle", "oval") and offset == (0.0, 0.0):
            hx, hy = slot if slot else (drill, drill)
            if sx <= hx and (shape == "circle" or sy <= hy):
                on_cu = False   # PAD::IsOnCopperLayer: an NPTH pad without an annular ring
        net = self.net(pd) if on_cu else ""   # BOARD_CONNECTED_ITEM::SetNetCode: no copper, no net
        return Pad(number=number, net=net, kind=kind, shape=shape, size=(sx, sy),
                   lx=u, ly=s * v, lrot=norm_deg(s * (arot - frot)), x=px, y=py, layers=layers,
                   drill=drill, pinfunction=value(pd, "pinfunction", "") or "",
                   pintype=value(pd, "pintype", "") or "",
                   uuid=value(pd, "uuid") or value(pd, "tstamp") or "", slot=slot,
                   rratio=_f(value(pd, "roundrect_rratio"), 0.0), offset=offset,
                   clearance=_f(value(pd, "clearance"), 0.0) or fp_clear, fab=_pad_fab(pd),
                   outline=self._pad_geometry(pd, shape, (sx, sy), s), layer_shapes=self._padstack(pd, s))

    def _pad_geometry(self, node, shape, size, s):
        """Copper outline of a pad (or of one padstack layer) whose shape is beyond what
        legalize.pad_shape draws from its fields: a trapezoid, a chamfered (and rounded)
        rectangle, or a custom pad (its anchor and primitives). Built in the file's pad frame as
        KiCad builds it (PAD::BuildEffectiveShapes), then mirrored into the library frame for a
        part on the back (s = -1). None for plain rect, roundrect, circle and oval."""
        w, h = size
        poly = None
        cr = _f(value(node, "chamfer_ratio"), 0.0)
        corners = [c for c in (first(node, "chamfer") or [])[1:] if type(c) is str]
        if shape == "trapezoid":
            d = first(node, "rect_delta")
            dx, dy = (float(d[1]), float(d[2])) if d is not None and len(d) > 2 else (0.0, 0.0)
            poly = trapezoid(w, h, dx, dy)
        elif shape in ("rect", "roundrect") and cr > 0 and corners:
            rr = _f(value(node, "roundrect_rratio"), 0.0) if shape == "roundrect" else 0.0
            poly = round_chamfer_rect(w, h, min(0.5, rr) * min(w, h), min(0.5, cr) * min(w, h), corners)
        elif shape == "custom":
            opts = first(node, "options")
            anchor = value(opts, "anchor", "rect") if opts is not None else "rect"
            parts = [Point(0, 0).buffer(w / 2, quad_segs=16)] if anchor == "circle" else [box(-w / 2, -h / 2, w / 2, h / 2)]
            prim = first(node, "primitives")
            for g in (prim[1:] if prim else ()):
                if type(g) is not list or not g or not str(g[0]).startswith("gr_"):
                    continue
                try:
                    o, r = shape_pieces(g, self.tol)
                except (TypeError, ValueError, IndexError):
                    continue
                parts += _stroked(g, o, r)
            u = unary_union([p for p in parts if not p.is_empty])
            poly = None if u.is_empty else u     # disjoint primitives stay part of the pad (MultiPolygon)
        if poly is None:
            return None
        if s < 0:
            from shapely import affinity
            poly = affinity.scale(poly, 1.0, -1.0, origin=(0, 0))
        return poly

    def _padstack(self, pd, s):
        """Per-layer copper overrides of a padstack (KiCad 9+): {layer: {shape, size, offset, rratio,
        outline}}; 'Inner' stands for every inner copper layer."""
        ps = first(pd, "padstack")
        if ps is None:
            return {}
        out = {}
        inner = [l for l in self.cu if l not in ("F.Cu", "B.Cu")]
        for ly in kids(ps, "layer"):
            name = ly[1] if len(ly) > 1 and type(ly[1]) is str else ""
            shape = value(ly, "shape", "circle") or "circle"
            sz = first(ly, "size")
            sx = float(sz[1]) if sz else 0.0
            sy = float(sz[2]) if sz is not None and len(sz) > 2 else sx
            off = first(ly, "offset")
            offset = (float(off[1]), s * float(off[2])) if off is not None else None
            d = dict(shape=shape, size=(sx, sy), offset=offset, rratio=_f(value(ly, "roundrect_rratio"), 0.0),
                     outline=self._pad_geometry(ly, shape, (sx, sy), s))
            for l in (inner if name == "Inner" else [name]):
                out[l] = d
        return out

    def _graphics(self, fp, by_layer, lib):
        """Copper and mask graphics of a footprint (logos, mask apertures, copper shapes) as
        polygons per library layer, with stroke widths: lines and arcs buffered by half their
        width, closed shapes filled when KiCad fills them (fp_poly by default), else stroked."""
        out = {}
        for ly in GRAPHIC_LAYERS:
            shapes = []
            for g in by_layer.get(ly, ()):
                try:
                    o, r = shape_pieces(g, self.tol)
                except (TypeError, ValueError, IndexError):
                    fp.flags.append(f"bad_graphic:{g[0]}")
                    continue
                if lib is not None:
                    o, r = _map_pieces((o, r), lib)
                shapes += _stroked(g, o, r)
            polys = _polys(shapes)
            if polys:
                out[ly] = polys
        return out

    def _silk(self, fp, node, by_layer, lib, frot, s):
        """Silkscreen of a footprint, library frame (KiCad's silk_overlap and silk_over_copper):
        F/B.SilkS graphics stroked, and the visible texts on a silk layer (Reference, Value,
        user texts; ${REFERENCE} expanded) as their estimated boxes (_text_box). Texts on F/B.Cu too:
        copper without a net. ({layer: [Polygon]} graphics, {layer: [Polygon]} texts)."""
        out, texts = {}, {}
        for ly in SILK_LAYERS:
            shapes = []
            for g in by_layer.get(ly, ()):
                try:
                    o, r = shape_pieces(g, self.tol)
                except (TypeError, ValueError, IndexError):
                    continue
                if lib is not None:
                    o, r = _map_pieces((o, r), lib)
                shapes += _stroked(g, o, r)
            polys = _polys(shapes)
            if polys:
                out[ly] = polys
        from shapely import affinity
        subst = {"${REFERENCE}": fp.ref, "${VALUE}": fp.value}
        for t in list(kids(node, "property")) + list(kids(node, "fp_text")):
            ly = value(t, "layer")
            if ly not in ("F.SilkS", "B.SilkS", "F.Cu", "B.Cu"):
                continue
            eff = first(t, "effects")
            if flag(t, "hide") or (eff is not None and flag(eff, "hide")):
                continue
            txt = t[2] if t[0] == "property" and len(t) > 2 and type(t[2]) is str else \
                t[2] if len(t) > 2 and type(t[2]) is str else ""
            for k, v in subst.items():
                txt = txt.replace(k, v)
            at = first(t, "at")
            if not txt or at is None:
                continue
            u, v = float(at[1]), float(at[2])
            a = float(at[3]) if len(at) > 3 and type(at[3]) is str and _NUM.match(at[3]) else 0.0
            a -= frot           # a footprint's text angle is saved absolute; it turns with the part
            box_ = _text_box(["gr_text", txt, ["at", str(u), str(v), str(a)]] +
                             ([eff] if eff is not None else []) + [first(t, "layer")])
            if box_ is None:
                continue
            if s < 0:
                box_ = affinity.scale(box_, 1.0, -1.0, origin=(0, 0))
                ly = flip_layer(ly, self.ncu)
            texts.setdefault(ly, []).append(box_)
        return out, texts

    def _body(self, fp, pieces_on, by_layer):
        """Fallback extent when there is no courtyard: the box around the closed Fab
        shapes and the pads; without either, around all graphics."""
        xs, ys = [], []
        if "F.Fab" in by_layer:
            polys, _ = geom.polygons(*pieces_on("F.Fab"), eps=COURTYARD_CHAIN_EPS)
            for p in polys:
                b = p.bounds
                xs += [b[0], b[2]]
                ys += [b[1], b[3]]
        for p in fp.pads:
            w, h = p.size
            ox, oy = p.offset
            for du, dv in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
                ru, rv = rotate(du + ox, dv + oy, p.lrot)
                xs.append(p.lx + ru)
                ys.append(p.ly + rv)
        if not xs:
            for ly in by_layer:
                o, r = pieces_on(ly)
                for pl in o + r:
                    xs += [q[0] for q in pl]
                    ys += [q[1] for q in pl]
        if not xs or max(xs) - min(xs) <= 0 or max(ys) - min(ys) <= 0:
            return []
        return [box(min(xs), min(ys), max(xs), max(ys))]

    # ------------------------------------------------------------------ zones
    def zone(self, z, fp_uuid=""):
        lys = []
        for key in ("layer", "layers"):
            e = first(z, key)
            if e is not None:
                lys += self.expand_layers(e[1:])
        cu = [l for l in self.cu if l in lys]   # copper in stackup order, then the rest
        lys = cu + [l for l in lys if l not in self.cu_set]
        rings = []
        for pol in kids(z, "polygon"):
            p = _pts(first(pol, "pts"), self.tol)
            if len(p) >= 3:
                rings.append(p)
        if not rings:
            return
        outline = Polygon(rings[0], rings[1:])
        if not outline.is_valid:
            outline = outline.buffer(0)
            if outline.geom_type != "Polygon":
                outline = max(getattr(outline, "geoms", [Polygon()]), key=lambda g: g.area, default=Polygon())
        uuid = value(z, "uuid") or value(z, "tstamp") or ""
        name = value(z, "name", "") or ""
        ko = first(z, "keepout")
        if ko is not None:
            rules = {c[0]: (len(c) > 1 and c[1] == "not_allowed") for c in ko[1:] if type(c) is list and c}
            pl = first(z, "placement")
            placement = None
            if pl is not None:
                placement = {c[0]: (c[1] if len(c) > 1 else True) for c in pl[1:] if type(c) is list and c}
                if "enabled" in placement:
                    placement["enabled"] = placement["enabled"] in ("yes", True)
            self.keepouts.append(Keepout(
                uuid=uuid, name=name, layers=lys, outline=outline,
                tracks=rules.get("tracks", False), vias=rules.get("vias", False), pads=rules.get("pads", False),
                copperpour=rules.get("copperpour", False), footprints=rules.get("footprints", False),
                placement=placement, footprint=fp_uuid))
            return
        cp = first(z, "connect_pads")
        mode = "thermal"
        if cp is not None:
            atoms = [a for a in cp[1:] if type(a) is str]
            mode = {"yes": "solid", "no": "none", "thru_hole_only": "thru_hole_only"}.get(atoms[0], "thermal") \
                if atoms else "thermal"
        attr = first(z, "attr")
        self.zones.append(Zone(
            uuid=uuid, name=name, net=self._zone_net(z), layers=lys,
            outline=outline, priority=int(_f(value(z, "priority"), 0)),
            clearance=_f(value(cp or [], "clearance"), 0.0), min_thickness=_f(value(z, "min_thickness"), 0.0),
            connect=mode, teardrop=attr is not None and first(attr, "teardrop") is not None,
            locked=flag(z, "locked"), footprint=fp_uuid))

    def _zone_net(self, z):
        """A zone's net as KiCad reads it: a legacy (net_name) that differs from the net
        code's name wins (KiCad finds or adds a net of that name). net_name is not
        overbar-converted, so a pre-20210606 zone on `~RST` lands on a net `~RST` apart
        from the pads' `~{RST}`, as in pcbnew."""
        net = self.net(z)
        legacy = value(z, "net_name", "") or ""
        return legacy if legacy and legacy != net else net

    # ------------------------------------------------------------------ routing
    def track(self, node, arc):
        ly = value(node, "layer")
        if ly is None:  # KiCad 9 track with a mask opening: (layers "F.Cu" "F.Mask")
            ly = next((n for n in (first(node, "layers") or [])[1:] if type(n) is str and n.endswith(".Cu")), "")
        mid = first(node, "mid") if arc else None
        return Track(uuid=value(node, "uuid") or value(node, "tstamp") or "", net=self.net(node), layer=ly,
                     width=_f(value(node, "width"), 0.0), start=_xy(first(node, "start")),
                     end=_xy(first(node, "end")), mid=_xy(mid) if mid is not None else None,
                     locked=flag(node, "locked"))

    def via(self, node):
        at = first(node, "at")
        ly = [n for n in (first(node, "layers") or [])[1:] if type(n) is str]
        atoms = [a for a in node[1:] if type(a) is str]
        typ = next((a for a in atoms if a in ("blind", "buried", "micro", "through")), None)
        t = value(node, "type")
        typ = t if t in ("blind", "buried", "micro", "through") else typ
        lys = self.span(ly[0], ly[-1]) if len(ly) >= 2 else list(self.cu)
        if typ is None:
            typ = "through" if lys == self.cu else "blind"
        return Via(uuid=value(node, "uuid") or value(node, "tstamp") or "", net=self.net(node),
                   x=float(at[1]), y=float(at[2]), size=_f(value(node, "size"), 0.0),
                   drill=_f(value(node, "drill"), 0.0), layers=lys, type=typ, locked=flag(node, "locked"))


# ----------------------------------------------------------------------------- rules
def _mm(v):
    """A DRU value ('0.2mm', '10mil', '0.2') in mm, or the raw string."""
    if not isinstance(v, str):
        return v
    m = re.match(r"^([-+]?[\d.]+(?:[eE][-+]?\d+)?)\s*(mm|mil|in|um)?$", v.strip())
    if not m:
        return v
    x = float(m.group(1))
    return x * {None: 1.0, "mm": 1.0, "mil": 0.0254, "in": 25.4, "um": 1e-3}[m.group(2)]


def read_dru(path):
    """Custom rules from a .kicad_dru: [{'name', 'condition', 'layer', 'constraints'}]."""
    text = "\n".join(ln for ln in Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
                     if not ln.lstrip().startswith("#"))
    tree = sexpr.parse("(dru " + text + ")")
    out = []
    for r in kids(tree, "rule"):
        cons = []
        for c in kids(r, "constraint"):
            d = {"type": c[1] if len(c) > 1 and type(c[1]) is str else ""}
            for k in ("min", "opt", "max"):
                v = value(c, k)
                if v is not None:
                    d[k] = _mm(v)
            extra = [a for a in c[2:] if type(a) is str]
            if extra:
                d["args"] = extra
            cons.append(d)
        out.append(dict(name=r[1] if len(r) > 1 and type(r[1]) is str else "",
                        # a second (condition) overwrites the first in KiCad
                        condition=sexpr.last_value(r, "condition", ""), layer=sexpr.last_value(r, "layer", ""),
                        constraints=cons))
    return out


# KiCad 10's BOARD_DESIGN_SETTINGS defaults, used for keys a .kicad_pro leaves out
# (measured: pcbnew on a board without a project file)
RULE_DEFAULTS = dict(min_clearance=0.0, min_track_width=0.2, min_via_diameter=0.5,
                     min_copper_edge_clearance=0.5, min_hole_clearance=0.25, min_through_hole_diameter=0.3,
                     min_hole_to_hole=0.25, min_via_annular_width=0.1, min_microvia_diameter=0.2,
                     min_microvia_drill=0.1, min_silk_clearance=0.0, max_error=0.005)
_RULE_FIELDS = dict(clearance="min_clearance", track_min="min_track_width", via_min="min_via_diameter",
                    edge_clearance="min_copper_edge_clearance", hole_clearance="min_hole_clearance",
                    via_drill_min="min_through_hole_diameter", hole_to_hole="min_hole_to_hole",
                    annular_min="min_via_annular_width", microvia_min="min_microvia_diameter",
                    microvia_drill_min="min_microvia_drill", silk_clearance="min_silk_clearance",
                    max_error="max_error")


def read_rules(pcb_path, tree=None, *, warn_rejection=True):
    """Rules from the sibling .kicad_pro (KiCad 6+) and .kicad_dru; legacy KiCad 5
    setup and net_class blocks in the board as a fallback; KiCad's defaults otherwise."""
    pcb_path = Path(pcb_path)
    r = Rules()
    for f, key in _RULE_FIELDS.items():
        setattr(r, f, RULE_DEFAULTS[key])
    r._assign = {}
    pro = pcb_path.with_suffix(".kicad_pro")
    d = None
    if pro.exists():
        try:
            d = json.loads(pro.read_text(encoding="utf-8-sig", errors="replace"))
        except (ValueError, OSError):
            d = None
    if d is not None:
        ds = (d.get("board") or {}).get("design_settings") or {}
        rr = ds.get("rules") or {}
        for f, key in _RULE_FIELDS.items():
            if rr.get(key) is not None:
                setattr(r, f, float(rr[key]))
                # Non-serialized provenance. An editor reviewing a partial
                # upload must distinguish an explicit minimum from a default.
                if f=="edge_clearance" and not isinstance(rr[key],bool):
                    r._edge_clearance_source = "board.design_settings.rules."+key
        r.mask_to_copper = float(rr.get("solder_mask_to_copper_clearance") or 0.0)
        r.severities = {str(k): str(v) for k, v in (ds.get("rule_severities") or {}).items()
                        if v in ("error", "warning", "ignore")}
        r.haslam_vars = {str(k): str(v) for k, v in (d.get("text_variables") or {}).items() if str(k).startswith("HASLAM_")}
        r.track_widths = [float(w) for w in ds.get("track_widths") or [] if w]
        r.via_sizes = [(float(v.get("diameter", 0)), float(v.get("drill", 0)))
                       for v in ds.get("via_dimensions") or [] if v.get("diameter")]
        ns = d.get("net_settings") or {}
        r._raw_classes = {c.get("name", ""): c for c in ns.get("classes") or []}
        for c in ns.get("classes") or []:
            nc = NetClass(name=c.get("name", ""), clearance=c.get("clearance"), track_width=c.get("track_width"),
                          via_diameter=c.get("via_diameter"), via_drill=c.get("via_drill"),
                          microvia_diameter=c.get("microvia_diameter"), microvia_drill=c.get("microvia_drill"),
                          diff_pair_width=c.get("diff_pair_width"), diff_pair_gap=c.get("diff_pair_gap"),
                          priority=c.get("priority"))
            r.netclasses[nc.name] = nc
        r.netclass_patterns = [(p.get("pattern", ""), p.get("netclass", "")) for p in ns.get("netclass_patterns") or []]
        assign = ns.get("netclass_assignments") or {}
        r._assign = {k: ([v] if isinstance(v, str) else list(v)) for k, v in assign.items()} \
            if isinstance(assign, dict) else {}
        r.source = pro.name
    elif tree is not None:
        _legacy_rules(r, tree)
    if tree is not None:
        st = first(tree, "setup") or []
        r.mask_margin = _f(value(st, "pad_to_mask_clearance"), 0.0) or 0.0
        r.mask_min_width = _f(value(st, "solder_mask_min_width"), 0.0) or 0.0
        r.mask_bridges_in_footprints = value(st, "allow_soldermask_bridges_in_footprints") == "yes"
    if "Default" not in r.netclasses:
        r.netclasses["Default"] = NetClass(name="Default", clearance=0.2, track_width=0.2, via_diameter=0.6,
                                           via_drill=0.3, microvia_diameter=0.3, microvia_drill=0.1,
                                           diff_pair_width=0.2, diff_pair_gap=0.25, priority=2147483647)
    dru = pcb_path.with_suffix(".kicad_dru")
    if dru.exists():
        # KiCad drops the whole file on any parse error, and its DRC then checks net-class and
        # board rules only (drc-rule-language-reference.md): place against what it checks
        from .dru_check import rejection
        r.dru_rejected = rejection(dru, pcb_path) or ""
        if r.dru_rejected and warn_rejection:
            print(f"warning: KiCad drops this rules file ({r.dru_rejected}); using net-class and board "
                  f"rules only, as KiCad's DRC will", file=sys.stderr, flush=True)
        elif not r.dru_rejected:
            try:
                r.custom = read_dru(dru)
                r.source = (r.source + " + " if r.source else "") + dru.name
            except (ValueError, OSError) as e:
                r.custom = [dict(name="(unreadable)", condition=str(e), layer="", constraints=[])]
    return r


def _legacy_rules(r, tree):
    """KiCad 5 boards keep rules in (setup) and (net_class) blocks; keys they lack keep
    KiCad's defaults."""
    st = first(tree, "setup") or []
    for f, key in (("track_min", "trace_min"), ("via_min", "via_min_size"), ("via_drill_min", "via_min_drill"),
                   ("edge_clearance", "edge_clearance"), ("microvia_min", "uvia_min_size"),
                   ("microvia_drill_min", "uvia_min_drill")):
        v = value(st, key)
        if v is not None:
            setattr(r, f, _f(v, getattr(r, f)))
            if f=="edge_clearance" and _f(v,None) is not None:
                r._edge_clearance_source = "setup."+key
    ncs = kids(tree, "net_class")
    if not ncs:
        return
    r.source = "board setup (legacy)"
    for nc in ncs:
        name = nc[1] if len(nc) > 1 else ""
        r.netclasses[name] = NetClass(name=name, clearance=_f(value(nc, "clearance"), None),
                                      track_width=_f(value(nc, "trace_width"), None),
                                      via_diameter=_f(value(nc, "via_dia"), None), via_drill=_f(value(nc, "via_drill"), None),
                                      microvia_diameter=_f(value(nc, "uvia_dia"), None),
                                      microvia_drill=_f(value(nc, "uvia_drill"), None),
                                      diff_pair_width=_f(value(nc, "diff_pair_width"), None),
                                      diff_pair_gap=_f(value(nc, "diff_pair_gap"), None))
        for a in kids(nc, "add_net"):
            r._assign.setdefault(a[1], []).append(name)


def _wildcard_re(p):
    return "".join(".*" if ch == "*" else "." if ch == "?" else re.escape(ch) for ch in p)


# Fields whose absence from every matched class makes KiCad 10 fill them from Default and
# name the effective class "<classes>,Default" (measured with pcbnew, one field at a time;
# diff_pair_via_gap, line_style, colours and tuning_profile do not count)
_NC_REQUIRED = ("clearance", "track_width", "via_diameter", "via_drill", "microvia_diameter",
                "microvia_drill", "diff_pair_width", "diff_pair_gap", "wire_width", "bus_width")


@functools.lru_cache(maxsize=4096)
def _nc_patterns(pat):
    """(anchored regex or None when pat is no valid regex, wildcard regex) of a netclass pattern,
    compiled once: a board with many patterns overflowed re's own cache (512), and every board
    load recompiled them for every net."""
    rx = ("" if pat.startswith("^") else "^") + pat + ("" if pat.endswith("$") else "$")
    try:
        anchored = re.compile(rx)
    except re.error:
        anchored = None
    return anchored, re.compile(_wildcard_re(pat))


@functools.lru_cache(maxsize=1 << 17)
def _nc_match(pat, net):
    """KiCad's netclass pattern match: an anchored regex (EDA_PATTERN_MATCH_REGEX_ANCHORED
    adds '^' and '$' by plain concatenation, so '/SW*|/RST' matches any '/S...'), or an
    anchored wildcard. Kept per (pattern, net): a route loads the same board several times."""
    anchored, wild = _nc_patterns(pat)
    if anchored is not None and anchored.search(net) is not None:
        return True
    return wild.fullmatch(net) is not None


def netclass_of(rules, net):
    """Effective netclass name of a net, as KiCad 10 names it.

    Classes come from explicit assignments and every matching pattern. One class that
    sets all the fields in _NC_REQUIRED keeps its name; otherwise the classes in priority
    order are joined by ',' with 'Default' last when it fills a missing field
    (e.g. 'HS,Default'); no class gives 'Default'."""
    names = list(getattr(rules, "_assign", {}).get(net, []))
    for pat, cls in rules.netclass_patterns:
        if cls not in names and _nc_match(pat, net):
            names.append(cls)
    names = [n for n in dict.fromkeys(names) if n]
    if not names or names == ["Default"]:
        return "Default"

    def prio(n):
        c = rules.netclasses.get(n)
        if n == "Default":
            return 2147483647
        return c.priority if c is not None and c.priority is not None else 2147483646
    names = sorted(names, key=prio)
    if "Default" not in names:
        raws = getattr(rules, "_raw_classes", None)   # None: legacy board classes, complete
        have = set()
        for n in names:
            if raws is None:
                have |= set(_NC_REQUIRED) if n in rules.netclasses else set()
            else:
                have |= {f for f in _NC_REQUIRED if (raws.get(n) or {}).get(f) is not None}
        if not set(_NC_REQUIRED) <= have:
            names.append("Default")
    return ",".join(names)


def _composite(rules, name):
    """A NetClass for a composite name: each value from the first class (in priority
    order) that sets it, as KiCad's effective netclass."""
    parts = [rules.netclasses[n] for n in name.split(",") if n in rules.netclasses]
    nc = NetClass(name=name)
    for f in ("clearance", "track_width", "via_diameter", "via_drill", "microvia_diameter", "microvia_drill",
              "diff_pair_width", "diff_pair_gap", "priority"):
        setattr(nc, f, next((getattr(p, f) for p in parts if getattr(p, f) is not None), None))
    return nc


# KiCad's built-in via drills (DEFAULT_VIA_DRILL, DEFAULT_UVIA_DRILL), for a board that names none at all
KICAD_VIA_DRILL, KICAD_UVIA_DRILL = 0.4, 0.1


def _default_via_drills(vias, nets, rules, tree):
    """Give each via written without a (drill) the drill KiCad gives it. KiCad 4 and 5 write a via's drill only
    when it differs from the default, and pcbnew then drills it with its net class's via (or microvia) drill
    (VIA::GetDrillValue). Read as 0, a barrel of no radius has no partial inductance (haslam.em: NaN, and the DC
    band's factor of a 2015 board failed as exactly singular) and no hole for the routers' clearances."""
    st = first(tree, "setup") or []
    for v in vias:
        if v.drill > 0:
            continue
        micro = v.type == "micro"
        net = nets.get(v.net)
        nc = rules.netclasses.get(net.netclass if net is not None else "Default") or rules.netclasses.get("Default")
        d = (nc.microvia_drill if micro else nc.via_drill) if nc is not None else None
        if not d:
            d = _f(value(st, "uvia_drill" if micro else "via_drill"), None)
        v.drill = float(d) if d else (KICAD_UVIA_DRILL if micro else KICAD_VIA_DRILL)


# ----------------------------------------------------------------------------- load
def _stroked(g, opens, rings):
    """Copper/mask area of a graphic shape: lines and arcs buffered by half the stroke width,
    closed shapes filled when KiCad fills them (polygons by default), else stroked."""
    st = first(g, "stroke")
    w = _f(value(st, "width") if st is not None else value(g, "width"), 0.0)
    fill = value(g, "fill")
    kind = g[0].split("_", 1)[-1]
    # pcbnew 10 (parsePCB_SHAPE): a circle or rect with no fill token and a 0 width is filled
    # (the legacy way to fill them; a custom pad's 0-width gr_circle lost 0.28 mm2 of copper
    # here), and any other shape left unfilled at width <= 0 gets the 0.1 mm default stroke
    filled = fill in ("solid", "yes") or (fill is None and (kind == "poly" or (kind in ("circle", "rect") and w <= 0)))
    if w <= 0 and not filled:
        w = 0.1
    out = []
    for pl in opens:
        if len(pl) >= 2 and w > 0:
            out.append(LineString(list(pl)).buffer(w / 2))
    for ring in rings:
        if filled:
            p = Polygon(ring).buffer(0)
            out.append(p.buffer(w / 2) if w > 0 else p)
        elif w > 0:
            out.append(LineString(ring).buffer(w / 2))
    return out


_MARGIN = {}


def margin_shapes(board):
    """The board's Margin-layer shapes as KiCad's DRC tests them for the copper-to-edge clearance
    (drc_test_provider_edge_clearance.cpp: Edge.Cuts at zero width, Margin at its stroke): each
    shape with its stroke (a 0.1 mm line reaches 0.05 mm past its centre line), filled shapes
    filled; one geometry, or None without any. The loader keeps no Margin graphics, so this reads
    the board file; cached per file version (path, size, modification time), so a file rewritten in
    place is read again."""
    path = getattr(board, "path", None)
    if not path:
        return None
    try:
        st = Path(path).stat()
        key = (str(path), st.st_size, st.st_mtime_ns)
    except OSError:
        return None
    if key not in _MARGIN:
        geoms = []
        try:
            for g in parse_board(Path(path).read_text(encoding="utf-8")):
                if type(g) is list and g and g[0] in GR_SHAPES and "Margin" in _shape_layers(g):
                    geoms += _stroked(g, *shape_pieces(g))
        except Exception:  # noqa: BLE001 (an unreadable board has no margin edges we can honour)
            geoms = []
        _MARGIN[key] = unary_union(geoms) if geoms else None
    return _MARGIN[key]


def _polys(shapes):
    u = unary_union(shapes) if shapes else None
    if u is None or u.is_empty:
        return []
    return [p for p in getattr(u, "geoms", [u]) if p.geom_type == "Polygon" and p.area > 0]


def _text_box(node):
    """A copper/mask text's area, approximated by its box: KiCad's stroke font advances about
    one glyph width per character; the stroke thickness pads every side."""
    txt = node[1] if len(node) > 1 and type(node[1]) is str else ""
    at = first(node, "at")
    if not txt or at is None:
        return None
    x, y = float(at[1]), float(at[2])
    rot = float(at[3]) if len(at) > 3 else 0.0
    eff = first(node, "effects")
    font = first(eff, "font") if eff is not None else None
    size = first(font, "size") if font is not None else None
    h = float(size[1]) if size is not None else 1.0
    wch = float(size[2]) if size is not None and len(size) > 2 else h
    th = _f(value(font, "thickness") if font is not None else None, 0.15 * h)
    lines = txt.replace("\\n", "\n").split("\n")
    w = max(len(s) for s in lines) * wch
    hh = len(lines) * h * 1.6 - 0.6 * h
    just = (first(eff, "justify") or [])[1:] if eff is not None else []
    x0 = 0.0 if "left" in just else (-w if "right" in just else -w / 2)
    y0 = 0.0 if "top" in just else (-hh if "bottom" in just else -hh / 2)
    from shapely import affinity
    # knockout text ((layer "B.Cu" knockout)) is copper around the glyphs: KiCad's bounding
    # hull of the text grown by GetKnockoutTextMargin = max(thickness / 2, height / 9)
    ly = first(node, "layer")
    m = max(th / 2, h / 9) if ly is not None and "knockout" in ly[2:] else 0.0
    b = box(x0 - th / 2 - m, y0 - th / 2 - m, x0 + w + th / 2 + m, y0 + hh + th / 2 + m)
    return affinity.translate(affinity.rotate(b, -rot, origin=(0, 0)), x, y)


def _board_graphics(tree, tol, warnings):
    """Board-level copper, mask and silkscreen graphics (gr_* shapes and gr_text) per layer,
    board frame."""
    by = {}
    for g in tree:
        if type(g) is not list or not g:
            continue
        for ly in _shape_layers(g):
            if not (ly.endswith(".Cu") or ly.endswith(".Mask") or ly in ("F.SilkS", "B.SilkS")):
                continue
            if g[0] in GR_SHAPES:
                try:
                    o, r = shape_pieces(g, tol)
                except (TypeError, ValueError, IndexError):
                    warnings.append(f"unreadable {ly} {g[0]}")
                    continue
                by.setdefault(ly, []).extend(_stroked(g, o, r))
            elif g[0] == "gr_text":
                b = _text_box(g)
                if b is not None:
                    # silkscreen text apart (an estimate haslam.place.exact.refine_silk_text replaces)
                    by.setdefault(ly + ":text" if ly.endswith("SilkS") else ly, []).append(b)
    return {ly: p for ly, p in ((ly, _polys(s)) for ly, s in by.items()) if p}



def _net_copper(tree, tol, rd):
    """Board-level copper shapes that carry a net, per net and layer (KiCad 8+ connects them)."""
    by = {}
    for g in tree:
        if type(g) is not list or not g or g[0] not in GR_SHAPES:
            continue
        net = rd.net(g)
        if not net:
            continue
        for ly in _shape_layers(g):
            if not ly.endswith(".Cu"):
                continue
            try:
                o, r = shape_pieces(g, tol)
            except (TypeError, ValueError, IndexError):
                continue
            by.setdefault(net, {}).setdefault(ly, []).extend(_stroked(g, o, r))
    return {n: {ly: p for ly, p in ((ly, _polys(s)) for ly, s in d.items()) if p} for n, d in by.items()}


def _netless_copper(tree, tol, rd):
    """Board-level copper without a net, per layer: gr_* shapes (artwork, marks) and texts (as their boxes)."""
    by = {}
    for g in tree:
        if type(g) is not list or not g or not (g[0] == "gr_text" or g[0] in GR_SHAPES and not rd.net(g)):
            continue
        for ly in _shape_layers(g):
            if not ly.endswith(".Cu"):
                continue
            try:
                if g[0] == "gr_text":
                    b = _text_box(g)
                    s = [b] if b is not None else []
                else:
                    s = _stroked(g, *shape_pieces(g, tol))
            except (TypeError, ValueError, IndexError):
                continue
            by.setdefault(ly, []).extend(s)
    return {ly: p for ly, p in ((ly, _polys(s)) for ly, s in by.items()) if p}


def _outline_pieces(tree, tol, warnings):
    opens, rings = [], []
    for g in tree:
        if type(g) is not list or not g or g[0] not in GR_SHAPES:
            continue
        if value(g, "layer") != "Edge.Cuts":
            continue
        try:
            o, r = shape_pieces(g, tol)
        except (TypeError, ValueError, IndexError):
            warnings.append(f"unreadable Edge.Cuts {g[0]}")
            continue
        opens += o
        rings += r
    return opens, rings


def _place_edges(fp):
    """A footprint's Edge.Cuts pieces at its pose, as open polylines."""
    out = []
    for ls in fp.edge_cuts:
        xy = transform_coords(list(ls.coords), fp.x, fp.y, fp.rot, fp.side)
        out.append([tuple(p) for p in xy.tolist()])
    return out


def _extent(fp):
    g = courtyard(fp, which="extent")
    if g:
        return unary_union(g)
    xy = fp_pads_xy(fp)
    if len(xy):
        return MultiPoint(xy.tolist())
    return Point(fp.x, fp.y)


def load(path, *, arc_tol=geom.ARC_TOL, rules=True):
    """_load (below), booked to the ledger's span "board_load" (haslam.budget.span)."""
    with span("board_load"):
        return _load(path, arc_tol=arc_tol, rules=rules)


def _load(path, *, arc_tol=geom.ARC_TOL, rules=True):
    """Read a .kicad_pcb (and its sibling .kicad_pro / .kicad_dru) into a Board."""
    path = Path(path)
    text = path.read_text(encoding="utf-8", errors="replace")
    tree = parse_board(text)
    return from_tree(tree, path, text_length=len(text), arc_tol=arc_tol, rules=rules)


def from_tree(tree, path, *, text_length, arc_tol=geom.ARC_TOL, rules=False, explicit_stack=False):
    """Build from an already parsed, legacy-normalized board expression.

    A caller that already verified the rule sources may pass its newly
    read Rules instead of asking to read the files again. The builder
    consumes its temporary net-class assignments.
    """
    if not tree or tree[0] not in ("kicad_pcb",):
        raise ValueError(f"{path}: not a KiCad board")
    rd = _Reader(tree, path, arc_tol, explicit_stack=explicit_stack)
    rd.keepouts, rd.zones, rd.fp_areas = [], [], []
    nodes = [n for n in tree if type(n) is list and n and n[0] in ("footprint", "module")]
    fps = [rd.footprint(n) for n in nodes]
    for fp, (key, flag_) in zip(fps, footprint_keys(nodes)):   # the footprint uuid is the part key
        if flag_:
            fp.flags.append(flag_)
        fp.uuid = key
    _split_clashing_refs(fps, rd.warnings)
    for fp, areas in rd.fp_areas:
        for a in areas:
            a.footprint = fp.uuid
    for node in tree:
        if type(node) is list and node and node[0] == "zone":
            rd.zone(node)
    tracks = [rd.track(n, False) for n in kids(tree, "segment")] + [rd.track(n, True) for n in kids(tree, "arc")]
    vias = [rd.via(n) for n in kids(tree, "via")]
    if work_mode():
        # KiCad writes tracks in UUID order, and a routed board's UUIDs are new on every import: the
        # file's order differs from run to run, and with it everything that iterates over the copper
        tracks.sort(key=lambda t: (t.layer, t.net, t.start, t.end, t.mid or (), t.width))
        vias.sort(key=lambda v: (v.x, v.y, v.net, v.size, v.drill))

    # outline: board-level Edge.Cuts decide what is on the board; on-board footprints'
    # Edge.Cuts (cut-outs, card edges) join the outline as pcbnew does
    opens, rings = _outline_pieces(tree, arc_tol, rd.warnings)
    base, info = geom.polygons(opens, rings, eps=CHAIN_EPS) if (opens or rings) else \
        ([], dict(open_ends=0, degenerate=0))
    dangling, degenerate = info["open_ends"], info["degenerate"]
    region = unary_union([Polygon(p.exterior) for p in base]) if base else None
    if dangling:
        # board-level chains left open: a footprint's Edge.Cuts close them (an RJ45 or card-edge
        # notch drawn by its footprint), so the closed pieces alone are not the board (piecol
        # cm5-minima: a 19 mm2 fragment, every part off the board); judge by the extent
        region = None
    bbox = None
    if region is None:
        pts = [q for pl in opens + rings for q in pl]
        for fp in fps:
            if fp.locked and fp.edge_cuts:
                pts += [q for pl in _place_edges(fp) for q in pl]
        if pts:
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            bbox = box(min(xs), min(ys), max(xs), max(ys))
    for fp in fps:
        if region is not None:
            fp.on_board = bool(region.intersects(_extent(fp)))
        elif bbox is not None:
            fp.on_board = bool(bbox.intersects(_extent(fp)))
    fp_edges = [pl for fp in fps if fp.on_board and fp.edge_cuts for pl in _place_edges(fp)]
    if fp_edges:
        outline, info = geom.polygons(opens + fp_edges, rings, eps=CHAIN_EPS)
        dangling, degenerate = info["open_ends"], info["degenerate"]
    else:
        outline = base
    if dangling:
        rd.warnings.append(f"Edge.Cuts: {dangling} chains do not close")
    if degenerate:
        rd.warnings.append(f"Edge.Cuts: {degenerate} closed contours without area dropped")
    if not outline:
        rd.warnings.append("no closed Edge.Cuts outline")

    rules_obj = rules if isinstance(rules, Rules) else read_rules(path, tree) if rules else Rules()
    nets = {}
    for name in rd.netname.values():
        if name:
            nets.setdefault(name, Net(name=name))
    for fp in fps:
        for p in fp.pads:
            if p.net:
                nets.setdefault(p.net, Net(name=p.net)).pads.append((fp.ref, p.number))
    for item in [*rd.zones, *tracks, *vias]:
        if item.net:
            nets.setdefault(item.net, Net(name=item.net))
    for n in nets.values():
        n.netclass = netclass_of(rules_obj, n.name)
        if n.netclass not in rules_obj.netclasses:
            rules_obj.netclasses[n.netclass] = _composite(rules_obj, n.netclass)
    for tmp in ("_assign", "_raw_classes"):
        if hasattr(rules_obj, tmp):
            delattr(rules_obj, tmp)
    _default_via_drills(vias, nets, rules_obj, tree)

    gen = value(tree, "generator", "") or ""
    gv = value(tree, "generator_version")
    charge("board_mb", text_length / 1e6)    # counted work: parsing, footprints' silk and pads into shapes
    return Board(path=str(path), version=rd.version, footprints=fps, nets=nets, outline=outline,
                 keepouts=rd.keepouts, zones=rd.zones, tracks=tracks, vias=vias, stackup=rd.stackup,
                 rules=rules_obj, generator=f"{gen} {gv}".strip() if gv else gen,
                 layers=dict(rd.layer_types), thickness=rd.stackup.thickness, warnings=rd.warnings,
                 graphics=_board_graphics(tree, arc_tol, rd.warnings), copper=_net_copper(tree, arc_tol, rd),
                 netless=_netless_copper(tree, arc_tol, rd))
