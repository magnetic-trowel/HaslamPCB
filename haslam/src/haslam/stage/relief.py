# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Give a host thermal zone first claim on a newly starved same-net pad."""
from itertools import combinations
from pathlib import Path
import re
import shutil

import shapely as sh


def _targets(board, cell, introduced):
    from haslam.route.critical_recheck import pad_poly

    zones = {z.uuid: z for z in board.zones}
    pads = {p.uuid: (fp, p) for fp in board.footprints for p in fp.pads}
    prefix = "haslam-pst:" + cell + ":"
    targets = set()
    for error in introduced:
        ids = {item["uuid"] for item in error["items"]}
        if len(ids & zones.keys()) != 1 or len(ids & pads.keys()) != 1:
            continue
        host = zones[next(iter(ids & zones.keys()))]
        fp, pad = pads[next(iter(ids & pads.keys()))]
        if (not pad.net or pad.net != host.net or host.connect != "thermal"
                or (host.name or "").startswith("haslam-pst:")):
            continue
        for z in board.zones:
            if not (z.name or "").startswith(prefix) or z.net != pad.net or z.priority <= host.priority:
                continue
            for layer in set(host.layers) & set(z.layers):
                if layer not in pad.layers and "*.Cu" not in pad.layers:
                    continue
                if z.outline.intersects(pad_poly(fp, pad, layer)):
                    targets.add((host.uuid, z.uuid))
    return targets


def _independent(a, b, board):
    """Two distinct modules can change relative priority outside each other's clearance.

    Measure the complete zone polygons (including their cutouts) before
    filling. Never infer independence from the current fill or centroids.
    """
    if not all((z.name or "").startswith("haslam-pst:") for z in (a, b)):
        return False
    if any(z.outline.is_empty or not z.outline.is_valid for z in (a, b)):
        return False
    gap = max(a.clearance or 0., b.clearance or 0.)
    if board is not None:
        from .copper import net_clearance
        from .integrate import _custom_reach
        # Include the upper bound for location-dependent custom rules.
        gap = max(gap, net_clearance(board, a.net), net_clearance(board, b.net), _custom_reach(board))
    return a.outline.distance(b.outline) > gap


def priorities(zones, targets, *, board=None):
    """Insert one rank below the affected host without inverting other zone pairs.

    KiCad priorities start at zero. If there is no free rank, first lift
    the host and higher priorities together on the affected copper layers.
    Never alter locked or footprint-owned zones, or let an unrelated zone
    tie or pass a host on a shared layer.
    """
    if not targets:
        return {}
    by_id = {z.uuid: z for z in zones}
    if len(by_id) != len(zones) or any(not k for k in by_id):
        return {}
    for host, module in targets:
        h, m = by_id[host], by_id[module]
        if (h.locked or m.locked or not h.net or h.net != m.net or h.priority >= m.priority
                or not set(h.layers).intersection(m.layers)):
            return {}
    moving = {m for _, m in targets}
    layers = {layer for uid in moving for layer in by_id[uid].layers}
    floor = min(by_id[h].priority for h, _ in targets)
    for lift in (0, 1):
        if floor + lift < 1:
            continue
        after = {}
        for z in zones:
            rank = z.priority
            if z.uuid in moving:
                rank = floor + lift - 1
            elif rank >= floor and layers.intersection(z.layers):
                rank += lift
            after[z.uuid] = rank
        changes = {uid: n for uid, n in after.items() if n != by_id[uid].priority}
        if any(by_id[k].locked or by_id[k].footprint or by_id[k].teardrop for k in changes):
            continue
        for a, b in combinations(zones, 2):
            if not set(a.layers).intersection(b.layers):
                continue
            if (a.uuid, b.uuid) in targets or (b.uuid, a.uuid) in targets:
                continue
            # Other copper belonging to this same stage can outrank the
            # lowered pour. Other modules retain order wherever their
            # copper or clearance envelopes might interact.
            if a.uuid in moving or b.uuid in moving:
                owner = (a.name or "").rsplit(":", 1)[0]
                if owner.startswith("haslam-pst:") and owner == (b.name or "").rsplit(":", 1)[0]:
                    continue
            was = (a.priority > b.priority) - (a.priority < b.priority)
            now = (after[a.uuid] > after[b.uuid]) - (after[a.uuid] < after[b.uuid])
            if was != now and not _independent(a, b, board):
                break
        else:
            return changes
    return {}


def _write(source, dest, changes):
    from haslam.route.critical_write import _blocks, _uuid_of
    text = source.read_text(encoding="utf8")
    for _, a, b in reversed(_blocks(text, ("zone",))):
        zone = text[a:b]
        key = _uuid_of(zone)
        if key not in changes:
            continue
        field = f"(priority {changes[key]})"
        zone, count = re.subn(r"(?m)^(\s*)\(priority\s+\d+\)", r"\g<1>" + field, zone)
        if not count:
            i = zone.index("\n") + 1
            zone = zone[:i] + "\t\t" + field + "\n" + zone[i:]
        text = text[:a] + zone + text[b:]
    dest.write_text(text, encoding="utf8")


