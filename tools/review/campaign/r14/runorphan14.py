# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect a copy of unbound files without promoting them to trial status."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import time


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def audit(path, destination):
    trial = json.loads(path.read_bytes())
    original = path.with_name("board.kicad_pcb")
    if not original.is_file() or trial.get("sha256"):
        return
    if trial["status"]!="failed":
        raise ValueError("unexpected orphan")
    target = destination/path.parts[-3]/path.parts[-2]
    target.mkdir(parents=True)
    copies = [original] + [f for f in path.parent.glob("board.*")
                           if f.suffix in (".kicad_pro",".kicad_dru")]
    recorded = {f:digest(f) for f in [path,*copies]}
    for f in copies:
        if digest(Path(shutil.copyfile(f,target/f.name)))!=recorded[f]:
            raise ValueError("copy failed")
    row = dict(case=path.parts[-3],slot=path.parts[-2],stage=trial["failed_stage"],
               failure=trial["failure"],result_sha256=recorded[path],
               orphan_sha256=recorded[original],diagnostic_only=True)
    t = time.monotonic()
    with (target/"audit.log").open("wb") as log:
        try:
            action = subprocess.run([os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors",
                                     "--format","json","-o","drc.json",original.name],cwd=target,
                                    stdout=log,stderr=subprocess.STDOUT,timeout=360)
            row["returncode"] = action.returncode
        except subprocess.TimeoutExpired:
            row["timeout"] = True
    row["diagnostic_s"] = time.monotonic()-t
    if row.get("returncode")==0:
        drc = json.loads((target/"drc.json").read_bytes())
        row.update(opens=len(drc["unconnected_items"]),
                   errors=dict(Counter(x["type"] for x in drc["violations"] if x["severity"]=="error")),
                   warnings=dict(Counter(x["type"] for x in drc["violations"] if x["severity"]!="error")))
    if any(digest(f)!=h for f,h in recorded.items()) or digest(target/original.name)!=recorded[original]:
        raise ValueError("edited board or source")
    (target/"observation.json").write_text(json.dumps(row,sort_keys=True,indent=2)+"\n",encoding="utf-8")
    print(row,flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    a = p.parse_args()
    for f in sorted((a.work/"runs").glob("*/*/result.json")):
        audit(f,a.work/"diagnostic")
