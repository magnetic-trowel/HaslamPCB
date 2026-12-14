#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile geometry proposals and independently measure all selected operating cases.

The diagnostic campaign keeps geometric successes even if the stronger electrical
gate rejects them. Only passing groups are eligible for the filtered manifest.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
import json
from pathlib import Path
import resource
import time
import traceback

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks, _verify_ports
from haslam.stage.options import operating_facts
from haslam.stage.thermal import Screen
from stage_capacity import annotate
from stage_reconcile import run, key
from stage_synth import source_circuit


def replay(i, path, out, files):
    start = time.monotonic()
    dest = out / path.parent.name
    _, count, nets = run(i, path, out / "geometry", files, None)
    dest.mkdir(exist_ok=True, parents=True)
    stage = out / "geometry" / path.parent.name
    doc = dest / "stage.json"
    data = json.loads((stage / "stage.json").read_text())
    src = Path(data["board"])
    b = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    b.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]: s for s in build(b, facts=False)["structures"]}
    checks = InterfaceChecks()
    groups = {key(g): g for g in data["groups"]}
    selected = []
    failed = list(data["failed"])
    for m in data["modules"]:
        # A proof applies only to the geometry actually measured here.
        m.pop("alternatives", None)
        board = Path(m["source"]["stage_board"])
        problems = annotate(m, load(str(board)), checks.fills(board), [by[c] for c in m["cells"]], facts)
        if not problems:
            _verify_ports(board, m["escapes"], fills=checks.fills(board))
        row = groups[key(m)]
        row["path_screen"] = m["path_screen"]
        if problems:
            failed.append(dict(row, error="declared current overload in " + ", ".join(problems)))
        else:
            selected.append(m)
    t = time.monotonic()
    Screen(b, facts)([(m, Path(m["source"]["stage_board"])) for m in data["modules"]])
    data["thermal_profile"] = dict(
        elapsed_s=time.monotonic() - t,
        total_s=time.monotonic() - start,
        max_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    )
    (dest / "proof.json").write_bytes((stage / "proof.json").read_bytes())
    doc.write_text(json.dumps(data, allow_nan=False))
    (dest / "screened.json").write_text(json.dumps(dict(data, modules=selected, failed=failed), allow_nan=False))
    return i, count, nets, len(selected)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--offers", type=Path, help="JSON map of campaign indices to lists of module JSON paths")
    ap.add_argument("--cases", nargs="+", type=int)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args()
    if a.root.resolve() == a.out.resolve():
        ap.error("use a separate output directory")
    offers = json.loads(a.offers.read_text()) if a.offers else {}
    failed = []
    with ProcessPoolExecutor(a.jobs, max_tasks_per_child=1) as pool:
        work = {
            pool.submit(replay, i, p, a.out, list(map(Path, offers.get(str(i), [])))): i
            for i, p in enumerate(sorted(a.root.glob("*/stage.json")), 1)
            if not a.cases or i in a.cases
        }
        for job in as_completed(work):
            try:
                print(*job.result(), flush=True)
            except Exception:
                traceback.print_exc()
                failed.append(work[job])
    if failed:
        raise SystemExit(f"failed boards {failed}")
