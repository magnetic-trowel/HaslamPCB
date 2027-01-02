# SPDX-License-Identifier: GPL-3.0-or-later
"""Seal local family feedback independently of numerical grading."""
from argparse import ArgumentParser
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys


def stamp(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def check(ok):
    if not ok:
        raise ValueError("prospective decision binding changed")


def save(path,obj):
    if not path.exists():
        with path.open("x") as f:
            json.dump(obj,f,allow_nan=False,indent=2)
    check(read(path)==obj)


def run(work,wheel):
    binding=read(work/"binding.json")
    for k in ["proof","aliases","portfolio","charge"]:
        check(binding[k+"_sha256"]==stamp(work/(k+".json")))
    doc=read(work/"portfolio.json")
    hashes={k:stamp(Path(v)) for k,v in doc["boards"].items()}
    aliases=read(work/"aliases.json")
    groups={}
    roles={}
    for p in ("fit","retry","hybrid","capacity2"):
        if p in aliases:
            groups.setdefault(aliases[p],[])
    for p in ("fit","retry","hybrid","capacity2"):
        for r in ("combined","balanced"):
            k=p+r
            if k in aliases and aliases[k]==k and p in aliases and k not in groups:
                parent=aliases[p]
                if not any(roles[c]==r for c in groups[parent]):
                    groups[parent].append(k)
                    roles[k]=r
    result=dict(binding=stamp(work/"binding.json"),wheel=stamp(wheel),hashes=hashes,
                state="insufficient distinct eligible layouts")
    save(work/"selector-input.json",result)
    if len(hashes)>1 and "fit" in groups:
        save(work/"groups.json",dict(draft="fit",groups=groups,roles=roles))
        def launch(name,args):
            target=work/(name+".json")
            ticket=work/(name+".time.json")
            if not ticket.exists():
                cmd=["/usr/bin/time","-o",name+".time","-f","%e %U %S %M",
                     sys.executable,"-B","-m","haslam_review.review",*args]
                with target.open("xb") as out,(work/(name+".err")).open("xb") as err:
                    code=subprocess.run(cmd,stdout=out,stderr=err,cwd=work,env=dict(os.environ,
                         PATH="/nonexistent",PYTHONPATH=str(wheel),PYTHONHASHSEED="7")).returncode
                wall,user,system,rss=(work/(name+".time")).read_text().splitlines()[-1].split()
                save(ticket,dict(args=args,code=code,wall_s=float(wall),cpu_s=float(user)+float(system),
                                 peak_kib=int(rss),sha256=stamp(target)))
            t=read(ticket)
            check(t["args"]==args and t["sha256"]==stamp(target))
            if t["code"] in (0,1) and target.stat().st_size:
                return read(target)
        result["state"]="screen failed"
        report=launch("report",["--portfolio","portfolio.json","--tradeoffs","--refine","--charge","charge.json"])
        if report and report.get("board_sha256"):
            check(report["board_sha256"]==hashes)
            result["state"]="handoff failed"
            view=launch("handoff",["--report","report.json","--families","groups.json","--handoff"])
            if view and "routed_feedback" in view:
                check(view["case_sha256"]==report["case_sha256"] and report["status"]==view["status"])
                r=view["routed_feedback"]
                check(set(r["retain"])==set(hashes))
                result.update(state=view["status"],diagnostic=r["diagnostic_only"],
                              first=r.get("check_first"),specialists=r.get("specialists",{}),
                              withheld=r.get("withheld",[]),blocked=r.get("blocked"))
    result["evidence"]={p.name:stamp(p) for p in work.iterdir() if p.name in
                        {"groups.json","report.json","report.time.json","handoff.json","handoff.time.json"}}
    save(work/"seal.json",result)
    print(work.name,result["state"],result.get("first"),stamp(work/"seal.json"),flush=True)


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("wheel",type=Path)
    a=p.parse_args()
    run(a.work.resolve(),a.wheel.resolve())
