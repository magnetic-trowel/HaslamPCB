# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit R17 joins without changing mesh choice or scoring."""
from argparse import ArgumentParser
import csv
from pathlib import Path

from grade18 import HEADER, PLAN, paired
from grade_copper import BOARDS, register

lock=paired.lock
g=paired.gates12


def receipts(root, board):
    doc=g.readpacket(root/"judgments.json")
    heat=g.readpacket(root/"balance-split.json")
    if doc["fieldplan"]!=HEADER or lock.read(root/"binding.json")["fieldplan_sha256"]!=PLAN:
        raise ValueError("unknown field registration")
    signed={(r["seed"],r["arm"]):(r["files"][lock.PCB],q["job"])
            for r,q in g.frozen(root,root/"audit.json") if r["board"]==board}
    out={}
    for row in doc["records"]:
        if row["board"]!=board:
            continue
        k=(row["seed"],row["arm"])
        if k in out or signed.pop(k)!=(row["file_sha"],row["job"]):
            raise ValueError("changed grade identity")
        out[k]=row
    if signed:
        raise ValueError("missing registered slot")
    if heat["primary"]!=doc["manifest"] or doc["manifest"]!=lock.read(root/"manifest.json")["manifest_sha256"]:
        raise ValueError("unbound thermal sensitivity")
    return out


def cross(work,board,seal):
    src=register(work,board,seal)
    if not lock.read(src):
        return
    both=receipts(work/("both-"+board),board)
    edit=receipts(work/("edit-"+board),board)
    selected={(x["seed"],x["arm"]):x["sha256"] for x in lock.read(src)}
    if selected!={k:r["file_sha"] for k,r in edit.items() if k[1]!="human"}:
        raise ValueError("different copper slate")
    for (seed,arm),value in sorted(edit.items()):
        if arm not in ("human","fit","hybrid","capacity2"):
            continue
        parent=both[seed,arm]
        if any(parent[k]!=value[k] for k in ("board","file_sha","artifact_sha","case","strict")) or (
                arm=="human" and parent["submitted_human"]!=value["submitted_human"]):
            raise ValueError("different parent")
        a=parent["measurements"].get("paired",{})
        b=value["measurements"].get("paired",{})
        x=a.get("probe_mm")
        y=b.get("probe_mm")
        fv=parent.get("fv_mm")
        paired_grid=bool(x and x==y and len(x)>=2 and fv and fv==value["fv_mm"] and len(fv)>=2)
        common=sorted(set(a.get("axes",{}))&set(b.get("axes",{})))
        equal=bool(paired_grid and common and all(a["axes"][k]==b["axes"][k] for k in common))
        yield dict(board=board,seed=seed,arm=arm,pcb=value["file_sha"],artifact=value["artifact_sha"],
                   primary_job=parent["job"],edit_job=value["job"],primary_peec_mm=x,edit_peec_mm=y,
                   primary_fv_mm=fv,edit_fv_mm=value.get("fv_mm"),same_grid=paired_grid,
                   common_axes=len(common),same_common_intervals=equal,
                   same_electric=bool(paired_grid and a.get('electric') and a['electric']==b.get('electric')),
                   same_missing=a.get('missing')==b.get('missing'),
                   primary_complete=a.get("complete"),edit_complete=b.get("complete"))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("sha256")
    a=p.parse_args()
    record=a.work.parent/"copper/full/registration.json"
    if lock.sha(record)!=a.sha256:
        raise ValueError("unknown aggregate registration")
    seals=lock.read(record)
    results=[r for b in BOARDS for r in cross(a.work,b,seals[b+".registration.json"])]
    if not results:
        raise ValueError("no shared parents")
    with a.out.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    print(len(results),"joins,",sum(r["same_grid"] for r in results),"same grids,",
          sum(r["same_common_intervals"] for r in results),"same common intervals")
