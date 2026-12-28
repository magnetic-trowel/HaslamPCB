# SPDX-License-Identifier: GPL-3.0-or-later
"""Bridge a prospectively fixed placement crossover to the public no-model host.

Every source comes from the new router run (no previous projection), on
the same field cohort as finish8.py. Bind the original route receipt and
the independently refilled checkpoint. Include all failed parents in the
eligibility counts, regardless of public reviewer output.
"""
import argparse
from pathlib import Path
import shutil

from fixtures8 import read,save,sha
from finish8 import BOARD,check_stats
from placement8 import BUDGET,FIELD,ROUNDS,copy_files,files


def receipt(source,key,name,plan):
    item=plan["pool"][key]
    board=source/"pool"/key/BOARD
    arrival=read(board.parent/"complete.json")
    dispatch=read(board.parent/"route.json")
    seed=arrival["group"].split("-")[-1]
    if (item["origin"]!="new" or arrival["name"]!=name or arrival["files"]!=files(board)
            or any(arrival[k]!=v for k,v in item.items())
            or str(dispatch["seed"])!=seed or dispatch["budget_s"]!=BUDGET
            or dispatch["opts"]["rounds"]!=ROUNDS or dispatch["opts"]["passes"]!=0
            or dispatch["seconds"]!=arrival["route_seconds"]):
        raise ValueError("unmatched routing record for "+key)
    check=source/"checks"/key
    stats=read(check/"stats.json")
    check_stats(stats,name,board,check)
    if sha(check/"audit.json")!=stats["audit_sha256"]:
        raise ValueError("changed reference audit")
    return board,stats,dict(complete=sha(board.parent/"complete.json"),route=sha(board.parent/"route.json"),
                            budget_s=BUDGET,seed=seed,elapsed_s=arrival["route_seconds"],pool=key,
                            status=arrival["route_status"],opens=stats["opens"],errors=stats["errors"],
                            clean=stats["clean"],checked_sha256=stats["refilled_sha256"])


def freeze(source,original,out,arm="joint"):
    from editor8 import mounting_faces,Snapshot
    from outcomes8 import observed
    plan=read(source/"plan.json")
    expected={f"{name}-{seed}-ordinary" for name in FIELD for seed in (211,347,569)}
    cohort={k for k,v in plan["rows"].items() if v[arm] in plan["field_keys"]}
    if cohort!=expected or not source.is_absolute() or not out.is_absolute() or out.is_relative_to(source):
        raise ValueError("expected the full predeclared field cohort and a separate output")
    for k in expected:
        if plan["rows"][k]["arm"]!="ordinary" or k.removesuffix("-ordinary")!=plan["rows"][k]["group"]:
            raise ValueError("different group or action")
    # Verify every source first. A partial run cannot silently omit a case.
    parents={k:receipt(source,plan["rows"][k][arm],k.split("-")[0],plan) for k in sorted(expected)}
    out.mkdir(parents=True)
    for f in ("cad.py","checker/cold8.py","checker/verify.py"):
        (out/f).parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source/f,out/f)
    for name in sorted(FIELD):
        dest=out/"data"/name
        shutil.copytree(source/"data"/name,dest)
        ref=original/"checks"/name/"human"
        target=out/"checks"/name/"human"
        shutil.copytree(ref,target)
        grade=read(target/"stats.json")
        check_stats(grade,name,dest/"human.kicad_pcb",target)
        if (grade["status"]!="done" or grade.get("error") or sha(target/"audit.json")!=grade["audit_sha256"]
                or grade["clean"] and not observed(grade,read(target/"audit.json"))):
            raise ValueError("incomplete human control for "+name)
    starts={}
    for k,(board,stats,route) in parents.items():
        item=plan["rows"][k]
        key=item["group"]
        name=stats["board"]
        data=out/"data"/name
        human=read(out/"checks"/name/"human/stats.json")
        for f in (out/"cad.py",out/"checker/cold8.py",out/"checker/verify.py",
                  data/"roles.json",data/"checks.json",data/"loads.json",data/"fixed.json",data/"human.kicad_pcb"):
            if stats["sources"][f.name]!=sha(f) or human["sources"][f.name]!=sha(f):
                raise ValueError("changed control or reference file "+f.name)
        if stats["sources"]!=human["sources"]:
            raise ValueError("incompatible verifier")
        rec=starts[key]=dict(board=name,group="external",split=item["split"],route=route,arm=arm,
                             board_sha256=sha(board),seed=int(route["seed"]))
        if not stats["clean"]:
            continue
        target=out/"starts"/key/BOARD
        copy_files(board,target)
        rec.update({k:v for k,v in files(target).items() if k!=".kicad_pcb"})
        rec["source"]=route["pool"]
        roles,checks=read(data/"roles.json"),read(data/"checks.json")
        checks.update(compact_nets=roles["compact"],preserve_nets=roles["preserve_nets"])
        mounting_faces(Snapshot(target),checks)
        path=out/"installed"/key/"checks.json"
        path.parent.mkdir(parents=True)
        save(path,checks)
        rec["checks_sha256"]=sha(path)
    save(out/"starts.json",starts)
    save(out/"selection.json",dict(source=sha(source/"plan.json"),starts=sha(out/"starts.json"),arm=arm))
    print(arm,len(starts),sum("source" in r for r in starts.values()),sha(out/"starts.json"))


if __name__=="__main__":
    args=argparse.ArgumentParser(description=__doc__)
    for k in ("source","original","out"):
        args.add_argument(k,type=Path)
    args.add_argument("--arm",choices=["stock","joint","raw","auto","refined","local"],default="joint")
    freeze(**vars(args.parse_args()))
