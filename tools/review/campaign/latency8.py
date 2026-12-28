# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired native trial timing after freezing the request. No model or routing.

Run on Linux from the campaign directory, then check the native results with
the KiCad Python environment. Use an even schedule ordered before timing.
Process-tree RSS sums shared pages more than once. It is a sampled upper
estimate of concurrent resident storage at each tick, not a hard maximum.
"""
import argparse
from collections import Counter
import os
from pathlib import Path
from statistics import median
import subprocess
from time import perf_counter

from decision8 import comparison
from driver8 import BOARD,compare_geometry,geometry,inputs,plans
from fixtures8 import read,save,sha


def rss(pid):
    """No command lines, names or unrelated processes enter the timing data."""
    seen=set()
    todo=[pid]
    pages=0
    while todo:
        pid=todo.pop()
        if pid in seen:
            continue
        seen.add(pid)
        root=Path("/proc")/str(pid)
        try:
            pages+=int((root/"statm").read_text().split()[1])
            for path in (root/"task").glob("*/children"):
                try:
                    todo.extend(map(int,path.read_text().split()))
                except (FileNotFoundError,ProcessLookupError):
                    continue
        except (FileNotFoundError,ProcessLookupError,IndexError):
            continue
    return pages*(os.sysconf("SC_PAGE_SIZE")//1024)


def time_one(exe,script,cli,jobs,request,args,folder):
    folder.mkdir(parents=True)
    cmd=[exe,"-I",script,*args,"--report",request,"--out",folder/"trials",
         "--kicad-cli",cli,"--next","--jobs",str(jobs)]
    before=os.times()
    rss_sum=0
    with (folder/"stdout.json").open("xb") as out,(folder/"host.log").open("xb") as log:
        start=perf_counter()
        with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=out,stderr=log) as child:
            while True:
                rss_sum=max(rss_sum,rss(child.pid))
                try:
                    code=child.wait(timeout=.09)
                except subprocess.TimeoutExpired:
                    continue
                break
        wall=perf_counter()-start
    after=os.times()
    if code not in (0,1):
        raise ValueError("host failed in "+str(folder))
    info=read(folder/"trials"/"result.json")
    record=dict(jobs=jobs,wall_s=wall,cpu_s=after.children_user+after.children_system
                -before.children_user-before.children_system,tree_KiB=rss_sum,exit=code,
                report=sha(request),result=sha(folder/"trials"/"result.json"),
                comparison=sha(folder/"trials"/"comparison.json") if "compare_s" in info else None,
                compare_s=info.get("compare_s"),picked=info["selected"],
                stage_s=[r.get("stage_s") for r in info["rows"].values()],
                native_s=[r.get("native_s") for r in info["rows"].values()])
    save(folder/"time.json",record)
    return record


def run(root,out,keys,exe,script,cli):
    if not all(p.is_absolute() and p.is_file() for p in (exe,script,cli)):
        raise ValueError("use absolute local paths")
    jobs=plans()
    out.mkdir(parents=True)
    if len(set(keys))!=len(keys) or not set(keys)<=jobs.keys():
        raise ValueError("duplicate or unknown case")
    host=out/"review_trials.py"
    host.write_bytes(script.read_bytes())
    plan=dict(prior=sha(root/"plan.json"),host=sha(host),order={})
    for i,key in enumerate(keys):
        plan["order"][key]=[1,2] if i%2==0 else [2,1]
    save(out/"plan.json",plan)
    for key in keys:
        args,pins=inputs(key,jobs[key])
        folder=root/key
        old=read(folder/"receipt.json")
        request=folder/"request.json"
        if (any(old[k]!=v for k,v in pins.items()) or old["files"]["request.json"]!=sha(request)
                or not (folder/"trials"/"result.json").exists()):
            raise ValueError("changed or unavailable archived run "+key)
        for n in plan["order"][key]:
            if sha(host)!=plan["host"]:
                raise ValueError("driver changed")
            t=time_one(exe,host.resolve(),cli,n,request,args,out/key/str(n))
            print(key,n,t["picked"],round(t["wall_s"],1),round(t["cpu_s"],1),t["tree_KiB"],flush=True)


def signature(folder):
    data=read(folder/"result.json")
    rows={k:{a:b for a,b in v.items() if a not in ("stage_s","native_s")} for k,v in data["rows"].items()}
    geoms={}
    for key,source in data["rows"].items():
        if "native" in source:
            rows[key]["native"]=dict(source["native"])
            path=folder/key/BOARD
            if rows[key]["native"].pop("board_sha256")!=sha(path):
                raise ValueError("changed native board")
            geoms[key]=geometry(path)
    directions={}
    choice=None
    if (folder/"comparison.json").is_file():
        result=read(folder/"comparison.json")
        choice={k:result[k] for k in ("recommended","frontier","unresolved","missing","prefer")}
        records=result["records"]
        for key,item in records.items():
            if sha(folder/key/BOARD)!=item["board_sha256"]:
                raise ValueError("different board in portfolio")
            directions[key]=comparison(records[result["baseline"]]["samples"],item["samples"])
    return (data["selected"],rows,choice,directions),geoms


def report(root,out):
    p=read(out/"plan.json")
    if sha(root/"plan.json")!=p["prior"] or sha(out/"review_trials.py")!=p["host"]:
        raise ValueError("changed host")
    rows={}
    for key in p["order"]:
        prior,geoms=signature(root/key/"trials")
        timing={}
        for n in (1,2):
            folder=out/key/str(n)
            t=timing[n]=read(folder/"time.json")
            if t["report"]!=sha(root/key/"request.json") or t["result"]!=sha(folder/"trials"/"result.json"):
                raise ValueError("changed source")
            if t["comparison"] and t["comparison"]!=sha(folder/"trials"/"comparison.json"):
                raise ValueError("changed comparison")
            sig,g=signature(folder/"trials")
            if sig!=prior or geoms.keys()!=g.keys():
                raise ValueError("changed native status, decision or direction on "+key)
            for name in g:
                if any(r["differences"] for r in compare_geometry(geoms[name],g[name]).values()):
                    raise ValueError("changed trial copper on "+key)
        if timing[1]["exit"]!=timing[2]["exit"]:
            raise ValueError("exit status changed")
        rows[key]=dict(serial=timing[1],parallel=timing[2],speedup=timing[1]["wall_s"]/timing[2]["wall_s"])
    med={kind:{k:median(x[kind][k] for x in rows.values()) for k in ("wall_s","cpu_s","tree_KiB")}
         for kind in ("serial","parallel")}
    summary=dict(cases=len(rows),median=med,median_speedup=median(r["speedup"] for r in rows.values()),
                 faster=sum(r["speedup"]>1 for r in rows.values()),
                 selected=dict(Counter(r["parallel"]["picked"] or "pending" for r in rows.values())))
    save(out/"summary.json",dict(summary=summary,rows=rows))
    print(summary)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    s=p.add_subparsers(dest="command",required=True)
    q=s.add_parser("run")
    for name in ("exe","script","cli"):
        q.add_argument(name,type=Path)
    q.add_argument("keys",nargs="+")
    s.add_parser("report")
    a=vars(p.parse_args())
    (run if a.pop("command")=="run" else report)(**a)
