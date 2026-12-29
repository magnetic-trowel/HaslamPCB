# SPDX-License-Identifier: GPL-3.0-or-later
"""Spend the second slot on a different drawing from a frozen set of proposals."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

from experiment9 import read,save,sha


def poses(root,key):
    d = root/"jobs"/key
    receipt = read(d/"session.json")
    if "failed" in receipt:
        return {}
    if receipt["pose"]!=sha(d/"pose.json"):
        raise ValueError("changed drawing")
    return read(d/"pose.json")["requested"]


def run(root,pilot,cad,wheel,workers):
    jobs = read(root/"origin/inputs.json")
    follow = read(root/"coach/inputs.json")
    sealed = read(root/"priorities.json")
    if sealed["source_sha256"]!=sha(root/"term11.json"):
        raise ValueError("changed electrical roles")
    def trial(key):
        job = jobs[key]
        if (any(follow[key].get(k)!=v for k,v in job.items())
                or sha(Path(job["data"])/"start.kicad_pcb")!=job["pcb"]):
            raise ValueError("different design")
        before = root/"first"/key/"fit"
        out = root/"contest"/key
        out.mkdir(parents=True)
        original = poses(root/"origin",key)
        revision = poses(root/"coach",key)
        tried = []
        if (before/"decision.json").exists():
            tried = [read(before/"decision.json")["id"]]
        goals = sealed["priorities"][job["board"]]
        options = dict(concepts=dict(revision=revision) if revision else {},
                       tried=tried,priorities=goals)
        save(out/"options.json",options)
        save(out/"seed.json",dict(requested=original))
        cmd = [sys.executable,pilot,"--data",job["data"],"--out",out/"layout",
               "--pose",out/"seed.json","--competition",out/"options.json",
               "--arm","layout","--seed",str(job["seed"]),"--time","150","--rounds","2",
               "--pitch","0.5","--cad",cad,"--wheel-python",wheel]
        if "reserve" in follow[key]:
            reserve = root/"coach/jobs"/key/"reserve.json"
            if sha(reserve)!=follow[key]["reserve"]:
                raise ValueError("changed reservation")
            cmd.extend(["--reserve",reserve])
        with (out/"layout.log").open("xb") as f:
            status = subprocess.run(cmd,stdout=f,stderr=subprocess.STDOUT).returncode
        print(key,status,flush=True)
    with ThreadPoolExecutor(workers) as pool:
        list(pool.map(trial,jobs))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("root","pilot","cad","wheel"):
        p.add_argument(arg,type=Path)
    p.add_argument("--workers",type=int,default=3)
    a=p.parse_args()
    run(a.root,a.pilot,a.cad,a.wheel,a.workers)
