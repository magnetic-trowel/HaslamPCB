# SPDX-License-Identifier: GPL-3.0-or-later
"""Read saved host logs using the actual packaged module. Check against private native reruns."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
from time import perf_counter
import json
import resource
import sys


def stamp(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def native(folder,row):
    data=read(folder/row["job"]/"native.json")
    claim=data.pop("sha256")
    if data["job"]!=row["job"] or sha256(json.dumps(data,sort_keys=True,separators=(",",":")).encode()).hexdigest()!=claim:
        raise ValueError("incorrect native receipt")
    return data["result"],claim


def samples(folders):
    seen={}
    for folder in folders:
        audit=read(folder/"audit.json")
        manifest=read(folder/"manifest.json")
        for r,f in zip(manifest["rows"],audit,strict=True):
            if r["arm"]=="human":
                continue
            if any(r[k]!=f[k] for k in ("board","seed","arm","id","chosen")):
                raise ValueError("mixed decision files")
            path=Path(f["file"])
            old=seen.setdefault(path,r["job"])
            if old!=r["job"]:
                raise ValueError("same path has two native jobs")
            if f["files"]!=r["lock"]["files"]:
                raise ValueError("different file lock")
    observed=set()
    for folder in folders:
        for r,f in zip(read(folder/"manifest.json")["rows"],read(folder/"audit.json"),strict=True):
            path=Path(f["file"])
            if r["arm"]=="human" or path in observed:
                continue
            observed.add(path)
            if any(stamp(path.with_suffix(ext))!=v for ext,v in f["files"].items()):
                raise ValueError("changed saved drawing")
            outcome,claim=native(folder,r)
            yield path,r,outcome,claim


def study(folders,reader):
    rows=[]
    for path,r,outcome,claim in samples(folders):
        entry=dict(board=r["board"],seed=r["seed"],job=r["job"],native=claim,
                   receipt_id=r["id"],qualified=outcome["strict"])
        rows.append(entry)
        drc=path.parent/"drc.json"
        if not drc.exists():
            entry["status"]="no local DRC"
            continue
        logs=[drc]
        route=path.parent/"route.json"
        if route.exists():
            logs.append(route)
        t=perf_counter()
        try:
            result=reader(*logs)
        except (ValueError,TypeError,OSError):
            entry["status"]="rejected"
            continue
        entry["duration"]=perf_counter()-t
        first=outcome["original"]
        local=result["native"]
        if result["verified"]:
            raise ValueError("reader must not self-certify")
        audit=local["opens"]==first["opens"] and local["errors"]==first["errors"]
        entry.update(status="exact" if audit else "different",
                     input_bytes=sum(f.stat().st_size for f in logs),
                     reply_bytes=len(json.dumps(result,allow_nan=False).encode()),
                     logs=[stamp(f) for f in logs],opens=local["opens"],errors=local["errors"],
                     holds=result["holds"],route=result.get("route",{}))
    measured=[r for r in rows if "duration" in r]
    def kind(row):
        return "errors" if row["errors"] else "opens" if row["opens"] else "neither"
    return dict(status=Counter(r["status"] for r in rows),unique_jobs=len({r["job"] for r in rows}),
        submitted=len(rows),all_bytes=sum(r["input_bytes"] for r in measured),
        summarized=sum(r["reply_bytes"] for r in measured),
        median_ms=1000*median(r["duration"] for r in measured),
        nonfinite=sum(bool(r["route"].get("nonfinite_outside_telemetry")) for r in measured),
        by_router=Counter(r["route"].get("final_state","absent")+" "+kind(r) for r in measured),
        residual_holds=sum(not r["qualified"] and not r["holds"] for r in measured),records=rows)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("archive","grades","out"):
        p.add_argument(k,type=Path)
    args=p.parse_args()
    sys.path.insert(0,str(args.archive.resolve()))
    from haslam_review.review.attempt import read_attempt
    from haslam_review.review import __version__
    if not Path(sys.modules["haslam_review.review.attempt"].__file__).is_relative_to(args.archive.resolve()):
        raise ValueError("reader is not from the archive")
    jobs=dict(placement=["routeall"],direct=["drawings"],shared=["edit"+c for c in "abcdef"])
    measurements={k:study([args.grades/g for g in groups],read_attempt) for k,groups in jobs.items()}
    if set(sys.modules)&{"scipy","shapely","numpy"}:
        raise ValueError("unexpected dependency")
    report=dict(release=__version__,archive=stamp(args.archive),studies=measurements,
                peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    with args.out.open("x",encoding="utf8") as out:
        json.dump(report,out,sort_keys=True,indent=1,allow_nan=False)
        out.write("\n")
    for key,r in measurements.items():
        print(key,{k:v for k,v in r.items() if k!="records"})
