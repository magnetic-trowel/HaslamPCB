# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Return-preserving repairs from a measured, provisional placement.

These functions propose work only. The retained stage is always the reference
for area, approach and all electrical, thermal and assembly decisions.
"""
from collections import Counter

from . import feedback


def releasable(board, cells, exits, paths):
    """Restrict displacement to single-land external stubs on one surface.

    A missing current is not permission to add a barrel or thin a trace.
    Protect every stage rail, stressed path, locked object and internal tree.
    """
    rails = {c.get(k) for c in cells for k in ("sw", "gnd", "rail", "vin", "vout")}
    rails.update(r["net"] for r in paths)
    rails.update(v.net for v in board.vias)
    rails.update(z.net for z in board.zones if z.locked or z.footprint or z.name != "stage-port")
    counts = Counter(p.net for f in board.footprints for p in f.pads if p.net)
    candidates = {}
    for e in exits:
        n, port = e["net"], e.get("port")
        if not port or n in rails or counts[n] != 1 or port.get("current_A") or port.get("design_current_A"):
            continue
        tracks = [t for t in board.tracks if t.net == n]
        if not tracks or any(t.locked or not t.uuid or t.layer != port["layer"] for t in tracks):
            continue
        candidates[n] = max(port["w_mm"], *(t.width for t in tracks))
    return candidates


def residuals(current, trial, record):
    """Finish other paths only after the parent removes an actual overload.

    Do not extend failed connectivity, lost coverage, or a worse loop.
    A failed heat solve remains a failure. Each child is a fresh solve.
    """
    if record["kind"] not in ("pose", "extend") or record["rejection"] != "no finite coupled estimate":
        return
    old = dict(feedback.paths(current[0]))
    new = dict(feedback.paths(trial[0]))
    if old.keys() != new.keys():
        return
    gains, remaining = set(), {}
    for key, row in new.items():
        if key[0] == "dc_screen":
            continue
        if row["over_limit"]:
            if not old[key]["over_limit"]:
                return
            if len(row.get("terminal", ())) == 2 and row.get("load_A", 0) > 0:
                remaining[row["net"]] = feedback.stress(row)
        elif old[key]["over_limit"]:
            gains.add(row["net"])
    if not gains.intersection(record["nets"]) or not remaining:
        return
    ranked = tuple(sorted(remaining, key=lambda n: (-remaining[n], n)))
    for strategy in ("reuse_area", "move_stubs"):
        yield ("joint", ranked, 1., dict(layer=None, parent=trial, step=record["step"], strategy=strategy))
