# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched routing ablation on cached dispatch inputs. Requires KiCad and Linux."""
import argparse
from copy import deepcopy
import json
import math
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time

from haslam.stage import dispatch, pathways, spatial


def save(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False)+"\n")


def read(path):
    return json.loads(path.read_text())


def cpu():
    return sum(t.ru_utime+t.ru_stime for t in map(resource.getrusage,
               (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)))


def menus(source,manifest,folder):
    report=read(manifest)
    if report["input_sha256"]!=dispatch.digest(source):
        raise ValueError("changed input")
    original=Path(report["offers"])
    board=dispatch.load(source)
    result={}
    controls={}
    for mode in ("control","spatial"):
        start=cpu()
        menu=folder/mode
        menu.mkdir()
        row=deepcopy(report)
        count=added=0
        atlas=None
        for c in row["cells"]:
            for key in ("used","selected","study","geometry","spatial_pose_matched"):
                c.pop(key,None)
            for o in c.get("offers",[]):
                path=original/o["file"]
                if dispatch.digest(path)!=o["sha256"]:
                    raise ValueError("changed offer")
                m=read(path)
                previous=m.pop("spatial_poses",[])
                poses=[p for p in m.pop("host_poses",[]) if p not in previous]
                extra=[]
                if mode=="spatial" and atlas is None:
                    atlas=spatial.Atlas(board,m.get("feeds"))
                fits=pathways.proposals(board,m,c,feeds=m.get("feeds"),capacity=True,
                                        anticipate=True,atlas=atlas,extra=extra)
                for _,pose in fits:
                    if list(pose) not in poses:
                        poses.append(list(pose))
                if mode=="control":
                    controls[path.name]=poses
                elif poses!=controls[path.name]:
                    raise ValueError("changed baseline proposals")
                metrics={}
                pathways.merge(m,metrics,poses,extra)
                count+=len(poses)
                added+=metrics.get("spatial_added",0)
                save(menu/path.name,m)
                o.update(sha256=dispatch.digest(menu/path.name),metrics=metrics)
        row.update(offers=str(menu),complete=False)
        save(folder/(mode+".json"),row)
        result[mode]=dict(poses=count,extra=added,cpu=round(cpu()-start,3))
    save(folder/"menus.json",result)
    print(folder.name,"menus",result,flush=True)


def run(source,folder,mode,seed,seconds):
    from haslam.route import drc
    report=read(folder/(mode+".json"))
    work=folder/f"{mode}-{seed}"
    work.mkdir()
    out=work/"board.kicad_pcb"
    axes="W,displaced"+(",spatial" if mode=="spatial" else "")
    print(folder.name,mode,seed,"starting",flush=True)
    start=cpu()
    clock=time.monotonic()
    with (work/"route.log").open("w") as log:
        rc=subprocess.run([sys.executable,"-m","haslam.joint.cli","run",source,out,
            "--seed",str(seed),"--time",str(seconds),"--max-iters","0","--no-modules",
            "--report",work/"report.json","--set","stages.stage_modules="+report["offers"],
            "--set","stages.stage_pick_axes="+axes],stdout=log,stderr=subprocess.STDOUT,
            env=dict(os.environ,HASLAM_BUDGET="work",PYTHONHASHSEED="0",HASLAM_WORKERS="1",
                     OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",NUMBA_NUM_THREADS="1")).returncode
    row=dict(board=folder.name,mode=mode,seed=seed,seconds=seconds,exit=rc,
             wall=round(time.monotonic()-clock,3),cpu=round(cpu()-start,3),
             input=report["input_sha256"],routed=False,retained=False)
    try:
        for line in (work/"route.log").read_text(errors="replace").splitlines():
            if line.startswith("[haslam.budget] "):
                row["charged_s"]=json.loads(line.split("] ",1)[1])["charged_s"]
        if out.exists():
            row["output"]=dispatch.digest(out)
            verify=work/"verify"
            verify.mkdir()
            shutil.copyfile(out,verify/out.name)
            for ext in (".kicad_pro",".kicad_dru"):
                if source.with_suffix(ext).exists():
                    shutil.copyfile(source.with_suffix(ext),verify/out.with_suffix(ext).name)
            dr=drc.run(str(verify/out.name),str(verify/"drc.json"),cache=False)
            row.update(opens=len(dr["unconnected_items"]),
                       errors=sum(v["severity"]=="error" for v in dr["violations"]))
            board=dispatch.load(out)
            stage=read(work/"report.json").get("stage") or {}
            audit=dispatch.audit(report,source,out,stage)
            save(work/"readback.json",audit)
            used=[c for c in audit["cells"] if c.get("used")]
            anchors={name for c in used for name in c["roles"]["controller"]}
            row.update(mm=round(sum(math.dist(t.start,t.end) for t in board.tracks),3),
                       vias=len(board.vias),mechanical=audit["mechanics"]["clear"],
                       routed=bool(not rc and not row["opens"] and not row["errors"] and audit["pads_match"]),
                       chosen=[c["selected"] for c in used],
                       spatial_scored=any(v.get("used") for v in stage.get("spatial",{}).values()),
                       spatial_used=any(c["spatial_pose_matched"] for c in used),
                       anchors={f.ref:[f.x,f.y,f.rot] for f in board.footprints if f.ref in anchors})
            row["retained"]=bool(row["routed"] and used and audit["complete"] and
                                 len(used)==sum(bool(c.get("offers")) for c in audit["cells"]))
    except (ValueError,FileNotFoundError,KeyError,RuntimeError) as e:
        row.update(verification_error=type(e).__name__+": "+str(e)[:120])
    save(work/"result.json",row)
    print(row,flush=True)
    return row


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination",type=Path)
    parser.add_argument("--case",nargs=3,action="append",required=True,metavar=("NAME","BOARD","DISPATCH"))
    parser.add_argument("--seconds",type=int,default=120)
    parser.add_argument("--seeds",type=int,nargs="+",default=[2713])
    args=parser.parse_args()
    rows=[]
    root=args.destination.resolve()
    root.mkdir(parents=True)
    for j,(name,board,manifest) in enumerate(args.case):
        folder=root/name
        folder.mkdir()
        source=Path(board).resolve()
        menus(source,Path(manifest),folder)
        for i,seed in enumerate(args.seeds):
            order=("control","spatial")
            for mode in (order[::-1] if (i+j)%2 else order):
                mem,=[int(s.split()[1]) for s in Path("/proc/meminfo").read_text().splitlines()
                      if s.startswith("MemAvailable:")]
                if mem<3*1024**2:
                    raise MemoryError("less than 3 GiB available")
                rows.append(run(source,folder,mode,seed,args.seconds))
                save(root/"results.json",rows)


if __name__=="__main__":
    main()
