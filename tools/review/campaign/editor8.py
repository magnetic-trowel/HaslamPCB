# SPDX-License-Identifier: GPL-3.0-or-later
"""Record reviewer-only measurements before any hidden reference is consulted."""
import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from time import perf_counter

from fixtures8 import read, save, sha
from haslam.review.dc import Snapshot
from haslam.review.trade import measure,record
from haslam.review import __version__ as reviewer_version
from haslam.review.summary import digest


def mounting_faces(snapshot, checks):
    """Explicit fixture assumption for PTH terminals. No change to the hidden checker."""
    faces={}
    used={terminal for request in checks.get("loops",{}).values() for name in ("drive","receiver")
          for leg in request.get(name,[]) for terminal in leg[1:]}
    for part in snapshot.board.footprints:
        for pad in part.pads:
            if pad.kind=="thru_hole" and len(set(pad.layers)&snapshot.z.keys())>1:
                name=part.ref+"."+pad.number
                if name in used:
                    faces.setdefault(name,[]).append(part.side+".Cu")
    for request in checks.get("loops",{}).values():
        # Leave any ambiguous pin unresolved for the reviewer. Multiple
        # shield tabs elsewhere on the board do not affect this loop.
        choices={k:faces[k][0] for name in ("drive","receiver") for leg in request.get(name,[])
                 for k in leg[1:] if k in faces and len(faces[k])==1
                 and k not in request.get("contact_layers",{})}
        if choices:
            request.setdefault("contact_layers",{}).update(choices)


def evaluate(job,*,output=None):
    key,arm,contacts=job
    data=Path("data")/key.split("-")[0]
    loads=read(data/"loads.json")
    checks=read(data/"checks.json")
    roles=read(data/"roles.json")
    checks.update(compact_nets=roles["compact"])
    if roles["preserve_nets"]:
        checks.update(preserve_nets=roles["preserve_nets"])
    if contacts:
        mounting_faces(Snapshot(Path("starts")/key/"board.kicad_pcb"),checks)
    d=(output or Path("assessed" if contacts else "desk"))/key
    d.mkdir(exist_ok=True,parents=True)
    target=d/(arm+".json")
    live=Path("live")/key/arm
    if arm=="start":
        path=Path("starts")/key/"board.kicad_pcb"
        fingerprint=read(Path("starts.json"))[key]["board_sha256"]
    else:
        path=live/"board.kicad_pcb"
        outcome=read(live/"outcome.json")
        if not outcome.get("clear"):
            save(target,dict(arm=arm,key=key,editor_issue=outcome.get("editor_error",outcome.get("errors"))))
            return "failed"
        fingerprint=outcome["board_sha256"]
    if sha(path)!=fingerprint:
        raise ValueError("changed candidate")
    stamp=digest(["protected-geometry/4",reviewer_version,fingerprint,checks,loads,{s:sha(path.with_suffix(s))
                  for s in (".kicad_dru",".kicad_pro") if path.with_suffix(s).exists()}])
    if target.exists() and read(target).get("stamp")==stamp:
        return "cached"
    t=perf_counter()
    s=Snapshot(path)
    r=measure(s,loads,checks,.5)
    row=record(r)
    if row["board_sha256"]!=fingerprint:
        raise ValueError("changed input during measurement")
    info=dict(key=key,arm=arm,stamp=stamp,solver_version=reviewer_version,record=row,elapsed_s=perf_counter()-t,
              checks=checks,
              land_risk=[{"ref":p["ref"],"exits":[v["exits_mm"][0] for v in p["pads"]],
                          "abs_K":p["entry_reflow"]["worst_abs_dt"],"warning":bool(p["why"])}
                         for p in r["lands"]["rows"]],
              loads={n:{"coarse":p.get("loss_W"),"fine":p.get("refinement",{}).get("loss_W"),
                        "nodes":p.get("nodes"),"refined_nodes":p.get("refinement",{}).get("nodes"),
                        "error":p.get("error") or p.get("refinement",{}).get("error")}
                     for n,p in r["results"].items()})
    save(target,info)
    return ("+".join(row["issues"]) or "screen")+" %.2fs"%info["elapsed_s"]


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--arms",nargs="+")
    p.add_argument("--keys",nargs="+")
    p.add_argument("--mounting-faces",action="store_true")
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    jobs=[]
    for key,r in read(Path("starts.json")).items():
        if r.get("source") and (not a.keys or key in a.keys):
            arms=["start"]+[f.parent.name for f in sorted((Path("live")/key).glob("*/outcome.json"))]
            jobs.extend((key,arm,a.mounting_faces) for arm in arms if not a.arms or arm in a.arms)
    failed=[]
    with ProcessPoolExecutor(a.workers) as pool:
        active={pool.submit(evaluate,j,output=a.output):j for j in jobs}
        for f in as_completed(active):
            try:
                result=f.result()
                if result!="cached":
                    print(*active[f],result,flush=True)
            except Exception as exc:
                print(*active[f],"ERROR",repr(exc),flush=True)
                failed.append(active[f])
    if failed:
        raise SystemExit(str(failed))
