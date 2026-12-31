# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-route development study on earlier, previously scored boards only."""
import argparse
import collections
from concurrent.futures import ProcessPoolExecutor
import json
from itertools import combinations
from pathlib import Path
from statistics import median

import pressure13
from haslam.review import exit_capacity, trial_paths

def inspect(model, state, loads):
    data, old = exit_capacity.inspect(model, state, loads)
    trials, brief, _, _ = trial_paths.route(model.scene,state,loads,model.sensitive,model.planes)
    return dict(data,**trials, attempted=brief["branches"],pads=brief["pads"]), old


def run(folder):
    pressure13.inspect = inspect
    return pressure13.run(folder)


def tally(rows, strategy):
    votes = collections.Counter()
    for a,b in combinations(rows,2):
        if a["case"]!=b["case"] or a["placement"]==b["placement"]:
            continue
        sa,sb = strategy(a),strategy(b)
        dx = int(sa>sb)-int(sa<sb)
        dy = a["opens"]-b["opens"]
        if not dy:
            votes["same"]+=1
        else:
            outcome = "tie" if not dx else "agree" if dx*dy>0 else "reversed"
            votes[outcome]+=1
            if not (a["opens"] and b["opens"]):
                votes["closed "+outcome]+=1
    return votes


def report(rows):
    print(len(rows),"med time",median(r["time"] for r in rows))
    for name in ("exit_conflict_mm","unescaped_pads","unrouted_span_mm","unrouted_branches","unrouted_priority"):
        print(name,dict(tally(rows,lambda r:r[name])))
    print("joint",dict(tally(rows,lambda r:(r["unescaped_pads"],r["unrouted_branches"],r["unrouted_span_mm"]))))
    print("distribution",[(k,sum(x[k] for x in rows)) for k in ("pads","unescaped_pads","attempted","unrouted_branches")])


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("runs",type=Path)
    p.add_argument("before",type=Path,help="verified development subset from pressure13.py")
    p.add_argument("out",type=Path)
    p.add_argument("--workers",type=int,default=4)
    a = p.parse_args()
    earlier = json.loads(a.before.read_bytes())["rows"]
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        rows = list(pool.map(run,[a.runs/r["case"]/r["arm"] for r in earlier]))
    for left,right in zip(rows,earlier):
        if any(left[k]!=right[k] for k in ("case","placement","opens","arm")):
            raise ValueError("mismatched development sample")
    with a.out.open("x") as out:
        json.dump(rows,out,allow_nan=False)
    report(rows)
