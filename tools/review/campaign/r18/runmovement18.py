# SPDX-License-Identifier: GPL-3.0-or-later
"""Count distinct placement changes on revisions regardless of acceptance."""
from argparse import ArgumentParser
from math import dist
import csv
from pathlib import Path
from run18 import read,sha,draft


def compare(start,end):
    if set(start)!=set(end):
        raise ValueError("movable references changed")
    rotated={k for k in start if (start[k][2]-end[k][2])%360}
    moved={k for k in start if start[k][:2]!=end[k][:2]}
    return dict(movable=len(start),moved=len(moved),rotated=len(rotated),
                changed=len(rotated|moved),
                sum_displacement_mm=sum(dist(start[k][:2],end[k][:2]) for k in sorted(moved)))


def rows(root):
    jobs=read(root/"common/inputs.json")
    draft.validate(root,jobs)
    table=read(root/"primary.json")
    for r in table["trials"]:
        key,slot=r["case"],r["slot"]
        if slot not in ("retry","hybrid","capacity2"):
            continue
        folder=root/"runs"/key
        decision=folder/slot/"decision.json"
        control=folder/"fit/decision.json"
        path=folder/slot/"result.json"
        if sha(path if path.is_file() else (folder/(slot+".skip")))!=r["result_sha256"]:
            raise ValueError("changed trial")
        values=dict.fromkeys(("movable","moved","rotated","changed","sum_displacement_mm"))
        if control.exists() and decision.exists():
            values=compare(read(control)["place"],read(decision)["place"])
        yield dict(case=key,slot=slot,status=r["trial"],**values,
                   route_input_sha256=r.get("route_input_sha256"),
                   same_route_as_fit=r.get("route_input_sha256")==next(
                       x.get("route_input_sha256") for x in table["trials"]
                       if x["case"]==key and x["slot"]=="fit") if r.get("route_input_sha256") else None)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    root=p.parse_args().root
    records=list(rows(root))
    with (root/"movement.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=records[0])
        writer.writeheader()
        writer.writerows(records)
