# SPDX-License-Identifier: GPL-3.0-or-later
"""Backtest placement directions on archived boards. No layout search or tuning on holdouts."""
import csv
import json
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
from types import SimpleNamespace
from hashlib import sha256

import numpy as np
from haslam.review.dc import Snapshot
from haslam.review.placement_fields import Receivers


def project(file, checks):
    s=Snapshot(file)
    pads=[(net,k,shape.bounds) for net,group in s.pads.items() for k,shape,_ in group if k]
    nets,pins,boxes=zip(*pads)
    model=SimpleNamespace(net=nets,pin=pins)
    experiment=Receivers(model,checks)
    costs,signals=experiment.evaluate(np.array([boxes]),explain=True)
    return {k:float(v[0]) for k,v in costs.items()}


def run(root,out):
    records=[]
    for study in sorted((root/"grade").glob("both-*/judgments.json")):
        b=study.parent.name[5:]
        rows=json.loads(study.read_bytes())["records"]
        checks=json.loads((root/"fresh/enroll/data"/b/"checks.json").read_bytes())
        distinct=set()
        for row in rows:
            if not row["strict"] or row["arm"]=="human" or row["file_sha"] in distinct:
                continue
            file=root/"runner/runs"/(b+"-"+str(row["seed"]))/row["arm"]/"board.kicad_pcb"
            if not file.is_file() or sha256(file.read_bytes()).hexdigest()!=row["file_sha"]:
                raise ValueError(str(file))
            costs=project(file,checks)
            paired=row["measurements"]["paired"]
            field=paired.get("axes",{}).get("copper_mutual_H/transient",{}).get("peec",{})
            good=len(set(paired.get("probe_mm",[])))>=2 and field.get("count",0)>=2
            records.append(dict(board=b,seed=row["seed"],arm=row["arm"],file=row["file_sha"],
                                support=str(sorted(paired.get("probe_mm",[]))),**costs,
                                low=field["low"] if good else None,high=field["high"] if good else None))
            distinct.add(row["file_sha"])
    print(len(records),"distinct by study",flush=True)
    with out.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(records[0]))
        w.writeheader()
        w.writerows(records)
    for axis in ("chord_pickup_nH","uncancelled_nH"):
        stats=defaultdict(Counter)
        for a,b in combinations(records,2):
            if (a["board"],a["seed"])!=(b["board"],b["seed"]):
                continue
            count=stats[a["board"]]
            if None in (a["low"],b["low"],a.get(axis),b.get(axis)) or a["support"]!=b["support"]:
                count["missing"]+=1
            elif a["high"]>=b["low"] and b["high"]>=a["low"]:
                count["overlap"]+=1
            elif a[axis]==b[axis]:
                count["tie"]+=1
            else:
                count["correct" if (a[axis]<b[axis])==(a["high"]<b["low"]) else "wrong"]+=1
        print(axis,sum(stats.values(),Counter()),dict(stats))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    run(**vars(p.parse_args()))
