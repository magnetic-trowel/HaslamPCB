# SPDX-License-Identifier: GPL-3.0-or-later
"""Private synthetic KiCad experiment. Write only to a new directory."""

import argparse
import csv
import itertools
import json
import resource
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from haslam.board.kicad_file import load
from haslam.physics import copper_sheet, width
from haslam.route import critical_write as cw
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.stage.copper_states import (
    Addition,
    StateWindow,
    screen_gain,
    unresolved_change,
)
from shapely.geometry import LineString, box
from shapely.ops import unary_union

FAMILIES = ("tee", "bent", "comb", "loop")
HARD = ("bus", "slots", "dual_feed")
LAYER = "F.Cu"


def fixture(family, seed, *, edge=0.5):
    rng = np.random.default_rng(seed)
    x = int(rng.integers(4, 9))
    a = (2, 5)
    b = (10, 2)
    c = (10, 8)
    taps = [a, b, c]
    if family == "bus":
        taps = [a, (4, 5), (7, 5), (10, 5)]
        lines = [taps]
    elif family == "dual_feed":
        taps = [(2, 2), (2, 8), b, c]
        lines = [[taps[0], (x, 2), b], [taps[1], (x, 8), c], [(x, 2), (x, 8)]]
    elif family == "bent":
        lines = [[a, (x, 5), (x, 2), b], [(x, 5), (x, 8), c]]
    elif family == "comb":
        taps.append((6, 2))
        lines = [[a, (6, 5), (10, 5), b], [(10, 5), c], [(6, 5), (6, 2)]]
    else:
        lines = []
        if family == "loop":
            lines.append([b, c])
    # Orthogonal or 45-degree routes on the angled families.
    if family in ("tee", "loop", "slots"):
        x = min(x, 7)
        lines[:0] = [[a, (x, 5), (x + 3, 2), b], [(x, 5), (x + 3, 8), c]]
    paths = []
    for line in lines:
        for u, v in itertools.pairwise(line):
            if u != v:
                paths.append((u, v, float(rng.choice([0.3, 0.4, 0.5, 0.6]))))
    pads = [box(i - 0.5, j - 0.5, i + 0.5, j + 0.5) for i, j in taps]
    fixed = unary_union(pads + [LineString([u, v]).buffer(w / 2) for u, v, w in paths])
    guards = []
    for _ in range(5):
        i, j = rng.uniform([3, 2], [9, 8])
        guards.append(
            box(i - 0.4, j - 0.7, i + 0.4, j + 0.7).difference(fixed.buffer(0.12))
        )
    room = box(edge, edge, 12 - edge, 10 - edge) - unary_union(guards)
    n = len(taps) - 1
    currents = 2 * np.column_stack(
        (np.ones(n + 1), -np.vstack([np.ones(n) / n, np.eye(n)]))
    )
    if family == "slots":
        # Several separated reinforcement regions on a continuous track.
        room = room.difference(
            unary_union([box(i, 0, i + 0.6, 10) for i in [3, 5, 7, 9]])
        )
        currents = np.array([[2.0, -1.9, -0.1], [2.0, -0.4, -1.6]])
    if family == "bus":
        currents = np.array(
            [[2.0, -1.6, -0.3, -0.1], [2.0, -0.1, -0.2, -1.7], [2.0, -0.2, -1.5, -0.3]]
        )
    if family == "dual_feed":
        currents = np.array(
            [[1.0, 1.0, -1.0, -1.0], [2.0, 0.0, 0.0, -2.0], [0.0, 2.0, -2.0, 0.0]]
        )
    return taps, paths, pads, fixed, room, currents


def board_text(taps, paths):
    text = """(kicad_pcb (version 20260206) (generator "test")
    (layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user))
    (gr_rect (start 0 0) (end 12 10) (stroke (width 0.05) (type default)) (fill no) (layer "Edge.Cuts"))
    (footprint "fixture" (layer "F.Cu") (at 0 0)
        (property "Reference" "J1" (at 1 1) (layer "F.SilkS") (hide yes))
"""
    for k, (i, j) in enumerate(taps):
        text += f'    (pad "{k + 1}" smd rect (at {i} {j}) (size 1 1) (layers "F.Cu") (net "rail"))\n'
    text += ")\n"
    for u, v, w in paths:
        text += f'    (segment (start {u[0]} {u[1]}) (end {v[0]} {v[1]}) (width {w}) (layer "F.Cu") (net "rail"))\n'
    return text + ")\n"


