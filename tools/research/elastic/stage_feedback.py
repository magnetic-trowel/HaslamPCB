# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the same coupled refinement used at power-stage handoff on saved designs."""

import json
import os
import math
import time
from collections import Counter
from copy import copy, deepcopy
from pathlib import Path

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.board.model import poly_to_rings
from haslam.physics.feeds import pad_currents
from haslam.route import critical_write, drc
from haslam.stage import dc_screen, escape, feedback, flare, interface, thermal, wire
from haslam.stage.copper import net_clearance
from stage_capacity import annotate
from stage_synth import export, measured_quotes, source_circuit


class Displaced(ValueError):
    def __init__(self, nets):
        self.nets = nets
        super().__init__(f"cannot reconnect displaced nets {nets}")


def reroute(path, b, tracks, exits, aim, permissions, *, obligations=None, record=None):
    """Reconnect displaced trees after reserving the high-current launch."""
    from haslam.stage.copper import _track_geom
    from haslam.stage.launch import terminal_faces
    from shapely.geometry import LineString, Point

    changed = {t[0] for t in tracks}

    def clashes(n, l, g):
        return n not in changed and any(
            (l is None or layer == l)
            and LineString([x, y]).distance(g)
            < w / 2 + max(net_clearance(b, n), net_clearance(b, net)) + 0.005
            for net, layer, w, x, y in tracks
        )

    rip = {t.net for t in b.tracks if clashes(t.net, t.layer, _track_geom(t))}
    rip.update(
        v.net
        for v in b.vias
        if clashes(v.net, None, Point(v.x, v.y).buffer(v.size / 2))
    )
    if not rip:
        return
    if obligations is not None and not rip <= obligations.keys():
        raise ValueError("protected tree intersects launch")
    if obligations is not None:
        from haslam.stage.copper import _remove_zones
        record["obligations"] = sorted(rip)
        obsolete = [z for z in b.zones if z.net in rip]
        if any(z.locked or z.footprint or not z.uuid or z.name != "stage-port" for z in obsolete):
            raise ValueError("protected zone intersects launch")
        _remove_zones(path, path, [z.uuid for z in obsolete])
    objects = [t for t in [*b.tracks, *b.vias] if t.net in rip]
    if any(t.locked for t in objects):
        raise ValueError("locked obstacle")
    critical_write.edit(path, path, remove=[t.uuid for t in objects])
    b = load(str(path))
    ports = {e["net"]: e for e in exits}
    names = {p.net for f in b.footprints for p in f.pads if p.net}
    info = {
        "fps": terminal_faces(b, b.footprints),
        "nets": [],
        "layer": b.stackup.copper[0],
    }
    region = wire.envelope(b, b.stackup.copper).buffer(0.25)
    ch = escape.channels(
        b,
        info,
        region,
        grid=0.05,
        skip=names - rip,
        internal=rip - ports.keys(),
        currents={n: e["port"]["current_A"] for n, e in ports.items()},
        approach=aim,
        allow_vip=permissions,
        joint=True,
        compact=True,
        planar=rip if obligations is not None else (),
        min_widths=obligations,
    )
    if any(e["walled"] for e in ch["nets"]):
        missing = sorted(e["net"] for e in ch["nets"] if e["walled"])
        raise Displaced(missing)
    if obligations is not None:
        if ch["vias"] or {e["net"] for e in ch["nets"] if e.get("port")} != rip:
            raise ValueError("lost displaced stub or added transition")
        if any(layer != ports[n]["port"]["layer"] or w + 1e-6 < obligations[n]
               for n, layer, w, *_ in ch["tracks"]):
            raise ValueError("displaced stub lost width or changed surface")
    wire.split_ports(ch)
    with critical_write.seeded_uuids(
        critical_write.uuid_seed(path.read_bytes().hex(), ch)
    ):
        interface._write_channels(path, ch)
    for e in ch["nets"]:
        n = e["net"]
        if n in ports:
            old = ports[n]
            old.update(
                previous_port=old["port"],
                port=e["port"],
                length_mm=e["length_mm"],
                w_mm=e["port"]["w_mm"],
                vias=e["vias"],
            )
    return sorted(rip)


