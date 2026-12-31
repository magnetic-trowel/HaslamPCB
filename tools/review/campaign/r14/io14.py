# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched PATH sensitivity of the KiCad invocation on WSL. Never submit a new board."""
from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import subprocess
import time


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def signature(path):
    q = json.loads(path.read_text())
    q.pop("date", None)
    return sha256(json.dumps(q, sort_keys=True).encode()).hexdigest()


def probe(source, work, isolated, ix):
    environment = os.environ.copy()
    if isolated:
        environment["PATH"] = ":".join(s for s in environment["PATH"].split(":")
                                        if not s.startswith("/mnt/"))
    path = work / ("new-%d.json" % ix)
    cli = Path(environment["HASLAM_KICAD_CLI"])
    if not cli.is_absolute() or not cli.exists():
        raise ValueError("absolute native executable required")
    command = [str(cli), "pcb", "drc", "--all-track-errors", "--format", "json",
               "-o", path.name, "board.kicad_pcb"]
    t = time.monotonic()
    try:
        cp = subprocess.run(command, cwd=work, timeout=150, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env=environment)
        code = str(cp.returncode)
    except subprocess.TimeoutExpired:
        code = "timeout"
    elapsed = time.monotonic() - t
    before = signature(source / "drc.json")
    after = signature(path) if code == "0" else None
    return dict(case=source.parent.name, slot=source.name, isolated=isolated, trial=ix,
                pcb=digest(work / "board.kicad_pcb"), seconds=round(elapsed, 4),
                result=code, old=before, new=after, same=before == after)


def run(runner, out):
    out.mkdir(exist_ok=False)
    jobs = {}
    for source in sorted((runner / "runs").glob("*/capacity/drc.json")):
        if (source.parent / "board.kicad_pcb").is_file():
            jobs.setdefault(source.parent.parent.name.split("-")[0], source.parent)
    if len(jobs) != 8:
        raise ValueError("missing sample")
    with (out / "timing.csv").open("x", newline="") as f:
        rows = None
        for i, (b, source) in enumerate(jobs.items()):
            work = out / b
            work.mkdir()
            for suffix in ("pcb", "pro", "dru"):
                path = source / ("board.kicad_" + suffix)
                if path.exists():
                    shutil.copyfile(path, work / path.name)
            for ix, flag in enumerate((False, True) if i % 2 else (True, False)):
                v = probe(source, work, flag, ix)
                if rows is None:
                    rows = csv.DictWriter(f, fieldnames=list(v), lineterminator="\n")
                    rows.writeheader()
                rows.writerow(v)
                f.flush()
                for path in (p for p in work.glob("board.kicad_*") if p.suffix != ".kicad_prl"):
                    if digest(path) != digest(source / path.name):
                        raise ValueError("native side effect")
                print(b, flag, v["seconds"], v["same"], flush=True)


if __name__ == "__main__":
    p = ArgumentParser()
    p.add_argument("runner", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    run(a.runner, a.out)
