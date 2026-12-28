# SPDX-License-Identifier: GPL-3.0-or-later
"""Confirm the third grid in an installed reviewer against two separate pairs.

Both comparison.json from the host and fine.json from fine8.py predate this
feature. Check every common sample, including the rails which refined when
another net stalled. Do not take an unresolved two-grid run as a winner.
"""
import argparse
from collections import Counter
import math
from pathlib import Path
from statistics import median

from decision8 import audit,comparison
from fixtures8 import read,save,sha
from runtime8 import invoke


def verify(old,fine,new,h):
    for group in (old,fine):
        if (group["baseline"]!=new["baseline"] or group["prefer"]!=new["prefer"]
                or set(group["records"])!=set(new["records"])):
            raise ValueError("different comparison")
    check=audit(new)
    if old["unresolved"] or new["unresolved"]:
        raise ValueError("need two valid initial meshes and a checked confirmation")
    comparisons=Counter()
    limited=set()
    limited_loops=set()
    directions=Counter()
    def equal(x,y):
        if not math.isclose(x,y,rel_tol=2e-10,abs_tol=1e-18):
            raise ValueError("different physical sample")
    for key,r in new["records"].items():
        a,b=old["records"][key],fine["records"][key]
        if not (a["board_sha256"]==r["board_sha256"]==b["board_sha256"]):
            raise ValueError("changed board")
        if r["confirmation"]["requested_mm"]!=[h,h/2,h/4]:
            raise ValueError("different pitches")
        limited.update(r["confirmation"]["repeated"])
        limited_loops.update(r["confirmation"]["limited_loops"])
        x,y,z=a["samples"],b["samples"],r["samples"]
        if x.keys()!=z.keys() or not y.keys()<=z.keys():
            raise ValueError("dropped measurement")
        for m,previous in x.items():
            if len(z[m])<len(previous):
                raise ValueError("lost earlier evidence")
            for i,v in enumerate(previous):
                equal(z[m][i],v)
                comparisons["previous"]+=1
        for m,pair in y.items():
            equal(z[m][-1],pair[-1])
            comparisons["finer"]+=1
        for net in r["confirmation"]["repeated"]:
            for kind in ("loss_W/","drop_V/"):
                m=kind+net
                if m in y or len(z[m])!=2:
                    raise ValueError("a stalled rail counted as a new mesh")
        for m,seq in z.items():
            if not m.startswith(("loss_W/","drop_V/")):
                continue
            if m not in y and m.split("/",1)[1] not in r["confirmation"]["repeated"]:
                raise ValueError("unexplained incomplete rail")
            if m in y and len(seq)!=3:
                raise ValueError("missing independent third mesh")
        for metric,prefix,op in (("probe_W","loss_W/",math.fsum),("max_drop_V","drop_V/",max)):
            equal(z[metric][-1],op(seq[-1] for m,seq in z.items() if m.startswith(prefix)))
        if key!=old["baseline"]:
            left=comparison(old["records"][old["baseline"]]["samples"],x)
            right=comparison(new["records"][new["baseline"]]["samples"],z)
            for metric in left:
                directions[left[metric]+" to "+right[metric]]+=1
                if left[metric]!=right[metric] and right[metric]!="overlap":
                    raise ValueError("widening the range introduced a false win or loss")
    return dict(choices=[old["recommended"],new["recommended"]],layouts=len(new["records"]),
                kept=len(set(old["frontier"]) & set(new["frontier"])),old_front=len(old["frontier"]),
                new_front=len(new["frontier"]),repeated=sorted(limited),limited_loops=sorted(limited_loops),
                check=check,comparisons=dict(comparisons),directions=dict(directions))


def run(python,host,fine,out):
    items=read(fine/"summary.json")
    rows={}
    for key,e in items["rows"].items():
        reference=host/key/"trials"
        if (sha(reference/"portfolio.json")!=e["source"] or sha(reference/"comparison.json")!=e["coarse"]
                or sha(fine/key/"fine.json")!=e["fine"]):
            raise ValueError("changed prior benchmark")
        target=out/key
        target.mkdir(parents=True)
        time,result=invoke(python,target,"confirmed","--portfolio",reference/"portfolio.json","--refine")
        if not result or time["exit"]:
            raise ValueError("unresolved or failed confirmation "+key)
        row=verify(read(reference/"comparison.json"),read(fine/key/"fine.json"),result,e["pitch_mm"]*2)
        rows[key]=dict(row,time=time,sha256=sha(target/"confirmed.json"))
        print(key,row["choices"],row["repeated"],row["limited_loops"],flush=True)
    def totals(name):
        return dict(sum((Counter(r[name]) for r in rows.values()),Counter()))
    summary=dict(n=len(rows),layouts=sum(r["layouts"] for r in rows.values()),directions=totals("directions"),
                 comparisons=totals("comparisons"),changed=[k for k,r in rows.items() if len(set(r["choices"]))>1],
                 capped=sum(bool(r["repeated"]) for r in rows.values()),
                 limited_loops=sum(bool(r["limited_loops"]) for r in rows.values()),
                 median_s=median(r["time"]["wall_s"] for r in rows.values()),
                 median_cpu_s=median(r["time"]["cpu_s"] for r in rows.values()),
                 peak_KiB=max(r["time"]["max_rss_KiB"] for r in rows.values()),
                 **{k:sum(r[k] for r in rows.values()) for k in ("kept","old_front","new_front")})
    print(summary)
    save(out/"summary.json",dict(summary=summary,source=sha(fine/"summary.json"),rows=rows))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for k in ("python","host","fine","out"):
        p.add_argument(k,type=Path)
    run(**vars(p.parse_args()))
