# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-hoc analysis of completed and failed sessions with paired replay."""
import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
from statistics import median
from results import ARMS, compare, read, save, valid


def decode(x):
    if x == "":
        return None
    if x in ("True", "False"):
        return x == "True"
    try:
        return float(x)
    except ValueError:
        return x


def read_csv(path):
    with path.open(newline="") as f:
        return [{k: v if k in ("seed","board","job") else decode(v) for k,v in r.items()}
                for r in csv.DictReader(f)]


def pareto(rows, ranges):
    """Only eliminate an alternative if a challenger wins with disjoint or touching intervals."""
    def dominates(a,b):
        pairs = list(zip(ranges[a],ranges[b],strict=True))
        return (all(max(x)<=min(y) for x,y in pairs)
                and any(max(x)<min(y) for x,y in pairs))
    return [k for k in rows if not any(dominates(j,k) for j in rows if j!=k)]


def probe_ranges(r, nets):
    data=read(Path(r["path"]).with_name("stats.json"))
    return [[data["dc"][h]["nets"][n][k] for h in ("0.5","0.25")]
            for n in nets for k in ("loss_W","drop_V")]


def audit(out):
    records=read_csv(out/"candidates.csv")
    sessions=read_csv(out/"sessions.csv")
    per_board=defaultdict(dict)
    pairs=defaultdict(dict)
    agreement=Counter()
    errors=[]
    for r in records:
        if r["arm"]!="human":
            job="-".join([r["board"], r["seed"], r["arm"]])
            pairs[job][r["revision"]]=r
        if r.get("eligible"):
            key="-".join(filter(None,[r["arm"],r["seed"],r["revision"]]))
            per_board[r["board"]][key]=r
            if valid(r.get("screen_uW")) and r["probe_uW"]>0:
                errors.append(abs(r["screen_uW"]/r["probe_uW"]-1))
    fronts=[]
    for board,rs in sorted(per_board.items()):
        nets=sorted(read(Path("data")/board/"loads.json"))
        ranges={k:probe_ranges(r,nets) for k,r in rs.items()}
        if not nets or any(not valid(z) for x in ranges.values() for y in x for z in y):
            raise ValueError("missing net observations")
        points={k:[[y[1]] for y in v] for k,v in ranges.items()}
        robust=pareto(rs,ranges)
        fine=pareto(rs,points)
        if not set(fine)<=set(robust):
            raise ValueError("lost a fine-mesh extreme")
        for k,r in rs.items():
            fronts.append(dict(board=board,candidate=k,range_front=k in robust,fine_front=k in fine,
                               selected=r["selected"],path=r["path"],nets=json.dumps(nets),
                               loss_W_drop_V_pairs=json.dumps(ranges[k])))
    if fronts:
        save(out/"frontiers.csv",fronts)
    for a,b in ( (v["A"],v["B"]) for v in pairs.values() ):
        direction=compare(b,a)
        if all(valid(r.get("screen_uW")) for r in (a,b)) and direction!="unavailable":
            if direction in ("lower","higher"):
                prediction="lower" if b["screen_uW"]<a["screen_uW"] else (
                            "higher" if b["screen_uW"]>a["screen_uW"] else "tie")
                agreement["correct" if prediction==direction else "missed"]+=1
            else:
                agreement[direction]+=1
    print("Frontiers",len(fronts),"eligible",sum(r["range_front"] for r in fronts),"retained",
          sum(r["fine_front"] for r in fronts),"fine",
          sum(r["fine_front"] and r["selected"] for r in fronts),"fine selected incl human")
    print("Paired direction",dict(agreement),"median abs relative probe error",len(errors),median(errors) if errors else None)
    print("Editor/independent feasibility disagreement",sum(r["editor_clean"]!=r["clean"] for r in records
          if r["arm"]!="human" and r["status"]=="done"))
    for arm in ARMS:
        group=[s for s in sessions if s["arm"]==arm]
        print(arm,"A, B, selected clean",*(sum(pairs[s["job"]][k]["clean"] for s in group) for k in "AB"),
              sum(s["clean"] for s in group),"eligible",sum(s["eligible"] for s in group),
              "tokens",int(sum(s["total"] or 0 for s in group)),
              "model, editor s",*(round(sum(s[k] for s in group)) for k in ("model_s","editor_s")),
              "vs full human",dict(Counter(s["human_loss_uW"] for s in group)))
    for board,rs in sorted(per_board.items()):
        group=[(r["probe_uW"],k) for k,r in rs.items() if r["selected"] and k!="human"]
        if group:
            print(board,"best selected",min(group),"human",rs.get("human",{}).get("probe_uW"))


if __name__=="__main__":
    ap=argparse.ArgumentParser()
    ap.add_argument("out",type=Path)
    audit(ap.parse_args().out)
