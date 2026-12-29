# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the first post-diagnostic edit at a common opportunity count."""
from concurrent.futures import ProcessPoolExecutor
import argparse
from pathlib import Path

from experiment9 import PCB, checked, files, read, sha, save
from fidelity import admission9
from haslam.review.dc import Snapshot
from haslam.review.trade import measure, record


def compare(root, folder, key, cache):
    base,meta=checked(root,key)
    cache.mkdir(parents=True)
    rows,ledger={},[]
    outcomes={}
    for method,where in (("native",root/"retry"/key/"2"),("measured",folder/"measured"/key),
                         ("strategy",folder/"strategy"/key)):
        info=read(where/"outcome.json")
        saved = info["selected"]=="candidate"
        if saved:
            if files(where/PCB) != info["files"] or not info["native"]["clear"]:
                raise ValueError("stale or rejected edit")
            edit=read(where/"request.json")
            saved=admission9.check(base,meta,where,info,edit,record=True)
            save(cache/(method+"-match.json"),info["fidelity"])
            if saved:
                admission9.ordinary(base,meta,where,info,{})
        outcomes[method] = dict(status=info["status"],usage=info["usage"],seconds=info["wall_s"])
        rows[method]=(where if saved else base,where/"request.json" if saved else None,False,saved)
    work=folder/key
    info=read(work/"receipt.json")
    host=read(work/"trials/result.json")
    input_pcb=base/PCB
    if info["checksums"]["review.out"]!=sha(work/"review.out"):
        raise ValueError("invalid assistance data")
    choices={x["id"]:x for x in read(work/"review.out")["assist"]["variants"]}
    for attempt,label in enumerate(("projected","first_auto","second_auto"),1):
        name=f"trial-{attempt:02d}"
        if name not in host["rows"]:
            continue
        result=host["rows"][name]
        variant=choices[result["id"]]
        dst=work/"trials"/name
        outcomes[label]=dict(kind=variant["kind"],status=result["status"])
        ok=False
        path=None
        if name in host["boards"]:
            context=dict(files=files(dst/PCB))
            path=cache/(label+"-edit.json")
            save(path,variant["edit"])
            ok=admission9.check(base,meta,dst,context,variant["edit"],record=True,assisted=True)
            save(cache/(label+"-match.json"),context)
        rows[label]=(dst if ok else base,path if ok else None,True,ok)
    for method,(src,edit,assisted,edited) in rows.items():
        path=src/PCB
        event=dict(board=meta["board"],seed=meta["seed"],data=meta["data"],stage="edit",
                   id=method,arm=method,chosen=True,assisted=assisted,edited=edited,
                   file=str(path),files=files(path),pcb_sha256=sha(path),before=str(input_pcb))
        if edit is None:
            if files(path) != meta["files"]:
                raise ValueError("changed fallback")
            edit=cache/(method+"-retained.json")
            save(edit,{})
        event["edit"]=str(edit)
        ledger.append(event)
    return ledger,outcomes


def probe(task):
    path,base,out,pitch = task
    rec=record(measure(Snapshot(path),read(base/"loads.json"),read(base/"r9.json"),pitch))
    save(out,rec)
    return rec


def run(root, folder, out, workers, pitch):
    out.mkdir(parents=True)
    tasks,events,attempts={},[],{}
    for key in sorted(x.name for x in (folder/"strategy").iterdir()):
        rows,attempts[key]=compare(root,folder,key,out/key)
        events.extend(rows)
        for row in rows:
            code=row["pcb_sha256"]
            tasks[code]=(Path(row["file"]),root/"starts"/key,out/(code+".json"),pitch)
    save(out/"audit.json",events)
    save(out/"counts.json",attempts)
    print(len(events),len(tasks),sha(out/"audit.json"),flush=True)
    with ProcessPoolExecutor(workers) as pool:
        records=dict(zip(tasks,pool.map(probe,tasks.values())))
    table={}
    for v in events:
        code=v["pcb_sha256"]
        r=records[code]
        table.setdefault(f'{v["board"]}-{v["seed"]}',{})[v["arm"]]=dict(
            saved=v["edited"],issues=r["issues"],samples=r["samples"],file_sha256=code)
    save(out/"table.json",table)
    for key,rows in table.items():
        print(key,{k:round(row["samples"]["layout_W"][-1]*1000,5) if "layout_W" in row["samples"]
                   else row["issues"][:1] for k,row in rows.items()},flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("folder",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--pitch",type=float,default=.5)
    a=p.parse_args()
    run(a.root.resolve(),a.folder.resolve(),a.out.resolve(),a.workers,a.pitch)
