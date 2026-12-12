# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixture-only test of releasing temporary close-bridge locks on a copy."""

import re
from pathlib import Path

from haslam.route.critical_write import edit, routing


def geometry(path):
    text = Path(path).read_text()
    return {
        row["uuid"]: re.sub(r'\(uuid "[^"]+"\)', "", text[row["start"] : row["end"]])
        for row in routing(path)
        if row["locked"]
    }


def release(close, full, rescued, copy):
    # These bridge inputs were independently written from one Elastic drawing
    # with different UUIDs. Retain all geometry present in the full input.
    original = geometry(close)
    keep = set(geometry(full).values())
    if not keep or not keep.issubset(set(original.values())):
        raise ValueError("Incompatible bridge inputs")
    remove = {uid for uid, shape in original.items() if shape not in keep}
    if not remove.issubset(geometry(rescued)):
        raise ValueError("Missing locked bridge routing")
    edit(rescued, copy, unlock=remove)
    if set(geometry(copy)) != set(geometry(rescued)) - remove:
        raise ValueError("Unexpected lock changes")
    return len(remove)