def build_move(src, dst, m, move, aim, permissions, gaps, keep=(), *, spread_limit=None,
               joint=None, record=None, extension_mm=0.):
    kind, nets, scale, request = move
    b = load(str(src))
    exits = deepcopy(m["escapes"])
    rows = {k[2]: r for k, r in feedback.paths(m) if k[0] != "dc_screen"}
    tracks, zones = [], []
    stitches = []
    priority = max([z.priority or 0 for z in b.zones] + [0])
    if kind in ("direct_pose", "via"):
        from stage_electrical import relocate

        return relocate(src, dst, b, kind, request), exits
    if kind == "neck":
        from stage_electrical import neck_zone

        zones.append(neck_zone(b, nets[0], scale, request, priority))
    elif request:
        a = b.footprint(m["anchor"]["ref"])
        proposal = thermal.placed(
            request,
            lambda g: transform.place_geom(g, a.x, a.y, a.rot, a.side),
            (lambda l: transform.flip_layer(l, len(b.stackup.copper)))
            if a.side == "B"
            else None,
        )
        n, layer = proposal["net"], proposal["layer"]
        shapes = proposal["geometry"]
        stitches = [(n, *v["xy"], v["size_mm"], v["drill_mm"]) for v in proposal.get("stitches", ())]
        if kind == "infill" or spread_limit is not None:
            # Keep the current copper envelope. An unbounded spreader moves
            # the perimeter test even on layers with no signal exits.
            from haslam.route.critical_recheck import fills_of
            from shapely.ops import unary_union

            fills = fills_of(str(src))
            grid = thermal.Grid(b, fills, m["thermal"]["pitch_mm"])
            previous = unary_union(grid.sites[layer, n])
            envelope = unary_union(
                [g for ss in grid.sites.values() for g in ss]
            ).convex_hull
            if spread_limit is not None:
                envelope = envelope.intersection(spread_limit)
            shapes = [
                g
                for s in shapes
                for g in thermal._polys(s.intersection(envelope))
                if g.intersection(previous).area > 1e-6
                and g.difference(previous).area > grid.pitch**2
            ]
        for poly in shapes:
            zones.append(
                (
                    n,
                    layer,
                    poly_to_rings(poly),
                    "stage-spread",
                    priority + len(zones) + 1,
                    b.rules.track_min or escape._spec(b, n)[0],
                    {"clearance": net_clearance(b, n)},
                )
            )
    path = critical_write.stage(src, dst, "trial")
    if kind == "fanout_extend":
        from haslam.stage import fanout

        tracks = fanout.extend(b, exits, nets, extension_mm, scale, rows, .85 * feedback.DT_MAX_K)
    if kind == "fanout":
        from haslam.stage import fanout

        drop, tracks = fanout.propose(b, exits, rows, nets, scale)
        critical_write.edit(path, path, remove=drop)
    if kind in ("launch", "reopen", "flare", "crossing", "link"):
        # Remove obsolete stubs only where a single land owns the entire exit.
        single = {
            n
            for n in nets
            if sum(p.net == n for fp in b.footprints for p in fp.pads) == 1
        }
        drop = [
            t.uuid for t in [*b.tracks, *b.vias] if t.net in single and not t.locked
        ]
        # Remove only the generated, unlocked landing disks on the stubs
        # being replaced. A leftover disk becomes a floating copper island.
        obsolete = {
            z.uuid
            for z in b.zones
            if z.net in single
            and z.name == "stage-port"
            and not z.locked
            and not z.footprint
            and z.uuid
        }
        if drop:
            critical_write.edit(path, path, remove=drop)
            if obsolete:
                text = path.read_text(encoding="utf-8")
                for _, start, end in reversed(critical_write._blocks(text, ["zone"])):
                    if critical_write._uuid_of(text[start:end]) in obsolete:
                        text = text[:start] + text[end:]
                path.write_text(text, encoding="utf-8")
            b = load(str(path))
        routing = copy(b)
        if kind in ("reopen", "flare", "crossing"):
            routing.tracks = [
                t for t in b.tracks if t.net in nets or t.net in keep or t.locked
            ]
            routing.vias = [
                v for v in b.vias if v.net in nets or v.net in keep or v.locked
            ]
        if joint is not None and joint["strategy"] == "move_stubs":
            routing.tracks = [t for t in b.tracks if t.net not in joint["release"]]
        for n in reversed(nets) if gaps else nets:
            e = next(x for x in exits if x["net"] == n)
            p = e["port"]
            options = {"envelope": spread_limit} if kind == "link" else {}
            if joint is not None and joint["strategy"] == "reuse_area":
                # Permit a different hull shape inside the board. The measured
                # area gate, board outline and real clearance rules still apply.
                options = {}
            burst = flare.launch(routing, rows[n], p, tracks, aim.get(n), scale, gaps, **options)
            tracks.extend(burst)
            _, l, w, _, (x, y) = burst[-1]
            e.update(
                previous_port=p,
                port=dict(p, x=x, y=y, w_mm=w, layer=l),
                w_mm=w,
                length_mm=sum(math.dist(t.start, t.end) for t in b.tracks if t.net == n)
                + sum(math.dist(t[3], t[4]) for t in burst),
                vias=sum(v.net == n for v in b.vias),
            )
    if kind in ("flare", "crossing"):
        from shapely.geometry import LineString
        from shapely.ops import unary_union

        for n in nets:
            launch = [t for t in tracks if t[0] == n]
            layer = launch[0][1]
            line = unary_union([LineString([a, z]) for _, _, _, a, z in launch])
            shape = line.buffer(max(t[2] for t in launch) * 0.62)
            zones.append(
                (
                    n,
                    layer,
                    poly_to_rings(shape),
                    "stage-flare",
                    priority + len(zones) + 1,
                    b.rules.track_min,
                    {"clearance": net_clearance(b, n)},
                )
            )
    if kind == "link":
        from haslam.stage.corridor_forces import links
        for n, layer, poly in links(b, [rows[n] for n in nets], spread_limit):
            zones.append((n, layer, poly_to_rings(poly), "stage-link", priority + len(zones) + 1,
                          b.rules.track_min or escape._spec(b, n)[0],
                          {"clearance": net_clearance(b, n)}))
        if not zones:
            raise ValueError("no common terminal surface")
    if kind == "grow":
        widths = {
            n: max(rows[n]["port_width_mm"], rows[n]["full_output_width_mm"])
            * max(
                scale,
                math.sqrt(
                    (rows[n]["rise_K"] + rows[n]["rise_delta_K"]) / feedback.DT_MAX_K
                ),
            )
            for n in nets
        }
        zones.extend(wire.reinforce(b, widths, priority + len(zones)))
        if not request and feedback.redundant_growth(b.zones, zones):
            raise ValueError("branch already covered")
    if not zones and not tracks and not stitches:
        raise ValueError("no connected copper edit")
    with critical_write.seeded_uuids(
        critical_write.uuid_seed(src.read_bytes().hex(), [tracks, zones, stitches] if stitches else [tracks, zones])
    ):
        critical_write.append_items(
            path,
            path,
            tracks=[(*t, critical_write.new_uuid(), False) for t in tracks],
            zones=zones,
            vias=[(*v, critical_write.new_uuid(), False) for v in stitches],
        )
    if kind in ("reopen", "flare", "crossing"):
        reroute(path, b, tracks, exits, aim, permissions)
    if joint is not None and joint["strategy"] == "move_stubs":
        record["reconnected"] = reroute(path, b, tracks, exits, aim, permissions,
                                         obligations=joint["release"], record=record) or []
    if kind == "crossing":
        flare.bridge_crossing(path, exits, nets, aim)
    return path, exits


