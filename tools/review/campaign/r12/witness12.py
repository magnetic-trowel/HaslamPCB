# SPDX-License-Identifier: GPL-3.0-or-later
"""Does a failed route implicate the same terminals across seeds and time budgets?

KiCad's missing-connection witnesses can move when a partial route
changes. A witness is not a diagnosis and never forces an edit.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
import json
import re

from dequeue12 import read,sha

PAD=re.compile(r"^(?:PTH pad|Pad) (.*?) \[(.*)\] of (\S+)(?: on .+)?$")
NET=re.compile(r"\[(.*)\] (?:of |on )")


def inspect(items):
    signals=Counter()
    pads=Counter()
    package=Counter()
    types=Counter()
    for violation in items:
        ends=violation["items"]
        if len(ends)!=2:
            raise ValueError("unexpected number of endpoints")
        group=set()
        for e in ends:
            label=e["description"]
            match=NET.search(label)
            if not match:
                raise ValueError("unrecognized net")
            group.add(match[1])
            pad=PAD.match(label)
            if pad:
                number,net,ref=pad.groups()
                if net!=match[1]:
                    raise ValueError("inconsistent label")
                package[ref]+=1
                pads[ref,number,net]+=1
                types["terminal"]+=1
            elif label.startswith(("Track ","Via ","Zone ")):
                types["other"]+=1
            else:
                raise ValueError("unrecognized electrode")
        if len(group)!=1:
            raise ValueError("different nets")
        signals[next(iter(group))]+=1
    return dict(net=signals,pad=pads,part=package,types=types)


def witness(f,expected):
    content=read(f)["unconnected_items"]
    if len(content)!=expected:
        raise ValueError("stale open count")
    return inspect(content)


def overlap(old,new,universe):
    """Compare distinct labels. Uniform baseline is descriptive, not a p-value."""
    x,y=set(old),set(new)
    all_labels=set(universe)
    return dict(prior=len(x),later=len(y),repeated=len(x&y),
                possible=len(all_labels),unmatched=len((x|y)-all_labels),
                expected=(len(x)*len(y)/len(all_labels) if all_labels and
                          (x|y)<=all_labels else None))


def conditioned(first,later,universe):
    """Hold each net's or each part's open-pad count fixed in both reports.

    Within each stratum assume uniform subsets. Intersections of distinct
    pad names are compared, irrespective of KiCad's witness order.
    """
    result=overlap(first,later,universe)
    if result["expected"] is None:
        return result
    for k,index in (("part_conditioned",0),("net_conditioned",2)):
        a,b,total=[Counter(p[index] for p in set(t)) for t in (first,later,universe)]
        result[k]=sum(a[n]*b[n]/total[n] for n in sorted(total))
    return result


def campaign(work):
    names=Counter()
    kinds=Counter()
    variants={}
    for file in sorted((work/"runs").glob("*/*/drc.json")):
        d=file.parent
        entry=read(d/"result.json")
        if d.parent.name!=entry["name"]+"-"+str(entry["seed"]):
            raise ValueError("crossed record")
        sample=witness(file,entry["opens"])
        kinds.update(sample["types"])
        names.update(slots=1,failed=bool(entry["opens"]),opens=entry["opens"])
        if not entry["opens"]:
            continue
        initial=witness(d/"preflight.json",entry["pre_opens"])
        pose=entry["placed_sha256"]
        if pose!=sha(d/"placed.kicad_pcb"):
            raise ValueError("stale pose")
        old=variants.setdefault((entry["name"],entry["seed"],pose,sha(d/"board.kicad_pcb")),
                                (initial,sample))
        if old!=(initial,sample):
            raise ValueError("different reports for identical layout")
    same=defaultdict(list)
    for (board,seed,pose,_),data in variants.items():
        same[board].append((seed,pose,data))
    within={}
    for board,rows in sorted(same.items()):
        pairs=[]
        for (i,h,(p,x)),(j,k,(q,y)) in combinations(rows,2):
            if i==j or h==k:
                continue
            compare={key:overlap(x[key],y[key],p[key]|q[key]) for key in ("net","part")}
            compare["pad"]=conditioned(x["pad"],y["pad"],p["pad"]|q["pad"])
            pairs.append(compare)
        by={}
        for key in ("net","pad","part"):
            valid=[r[key] for r in pairs if r[key]["expected"] is not None]
            by[key]=dict(pairs=len(pairs),matched=len(valid),
                          repeated=sum(v["repeated"] for v in valid),
                          expected=sum(v["expected"] for v in valid))
            if key=="pad":
                for k in ("part_conditioned","net_conditioned"):
                    by[key][k]=sum(v[k] for v in valid)
        within[board]=dict(distinct_failures=len(rows),cross_seed=by)
    return dict(slots=names,endpoints=kinds,by_board=within)


def replays(work,recovery):
    report=read(recovery/"report.json")
    if report["lock"]!=sha(recovery/"registration.json"):
        raise ValueError("recovery digest")
    regs=read(recovery/"registration.json")["inputs"]
    observations={(r["board"],r["seed"],r["budget_s"]):r for r in report["observations"]}
    if len(observations)!=2*len(regs) or len(report["observations"])!=len(observations):
        raise ValueError("incomplete recovery")
    measured=[]
    for case in regs:
        name,i=case["name"],case["seed"]
        original=work/"runs"/(name+"-"+str(i))/case["arms"][0]
        data=read(original/"result.json")
        if sha(original/"placed.kicad_pcb")!=case["inputs"][".kicad_pcb"]:
            raise ValueError("different pose")
        start=witness(original/"preflight.json",data["pre_opens"])
        runs={}
        count={}
        for limit in (210,840):
            folder=recovery/f"{name}-{i}-{limit}"
            item=observations[name,i,limit]
            if (read(folder/"answer.json")!=item or item["status"]!="measured"
                    or not item["pose_confirmed"] or sha(folder/"drc.json")!=item["drc_sha"]):
                raise ValueError("inadmissible comparison")
            runs[limit]=witness(folder/"drc.json",item["opens"])
            count[str(limit)]=item["opens"]
        changes={k:overlap(runs[210][k],runs[840][k],start[k]) for k in ("net","pad","part")}
        changes["pad"]=conditioned(runs[210]["pad"],runs[840]["pad"],start["pad"])
        measured.append(dict(board=name,seed=i,opens=count,overlap=changes))
    return measured


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("work","recovery","out"):
        p.add_argument(key,type=Path)
    a=p.parse_args()
    result=campaign(a.work)
    result.update(report=sha(a.recovery/"report.json"),replays=replays(a.work,a.recovery))
    with a.out.open("x",encoding="utf-8") as f:
        json.dump(result,f,sort_keys=True,allow_nan=False,indent=2)
        f.write("\n")