def _areas(source, candidate, targets):
    from haslam.route.critical_recheck import fills_of
    before, after = fills_of(source), fills_of(candidate)
    rows = []
    for net in sorted(before.keys() | after.keys()):
        a, b = before.get(net, {}), after.get(net, {})
        for layer in sorted(a.keys() | b.keys()):
            if (net, layer) not in targets and a.get(layer) == b.get(layer):
                continue
            x, y = sh.union_all(a.get(layer, [])), sh.union_all(b.get(layer, []))
            rows.append(dict(net=net, layer=layer, before=x.area, after=y.area,
                             lost=x.difference(y).area, added=y.difference(x).area))
    return rows


def connect_host(board_path, bare, module, introduced):
    """Keep zone priorities and try to restore the affected pads' missing spokes."""
    from haslam import budget, proc
    from haslam.route import drc, thermal_close as thermal
    from . import dispatch, legal

    result = dict(ok=False, trials=[])
    source = Path(board_path)
    wd = Path(bare).with_suffix(".relief")
    wd.mkdir(exist_ok=True)
    try:
        start = dispatch.digest(source)
        for phase, path, ids, zones in thermal.held_spokes(source, wd, introduced):
            row = dict(phase=phase, tracks=ids)
            result["trials"].append(row)
            if len(result["trials"]) == 1:
                reference = drc.run(str(bare), wd / "reference.json", cache=False)
                # Work-mode KiCad checks canonicalize track order in place.
                # Keep the live placement untouched until publication.
                base = drc.stage_board(source, source, wd / "base")
                before = drc.run(base, wd / "before.json", cache=False)
            if budget.work_mode():
                drc.canonical_copper_order(path)
            proposed = dispatch.digest(path)
            after = drc.run(path, wd / (phase + ".json"), cache=False)
            check = legal.compare(after, reference)
            row["check"] = check
            if (not check["ok"] or check["thermal_delta"]["introduced"]
                    or check["thermal_delta"]["unidentified_after"]
                    or not legal.compare(after, before)["ok"]
                    or thermal.open_counts(after) != thermal.open_counts(before)
                    or not thermal._hazards(after) <= thermal._hazards(before)):
                continue
            if thermal.lost_core(zones, thermal.pcbnew_io.zone_fills(path)["zones"]):
                continue
            row["retention"] = dispatch.measure(dispatch.load(path), module)
            if not row["retention"]["retained"]:
                continue
            if dispatch.digest(source) != start or dispatch.digest(path) != proposed:
                raise ValueError("board changed during relief trial")
            proc.publish(path, source)
            result.update(ok=True, tracks=ids, phase=phase, source_sha256=start, candidate_sha256=proposed)
            break
    except Exception as exc:
        result["reason"] = f"{type(exc).__name__}: {exc}"
    return result


def host_first(board_path, bare, cell, module, introduced):
    """Publish only a retained alternative that passes a fresh pair of KiCad checks."""
    from haslam import proc
    from haslam.route import drc
    from . import dispatch, legal
    from .integrate import _with_project

    source, bare = Path(board_path), Path(bare)
    result = dict(ok=False)
    try:
        original = dispatch.load(source)
        targets = _targets(original, cell, introduced)
        changes = priorities(original.zones, targets, board=original)
        result.update(targets=sorted(targets), changes=[
            dict(zone=z.uuid, name=z.name, before=z.priority, after=changes[z.uuid])
            for z in original.zones if z.uuid in changes])
        if not changes:
            result["reason"] = "no eligible same-net priority change"
            return result
        result["source_sha256"] = dispatch.digest(source)
        path = bare.with_suffix(".host-first.kicad_pcb")
        reference = bare.with_suffix(".reference.kicad_pcb")
        _write(source, path, changes)
        _with_project(source, path)
        shutil.copyfile(bare, reference)
        _with_project(source, reference)
        candidate = dispatch.load(path)
        if {z.uuid: z.priority for z in candidate.zones} != {
                z.uuid: changes.get(z.uuid, z.priority) for z in original.zones}:
            raise ValueError("zone order did not round-trip")
        ref = drc.run(str(reference), str(reference.with_suffix(".drc.json")), cache=False)
        held = drc.run(str(path), str(path.with_suffix(".drc.json")), cache=False)
        result["reference_sha256"] = dispatch.digest(reference)
        result["candidate_sha256"] = dispatch.digest(path)
        result["retention"] = dispatch.measure(dispatch.load(path), module)
        check = legal.compare(held, ref)
        result["check"] = check
        if not result["retention"]["retained"]:
            result["reason"] = "specialist geometry not retained"
            return result
        if not check["ok"] or check["thermal_delta"]["introduced"] or check["thermal_delta"]["unidentified_after"]:
            result["reason"] = "DRC, connectivity or thermal relief"
            return result
        affected = {(z.net, layer) for z in original.zones if z.uuid in changes for layer in z.layers}
        result["filled_mm2"] = _areas(source, path, affected)
        if dispatch.digest(source) != result["source_sha256"] or dispatch.digest(path) != result["candidate_sha256"]:
            raise ValueError("board changed during priority trial")
        proc.publish(path, source)
        result["ok"] = True
    except Exception as exc:
        # The original hold still has its normal synthesis and fallback path.
        result["reason"] = f"{type(exc).__name__}: {exc}"
    return result
