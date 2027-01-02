# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic after primary submission. No routing or opportunity for winner credit."""
from pathlib import Path
import csv
import json
import subprocess
import sys
import time


def read(f):
    return json.loads(f.read_bytes())


def errors(f):
    return sum(v["severity"]=="error" for v in read(f)["violations"])


def recover(root,work,pyz,out):
    rows = []
    for job in sorted((root/"runs").iterdir()):
        for arm in ("retry","capacity2"):
            trial = job/arm
            if not (trial/"preflight.json").exists() or not errors(trial/"preflight.json"):
                continue
            lane = work/job.name/arm
            info = lane/"attempt.json"
            if info.exists():
                rows.append(read(info))
                continue
            lane.mkdir(parents=True,exist_ok=True)
            fit = job/"fit"
            row = dict(case=job.name,arm=arm,before=errors(trial/"preflight.json"))
            start = time.monotonic()
            req = read(fit/"request.json")
            req["requested"] = read(root/arm/"jobs"/job.name/"pose.json")["requested"]
            request = lane/"request.json"
            request.write_text(json.dumps(req))
            command = [sys.executable,"-I",pyz,fit/"start.kicad_pcb"]
            report = lane/"report.json"
            result = subprocess.run(command+["--layout",request,"--checks",fit/"checks.json",
                                             "--loads",fit/"loads.json"],capture_output=True)
            if result.stdout:
                report.write_bytes(result.stdout)
                choice = read(report)["placement"].get("exit_plan",{}).get("route_order",[])
            else:
                (lane/"failed.log").write_bytes(result.stderr)
                choice = []
            row.update(options=len(choice),held=not bool(choice))
            if choice:
                stage = lane/"placed"
                subprocess.run(command+["--report",report,"--variant",choice[0],"--stage",stage],
                               check=True,capture_output=True)
                native = stage/"native.json"
                subprocess.run(["kicad-cli","pcb","drc","--format","json","-o",native,
                                stage/"board.kicad_pcb"],check=True,capture_output=True)
                row.update(after=errors(native),selected=choice[0])
            row["seconds"]=time.monotonic()-start
            info.write_text(json.dumps(row))
            rows.append(row)
    print(rows)
    with out.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader()
        w.writerows(rows)


if __name__=="__main__":
    recover(*map(Path,sys.argv[1:]))
