# SPDX-License-Identifier: GPL-3.0-or-later
"""Spend a fixed number of seeded placement trials. No outcome-based retries."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from experiment9 import read, sha


def run(work, dest, arms, pilot, cad, wheel, workers, *, first=None):
    jobs = read(work/"inputs.json")

    def trial(key):
        job = jobs[key]
        folder = work/"jobs"/key
        source = Path(job["data"])
        if sha(source/"start.kicad_pcb") != job["pcb"] or sha(folder/"problem.json") != job["identity"]:
            raise ValueError("stale fixture")
        decision = read(folder/"session.json")
        if decision.get("failed"):
            return
        pose = folder/"pose.json"
        if sha(pose) != decision["pose"]:
            raise ValueError("stale pose")
        directory = dest/key
        directory.mkdir(exist_ok=True, parents=True)
        for arm in arms:
            out = directory/arm
            if out.exists():
                raise FileExistsError(out)
            cmd = [sys.executable, pilot, "--data", source, "--out", out, "--pose", pose,
                   "--arm", arm, "--seed", str(job["seed"]), "--time", "150", "--rounds", "2",
                   "--pitch", "0.5", "--cad", cad, "--wheel-python", wheel]
            if arm == "fit" and "reserve" in job:
                request = folder/"reserve.json"
                if sha(request) != job["reserve"]:
                    raise ValueError("stale reservation")
                cmd.extend(["--reserve", request])
            else:
                for peer in ([first/key/arm] if first else [directory/"raw"]):
                    if (peer/"result.json").is_file():
                        cmd.extend(["--share-route", peer])
            with (directory/(arm+".log")).open("xb") as log:
                status = subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT).returncode
            if not (out/"result.json").exists():
                raise RuntimeError("missing native receipt for "+key)
            print(key, arm, "recorded" if status == 0 else "audit failure ledger", flush=True)

    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(trial, jobs))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for name in ("work", "dest", "pilot", "cad", "wheel"):
        p.add_argument(name, type=Path)
    p.add_argument("--first", type=Path)
    p.add_argument("--arms", nargs="+", choices=("raw", "fit"), default=["raw", "fit"])
    p.add_argument("--workers", type=int, default=3)
    a = p.parse_args()
    run(a.work, a.dest, a.arms, a.pilot, a.cad, a.wheel, a.workers, first=a.first)
