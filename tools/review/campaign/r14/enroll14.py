# SPDX-License-Identifier: GPL-3.0-or-later
"""Check a neutral layout's held assembly with the free parts removed on a copy."""
from collections import Counter
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


def anchors(folder, out):
    import pcbnew
    reset = json.loads((folder / "reset.json").read_text())
    b = pcbnew.LoadBoard(str(folder / "start.kicad_pcb"))
    gone = []
    for fp in list(b.GetFootprints()):
        if fp.GetReference() in reset["free"]:
            gone.append(fp.GetReference())
            b.Remove(fp)
    if sorted(gone) != sorted(reset["free"]) or not pcbnew.SaveBoard(str(out), b):
        raise ValueError("partial fixed board")


def screen(folder, dest):
    from haslam.review.dc import Snapshot
    from haslam.review.intent import fixed_geometry, with_fixed_objects
    from haslam.stage import mechanics

    src = folder / "start.kicad_pcb"
    snapshot = Snapshot(src)
    board = snapshot.board
    reset = json.loads((folder / "reset.json").read_text())
    fixed = mechanics.anchor_parts(board, reset["fixed"])
    if set(fixed)!=set(reset["fixed"]):
        raise ValueError("missing anchor")
    holds = [a for a in fixed_geometry(with_fixed_objects(board, fixed), ())
             if a["status"] == "approval_required"]
    dest.mkdir(parents=True)
    for ext in (".kicad_pro", ".kicad_dru"):
        if src.with_suffix(ext).exists():
            shutil.copyfile(src.with_suffix(ext), dest / ("start" + ext))
    dst = dest / src.name
    subprocess.run([os.environ["HASLAM_KICAD_PYTHON"], __file__, "copy", folder, dst],
                   check=True, timeout=90, capture_output=True)
    report = dest / "drc.json"
    subprocess.run([os.environ["HASLAM_KICAD_CLI"], "pcb", "drc", "--all-track-errors",
                    "--format", "json", "-o", report, dst], check=True, capture_output=True, timeout=90)
    drc = json.loads(report.read_text())
    errors = Counter(q["type"] for q in drc["violations"] if q["severity"] == "error")
    return dict(free=len(reset["free"]), fixed=len(reset["fixed"]), layers=len(board.stackup.copper),
                held_pairs=len(holds), artwork=bool(snapshot.saved.artwork or board.copper),
                errors=dict(errors), compatible=not (holds or errors or snapshot.saved.artwork or board.copper))


if __name__ == "__main__":
    if sys.argv[1] == "copy":
        anchors(*map(Path, sys.argv[2:]))
    else:
        for folder in map(Path, sys.argv[2:]):
            try:
                result = screen(folder.resolve(), Path(sys.argv[1]).resolve() / folder.name)
                print(folder.name, json.dumps(result, sort_keys=True), flush=True)
            except Exception as exc:
                print(folder.name, type(exc).__name__, str(exc)[:100], flush=True)
