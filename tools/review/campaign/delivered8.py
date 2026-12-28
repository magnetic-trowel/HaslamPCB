# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve shipped proposals against independent frozen edit receipts.

Only reuse exact same-parent requests. Neither feasibility nor an electrical
score influences which cached branch to use. New edits are fully realized.
"""
import argparse
from pathlib import Path

from apply8 import prepare_native, submit
from fixtures8 import read, save, sha

LABELS=("projected","auto","balanced","distribution","joint","guarded","reinforced")


def find(key,runtime):
    path=runtime/key
    run=read(path/"run.json")
    report=read(path/"request.json")
    base=Path("starts")/key
    if run["board_sha256"]!=sha(base/"board.kicad_pcb") or run["board_sha256"]!=report["board_sha256"]:
        raise ValueError("wrong parent in runtime")
    by_kind={x["kind"]:x for x in report["assist"]["variants"]}
    for option in ("projected","auto"):
        if run.get(option):
            match=by_kind[run[option]["kind"]]
            if run[option]["id"]!=match["id"]:
                raise ValueError("trial identity changed")
            if option=="auto":
                by_kind[option]=match
    records={}
    resolved={}
    for label in LABELS:
        row=by_kind.get(label)
        if not row:
            records[label]=dict(branch="start",status="no_proposal")
            continue
        kind=row["kind"]
        request=prepare_native(row["edit"])
        # The default is often also available by name. Stage it once.
        if row["id"] in resolved:
            branch,prior=resolved[row["id"]]
            if prior!=request:
                raise ValueError("inconsistent variant identity")
            records[label]=dict(id=row["id"],kind=kind,branch=branch,status="shared")
            continue
        options=(["fit","guard-ordinary"] if kind=="projected" else ["v2"+kind,kind,"fallback"])
        dest="shipped-"+label
        old=None
        for name in options:
            folder=Path("live")/key/name
            if (folder/"outcome.json").exists() and read(folder/"decision.json")==request:
                if read(folder/"outcome.json")["parent"]!="start" or sha(folder/"input"/"board.kicad_pcb")!=run["board_sha256"]:
                    raise ValueError("changed branch root")
                old=name
                break
        records[label]=dict(id=row["id"],kind=kind,branch=old or dest,status="same" if old else "new")
        resolved[row["id"]]=(old or dest,request)
        if not old:
            records[label]["edit"]=request
    return records


def check(key,runtime):
    records=find(key,runtime)
    dest=Path("starts")/key/"shipped"
    dest.mkdir(exist_ok=True)
    if (dest/"dispatch.json").exists() and read(dest/"dispatch.json")!=records:
        raise ValueError("use a new directory for changed trials")
    save(dest/"dispatch.json",records)
    changes=[]
    for label,item in records.items():
        if item["status"]!="new":
            continue
        row=submit(key,item["branch"],item["edit"])
        changes.append((label,row.get("editor_error",row.get("errors"))))
    print(key,changes,flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("runtime",type=Path)
    p.add_argument("--keys",nargs="+")
    args=p.parse_args()
    for key,data in read(Path("starts.json")).items():
        if data.get("source") and (not args.keys or key in args.keys):
            check(key,args.runtime)