def refine(
    pair,
    full,
    facts,
    cells,
    checks,
    heat,
    directory,
    limit,
    *,
    aim=None,
    expired=lambda: False,
    pose_mode=None,
    pose_seed=0,
    paired_sampling=None,
    slides=(),
    retain_pose_copper=False,
    probe_pose=False,
    loop_guard=None,
    planner=None,
    exploration_config=None,
    host_check=None,
    promotions=None,
    options_for=None,
):
    if host_check is not None and exploration_config is None:
        raise ValueError("host check requires exploratory search")
    if exploration_config is None and (promotions is not None or options_for is not None):
        raise ValueError("branch requires exploratory search")
    seed, source = pair
    if seed.get("cell_stress") or not limit or expired():
        return pair
    aim = aim or {}
    source = Path(source)
    seed = deepcopy(seed)
    seed.pop("alternatives", None)
    annotate(seed, load(str(source)), checks.fills(source), cells, facts)
    heat([(seed, source)])
    if seed["thermal"]["state"] not in ("estimated", "runaway"):
        return pair
    seed["source"] = dict(
        seed.get("source") or {}, board=str(full.path), stage_board=str(source)
    )
    plan = pad_currents(full, facts)
    contract = checks.contract(full, cells)

    experiments = None
    if pose_mode:
        from stage_corridor import Experiments
        experiments = Experiments(pose_mode, pose_seed, full, cells, checks, aim)
        experiments.paired_sampling = tuple(paired_sampling) if paired_sampling is not None else None
        experiments.retain_copper = retain_pose_copper
        experiments.probe_pose = probe_pose
        experiments.slides = tuple(slides)

    def proposals(pair):
        from haslam.stage.builder import interleave
        streams = []
        if planner is not None:
            streams.append(lambda: planner(pair, cells))
        if options_for is not None:
            streams.append(lambda: options_for(pair))
        if experiments:
            streams.insert(0, lambda: experiments.options(pair))
        return interleave(streams)

    def resident():
        import resource
        import sys
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (
            1048576 if sys.platform == "darwin" else 1024
        )

    def held_bytes():
        # Current resident size (not the peak), so a finished solve's freed memory counts as available again.
        try:
            with open("/proc/self/statm") as f:
                return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE")
        except (OSError, ValueError, IndexError):
            return None

    # Share learned clearances only between retries of the same geometry.
    learning = {}

    def evaluate(current, move, i, record):
        start = time.monotonic()
        m, src = current
        limit_shape = tree_limit = joint = restore = None
        if move[0] == "neck" and "recheck_paths" in move[3]:
            pending = move[3]["recheck_paths"]
            record.update(affected_paths=pending,
                          obligations=sorted({row["net"] for row in pending}))
        request = move[3]
        if request and "exclusive_group" in request:
            record["predicted_rise_K"] = request["predicted_rise_K"]
            record["request"] = {k: request[k] for k in (
                "kind", "net", "added_mm2", "required_vias", "gain_K", "remaining_K"
            )}
        gaps, keep = learning.setdefault(src if exploration_config else None, ({}, set()))
        try:
            if move[0] in ("pose", "link", "extend", "joint"):
                limit_shape = experiments.hull(load(str(src)), checks.fills(src))
                record["old_hull_mm2"] = limit_shape.area
            if move[0] in ("extend", "joint"):
                if move[0] == "joint":
                    from haslam.stage.return_corridor import releasable
                    parent, board_path = move[3]["parent"]
                    strategy = record["strategy"] = move[3]["strategy"]
                    paths = [r for _, r in feedback.paths(parent)]
                    release = releasable(load(str(board_path)), cells, parent["escapes"], paths)
                    joint = dict(strategy=strategy, release=release)
                record["parent_step"] = move[3]["step"]
                m, src = move[3]["parent"]
                tree_limit = limit_shape
                move = ("link", move[1], 1., None)
            if move[0] == "pose":
                if move[3].get("bound_tree"):
                    tree_limit = limit_shape
                    record["bounded_tree"] = True
                if move[3].get("restore_pose"):
                    restore = move[3]["proposal"]
                if move[3].get("retain_copper"):
                    src, m = experiments.retain(current, move[3]["proposal"], directory / str(i), record)
                else:
                    src, m = experiments.rebuild(
                        current, move[3]["proposal"], directory / str(i), facts, record,
                        copper_limit=tree_limit,
                    )
                kind = "link" if move[3]["proposal"].bridge else "launch"
                move = (kind, move[1], 1., move[3]["spread"])
            path, exits = build_move(
                src, directory / str(i), m, move, aim, contract.allow_vip, gaps, keep,
                spread_limit=limit_shape, joint=joint, record=record,
                extension_mm=exploration_config.extension_mm if exploration_config else 0.,
            )
            if restore is not None:
                experiments.restore(current[1], path, restore, record)
        except Displaced as exc:
            if exploration_config:
                record["obligations"] = exc.nets
            record["displaced"] = exc.nets
            retry = set(exc.nets) - keep if joint is None else set()
            if retry:
                keep.update(retry)
                record["retry_protected"] = True
            raise
        report = path.with_suffix(".interface-drc.json")
        drc_report = drc.run(path, report)
        verdict = drc.summary(drc_report)
        if exploration_config:
            record["drc"] = verdict
        if verdict["errors"] or verdict["unconnected"]:
            learned = wire.clearance_feedback(load(str(path)), drc_report)
            for key, gap in learned.items():
                if gap > gaps.get(key, 0.0):
                    gaps[key] = gap
                    record["retry_clearance"] = True
            raise ValueError(f"refill failed {verdict}")
        if Counter(e["net"] for e in exits) != Counter(contract.external):
            raise ValueError("exit contract mismatch")
        board = load(str(path))
        contract.check(board)
        # An unsized port is a repair target. Check physical access at its
        # actual width while retaining the full declared stress for scoring.
        for e in exits:
            port = e["port"]
            if port["w_mm"] + 0.0001 < escape._current_width(
                board, interface.port_load(port), port["layer"]
            ):
                port.pop("design_current_A", None)
        try:
            board, fills = wire.movable_ports(
                path, cells, full, checks, exits, approach=aim, copper_limit=tree_limit
            )
        except interface.WalledPorts as exc:
            record["blocked"] = sorted(exc.nets)
            raise
        except wire.RelocationDRC as exc:
            record["relocation_drc"] = sorted(exc.nets)
            raise
        contract.check(board)
        interface._verify_ports(path, exits, fills=fills)
        center = wire.envelope(board, board.stackup.copper).centroid.coords[0]
        old = {e["net"]: e["port"] for e in current[0]["escapes"]}
        for e in exits:
            n = e["net"]
            if (
                n in aim
                and (limit_shape is not None or wire.faces(old[n], center, aim[n]))
                and not wire.faces(e["port"], center, aim[n])
            ):
                raise ValueError("lost exit side")
        if limit_shape is not None:
            record["exits"] = exits
            record["parts_mm2"] = wire.envelope(board, board.stackup.copper).area
            record["hull_mm2"] = experiments.hull(board, fills).area
            if record["hull_mm2"] > record["old_hull_mm2"] + .001:
                if "pose" in record and tree_limit is None:
                    record["retry_inside_hull"] = True
                raise ValueError("larger copper envelope")
        if move[0] == "neck" and "profile" in move[3]:
            from haslam.stage.neck_profile import displaced

            old = thermal.Grid(load(str(src)), checks.fills(src), .1)
            new = thermal.Grid(board, fills, .1)
            lost = displaced(old.sites, new.sites, move[1][0])
            record["foreign_losses"] = lost
            if lost:
                record["refill_s"] = time.monotonic() - start
                from haslam.stage.neck_profile import attach_retry

                retry = None
                if i + 1 < limit and not expired() and move[3].get("margin_mm", 0) < .1:
                    from stage_electrical import clearance_retry

                    retry = clearance_retry(current, cells, checks, plan, move)
                attach_retry(record, m, move, lost, retry)
                raise ValueError("protected widening displaced foreign copper")
        record["refill_s"] = time.monotonic() - start
        if exploration_config:
            record["refill_peak_mib"] = resident()
        tick = time.monotonic()
        dc = dc_screen.qualify(dc_screen.screen(board, fills, exits, plan))
        quotes = measured_quotes(path, m["cells"], facts, report, fills=fills)
        trial = export(
            path,
            cells,
            quotes,
            1.0,
            outside_of=full,
            interface={"nets": exits},
            fills=fills,
        )
        trial.update(
            dc_screen=dc,
            interface_policy=dict(m.get("interface_policy") or {}, feedback=True),
            source=dict(m["source"], stage_board=str(path)),
        )
        problems = annotate(trial, board, fills, cells, facts)
        if experiments and experiments.paired:
            from haslam.stage.paired_pose import return_delta
            record["return_zones"] = return_delta(checks.fills(current[1]), fills, cells)
        record["electrical_s"] = time.monotonic() - tick
        if exploration_config:
            record["electrical_peak_mib"] = resident()
        tick = time.monotonic()
        heat([(trial, path)])
        record["thermal_s"] = time.monotonic() - tick
        if exploration_config:
            record["thermal_peak_mib"] = resident()
        if not problems:
            interface._verify_ports(path, exits, fills=fills)
        elif experiments and experiments.paired:
            from haslam.stage.paired_pose import check_exits
            targets = record["nets"] if record.get("pose", {}).get("companion") else ()
            record["blocked_after"] = check_exits(
                current[1], current[0]["escapes"], checks.fills(current[1]),
                path, trial["escapes"], fills, targets)
        if record.get("obligations"):
            record["obligations"] = []
        if record.get("affected_paths"):
            from haslam.stage.neck_profile import check_retry

            if problems:
                raise ValueError("unresolved retry interface")
            check_retry(record, m, trial)
        if exploration_config and exploration_config.fanout:
            record["landings"] = {e["net"]: e["port"] for e in exits}
            record["terminal_cases"] = [
                (k, r["cases"]) for k, r in feedback.paths(trial) if r.get("cases")
            ]
        return trial, path

    # Reuse a fine solution only for this exact immutable trial and pitch.
    cache = {}
    terminals = {}

    def confirm(current, trial, record):
        pitch = (
            min(current[0]["thermal"]["pitch_mm"], trial[0]["thermal"]["pitch_mm"]) / 2
        )

        def solve(pair):
            module, path = pair
            if (path, pitch) not in cache:
                scene = thermal.Scene(
                    load(str(path)),
                    checks.fills(path),
                    heat.plan,
                    module["escapes"],
                    pitch=pitch,
                )
                result = scene.solve()
                cache[path, pitch] = dict(
                    pitch_mm=scene.grid.pitch,
                    **{
                        k: result.get(k)
                        for k in (
                            "state",
                            "junction_C",
                            "high_parts",
                            "peak_rise_K",
                            "total_W",
                            "energy_residual_W",
                        )
                    },
                )
            return cache[path, pitch]

        start = time.monotonic()
        a, b = solve(current), solve(trial)
        record.update(
            fine_before=a, fine_after=b, confirmation_s=time.monotonic() - start
        )
        if "request" in record:
            from haslam.stage.thermal_opportunity import balanced

            if not balanced(a) or not balanced(b):
                return "no balanced fine-grid pair"
            if a["pitch_mm"] == b["pitch_mm"]:
                gain = a["peak_rise_K"] - b["peak_rise_K"]
                record["fine_board_gain_K"] = gain
                # Includes any accompanying route or conductor changes.
                predicted = current[0]["thermal"]["peak_rise_K"] - record["predicted_rise_K"]
                record["board_gain_discrepancy_K"] = abs(gain - predicted)
        if exploration_config:
            record["fine_peak_mib"] = resident()
            for result in (a, b):
                if any(result[k] is None or not math.isfinite(result[k])
                       for k in ("peak_rise_K", "total_W", "energy_residual_W")):
                    return "missing fine evidence"
                if seed["thermal"].get("packages") and result["junction_C"] is None:
                    return "missing fine junction"
        reason = feedback.fine_check(a, b)
        if reason is None and loop_guard is not None:
            reason = loop_guard(current[1], trial[1], record)
        if reason or not exploration_config:
            return reason
        from haslam.stage import terminal_guard

        tick = time.monotonic()
        reason = terminal_guard.sweep(
            (current, trial), checks.fills, load, terminals, record,
            exact_pitch=exploration_config.exact_terminals,
        )
        record["terminal_s"] = time.monotonic() - tick
        record["terminal_peak_mib"] = resident()
        return reason

    if exploration_config is None:
        selected, history = feedback.search(
            (seed, source), evaluate, cells, limit, expired, confirm,
            options_for=experiments.options if experiments else options_for,
            followup=experiments.children if experiments else None, planner=planner,
        )
    else:
        from dataclasses import asdict
        from haslam.stage import exploration, fanout
        from haslam.stage.junction_bound import junction_bounds

        def available(pair, nets):
            groups = fanout.banks(load(str(pair[1])), pair[0]["escapes"])
            movable = {e["net"] for bank in groups.values() if len(bank) > 1
                       for e, _, _ in bank}
            return set(nets) <= movable

        context = exploration.digest([
            facts, aim, sorted(map(str, contract.pads.items())),
            repr(contract.allow_vip), asdict(full.stackup), repr(full.rules)
        ])
        selected, history = exploration.search(
            (seed, source), evaluate, cells, limit, expired, confirm,
            config=exploration_config, context=context,
            promotions=promotions,
            options_for=proposals if experiments or planner is not None else options_for,
            memory=held_bytes, fanout_available=available, host_check=host_check,
        )
        from haslam.stage.builder import record_edits
        for row in history:
            row["edits"] = record_edits(row["edits"])
        directory.mkdir(exist_ok=True, parents=True)
        (directory / "trajectory.json").write_text(json.dumps(dict(
            config=asdict(exploration_config), context=context,
            root=exploration.geometry(seed, context), baseline=feedback.summary(seed),
            cooling=junction_bounds(heat.plan), steps=history), allow_nan=False))
    selected[0]["feedback"] = {"baseline": feedback.summary(seed), "steps": history}
    if experiments:
        selected[0]["feedback"]["corridors"] = experiments.diagnostics
        if getattr(heat, "plan", None):
            from haslam.stage.cooling import diagnose
            selected[0]["feedback"]["cooling"] = diagnose(heat.plan)
    return selected


