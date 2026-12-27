# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep independent joins when part of an additive batch spoils a host.

Proximity only proposes a rollback. Every retained subset must pass the
original placement, per-net connectivity, KiCad error and refill gates.
"""
from collections import Counter
import json
import re

import shapely as sh

from haslam.board import pcbnew_io
from haslam.board.kicad_file import load
from haslam.drc_items import unescape
from . import critical_write, drc, lastmile
from .copper import arc_points


def _groups(base, candidate, added, nets):
    """Only undo independent additions. A rip-up needs its own undo log."""
    def items(board):
        return {t.uuid: t for t in board.tracks + board.vias}

    old, new = items(base), items(candidate)
    if (len(new) != len(candidate.tracks) + len(candidate.vias)
            or len(old) != len(base.tracks) + len(base.vias)
            or new.keys() - old.keys() != added
            or any(new.get(u) != t for u, t in old.items())):
        return {}
    groups = {}
    for uid in sorted(added):
        t = new[uid]
        net = unescape(t.net)
        if t.locked or net not in nets:
            return {}
        if hasattr(t, "drill"):
            layers = base.stackup.copper
            first, last = sorted(layers.index(l) for l in t.layers)
            layers = layers[first:last + 1]
            shape = sh.Point(t.x, t.y).buffer(t.size / 2)
        else:
            layers = [t.layer]
            path = arc_points(t.start, t.mid, t.end) if t.mid else [t.start, t.end]
            shape = sh.LineString(path).buffer(t.width / 2)
        groups.setdefault(net, {})[uid] = (layers, shape)
    return groups


def _nearest(groups, layer, geometry):
    return min(((shape.distance(geometry), net) for net, items in groups.items()
                for layers, shape in items.values() if layer in layers), default=(None, None))[1]


def _choose(groups, before, after, original, current, lost):
    from .host_close import open_counts

    # A changed pour may be on a different net than the track that cut it.
    for key in sorted(lost, key=lost.get, reverse=True):
        uid, layer = key.split("/")
        def fill(rows):
            z = next(z for z in rows if z["uuid"] == uid)
            return sh.union_all(lastmile._fill_polys([z]).get(z["net"], {}).get(layer, []))
        delta = fill(original).difference(fill(current).buffer(.000002))
        net = _nearest(groups, layer, delta)
        if net:
            return net, "held fill", key

    # Prefer a new item's UUID over proximity. Thermal failures often
    # name only the original zone and land, so use the land on that layer.
    prior = Counter(json.dumps(v, sort_keys=True) for v in drc.errors(before))
    for v in drc.errors(after):
        key = json.dumps(v, sort_keys=True)
        if prior[key]:
            prior[key] -= 1
            continue
        items = v.get("items", [])
        for item in items:
            for net in sorted(groups):
                if item.get("uuid") in groups[net]:
                    return net, v["type"], item["uuid"]
        if v["type"] == "starved_thermal":
            layer = re.search(r"\blayer ((?:F|B|In\d+)\.Cu)\b", v.get("description", ""))
            for item in items:
                p = item.get("pos")
                if layer and p and "pad " in item["description"].lower():
                    net = _nearest(groups, layer[1], sh.Point(p["x"], p["y"]))
                    if net:
                        return net, v["type"], item.get("uuid")
    for net in sorted(open_counts(after) - open_counts(before)):
        if net in groups:
            return net, "additional open", net
    return None


def recover(base, candidate, before, after, original, added, folder, history, *, limit=3):
    """Replace the rejected candidate only on verified improvement."""
    from .host_close import improves, lost_core, open_counts, preserved

    nets = open_counts(before)
    groups = _groups(load(base), load(candidate), set(added), nets)
    if len(groups) < 2:
        return None
    current = pcbnew_io.zone_fills(candidate)["zones"]
    lost = lost_core(original, current)
    removed = set()
    for i in range(min(limit, len(groups) - 1)):
        choice = _choose(groups, before, after, original, current, lost)
        if not choice:
            break
        net, cause, item = choice
        removed.update(groups.pop(net))
        row = dict(removed_net=net, cause=cause, item=item, lost_before_mm2=lost,
                   before=drc.summary(after))
        history.append(row)
        wd = folder / ("rollback-" + str(i))
        tested = drc.stage_board(candidate, base, wd)
        critical_write.edit(candidate, tested, remove=removed)
        if not preserved(base, tested, set(groups)):
            row["reason"] = "changed protected items"
            break
        after = drc.run(tested, wd / "drc.json", cache=False)
        current = pcbnew_io.zone_fills(tested)["zones"]
        lost = lost_core(original, current)
        row.update(after=drc.summary(after), opens=open_counts(after), lost_after_mm2=lost)
        if not lost and improves(before, after):
            tested.replace(candidate)
            row["accepted"] = True
            return after
    return None
