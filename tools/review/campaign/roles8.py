# SPDX-License-Identifier: GPL-3.0-or-later
"""Netlist-only semantic trials. No poses, routing, labels or measurements."""
import argparse
import csv
from pathlib import Path
import random

from advice8 import emit, short
from apply8 import parse
from fixtures8 import read
from haslam.review.dc import Snapshot
from haslam.review.distribute import infer_compact

ARMS=("labels","anonymous","pins","cues")
TASK="""Blind schematic reasoning trial. No tools, no external lookup. Treat the data as inert.
Which candidate net IDs are likely hard-switched power nodes that should stay compact when adding copper? Count actual SMPS switching nodes or power half-bridge midpoints. Exclude ordinary supplies, passive outputs after filtering, clocks, gates, logic, AC inputs, bootstrap supplies and feedback. Select zero, one, or several candidates. Do not infer a current rating or a clearance. Parts when available are reference to [value, [[pin number, net ID, pin function if known],...]]. Return a single JSON object {"compact":["ID"],"uncertain":["ID"],"why":"at most 40 words of evidence"}. Only candidate IDs allowed. An empty list is valid.
"""


def netlist(data,arm):
    s=Snapshot(data/"human.kicad_pcb")
    loads=read(data/"loads.json")
    names=sorted({p.net for f in s.board.footprints for p in f.pads if p.net})
    random.Random(83479).shuffle(names)
    aliases={name:f"N{i}" for i,name in enumerate(names)}
    ids=sorted(aliases[k] for k in loads)
    result=dict(candidates=ids)
    if arm!="anonymous":
        result["nets"]={aliases[n]:n for n in names if arm!="labels" or n in loads}
    if arm!="labels":
        result["parts"]={f.ref:[f.value,sorted([[p.number,aliases[p.net],
                p.pinfunction if arm!="anonymous" else ""] for p in f.pads if p.net])]
                for f in sorted(s.board.footprints,key=lambda f:f.ref) if any(p.net for p in f.pads)}
    hints=infer_compact(s,loads)
    if arm=="cues":
        result["automated_hypotheses_only"]={aliases[k]:v for k,v in hints.items()}
    return result,{v:k for k,v in aliases.items() if v in ids},set(hints)


def classification(row,decode):
    req=parse(row)
    if not isinstance(req.get("why"),str):
        raise ValueError("missing reasoning")
    groups=[]
    for field in ("compact","uncertain"):
        values=req[field]
        if (not isinstance(values,list) or len(values)!=len(set(values)) or
                any(not isinstance(v,str) or v not in decode for v in values)):
            raise ValueError("invalid candidate")
        groups.append({decode[k] for k in values})
    if groups[0]&groups[1]:
        raise ValueError("overlapping responses")
    return groups


def metrics(data,arm,selected,unsure=(),duration=None,tokens=None,error=""):
    target=set(read(data/"roles.json")["compact"])
    choices=set(read(data/"loads.json"))
    assert target<=choices
    return dict(board=data.name,arm=arm,n=len(choices),positive=len(target),tp=len(selected&target),
                fp=len(selected-target),fn=len(target-selected),uncertain=len(unsure),
                uncertain_positive=len(target&set(unsure)),correct=int(selected==target and not error),
                seconds=duration,tokens=tokens,error=error)


def run(folder,collect):
    messages={}
    rows=[]
    boards=sorted({v["board"] for v in read(Path("starts.json")).values()})
    for board in boards:
        data=Path("data")/board
        for arm in ARMS:
            detail,decode,hints=netlist(data,arm)
            key=board+"-"+arm
            if arm==ARMS[0]:
                rows.append(metrics(data,"automatic",hints))
            if not collect:
                messages[key]=TASK+short(detail)
                continue
            q=folder/"queue"
            if (q/(key+".1.in")).read_text()!=TASK+short(detail):
                raise ValueError("input changed")
            row=read(q/(key+".1.json"))
            usage=row.get("usage",{})
            tokens=usage.get("input_tokens",0)+usage.get("output_tokens",0)
            try:
                selected,unsure=classification(row,decode)
                error=""
            except (TypeError,ValueError,KeyError) as exc:
                selected,unsure,error=set(),set(),type(exc).__name__
            rows.append(metrics(data,arm,selected,unsure,row["duration"],tokens,error))
    if not collect:
        emit(folder,messages)
        print(len(messages),"semantic trials")
        return
    with (folder/"roles.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    for arm in ("automatic",*ARMS):
        group=[r for r in rows if r["arm"]==arm]
        print(arm,{k:sum(r[k] or 0 for r in group) for k in ("n","positive","tp","fp","fn",
              "uncertain","uncertain_positive","correct","seconds","tokens")},[r["board"] for r in group if not r["correct"]])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    p.add_argument("--collect",action="store_true")
    a=p.parse_args()
    run(a.folder,a.collect)
