# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental segment widening for stage_feedback.refine(planner=...)."""
from copy import deepcopy

import numpy as np
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam.board.kicad_file import load
from haslam.board.model import poly_to_rings, rings_to_poly
from haslam.stage import dc_screen, feedback, thermal
from haslam.stage.copper import net_clearance
from haslam.stage.electrical_moves import Prediction, order, sheet_bounds


def neck_zone(board, net, scale, request, priority):
    track = next((t for t in board.tracks if t.uuid == request["track"] and t.net == net), None)
    if not track or track.locked or track.mid or scale <= 1:
        raise ValueError("invalid widening")
    poly = LineString([track.start, track.end]).buffer(track.width * scale / 2)
    if "profile" in request:
        shape = rings_to_poly(request["profile"])
        if (shape.is_empty or not shape.is_valid or shape.interiors
                or not poly.buffer(1e-7).covers(shape)
                or not shape.covers(LineString([track.start, track.end]))):
            raise ValueError("invalid constrained profile")
        poly = shape
    return (net, track.layer, poly_to_rings(poly), "stage-branch", priority + 1,
            board.rules.track_min, {"clearance": net_clearance(board, net)})


def necks(pair, cells, checks, *, injection=None, policy="sensitivity", seed=0,
          margin_mm=.025):
    """Use the worst fixed terminal stress on each output or phase separately.

    Estimate the local strip's fractional widening from available area.
    The parallel strip approximation is P_new/P_old = width_old/width_new.
    Refills can displace other pours. This estimate cannot decide acceptance.
    """
    module, path = pair
    board = load(str(path))
    fills = checks.fills(path)
    grid = thermal.Grid(board, fills, 0.1)
    ports = {e["net"]: e for e in module["escapes"]}
    switch = {c.get("sw") for c in cells}
    from haslam.stage.neck_profile import constrained_strip, local_gain, series_gain

    if not np.isfinite(margin_mm) or margin_mm < 0:
        raise ValueError("expected nonnegative clearance margin")
    protected = policy in ("protected", "local2d")
    barriers = {}
    existing_by_net = {}
    options = []
    for (field, _, net), row in feedback.paths(module):
        if net in switch or net not in ports or row.get("parallel_lands"):
            continue
        port = deepcopy(ports[net])
        if field == "dc_screen":
            if not injection:
                continue
            flow = {key: injection[key] for f in board.footprints for p in f.pads
                    if p.net == net and (key := f"{f.ref}.{p.number}") in injection}
        elif row.get("cases"):
            flow = max(row["cases"], key=lambda c: c["loss_W"])["injection"]
            port["port"]["current_A"] = row["load_A"]
        else:
            continue
        end = Point(port["port"]["x"], port["port"]["y"])
        heat = {l: np.zeros((grid.ny, grid.nx)) for l in grid.names}
        result, = dc_screen.screen(board, fills, [port], flow,
                                   heat_grid=grid.spec, heat_out=heat)
        if result["state"] != "nominal":
            continue
        for track in board.tracks:
            if track.net != net or track.locked or track.mid or not track.uuid:
                continue
            layer = track.layer
            line = LineString([track.start, track.end])
            if line.length <= grid.pitch:
                continue
            strip = line.buffer(track.width / 2, cap_style="flat")
            mask = grid.cells_in(strip)
            # Avoid treating barrel dissipation deposited at a via as sheet heat.
            if any(v.net == net and strip.distance(Point(v.x, v.y)) <= 1.5*grid.pitch
                   for v in board.vias):
                continue
            watts = float(heat[layer][mask].sum())
            if watts <= 0:
                continue
            if (layer, net) not in existing_by_net:
                existing_by_net[layer, net] = unary_union(grid.sites[layer, net])
            existing = existing_by_net[layer, net]
            if protected:
                if (layer, net) not in barriers:
                    gap = net_clearance(board, net)
                    barriers[layer, net] = unary_union([
                        unary_union(parts).buffer(max(gap, net_clearance(board, other)) + margin_mm)
                        for (side, other), parts in grid.sites.items()
                        if side == layer and other != net and parts
                    ])
                for scale in (1.6, 2.25, 3., 4.):
                    shape = constrained_strip(line, track.width, scale, barriers[layer, net])
                    if shape is None:
                        continue
                    area = shape.difference(existing).area
                    if area < grid.pitch**2:
                        continue
                    model = "series"
                    if policy == "local2d":
                        try:
                            gain = local_gain(line, track.width, scale, existing, shape)
                            model = "local2d"
                        except ValueError:
                            model = "series_fallback"
                    if model != "local2d":
                        gain = series_gain(line, track.width, scale, existing, shape)
                    if gain <= 1e-6:
                        continue
                    request = dict(track=track.uuid, layer=layer, predicted_W=-watts * gain,
                                   added_mm2=area, local_W=watts, stress=field,
                                   profile=poly_to_rings(shape), margin_mm=margin_mm, model=model)
                    options.append((("neck", (net,), scale, request), line.distance(end), watts))
                continue
            for scale in (1.25, 1.6, 2.25):
                area = line.buffer(track.width*scale/2, cap_style="flat").difference(existing).area
                if area < grid.pitch**2:
                    continue
                fraction = area / strip.area
                # Fixed-flow estimate for the strip model only.
                _, predicted = sheet_bounds([watts], [fraction])
                request = dict(track=track.uuid, layer=layer, predicted_W=predicted,
                               added_mm2=area, local_W=watts, stress=field)
                options.append((("neck", (net,), scale, request), line.distance(end), watts))

    def predict(move):
        q = move[3]
        return Prediction({"sheet": q["predicted_W"]}, q["added_mm2"], 0)

    return order(options, predict, "sheet", policy="sensitivity" if protected else policy, seed=seed)


def clearance_retry(pair, cells, checks, injection, move):
    """Rebuild one previously clipped proposal from the unchanged incumbent."""
    _, nets, scale, q = move
    policy = "local2d" if q.get("model") == "local2d" else "protected"
    for candidate in necks(pair, cells, checks, injection=injection,
                           policy=policy, margin_mm=.1):
        _, targets, width, request = candidate
        if (tuple(targets) == tuple(nets) and width == scale and request["track"] == q["track"]
                and request["stress"] == q["stress"]
                and not rings_to_poly(request["profile"]).equals(rings_to_poly(q["profile"]))):
            return candidate
    return None


def relocate(src, dst, board, kind, request):
    """Materialize a generated proposal on an isolated copy for validation."""
    from haslam.board import pcbnew_io
    from haslam.route import critical_write

    uid = request["uuid"]
    path = critical_write.stage(src, dst, "trial")
    if kind == "direct_pose":
        fp = next((f for f in board.footprints if f.uuid == uid), None)
        if not fp or fp.locked:
            raise ValueError("missing or locked footprint")
        pcbnew_io.write_poses(str(src), str(path), {uid: (*request["pose"], fp.side)})
    elif kind == "via":
        via = next((v for v in board.vias if v.uuid == uid), None)
        if not via or via.locked or via.type != "through":
            raise ValueError("missing or protected via")
        from haslam.route.critical_recheck import pad_poly

        point = Point(request["x"], request["y"])
        if any(point.distance(pad_poly(f, p)) <= via.size/2 for f in board.footprints for p in f.pads):
            raise ValueError("via touches a pad")
        critical_write.edit(path, path, remove=[uid])
        critical_write.append_items(path, path, vias=[
            (via.net, request["x"], request["y"], via.size, via.drill, uid, False)
        ])
    else:
        raise ValueError(kind)
    return path
