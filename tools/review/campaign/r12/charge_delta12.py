# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two offline releases using the same complete charge diagnostic."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
import json

from checkcharge12 import axes,load_pairs


def costs(timing):
    stats=list(timing["records"].values())
    return dict(jobs=len(stats),exits=Counter(v["exit"] for v in stats),
                median_s=median(v["seconds"] for v in stats),peak_KiB=max(v["peak_KiB"] for v in stats),
                total_cpu_s=sum(v["cpu_s"] for v in stats),wall_s=timing["seconds"])


def delta(left,right):
    a,u,x=load_pairs(left)
    b,v,y=load_pairs(right)
    if any(a[k]!=b[k] for k in ("pairs","inputs","script")) or set(x)!=set(y):
        raise ValueError("release replay changed inputs")
    pairs={r["after"]+"-"+r["before"]:r for r in a["pairs"] if r["status"]=="test"}
    if pairs.keys()!=x.keys():
        raise ValueError("release replay omitted or added comparisons")
    changed=[]
    transitions=defaultdict(Counter)
    statuses=Counter()
    for job,r in pairs.items():
        old,new=x[job],y[job]
        for k in ("request_sha256","board_sha256","before_sha256","design_sha256"):
            if old and new and old[k]!=new[k]:
                raise ValueError("different charge test")
        kind="pencil_sources" if r["group"]=="drawings" else "sources"
        same=True
        for net,key,measure in axes(a["inputs"][kind][r["board"]]):
            values=[z.get("tests",{}).get(net,{}).get("axes",{}).get(key) for z in (old,new)]
            same&=values[0]==values[1]
            i,j=[z["direction"] if z else "held" for z in values]
            transitions[measure.split("/")[0]][i+" to "+j]+=1
            if i!=j:
                changed.append(dict(board=r["board"],seed=r["seed"],group=r["group"],
                         pilot=r["pilot"],probe=measure,old=i,new=j,job=job))
        statuses["unchanged ranges" if same else "changed ranges"]+=1
    return dict(versions=[a["wheel"],b["wheel"]],costs=[costs(u),costs(v)],
                status=statuses,transitions=transitions,changes=changed)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("before","after","out"):
        p.add_argument(name,type=Path)
    args=p.parse_args()
    data=delta(args.before,args.after)
    with args.out.open("x",encoding="utf8") as f:
        json.dump(data,f,sort_keys=True,indent=1,allow_nan=False)
        f.write("\n")
