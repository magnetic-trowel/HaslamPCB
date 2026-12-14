# SPDX-License-Identifier: GPL-3.0-or-later
"""Run human-board loop diagnostics on private KiCad copies from stage_batch."""
import argparse
import csv
import json
import subprocess
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.excite.cellquote import quote_cells
from haslam.stage import terms
from stage_synth import groups_of, source_circuit


def evaluate(case, board, pack, saved, out, defined=False):
    path = saved / board.parent.name / "stage.work/board.kicad_pcb"
    full = source_circuit(board, load(str(path)))
    cells = [s for s in build(full, facts=False)["structures"] if s["kind"] == "commutation_cell"]
    if defined:
        from haslam.stage.options import operating_facts
        facts = operating_facts(saved / board.parent.name / "board.kicad_pcb")
    else:
        facts = json.loads((pack / "facts" / (board.parent.name + ".facts.json")).read_text())
    report = out / f"{case}.drc.json"
    cache = out / f"{case}.json"
    if not report.exists():
        subprocess.run(["kicad-cli", "pcb", "drc", "--refill-zones", "--severity-all",
                        "--format", "json", "-o", str(report), str(path)], check=True)
    drc = json.loads(report.read_text())
    opens = drc.get("unconnected_count", len(drc["unconnected_items"]))
    errors = sum(v["severity"] == "error" for v in drc["violations"])
    rows = []
    if not (opens or errors):
        if not cache.exists():
            # Keep large human-layout windows within a smaller memory envelope.
            # Record the pitch so that coarsened results can be filtered separately.
            rows = quote_cells(str(path), intent=facts, drc=str(report), max_cells=100_000)
            tmp = cache.with_suffix(".tmp")
            tmp.write_text(json.dumps(rows))
            tmp.replace(cache)
        rows = json.loads(cache.read_text())
    for index, group in enumerate(groups_of(cells, {})):
        measured = [next((r for r in rows if terms._is_cell(r["source"], c["id"])), {})
                    for c in group["cells"]]
        ok = all(r.get("state") == "ok" for r in measured)
        yield dict(case=case, group=index, cells=len(measured),
                   board_opens=opens, board_errors=errors,
                   state="ineligible" if opens or errors else "ok" if ok else "unquoted",
                   closed=sum(r.get("state") == "ok" for r in measured),
                   max_pitch_mm=max((r.get("pitch", 0) for r in measured), default=0) or None,
                   L_nH=sum(r["L_nH"] for r in measured) if ok else None,
                   R_mohm=sum(r["R_mohm"] for r in measured) if ok else None)


def run(job):
    return list(evaluate(*job))


if __name__ == "__main__":
    from concurrent.futures import ProcessPoolExecutor

    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("pack", "saved", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--defined", action="store_true", help="use stage_define sidecars in saved")
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    boards = sorted(args.pack.glob("boards/*/board.kicad_pcb"))
    jobs = [(i, board, args.pack, args.saved, args.out, args.defined) for i, board in enumerate(boards, 1)]
    with ProcessPoolExecutor(args.workers, max_tasks_per_child=1) as pool, (args.out / "reference.csv").open("w") as f:
        for case, rows in enumerate(pool.map(run, jobs), 1):
            if case == 1:
                writer = csv.DictWriter(f, list(rows[0]))
                writer.writeheader()
            writer.writerows(rows)
            f.flush()
