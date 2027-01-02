# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-freeze only. Compare literal author revisions separately from candidate menus."""
import csv
import hashlib
import json
import math
from pathlib import Path
import sys

ARMS = ("raw","fit","capacity","retry","hybrid","capacity2")
PAIRS = (("capacity","fit"),("retry","fit"),("capacity2","fit"),
         ("capacity2","retry"),("capacity2","hybrid"),("capacity2","human"),
         ("retry","human"),("hybrid","human"))
DC = ("peec","land","wall","overlay_land","overlay_wall")
AXES = {"dc_W":DC,"max_drop_V":DC,"sense_V/reference":DC,
        "loop_H/transient":("peec",),"copper_mutual_H/transient":("peec",),
        "concentration_A_mm2":("peec",),"thermal_rise_K":("steady",),
        "shared_ohm/transient":("peec",),"loop_area_mm2/transient":("peec",)}


def read(p):
    return json.loads(p.read_bytes())


def stamp(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def save(path,rows):
    with path.open("x",newline="") as f:
        w = csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        w.writeheader()
        w.writerows(rows)


def compare(x,y,methods):
    votes = []
    for m in methods:
        if m not in x or m not in y or x[m][3] != y[m][3]:
            return "missing"
        a,b=x[m],y[m]
        votes.append("lower" if a[2]<b[0] else "higher" if a[0]>b[2] else "overlap")
    return votes[0] if len(set(votes))==1 else "unresolved"


def study(root,out,boards,seeds):
    gates,tests,changes = [],[],[]
    anchored = {}
    with (out/"data"/"anchors.csv").open() as f:
        for row in csv.DictReader(f):
            key = (row["board"],row["sha256"])
            anchored[key] = anchored.get(key,True) and row["anchor_pass"]=="True"
    for board in boards:
        folder = root/"clean"/("both-"+board)
        truth = read(folder/"judgments.json")["records"]
        with (folder/"intervals.csv").open() as f:
            rows = list(csv.DictReader(f))
        for seed in seeds:
            name = f"{board}-{seed}"
            runs = root/"runner"/"runs"/name
            records = {r["arm"]:r for r in truth if str(r["seed"])==str(seed)}
            assert "human" in records
            core = dict(board=board,seed=seed)
            valid = set()
            for arm in ARMS:
                r = records.get(arm)
                if r:
                    assert stamp(runs/arm/"board.kicad_pcb")==r["file_sha"],(name,arm)
                    if r["strict"] and anchored[board,r["file_sha"]]:
                        valid.add(arm)
                gates.append(dict(**core,arm=arm,submitted=bool(r),strict=arm in valid,
                                  frozen=bool(r and r["strict"]),anchors=r and anchored[board,r["file_sha"]],
                                  artifact=r and r["artifact_sha"]))
            values = {}
            axes = dict(AXES)
            for row in rows:
                if row["seed"]!=str(seed):
                    continue
                arm,key = row["arm"],row["key"]
                r = records[arm]
                assert r["artifact_sha"]==row["artifact"]
                if not (arm in valid or (arm=="human" and row["human_as_saved"]=="True")):
                    continue
                if key.startswith("victim_F/"):
                    axes[key]=("panel","coverage")
                if key not in axes:
                    continue
                data = values.setdefault((arm,key),{})
                band = tuple(float(row[k]) for k in ("low","median","high"))
                assert all(map(math.isfinite,band)) and 0<=band[0]<=band[1]<=band[2]
                assert row["method"] not in data
                data[row["method"]] = (*band,row["pitches_mm"])
            for a,b in PAIRS:
                eligible = all(n in records and (n=="human" or n in valid) for n in (a,b))
                for key,methods in axes.items():
                    x,y = (values.get((arm,key),{}) for arm in (a,b))
                    result = compare(x,y,methods) if eligible else "gate"
                    tests.append(dict(**core,trial=a,control=b,key=key,status=result,method=methods[0],
                                      diagnostic_first_only=compare(x,y,methods[:1]) if eligible else "gate",
                                      trial_median=x.get(methods[0],(None,None))[1],
                                      control_median=y.get(methods[0],(None,None))[1]))
            jobs=[root/"runner"/a/"jobs"/name for a in ("retry","capacity2")]
            if not all((j/"previous.json").exists() for j in jobs):
                continue
            v,w = [read(j/"previous.json") for j in jobs]
            brief = w.pop("physics_review",{})
            assert w==v and read(jobs[0]/"problem.json")==read(jobs[1]/"problem.json")
            prev = v.get("requested",{})
            for j,arm in zip(jobs,("retry","capacity2")):
                pose = j/"pose.json"
                row = dict(**core,arm=arm,paired_inputs=True,brief=bool(brief),
                           measured=bool(brief.get("loaded")),supplied=pose.exists())
                if pose.exists():
                    now = read(pose)["requested"]
                    common = prev.keys() & now.keys()
                    row.update(comparable=len(common),moved=sum(prev[k][:2]!=now[k][:2] for k in common),
                               rotated=sum((prev[k][2]-now[k][2])%360!=0 for k in common),
                               distance_mm=sum(math.dist(prev[k][:2],now[k][:2]) for k in common))
                changes.append(row)
    out.mkdir(exist_ok=True,parents=True)
    for name,table in (("gates",gates),("pairs",tests),("actions",changes)):
        save(out/f"paired-{name}.csv",table)


if __name__=="__main__":
    study(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3:],(41843,79357))
