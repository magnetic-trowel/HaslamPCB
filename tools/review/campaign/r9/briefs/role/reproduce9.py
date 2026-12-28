# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check and reproduce all published tallies from paired, de-identified rows.

Private design and service data are deliberately absent. Full receipt and
answer verification must run in the private study directory before publication.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from role_collect9 import summarize,TOKENS,COUNTS
from role_observe9 import FIELDS
from role_score9 import digest
from role_terms9 import TERMS


def load(path):
    return json.loads(path.read_bytes())


def yes(value):
    return {"True":True,"False":False}[value]


def verify(condition,message):
    if not condition:
        raise ValueError(message)


def replay(folder):
    source=folder/"paired.csv"
    model=load(folder/"results.json")
    events=load(folder/"events.json")
    terms=load(folder/"terms.json")
    verify(digest(source.read_bytes())==model["paired_sha256"],"paired data changed")
    with source.open(encoding="utf-8",newline="") as f:
        data=list(csv.DictReader(f))
    decoded=[]
    seen=set()
    system=Counter()
    checks={}
    for row in data:
        name=row["schematic"]
        c=row["cohort"]
        arm=row["arm"]
        key=name,c,arm
        verify(c in ("pilot","matched") and arm in ("unaided","assisted"),"unknown group")
        verify(key not in seen,"duplicate arm")
        seen.add(key)
        metrics={k:yes(row[k]) for k in (*COUNTS,"parallel_case","ambiguity_case")}
        metrics["role_fields"]={k.removeprefix("role_"):yes(v) for k,v in row.items()
                                if k.startswith("role_") and k not in COUNTS}
        costs={k:int(row[k]) if row[k] else None for k in TOKENS}
        costs["elapsed_s"]=float(row["elapsed_s"]) if row["elapsed_s"] else None
        decoded.append(dict(board=name,cohort=c,arm=arm,status=row["status"],metrics=metrics,cost=costs))
        if arm=="assisted":
            for k,v in model["raw_hypotheses"][name].items():
                system[k]+=int(v)
        for k in FIELDS:
            value=row["manual_"+k]
            if value:
                for group in (c,"overall"):
                    counts=checks.setdefault((group,arm,k),Counter())
                    counts["n"]+=1
                    counts["yes"]+=int(yes(value))
    verify(len({key[:2] for key in seen})*2==len(seen),"missing paired arm")
    verify(len(seen)==events["unique_threads"] and events["responses"]==dict(matched=len(seen)),
           "event coverage differs")
    verify(events["events"]=={k:len(seen) for k in ("thread.started","turn.started","agent_message",
                                                      "turn.completed")},"event types differ")
    grouped=summarize(decoded)
    verify(grouped==model["estimates"],"automatic score does not reproduce")
    observed=terms["mentions"]
    verify({(x["schematic"],x["cohort"],x["arm"]) for x in observed}==seen
           and len(observed)==len(seen),"missing term evidence")
    headings=("group","arm","n","ordered","primary","tags_and_path","tokens","median_s",
              "duty","step","swing","timing","frequency","hard_edges")
    print(",".join(headings))
    for c in ("matched","pilot","overall"):
        for arm in ("unaided","assisted"):
            a=grouped[c]["arms"][arm]
            n=a["n"]
            for feature in FIELDS:
                found=checks.get((c,arm,feature),dict(n=0,yes=0))
                verify(found==model["human_readable"][c][arm][feature],"observation differs")
            expressions=[x["terms"] for x in observed if x["arm"]==arm and c in ("overall",x["cohort"])]
            counts={k:sum(x[k] for x in expressions) for k in TERMS}
            verify(dict(n=n,terms=counts)==terms["observations"][c][arm],"term summary differs")
            cost=a["cost"]
            tokens=sum(cost[k]["total"] for k in ("input_tokens","output_tokens"))
            metrics=a["counts"]
            print(c,arm,n,metrics["plausible_ordered"],metrics["exact_primary"],
                  metrics["all_technical_fields"],tokens,round(cost["elapsed_s"]["median"],2),
                  counts["duty"],counts["current_step"],counts["voltage_swing"],counts["edge_timing"],
                  counts["frequency"],counts["hard_edges"],sep=",")
    print("Raw tool totals", dict(system))
    print("Local extraction, process startup included",model["extraction"])
    return grouped


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder",type=Path,nargs="?",default=Path(__file__).parent/"report")
    args=cli.parse_args()
    replay(args.folder)
