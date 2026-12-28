# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply a deterministic proposal set or legalize a corresponding model request."""
import argparse
from concurrent.futures import ProcessPoolExecutor,as_completed
from pathlib import Path
import time
import traceback

from apply8 import ARMS,prepare,prepare_native,submit
from fixtures8 import read,save
from haslam.review.dc import Snapshot
from haslam.review.distribute import propose
from haslam.review.guide import centered
from haslam.review.refine import grow,project

GROWTH=("center2","center4","center8","joint")
KINDS=("distribution","follow","sided","redistribute","reverse","focused")
GUARD=("guarded","inside","spine")


def context(key):
    root=Path("starts")/key
    d=Path("data")/key.split("-")[0]
    s=Snapshot(root/"board.kicad_pcb")
    report=read(root/"report.json")
    roles=read(d/"roles.json")
    return s,report,dict(fixed=roles["preserve_nets"],compact=roles["compact"]),read(d/"loads.json")


def generate(key,group):
    t=time.perf_counter()
    s,report,policy,loads=context(key)
    if group=="distribution":
        r=propose(s,loads,limit=None,**policy)
    elif group=="protect":
        from haslam.review.guarded import propose as protected
        d=Path("data")/key.split("-")[0]
        checks=read(d/"checks.json")
        original=read(Path("starts")/key/"distribution-trials.json")
        if any(original[k]!=report[k] for k in ("board_sha256","loads_sha256","fill_inputs_sha256")):
            raise ValueError("unexpected trial source")
        r=protected(s,loads,loops=checks.get("loops"),trials=original["trials"],**policy)
    elif group=="widths":
        r={"trials":[dict(kind=f"center{n}",edit=dict(tracks=centered(s,report,scale=n,**policy)))
                     for n in (2,4,8)]}
        grown=grow(s,report,**policy)
        r["trials"].append(dict(kind="joint",edit=grown["alternative"],projection=grown))
    else:
        parent=Path("live")/key/group/"decision.json"
        original=read(parent)
        if "malformed" in original:
            r=dict(trials=[],unavailable="invalid original")
        else:
            decision=project(s,report,original,**policy)
            r=dict(trials=[dict(kind="guard-"+group,edit=decision["alternative"],projection=decision)])
    r["prepare_s"]=time.perf_counter()-t
    save(Path("starts")/key/(group+"-trials.json"),r)
    return r


def apply(key,group):
    prepare(key)
    location=Path("starts")/key/(group+"-trials.json")
    r=read(location) if location.exists() else generate(key,group)
    out={}
    for item in r["trials"]:
        label=item["kind"]
        edit=item["edit"] if "edit" in item else dict(geometry=item["geometry"])
        response=submit(key,label,prepare_native(edit),cost=dict(prepare_s=r["prepare_s"]))
        out[label]=response.get("editor_error",response.get("errors"))
    if group in ("distribution","widths","protect"):
        for missing in set({"distribution":KINDS,"protect":GUARD,"widths":GROWTH}[group])-out.keys():
            submit(key,missing,{},cost=dict(prepare_s=r["prepare_s"],unavailable="no generated variant"))
            out[missing]="unchanged"
    elif not r["trials"]:
        submit(key,"guard-"+group,{},cost=dict(prepare_s=r["prepare_s"],unavailable=r["unavailable"]))
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--groups",nargs="+",choices=("widths","distribution","protect",*ARMS),required=True)
    p.add_argument("--keys",nargs="+")
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--follow",action="store_true")
    a=p.parse_args()
    jobs=[(k,g) for g in a.groups for k,r in read(Path("starts.json")).items() if r.get("source")
          and (not a.keys or k in a.keys)]
    errors=[]
    with ProcessPoolExecutor(a.workers) as pool:
        active={}
        while jobs or active:
            for task in list(active):
                if task.done():
                    job=active.pop(task)
                    try:
                        print(*job,task.result(),flush=True)
                    except Exception:
                        print(*job,"ERROR",traceback.format_exc(),flush=True)
                        errors.append(job)
            for job in list(jobs):
                if len(active)>=a.workers:
                    break
                k,g=job
                if g in ARMS and not (Path("live")/k/g/"outcome.json").exists():
                    if a.follow:
                        continue
                else:
                    active[pool.submit(apply,k,g)]=job
                jobs.remove(job)
            if jobs or active:
                time.sleep(.5)
    if errors:
        raise SystemExit(str(errors))


if __name__=="__main__":
    main()
