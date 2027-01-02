# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only portable R14 FEM comparison on an independently sealed assay."""
import argparse
import concurrent.futures
import hashlib
import json
import math
from pathlib import Path
import resource
import time


def read(path):
    return json.loads(path.read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def study(pair):
    from importlib.util import find_spec
    if find_spec("haslam_review") is not None:
        from haslam_review.review import heat
        from haslam_review.review.dc import Snapshot
    else:
        from haslam.review import heat
        from haslam.review.dc import Snapshot
    row, item = pair
    path = Path(row["file"])
    folder = Path(row["data"])
    fixture = item["lock"]["fixture"]
    power = folder/"thermal.json"
    loads = folder/"loads.json"

    def valid():
        return (row["board"]==item["board"] and row["arm"]==item["arm"]
                and row["seed"]==item["seed"] and row["files"]==item["lock"]["files"]
                and sha(path)==row["files"][".kicad_pcb"]
                and sha(loads)==fixture["loads.json"] and sha(power)==fixture["thermal.json"])

    if not valid():
        raise ValueError("input changed before portable run")
    t, start = time.perf_counter(), time.process_time()
    spec = read(power)
    results = {k:dict(injection_A=v) for k,v in read(loads).items()}
    snap = Snapshot(path)
    a = heat.analyze(snap,spec,results,{},.25,True)
    b = a.get("refinement",{})
    summary = dict(job=item["job"], board=row["board"], arm=row["arm"], seed=row["seed"],
                   sha256=sha(path), seconds=time.perf_counter()-t, cpu_s=time.process_time()-start,
                   worker_peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    reasons = [q["error"] for q in (a,b) if "error" in q]
    if not reasons:
        if (not b.get("denser") or b.get("same_mesh") is not False
                or a["pitch_mm"]!=.25 or b["pitch_mm"]!=.125):
            reasons.append("unresolved refinement")
        for r in (a,b):
            if not all(math.isfinite(r[k]) for k in ("balance","residual","peak_rise_K","board_W")):
                raise ValueError("nonfinite result")
            if max(r["balance"],r["residual"])>1.e-6:
                raise ValueError("thermal residual")
            if not math.isclose(r["board_W"],sum(spec["part_W"].values())+r["dc_W"],
                                rel_tol=1.e-7,abs_tol=1.e-12):
                raise ValueError("input energy mismatch")
        if not math.isclose(a["board_mm2"],b["board_mm2"],rel_tol=2.e-6):
            reasons.append("inconsistent board areas")
    if not valid():
        raise ValueError("input changed during portable run")
    summary["issues"] = reasons
    if not reasons:
        for key in ("peak_rise_K","residual","balance","nodes","triangles","board_mm2","dc_W","mesh_sha256"):
            summary[key] = [r[key] for r in (a,b)]
        summary["grid_mm"] = [r["thermal_grid"]["step_mm"] for r in (a,b)]
        summary["capacity_retries"] = a["thermal_grid"].get("capacity_retries",[])
    print(summary["board"],summary["arm"],round(summary["seconds"],2),
          reasons or summary["peak_rise_K"],flush=True)
    return summary


def main(args):
    manifest = read(args.root/"manifest.json")
    pairs = {}
    for row,item in zip(read(args.root/"audit.json"),manifest["rows"],strict=True):
        key = item["job"]
        native = read(args.root/key/"native.json")["result"]
        gate = "submitted_clean" if row["arm"]=="human" else "strict"
        if native[gate]:
            pairs.setdefault(key,(row,item))
    with concurrent.futures.ProcessPoolExecutor(max_workers=args.workers) as pool:
        report = list(pool.map(study,pairs.values()))
    args.out.write_text(json.dumps(dict(manifest=manifest["manifest_sha256"],records=report),
                                   indent=2,allow_nan=False)+"\n")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--workers",type=int,default=1)
    main(p.parse_args())
