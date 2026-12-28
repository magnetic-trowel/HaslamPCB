# SPDX-License-Identifier: GPL-3.0-or-later
"""Recount saved independent fronts with native drilled surface measurements.

In the fresh-placement workspace after switch_score8 and driver8_sweep_surface,
run python exposure_front8.py sweep10 independent10 assessment10/front.json
sweep10-replay11 sweep10-native11.json fronts11.json. No new electrical solves.
"""
import argparse
import math
from pathlib import Path

from finish_score8 import coverage
from fixtures8 import read, save, sha
from host_score8 import evidence


AXES = ("area_mm2", "overlap_mm2", "plate_pF")


def substituted(pool, geometry, level):
    """Replace only surface observations. Keep absent compact nets absent."""
    out = {}
    for name, item in pool.items():
        draws = geometry[name][level]
        sample = dict(item["sample"])
        if any((k in sample) != bool(draws) for k in AXES):
            raise ValueError("inconsistent compact scope")
        if draws:
            for k in AXES:
                vals = [net[k] for net in draws.values()]
                if any(not math.isfinite(v) or v < 0 for v in vals):
                    raise ValueError("invalid surface reading")
                sample[k] = [math.fsum(vals)]
        out[name] = dict(item, sample=sample)
    return out


def tally(rows):
    return {level: {metric: sum(len(v["fronts"]["extended"][level][metric])
                                for v in rows.values())
                    for metric in ("members", "hidden", "outside_archive")}
            for level in ("sampled", "fine")}


def evaluate(host, cold, original, replay, areas):
    match = read(cold/"matched.json")
    proof = read(cold/"checks.json")
    surfaces = read(areas)
    old = read(original)
    keys = set(old)
    if (not keys or match["failures"] or match["audit"] != sha(cold/"checks.json")
            or proof["plan"] != sha(host/"plan.json") or surfaces["plan_sha256"] != proof["plan"]
            or any(set(r["records"]) != keys for r in (match, proof, surfaces))
            or set(surfaces["comparison_sha256"]) != keys):
        raise ValueError("incomplete or mismatched population")
    results = {m: {} for m in ("native", "coarse")}
    for key in sorted(keys):
        folder = replay/key
        path = folder/"comparison.json"
        comparison = read(path)
        record = match["records"][key]
        board = proof["records"][key]
        geometry = surfaces["records"][key]
        if (sha(path) != surfaces["comparison_sha256"][key]
                or any(set(record["rows"]) != set(r) for r in
                       (comparison["records"], geometry, board["rows"]))
                or comparison["recommended"] != record["selected"]):
            raise ValueError("changed decision or comparison")
        pool = {}
        for name, row in record["rows"].items():
            case = board["rows"][name]
            face = geometry[name]
            if (case["verification_sha256"] != sha(cold/key/name/"stats.json")
                    or face["board_sha256"] != row["original_sha256"]
                    or face["board_sha256"] != comparison["records"][name]["board_sha256"]
                    or face["kind"] != case["kind"] or face["id"] != case.get("id")
                    or any(set(face[mode]) != set(face["reported"]) for mode in results)):
                raise ValueError("board, action or scope mismatch")
            pool[name] = evidence(key, name, row, host, cold)
        args = comparison["frontier"], comparison["unresolved"]
        if coverage(pool, *args) != old[key]:
            raise ValueError("original coverage no longer reproduces")
        for mode, cases in results.items():
            cases[key] = coverage(substituted(pool, geometry, mode), *args)
    summary = {mode: tally(rows) for mode, rows in dict(original=old, **results).items()}
    return dict(summary=summary, cases=results, surface_sha256=sha(areas),
                changed={mode: sorted(k for k in keys if rows[k] != old[k])
                         for mode, rows in results.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("host", "cold", "original", "replay", "areas", "out"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    data = evaluate(args.host, args.cold, args.original, args.replay, args.areas)
    save(args.out, data)
    print(data["summary"], data["changed"])
