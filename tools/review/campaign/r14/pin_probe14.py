# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-campaign sensitivity on already sealed boards using the isolated R14 wheel."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import resource
import time


def read(path):
    return json.loads(path.read_bytes())


def digest(value):
    return hashlib.sha256(value).hexdigest()


def verify(files):
    if any(digest(p.read_bytes())!=h for p,h in files.items()):
        raise ValueError("changed enrollment, loads or saved copper")


def run(root, out):
    from haslam_review.review import __version__, heat, heat_sharing
    from haslam_review.review.dc import Snapshot
    if __version__ != "0.12.2":
        raise ValueError("unexpected study version")
    signed = read(root / "judgments.json")
    stamp = signed.pop("sha256")
    if digest(json.dumps(signed,sort_keys=True,allow_nan=False,separators=(",",":")).encode()) != stamp:
        raise ValueError("changed judgments")
    native = {(r["board"],r["seed"],r["arm"],r["job"]):r for r in signed["records"]}
    if len(native)!=len(signed["records"]):
        raise ValueError("duplicate entry")
    manifest = read(root / "manifest.json")
    target = out / root.name
    target.mkdir(parents=True,exist_ok=True)
    seen = set()
    for row, item in zip(read(root / "audit.json"),manifest["rows"],strict=True):
        board,seed,arm,job = (item[k] for k in ("board","seed","arm","job"))
        r = native.pop((board,seed,arm,job))
        if not (r["strict"] or arm=="human" and r["mechanical"] and r["submitted_clean"]):
            continue
        pcb = Path(row["file"])
        data = Path(row["data"])
        source = item["lock"]
        files = {pcb:r["file_sha"],**{data/k:source["fixture"][k] for k in ("loads.json","thermal.json")}}
        if (row["files"]!=source["files"] or row["files"][".kicad_pcb"]!=files[pcb] or
                (row["board"],row["arm"],row["seed"])!=(board,arm,seed)):
            raise ValueError("unmatched input")
        verify(files)
        key = r["artifact_sha"]
        if key in seen:
            continue
        seen.add(key)
        path = target / (key+".json")
        base = dict(board=board, artifact=key, study=root.name, report=stamp, version=__version__)
        if path.is_file():
            saved = read(path)
            if any(saved[k]!=v for k,v in base.items()):
                raise ValueError("stale sensitivity")
            continue
        start,cpu = time.perf_counter(), time.process_time()
        cooling = read(data/"thermal.json")
        if "pin_sharing" in cooling:
            raise ValueError("already using sensitivity")
        loads = {k:dict(injection_A=v) for k,v in read(data/"loads.json").items()}
        snap = Snapshot(pcb)
        row = heat.analyze(snap,dict(cooling,pin_sharing="area_and_equal"),loads,{},.25,True)
        verify(files)
        base.update(wall_s=time.perf_counter()-start, cpu_s=time.process_time()-cpu,
                    max_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        intervals, axes, issues = {}, {}, []
        heat.record(row,axes,issues,[])
        if row.get("error"):
            issues.append(row["error"])
        if not issues:
            levels = row, row["refinement"]
            heat_sharing.enclose(levels,intervals,issues)
            if not issues:
                base["area_K"]=[r["peak_rise_K"] for r in levels]
                base["equal_pin_K"] = intervals.get("board_rise_K",[])
                if "through_contacts" in cooling:
                    raise ValueError("unexpected plated hypothesis")
                base["steps_mm"]=[r["thermal_grid"]["step_mm"] for r in levels]
                base["meshes"]=[r["mesh_sha256"] for r in levels]
                base["fine_nodes"]=levels[1]["nodes"]
                base["max_defect"] = max(max(s["balance"],s["residual"]) for r in levels
                                         for s in (r,r["pin_sharing"].get("equal",r)))
                if (not math.isfinite(base["max_defect"]) or base["max_defect"]>1.e-6 or
                        len(set(base["meshes"]))!=2):
                    raise ValueError("unsupported result")
        base["issues"]=issues
        with path.open("x") as f:
            json.dump(base,f,allow_nan=False,sort_keys=True)
        print(root.name,key[:9],round(base["cpu_s"],2),issues or "supported",flush=True)
    if native:
        raise ValueError("unmatched judgments")


if __name__=="__main__":
    p = argparse.ArgumentParser()
    p.add_argument("dest",type=Path)
    p.add_argument("studies",type=Path,nargs="+")
    a = p.parse_args()
    for study in a.studies:
        run(study, a.dest)
