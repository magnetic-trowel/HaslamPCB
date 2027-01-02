# SPDX-License-Identifier: GPL-3.0-or-later
"""Bind a common saved fit draft before any revision, independent of grading."""
from pathlib import Path
from collections import defaultdict
from hashlib import sha256
import math
import coach10
import retry10
import seed10
from experiment9 import read,save,sha
from haslam.review.dc import Snapshot

AGAIN = """
Here is a shared draft with its native diagnostics. Coordinates are absolute mm.
You get one revision. Return only the requested poses, even when the draft includes
existing tracks. The host will route from scratch. If the draft passed, explore
a different arrangement that could improve physics. If it failed, use its diagnostics
to correct it. Do not move fixed parts. The original draft is retained separately.
"""


def geometry(board):
    """All routed centerlines, via spans and zone outlines. No paths or UUIDs."""
    traces=defaultdict(lambda:defaultdict(list))
    for t in board.tracks:
        values=[*t.start,*t.end,t.width]
        if t.mid is not None:
            values.extend(t.mid)
        traces[t.net][t.layer].append(values)
    vias=defaultdict(list)
    for v in board.vias:
        vias[v.net].append([v.x,v.y,v.size,v.drill,v.layers,v.type])
    zones=[dict(net=z.net,layers=z.layers,outline=z.to_dict()["outline"],
                connection=z.connect,clearance=z.clearance,min_thickness=z.min_thickness)
           for z in board.zones]
    return dict(format="tracks[net][layer] = [x1,y1,x2,y2,width,optional arc mid x,y]. "
                       "vias[net] = [x,y,diameter,drill,layers,type]. "
                       "Zones are outlines, not final fill polygons.",
                tracks=traces,vias=vias,zones=zones)


def base(root,key,job):
    f=root/"runs"/key/"fit"
    r=read(f/"result.json")
    if (not r["source_intact"] or r["seed"]!=job["seed"] or r["name"]!=job["board"]
            or r["start_sha256"]!=job["pcb"]):
        raise ValueError("different draft case")
    measured={}
    if r.get("sha256"):
        if sha(f/"board.kicad_pcb")!=r["sha256"]:
            raise ValueError("changed draft board")
        if (f/"measured.json").exists():
            d=read(f/"measured.json")
            if d["board_sha256"]!=r["sha256"] or r["opens"] or r["errors"]:
                raise ValueError("measurement is not on a clean saved draft")
            loads=read(f/"loads.json")
            measured={n:x["loss_W"] for n,x in d["results"].items() if n in loads
                      and type(x.get("loss_W")) in (float,int)
                      and math.isfinite(x["loss_W"]) and x["loss_W"]>0}
    files={name:sha(f/name) for name in ("result.json","decision.json","plan.json",
        "preflight.json","drc.json","checks.json","measured.json","loads.json",
        "board.kicad_pcb","board.kicad_pro","board.kicad_dru") if (f/name).is_file()}
    return dict(board=job["board"],seed=job["seed"],slot="fit",files=files,
                sha256=r.get("sha256"),loaded_nets=len(measured)),measured


def fingerprint(value):
    return sha256(seed10.short(value).encode()).hexdigest()


def common(root,key,job):
    f=root/"runs"/key/"fit"
    binding,loss=base(root,key,job)
    drawing=read(f/"decision.json") if (f/"decision.json").is_file() else {}
    problem=read(root/"common/jobs"/key/"problem.json")
    request=dict(requested=drawing.get("place",{}))
    if drawing and ((f/"drc.json").exists() or (f/"preflight.json").exists()):
        native,_=coach10.previous(f,job,request,problem,assisted=False)
        aided,reserve=coach10.previous(f,job,request,problem,assisted=True)
    else:
        native=dict(request,error="Native diagnostics unavailable")
        aided,reserve=dict(native),None
    if binding["sha256"]:
        native["routed_draft"]=geometry(Snapshot(f/"board.kicad_pcb").board)
        aided["routed_draft"]=native["routed_draft"]
    if any(aided.get(k)!=v for k,v in native.items()):
        raise ValueError("different native context")
    for field in ("exit_capacity","route_trials","receiver_paths"):
        if field in drawing.get("routing",{}):
            aided["estimated_"+field]=drawing["routing"][field]
    if (f/"plan.json").exists():
        advice=read(f/"plan.json").get("exit_plan",{}).get("advice")
        if advice:
            aided["alternate_placement"]=advice
    return binding,problem,native,aided,reserve


def prompts(root,spool,jobs):
    retry10.AGAIN=AGAIN
    packets={"retry":{},"hybrid":{}}
    questions={"retry":{},"hybrid":{}}
    index={}
    for key,job in jobs.items():
        binding,problem,native,aided,reserve=common(root,key,job)
        for arm,context in (("retry",native),("hybrid",aided)):
            folder=root/arm/"jobs"/key
            folder.mkdir(parents=True)
            save(folder/"problem.json",problem)
            save(folder/"previous.json",context)
            record=dict(job,previous=sha(folder/"previous.json"))
            if arm=="hybrid" and reserve:
                save(folder/"reserve.json",reserve)
                record["reserve"]=sha(folder/"reserve.json")
            packets[arm][key]=record
            questions[arm][key]=retry10.message(problem,read(folder/"previous.json"))
        left=read(root/"retry/jobs"/key/"previous.json")
        right=read(root/"hybrid/jobs"/key/"previous.json")
        if fingerprint(left)!=fingerprint({k:right[k] for k in left}):
            raise ValueError("different revision context")
        index[key]=binding
    for arm in packets:
        save(root/arm/"inputs.json",packets[arm])
        seed10.emit(spool/arm,questions[arm])
    save(root/"drafts.json",index)


def validate(root,jobs):
    frames=read(root/"drafts.json")
    if set(frames)!=set(jobs):
        raise ValueError("changed draft slate")
    for key,job in jobs.items():
        if base(root,key,job)[0]!=frames[key]:
            raise ValueError("changed parent")
        for arm in ("retry","hybrid"):
            folder=root/arm/"jobs"/key
            receipt=read(root/arm/"inputs.json")[key]
            if (any(receipt.get(k)!=v for k,v in job.items()) or
                    sha(folder/"problem.json")!=job["identity"] or
                    sha(folder/"previous.json")!=receipt["previous"]):
                raise ValueError("changed revision packet")
        left=read(root/"retry/jobs"/key/"previous.json")
        right=read(root/"hybrid/jobs"/key/"previous.json")
        if set(left)-{"requested","native","routed_draft","error"} or any(right.get(k)!=v for k,v in left.items()):
            raise ValueError("unpaired or privileged native revision")
