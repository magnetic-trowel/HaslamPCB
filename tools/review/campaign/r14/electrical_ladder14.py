# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic resolution sweep using the unmodified installed portable package.

Take the automatic pitch, the half and quarter steps, and intermediate
quarter-octaves. A numerical hold remains missing on that net. This script
does not interpolate it, modify the engine budget, or rank boards.
"""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
from time import perf_counter,process_time
import resource


def read(p):
    return json.loads(p.read_bytes())


def inputs(study,board,arm,seed):
    report=read(study/"judgments.json")
    identity=report.pop("sha256")
    if sha256(json.dumps(report,sort_keys=True,separators=(",",":")).encode()).hexdigest()!=identity:
        raise ValueError("different study")
    wanted=(board,arm,seed)
    def matches(x):
        return (x["board"],x["arm"],x["seed"])==wanted
    rec,=[r for r in report["records"] if matches(r)]
    if not (rec["strict"] or arm=="human" and rec["submitted_clean"]):
        raise ValueError("unverified drawing")
    row,meta=next((a,b) for a,b in zip(read(study/"audit.json"),
                read(study/"manifest.json")["rows"],strict=True) if matches(a) and matches(b))
    pcb=Path(row["file"])
    loads=Path(row["data"])/"loads.json"
    if (sha256(pcb.read_bytes()).hexdigest()!=rec["file_sha"] or
            sha256(loads.read_bytes()).hexdigest()!=meta["lock"]["fixture"]["loads.json"]):
        raise ValueError("input mismatch")
    return pcb,read(loads),rec


def run(study,board,arm,seed,out):
    from haslam_review.review import __version__
    from haslam_review.review.dc import Snapshot,pitch_plan
    pcb,loads,r=inputs(study,board,arm,seed)
    s=Snapshot(pcb)
    base=pitch_plan(s,heat=True)["first_mm"]
    steps=[]
    meshes={k:set() for k in loads}
    for i in range(9):
        pitch=base*(2.**(-i/4))
        for net,flow in sorted(loads.items()):
            wall,cpu=perf_counter(),process_time()
            reply=s.solve(net,flow,pitch=pitch)
            row=dict(version=__version__,board=board,arm=arm,seed=seed,strict=r["strict"],
                     pcb_sha256=r["file_sha"],net=net,level=i,pitch_mm=pitch,
                     cpu_s=process_time()-cpu,wall_s=perf_counter()-wall,
                     peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
            if "error" in reply:
                row.update(status="held",reason=reply["error"])
            else:
                if not all(math.isfinite(reply[k]) and reply[k]>=0 for k in ("loss_W","drop_V")):
                    raise ValueError("bad field reading")
                h=reply["mesh_sha256"]
                row["status"]="repeated" if h in meshes[net] else "distinct"
                meshes[net].add(h)
                row.update({k:reply[k] for k in ("nodes","mesh_sha256","sample_count",
                                                 "loss_W","drop_V","j_eff_A_mm2")})
            steps.append(row)
        print(i,round(pitch,5),[(v["net"],v["status"],round(1.e6*v["loss_W"],4) if "loss_W" in v else None)
                               for v in steps[-len(loads):]],flush=True)
    if sha256(pcb.read_bytes()).hexdigest()!=r["file_sha"]:
        raise ValueError("changed during sweep")
    with out.open("x",newline="") as f:
        w=csv.DictWriter(f,list(dict.fromkeys(k for v in steps for k in v)),lineterminator="\n")
        w.writeheader()
        w.writerows(steps)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("study",type=Path)
    parser.add_argument("board")
    parser.add_argument("arm")
    parser.add_argument("seed",type=int)
    parser.add_argument("out",type=Path)
    run(**vars(parser.parse_args()))
