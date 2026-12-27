# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reuse pose evaluations within one placement, scoped to each upstream reservation."""

from collections import Counter

from . import integrate


def pose_key(candidate):
    # Feed copper is applied after the hold. All feed choices share this test.
    return candidate["path"], tuple(candidate["pose"])


class PosePool:
    def __init__(self, board, immutable, feeds, modes, log, stop, atlas):
        self.board = board
        # One pool lives only for the immutable host and module menu of
        # one hold. A new host placement always gets fresh geometry.
        self.args = dict(immovable=immutable, feeds=feeds, modes=modes, log=log,
                         stop=stop, feed_atlas=atlas, keep_candidates=True, _pose_cache={})
        self.entries = {}
        self.current = {}
        self.rejected = set()
        self.attempts = Counter()
        self.hits = 0

    def reject(self, candidate):
        cell = candidate["cell"]
        key = (self.current[cell], pose_key(candidate))
        if key not in self.rejected:
            self.rejected.add(key)
            # The exact rejection is reservation-specific. A repeated failure
            # at the same transform is useful search history even when a
            # neighbouring module changes and all poses become eligible again.
            self.attempts[cell, tuple(candidate["pose"])] += 1

    def retry_counts(self, front):
        return [self.attempts[c["cell"], tuple(c["pose"])] for c in front]

    def failed(self, candidate):
        return (self.current[candidate["cell"]], pose_key(candidate)) in self.rejected

    def front(self, cell, variants, blocked):
        integrate._pose_deadline(self.args["stop"])
        # A new neighboring module or a fallback menu invalidates the geometry.
        key = (cell, tuple((str(path), id(module)) for path,module in variants),
               blocked.wkb if blocked is not None else None)
        if key not in self.entries:
            self.entries[key] = integrate.front(self.board, {cell: variants}, blocked=blocked,
                                                **self.args)[cell]
        else:
            self.hits += 1
        # A cancelled search must leave the last completed reservation and
        # its rejected poses intact.
        self.current[cell] = key
        base = self.entries[key]
        candidates = base["candidates"]
        remaining = [c for c in candidates if not self.failed(c)]
        out = {k:v for k,v in base.items() if k!="candidates"}
        if len(remaining)==len(candidates):
            return out
        # An alternative dominated only by an invalid pose is now eligible.
        out["front"] = integrate.non_dominated(remaining)
        out["considered"] = len(remaining)
        counts = Counter(c["module"] for c in remaining)
        out["variants"] = []
        for row in base["variants"]:
            entry = dict(row)
            if entry["poses"]:
                entry["poses"] = counts[entry["module"]]
                if not entry["poses"]:
                    entry["why"] = "all evaluated poses failed the hold"
            out["variants"].append(entry)
        return out
