# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplemental replay of the original R20 control on private copies.

Bind the exact dry route and distinguish byte identity from fresh object
identifiers. An ID-only difference still gets its own native refill. Require
actual geometry equality before applying the same reference observations.
"""
from argparse import ArgumentParser
import csv
import re
from pathlib import Path

from copper21 import (BOARDS, CONTROL, PARENTS, SEEDS, TREATMENT, bundle, check, copy_verified,
                      digest, identity, native, read, save, stamp, verify_plan)
from copper_parity21 import records

UUID = re.compile(rb'^(\s*\(uuid\s+")([0-9a-fA-F-]{36})("\)\s*)$')


def unique_ids(parent, left, right):
    """Return only a count of new, unreferenced, one-to-one object IDs."""
    changed = []
    for a,b in zip(left.splitlines(keepends=True),right.splitlines(keepends=True),strict=True):
        if a == b:
            continue
        x,y = UUID.fullmatch(a), UUID.fullmatch(b)
        check(x and y and x[1]==y[1] and x[3]==y[3], "difference outside a new object ID")
        changed.extend([x[2],y[2]])
    check(len(set(changed))==len(changed), "reused object ID")
    check(all(uid not in parent and left.count(uid)+right.count(uid)==1 for uid in changed),
          "referenced or pre-existing identifier")
    return len(changed)//2


def replay(root,board,seed,arm,cad):
    from haslam_review.review import realization
    from haslam_review.review.dc import Snapshot
    key=Path(f"{board}-{seed}")/arm
    folder=root/"copper"
    baseline=folder/"control"/key
    fresh=folder/"jobs"/key
    parent, *trials = read(fresh/"selected.json")
    results=[]
    for match in records(root,board,seed,arm):
        item,=[t for t in trials if t["role"]==match["role"]]
        row=dict(match, R20_wheel=CONTROL, R21_wheel=TREATMENT)
        results.append(row)
        if match["status"]!="same":
            continue
        role=item["role"]
        old=baseline/"batch"/role
        dry=fresh/"repeat"/role
        slots=[d/"board.kicad_pcb" for d in (old,dry)]
        a,b=slots
        old_job=read(old/"receipt.json")
        check(digest(old_job["routes"])==match["R20_routes"]==match["R21_routes"]==item["route_sha256"]
              and stamp(b)==item["staged_sha256"] and old_job["parent_sha256"]==parent["sha256"],
              "different proposed copper")
        count=unique_ids((fresh/"board.kicad_pcb").read_bytes(),a.read_bytes(),b.read_bytes())
        check(bundle(a)=={**bundle(b),".kicad_pcb":stamp(a)}, "different project files")
        dest=folder/"parity-refill"/key/role
        dest.mkdir(parents=True,exist_ok=True)
        for name,h in old_job["files"].items():
            check(stamp(old/name)==h,"changed old proposal")
            if name=="board.kicad_pcb" and (dest/"dry.kicad_pcb").is_file():
                check(stamp(dest/"dry.kicad_pcb")==h,"different replay source")
            else:
                copy_verified(old/name,dest/name)
        copy_verified(old/"receipt.json",dest/"receipt.json")
        if not cad:
            check((dest/"drc.json").is_file(),"native checks required first")
        reports=native(dest,cad)
        check(all(reports[k]["holds"]==item["native"][k]["holds"] for k in ("refill","drc")),
              "different native decisions")
        saved=dest/"board.kicad_pcb"
        after=fresh/"batch"/role/"board.kicad_pcb"
        check(stamp(after)==item["sha256"],"different graded material")
        current=item.get("physical_sha256") or identity(after)
        actual=identity(saved)
        check(actual==current, "actual legacy refill differs from submitted copper")
        loaded=Snapshot(saved)
        realization.require(loaded.board, old_job["routes"])
        check(realization.placement(loaded.board)==old_job["context"]["placement_sha256"],
              "legacy edit changed placement")
        row.update(identifier_changes=count, R20_dry=stamp(a), R21_dry=stamp(b),
                   R20_saved=stamp(saved), R21_saved=stamp(after), R20_physical=actual, R21_physical=current,
                   R20_drc=reports["drc"]["sha256"],R20_refill=reports["refill"]["sha256"],
                   native_hold=bool(reports["drc"]["holds"] or reports["refill"]["holds"]))
    return results


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("--cad",type=Path,help="same KiCad CLI as the primary stage")
    p.add_argument("--out",type=Path,help="write a new CSV only after every replay")
    args=p.parse_args()
    root=args.root.resolve()
    verify_plan(root)
    rows=[]
    for board in BOARDS:
        for seed in SEEDS:
            for arm in PARENTS:
                key=Path(f"{board}-{seed}")/arm
                ledger=root/"copper/parity-refill"/key/"evidence.json"
                if not (root/"copper/control"/key/"parity.json").is_file() and not args.out:
                    continue
                if ledger.is_file() and not args.out:
                    continue
                items=replay(root,board,seed,arm,args.cad.resolve() if args.cad else None)
                ledger.parent.mkdir(parents=True,exist_ok=True)
                save(ledger,items)
                print(key,[r["status"] for r in items],flush=True)
                rows.extend(items)
    if args.out:
        with args.out.open("x",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)),lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
