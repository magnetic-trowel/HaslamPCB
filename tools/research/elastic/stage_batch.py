# SPDX-License-Identifier: GPL-3.0-or-later
"""KiCad synthesis. Use a new private output directory for every campaign."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time


def run(src, dest, args):
    dest.mkdir(parents=True)
    board = dest / src.name
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        f = src.with_suffix(suffix)
        if f.exists():
            shutil.copy2(f, board.with_suffix(suffix))
    if not args.local:
        path = args.pack / "facts" / (src.parent.name + ".facts.json")
        raw = json.loads(path.read_text())
        if not raw.get("cells"):
            raise ValueError(f"missing operating facts: {path}")
        board.with_suffix(".haslam_intent.json").write_text(json.dumps(
            {"schema": "haslam.intent/1", "facts": raw}))
    cmd = [sys.executable, "tools/research/elastic/stage_synth.py", str(board), str(dest / "stage.json"),
           "--method", args.method, "--jobs", "1", "--variants", str(args.trials), "--trials", str(args.trials), "--seed", "0"]
    start = time.monotonic()
    with (dest / "log").open("w") as log:
        child = subprocess.Popen(cmd, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            code = child.wait(args.timeout)
        except subprocess.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait()
            code = "timeout"
    result = dict(board=src.parent.name, code=code, seconds=time.monotonic()-start)
    if code == 0:
        doc = json.loads((dest / "stage.json").read_text())
        result.update(modules=len(doc["modules"]), failures=[r["error"] for r in doc["failed"]],
                      ports=sum(len(m["ports"]) for m in doc["modules"]))
    (dest / "summary.json").write_text(json.dumps(result))
    print(json.dumps(result), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--timeout", type=int, default=None, help="optional explicit per-board limit in seconds, default is unlimited")
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--method", choices=("auto", "wire", "pour", "both"), default="auto")
    parser.add_argument("--local", action="store_true")
    args = parser.parse_args()
    paths = sorted(args.pack.glob("local-inputs/**/*.kicad_pcb" if args.local else "boards/*/board.kicad_pcb"))
    with ThreadPoolExecutor(args.workers) as pool:
        list(pool.map(lambda p: run(p, args.out.resolve()/p.parent.name, args), paths))
