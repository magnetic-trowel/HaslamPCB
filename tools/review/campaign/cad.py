# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolated KiCad writer. Invoke with source, destination and one JSON object."""
from collections import Counter
import json
import math
from pathlib import Path
import sys

import pcbnew as k


def fields(obj, allowed, required=()):
    if not isinstance(obj, dict) or obj.keys() - set(allowed) or set(required) - obj.keys():
        raise ValueError(f"expected fields {sorted(allowed)}, required {sorted(required)}")


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate edit field")
    return result


def net_list(request, key):
    names = request.get(key, [])
    if not isinstance(names, list) or any(not isinstance(n, str) or not n for n in names):
        raise ValueError(f"{key} must list net names")
    return set(names)


def protected_fills(board, protected):
    """Track protected copper edges independent of island order and ring start."""
    edges = Counter()
    if not protected:
        return edges
    for zone in board.Zones():
        net = zone.GetNetname()
        if net not in protected or zone.GetIsRuleArea():
            continue
        for layer in board.GetEnabledLayers().CuStack():
            if not zone.IsOnLayer(layer) or not zone.HasFilledPolysForLayer(layer):
                continue
            polys = k.SHAPE_POLY_SET(zone.GetFilledPolysList(layer))
            polys.Unfracture()
            for i in range(polys.OutlineCount()):
                rings = [polys.Outline(i), *(polys.Hole(i, j) for j in range(polys.HoleCount(i)))]
                for ring in rings:
                    pts = [(ring.CPoint(j).x, ring.CPoint(j).y) for j in range(ring.PointCount())]
                    for a, b in zip(pts, pts[1:]+pts[:1]):
                        if a != b:
                            edges[net, layer, min(a,b), max(a,b)] += 1
    return edges


def number(v):
    if type(v) not in (float, int) or not math.isfinite(v):
        raise ValueError("expected a finite number")
    return v


def mm(v, positive=False):
    n = round(number(v)*1_000_000)
    if abs(n) >= 2**31 or (positive and n <= 0):
        raise ValueError("invalid board dimension")
    return n


def xy(point):
    if not isinstance(point, list) or len(point) != 2:
        raise ValueError("expected [x,y]")
    return tuple(map(mm, point))


def polygon(points):
    if not isinstance(points, list) or not 3 <= len(points) <= 512:
        raise ValueError("expected an open ring with 3 to 512 vertices")
    pts = list(map(xy, points))
    if len(set(pts)) != len(pts):
        raise ValueError("duplicate vertices")

    def turn(a, b, c):
        return (b[0]-a[0])*(c[1]-a[1]) - (b[1]-a[1])*(c[0]-a[0])

    edges = list(zip(pts, pts[1:]+pts[:1]))
    for i, (a, b) in enumerate(edges):
        if not turn(pts[i-1], a, b):
            raise ValueError("collinear vertices")
        for c, d in edges[i+2:]:
            if d == a:
                continue
            if any(max(a[j], b[j]) < min(c[j], d[j]) or max(c[j], d[j]) < min(a[j], b[j])
                   for j in (0, 1)):
                continue
            if turn(a,b,c)*turn(a,b,d) <= 0 and turn(c,d,a)*turn(c,d,b) <= 0:
                raise ValueError("self-intersecting ring")
    return pts


