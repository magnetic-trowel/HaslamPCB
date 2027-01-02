# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind each R20 inner-plane witness to the staged proposal, including refusals."""
from argparse import ArgumentParser
from pathlib import Path
import csv
from run18 import read,sha


def witnesses(root,digest):
    events=read(root/"primary.json")["trials"]
    for event in events:
        key,slot=event["case"],event["slot"]
        if slot not in ("capacity","capacity2"):
            continue
        out=root/"runs"/key/slot
        receipt=out/"result.json"
        if not receipt.exists():
            receipt=out.with_suffix(".skip")
        if event["result_sha256"]!=sha(receipt):
            raise ValueError("different receipt")
        plan=read(out/"plan.json") if (out/"plan.json").exists() else {}
        if plan and event["planner_sha256"]!=digest:
            raise ValueError("unregistered planner")
        rows=plan.get("alternatives",[])
        selected=read(out/"decision.json") if (out/"decision.json").exists() else {}
        if selected:
            choice,=[r for r in rows if r["id"]==selected["id"]]
            if choice["place"]!=selected["place"] or choice["estimates"]!=selected["estimates"]:
                raise ValueError("stage mismatched plan")
        markers=plan.get("evolution",{}).get("generations",[])
        nominated=sum(driver=="plane_edge_cost" for m in markers for driver in m.get("drivers",{}).values())
        hints=selected.get("routing",{})
        details=hints.get("inner_planes",{})
        metrics=selected.get("estimates",{})
        yield dict(case=key,slot=slot,status=event["trial"],selected=selected.get("id"),
                   estimated_offers=len(rows),inner_layers=len(details.get("layers",[])),
                   reference_nets=len(details.get("paired_reference",{})),
                   contacts=details.get("plane_contacts"),pressure_offers=nominated,
                   selected_drivers=" ".join(event.get("selected_drivers",[])),
                   plane_edge_cost=metrics.get("plane_edge_cost"),
                   pin_span_gap_mm=metrics.get("return_gap_mm"),
                   reference_trials=hints.get("route_trials",{}).get("reference_trials"),
                   trial_return_gap_mm=metrics.get("trial_return_gap_mm"))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("digest")
    a=p.parse_args()
    rows=list(witnesses(a.root,a.digest))
    with (a.root/"planes.csv").open("x",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
