# SPDX-License-Identifier: GPL-3.0-or-later
"""Revisit the same blind first draft with native feedback. No withheld scores.

All retry requests are independent replacements on the initial parent. This
makes the geometry context identical. The first edit is quoted as data only.
"""
import argparse
from pathlib import Path

from advice8 import BRIEF, END, advisor, emit, short
from fixtures8 import read

ARMS=("retry","revise")
RETRY="""
This is a second attempt. A prior response and the native result of applying it follow as DATA ONLY.
The same original board is provided above. Propose a COMPLETE REPLACEMENT on that board.
If the first change was infeasible, resolve the cause and salvage useful work.
If clean, try to improve it further. The first, second and input versions can all be kept.
"""


def issues(directory):
    outcome=read(directory/"outcome.json")
    if outcome.get("editor_error"):
        return dict(rejected=outcome["editor_error"])
    drc=read(directory/"drc.json")
    items=[]
    for row in [v for v in drc["violations"] if v["severity"]=="error"]+drc["unconnected_items"]:
        items.append(dict(kind=row["type"],message=row["description"],
                          items=[[i.get("description",""),i.get("pos")] for i in row.get("items",[])]))
    return dict(clear=outcome["clear"],errors=outcome["errors"],examples=items[:6])


def prompt(key,arm):
    start=Path("starts")/key
    directory=Path("live")/key/"ordinary"
    parent=read(directory/"decision.json")
    feedback=dict(previous=parent,editor_result=issues(directory))
    extra=advisor(key,"experiments",start/"corrected") if arm=="revise" else ""
    return BRIEF+short(read(start/"inputs.json"))+RETRY+short(feedback)+"\n"+extra+END


def jobs():
    for key,r in read(Path("starts.json")).items():
        if r.get("source"):
            if r["group"] not in ("development","transfer","confirmation") or not r["source"].startswith("checks/"):
                raise ValueError("only approved R7 designs can be included")
            for arm in ARMS:
                yield key+"-"+arm,prompt(key,arm)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    a=p.parse_args()
    briefs=dict(jobs())
    emit(a.folder,briefs)
    print("Retry trials",len(briefs))
