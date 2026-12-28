# SPDX-License-Identifier: GPL-3.0-or-later
"""Check projection again against the version in the distribution wheel.

Even a one-unit CAD coordinate change requires a new realization. Reuse
observations only for identical requests on the unchanged parent.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter

from apply8 import prepare_native, submit
from fixtures8 import read, save
from haslam.review.assist import build, intent
from haslam.review.dc import Snapshot
from haslam.review.summary import digest

PAIRS={"fit":"ordinary","fit-flux":"flux","fit-tested":"tested"}


def prepare(key):
    folder=Path("starts")/key
    data=Path("data")/key.split("-")[0]
    dest=folder/"fitted"
    dest.mkdir(exist_ok=True)
    loads=read(data/"loads.json")
    roles=read(data/"roles.json")
    checks=read(data/"checks.json")
    checks.update(compact_nets=roles["compact"],preserve_nets=roles["preserve_nets"])
    report=read(folder/"corrected"/"report.json")
    snapshot=Snapshot(folder/"board.kicad_pcb")
    policy=intent(snapshot,loads,checks)
    rows={}
    for kind,source in PAIRS.items():
        directory=Path("live")/key
        request=read(directory/source/"decision.json")
        old=directory/("guard-"+source)/"decision.json"
        start=perf_counter()
        proposal=None if "malformed" in request else build(
            snapshot,report,loads,policy,pitch=.5,automatic=False,edit=request)
        elapsed=perf_counter()-start
        row=rows[kind]=dict(source=source,projection_s=elapsed)
        if not proposal or not proposal["variants"]:
            row.update(status="no_proposal",branch="start")
            continue
        edit=prepare_native(proposal["variants"][0]["edit"])
        if old.is_file() and digest(edit)==digest(read(old)):
            row.update(status="same",branch=old.parent.name)
        elif digest(edit)==digest({k:v for k,v in request.items() if k!="why"}):
            row.update(status="unchanged",branch=source)
        else:
            row.update(status="new",branch=kind,edit=edit)
        row.update(changes=len(proposal["projection"]["changes"]))
    save(dest/"dispatch.json",rows)
    return rows


def apply(key):
    rows=prepare(key)
    for kind,row in rows.items():
        if row["status"]!="new":
            print(key,kind,row["status"],row["branch"],flush=True)
            continue
        cost=read(Path("live")/key/row["source"]/"outcome.json")["cost"]
        response=submit(key,kind,row["edit"],cost=dict(cost,projection_s=row["projection_s"]))
        print(key,kind,row["status"],response.get("editor_error",response.get("errors")),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--workers",type=int,default=1)
    args=p.parse_args()
    keys=[k for k,r in read(Path("starts.json")).items() if r.get("source")]
    with ProcessPoolExecutor(args.workers) as pool:
        list(pool.map(apply,keys))