def replay(root, dest, index, group, steps, opportunities=False):
    from haslam.circuit.brief import build
    from haslam.stage.options import operating_facts

    saved = sorted(root.glob("*/stage.json"))[index - 1]
    data = json.loads(saved.read_text())
    src = Path(data["board"])
    normalized = saved.with_suffix(".work") / "board.kicad_pcb"
    if not normalized.exists():
        normalized = src.parent / "stage.work" / src.name
    full = source_circuit(src, load(str(normalized)))
    full.path = str(src)
    facts = operating_facts(src)
    by = {c["id"]: c for c in build(full, facts=False)["structures"]}
    if "groups" in data:
        m = next(v for v in data["modules"] if v["cells"] == data["groups"][group]["cells"])
    else:
        # A direct synthesis export indexes successful modules, not source groups.
        m = data["modules"][group]
    directory = dest / f"{index}-{group}"
    directory.mkdir(parents=True, exist_ok=False)
    t = time.monotonic()
    result, _path = refine(
        (m, Path(m["source"]["stage_board"])),
        full,
        facts,
        [by[k] for k in m["cells"]],
        interface.InterfaceChecks(),
        thermal.Screen(full, facts, opportunities=opportunities),
        directory,
        steps,
    )
    (directory / "candidate.json").write_text(json.dumps(result, allow_nan=False))
    info = result.get("feedback", {})
    print(
        index,
        group,
        round(time.monotonic() - t, 2),
        [s["rejection"] for s in info.get("steps", [])],
        flush=True,
    )


if __name__ == "__main__":
    import argparse
    from concurrent.futures import ProcessPoolExecutor, as_completed

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument(
        "groups", nargs="+", help="one-based project and zero-based group, e.g. 2-1"
    )
    ap.add_argument("--thermal-opportunities", action="store_true")
    ap.add_argument("--steps", type=int, default=6)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    with ProcessPoolExecutor(a.jobs) as pool:
        jobs = [
            pool.submit(replay, a.root, a.out, *map(int, g.split("-")), a.steps, a.thermal_opportunities)
            for g in a.groups
        ]
        for job in as_completed(jobs):
            job.result()
