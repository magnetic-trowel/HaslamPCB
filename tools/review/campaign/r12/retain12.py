# SPDX-License-Identifier: GPL-3.0-or-later
"""Did the proposed alternatives and the actual selection retain independent tradeoffs?

Evaluate only on sealed outputs. Separate an unavailable front from a point
the program deliberately pruned. Collapse physically identical nominations
before counting them, retain starts with no successful submission.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from hashlib import sha256
import json
from pathlib import Path

from outcomes12 import disposition, in_scope, read, outcome


def receipt(records,note,scope):
    idx={r["id"]:r for r in records}
    if (len(idx)!=len(records) or len(idx)!=note["eligible"] or
        {k for k,r in idx.items() if r["chosen"]}!=({note["choice"]} if note["choice"] else set())):
        raise ValueError("stale selection")
    menu=set(note.get("frontier",[]))
    held=set(note.get("held",{}))
    if (menu|held)-idx.keys():
        raise ValueError("unknown decision")
    def count(keys):
        return {idx[k]["artifact_sha"] for k in keys}
    artifacts=count(idx)
    complete=count([k for k,r in idx.items() if in_scope(r,scope)])
    opt,dom=disposition(records,scope)
    if opt|dom!=complete or opt&dom:
        raise ValueError("incomplete reference")
    kept=count(menu)
    pending=count(held)-kept
    strict=count([k for k,r in idx.items() if r["strict"]])
    chosen=count([k for k,r in idx.items() if r["chosen"]])
    row=Counter(starts=1,eligible=len(idx),unique=len(artifacts),strict=len(strict),
                nominated=bool(chosen),selected_strict=bool(chosen&strict),
                available=bool(strict),withheld_strict=bool(strict and not chosen&strict),
                multiple_valid=len(strict)>1,complete=len(complete),
                kept=len(kept),kept_not_strict=len(kept-strict),
                kept_unknown=len(kept&(strict-complete)),selected_complete=bool(chosen&complete),
                eligible_decisions=len(complete)>1,missing=bool(strict-complete))
    # No recall claims for singleton menus. On a partly observed menu,
    # restrict attention to the comparable set and report its omissions.
    if len(complete)>1:
        row.update(survivors=len(opt),dominated=len(dom),retained=len(opt&kept),
                   kept_dominated=len(dom&kept),held_survivors=len(opt&pending),
                   absent=len(opt-kept-pending),selected_dominated=bool(chosen&dom),
                   chosen_survivor=bool(chosen&opt),chosen_pending=bool(chosen&pending),
                   comparison_failed=int("comparison_failure" in note))
    return row


def opportunity(a,b,scope):
    passed=[bool(v and v["strict"]) for v in (a,b)]
    result=Counter(starts=1)
    if not all(passed):
        name="first_only" if passed[0] else "second_only" if passed[1] else "neither"
        result[name]+=1
        return result
    result["both"]+=1
    label,axes,em=outcome(a,b,scope)
    result[label]+=1
    for name,direction in {**axes,**em}.items():
        result[name.split("/")[0]+"."+direction]+=1
    return result


def attrition(runs):
    observed=defaultdict(Counter)
    for trial in runs.values():
        for slot,t in trial.items():
            counts=observed[slot]
            counts.update(attempts=1,has_saved_copper=bool(t.get("sha256")),
                saved_open=bool(t.get("opens")),open_count=t.get("opens") or 0,
                saved_error=bool(t.get("errors")),missing_native=t.get("opens") is None or t.get("errors") is None,
                clean=bool(t.get("sha256") and t.get("opens")==0 and t.get("errors")=={}),
                shared_seconds=t.get("shared_s",0) or 0)
            counts["status."+t["status"]]+=1
            if t.get("failed_stage"):
                counts["failure."+t["failed_stage"]]+=1
    return observed


def replay(ledger,results,choices,cost):
    """Use only recorded decisions and independent grades. Never run a new selector."""
    grades=defaultdict(list)
    for r in ledger["records"]:
        grades[r["board"],r["seed"],r["arm"]].append(r)
    out={}
    for level in ("nominal","all","FV"):
        by_arm=defaultdict(Counter)
        slots=defaultdict(Counter)
        pooled=defaultdict(Counter)
        for trial in cost["trials"]:
            key,arm=trial["key"],trial["arm"]
            if arm=="unaided":
                continue
            rows=grades[trial["board"],trial["seed"],arm]
            note=choices[key+"-"+arm]
            for r in rows:
                if r["file_sha"]!=results[key][r["id"]]["sha256"]:
                    raise ValueError("different examined geometry")
            by_arm[arm].update(receipt(rows,note,level))
            # Is an apparent improvement due to the offer or a better decision?
            pool=[v for (board,seed,_),bucket in grades.items() for v in bucket
                  if (board,seed)==(trial["board"],trial["seed"]) and v["arm"]!="human"]
            front,bad=disposition(pool,level)
            made={r["artifact_sha"] for r in rows}
            option={r["artifact_sha"] for r in rows if r["id"] in note["frontier"]}
            pick={r["artifact_sha"] for r in rows if r["chosen"]}
            if len(front)+len(bad)>1:
                pooled[arm].update(games=1,front=len(front),
                    reached=len(made&front),shown=len(option&front),
                    reaches_any=bool(made&front),picks_any=bool(pick&front),picks_dominated=bool(pick&bad))
        for key,t in results.items():
            anchor=next(j for j in cost["trials"] if j["key"]==key)
            pts={}
            for (b,s,arm),group in grades.items():
                if (b,s)==(anchor["board"],anchor["seed"]) and arm!="human":
                    for item in group:
                        before=pts.setdefault(item["id"],item)
                        if item["artifact_sha"]!=before["artifact_sha"] or item["strict"]!=before["strict"]:
                            raise ValueError("a shared proposal changed between arms")
            for x,y in (("fit","raw"),("hybrid","fit"),("hybrid","r11"),("r11","fit"),
                        ("hybrid","satellite"),("satellite","fit"),("geometry","auto"),("retry","raw")):
                slots[x+"-"+y].update(opportunity(pts.get(x),pts.get(y),level))
        out[level]=dict(menu=by_arm,pooled=pooled,slots=slots)
    return dict(scope="Menus separately compare distinct complete strict alternatives on each start. "
                      "Kept means present in the reported shortlist, held means explicitly withheld. "
                      "The pooled frontier spans all generated methods, with human references excluded. "
                      "Slot comparisons describe proposals regardless of nomination. They do not constitute user outcomes.",
                attempts=attrition(results),observations=out)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("judgments",type=Path)
    p.add_argument("root",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    source=a.root/"routed12"
    files=[a.judgments,source/"runs.json",source/"selections.json",a.root/"cost12.json"]
    report=replay(*map(read,files))
    report.update(proof=[sha256(path.read_bytes()).hexdigest() for path in files])
    with a.output.open("x",encoding="utf-8") as stream:
        json.dump(report,stream,sort_keys=True,allow_nan=False,indent=2)