def additions(board, geometry, *, permitted=None):
    fields(geometry, {"tracks", "vias", "pours", "pending"})
    pending = geometry.get("pending", [])
    if not isinstance(pending, list) or not all(isinstance(x, str) for x in pending):
        raise ValueError("expected pending check names")
    schema = {"tracks": {"net", "layer", "start", "end", "width"},
              "vias": {"net", "at", "size", "drill", "layers"},
              "pours": {"net", "layer", "ring"}}
    layers = {board.GetStandardLayerName(l): l for l in board.GetEnabledLayers().CuStack()}
    count = 0
    for kind, keys in schema.items():
        rows = geometry.get(kind, [])
        if not isinstance(rows, list):
            raise ValueError("expected array")
        for row in rows:
            fields(row, keys, keys)
            net = row["net"]
            if not isinstance(net, str) or not net or not board.FindNet(net):
                raise ValueError("unknown net")
            if permitted is not None and not permitted(net):
                raise ValueError("protected geometry net")
            if kind != "vias" and (not isinstance(row["layer"], str) or row["layer"] not in layers):
                raise ValueError("unknown copper layer")
            if kind == "tracks":
                obj = k.PCB_TRACK(board)
                a, b = xy(row["start"]), xy(row["end"])
                if a == b:
                    raise ValueError("coincident ends")
                obj.SetStart(k.VECTOR2I(*a))
                obj.SetEnd(k.VECTOR2I(*b))
                obj.SetWidth(mm(row["width"], True))
            elif kind == "vias":
                size, drill = mm(row["size"], True), mm(row["drill"], True)
                if row["layers"] != ["F.Cu", "B.Cu"] or drill >= size:
                    raise ValueError("expected a plated through via")
                obj = k.PCB_VIA(board)
                obj.SetPosition(k.VECTOR2I(*xy(row["at"])))
                obj.SetWidth(size)
                obj.SetDrill(drill)
            else:
                obj = k.ZONE(board)
                obj.SetPadConnection(k.ZONE_CONNECTION_FULL)
                obj.SetAssignedPriority(1+max((z.GetAssignedPriority() for z in board.Zones()), default=0))
                outline = obj.Outline()
                outline.NewOutline()
                for x, y in polygon(row["ring"]):
                    outline.Append(x, y)
            if kind != "vias":
                obj.SetLayer(layers[row["layer"]])
            obj.SetNet(board.FindNet(net))
            board.Add(obj)
            count += 1
    if not count:
        raise ValueError("empty geometry")


def edit(src, dst, request):
    if Path(src).resolve() == Path(dst).resolve() or (Path(dst).exists() and Path(src).samefile(dst)):
        raise ValueError("separate destination required")
    fields(request, {"place", "reset_routes", "width", "tracks", "geometry",
                     "preserve_nets", "editable_nets"})
    board = k.LoadBoard(src)
    if not board:
        raise ValueError("cannot load board")
    protected = net_list(request, "preserve_nets")
    editable = net_list(request, "editable_nets") if "editable_nets" in request else None
    if any(not board.FindNet(n) for n in protected):
        raise ValueError("unknown protected net")
    before = protected_fills(board, protected)

    def permitted(net):
        return net not in protected and (editable is None or net in editable)

    place, widths, tracks = [request.get(key, {}) for key in ("place", "width", "tracks")]
    if not all(isinstance(v, dict) for v in (place, widths, tracks)):
        raise ValueError("expected edit objects")
    for ref, pose in place.items():
        matches = [f for f in board.GetFootprints() if f.GetReference() == ref]
        if len(matches) != 1 or matches[0].IsLocked() or not isinstance(pose, list) or len(pose) != 3:
            raise ValueError(f"invalid placement or locked, unknown or ambiguous reference {ref}")
        if protected and any(p.GetNetname() in protected for p in matches[0].Pads()):
            raise ValueError("placement moves a protected contact")
        matches[0].SetPosition(k.VECTOR2I(*xy(pose[:2])))
        matches[0].SetOrientationDegrees(number(pose[2]) % 360)

    reset = request.get("reset_routes", False)
    if type(reset) is not bool:
        raise ValueError("expected boolean reset_routes")
    seen, used = set(), set()
    items = list(board.GetTracks())
    prefixes = Counter(item.m_Uuid.AsString()[:8] for item in items)
    if any(prefixes[key] != 1 for key in tracks):
        raise ValueError("unknown or ambiguous track prefix")
    for item in items:
        if reset:
            if not permitted(item.GetNetname()):
                raise ValueError("reset would remove protected copper")
            board.Remove(item)
            continue
        if isinstance(item, k.PCB_VIA) or item.IsLocked():
            continue
        net, uid = item.GetNetname(), item.m_Uuid.AsString()[:8]
        if (uid in tracks or net in widths) and (not net or not permitted(net)):
            raise ValueError("protected track")
        if uid in tracks:
            seen.add(uid)
            item.SetWidth(mm(tracks[uid], True))
        elif net in widths:
            used.add(net)
            item.SetWidth(mm(widths[net], True))
    if tracks.keys() - seen or widths.keys() - used:
        raise ValueError("unused width or track edits")
    if "geometry" in request:
        additions(board, request["geometry"], permitted=permitted)
    if k.ZONE_FILLER(board).Fill(board.Zones()) is False:
        raise RuntimeError("zone fill failed")
    if before != protected_fills(board, protected):
        raise ValueError("refill changed a protected plane")
    if k.SaveBoard(dst, board) is False:
        raise RuntimeError("save failed")


if __name__ == "__main__":
    source, destination, payload = sys.argv[1:]
    edit(source, destination, json.loads(payload, object_pairs_hook=unique))
