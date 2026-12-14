# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched board loads, two poses, guarded copper growth and two endpoint DC checks."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import time


def run(case, src, dest):
    from stage_reopen import reopen
    from stage_rescue import retry
    from stage_polish import experiment
    from stage_flex import recover
    from stage_stress import stress
    root = dest/src.name
    final = root/"final"
    if (final/"stress.json").exists():
        return case
    start = time.monotonic()
    ref = root/"initial"
    fallback = root/"fallback"
    if not (ref/"stage.json").exists():
        reopen(src, ref, prepose=True)
    if not (fallback/"stage.json").exists():
        retry(ref/"stage.json", fallback)
    flex = root/"flex"
    if not (flex/"stage.json").exists():
        recover(fallback/"stage.json", flex)
    comparison = root/"copper"
    if not (comparison/"comparison.json").exists():
        experiment((case, flex/"stage.json", comparison))
    doc = json.loads((flex/"stage.json").read_text())
    for row in json.loads((comparison/"comparison.json").read_text()):
        if row.get("selected"):
            candidate = json.loads((comparison/f"g{row['group']}"/"selected.json").read_text())
            index = next(i for i, m in enumerate(doc["modules"]) if m["cells"]==candidate["cells"])
            doc["modules"][index] = candidate
    from haslam.stage.thermal import Screen
    from haslam.stage.options import operating_facts
    from haslam.board.kicad_file import load
    from stage_synth import source_circuit
    source = Path(doc["board"])
    full = source_circuit(source, load(str(source.parent/"stage.work"/source.name)))
    Screen(full,operating_facts(source))([(m,m["source"]["stage_board"]) for m in doc["modules"]])
    final.mkdir(exist_ok=True)
    doc["seconds_this_session"] = time.monotonic()-start
    (final/"stage.json").write_text(json.dumps(doc))
    stress(final/"stage.json", final)
    print("completed",case,len(doc["modules"]),len(doc["failed"]),flush=True)
    return case


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path, help="complete saved batch, including source and stage.work poses")
    ap.add_argument("out", type=Path)
    ap.add_argument("--workers",type=int,default=2)
    args = ap.parse_args()
    sources = sorted(args.root.resolve().glob("*/board.haslam_intent.json"))
    with ProcessPoolExecutor(args.workers,max_tasks_per_child=1) as pool:
        tasks = [pool.submit(run, i, p.parent, args.out.resolve()) for i,p in enumerate(sources,1)]
        for task in as_completed(tasks):
            task.result()
