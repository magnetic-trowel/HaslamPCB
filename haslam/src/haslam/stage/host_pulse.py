# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional full-connector buck sensitivity on the actual routed feed."""
import math

from . import dc_screen, host_feeds


def rms(cell, mean, output, ripple):
    """RMS at one connector carrying all switching ripple in triangular CCM."""
    if cell["class"] != "buck" or cell.get("topology") not in (None, "buck"):
        raise ValueError("requires a plain buck")
    if not all(isinstance(v, (float, int)) and not isinstance(v, bool) and math.isfinite(v)
               for v in (mean, output, ripple)):
        raise ValueError("expected finite currents")
    if not (0 < mean < output and 0 <= ripple < 2 * output):
        raise ValueError("requires a CCM point with duty strictly between zero and one")
    return math.sqrt(mean / output) * math.hypot(output, ripple / math.sqrt(12.))


def examine(board, fills, drive, cell, output, existing, drills):
    """Retain the original mean injection. Each sensitivity is a separate path test.

    This endpoint has zero AC contribution from local capacitors. Do not use
    a scaled source-to-sink flow for fractional bypass or multiple sources.
    """
    points = drive["connector_pulses"]
    if drive["rail"] != "vin" or not isinstance(points, list) or not points:
        raise ValueError("explicit input pulse cases required")
    rows = []
    for point in points:
        if not isinstance(point, dict):
            raise ValueError("expected mean and peak-to-peak ripple")
        mean = point["mean_A"]
        amps = rms(cell, mean, output, point["ripple_pp_A"])
        if mean < drive["current_A"]:
            raise ValueError("cannot lower the specified feed")
        flow = {drive["from"]: amps, drive["to"]: -amps}
        results = []
        for pitch in (.125, .0625):
            s, = dc_screen.screen(board, fills, [], flow, pitch=pitch)
            if s["net"] != cell["vin"]:
                raise ValueError("unexpected input rail")
            results.append(dict(s, pitch_mm=pitch))
        known = all(s["state"] == "nominal" for s in results)
        passed = known and all(not s["over_limit"] for s in results)
        row = dict(point=point, rms_A=amps, results=results, veto=not passed, verified=False)
        if known and not passed:
            hot = [s for s in results if s["rise_K"] > dc_screen.DT_MAX_K]
            widths = dc_screen.width_feedback(
                [max(hot, key=lambda r: r["rise_K"] + r["rise_delta_K"])] if hot else [], board.tracks)
            worst = max(results, key=lambda r: r.get("max_via_util", 0.))
            trial = host_feeds.propose_feeds([dict(drive, current_A=amps)], [worst], widths, existing, drills)
            if trial:
                key = drive["cell"]
                original = existing.get(key, {})
                base = original.get("current_A", 0.) if isinstance(original, dict) else original
                trial[key]["current_A"] = max(drive["current_A"], base)
                row["next_feeds"] = trial
        rows.append(row)
    return rows