def verify(board, fills, pads, currents, pitch):
    t = 0.035
    film = width.film_g(width.W_SHEET, t, 10.0, True, "ipc2221") * 1e-3 / width.W_SHEET
    rows = []
    for values in currents:
        amps = values[values > 0].sum()
        r = copper_sheet.evaluate(
            "rail",
            board.tracks,
            [],
            [(str(i), g, [LAYER]) for i, g in enumerate(pads)],
            fills,
            {str(i): v for i, v in enumerate(values)},
            {LAYER: t},
            1.6,
            {LAYER: film},
            pitch=pitch,
        )
        rows.append(
            {
                "mW": r["power"] * amps**2 * 1000,
                "mV": r["drop"] * amps * 1000,
                "rise_K": r["rise"] * amps**2,
            }
        )
    return rows


def buffer_control(window, cap):
    """Conventional constant-offset pour, clipped to allowed space."""
    lo, hi = (
        0.0,
        max(
            window.fixed.bounds[2] - window.fixed.bounds[0],
            window.fixed.bounds[3] - window.fixed.bounds[1],
        ),
    )
    saved = None
    for _ in range(19):
        mid = (lo + hi) / 2
        shape = window.fixed.buffer(mid).intersection(window.design.buffer(-0.003))
        r = window.minimum / 2
        opened = shape.buffer(-r).buffer(r)
        parts = tuple(
            p
            for p in getattr(opened, "geoms", [opened])
            if p.intersection(window.fixed).area > 0
        )
        area = sum(p.difference(window.fixed).area for p in parts)
        if area > cap:
            hi = mid
        else:
            lo = mid
            if area > 0:
                saved = parts, area
    if not saved:
        raise ValueError("no conventional pour")
    parts, area = saved
    return Addition(
        parts, area, window.solve(window.mask(unary_union(parts)) | window.base)
    )


def run(job):
    root, family, seed, method, area, pitch, grid = job
    folder = root / f"{family}-{seed}-{method}"
    folder.mkdir()
    t = time.monotonic()
    record = {
        "family": family,
        "seed": seed,
        "method": method,
        "area_cap": area,
        "grid": grid,
        "pitch": pitch,
    }
    try:
        # Historical equal-area experiments used a smaller common window.
        taps, paths, pads, fixed, room, currents = fixture(
            family, seed, edge=1.0 if area is not None else 0.5
        )
        record["available_mm2"] = room.difference(fixed).area
        src = folder / "fixed.kicad_pcb"
        src.write_text(board_text(taps, paths))
        w = StateWindow(
            fixed, room, pads, currents, pitch=grid, minimum=0.2, thickness_mm=0.035
        )
        path = src
        result = w.baseline
        if method != "stock":
            proposal = (
                buffer_control(w, area)
                if method == "buffer"
                else w.propose(area, method)
            )
            if method == "trim":
                ref = json.loads(
                    (root / f"{family}-{seed}-full" / "metrics.json").read_text()
                )
                if (
                    ref["status"] != "measured"
                    or ref["pitch"] != list(pitch)
                    or ref["grid"] != grid
                    or ref["area_cap"] is not None
                ):
                    raise ValueError("no matched full-space measurement")
                limits = (
                    np.ptp([[v["mW"] for v in rows] for rows in ref["checks"]], axis=0)
                    / 1000
                )
                proposal = w.trim_trial(proposal, limits)
            path = folder / "trial.kicad_pcb"
            with cw.seeded_uuids(cw.uuid_seed(family, seed, method)):
                cw.append_items(
                    src, path, zones=proposal.zones(load(str(src)), "rail", LAYER, 0.2)
                )
            record.update(parts=len(proposal.parts), polygon_area=proposal.area_mm2)
            result = proposal.predicted
        record.update(
            predicted_mW=(result.watts * 1000).tolist(), proposal_s=time.monotonic() - t
        )
        raw = drc.run(path, folder / "drc.json", cache=False)
        status = drc.summary(raw)
        record.update(
            status, warnings=sum(v["severity"] == "warning" for v in raw["violations"])
        )
        if status["errors"] or status["unconnected"]:
            raise ValueError("DRC")
        fills = fills_of(str(path)).get("rail", {})
        shape = unary_union(fills.get(LAYER, []))
        extra = shape.difference(fixed)
        record.update(
            added=extra.area, refill_s=time.monotonic() - t - record["proposal_s"]
        )
        if method != "stock" and (
            extra.area <= 1e-6
            or (area is not None and extra.area > area + 1e-6)
            or extra.difference(room).area > 1e-6
            or fixed.union(shape).geom_type != "Polygon"
        ):
            raise ValueError("refill area, guards or connectivity")
        board = load(str(path))
        record["refill_mW"] = (w.solve(w.base | w.mask(shape)).watts * 1000).tolist()
        record["checks"] = [verify(board, fills, pads, currents, h) for h in pitch]
        record["status"] = "measured"
    except (ValueError, RuntimeError, ArithmeticError, OSError, KeyError) as exc:
        record.update(status="rejected", reason=str(exc))
    record.update(
        seconds=time.monotonic() - t, rss_MiB=resource.getrusage(0).ru_maxrss / 1024
    )
    (folder / "metrics.json").write_text(json.dumps(record, allow_nan=False))
    return record


