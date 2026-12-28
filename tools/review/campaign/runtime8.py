# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the installed reviewer, no imports from the checkout in the child.

Linux benchmark. Run from a local R8 trial root with an offline installation
using an absolute venv Python path. Store results in a fresh directory.
All timings include cold process startup, solve, serialization and exit.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess
from time import perf_counter

from fixtures8 import read,save,sha


def invoke(exe,folder,label,*args):
    """Measure a single fresh child with no PATH, home or package overrides."""
    dst=folder/(label+".json")
    cmd=[str(exe),"-I","-m","haslam_review.review",*map(str,args)]
    env=dict(PATH="/nonexistent",OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1")
    with dst.open("xb") as f, dst.with_suffix(".log").open("xb") as err:
        begin=perf_counter()
        with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=f,stderr=err,env=env) as proc:
            _,status,res=os.wait4(proc.pid,0)
            proc.returncode=os.waitstatus_to_exitcode(status)
        seconds=perf_counter()-begin
    row=dict(task=label,exit=proc.returncode,wall_s=seconds,cpu_s=res.ru_utime+res.ru_stime,
             max_rss_KiB=res.ru_maxrss,output_B=dst.stat().st_size)
    if proc.returncode not in (0,1) or not row["output_B"]:
        return row,None
    return row,read(dst)


def reissues(old, new):
    """Bind a release upgrade by complete contents, before native verification.

    A new solver version necessarily changes trial IDs and generated UUIDs.
    Do not permit changes in the operating data, diagnostics, protected fills,
    proposals, priorities or estimates to inherit the previous observation.
    The old ID is for looking up the frozen editor run only.
    """
    if not old.get("solver_version") or not new.get("solver_version") or (
            old["solver_version"] == new["solver_version"]):
        raise ValueError("expected a new reviewer version")
    def unpack(report):
        choices=report["assist"]["variants"]
        ids=[v["id"] for v in choices]
        if len(set(ids))!=len(ids) or not all(isinstance(v,str) and v for v in ids):
            raise ValueError("invalid variant IDs")
        rows=[{k:x for k,x in v.items() if k!="id"} for v in choices]
        return ids,dict(report,solver_version=None,assist=dict(report["assist"],variants=rows))
    previous,a=unpack(old)
    current,b=unpack(new)
    if a!=b or set(previous).intersection(current):
        raise ValueError("changed variant contents or source evidence")
    return dict(zip(current,previous,strict=True))


def parity(before,after,*,no_edit=False):
    """Require identical electrical evidence and actual assistance trials.

    Metadata and warning views may gain fields. An independent no-edit
    generation must match every automatic trial without needing the model.
    """
    old,new = (read(p/"request.json") for p in (before,after))
    for name in ("board_sha256","design_sha256","loads_sha256","checks_sha256",
                 "fill_inputs_sha256","results","assumptions"):
        if old.get(name)!=new.get(name):
            raise ValueError(f"changed {name} in {after}")
    claimed=old["assist"]["variants"]
    if no_edit:
        claimed=[r for r in claimed if r["kind"]!="projected"]
    if claimed!=new["assist"]["variants"] or old["assist"]["policy"]!=new["assist"]["policy"]:
        raise ValueError(f"changed trials in {after}")
    for label in (("auto",) if no_edit else ("auto","projected")):
        a,b = (read(p/"run.json").get(label) for p in (before,after))
        if not a and not b:
            continue
        if not a or not b or not a["staged"] or not b["staged"] or a["id"]!=b["id"]:
            raise ValueError(f"mismatched staged trial in {after}")
        pa,pb = before/label,after/label
        if {f.name:sha(f) for f in pa.iterdir()}!={f.name:sha(f) for f in pb.iterdir()}:
            raise ValueError(f"different staged files in {after}")
    return len(claimed)


