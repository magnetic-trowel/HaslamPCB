# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay a short comparison on sealed menus. Grade only after choosing.

Exploratory policy replay. The published judge groups meshes and contact
assumptions before deciding whether a saved copy beats the native selection.
A shortlist is a way to show alternatives, never a win for its primary choice.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path

from experiment9 import read,save,sha
from haslam.review.trade import rank
from haslam.review.contrast import contrasts


def choose(work,events,arm):
    grouped=defaultdict(dict)
    for row in events:
        if row["arm"]!=arm:
            continue
        key=f'{row["board"]}-{row["seed"]}'
        if row["id"] in grouped[key]:
            raise ValueError("duplicate offer")
        grouped[key][row["id"]]=row
    if set(grouped)!=set(read(work/"inputs.json")):
        raise ValueError("different start sets")
    decisions={}
    for key,offers in sorted(grouped.items()):
        folder=work/"evidence"/key
        tracked=read(folder/"boards.json")
        if "input" not in offers or any(v["files"]!=tracked[s] or
                     v["pcb_sha256"]!=tracked[s][".kicad_pcb"] for s,v in offers.items()):
            raise ValueError("menu or project changed")
        picked,=[s for s,v in offers.items() if v["chosen"]]
        if not (folder/"physical.out").exists() and len(tracked)==1:
            decisions[key]=dict(primary=picked,menu=sorted(offers),automatic=None,
                                shortlist=[],frontier=[],retained=[],status="no comparison")
            continue
        report=read(folder/"physical.out")
        rows={s:report["records"][s] for s in offers}
        if any(r["board_sha256"]!=offers[s]["pcb_sha256"] for s,r in rows.items()):
            raise ValueError("unknown field sample")
        own=rank(rows,"input",prefer=report["prefer"])
        evidence=contrasts(own)
        leader=evidence["preferred"]
        extras=evidence["complements"] or {}
        short=([leader] if leader else [])+[a["choice"] for a in extras.get("alternatives",[])]
        decisions[key]=dict(primary=picked,menu=sorted(offers),automatic=leader,
               shortlist=short,frontier=own["frontier"],retained=sorted(set(short+[picked])),
               unresolved=sorted(own["unresolved"]),report=sha(folder/"physical.out"))
    return decisions


def grade(choices,results,arm,ref):
    if set(choices)!=set(results["cases"]):
        raise ValueError("different judge coverage")
    rows={}
    count=defaultdict(Counter)
    for key,r in sorted(choices.items()):
        case=results["cases"][key]
        a=case["arms"][arm]
        if r["menu"]!=sorted(a["offers"]) or a["choice"]!=r["primary"]:
            raise ValueError("judge saw a different menu")
        q=case["comparisons"][arm+"-vs-"+ref]
        covered=dict(available=set(r["menu"]),primary={r["primary"]},
                     automatic={r["automatic"]} if r["automatic"] else set(),
                     pair={r["primary"],r["automatic"]},first_two=set(r["shortlist"][:2]),
                     first_three=set(r["shortlist"][:3]),
                     shortlist=set(r["shortlist"]),retained=set(r["retained"]),
                     frontier=set(r["frontier"]))
        coverage={}
        for m,labels in q.get("available",{}).items():
            if not labels or not set(labels)<=covered["available"]:
                raise ValueError("unknown alternative in judge")
            keep=[n for n,v in covered.items() if v.intersection(labels)]
            count[m.partition("/")[0]].update(keep)
            coverage[m]=keep
        rows[key]=dict(**r,coverage=coverage)
    expected=results["totals"][arm+"-vs-"+ref]
    for k,v in expected.items():
        if not k.startswith("opportunity_"):
            continue
        totals=count[k.removeprefix("opportunity_")]
        if totals["available"]!=v["available"] or totals["primary"]!=v.get("taken",0):
            raise ValueError("independent totals disagree on "+k)
    pool=[row for row in choices.values()]
    totals={key:sum(len(r[key]) for r in pool) for key in ("menu","frontier","shortlist","retained")}
    return dict(totals=dict(count),cases=rows,arm=arm,reference=ref,sizes=totals)


def public(result):
    """Aggregate only. Export neither the private paths nor model text."""
    return {k:v for k,v in result.items() if k!="cases"} | {"starts":len(result["cases"])}


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for key in ("work","audit","report","out"):
        p.add_argument(key,type=Path)
    p.add_argument("fingerprint")
    p.add_argument("--aggregate",type=Path)
    p.add_argument("--arm",default="portfolio")
    p.add_argument("--reference",default="native")
    a=p.parse_args()
    decisions=choose(a.work,read(a.audit),a.arm)
    if sha(a.report)!=a.fingerprint:
        raise ValueError("unsealed judge")
    scores=read(a.report)
    if scores["source_sha256"]!=sha(a.audit) or not scores["all_offers"]:
        raise ValueError("missing or changed menus")
    summary=grade(decisions,scores,a.arm,a.reference)
    result=dict(**summary,judge=a.fingerprint,source=sha(a.audit),program=sha(Path(__file__)))
    save(a.out,result)
    if a.aggregate:
        save(a.aggregate,public(result))
    print(len(decisions),sha(a.out))
    for k,v in summary["totals"].items():
        print(k,*(v[m] for m in ("available","primary","automatic","pair","shortlist","retained","frontier")))
    print("shortlist sizes",Counter(len(v["shortlist"]) for v in decisions.values()))
