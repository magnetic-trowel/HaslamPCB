# SPDX-License-Identifier: GPL-3.0-or-later
"""Run every prior geometry-budget failure from the extracted portable archive."""
from argparse import ArgumentParser
from pathlib import Path
from time import perf_counter
import subprocess
import os
from account12 import sha
from checkcharge12 import load_pairs
from charge12 import pairs,save
from outcomes12 import read


def expanded(plan,by_digest):
    seen=set()
    for c in plan["pairs"]:
        if c["status"]!="test":
            continue
        key=c["after"]+"-"+c["before"]
        if key in seen:
            continue
        seen.add(key)
        if any("dense panel budget" in reason for issues in by_digest[key]["holds"].values()
               for reason in issues):
            yield c,key


def matched(prev,current):
    old,_,before=load_pairs(prev)
    plan,_,after=load_pairs(current)
    if before.keys()!=after.keys() or plan["pairs"]!=old["pairs"]:
        raise ValueError("comparison set changed")
    return before,after


def replay(old,panel,archive,python,out):
    plan,_,by_digest=load_pairs(old)
    out.mkdir()
    targets=list(expanded(plan,by_digest))
    cases={}
    for folder in sorted({c["group"] for c,_ in targets}):
        for t,j in pairs(panel/folder):
            if j:
                cases[t["after"]+"-"+t["before"]]=j
    save(out/"plan.json",dict(old=sha(old/"plan.json"),zipapp=sha(archive),cases=targets))
    env=dict(os.environ,PATH="/no-tools")
    env.pop("PYTHONPATH",None)
    results={}
    for c,key in targets:
        a,b=cases[key]
        if by_digest[key]["board_sha256"]!=a["sha"] or by_digest[key]["before_sha256"]!=b["sha"]:
            raise ValueError("stale drawings")
        job=out/key
        job.mkdir()
        cmd=["/usr/bin/time","-f","%M %U %S","-o","cost",python,"-I",archive,a["file"],
             "--before",b["file"],"--charge",old/key/"request.json",
             "--refill-record",old/key/"refill.json","--refine"]
        t=perf_counter()
        with (job/"screen.json").open("xb") as stream,(job/"error").open("xb") as err:
            rc=subprocess.run(cmd,env=env,cwd=job,stdout=stream,stderr=err).returncode
        rss,u,s=map(float,(job/"cost").read_text().splitlines()[-1].split())
        stats=dict(exit=rc,elapsed_s=perf_counter()-t,peak_KiB=rss,cpu_s=u+s)
        if rc in (0,1) and (job/"screen.json").stat().st_size:
            d=read(job/"screen.json")
            stats.update(digest=sha(job/"screen.json"),holds=list(d["holds"]),
                         expanded=sum(t.get("expanded_panel_budget",False) for t in d["tests"].values()))
        results[key]=stats
        print(c["board"],c["seed"],stats,flush=True)
    save(out/"timing.json",results)


def compare(old,current,out):
    before,after=matched(old,current)
    replay=read(out/"timing.json")
    if set(replay)!={k for _,k in expanded(read(old/"plan.json"),before)}:
        raise ValueError("expanded test set changed")
    for k,v in before.items():
        if k not in replay:
            a,b=[{name:value for name,value in d.items() if name!="solver_version"}
                 for d in (v,after[k])]
            if a!=b:
                raise ValueError("previously available values changed")
            continue
        result=out/k/"screen.json"
        if replay[k]["digest"]!=sha(result) or read(result)!=after[k]:
            raise ValueError("portable comparison differs from the installed release")
    print(len(replay),"identical archive results and",len(before)-len(replay),"unchanged prior comparisons")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="mode",required=True)
    for mode,keys in [("run","old panel archive python out"),("check","old current out")]:
        c=sub.add_parser(mode)
        for name in keys.split():
            c.add_argument(name,type=Path)
    args=vars(p.parse_args())
    mode=args.pop("mode")
    if mode=="run":
        replay(**args)
    else:
        compare(**args)