def run(key,exe,root,*,mode,no_edit=False):
    out=root/key
    out.mkdir()
    path=Path("starts")/key/"board.kicad_pcb"
    original=sha(path)
    data=Path("data")/key.split("-")[0]
    loads=data/"loads.json"
    checks=read(data/"checks.json")
    roles=read(data/"roles.json")
    checks.update(compact_nets=roles["compact"],preserve_nets=roles["preserve_nets"])
    issued=Path("assessed")/key/"start.json"
    if issued.exists():
        for name,req in read(issued)["checks"].get("loops",{}).items():
            if "contact_layers" in req:
                checks["loops"][name]["contact_layers"]=req["contact_layers"]
    spec=out/"checks.json"
    save(spec,checks)
    stats=[]
    def call(label,*args):
        row,item=invoke(exe,out,label,*args)
        stats.append(row)
        if item and item.get("board_sha256") and item["board_sha256"]!=original and not label.startswith("stage"):
            raise ValueError("different board")
        return item
    profile=[path,"--loads",loads,"--checks",spec,"--pitch",".5","--refine"]
    if mode=="profile":
        call("netlist",path,"--netlist")
        call("connectivity",path,"--summary")
        call("paths",*profile,"--guide","traces","--actions","--limit",3)
        call("experiments",*profile,"--guide","experiments","--limit",3,"--actions")
    prior=Path("live")/key/"ordinary"/"decision.json"
    extra=()
    if prior.exists() and not no_edit:
        extra=("--edit",prior)
    full=call("request",*profile,"--assist",*extra)
    outcomes={}
    if full:
        saved=out/"request.json"
        card=call("next","--report",saved,"--next")
        if mode=="profile":
            call("options","--report",saved,"--variant","all")
        call("actions","--report",saved,"--actions","--limit",3)
        variants=full.get("assist",{}).get("variants",[])
        by_kind={item["kind"]:item for item in variants}
        projected=by_kind.get("projected")
        auto=next((item for item in variants if item["kind"]!="projected"),None)
        outcomes["next"]=card.get("trial",{}).get("kind") if card else None
        outcomes["proposals"]=len(variants)
        for name,option in (("projected",projected),("auto",auto)):
            if not option:
                continue
            trial=call("stage-"+name,path,"--report",saved,"--variant",option["id"],"--stage",out/name)
            result=outcomes[name]=dict(kind=option["kind"],id=option["id"],staged=bool(trial))
            if trial:
                assert trial["parent_sha256"]==original and not trial["refilled"]
                assert sha(out/name/trial["board"])==trial["board_sha256"]
            other="guard-ordinary" if name=="projected" else option["kind"]
            d=Path("live")/key/other/"decision.json"
            if d.exists():
                from apply8 import prepare_native
                result["same_editor_request"]=prepare_native(option["edit"])==read(d)
        if projected:
            path_b=Path("live")/key/"guard-ordinary"/"board.kicad_pcb"
            if path_b.exists():
                manifest=out/"portfolio.json"
                save(manifest,dict(boards=dict(input=os.path.relpath(path,out),alternative=os.path.relpath(path_b,out)),
                                   baseline="input",checks=checks,loads=read(loads),pitch_mm=.5))
                comparison=call("compare","--portfolio",manifest,"--actions")
                outcomes["choice"]=comparison and comparison.get("recommended")
                outcomes["unresolved"]=comparison and comparison.get("unresolved")
    if sha(path)!=original:
        raise ValueError("input changed")
    save(out/"run.json",dict(key=key,board_sha256=original,timing=stats,**outcomes))
    print(key,"calls",len(stats),"errors",[r["task"] for r in stats if r["exit"]>1 or not r["output_B"]],
          "next",outcomes.get("next"),"measured",outcomes.get("choice"),flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("python",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--keys",nargs="+")
    p.add_argument("--profile",action="store_true")
    p.add_argument("--no-edit",action="store_true",help="exercise the reviewer without a model proposal")
    p.add_argument("--match",type=Path,help="compare with a previous installed run before using its checks")
    a=p.parse_args()
    if not a.python.is_absolute():
        raise ValueError("use an absolute Python interpreter from a separate install")
    a.output.mkdir(parents=True)
    failed=[]
    total=0
    for key,info in read(Path("starts.json")).items():
        if not info.get("source") or (a.keys and key not in a.keys):
            continue
        run(key,a.python,a.output,mode="profile" if a.profile else "check",no_edit=a.no_edit)
        if a.match:
            try:
                total+=parity(a.match/key,a.output/key,no_edit=a.no_edit)
            except ValueError as exc:
                print("ERROR",str(exc),flush=True)
                failed.append(key)
    if a.match:
        print("Matched trials",total,"failures",failed,flush=True)
    if failed:
        raise SystemExit(1)


if __name__=="__main__":
    main()
