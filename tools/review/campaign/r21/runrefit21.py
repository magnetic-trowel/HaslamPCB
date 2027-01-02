# SPDX-License-Identifier: GPL-3.0-or-later
"""Route supplemental placement repairs without admitting them to the leaderboard."""
import argparse
import csv
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

from haslam.review.dc import Snapshot
from run18 import pilot,read,save,sha
from runstats21 import route_info


def signatures(file):
    return {ext:sha(file.with_suffix(ext)) for ext in (".kicad_pcb",".kicad_pro",".kicad_dru")
            if file.with_suffix(ext).is_file()}


def nominate(root,results):
    """Bind the supplemental, originally failed Video revisions to all new artifacts."""
    offered=[]
    for record in results:
        name,seed=record["case"].rsplit("-",1)
        if name!="video":
            continue
        directory=root/"refit"/record["case"]/record["arm"]
        p=directory/"board.kicad_pcb"
        start=root/"runs"/record["case"]/"fit"/"start.kicad_pcb"
        if not record.get("sha256"):
            continue
        if signatures(p)!={**signatures(start),".kicad_pcb":record["sha256"]}:
            raise ValueError("refit submission identity")
        offered.append(dict(board=name,seed=int(seed),arm=record["arm"],file=str(p.resolve()),
                            sha256=record["sha256"]))
    dest=root/"refit/video.json"
    if dest.exists():
        if read(dest)!=offered:
            raise ValueError("changed refit manifest")
        return
    temp=dest.with_suffix(".tmp")
    save(temp,offered)
    temp.rename(dest)


def one(root,repair,cad):
    case,arm=repair.parts[-2:]
    trial=root/"runs"/case/arm
    work=root/"refit"/case/arm
    stage=repair/"placed/board.kicad_pcb"
    old=trial/"preflight.json"
    info=read(repair/"attempt.json")
    if info["case"]!=case or info["arm"]!=arm or arm not in ("retry","capacity2"):
        raise ValueError("unregistered placement")
    if not any(v["severity"]=="error" for v in read(old)["violations"]):
        raise ValueError("original placement not refused")
    if (work/"receipt.json").exists():
        return read(work/"receipt.json")
    row=dict(case=case,arm=arm,initial_errors=info["before"],primary_credit=False)
    work.mkdir(parents=True)
    if case.startswith("camera-") or info.get("after")!=0:
        row.update(status="excluded anchor control" if case.startswith("camera-") else "refit hold")
        save(work/"receipt.json",row)
        return row
    before=signatures(stage)
    start=trial.parent/"fit/start.kicad_pcb"
    if {**before,".kicad_pcb":sha(start)}!=signatures(start):
        raise ValueError("changed project sidecars")
    report=read(repair/"report.json")
    spec=read(repair/"request.json")
    if report["board_sha256"]!=sha(start) or spec["requested"]!=read(trial/"decision.json")["place"]:
        raise ValueError("different parent or author")
    choice,=[r for r in report["placement"]["alternatives"] if r["id"]==info["selected"]]
    seed=case.rsplit("-",1)[1]
    for ext in before:
        shutil.copyfile(stage.with_suffix(ext),work/("placed"+ext))
        if ext!=".kicad_pcb":
            for name in ("routed","board"):
                shutil.copyfile(stage.with_suffix(ext),work/(name+ext))
    pilot.verify(Snapshot(start),Snapshot(work/"placed.kicad_pcb"),choice["place"])
    row.update(input_sha256=before[".kicad_pcb"],status="started")
    def run(label,cmd,limit):
        row["status"]=label
        with (work/(label+".log")).open("xb") as log:
            subprocess.run(cmd,cwd=work,stdout=log,stderr=subprocess.STDOUT,timeout=limit,check=True)
    t=time.monotonic()
    try:
        drc=[os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors","--format","json","-o"]
        run("preflight",drc+["preflight.json","placed.kicad_pcb"],90)
        if any(v["severity"]=="error" for v in read(work/"preflight.json")["violations"]):
            raise ValueError("different preflight")
        run("route",[sys.executable,"-m","haslam.route.cli","route","placed.kicad_pcb","routed.kicad_pcb",
                    "--seed",seed,"--time","210","--rounds","2","--no-finish","--recheck","off",
                    "--report","route.json"],590)
        record,_=route_info(work/"route.json")
        if record["seed"]!=int(seed) or record["opts"]["rounds"]!=2 or record["budget_s"]!=210:
            raise ValueError("route policy mismatch")
        planes=record.get("ref_planes",{})
        row["plane_error"]=bool(planes.get("error"))
        row["planes"]=" ".join(f"{l}={n}" for l,n in sorted(planes.get("nets",{}).items()))
        run("refill",[os.environ["HASLAM_KICAD_PYTHON"],cad,"routed.kicad_pcb","board.kicad_pcb","{}"],90)
        for ext,h in before.items():
            if ext!=".kicad_pcb" and sha(work/("board"+ext))!=h:
                shutil.copyfile(stage.with_suffix(ext),work/("board"+ext))
                row["restored_sidecars"]=True
        run("drc",drc+["drc.json","board.kicad_pcb"],90)
        pilot.verify(Snapshot(start),Snapshot(work/"board.kicad_pcb"),choice["place"])
        final=read(work/"drc.json")
        opened=len(final["unconnected_items"])
        errors=sum(v["severity"]=="error" for v in final["violations"])
        row.update(errors=errors,opens=opened,sha256=sha(work/"board.kicad_pcb"),
                   status="native hold" if opened or errors else "native clean")
    except (subprocess.SubprocessError,ValueError,OSError) as exc:
        row["failure"]=type(exc).__name__
    if signatures(stage)!=before:
        raise ValueError("changed repaired source")
    row["wall_s"]=round(time.monotonic()-t,3)
    save(work/"receipt.json",row)
    return row


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("repair",type=Path)
    parser.add_argument("cad",type=Path)
    a=parser.parse_args()
    results=[]
    for info in sorted(a.repair.glob("*/*/attempt.json")):
        result=one(a.root,info.parent,a.cad)
        print(result["case"],result["arm"],result["status"],result.get("opens"),flush=True)
        results.append(result)
    with (a.root/"refit.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=dict.fromkeys(k for row in results for k in row))
        writer.writeheader()
        writer.writerows(results)
    nominate(a.root,results)