def comparisons(records):
    """Evaluate every paired comparison, including rejected proposals."""
    cases = {}
    for rec in records:
        key = rec["family"], rec["seed"], rec["area_cap"], rec["grid"]
        cases.setdefault(key, {})[rec["method"]] = rec
    for (family, seed, area, grid), arms in cases.items():
        candidate = "full" if "full" in arms else "envelope"
        if candidate not in arms:
            continue
        trial = arms[candidate]
        for method, control in arms.items():
            if method == candidate:
                continue
            row = {
                "family": family,
                "seed": seed,
                "area_cap": area,
                "grid": grid,
                "control": method,
            }
            if any(r["status"] != "measured" for r in (control, trial)):
                yield {**row, "decision": "unmeasured"}
                continue

            def measurements(record):
                return {
                    h: dict(enumerate(rows))
                    for h, rows in zip(record["pitch"], record["checks"], strict=True)
                }

            before, after = measurements(control), measurements(trial)
            reason = screen_gain(before, after, rise_limit_K=10.0)
            if method == "trim":
                equivalent = control["added"] < trial["added"] and unresolved_change(
                    after, before, rise_limit_K=10.0
                )
                reason = "trim within mesh sensitivity" if equivalent else "retain full"
            if before.keys() != after.keys() or not before:
                yield {**row, "decision": reason}
                continue
            fine = min(before)
            old, new = (max(v["mW"] for v in r[fine].values()) for r in (before, after))
            yield {
                **row,
                "decision": reason or "advance",
                "control_mm2": control["added"],
                "trial_mm2": trial["added"],
                "control_mW": old,
                "trial_mW": new,
                "gain_pct": 100 * (1 - new / old),
            }


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("out", type=Path)
    ap.add_argument("--seeds", nargs="+", type=int, default=list(range(3)))
    ap.add_argument(
        "--methods",
        nargs="+",
        choices=["stock", "buffer", "uniform", "nominal", "envelope", "full"],
        default=None,
    )
    ap.add_argument(
        "--trim",
        action="store_true",
        help="Check low-dissipation removal against the full-space solution",
    )
    ap.add_argument("--grid", type=float, default=0.1)
    ap.add_argument(
        "--area",
        type=float,
        help="Optional fixed-area ablation in the historical window",
    )
    ap.add_argument("--pitch", type=float, nargs="+", default=[0.25, 0.125])
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--families", choices=FAMILIES + HARD, nargs="+", default=FAMILIES)
    args = ap.parse_args()
    if len(set(args.pitch)) < 2 or any(h <= 0 for h in args.pitch):
        ap.error("supply at least two distinct positive mesh pitches")
    if args.area is None:
        args.methods = args.methods or ["stock", "full"]
        if set(args.methods) - {"stock", "full"}:
            ap.error("controlled growth methods need an explicit --area")
    else:
        args.methods = args.methods or ["stock", "buffer", "nominal", "envelope"]
        if "full" in args.methods:
            ap.error("omit --area for full space")
    if args.trim and "full" not in args.methods:
        ap.error("--trim needs the uncapped full-space reference")
    args.out.mkdir()
    jobs = [
        (args.out, f, s, m, args.area, args.pitch, args.grid)
        for s in args.seeds
        for f in args.families
        for m in args.methods
    ]
    records = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for row in pool.map(run, jobs):
            records.append(row)
            print(json.dumps(row), flush=True)
        if args.trim:
            trials = [
                (root, f, s, "trim", area, pitch, grid)
                for root, f, s, m, area, pitch, grid in jobs
                if m == "full"
            ]
            for row in pool.map(run, trials):
                records.append(row)
                print(json.dumps(row), flush=True)
    with (args.out / "comparison.csv").open("w", newline="") as stream:
        table = csv.DictWriter(
            stream,
            fieldnames=[
                "family",
                "seed",
                "area_cap",
                "grid",
                "control",
                "control_mm2",
                "trial_mm2",
                "control_mW",
                "trial_mW",
                "gain_pct",
                "decision",
            ],
        )
        table.writeheader()
        table.writerows(comparisons(records))
