# SPDX-License-Identifier: GPL-3.0-or-later
"""Detect repeated physical submissions after independent native verification.

No results are shared across this signature. Compare the independent samples
for repeated geometry to identify order-dependent numerical ties.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import cold8
import verify


def signature(path):
    b = cold8.load(path)
    parts = []
    for fp in b.footprints:
        pads = sorted(cold8.digest({k:v for k,v in pad.to_dict().items() if k!="uuid"})
                      for pad in fp.pads)
        parts.append((fp.ref,fp.x,fp.y,fp.rot,fp.side,pads))
    filled = sorted((n,layer,sorted(cold8.sh.normalize(q).wkb_hex for q in polygons))
                    for n,by in cold8.fills_of(path).items() for layer,polygons in by.items())
    return cold8.digest([cold8.contract(b),sorted(parts),cold8._copper(b),filled])


def report(public, cache):
    seen, groups = {}, defaultdict(list)
    for r in public["candidates"]:
        if not r["admissible"]:
            continue
        code = r["code"]
        if code not in seen:
            board = cache/code/"native"/"board.kicad_pcb"
            receipt = cold8.read(cache/code/"receipt.json")
            key = receipt["key"]
            if cold8.digest(key)!=code or verify.sha(board)!=r["refilled_sha256"]:
                raise ValueError("changed native receipt")
            seen[code] = cold8.digest([signature(board),key["fixture"],key["engine"],
                                       key["field_mm"],key["fv_mm"]])
        groups[r["board"],r["seed"],seen[code]].append(r)
    records = []
    for (board,seed,digest), rows in sorted(groups.items()):
        labels = [{k:r[k] for k in ("arm","chosen","id","automatic","source_ordinal","code") if k in r}
                  for r in rows]
        series = defaultdict(list)
        for r in rows:
            for key,v in (r["nominal_layout_subtotal_W"] or {}).items():
                series["subtotal_W/"+key].append(v["median"])
            for n, metrics in r.get("nominal",{}).items():
                for key in ("pulse_W","hard_cycle_W","declared_pickup_V","L_nH"):
                    if key in metrics:
                        series[n+"/"+key].append(metrics[key]["median"])
        records.append(dict(board=board,seed=seed,digest=digest,labels=labels,
            distinct_receipts=len({r["code"] for r in rows}),
            replay_spread={k:max(v)-min(v) for k,v in sorted(series.items())}))
    return dict(admitted_receipts=len(seen),distinct_geometry=len(set(seen.values())),
                geometry_by_receipt=seen, groups=records)


if __name__=="__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("collection",type=Path)
    cli.add_argument("cache",type=Path)
    cli.add_argument("out",type=Path)
    args = cli.parse_args()
    cold8._write(args.out,dict(report(cold8.read(args.collection),args.cache),
                               collection_sha256=verify.sha(args.collection)))
