# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconcile all supplemental layouts to the native gates and disclose interruptions."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path
from statistics import mean

from compare14 import SMALL,LARGE,SEEDS
from edits14 import write


# These are file-recovery facts from the interruption log, not a selection rule.
RESTARTED={("clip-58309","alternate"),("scan-58309","both"),
           ("gain-58309","instruct"),("sockets-58309","instruct")}
PAIRED={"raw":("raw",),"fit":("fit",),"capacity":("capacity",),
        "instruct":("instruct",),"both":("both",),"autonomous":("autonomous",),
        "capacity2":("capacity2",),"alternate":("alternate",),
        "revise":("capacity","capacity2"),"next":("capacity","alternate")}
LABELS=set.union(*(set(pair) for pair in PAIRED.values()))
SOURCE={"raw","fit","capacity","capacity2"}


def index(path):
    result={}
    with path.open(newline="") as f:
        for row in csv.DictReader(f):
            case=row.get("case") or f'{row["board"]}-{row["seed"]}'
            key=case,row["arm"]
            if key in result:
                raise ValueError("duplicate submission")
            result[key]=row
    return result


def collapse(sequence):
    if not sequence:
        raise ValueError("no opportunity")
    actual=any(p["valid"] for p in sequence)
    conservative=any(p["valid"] and not p["recovered"] for p in sequence)
    optimistic=actual or any(p["timeout"] for p in sequence)
    return actual,conservative,optimistic


def bind(primary,ablation,cost):
    expected={(f"{b}-{s}",a) for b in SMALL|LARGE for s in SEEDS for a in LABELS}
    if set(ablation)!=expected or expected-set(cost):
        raise ValueError("wrong enrollment")
    joined={}
    for key in sorted(expected):
        case,arm=key
        r=ablation[key]
        if arm in SOURCE and any(primary[key][k]!=v for k,v in r.items() if k not in ("group","submission")):
            raise ValueError("different primary control")
        m=cost[key]
        if (bool(r["sha256"])!=(m["submitted"]=="True") or
                (r["strict"]=="True" and (not r["sha256"] or r["mechanical"]!="True" or
                  r["changed_fill"]!="False" or r["issues"] or
                  any(int(r[k]) for k in ("original_errors","original_opens","refill_errors","refill_opens"))))):
            raise ValueError("gate or charge mismatch")
        joined[key]=dict(case=case,arm=arm,scale=m["scale"],valid=r["strict"]=="True",
                         recovered=key in RESTARTED,timeout=m["failure"]=="TimeoutExpired",
                         status=m["status"],failure=m["failed_stage"],hash=r["sha256"],
                         calls=int(bool(m["session_sha"])),tokens=int(m["tokens"]),
                         charged_s=float(m["model_s"])+float(m["paid_s"]),
                         stage_peak_KiB=int(m["peak_KiB"]),cpu_missing=m["cpu_gap"]=="True")
    return joined


def output(joined):
    for scope,boards in (("all",SMALL|LARGE),("simple",SMALL),("complex",LARGE)):
        for method,keys in PAIRED.items():
            trials=[[joined[f"{b}-{s}",a] for a in keys] for b in sorted(boards) for s in SEEDS]
            results=[collapse(t) for t in trials]
            paid=[p for t in trials for p in t]
            yield dict(scope=scope,method=method,attempts=len(keys),starts=len(trials),
                       valid=sum(x[0] for x in results),without_restart=sum(x[1] for x in results),
                       upper_timeout=sum(x[2] for x in results),
                       recovered=sum(x["recovered"] for x in paid),timeout=sum(x["timeout"] for x in paid),
                       calls=sum(x["calls"] for x in paid),tokens=sum(x["tokens"] for x in paid),
                       cost_per_start_s=mean(sum(x["charged_s"] for x in t) for t in trials),
                       stage_peak_KiB=max(x["stage_peak_KiB"] for x in paid),
                       cpu_missing=sum(x["cpu_missing"] for x in paid))


def main(primary,ablation,cost,out):
    controls=bind(index(primary),index(ablation),index(cost))
    rows=list(output(controls))
    out.mkdir(exist_ok=False)
    write(out/"ablation.csv",rows)
    write(out/"slots.csv",list(controls.values()))
    for row in rows:
        if row["scope"]=="all":
            print(row["method"],row["valid"],row["without_restart"],row["upper_timeout"],
                  row["tokens"],round(row["cost_per_start_s"],1))


if __name__=="__main__":
    p=ArgumentParser()
    for key in ("primary","ablation","cost","out"):
        p.add_argument(key,type=Path)
    main(**vars(p.parse_args()))
