# SPDX-License-Identifier: GPL-3.0-or-later
"""Retry every unsuccessful group from a private stage_reopen campaign."""
from pathlib import Path
import argparse
import json
import time

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks
from haslam.stage.options import operating_facts
from stage_synth import wire_option, source_circuit, prepose


def retry(doc, dest):
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    work = src.parent / "stage.work"
    full = source_circuit(src, load(str(work/"board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]:s for s in build(full, facts=False)["structures"]}
    checks = InterfaceChecks()
    data["failed"] = []
    dest.mkdir(exist_ok=True, parents=True)
    for i, row in enumerate(data["groups"]):
        if "error" not in row:
            continue
        cells = [by[k] for k in row["cells"]]
        out = dest/f"g{i}"
        out.mkdir(exist_ok=True)
        srcdir = work/f"g{i}"
        primary = srcdir/"cell-0-parent-0/t0/poses.kicad_pcb"
        initial = srcdir/"alone.kicad_pcb"
        attempts = row["retries"] = []
        if not initial.exists():
            from haslam.route.critical_write import stage
            initial = out/"seed.kicad_pcb"
            try:
                stage(srcdir/"blank.kicad_pcb", out, "seed")
                prepose(srcdir/"blank.kicad_pcb", initial, cells)
            except Exception as exc:
                attempts.append(dict(error=str(exc)))
                data["failed"].append(row)
                continue
        for pose, corridor in [(primary, False), (initial, True), (primary, True)]:
            if not pose.exists():
                continue
            start = time.monotonic()
            attempt = dict(pose=pose.stem, corridor=corridor)
            attempts.append(attempt)
            dst = out/f"trial-{len(attempts)}.kicad_pcb"
            try:
                m, path = wire_option(pose, dst, cells, full, facts, checks, corridor=corridor)
                m["source"] = dict(board=str(src), stage_board=str(path))
                data["modules"].append(m)
                row["initial_error"] = row.pop("error")
                row.update(verification=m["verification"], ports=len(m["ports"]), capacity_verified=False)
                break
            except Exception as exc:
                attempt["error"] = f"{type(exc).__name__}: {exc}"[:500]
                if any(s in str(exc) for s in ("footprint_type_mismatch", "no switching-loop quote")):
                    break
            finally:
                attempt["seconds"] = time.monotonic()-start
        if "error" in row:
            data["failed"].append(row)
        print(doc.parent.name, i, "error" not in row, len(attempts), flush=True)
    (dest/"stage.json").write_text(json.dumps(data))


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    with ProcessPoolExecutor(2, max_tasks_per_child=1) as pool:
        tasks = [pool.submit(retry, doc, args.out/doc.parent.name) for doc in sorted(args.root.glob("*/stage.json"))
                 if not (args.out/doc.parent.name/"stage.json").exists()]
        for task in tasks:
            task.result()
