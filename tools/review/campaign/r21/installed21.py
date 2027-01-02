# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the actual author packets through an isolated offline distribution."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time


def read(path):
    return json.loads(path.read_bytes())


def run(root,pyz,out):
    records=[]
    for k,s in read(root/"drafts.json").items():
        f=root/"runs"/k/"fit"
        prev=read(root/"capacity2/jobs"/k/"previous.json")
        base=read(root/"retry/jobs"/k/"previous.json")
        msg=prev.pop("physics_review",None)
        if prev!=base:
            raise ValueError("different native observations")
        record=dict(case=k,exposure=bool(msg),sha256=s["sha256"])
        records.append(record)
        if not msg:
            if s["sha256"]:
                raise ValueError("missing author feedback")
            continue
        pcb=f/"board.kicad_pcb"
        if hashlib.sha256(pcb.read_bytes()).hexdigest()!=s["sha256"]:
            raise ValueError("different draft")
        args=[sys.executable,"-I",pyz,pcb,"--coach","--drc-report",f/"drc.json",
              "--loads",f/"loads.json","--checks",f/"checks.json"]
        if (f/"measured.json").exists():
            args.extend(["--report",f/"measured.json"])
        t=time.monotonic()
        packet=json.loads(subprocess.check_output(args))
        record.update(cold_s=time.monotonic()-t,measured=bool(msg.get("loaded")),
                      bytes=len(json.dumps(msg,separators=(",",":")).encode()),
                      exact=packet==msg)
    with out.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in records for k in r)))
        w.writeheader()
        w.writerows(records)
    print(len(records),sum(bool(r.get("exact")) for r in records))


if __name__=="__main__":
    run(*map(Path,sys.argv[1:]))
