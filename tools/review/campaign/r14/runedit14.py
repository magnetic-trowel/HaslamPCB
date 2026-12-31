# SPDX-License-Identifier: GPL-3.0-or-later
"""Choose a parent before edit sessions. Use native qualification only, never physical scores."""
from argparse import ArgumentParser
import csv
import json
import os
from pathlib import Path
import shutil

from compare12 import send_second
from experiment9 import files, read, save, sha
from replay12 import step
from routed12 import checked, prepare, PCB
from runoffers13 import capture

ORDER = ("raw","retry","fit","hybrid","capacity","capacity2")


def human(grade, name):
    refs = [j for j in read(grade/"human/audit.json") if j["board"]==name]
    if not refs or len({j["files"][".kicad_pcb"] for j in refs})!=1:
        raise ValueError("missing or ambiguous reference")
    ref = min(refs,key=lambda j:j["seed"])
    h = ref["files"][".kicad_pcb"]
    chosen = [m for m in read(grade/"human/manifest.json")["rows"] if m["board"]==name]
    if len(chosen)!=len(refs) or any(m["lock"]["files"]!=ref["files"] for m in chosen):
        raise ValueError("changed human audit")
    eligible = [read(grade/"human"/key/"native.json")["result"]["strict"]
                for key in sorted({m["job"] for m in chosen})]
    if len(eligible)!=1:
        raise ValueError("missing or ambiguous native audit")
    if eligible[0]:
        return Path(ref["file"]),ref["seed"],"human",h
    return None


def choose(root, grade, name):
    with (grade/"gates.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["board"]==name]
    sources = [j for j in read(root/"selection/public.json") if j["name"]==name]
    source, = sources
    for seed in sorted(source["seeds"]):
        for arm in ORDER:
            folder = root/"runs"/f"{name}-{seed}"/arm
            if folder.with_suffix(".skip").exists():
                continue
            if not (folder/"result.json").is_file():
                return "pending"
            result = read(folder/"result.json")
            if not (folder/PCB).is_file():
                continue
            gate = [r for r in rows if int(r["seed"])==seed and r["arm"]==arm]
            if not gate:
                return "pending"
            row, = gate
            if (Path(row["file"]).resolve()!=(folder/PCB).resolve()
                    or result["sha256"]!=row["sha256"] or row["strict"] not in ("True","False")):
                raise ValueError("unverified native gate")
            if row["strict"]=="True":
                return (folder/PCB,seed,arm,row["sha256"])
    return human(grade,name)


def parent(root, grade, name):
    selected = choose(root,grade,name)
    if selected is None or selected=="pending":
        return selected
    f,seed,arm,h = selected
    if sha(f)!=h:
        raise ValueError("changed parent")
    return dict(board=name,seed=seed,arm=arm,file=str(f),files=files(f),sha256=h,
                data=read(root/"selection/inputs.json")[name])


def stage(base, directory, arm, spool):
    if arm=="plain":
        send_second(directory,arm)
    inbox = directory/arm
    target = spool/base/arm
    target.mkdir(parents=True)
    for f in ("manifest.json","digests.json"):
        shutil.copyfile(inbox/f,target/f)
    shutil.copytree(inbox/"queue",target/"queue")


def collect(base, directory, arm, spool):
    parent = read(directory/"parent.json")
    row = checked(directory,base)[1]
    if parent["files"]!=row["files"]:
        raise ValueError("changed parent")
    inbox = directory/arm
    handle, = read(inbox/"manifest.json")
    for ext in ("in","json"):
        filename = f"{handle}.1.{ext}"
        dest = inbox/"queue"/filename
        src = spool/base/arm/"queue"/filename
        if not dest.exists():
            shutil.copyfile(src,dest)
        if sha(dest)!=sha(src):
            raise ValueError("changed author session")
    step(directory,"export",arm=arm)
    step(directory,"cad",arm=arm)


def submit(directory):
    rows = capture(directory)
    parent = read(directory/"parent.json")
    save(directory/"offers.json",rows)
    submitted = []
    for row in rows:
        if not row["files"]:
            continue
        trial = directory/"trials"/row["name"]/row["arm"]/PCB
        target = directory/"submitted"/row["arm"]/PCB
        target.parent.mkdir(parents=True)
        for ext in parent["files"]:
            source = trial if ext==".kicad_pcb" else Path(parent["file"]).with_suffix(ext)
            shutil.copyfile(source,target.with_suffix(ext))
        if files(target)!={**parent["files"],".kicad_pcb":row["files"][".kicad_pcb"]}:
            raise ValueError("changed authoritative project or PCB")
        submitted.append(dict(board=row["name"],seed=parent["seed"],parent_arm=parent["arm"],
                              parent_sha256=parent["sha256"],arm="astra-"+row["arm"],
                              file=str(target),sha256=sha(target)))
    save(directory/"submitted.json",submitted)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("grade",type=Path)
    p.add_argument("spool",type=Path)
    p.add_argument("action",choices=("ready","prepare","origin","plain","seal"))
    p.add_argument("--case")
    p.add_argument("--review",type=Path)
    a = p.parse_args()
    root = a.root.resolve()
    edits = root/"edits"
    names = sorted(read(root/"selection/inputs.json"))
    if a.action=="ready":
        for name in names:
            row = parent(root,a.grade,name)
            print(name,(row["seed"],row["arm"]) if isinstance(row,dict) else row)
    elif a.action=="seal":
        submissions,receipts,parents = [],[],{}
        for name in names:
            row = parent(root,a.grade,name)
            if row=="pending":
                raise ValueError("incomplete native gates")
            if row:
                d = edits/name
                if row!=read(d/"parent.json") or capture(d)!=read(d/"offers.json"):
                    raise ValueError("changed parent or offer")
                submissions.extend(read(d/"submitted.json"))
                receipts.extend(read(d/"offers.json"))
            parents[name] = row
        save(root/"astra.json",submissions)
        save(root/"astra-offers.json",receipts)
        save(root/"astra-parents.json",parents)
        print(len(submissions),sha(root/"astra.json"))
    else:
        if a.case not in names:
            raise ValueError("unknown circuit")
        d = edits/a.case
        if a.action=="prepare":
            row = parent(root,a.grade,a.case)
            if not isinstance(row,dict) or not a.review:
                raise ValueError("need eligible parent and review executable")
            prepare(d,{a.case:row})
            save(d/"parent.json",row)
            step(d,"check")
            step(d,"input",review=a.review)
            stage(a.case,d,"origin",a.spool)
        else:
            collect(a.case,d,a.action,a.spool)
            if a.action=="origin":
                stage(a.case,d,"plain",a.spool)
            else:
                submit(d)
