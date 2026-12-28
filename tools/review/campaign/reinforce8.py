# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the production assistant and the same isolated editor as every other treatment.

The first available proposal follows the shipped order. The other arms are
for ablations. A missing proposal retains its own input without taking credit
for a successful edit. This runner never consults the withheld checker.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

from apply8 import prepare_native, submit
from fixtures8 import read, save, sha
from haslam.review.__main__ import inspect
from haslam.review.assist import intent, build, expand, preview
from haslam.review.dc import Snapshot
from haslam.review.guide import analyze
from haslam.review.summary import digest

COMPOSITES=("paired","balanced","reinforced")


def generate(key):
    folder=Path("starts")/key
    dest=folder/"combined"
    dest.mkdir(exist_ok=True)
    path=folder/"board.kicad_pcb"
    data=Path("data")/key.split("-")[0]
    loads=read(data/"loads.json")
    roles=read(data/"roles.json")
    checks=read(data/"checks.json")
    checks.update(compact_nets=roles["compact"],preserve_nets=roles["preserve_nets"])
    if sha(path)!=read(Path("starts.json"))[key]["board_sha256"]:
        raise ValueError("starting geometry changed")
    if (dest/"timing.json").is_file():
        report=read(dest/"report.json")
        if (report["loads_sha256"]!=digest(loads) or report["checks_sha256"]!=digest(checks)
                or report["board_sha256"]!=sha(path)):
            raise ValueError("stale input")
        return report
    t=perf_counter()
    snap=Snapshot(path)
    report=inspect(snap,loads,pitch=.5,sections=True,refine=True)
    t1=perf_counter()
    policy=intent(snap,loads,checks)
    report["guide"]=analyze(snap,report,compact=roles["compact"],fixed=roles["preserve_nets"])
    t2=perf_counter()
    report["checks_sha256"]=digest(checks)
    report["assist"]=build(snap,report,loads,policy,pitch=.5,loops=checks.get("loops"))
    t3=perf_counter()
    save(dest/"report.json",report)
    save(dest/"preview.json",preview(report,3))
    save(dest/"timing.json",dict(measure_s=t1-t,explain_s=t2-t1,assist_s=t3-t2))
    return report


def run(key):
    report=generate(key)
    dest=Path("starts")/key/"combined"
    timing=read(dest/"timing.json")
    variants=report["assist"]["variants"]
    by_kind={row["kind"]:expand(report,row["id"])["trial"] for row in variants}
    records={}
    top=next(iter(by_kind),None)
    for name in dict.fromkeys((*COMPOSITES,top)):
        if name not in by_kind:
            if name:
                records[name]=dict(branch="start",status="no_proposal")
            continue
        label=name if name in COMPOSITES else "fallback"
        edit=prepare_native(by_kind[name]["edit"])
        row=submit(key,label,edit,cost=timing)
        records[name]=dict(branch=label,status="attempted",clear=row.get("clear",False),
                           id=by_kind[name]["id"])
        print(key,name,label,row.get("editor_error",row.get("errors")),flush=True)
    records["default"]=dict(records[top],kind=top) if top else dict(branch="start",status="no_proposal")
    save(dest/"dispatch.json",records)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers",type=int,default=1)
    p.add_argument("--keys",nargs="+")
    args=p.parse_args()
    keys=[k for k,r in read(Path("starts.json")).items() if r.get("source") and (not args.keys or k in args.keys)]
    with ProcessPoolExecutor(args.workers) as pool:
        list(pool.map(run,keys))
