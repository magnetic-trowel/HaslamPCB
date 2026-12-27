# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reroute one previously open neighbour of a trapped host terminal.

A blocker may have just been closed by an earlier pass. Only nets open
on entry to host closure can participate. All candidates start from the
same checked board and must improve on it without moving any other copper.
"""
from collections import Counter, defaultdict

from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.budget import now
from haslam.drc_items import unescape
from . import constraints, critical_space, critical_write, drc, lastmile
from .bridge import severities


def pairs(space, remaining, mutable):
    """Prefer simpler nets, then tighter gaps after the actual pair clearance.

    Release only local segments on branching nets. A two-terminal route
    can instead be rebuilt end to end, avoiding stubs from the old path.
    """
    pins = Counter(unescape(p.net) for p in space.pads if p.net and p.kind == "pad")
    local = defaultdict(set)
    gaps = {}
    for pad in space.pads:
        if pad.kind != "pad" or not pad.net or unescape(pad.net) not in remaining:
            continue
        for layer in pad.layers:
            land = pad.geom
            if land is None or land.is_empty:
                continue
            width = space.width_limits(pad.net, layer)[0]
            for item in space.items.get(layer, ()):
                if item.kind not in ("track", "via") or item.locked or not item.net:
                    continue
                victim, other = unescape(pad.net), unescape(item.net)
                if other not in mutable or other == victim:
                    continue
                gap = space.need(item, pad.net, "track", layer)
                if gap is None:
                    continue
                free = land.distance(item.geom) - item.r - gap
                # Only copper close enough to interfere with the pad's escape.
                if free <= max(width, space.via_size(pad.net)[0]):
                    key = (victim, other)
                    local[key].add(item.uuid)
                    gaps[key] = min(gaps.get(key, float("inf")), free)
    order = sorted(gaps, key=lambda pair: (pins[pair[1]], gaps[pair], pair))
    return [(a, b, sorted(local[a, b]) if pins[b] > 2 else None) for a, b in order]


def challenge(source, original, eligible, root, seconds, *, limit=3):
    from .host_close import core_zones, improves, lost_core, open_counts, preserved, reserve_web

    base = drc.stage_board(source, source, root/"before")
    current = drc.run(base, root/"before.json", cache=False)
    remaining = open_counts(current)
    result = dict(accepted=False, before=remaining, attempts=[])
    if not remaining or not eligible or not remaining.keys() <= set(eligible):
        return dict(result, reason="no eligible residual")
    board = load(base)
    sev = severities(base)
    info = pcbnew_io.export_dsn(base, root/"base.dsn")
    fills = pcbnew_io.zone_fills(base)["zones"]
    held = core_zones(fills)
    if not held:
        return dict(result, reason="no specialist fill")
    plan = constraints.plan(info, base, dict(severities=sev, crit_zones=reserve_web(held, board)))
    space = critical_space.Space(board, info, plan=plan, sev=sev)
    options = pairs(space, remaining, set(eligible))
    result["pairs"] = options
    if not options:
        return dict(result, reason="no eligible blocker")
    initial = drc.run(original, root/"initial.json", cache=False)
    if set(eligible) != set(open_counts(initial)):
        return dict(result, reason="initial open set mismatch")
    first = pcbnew_io.zone_fills(original)["zones"]
    deadline = now() + seconds
    for idx, (victim, other, local) in enumerate(options[:limit]):
        if now() >= deadline:
            break
        remove = {t.uuid for t in board.tracks + board.vias if not t.locked and unescape(t.net) == other
                  and (local is None or t.uuid in local)}
        if not remove:
            continue
        step = dict(nets=[victim, other], removed=len(remove))
        result["attempts"].append(step)
        wd = root/str(idx)
        freed = drc.stage_board(base, base, wd)
        critical_write.edit(base, freed, remove=remove)
        stripped = load(freed)
        zones = pcbnew_io.zone_fills(freed)["zones"]
        free_info = pcbnew_io.export_dsn(freed, wd/"free.dsn")
        limits = constraints.plan(free_info, freed,
                                  dict(severities=sev, crit_zones=reserve_web(core_zones(zones), stripped)))
        candidate = drc.stage_board(freed, base, root/"after")
        joins = lastmile.close(freed, free_info,
                               limits, zones, candidate, nets=step["nets"], sev=sev,
                               fixed={t.uuid for t in stripped.tracks + stripped.vias},
                               pad_retry=False, edge_retry=True, rip=False, deadline=deadline)
        step["routes"] = joins["nets"]
        if not joins["joined"] or not any(status.startswith("joined") for status in joins["nets"].get(victim, ())):
            continue
        critical_write.edit(candidate, candidate, unlock=joins["added"])
        if not preserved(base, candidate, set(step["nets"])) or not preserved(original, candidate, set(eligible)):
            step["reason"] = "protected items changed"
            continue
        final = drc.run(candidate, wd/"result.json", cache=False)
        step["after"] = open_counts(final)
        if (step["after"][victim] >= remaining[victim] or not improves(current, final)
                or not improves(initial, final)):
            step["reason"] = "unresolved trade or new defect"
            continue
        new = pcbnew_io.zone_fills(candidate)["zones"]
        step["lost"] = lost_core(fills, new) or lost_core(first, new)
        if not step["lost"]:
            return dict(result, accepted=True, after=step["after"], intermediate=remaining,
                        before=open_counts(initial), thermal_errors=drc.summary(final)["by_type"].get("starved_thermal", 0))
    return dict(result, reason="no verified pair improvement")
