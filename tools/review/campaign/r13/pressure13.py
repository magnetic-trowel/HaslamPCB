# SPDX-License-Identifier: GPL-3.0-or-later
"""Retrospective direction check on saved pre-route choices. No routing."""
import argparse
from collections import Counter
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from time import perf_counter

from haslam.review.dc import Snapshot
from haslam.review.layout_cost import Geometry
from haslam.review.layout_search import _directions
from haslam.review.settle import _Scene, _Score
from haslam.review.exit_capacity import inspect


def read(path):
    return json.loads(path.read_bytes())


def run(folder):
    snapshot = Snapshot(folder/"start.kicad_pcb")
    board = snapshot.board
    loads = read(folder/"loads.json")
    checks = read(folder/"checks.json")
    choice = read(folder/"decision.json")
    ledger = read(folder/"result.json")
    spec = dict(fixed=ledger["fixed"])
    if (ledger["start_sha256"]!=snapshot.saved.board_sha256 or
        ledger["placed_sha256"]!=sha256((folder/"placed.kicad_pcb").read_bytes()).hexdigest()):
        raise ValueError("placed file mismatch")
    pairs,owners,_,closed = _directions(board,loads,spec,checks)
    counts = Counter(f.ref for f in board.footprints)
    fixed = set(spec.get("fixed",[]))
    held = {f.ref for f in board.footprints if counts[f.ref]!=1 or f.locked or not f.pads
            or f.edge_cuts or "haslam_pose_unknown" in f.attrs} | fixed
    scene = _Scene(board,sorted(counts.keys()-held),fixed,set())
    score = _Score(scene,pairs,owners)
    model = Geometry(score,set(),set(checks.get("preserve_nets",[])),closed)
    state = {**scene.origin, **choice["place"]}
    placed = Snapshot(folder/"placed.kicad_pcb").board
    for f in placed.footprints:
        if f.ref in state:
            x,y,a = state[f.ref]
            if max(abs(x-f.x),abs(y-f.y),abs((a-f.rot+180)%360-180))>1e-5:
                raise ValueError("pose mismatch")
    start = perf_counter()
    data,hints = inspect(model,state,loads)
    return dict(case=folder.parent.name,arm=folder.name,placement=ledger["placed_sha256"],
                opens=ledger["opens"],edges=hints["projected_edges"],time=perf_counter()-start,**data)


def compare(rows):
    votes = Counter()
    for a,b in combinations(rows,2):
        if a["case"]!=b["case"] or a["placement"]==b["placement"]:
            continue
        dx = a["exit_conflict_mm"]-b["exit_conflict_mm"]
        dy = a["opens"]-b["opens"]
        votes["equal_opens" if not dy else "equal_pressure" if not dx else
              "agree" if dx*dy>0 else "reverse"] += 1
    return dict(votes)


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("runs",type=Path)
    p.add_argument("out",type=Path)
    args = p.parse_args()
    rows,errors,seen = [],Counter(),set()
    for receipt in sorted(args.runs.glob("*/*/result.json")):
        s = read(receipt)
        if s.get("opens") is None or not (receipt.parent/"decision.json").is_file():
            errors["no saved placement decision or opens"]+=1
            continue
        k = (receipt.parent.parent.name,s["placed_sha256"])
        if k in seen:
            errors["repeat"]+=1
            continue
        try:
            row = run(receipt.parent)
        except (KeyError,ValueError,FileNotFoundError) as e:
            errors[(type(e).__name__ if isinstance(e,FileNotFoundError) else str(e))]+=1
            continue
        seen.add(k)
        rows.append(row)
    result=dict(rows=rows,errors=errors,direction=compare(rows))
    print(len(rows),len({x["case"] for x in rows}),errors,compare(rows))
    with args.out.open("x") as save:
        json.dump(result,save,sort_keys=True,indent=1,allow_nan=False)
