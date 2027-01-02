# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-run the distributed zipapp without a CAD executable or field grades."""
from argparse import ArgumentParser
from hashlib import sha256
import subprocess
import sys
import json

from results18 import BOARDS,SEEDS,Path,read,write


def check(job,app,name):
    path=job/name
    if not (path/"layout.json").exists():
        if (path/"decision.json").exists():
            raise ValueError("placement without plan")
        return dict(status="no report",selected=None,parent=None,moved=None,rotated=None,
                    generations=None,priced=None,relative=None)
    saved=read(path/"layout.json")
    spec=read(path/"request.json")
    parent=None
    if "evolve" in spec:
        source=job/"fit"
        parent=sha256((source/"board.kicad_pcb").read_bytes()).hexdigest()
        evidence=read(source/"measured.json")
        if spec["evolve"]["j_eff_A_mm2"]!={n:evidence["results"][n]["j_eff_A_mm2"]
                  for n in spec["evolve"]["loss_W"] if evidence["results"][n].get("j_eff_A_mm2",0)>0}:
            raise ValueError("changed current density")
        if (parent!=spec["evolve"]["parent_sha256"] or parent!=evidence["board_sha256"]
                or spec["requested"]!=read(source/"decision.json")["place"]
                or any(evidence["results"][net]["loss_W"]!=v for net,v in spec["evolve"]["loss_W"].items())):
            raise ValueError("unbound losses")
    command=[sys.executable,"-I",app,"start.kicad_pcb","--layout","request.json",
             "--loads","loads.json","--checks","checks.json"]
    proc=subprocess.run(command,cwd=path,capture_output=True,env={"PATH":"/nonexistent","OPENBLAS_NUM_THREADS":"1"})
    if proc.returncode not in (0,1):
        raise RuntimeError(proc.stderr[-240:])
    result=json.loads(proc.stdout)
    plan=result["placement"]
    if (result["solver_version"] not in ("0.16.0","0.16.1","0.16.2","0.16.3") or plan!=saved["placement"] or
            result["inputs"]!=saved["inputs"] or result["board_sha256"]!=saved["board_sha256"]):
        raise ValueError("release differs from frozen placement")
    schedule=plan.get("exit_plan",{})
    label=schedule.get("evolved") if parent else next(iter(schedule.get("route_order",[])),None)
    moves=turns=cost=None
    if label:
        choice,=[a for a in plan["alternatives"] if a["id"]==label]
        if (path/"decision.json").exists() and read(path/"decision.json")["place"]!=choice["place"]:
            raise ValueError("different decision")
        if parent:
            origin=spec["requested"]
            other=choice["place"]
            names=set(origin)|set(other)
            moves=sum(origin.get(n)!=other.get(n) for n in names)
            turns=(sum(origin[n][2]!=other[n][2] for n in names) if origin.keys()==other.keys() else None)
            cost=choice["estimates"]["relative_feed_cost"]/plan["alternatives"][0]["estimates"]["relative_feed_cost"]
            if not 0<moves<=spec["evolve"]["rounds"]:
                raise ValueError("locality failed")
    return dict(status="matched",selected=label,parent=parent,moved=moves,rotated=turns,
                generations=len(plan.get("evolution",{}).get("generations",[])),
                priced=len(spec.get("evolve",{}).get("loss_W",{})),relative=cost)


if __name__=="__main__":
    p=ArgumentParser()
    for k in ("runs","app","out"):
        p.add_argument(k,type=Path)
    args=p.parse_args()
    rows=[]
    for b in BOARDS:
        for s in SEEDS:
            for n in ("capacity","capacity2"):
                row=check(args.runs/f"{b}-{s}",args.app.resolve(),n)
                print(b,s,n,row["status"],row["moved"],row["relative"],flush=True)
                rows.append(dict(board=b,seed=s,arm=n,**row))
    write(args.out,rows)
