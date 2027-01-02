# SPDX-License-Identifier: GPL-3.0-or-later
"""R16 secondary measurements and identity witnesses, never part of the primary score."""
import argparse
import csv
from pathlib import Path

from grade16 import paired, PLAN, HEADER
from grade_installed_run import PLAN2, HEADER2, BOARDS
import gates12 as g
import grade_fv_active
import layerproof12
import lock10 as lock


def save(rows,path):
    fields=list(dict.fromkeys(k for row in rows for k in row))
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(path.name,len(rows),lock.sha(path))


def identity(work,name):
    primary=work/name
    extra=work.parent/"installed"/name
    for folder,plan,header in ((primary,PLAN,HEADER),(extra,PLAN2,HEADER2)):
        native_only=folder==primary and name.startswith("edit-")
        if lock.sha(folder.parent/"plan/fieldplan.json")!=plan:
            raise ValueError("missing or changed study")
        if native_only:
            stage=lock.read(folder/"history/native/0000.json")
            if stage["manifest"]!=lock.read(folder/"manifest.json")["manifest_sha256"]:
                raise ValueError("native-only edit not sealed")
            continue
        if not (folder/"exported").exists():
            raise ValueError("missing full study")
        score=g.readpacket(folder/"judgments.json")
        if score["fieldplan"]!=header or score["manifest"]!=lock.read(folder/"manifest.json")["manifest_sha256"]:
            raise ValueError("unbound result")
    # Exactly the same set, even when the original had held layouts.
    if any(lock.sha(primary/k)!=lock.sha(extra/k) for k in ("audit.json","manifest.json")):
        raise ValueError("different registration")
    cache={}
    for row,item in g.frozen(primary,primary/"audit.json"):
        job=item["job"]
        if job not in cache:
            proof=layerproof12.proof(row,item,primary/job,g.pin(work/"plan")["native"])
            a=g.readpacket(primary/job/"native.json")
            b=g.readpacket(extra/job/"native.json")
            for packet,folder in [(a,primary),(b,extra)]:
                if packet["job"]!=job or packet["code"]!=lock.read(folder.parent/"plan/fieldplan.json")["native"]:
                    raise ValueError("wrong program")
            x,y=a["result"],b["result"]
            for key in ("geometry","rules","changed_fill_mm2","submitted_clean","refill_clean","nets"):
                if x[key]!=y[key]:
                    raise ValueError("different physical checks: "+key)
            if not x["strict"] and y["strict"] and not (proof and proof["only_gap"]):
                raise ValueError("missing independent installed-layer proof")
            if x["strict"] and not y["strict"]:
                raise ValueError("identity regression")
            cache[job]=dict(raw=x["strict"],installed=y["strict"],
                checked=bool(proof),equivalent=bool(proof and proof["physical_match"]),
                only_issue=bool(proof and proof["only_gap"]),
                source_touched=proof["witnesses"]["source"]["touched"] if proof else 0,
                primary_receipt=a.get("sha256") or lock.sha(primary/job/"native.json"),
                diagnostic_receipt=b.get("sha256") or lock.sha(extra/job/"native.json"))
        yield dict(study=name,board=row["board"],seed=row["seed"],arm=row["arm"],job=job,
                   sha256=row["files"][lock.PCB],**cache[job])


def active(work,name):
    root=work/name
    if not (root/"exported").exists():
        raise ValueError("grade not complete")
    grade_fv_active.study(root,work/"plan","sampler")
    for row,item in g.frozen(root,root/"audit.json"):
        job=item["job"]
        path=root/job/"fv-active.json"
        native=g.readpacket(root/job/"native.json")["result"]
        if not (native["submitted_clean"] if row["arm"]=="human" else native["strict"]):
            continue
        packet=g.readpacket(path)
        if (packet["binding"]["job"]!=job or packet["binding"]["fieldplan"]!=PLAN or
                packet["dc"]["pitches_mm"]!=[.15,.125]):
            raise ValueError("invalid FV replay")
        label=dict(study=name,board=row["board"],seed=row["seed"],arm=row["arm"],job=job,
                   sha256=row["files"][lock.PCB],complete=packet["dc"]["complete"],packet=lock.sha(path))
        if not label["complete"]:
            yield label
            continue
        axes=packet["axes"]
        label.update(max_kcl=axes["max_kcl"],max_energy=axes["max_energy"])
        measures={key:axes[key] for key in ("dc_W","max_drop_V")}
        for group in ("rail_W","sense_V"):
            for terminal,methods in axes[group].items():
                measures[group+"/"+terminal]=methods
        for key,methods in measures.items():
            for method,interval in methods.items():
                yield dict(**label,key=key,method=method,**interval)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("kind",choices=("both","independent","edit"))
    p.add_argument("board",choices=("sampler",*BOARDS))
    a=p.parse_args()
    if lock.digest(g.pin(a.work/"plan"))!=HEADER:
        raise ValueError("changed reference")
    name=a.kind+"-"+a.board
    if a.board=="sampler":
        rows=list(active(a.work,name))
        if not rows or any(r["study"]!=name or r["board"]!=a.board for r in rows):
            raise ValueError("unbound summary row")
        save(rows,a.out/name/"fv-active.csv")
    else:
        save(list(identity(a.work,name)),a.out/"installed"/name/"identity.csv")
