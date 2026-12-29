# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Isolate the board heat-spreading response to a declared package heat vector.

This separate experiment omits copper Joule heat and never changes the audit
outcome. Use the full field run for a complete operating-point comparison.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path
from time import perf_counter

import lock10 as lock
from run10 import independent, fingerprint, native_sources, read_cached


def settings(spec, board):
    def number(x):
        return type(x) in (float, int) and math.isfinite(x)
    if (not spec.get("source") or not spec.get("assumptions")
            or not number(spec["ambient_C"]) or not number(spec["h_W_m2K"])
            or spec["h_W_m2K"] <= 0):
        raise ValueError("invalid thermal evidence")
    refs = defaultdict(int)
    for fp in board.footprints:
        refs[fp.ref] += 1
    for ref, watts in spec["part_W"].items():
        if refs[ref] != 1 or not number(watts) or watts < 0:
            raise ValueError("unknown part or invalid thermal power")
    if not any(spec["part_W"].values()):
        raise ValueError("part-only heating needs nonzero declared power")


def sample(path, board, fills, spec, pitch):
    import numpy as np
    import fields10 as f
    f.canonical_order(board)
    board.stackup, _, _ = f.evaluate.assume_stackup(board)
    bm = f.BoardMesh(str(path), f.evaluate.board_window(board), pitch, nsub=2,
                     b=board, fills=fills, topology="check")
    if bm.n_bridges or any(bm.topology[k] for k in ("splits", "joins", "unresolved")):
        raise ValueError("invalid electrical mesh support")

    class NoJoule:
        @staticmethod
        def joule(_power):
            return np.zeros(bm.m.lab.shape, dtype=float)
    result = f.thermal_map(bm, NoJoule(), spec, None)
    if not math.isclose(result["part_W"], math.fsum(spec["part_W"].values()), rel_tol=1e-12):
        raise ArithmeticError("package heat did not reach the substrate")
    return dict(pitch_mm=pitch, **result)


def measure(root, board, spec, arms=(), seeds=()):
    independent()
    import fields10
    start = perf_counter()
    manifest = lock.read(root/"manifest.json")
    if lock.digest(manifest["rows"]) != manifest["manifest_sha256"]:
        raise ValueError("invalid manifest")
    inputs, labels, records = {}, [], {}
    code = fingerprint("native")
    case = None
    for row in manifest["rows"]:
        if (not row["chosen"] or row["board"] != board or arms and row["arm"] not in arms
                or seeds and row["seed"] not in seeds):
            continue
        key, contract = row["job"], row["lock"]
        if key != lock.digest(contract) or row["case"] != lock.digest(contract["fixture"]):
            raise ValueError("changed audit binding")
        if case is not None and row["case"] != case:
            raise ValueError("same board label has multiple contracts")
        case = row["case"]
        labels.append({k:v for k,v in row.items() if k != "lock"})
        if key in records:
            continue
        data = read_cached(root/key, code, key, "native")
        if data is None:
            raise ValueError("missing native audit")
        records[key] = dict(strict=data["strict"], grids=[])
        if data["strict"]:
            inputs[key] = native_sources(root/key, data)
            settings(spec, inputs[key][1])
    if not labels:
        raise ValueError("no matching submissions")
    plan = fields10.common_pitches(inputs) if inputs else dict(complete=False, pitches_mm=[])
    if plan["complete"]:
        for key, args in inputs.items():
            grids = records[key]["grids"]
            for pitch in plan["pitches_mm"]:
                grids.append(sample(*args, spec, pitch))
            records[key]["stackup"] = args[1].stackup.to_dict()
    return dict(experiment="declared_package_heat_only", joule_heat=False, spec=spec,
                manifest_sha256=manifest["manifest_sha256"], labels=labels, records=records,
                plan=plan, native_code=code, solver_code=fingerprint("field"),
                script_sha256=lock.sha(__file__), seconds=perf_counter()-start)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path, help="run10 directory with sealed native receipts")
    ap.add_argument("board")
    ap.add_argument("spec", type=Path, help="declared thermal.json")
    ap.add_argument("report", type=Path, help="new diagnostic JSON path")
    ap.add_argument("--arm", action="append", default=[])
    ap.add_argument("--seed", action="append", type=int, default=[])
    args = ap.parse_args()
    if args.report.exists():
        raise ValueError("use an unused diagnostic path")
    out = measure(args.output, args.board, lock.read(args.spec), args.arm, args.seed)
    lock.write(args.report, out)
    print(len(out["labels"]), out["plan"]["pitches_mm"], round(out["seconds"], 3))
