# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay fixed host portfolios with an isolated, installed review wheel.

Use the installed interpreter with -I. Do not modify old reports. Never
transfer a grade to a new board. A change in a decision is a result, not
permission to overwrite the decision made by the experimental arm.
"""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from importlib.metadata import version
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
from time import perf_counter


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_text(encoding="utf-8"))


def save(p, obj):
    p.write_text(json.dumps(obj,allow_nan=False,sort_keys=True)+"\n",encoding="utf-8")


def run(target, *args):
    env = dict(os.environ, PATH=os.devnull)
    env.pop("PYTHONPATH",None)
    start = perf_counter()
    r = subprocess.run([sys.executable,"-I","-m","haslam_review.review",*args],
                       capture_output=True, stdin=subprocess.DEVNULL, env=env)
    elapsed = perf_counter()-start
    if r.returncode not in (0,1) or not r.stdout:
        raise ValueError(f"command failed on {target} ({r.returncode}) {r.stderr[-400:]!r}")
    obj = json.loads(r.stdout)
    if r.returncode!=int(bool(obj.get("unresolved"))):
        raise ValueError("exit status disagrees with unresolved findings on "+str(target))
    target.write_bytes(r.stdout)
    return obj,elapsed


def alternative(card):
    return {k:card[k]["choice"] for k in ("alternative","withheld") if k in card}


def comparisons(before, after, portfolio):
    if any(before[k]!=after[k] for k in ("baseline","prefer")):
        raise ValueError("comparison contract changed")
    labels = set(portfolio["boards"])
    if any(set(table["records"])!=labels for table in (before,after)):
        raise ValueError("board set changed")
    changes = Counter()
    areas = []
    for label in sorted(labels):
        a,b = [x["records"][label] for x in (before,after)]
        if a["board_sha256"]!=b["board_sha256"]:
            raise ValueError("board bytes changed")
        for key in ("issues","missing","signed","land_warnings","conditional_nets"):
            if a.get(key)!=b.get(key):
                raise ValueError(f"{label} changed {key}")
        x,y = a["samples"],b["samples"]
        if set(x)!=set(y):
            raise ValueError(f"{label} metric set changed")
        for key in sorted(x):
            if x[key]==y[key]:
                continue
            field = key.partition("/")[0]
            if field not in {"area_mm2","overlap_mm2","facing_mm2","plate_pF","facing_pF","uncovered_mm"}:
                raise ValueError(f"{label} changed {key} {x[key]} => {y[key]}")
            changes[field]+=1
            if field=="area_mm2":
                areas.append(dict(label=label,net=key.split("/",1)[1],delta=y[key][-1]-x[key][-1]))
    return dict(boards=len(labels),axes=sum(len(r["samples"]) for r in after["records"].values()),
                changes=changes,area_changes=areas,
                same_choice=before["recommended"]==after["recommended"],
                same_front=set(before["frontier"])==set(after["frontier"]),
                same_unresolved=before.get("unresolved")==after.get("unresolved"))


def one(folder, out):
    key = folder.parent.name
    dest = out/key
    dest.mkdir()
    files = ("portfolio.json","comparison.json","result.json")
    source = {name:digest(folder/name) for name in files}
    portfolio,old,result = [read(folder/name) for name in files]
    card = result["next"]
    for k,v in portfolio["boards"].items():
        if digest(folder/v)!=old["records"][k]["board_sha256"]:
            raise ValueError(key+" has changed board "+k)
    actual,seconds = run(dest/"comparison.json","--portfolio",str(folder/"portfolio.json"))
    after,display = run(dest/"next.json","--report",str(dest/"comparison.json"),"--next")
    row = comparisons(old,actual,portfolio)
    if (old["recommended"]!=card["recommended"] or actual["recommended"]!=after["recommended"] or
            source!={name:digest(folder/name) for name in files}):
        raise ValueError("choice or inputs changed during replay")
    row.update(source=source,selection=actual["recommended"],
               same_alternative=alternative(card)==alternative(after),
               check_neighbors=bool(after.get("primary",{}).get("check_neighbors")),
               drive=bool(after.get("primary",{}).get("drive_mohm")),
               unpaired=after.get("drive_without_receiver",[]),
               seconds=seconds,display_seconds=display,
               size_B=(dest/"next.json").stat().st_size,
               hashes={name:digest(dest/name) for name in ("comparison.json","next.json")})
    save(dest/"audit.json",row)
    print(key,row["boards"],row["same_choice"],row["same_front"],row["same_alternative"],
          round(seconds,2),flush=True)
    return key,row


def summarize(rows):
    counts = Counter()
    changes = Counter()
    for row in rows.values():
        counts.update({k:int(row[k]) for k in ("boards","axes","same_choice","same_front",
            "same_unresolved","same_alternative","check_neighbors","drive")})
        changes.update(row["changes"])
        counts["unpaired"]+=bool(row["unpaired"])
    medians = {key:statistics.median(r[key] for r in rows.values())
               for key in ("seconds","display_seconds","size_B")}
    return dict(portfolios=len(rows),counts=counts,changed_metrics=changes,medians=medians)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("host",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--jobs",type=int,default=1)
    args=p.parse_args()
    cases=sorted(f.parent for f in args.host.glob("*/trials/comparison.json"))
    if not cases or args.jobs<1:
        p.error("expected an actual host directory with saved comparisons and positive --jobs")
    args.out.mkdir(parents=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = dict(pool.map(lambda path:one(path,args.out),cases))
    report = dict(version=version("haslam-review"),summary=summarize(rows),cases=rows)
    save(args.out/"report.json",report)
    print(json.dumps(report["summary"]))


if __name__=="__main__":
    main()
