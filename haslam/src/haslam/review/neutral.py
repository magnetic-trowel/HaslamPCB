# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Strict board-space interchange for the read-only review parser."""
import json
import math

from shapely import Polygon
from haslam.board.transform import rotate


def _object(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate JSON field")
    return row


def _fields(obj, required, optional=""):
    if (not isinstance(obj, dict) or set(required.split()) - obj.keys()
            or obj.keys() - set((required+" "+optional).split())):
        raise ValueError(f"expected {required}, optional {optional!r}")


def _num(x, positive=False):
    if type(x) not in (int, float) or abs(x) > 1.7976931348623157e308 or not math.isfinite(x) or (positive and x <= 0):
        raise ValueError("invalid dimension or coordinate")
    return x


def _point(p, positive=False):
    if not isinstance(p, list) or len(p) != 2:
        raise ValueError("expected an x,y pair")
    return " ".join(str(_num(v, positive)) for v in p)


def _q(s):
    if not isinstance(s, str) or not s.strip() or not s.isprintable():
        raise ValueError("expected a printable name")
    return json.dumps(s, ensure_ascii=False)


def _lock(row):
    if type(row.get("locked", False)) is not bool:
        raise ValueError("expected boolean locked")
    return "(locked yes)" if row.get("locked") else ""


def _ring(points, local=_point):
    if not isinstance(points, list) or len(points) < 3:
        raise ValueError("expected polygon ring")
    for point in points:
        _point(point)
    if not Polygon(points).is_valid:
        raise ValueError("invalid polygon")
    return "".join(f"(xy {local(point)})" for point in points)


def to_kicad(raw: bytes) -> str:
    """Build parser input in memory. All user text is quoted or enumerated."""
    b = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
    _fields(b, "schema units layers dielectrics pads tracks vias", "fills components outline keepouts")
    if b["schema"] != "haslam.review.board/1" or b["units"] != "mm":
        raise ValueError("expected haslam.review.board/1 in mm")
    if not all(isinstance(b.get(k, []), list) for k in "layers dielectrics pads tracks vias fills components keepouts".split()):
        raise ValueError("expected arrays of board objects")
    n = len(b["layers"])
    if n < 2 or len(b["dielectrics"]) != n-1:
        raise ValueError("expected one dielectric per gap")
    names = ["F.Cu", *(f"In{i}.Cu" for i in range(1, n-1)), "B.Cu"]
    stack, thickness = [], 0.
    for i, cu in enumerate(b["layers"]):
        _fields(cu, "name copper_mm")
        if cu["name"] != names[i]:
            raise ValueError(f"expected layer {names[i]}")
        t = _num(cu["copper_mm"], True)
        thickness += t
        stack.append(f'(layer "{names[i]}" (type "copper")(thickness {t}))')
        if i < n-1:
            d = b["dielectrics"][i]
            _fields(d, "gap_mm er")
            h, er = _num(d["gap_mm"], True), _num(d["er"], True)
            if er < 1:
                raise ValueError("relative permittivity below one")
            thickness += h
            stack.append(f'(layer "dielectric {i+1}" (type "core")(thickness {h})(epsilon_r {er}))')
    table = "".join(f'({i} "{name}" signal)' for i, name in enumerate(names))
    out = [f'(kicad_pcb (version 20260101)(general (thickness {_num(thickness)}))',
           f'(layers {table})(setup (stackup {"".join(stack)}))']

    def layer(name):
        if name not in names:
            raise ValueError("undeclared copper layer")
        return _q(name)

    if "outline" in b:
        out.append(f'(gr_poly (pts {_ring(b["outline"])})(layer "Edge.Cuts")(width 0.05))')
    parts, components = {}, {}
    for c in b.get("components", []):
        _fields(c, "ref side at angle_deg", "locked courtyard lib_id value")
        ref = _q(c["ref"])
        if ref in components or c["side"] not in ("F", "B"):
            raise ValueError("duplicate component or invalid side")
        _point(c["at"])
        _num(c["angle_deg"])
        components[ref] = c
        parts[ref] = []

    def local(point, c):
        if not c:
            return _point(point)
        x, y = c["at"]
        return _point(list(rotate(point[0]-x, point[1]-y, -c["angle_deg"])))

    terminals, pad_layers = set(), {}
    for p in b["pads"]:
        _fields(p, "ref pin net at size shape layer", "angle_deg drill")
        ref, pin, net = map(_q, (p["ref"], p["pin"], p["net"]))
        key = p["ref"]+"."+p["pin"]
        if key in terminals:
            raise ValueError("ambiguous ref.pin")
        terminals.add(key)
        _point(p["at"])
        at, size = local(p["at"], components.get(ref)), _point(p["size"], True)
        shape = p["shape"]
        if shape not in ("rect", "oval", "circle") or (shape == "circle" and p["size"][0] != p["size"][1]):
            raise ValueError("unsupported pad shape or dimensions")
        if p["layer"] == "*.Cu":
            if "drill" not in p or _num(p["drill"], True) >= min(p["size"]):
                raise ValueError("plated pad needs a smaller drill")
            kind, ly, drill = "thru_hole", '"*.Cu"', f'(drill {p["drill"]})'
        else:
            if "drill" in p:
                raise ValueError("SMD pad cannot have drill")
            kind, ly, drill = "smd", layer(p["layer"]), ""
        pad_layers.setdefault(ref, set()).add(p["layer"])
        angle = _num(p.get("angle_deg", 0))
        parts.setdefault(ref, []).append(f'(pad {pin} {kind} {shape}(at {at} {angle})(size {size})'
                                         f'{drill}(layers {ly})(net {net}))')
    for i, k in enumerate(b.get("keepouts", [])):
        _fields(k, "layer ring forbid", "owner")
        forbid = k["forbid"]
        if not isinstance(forbid, list) or not forbid or any(
                item not in ("footprints", "pads", "tracks", "vias", "copperpour") for item in forbid):
            raise ValueError("expected keepout restrictions")
        rules = "".join(f"({item} not_allowed)" for item in forbid)
        zone = (f'(zone (uuid "keepout-{i}")(layer {layer(k["layer"])})(keepout {rules})'
                f'(polygon (pts {_ring(k["ring"])})))')
        if "owner" in k:
            owner = _q(k["owner"])
            if owner not in parts:
                raise ValueError("unknown keepout owner")
            parts[owner].append(zone)
        else:
            out.append(zone)
    for ref, children in parts.items():
        c = components.get(ref, {})
        side = c.get("side", "B" if pad_layers.get(ref) == {"B.Cu"} else "F")
        if "courtyard" in c:
            ring = _ring(c["courtyard"], lambda point: local(point, c))
            children.append(f'(fp_poly (pts {ring})(layer "{side}.CrtYd")(width 0.05))')
        at = _point(c.get("at", [0, 0]))
        value = f'(property "Value" {_q(c["value"])})' if "value" in c else ""
        lib_id = _q(c.get("lib_id", "Snapshot"))
        attrs = "" if c else '(attr haslam_pose_unknown)'
        out.append(f'(footprint {lib_id}(layer "{side}.Cu")(at {at} {c.get("angle_deg",0)})'
                   f'(property "Reference" {ref}){value}{attrs}{_lock(c)}{"".join(children)})')
    for i, t in enumerate(b["tracks"]):
        _fields(t, "net layer start end width", "locked mid")
        start, end = _point(t["start"]), _point(t["end"])
        if t["start"] == t["end"]:
            raise ValueError("coincident track ends")
        kind, mid = "segment", ""
        if "mid" in t:
            kind, mid = "arc", f'(mid {_point(t["mid"])})'
            if not Polygon([t["start"], t["mid"], t["end"]]).area:
                raise ValueError("degenerate arc")
        out.append(f'({kind} (uuid "track-{i}")(start {start}){mid}(end {end})(width {_num(t["width"], True)})'
                   f'(layer {layer(t["layer"])})(net {_q(t["net"])}){_lock(t)})')
    for i, v in enumerate(b["vias"]):
        _fields(v, "net at size drill layers", "locked")
        if not isinstance(v["layers"], list) or len(v["layers"]) != 2:
            raise ValueError("expected two via span endpoints")
        a, z = v["layers"]
        span = f'{layer(a)} {layer(z)}'
        if names.index(a) >= names.index(z) or _num(v["drill"], True) >= _num(v["size"], True):
            raise ValueError("invalid via span or drill")
        out.append(f'(via (uuid "via-{i}")(at {_point(v["at"])})(size {v["size"]})(drill {v["drill"]})'
                   f'(layers {span})(net {_q(v["net"])}){_lock(v)})')
    for i, f in enumerate(b.get("fills", [])):
        _fields(f, "layer net ring", "holes")
        holes = f.get("holes", [])
        if not isinstance(holes, list):
            raise ValueError("expected array of holes")
        points = []
        for ring in [f["ring"], *holes]:
            if not isinstance(ring, list) or len(ring) < 3:
                raise ValueError("expected polygon ring")
            xy = [f'(xy {_point(p)})' for p in ring]
            points.extend([*xy, xy[0]])
            if points[-1] != points[0]:
                points.append(points[0])  # zero-width bridge back from each hole
        polygon = Polygon(f["ring"], holes)
        if polygon.is_empty or not polygon.is_valid:
            raise ValueError("invalid fill polygon")
        ly = layer(f["layer"])
        out.append(f'(zone (uuid "fill-{i}")(layer {ly})(net {_q(f["net"])})'
                   f'(filled_polygon (layer {ly})(pts {"".join(points)})))')
    return "\n".join(out)+")"
