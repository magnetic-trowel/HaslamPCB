# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched local operator trials from immutable routed parents on Linux.

Each isolated worker charges its interpreter, generation, KiCad children,
replay and coarse field score. Compare completed trials at a common CPU
cutoff. Do not assign electrical merit to an unfinished or failed edit.
"""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time


def child(root,tag,operator,seed):
    from haslam.stage import population,shared,local_search,dispatch
    from haslam.route import drc
    if operator=="incumbent":
        row=population.evaluate_member(root,tag)
    else:
        source=json.loads((root/tag/"fitness.json").read_text())
        if not shared.clean(source):
            raise ValueError("ineligible parent")
        params=root,operator,source,seed,0
        exclude={source["output"]}
        if operator=="copper":
            result=shared.local(*params,growth=True,exclude=exclude)
        elif operator=="return_access":
            result=shared.local(*params,return_first=True,parallel=True,exclude=exclude)
        elif operator in ("vias","placement"):
            result=local_search.local(*params,translate_group=operator=="placement",exclude=exclude)
        else:
            raise ValueError(operator)
        if not result:
            return dict(status="no edit")
        row=population.evaluate_member(root,operator)
    folder=root/row["tag"]
    pcb=folder/"out.kicad_pcb"
    if row["output"]!=dispatch.digest(pcb):
        raise ValueError("changed board")
    # Deliberately do not trust the signed preflight shortcut.
    probe=folder/"independent"
    probe.mkdir()
    for suffix in shared.signature(pcb):
        shutil.copyfile(pcb.with_suffix(suffix),probe/pcb.with_suffix(suffix).name)
    copy=probe/pcb.name
    report=drc.run(str(copy),str(probe/"drc.json"),cache=False)
    board=dispatch.load(copy)
    retained=all(dispatch.measure(board,json.loads((folder/"offers"/file).read_text()))["retained"]
                 for file in row["selected"].values())
    errors=sum(v["severity"]=="error" for v in report["violations"])
    opens=len(report["unconnected_items"])
    ok=shared.clean(row) and not (errors or opens) and retained
    return dict(status="verified" if ok else "failed",errors=errors,opens=opens,retained=retained,
                operator=population.local_operator(row) if operator!="incumbent" else operator,
                output=row["output"],axes=row.get("axes",{}))


def paired(results,cutoff):
    base=results["incumbent"]
    if base["status"]!="verified":
        raise ValueError("unverified baseline")
    out={}
    for name,r in results.items():
        if name=="incumbent":
            continue
        if r["cpu_s"]>cutoff:
            out[name]=dict(status="over budget")
        elif r["status"]!="verified":
            out[name]=dict(status=r["status"])
        elif base["axes"].keys()!=r["axes"].keys():
            out[name]=dict(status="coverage changed")
        else:
            out[name]=dict(status="verified",operator=r["operator"],
                           delta={k:v-base["axes"][k] for k,v in r["axes"].items()})
    return out


def execute(root,tag,op,seed):
    import resource
    def cpu():
        stat=resource.getrusage(resource.RUSAGE_CHILDREN)
        return stat.ru_utime+stat.ru_stime
    start=time.monotonic()
    before=cpu()
    with (root/(op+".log")).open("w") as stream:
        subprocess.run([sys.executable,__file__,str(root),"--worker",tag,op,"--seed",str(seed)],
                       stdout=stream,stderr=subprocess.STDOUT,check=True)
    cost=cpu()-before
    return dict(json.loads((root/(op+".json")).read_text()),cpu_s=cost,wall_s=time.monotonic()-start)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("parents",type=Path,nargs="*")
    p.add_argument("--worker",nargs=2)
    p.add_argument("--seed",type=int,default=2309)
    p.add_argument("--seconds",type=float,nargs="+",default=[30.,60.,120.])
    a=p.parse_args()
    if a.worker:
        (a.out/(a.worker[1]+".json")).write_text(json.dumps(child(a.out,*a.worker,a.seed),allow_nan=False))
        return
    if not a.parents or min(a.seconds)<=0:
        p.error("provide parent directories and positive CPU cutoffs")
    a.out.mkdir(parents=True)
    operators=["placement","vias","copper","return_access"]
    for i,parent in enumerate(a.parents):
        root=a.out/parent.parent.name
        root.mkdir()
        for f in parent.parent.iterdir():
            if f.is_file() and f.name not in {"progress.json","population.json"}:
                shutil.copyfile(f,root/f.name)
        shutil.copytree(parent,root/parent.name)
        results={}
        for op in ["incumbent",*operators]:
            record=execute(root,parent.name,op,a.seed)
            results[op]=record
            print(root.name,op,record["status"],round(record["cpu_s"],2),flush=True)
            (root/"costs.json").write_text(json.dumps(results,indent=2))
            if op=="incumbent" and record["status"]!="verified":
                break
        if len(results)>1:
            data={t:paired(results,t) for t in a.seconds}
            (root/"paired.json").write_text(json.dumps(data,indent=2))
        operators=operators[1:]+operators[:1]


if __name__=="__main__":
    main()
