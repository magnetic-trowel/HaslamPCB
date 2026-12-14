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
    grid = thermal.Grid(board, fills, 0.1, 250000)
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


def perturbations(pair, cells, checks, step_mm=0.15):
    """Yield direct-solve requests. No derivative follows a moving contact.

    Only use short shifts retaining the landing. A legal courtyard can
    still produce an open, which the regular refill checks must reject.
    """
    from haslam.route.critical_recheck import pad_poly
    from haslam.stage import copper, poses

    if not np.isfinite(step_mm) or step_mm <= 0:
        raise ValueError("expected a positive displacement")
    module, path = pair
    board = load(str(path))
    fills = checks.fills(path)
    offsets = [(step_mm, 0), (-step_mm, 0), (0, step_mm), (0, -step_mm)]
    pads = unary_union([pad_poly(f, p) for f in board.footprints for p in f.pads])
    for cell in cells:
        info = copper.stage_info(board, cell)
        for fp in poses.movable(board, cell, info):
            if fp.ref in module.get("source", {}).get("held", []):
                continue
            if fp.side != info["layer"][0] or not fp.pads:
                continue
            scene = poses.Scene(board, cell, info, [fp], fills=fills)
            nets = tuple(sorted({p.net for p in fp.pads if p.net}))
            for dx, dy, angle in [(x, y, 0) for x, y in offsets] + [(0, 0, 90), (0, 0, -90)]:
                pose = fp.x + dx, fp.y + dy, fp.rot + angle
                if scene.legal(fp, *pose, []):
                    yield ("direct_pose", nets, 1., dict(layer=info["layer"], uuid=fp.uuid,
                                                 pose=pose, rotation=angle))
        for via in board.vias:
            if (via.locked or via.type != "through" or not info["gnd"]
                    or via.net != info["gnd"] or not via.uuid):
                continue
            for dx, dy in offsets:
                x, y = via.x + dx, via.y + dy
                if (np.hypot(dx, dy) < (via.size-via.drill)/2
                        and pads.distance(Point(x, y)) > via.size/2):
                    yield ("via", (via.net,), 1., dict(layer=via.layers[0], uuid=via.uuid, x=x, y=y))
    for key, row in feedback.paths(module):
        if key[0] != "dc_screen" and row["net"] not in {c.get("sw") for c in cells}:
            yield ("launch", (row["net"],), 1., None)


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


def loop_order(pair, cells, checks, *, facts, injection, scales, pitch, floor_W=1e-9, log=print,
               edge_cost=None):
    """Prefer calibrated loop gain. Use DC order for ties and unsupported edits.

    Pass an EdgeCost and scales=None for raw R/L with coupled charge relaxation.
    Only one switching window is supported. Never combine watts from the
    independent screens. No estimate here includes displaced copper on
    neighbouring nets, so a fresh layout solve is mandatory.
    """
    from haslam.stage import adjoint
    from haslam.stage.electrical_moves import LoopScreen, calibrated_loss, loop_priority

    moves = necks(pair, cells, checks, injection=injection)
    if not moves or len(cells) != 1:
        return moves
    module, path = pair
    cell = cells[0]["id"]
    w = adjoint.window(str(path), cell, intent=facts, pitch=pitch, nsub=1, log=log)
    current = module["quotes"][cell]["operating_point"]["I_switch"]
    if current is None or current <= 0 or not np.isclose(w.op_point["I_A"], current):
        raise ValueError("unmatched switching current")
    if edge_cost is None:
        screen = LoopScreen(w, adjoint.analyse(w, ("loss",), log=log))
    else:
        from haslam.stage.edge_moves import EdgeScreen
        if scales is not None:
            raise ValueError("loss calibration does not apply to edge ranking")
        analysis = adjoint.analyse(w, adjoint.OBJECTIVES, log=log)
        if analysis["static"] is None:
            return moves
        edge = EdgeScreen(w, analysis)
        screen = edge.loop
    tracks = {t.uuid: t for t in load(str(path)).tracks}

    def key(move):
        _, (net,), scale, q = move
        track = tracks[q["track"]]
        poly = LineString([track.start, track.end]).buffer(track.width * scale / 2)
        x0, y0, x1, y1 = poly.bounds
        if (net not in w.m.nets or x0 < w.win[0] or y0 < w.win[1]
                or x1 > w.win[2] or y1 > w.win[3]):
            q["unsupported"] = "outside loop window"
            return loop_priority(None, floor_W)
        layer = screen.layers.index(track.layer)
        target = w.m.nets.index(net)
        edits = {(layer, j, i): target for j, i in zip(*np.nonzero(w.m.cells_in(poly)))
                 if screen.lab[layer, j, i] != target}
        if edge_cost is not None:
            estimate = edge.score(edits, edge_cost)
            if estimate.valid:
                q["edge_delta"] = estimate.delta
                return loop_priority(estimate.delta["edge_W"], floor_W)
            q["unsupported"] = list(estimate.reasons)
            return loop_priority(None, floor_W)
        estimate = calibrated_loss(screen, edits, scales)
        if estimate.valid:
            q["loop_delta_W"] = estimate.delta["loss"]
            return loop_priority(estimate.delta["loss"], floor_W)
        q["unsupported"] = list(estimate.reasons)
        return loop_priority(None, floor_W)

    return sorted(moves, key=key)
