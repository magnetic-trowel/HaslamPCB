# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a process-minimum pilot on unresolved routing groups. Keep failed diagnostics."""

from pathlib import Path
import argparse
import json
import time

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks
from haslam.stage.options import operating_facts
from stage_flex import flexible
from stage_synth import source_circuit
from stage_compare import failure


def run(i, path, dest, strategy, cases):
    data = json.loads(path.read_text())
    src = Path(data["board"])
    work = src.parent / "stage.work"
    full = source_circuit(src, load(str(work / "board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]: s for s in build(full, facts=False)["structures"]}
    checks = InterfaceChecks()
    for g, row in enumerate(data["groups"]):
        if cases and f"{i}-{g}" not in cases:
            continue
        if failure(row.get("error", "")) != "routing":
            continue
        out = dest / f"{i}-{g}"
        out.mkdir(parents=True, exist_ok=True)
        for j, pose in enumerate(("cell-0-parent-0/t0/poses.kicad_pcb", "alone.kicad_pcb")):
            start = time.monotonic()
            try:
                m, board = flexible(
                    work / f"g{g}" / pose,
                    out / f"pass-{j}.kicad_pcb",
                    [by[k] for k in row["cells"]],
                    full,
                    facts,
                    checks,
                    compact=True,
                    planar_strategy=strategy,
                )
                m["source"] = dict(board=str(src), stage_board=str(board))
                (out / "candidate.json").write_text(json.dumps(m))
                print(i, g, j, "candidate", len(m["ports"]), time.monotonic() - start, flush=True)
                break
            except Exception as exc:
                print(i, g, j, repr(exc)[:180], time.monotonic() - start, flush=True)


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument(
        "--strategy",
        choices=("pilot", "internal", "all"),
        default="internal",
        help="avoid single-barrel overloads on internal trees or also external trees",
    )
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--cases", nargs="+", help="replay a subset by 1-based board and 0-based group, e.g. 1-0")
    args = ap.parse_args()
    with ProcessPoolExecutor(args.workers, max_tasks_per_child=1) as pool:
        jobs = [
            pool.submit(run, i, path, args.out.resolve(), args.strategy, args.cases)
            for i, path in enumerate(sorted(args.root.glob("*/stage.json")), 1)
            if (not args.cases or any(c.startswith(f"{i}-") for c in args.cases))
            and any(failure(r["error"]) == "routing" for r in json.loads(path.read_text())["failed"])
        ]
        for job in jobs:
            job.result()
