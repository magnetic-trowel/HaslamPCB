# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explore a delivered specialist even if the initial width gate failed.

Diagnostic only. Each child gets a new geometry and current check. Production
approval still requires normal finishing, placement and application gates.
"""
import argparse
from pathlib import Path
from time import perf_counter

from haslam.physics import width_check
from haslam.stage import dispatch,population,production,promotion,shared


def campaign(source,layout,deck,root,seed,count,certify):
    start=perf_counter()
    root.mkdir(parents=True,exist_ok=False)
    production.copy_board(source,root/"in.kicad_pcb")
    population.save(root/"power-model.json",production.read(deck))
    raw=production.read(layout/"eval/modules.json")
    population.save(root/"dispatch.json",raw)
    original=production.import_run(root,"incumbent",source,layout,seed)
    rows=population.evolve(root,count,seed,seconds=0,trials=max(len(c["offers"]) for c in raw["cells"]),
                           initial=[original],local_only=True)
    summary=dict(operating_sha256=dispatch.digest(deck),seed=seed,requested=count,release_ready=False,
                 search_s=perf_counter()-start,candidates={})
    distinct={}
    for row in rows:
        tag=row["tag"]
        local=row.get("local",{})
        summary["candidates"][tag]=item=dict(operator=local.get("proposal",{}).get("mode"),
            digest=row.get("output"),opens=row.get("opens"),errors=row.get("errors"),
            retained=row.get("retained"),axes=row.get("axes"))
        if not shared.clean(row):
            continue
        if row["output"] in distinct:
            item["duplicate"]=distinct[row["output"]]["tag"]
            continue
        distinct[row["output"]]=row
        p=root/tag/"out.kicad_pcb"
        if dispatch.digest(p)!=row["output"]:
            raise ValueError("changed candidate")
        check=width_check.check(p,None)
        item["width"]={k:check[k] for k in ("fail","warn","unresolved_inputs","plan_error")}
        item["rise_C"]={n:r.get("hot_rise_c") for n,r in check["nets"].items()}
    population.save(root/"comparison.json",summary)
    if certify:
        result=promotion.certify(root,list(distinct.values()))
        summary["electrical"]={k:result[k] for k in ("front","representative","unresolved")}
    summary["total_s"]=perf_counter()-start
    population.save(root/"comparison.json",summary)
    return summary


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("source","layout","deck","root"):
        parser.add_argument(key,type=Path)
    parser.add_argument("--seed",type=int,required=True)
    parser.add_argument("--count",type=int,default=3)
    parser.add_argument("--certify",action="store_true")
    args=parser.parse_args()
    for tag,r in campaign(**vars(args))["candidates"].items():
        print(tag,r["operator"],r.get("width"),r.get("rise_C"),
              {k:v for k,v in (r["axes"] or {}).items() if k.startswith("converter.")})
