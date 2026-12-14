# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched independent terminal checks for experimental promotions."""

import math
from copy import deepcopy

from haslam.route.critical_modules import DT_MAX_K

from . import dc_screen, feedback, phase_capacity


def cases(module):
    for key, row in feedback.paths(module):
        if key[0] == "dc_screen":
            continue
        for i, injection in enumerate(row["cases"]):
            yield (*key, i), row, injection


def comparison(before, after):
    """Require a resolved path pass, and bound changes by both mesh deltas."""
    for r in (before, after):
        if r["state"] != "nominal":
            return "unresolved finer terminal"
        # The sheet solver caps grid density. Identical meshes can give
        # an artificial zero delta even when two pitches were requested.
        if not 0 < r.get("coarse_nodes", 0) < r.get("nodes", 0):
            return "terminal mesh did not refine"
        for k in ("rise_K", "rise_delta_K", "loss_W", "loss_delta_W"):
            if not math.isfinite(r[k]) or r[k] < 0:
                return "invalid finer terminal"
        if not math.isfinite(r.get("max_via_util", 0)):
            return "invalid finer barrel utilization"
    if (
        after["over_limit"]
        or after["rise_K"] > DT_MAX_K
        or after.get("max_via_util", 0) > 1
    ):
        return "finer terminal overload"
    if after["rise_K"] + after["rise_delta_K"] >= DT_MAX_K:
        return "unresolved finer terminal margin"
    for value, delta in (("rise_K", "rise_delta_K"), ("loss_W", "loss_delta_W")):
        if after[value] - before[value] > after[delta] + before[delta] + 1e-10:
            return "finer terminal regression"
    return None


def check(before, after, solve, record, *, exact_pitch=False):
    """Compare identical single-terminal excitations on a common finer pair."""
    left = list(cases(before))
    right = list(cases(after))
    results = record["terminals"] = []
    if len(left) != len(right):
        return "changed terminal coverage"
    for (k, a, x), (j, b, y) in zip(left, right):
        if (
            not a.get("terminal")
            or not b.get("terminal")
            or not x.get("injection")
            or not y.get("injection")
        ):
            return "missing terminal evidence"
        if (k, a["load_A"], a["terminal"], x["injection"]) != (
            j,
            b["load_A"],
            b["terminal"],
            y["injection"],
        ):
            return "changed terminal excitation"
        # dc_screen.screen solves pitch and pitch/2. The original fine
        # pitch is normally .125 and can be smaller near a threshold.
        # In exact mode start at the finer existing nominal pitch,
        # then halve it. Require node growth relative to both input solves.
        pitch = min(
            x.get("pitch_mm", 0.125),
            y.get("pitch_mm", 0.125),
            0.125 if exact_pitch else 0.0625,
        )
        if not math.isfinite(pitch) or pitch <= 0:
            return "invalid terminal pitch"
        l = solve(0, k, a, x, pitch)
        r = solve(1, k, b, y, pitch)
        reason = comparison(l, r)
        if (
            exact_pitch
            and not reason
            and any(
                not 0 < old.get("nodes", 0) < new["nodes"]
                for old, new in ((x, l), (y, r))
            )
        ):
            reason = "no refinement over original terminal"
        results.append(
            dict(
                key=k,
                injection=x["injection"],
                requested_pitch_mm=pitch / 2,
                before=l,
                after=r,
                rejection=reason,
            )
        )
        if reason:
            return reason
    return None


def sweep(pairs, fills, load, cache, record, *, exact_pitch=False):
    """Reuse only unchanged paths, terminal identity and pitch in this refinement."""
    boards = {}

    def solve(i, k, row, case, pitch):
        module, path = pairs[i]
        key = path, k, pitch, exact_pitch
        if key not in cache:
            if path not in boards:
                boards[path] = load(str(path))
            board = boards[path]
            net = row["net"]
            view, _ = phase_capacity._land_views(board, net, row["terminal"])
            contact = deepcopy(next(e for e in module["escapes"] if e["net"] == net))
            contact["port"]["current_A"] = row["load_A"]
            (result,) = dc_screen.screen(
                view,
                fills(path),
                [contact],
                case["injection"],
                pitch=pitch,
                exact_pitch=exact_pitch,
            )
            if exact_pitch and result["state"] == "nominal":
                result["pitch_mm"] = pitch / 2
            cache[key] = result
        return cache[key]

    return check(pairs[0][0], pairs[1][0], solve, record, exact_pitch=exact_pitch)
