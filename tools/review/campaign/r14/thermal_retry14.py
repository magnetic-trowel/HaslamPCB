# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two pinned heat runs before checking an improved result."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from compare14 import read, write
from options14 import stamp
from review_heat14 import CLIENTS, cases


def by_label(order, values):
    if len(order)!=len(set(order)):
        raise ValueError("duplicate column")
    return {k: dict(zip(order,v,strict=True)) for k,v in values.items()}


def charge_values(doc):
    # A formerly held menu can acquire a new baseline. Its electrostatic
    # columns have a separate order, independent of the loss table.
    q=doc["charge"]
    return (q["scope"],set(q["order"]),
            {k:dict(v,axes=by_label(q["order"],v["axes"])) for k,v in q["sources"].items()})


def compare(a,b):
    runs=[]
    for base,ver in ((a,"0.12.7"),(b,"0.12.8")):
        menu=read(base/"run/screen.json")
        if (menu["solver_version"]!=ver or
                read(base/"observation.json")["screen"]!=stamp(base/"run/screen.json") or
                read(base/"run/result.json")["tool"]!=CLIENTS[ver]):
            raise ValueError("unbound measurement")
        runs.append(menu)
    x,y=runs
    if stamp(a/"heat.json")!=stamp(b/"heat.json") or any(
            x[k]!=y[k] for k in ("case_sha256","board_sha256")):
        raise ValueError("different observations")
    if any(set(v["order"])!=set(v["board_sha256"]) for v in runs):
        raise ValueError("different observations")
    if charge_values(x)!=charge_values(y):
        raise ValueError("charge measurements changed")
    if any(y["signed"].get(k,{}).get(n)!=v
           for k,q in x["signed"].items() for n,v in q.items()):
        raise ValueError("existing signed evidence changed")
    if x["status"]=="screen_only" and (x["signed"]!=y["signed"] or x["charge"]!=y["charge"]
                                      or x["order"]!=y["order"] or x["baseline"]!=y["baseline"]):
        raise ValueError("changed previously supported evidence")
    old,new=(by_label(v["order"],v["measurements"]) for v in (x,y))
    stable=set(old)<=set(new) and all(new[k]==v for k,v in old.items())
    if not stable:
        raise ValueError("changed existing measurements")
    if x["status"]=="screen_only" and (old!=new or x["retained"]!=y["retained"]
                                      or y["status"]!="screen_only"):
        raise ValueError("lost accepted result")
    added=[]
    for k,v in y["confirmation"].items():
        z=v.get("thermal")
        if not isinstance(z,dict) or not z.get("thermal_grid",{}).get("capacity_retries"):
            continue
        if not z["electrical_pitch_mm"]==v["requested_mm"][-1]:
            raise ValueError("wrong electrical resolution")
        added.append(z["triangles"])
    return dict(old=x["status"],new=y["status"],all_old_values_unchanged=stable,
                new_measurements=len(set(new)-set(old)),additional_grids=len(added),
                min_triangles=min(added,default=None),max_triangles=max(added,default=None))


def check(work,out):
    table=[]
    for r in cases(work/"author127"):
        key="-".join([r["board"],r["seed"],r["method"]])
        row=compare(work/"own-heat"/key,work/"own-heat128"/key)
        table.append(dict(case=key,**row))
    write(out,table)
    print(Counter((v["old"],v["new"],v["all_old_values_unchanged"]) for v in table))
    print("grids",sum(v["additional_grids"] for v in table))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    check(**vars(p.parse_args()))
