# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure post-lock offered and retained sets. A hold is not a nomination."""
from argparse import ArgumentParser
from pathlib import Path
from collections import Counter,defaultdict

from account12 import sha
from effects12 import packet
from front12 import sensitivity,witnesses,points
from mix12 import plan,read,selected,save


def compare(rows,offers,kept,scope):
    eligible,fronts,_=sensitivity(rows,scope)
    best=witnesses(rows,eligible,scope)
    index={}
    for r in rows:
        if r["id"] not in offers:
            continue
        o=offers[r["id"]]
        if (r["job"],r["strict"],r["file_sha"])!=(o["job"],o["strict"],o["sha"]):
            raise ValueError("mismatched native receipt")
        index[r["id"]]=r["artifact_sha"]
    if index.keys()!=offers.keys():
        raise ValueError("missing offer")
    offered=selected(offers)
    if not set(kept)<=offered.keys():
        raise ValueError("unknown surviving layout")
    options={arm:points([r for r in rows if r["arm"]==arm and r["strict"]])
             for arm in ("hybrid","deterministic","guided","control")}
    options.update(parallel={index[k] for k in offered},retained={index[k] for k in kept},
                   first_only={index[k] for k in offered if k!="automatic"},
                   automatic_only={index[k] for k in offered if k!="origin"})
    counts={}
    for arm,offered_set in options.items():
        row=Counter(clean=len(offered_set),verified=len(eligible&offered_set))
        if len(eligible)>=2:
            row.update({level:len(front&offered_set) for level,front in fronts.items()})
            for name,key in best.items():
                axis=name if name.startswith("copper/") else name.split("/")[0]
                row["possible/"+axis]+=1
                row["covered/"+axis]+=int(key in offered_set)
        counts[arm]=row
    return dict(usable=len(eligible),fronts={k:len(v) for k,v in fronts.items()},counts=counts)


def summarize(panel,runs):
    log=read(runs/"plan.json")
    if plan(panel)!=log["items"]:
        raise ValueError("post-screen plan mismatch")
    table=defaultdict(list)
    for c in "abcdef":
        for r in packet(panel/("edit"+c)/"judgments.json")["records"]:
            if r["arm"]!="human":
                table[r["board"],r["seed"]].append(r)
    receipts=read(runs/"results.json")
    result=[]
    for item,stats in zip(log["items"],receipts,strict=True):
        board,seed=item["board"],item["seed"]
        folder=runs/(board+"-"+str(seed))
        if stats!=read(folder/"result.json") or (stats["board"],stats["seed"])!=(board,seed):
            raise ValueError("bad replay record")
        kept=list(selected(item["offers"]))
        if "digest" in stats:
            screen=folder/"screen.json"
            if sha(screen)!=stats["digest"]:
                raise ValueError("screen changed")
            if stats["status"] in {"held","screen_only"}:
                data=read(screen)
                if (data["board_sha256"]!={k:item["offers"][k]["sha"] for k in kept}
                    or data["retained"]!=stats["retained"] or data["status"]!=stats["status"]):
                    raise ValueError("offered drawings changed")
                if stats["status"]=="screen_only":
                    kept=data["retained"]
        result.append(dict(board=board,seed=seed,status=stats["status"],
                 evidence={s:compare(table[board,seed],item["offers"],kept,s) for s in ("nominal","all")}))
    return result


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("panel","runs","output"):
        p.add_argument(key,type=Path)
    a=p.parse_args()
    cases=summarize(a.panel,a.runs)
    save(a.output,dict(cases=cases,register=sha(a.runs/"plan.json"),results=sha(a.runs/"results.json")))
    print(Counter(x["status"] for x in cases))
    print("Support method clean verified primary electric best_loss best_loop best_heat best_receiver")
    for scope in ("nominal","all"):
        totals=defaultdict(Counter)
        for x in cases:
            for arm,row in x["evidence"][scope]["counts"].items():
                totals[arm].update(row)
        for arm,row in totals.items():
            print(scope,arm,*(row[k] for k in ("clean","verified","primary","electric","covered/dc_W",
                          "covered/loop_H","covered/thermal_rise_K","covered/victim_F")))
