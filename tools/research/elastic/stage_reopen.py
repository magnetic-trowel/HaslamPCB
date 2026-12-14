# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen blank poses saved by stage_batch. Use only trusted, private trial directories.
No stage is accepted based on a previous routing result. Produce a new directory for each revision.
"""
import argparse
import json
import resource
import time
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.options import operating_facts
from haslam.stage.interface import InterfaceChecks
from stage_synth import groups_of, wire_option, source_circuit


def reopen(source, dest, *, prepose=False):
    work = source / "stage.work"
    full = source_circuit(source / "board.kicad_pcb", load(str(work / "board.kicad_pcb")))
    full.path = str(source / "board.kicad_pcb")
    facts = operating_facts(full.path)
    cells = [s for s in build(full, facts=False)["structures"] if s["kind"] == "commutation_cell"]
    checks = InterfaceChecks()
    result = dict(board=full.path, modules=[], failed=[], groups=[])
    for index, group in enumerate(groups_of(cells, {})):
        gd = work / f"g{index}"
        src = gd / "cell-0-parent-0/t0/poses.kicad_pcb"
        if prepose or not src.is_file():
            src = gd / "alone.kicad_pcb"
        if not src.exists():
            ids = [c["id"] for c in group["cells"]]
            msg = "no saved group pose"
            if (source / "stage.json").exists():
                failures = json.loads((source / "stage.json").read_text())["failed"]
                msg = next((f["error"] for f in failures if set(f["cells"]) == set(ids)), msg)
            row = dict(cells=ids, pose=None, required=len(checks.contract(full, group["cells"]).external), error=msg)
            result["failed"].append(row)
            result["groups"].append(row)
            continue
        out = dest / f"g{index}"
        out.mkdir(parents=True, exist_ok=True)
        record = out / "result.json"
        if not record.exists():
            start = time.monotonic()
            ids = [c["id"] for c in group["cells"]]
            row = dict(cells=ids, pose=src.stem, required=len(checks.contract(full, group["cells"]).external))
            dst = out / "routed.kicad_pcb"
            try:
                spec, path = wire_option(src, dst, group["cells"], full, facts, checks)
                spec["source"] = dict(board=full.path, stage_board=str(path))
                row["module"] = spec
            except Exception as exc:
                row["error"] = f"{type(exc).__name__}: {exc}"[:500]
            proof = dst.with_suffix(".connectivity.json")
            if not proof.exists():
                proof = dst.with_suffix(".retry.connectivity.json")
            if proof.exists():
                row.update(json.loads(proof.read_text()))
            row["seconds"] = time.monotonic() - start
            row["process_peak_kib"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
            tmp = record.with_suffix(".tmp")
            tmp.write_text(json.dumps(row))
            tmp.replace(record)
        row = json.loads(record.read_text())
        if "module" in row:
            result["modules"].append(row.pop("module"))
        else:
            result["failed"].append(row)
        result["groups"].append(row)
        print(source.name, index, row, flush=True)
    if len(result["groups"]) == len(groups_of(cells, {})):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "stage.json").write_text(json.dumps(result))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--prepose", action="store_true", help="route the initial pose even if trial poses exist")
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    from concurrent.futures import ProcessPoolExecutor
    jobs = []
    for source in sorted(args.root.resolve().glob("*")):
        dest = args.out.resolve() / source.name
        if (source / "stage.work/board.kicad_pcb").is_file() and not (dest / "stage.json").exists():
            jobs.append((source, dest))
    # Release cached meshes and KiCad models between independent boards.
    with ProcessPoolExecutor(args.workers, max_tasks_per_child=1) as pool:
        pending = [pool.submit(reopen, src, dst, prepose=args.prepose) for src, dst in jobs]
        for future in pending:
            future.result()
