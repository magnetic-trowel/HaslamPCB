# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the last handoff from immutable measurements. No model calls.

Check the original handoff cases, frozen decisions, and host/placement
comparisons. Do not reuse a comparison for a different load case.
"""
import argparse
import json
import math
from pathlib import Path
from statistics import median

from fixtures8 import read,save


def size(data):
    return len(json.dumps(data,allow_nan=False).encode())


def close(x,y):
    return math.isclose(x,y,rel_tol=5.01e-6)


def bounds(row,m):
    combine,prefix={"probe_W":(math.fsum,"loss_W/"),"max_drop_V":(max,"drop_V/")}.get(m,(None,None))
    values=[v for k,v in row.items() if prefix and k.startswith(prefix)]
    if not values:
        return [min(row[m]),max(row[m])]
    return [combine(map(op,values)) for op in (min,max)]


def comparison(base,trial):
    def direction(k):
        a,b=bounds(base,k),bounds(trial,k)
        if a[1]<b[0]:
            return "higher"
        if a[0]>b[1]:
            return "lower"
        return "same" if a==b else "overlap"
    return {k:direction(k) for k in base.keys() & trial.keys()}


def check_view(report,view):
    if (view["recommended"]!=report["recommended"] or view["baseline"]!=report["baseline"]
            or view["frontier_count"]!=len(report["frontier"]) or view["prefer"]!=report["prefer"]):
        raise ValueError("view altered selection")
    if set(view.get("unresolved",[]))!=set(report["unresolved"]):
        raise ValueError("dropped blocked layout")
    if view["recommended"] is None:
        if "blocked" not in view or "primary" in view or "alternative" in view:
            raise ValueError("unsupported choice")
        return
    base=report["records"][view["baseline"]]
    before=base["samples"]
    if held:=view.get("withheld"):
        k,m=held["choice"],held["axis"]
        if ("alternative" in view or k in (view["baseline"],view["recommended"])
                or k not in report["frontier"] or m!=report["prefer"]):
            raise ValueError("invalid withheld option")
        samples=report["records"][k]["samples"]
        if (comparison(before,samples)[m]!="overlap" or held["before_range"]!=bounds(before,m)
                or held["after_range"]!=bounds(samples,m)):
            raise ValueError("unsupported uncertainty explanation")
    for label in ("primary","alternative"):
        if label not in view:
            continue
        row=view[label]
        name=row["choice"]
        if name not in report["frontier"] or name in report["unresolved"]:
            raise ValueError("unverified choice")
        trial=report["records"][name]
        after=trial["samples"]
        d=comparison(before,after)
        if (not close(row["saved_uW"],1e6*(before["probe_W"][-1]-after["probe_W"][-1]))
                or not close(row["after_uW"],1e6*after["probe_W"][-1])
                or not close(row["worst_mV"],1e3*after["max_drop_V"][-1])
                or row["loss"]!=d["probe_W"] or row["drop"]!=d["max_drop_V"]):
            raise ValueError("unit or direction mismatch")
        if set(row.get("overlap",[]))!={m for m,v in d.items() if v=="overlap"}:
            raise ValueError("missing numerical uncertainty")
        costs=row.get("higher_delta",{})
        if set(costs)!={m for m,v in d.items() if v=="higher"} or any(
                not close(delta,after[m][-1]-before[m][-1]) for m,delta in costs.items()):
            raise ValueError("cost omitted or changed")
        if "land_warnings" in d:
            if set(row.get("new_land_warnings",[]))!=set(trial["land_warnings"])-set(base["land_warnings"]):
                raise ValueError("missing warning identity")
        elif row.get("land_balance")!="unknown":
            raise ValueError("missing assembly coverage")
        if label=="alternative" and d[report["prefer"]]!="lower":
            raise ValueError("unsupported trade")


def audit(report):
    from haslam.review.trade import compact,decision
    saved=json.dumps(report,allow_nan=False)
    full=decision(report,0)
    check_view(report,full)
    short=decision(report)
    if json.dumps(report,allow_nan=False)!=saved:
        raise ValueError("mutated comparison")
    truncation=0
    for choice in ("primary","alternative"):
        if choice not in full:
            continue
        for key in ("higher_delta","overlap","sign_changes","new_land_warnings",
                    "conditional_nets","check_returns","check_facing","avoids"):
            count=key+"_count" if key!="higher_delta" else "higher_count"
            displayed=short[choice].get(key,[])
            total=len(full[choice].get(key,[]))
            if short[choice].get(count,len(displayed))!=total:
                raise ValueError("lossy truncation")
            if key=="higher_delta" and total>len(displayed):
                truncation+=1
    return dict(cards=int("primary" in short)+int("alternative" in short),truncated_costs=truncation,
                report_B=size(report),actions_B=size(compact(report,3)),all_B=size(full),next_B=size(short),
                changed=short["baseline"]!=short["recommended"] and bool(short["recommended"]))


def summarize(rows):
    if not rows:
        return {}
    return dict(n=len(rows),cards=sum(r["cards"] for r in rows),
                actions=sum(r["changed"] for r in rows),pairs=sum(r["cards"]==2 for r in rows),
                truncated_costs=sum(r["truncated_costs"] for r in rows),
                **{k:median(r[k] for r in rows) for k in ("report_B","actions_B","all_B","next_B")})


def main():
    from haslam.review.trade import rank
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--host",type=Path)
    p.add_argument("--finish",type=Path)
    args=p.parse_args()
    sets={}
    if Path("policies.json").is_file() and Path("assessed").is_dir():
        from choice8 import load,POLICIES
        for key,policy in read(Path("policies.json")).items():
            _,records=load(key,POLICIES["ninehybrid"])
            sets.setdefault("handoff",{})[key]=audit(rank(records,"start"))
            for name in ("driver2","released"):
                plan=policy[name]
                records={}
                for kind in ("start",*plan["attempts"]):
                    evidence=read(Path("evidence")/key/(kind+".json"))
                    if "record" in evidence:
                        records[kind]=evidence["record"]
                result=rank(records,"start")
                if (result["recommended"] or "start")!=plan["branch"] or result["frontier"]!=plan["retained"]:
                    raise ValueError("different public decision")
                sets.setdefault(name,{})[key]=audit(result)
    if args.host:
        for file in args.host.glob("*/trials/comparison.json"):
            sets.setdefault("host",{})[file.parents[1].name]=audit(read(file))
    if args.finish:
        for cohort in ("runs","posthoc"):
            for file in (args.finish/cohort).glob("*/*/decision.json"):
                sets.setdefault(cohort,{})[str(file.parent.relative_to(args.finish/cohort))]=audit(read(file))
    stats={k:summarize(list(v.values())) for k,v in sets.items()}
    for name,row in stats.items():
        print(name,row)
    save(args.output,dict(summary=stats,groups=sets))


if __name__=="__main__":
    main()
