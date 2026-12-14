#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Screen every bridge in an isolated stage campaign at its declared current.

Indexing is stable against the original sorted campaign. --replace INDEX=FILE
accepts a partial rerun stage.json or a single upgraded module. Only the CSVs
are anonymous. Keep all detailed JSON and generated KiCad files private.
"""

import argparse
from collections import Counter
from copy import deepcopy
import csv
import json
from pathlib import Path
import resource
import time

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.route.critical_recheck import fills_of
from haslam.stage.interface import InterfaceChecks
from haslam.stage.options import operating_facts
from haslam.stage.phase_capacity import stress
from stage_synth import source_circuit


def replacements(entries):
    by = {}
    for item in entries:
        index, path = item.split("=", 1)
        doc = json.loads(Path(path).read_text())
        for m in doc.get("modules", [doc]):
            for cell in m["cells"]:
                by[int(index), cell] = m
    return by


def reopen_bridge(module, blank, full, facts, cells, checks, dest, *, corners=True):
    """Rebuild the tree with phase launches first, then retest supply via loads."""
    from haslam.physics.feeds import pad_currents
    from haslam.route import critical_write
    from haslam.stage import wire
    from haslam.stage.dc_screen import screen
    from haslam.stage.phase_capacity import phase_targets
    from stage_geometry import repair_bridge
    from stage_synth import boundary_currents

    original = load(module["source"]["stage_board"])
    outputs = {r["net"] for r in phase_targets(original, cells, facts, module["escapes"])}
    contract = checks.contract(full, cells)
    currents = boundary_currents(
        full, {r for _, r in contract.parts}, contract.external, facts, include_internal=True
    )
    plan = pad_currents(full, facts)
    errors = []
    for expanded in (False, True):
        folder = dest / ("expanded" if expanded else "fixed")
        folder.mkdir(parents=True, exist_ok=True)
        try:
            src = blank
            if expanded:
                src = folder / "expanded.kicad_pcb"
                wire.spread_pose(blank, src, cells, original=full, silk=True, corridor=True)
            pilot = folder / "pilot.kicad_pcb"
            lanes = wire.route(
                src, pilot, cells, full, currents, checks, grid=0.075, compact=True, planar=outputs, perimeter=True
            )
            target = deepcopy(module)
            target["escapes"] = lanes["nets"]
            rows = screen(load(str(pilot)), checks.fills(pilot), target["escapes"], plan)
            bypass = {r["net"] for r in rows if r["external"] and r.get("max_via_util", 0.0) > 1}
            if bypass:
                pilot = critical_write.stage(pilot, folder, "bypass")
                driven = {p for p, a in plan.items() if a}
                wire.movable_ports(
                    pilot,
                    cells,
                    full,
                    checks,
                    target["escapes"],
                    relocate=bypass,
                    bypass=dict.fromkeys(bypass, driven),
                )
            target["source"]["stage_board"] = str(pilot)
            target["interface_policy"] = dict(
                method="wire",
                grid=0.075,
                perimeter=True,
                compact=True,
                corridor=expanded,
                planar=sorted(outputs),
                bypass=sorted(bypass),
            )
            return repair_bridge(target, full, facts, cells, checks, folder, corners=corners)
        except (ValueError, RuntimeError) as exc:
            errors.append(str(exc))
    raise ValueError(f"no feasible planar pilot: {errors}")


def assess(index, campaign, out, replacement, *, corners, repair, reopen=False):
    doc = json.loads(campaign.read_text())
    selected = {cid: m for m in doc["modules"] for cid in m["cells"]}
    groups = {cid: i for i, g in enumerate(doc["groups"]) for cid in g["cells"]}
    if not any(cid.startswith("cell:half_bridge:") for cid in groups):
        return
    src = Path(doc["board"])
    full = source_circuit(src, load(str(src.parent / "stage.work/board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    structures = {s["id"]: s for s in build(full, facts=False)["structures"] if s["kind"] == "commutation_cell"}
    checks = InterfaceChecks()
    cache = {}
    attempted = set()
    ids = [k for k in groups if k.startswith("cell:half_bridge:")]
    for j, cid in enumerate(ids):
        g = groups[cid]
        active = replacement.get((index, cid), selected.get(cid))
        c = structures.get(cid)
        base = dict(
            board=index,
            group=g,
            cell=j,
            source="updated" if (index, cid) in replacement else "campaign",
            topology=("discrete" if c and c.get("switches") else "integrated" if c else "unknown"),
        )
        dest = out / f"{index}-{g}-{j}"
        dest.mkdir(exist_ok=True, parents=True)
        state = "missing_module"
        result = None
        upgrade = ""
        start = time.monotonic()
        if active and c:
            state = "error"
            try:
                path = active["source"]["stage_board"]
                members = [structures[k] for k in active["cells"]]
                key = id(active)
                if key not in cache:
                    board = load(str(path))
                    checks.contract(full, members).check(board)
                    cache[key] = stress(
                        board, fills_of(str(path)), members, facts, active["escapes"], corners=corners
                    )
                result = cache[key]
                (dest / "screen.json").write_text(json.dumps(result))
                row = [r for r in result["results"] if r["cell"] == cid]
                if not row:
                    raise ValueError("no phase report for recognized bridge")
                state = (
                    "unresolved"
                    if any(r["state"] != "nominal" for r in row)
                    else "overload"
                    if any(r["over_limit"] for r in row)
                    else "estimated"
                )
            except Exception as exc:
                (dest / "error.txt").write_text(repr(exc))
        elif c is None:
            state = "unrecognized"
        elapsed = time.monotonic() - start
        if repair and state == "overload" and key not in attempted:
            attempted.add(key)
            from stage_geometry import repair_bridge

            try:
                if reopen:
                    blank = src.parent / "stage.work" / f"g{g}" / "alone.kicad_pcb"
                    m = reopen_bridge(
                        active, blank, full, facts, members, checks, dest / "reopen", corners=corners
                    )
                else:
                    m = repair_bridge(active, full, facts, members, checks, dest / "repair", corners=corners)
                (dest / "candidate.json").write_text(json.dumps(m))
                upgrade = "candidate"
            except Exception as exc:
                (dest / "repair-error.txt").write_text(repr(exc))
                upgrade = "failed"
        print(index, g, j, state, round(elapsed, 2), upgrade, flush=True)
        cases = [r for r in (result or {}).get("results", []) if r["cell"] == cid]
        for k, r in enumerate(cases or [{}]):
            rec = dict(
                base,
                phase=k if r else "",
                cell_state=state,
                stress_state=r.get("state", state),
                sharing="single_pin_extremes" if corners else "equal_parallel_pins",
                alternate=upgrade,
                screen_seconds=round(elapsed, 4) if k == 0 else "",
                process_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss if k == 0 else "",
            )
            for key in (
                "declared_A",
                "load_A",
                "port_width_mm",
                "full_output_width_mm",
                "meets_full_output",
                "rise_K",
                "rise_delta_K",
                "loss_W",
                "drop_mV",
                "max_via_util",
                "over_limit",
            ):
                rec[key] = r.get(key, "")
            yield rec


def prove_upgrades(root, upgrades):
    """Recheck proposed replacements individually before changing an incumbent."""
    from stage_proof import verify

    docs = sorted(root.glob("*/stage.json"))
    for candidate in sorted(upgrades.glob("*/candidate.json")):
        index = int(candidate.parent.name.split("-")[0])
        doc = json.loads(docs[index - 1].read_text())
        m = json.loads(candidate.read_text())
        dest = candidate.parent / "proof"
        dest.mkdir(exist_ok=True)
        manifest = dest / "stage.json"
        manifest.write_text(json.dumps(dict(doc, modules=[m])))
        try:
            (check,) = verify(manifest, dest)
            if any(check[k] for k in ("errors", "opens", "narrow")):
                raise ValueError("DRC, connectivity or width failed")
            if m["phase_stress"]["state"] != "estimated":
                raise ValueError("incomplete stress")
        except Exception as exc:
            (dest / "failed.txt").write_text(repr(exc))
            print(candidate.parent.name, "failed", flush=True)
            continue
        (dest / "checked.json").write_text(json.dumps(m))
        print(candidate.parent.name, "passed", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--replace", action="append", default=[])
    ap.add_argument("--boards", nargs="+", type=int)
    ap.add_argument("--equal", action="store_true", help="assume equal current in parallel package pins")
    ap.add_argument("--repair", action="store_true", help="propose new copper for overloaded phases")
    ap.add_argument("--reopen", action="store_true", help="rebuild phase and supply trees from an isolated pose")
    ap.add_argument("--prove", action="store_true", help="recheck existing upgrades in output, then exit")
    args = ap.parse_args()
    if args.prove:
        prove_upgrades(args.root, args.output)
        raise SystemExit
    by = replacements(args.replace)
    dest = args.output.resolve()
    dest.mkdir(exist_ok=True, parents=True)
    counts = Counter()
    with (dest / "phase-paths.csv").open("w", newline="") as f:
        writer = None
        for i, path in enumerate(sorted(args.root.glob("*/stage.json")), 1):
            if args.boards and i not in args.boards:
                continue
            for rec in assess(
                i, path, dest, by, corners=not args.equal, repair=args.repair or args.reopen, reopen=args.reopen
            ):
                if writer is None:
                    writer = csv.DictWriter(f, fieldnames=list(rec))
                    writer.writeheader()
                writer.writerow(rec)
                if rec["screen_seconds"] != "":
                    counts[rec["cell_state"]] += 1
                f.flush()
    print(dict(counts))
