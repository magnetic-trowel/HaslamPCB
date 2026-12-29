# SPDX-License-Identifier: GPL-3.0-or-later
"""Secondary electrical comparison on original copper, never an acceptance result."""
from argparse import ArgumentParser
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

import conditional10
import lock10 as lock
import run10


def submitted(primary,rec):
    import native10
    key=rec["job"]
    home=primary/key
    n=run10.read_cached(home,run10.fingerprint("native"),key,"native")
    if not n["submitted_clean"]:
        raise ValueError("not clean as submitted")
    ref,_,_=run10.native_sources(home,n)
    src=ref.with_name("candidate"+lock.PCB)
    if lock.sha(src)!=rec["lock"]["files"][lock.PCB]:
        raise ValueError("candidate changed")
    snapshot=lock.read(src.parent/"islands.json")[0]
    return (src,native10.load(src),native10.saved_copper(snapshot)[0]),n


def trial(params):
    primary,out,rec,src,pitches=params
    run10.independent()
    from verify import plain
    import fields10
    t=perf_counter()
    key=rec["job"]
    if lock.bind(src)!=rec:
        raise ValueError("changed assay")
    inputs,native=submitted(primary,rec)
    dest=out/(key+".json")
    if not pitches:
        pitches=fields10.common_pitches({key:inputs})["pitches_mm"]
    info=dict(job=key,case=rec["case"],pitches=pitches,primary_credit=False,
              issues=native["issues"],refill_clean=native["refill_clean"],
              code=run10.fingerprint("field"),board=rec["board"])
    if len(pitches)<2 or any(fields10.preflight(*inputs,p) for p in pitches):
        sample=dict(unsupported="no pair of topology-preserving field grids")
    else:
        sample=plain(conditional10.experiment(*inputs,Path(src["data"]),pitches))
    if lock.bind(src)!=rec:
        raise ValueError("changed assay")
    info.update(sample,seconds=perf_counter()-t)
    lock.write(dest,dict(info,sha256=lock.digest(info)))
    print(rec["board"],pitches,"measured" if "axes" in sample else "withheld",round(info["seconds"],2),flush=True)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("root","source","destination"):
        p.add_argument(k,type=Path)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--sha256",required=True)
    p.add_argument("--matched",action="store_true")
    p.add_argument("--arm",default="human")
    a=p.parse_args()
    run10.independent()
    if lock.sha(a.source)!=a.sha256:
        raise ValueError("wrong campaign")
    rows=lock.read(a.source)
    m=lock.seal(rows)
    if m!=lock.read(a.root/"manifest.json"):
        raise ValueError("unexpected manifest")
    jobs={}
    for s,r in zip(rows,m["rows"],strict=True):
        if r["chosen"] and r["arm"]==a.arm:
            pitches=lock.read(a.root/"grids.json")[r["case"]]["pitches_mm"] if a.matched else []
            jobs[r["job"]]=(a.root,a.destination,r,s,pitches)
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        list(pool.map(trial,jobs.values()))
    if lock.seal(rows)!=m:
        raise ValueError("changed fixture")
