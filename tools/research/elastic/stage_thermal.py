#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the coupled screen on existing stage manifests and their saved KiCad geometry."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import resource
import time
import traceback

from haslam.board.kicad_file import load
from haslam.stage.options import operating_facts
from haslam.stage.thermal import annotate, package_plan
from stage_synth import source_circuit


def run(item):
    index, path, dest = item
    start = time.monotonic()
    doc = json.loads(path.read_text())
    src = Path(doc["board"])
    board = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    board.path = str(src)
    plan = package_plan(board, operating_facts(src))
    for module in doc["modules"]:
        try:
            annotate(module, module["source"]["stage_board"], plan)
        except Exception as e:
            traceback.print_exc()
            module["thermal"] = dict(state="unresolved", reason=str(e), verified=False, requests=[])
    doc["thermal_profile"] = dict(
        elapsed_s=time.monotonic() - start, max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    )
    dest = dest / path.parent.name
    dest.mkdir(parents=True, exist_ok=True)
    (dest / path.name).write_text(json.dumps(doc, allow_nan=False))
    return index, [(m["thermal"]["state"], len(m["thermal"]["requests"])) for m in doc["modules"]]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--cases", type=int, nargs="+")
    a = parser.parse_args()
    if a.root.resolve() == a.dest.resolve():
        parser.error("write enriched copies in a separate directory")
    paths = sorted(a.root.glob("*/stage.json"))
    with ProcessPoolExecutor(a.jobs, max_tasks_per_child=1) as pool:
        for i, f in [
            (i, pool.submit(run, (i, p, a.dest))) for i, p in enumerate(paths, 1) if not a.cases or i in a.cases
        ]:
            try:
                print(f.result(), flush=True)
            except Exception:
                print("failed", i, flush=True)
                traceback.print_exc()
