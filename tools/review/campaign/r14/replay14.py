# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the distributed archive against pinned decisions, with no CAD on PATH."""
from argparse import ArgumentParser
import csv
import json
import os
from pathlib import Path
from subprocess import run
from time import monotonic
from options14 import read, select, stamp


def invoke(config,out,*params):
    env={**os.environ,"PATH":"/nonexistent"}
    log=out.with_suffix(".log")
    started=monotonic()
    with out.open("xb") as target,log.open("xb") as err:
        proc=run(["/usr/bin/time","-o",out.with_suffix(".time"),"-f","%U %S %M",
                  config.python,"-I",config.tool,*params],env=env,stdout=target,stderr=err)
    elapsed=monotonic()-started
    if proc.returncode not in (0,1) or not out.stat().st_size:
        raise ValueError(f"portable execution failed for {out.name}, code {proc.returncode}")
    u,s,rss=out.with_suffix(".time").read_text().splitlines()[-1].split()
    return read(out),dict(seconds=round(elapsed,4),cpu_s=float(u)+float(s),rss_KiB=int(rss))


def placement(a,case,slot,info):
    root=a.runner/"runs"/case/slot
    if not (root/"result.json").exists() and not root.with_suffix(".skip").exists():
        raise ValueError("pending run")
    if not (root/"layout.json").exists():
        return dict(status="no plan to repeat")
    original=read(root/"layout.json")
    parent=Path(info["data"])/"start.kicad_pcb"
    if stamp(parent)!=original["board_sha256"] or stamp(parent)!=info["pcb"]:
        raise ValueError("changed start")
    args=[parent,"--layout",root/"request.json"]
    for field in ("loads","checks"):
        if original["inputs"][field]:
            args.extend(["--"+field,root/(field+".json")])
    output=a.output/(case+"-"+slot+".json")
    new,time=invoke(a,output,*args)
    first=original["placement"]
    after=new["placement"]
    def menu(p):
        return {r["id"]:r["place"] for r in p["alternatives"]}
    def traces(p):
        return {r["id"]:r.get("trial_paths") for r in p["alternatives"]}
    report=dict(**time,inputs=new["request_sha256"]==original["request_sha256"],
                board=new["board_sha256"]==original["board_sha256"],
                offers=len(menu(first)),identical_geometry=menu(first)==menu(after),
                paths=traces(first)==traces(after),
                order=first.get("exit_plan",{}).get("route_order")==after.get("exit_plan",{}).get("route_order"),
                advice=first.get("exit_plan",{}).get("advice")==after.get("exit_plan",{}).get("advice"))
    report["status"]="matched" if all(report[k] for k in ("inputs","board","identical_geometry","paths","order","advice")) else "different"
    return report


def copper(a,path,method):
    parent=read(path)
    ref=a.work/"offers"/f'{parent["board"]}-{parent["seed"]}-{parent["arm"]}'/method
    if not (ref/"menu.json").exists():
        return dict(status="no menu to repeat")
    orig=read(ref/"outcomes.json")
    source=Path(parent["file"])
    if stamp(source)!=orig["parent_sha256"]:
        raise ValueError("stale parent")
    flags=[]
    if method.startswith("model-"):
        flags.extend(["--edit",ref/"edit.json"])
    base=Path(parent["data"])
    target=a.output/(ref.parent.name+"-"+method)
    target.mkdir()
    doc,primary=invoke(a,target/"screen.json",source,"--assist","--charge",ref/"sources.json",
                       "--pitch","0.5","--loads",base/"loads.json","--checks",base/"checks.json",*flags)
    menu,secondary=invoke(a,target/"menu.json","--report",target/"screen.json","--variant","all")
    chosen=select(menu,method)
    def items(doc,picks):
        edits={v["id"]:v["edit"] for v in doc["assist"]["variants"]}
        return {label:edits[k] for label,k in picks.items()}
    new=items(doc,chosen)
    before=items(read(ref/"screen.json"),orig["selected"])
    return dict(seconds=primary["seconds"]+secondary["seconds"],
                cpu_s=primary["cpu_s"]+secondary["cpu_s"],rss_KiB=max(primary["rss_KiB"],secondary["rss_KiB"]),
                offers=len(before),board=doc["board_sha256"]==orig["parent_sha256"],
                identical_geometry=new==before,same_handles=chosen==orig["selected"],
                status="matched" if new==before and doc["board_sha256"]==orig["parent_sha256"] else "different")


def main(a):
    a.output.mkdir(parents=True,exist_ok=False)
    tool=stamp(a.tool)
    jobs=read(a.runner/"common/inputs.json")
    rows=[]
    for slot in a.stages:
        for case,j in sorted(jobs.items()):
            if slot.startswith("capacity"):
                result=placement(a,case,slot,j)
            else:
                path=a.runner/"edits"/j["board"]/"parent.json"
                if not path.exists() or read(path)["seed"]!=j["seed"]:
                    continue
                result=copper(a,path,slot)
            print(case,slot,result["status"],result.get("offers",0),flush=True)
            rows.append(dict(case=case,stage=slot,tool_sha256=tool,**result))
    if tool!=stamp(a.tool):
        raise ValueError("changed application")
    with (a.output/"replay.csv").open("x",newline="") as f:
        table=csv.DictWriter(f,list(dict.fromkeys(k for r in rows for k in r)),lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


if __name__=="__main__":
    parser=ArgumentParser()
    for item in ("python","tool","runner","work","output"):
        parser.add_argument(item,type=Path)
    parser.add_argument("stages",nargs="+",choices=["capacity","capacity2","r14","model-origin","model-plain"])
    main(parser.parse_args())
