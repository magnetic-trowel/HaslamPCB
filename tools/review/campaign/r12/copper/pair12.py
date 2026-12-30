# SPDX-License-Identifier: GPL-3.0-or-later
"""Freeze methods and all attempts before the independent checks, including failures."""
from pathlib import Path

from experiment9 import PCB, files, read, save, sha
from haslam.review import choices
from measure12 import ARMS, DEFAULT, subject
from routed12 import answer, checked


def material(root,key,tag,arm,selected):
    d,m = subject(root,key,tag)
    if d is None:
        raise ValueError("non-authorized candidate")
    base,r=checked(root,key)
    row=dict(board=r["board"],seed=r["seed"],arm=arm,data=r["data"],stage="edit",
             id=tag,file=str(d/PCB),files=files(d/PCB),chosen=tag==selected,
             before=str(base/PCB),before_sha256=r["files"][".kicad_pcb"],
             edited=m is not None,assisted=False)
    if m:
        row.update(assisted=m["assisted"],edit=str(d/"request.json"),edit_sha256=m["edit_sha256"])
    elif r["files"]!=row["files"]:
        raise ValueError("original parent changed")
    return row


def receipt(root,key,tag):
    d,m=subject(root,key,tag)
    trace={}
    trial=root/"trials"/key/tag
    if trial.exists():
        trace["timing"]={p.stem:read(p) for p in trial.glob("*-timing.json")}
    if m:
        trace.update({k:m[k] for k in ("status","method","detail","native","edit_sha256",
                     "report_sha256","assisted","origin","handle") if k in m})
        if m.get("session",{}).get("parse_error"):
            trace["session"]=m["session"]
        elif tag in ("origin","plain","critic"):
            _,edit,session=answer(root,tag,key)
            if edit!=read(root/"trials"/key/tag/"request.json"):
                raise ValueError("submitted geometry changed")
            trace["session"]=session
    if d is None:
        return None,trace
    dest=root/"evidence"/key/tag
    g=read(dest/"grade.json")
    q=root/"preflight"/key if tag=="input" else dest/"native"
    support=read(q/"support.json")
    if (g["source"]!=files(d/PCB) or g["native_support_sha256"]!=sha(q/"support.json")
        or support["files"]!=[files(d/PCB),files(q/PCB)] or support["images_sha256"]!=sha(q/"images.json")
        or g["record"]["board_sha256"]!=g["source"][".kicad_pcb"]):
        raise ValueError("changed trial evidence")
    trace.update({k:v for k,v in g.items() if k!="record"})
    trace["validation_timing"]={p.stem:read(p) for p in q.glob("*-timing.json")}
    trace["grade_sha256"]=sha(dest/"grade.json")
    return g["record"],trace


def results(root,key,arm,tags):
    if "input" in tags or len(set(tags))!=len(tags):
        raise ValueError("invalid attempt list")
    _,r=checked(root,key)
    records,attempts={},{}
    for tag in ("input", *tags):
        record,attempts[tag]=receipt(root,key,tag)
        if record is not None:
            records[tag]=record
    decision=choices.choose(records,"input",r.get("priorities") or DEFAULT,independent=False)
    nominee=decision["recommended"]
    selected=nominee if nominee else "input"
    manifest=[material(root,key,tag,arm,selected) for tag in records]
    adjudication={k:decision[k] for k in ("frontier","prefer","priorities","unobserved","unresolved","missing","menu")}
    adjudication.update(arm=arm,board=r["board"],seed=r["seed"],selected=selected,nominee=nominee,
                       attempts=attempts,withheld=nominee is None)
    return manifest,adjudication


def publish(root,dest,*,keys=None,arms=ARMS,aliases=None):
    proposals=[]
    ledger=[]
    for key in keys or read(root/"inputs.json"):
        for arm,tags in arms.items():
            actual=[(aliases or {}).get((key,tag),tag) for tag in tags]
            rows,record=results(root,key,arm,actual)
            proposals.extend(rows)
            ledger.append(record)
    if len(set((r["board"],r["seed"],r["arm"],r["id"]) for r in proposals))!=len(proposals):
        raise ValueError("nonunique rows")
    dest.mkdir(parents=True)
    save(dest/"ledger.json",ledger)
    save(dest/"rows.json",proposals)
    save(dest/"digests.json",{k:sha(dest/(k+".json")) for k in ("ledger","rows")})
    return read(dest/"digests.json")
