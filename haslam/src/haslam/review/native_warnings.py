# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate changes in editor warnings without forwarding labels or filesystem paths."""
from collections import Counter, defaultdict
import math


def locations(drc):
    """Keep coordinates of involved objects. Do not infer the closest point."""
    if drc.get("coordinate_units") != "mm":
        return {}
    rows = defaultdict(list)
    for item in drc["violations"]:
        if item["severity"] != "warning":
            continue
        pins = []
        for obj in item.get("items", ()):
            pos = obj.get("pos",{})
            xy = [pos.get("x"),pos.get("y")]
            if all(type(v) in (int,float) and math.isfinite(v) for v in xy):
                pins.append(xy)
        if pins:
            rows[item["type"]].append(sorted(pins))
    return {key:sorted(items) for key,items in rows.items()}


def changes(original, measured):
    """A different salient location can leave the aggregate counts unchanged."""
    def entries(row):
        return Counter((kind, tuple(tuple(p) for p in positions))
                       for kind, items in row.items() for positions in items)
    delta = entries(measured) - entries(original)
    out = {}
    for (kind, points), n in sorted(delta.items()):
        example = out.setdefault(kind,dict(count=0, example_mm=[list(p) for p in points]))
        example["count"] += n
    return out


def evidence(parent, current):
    """Provide equal editor feedback for learned and deterministic proposals."""
    result = {}
    counts = Counter(row["type"] for row in current["violations"] if row["severity"]=="warning")
    if counts:
        result["warning_types"] = dict(sorted(counts.items()))
    detail = changes(locations(parent),locations(current))
    if detail:
        result["new_warning_locations"] = detail
    return result
