# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional extra pass. Keep exact original edits and both controls."""
from copy import deepcopy
import time

from experiment9 import PCB, read, save, sha
from haslam.review import assist, focus, focus_probe, guide
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from compare12 import realize
from measure12 import subject
from routed12 import checked


def extra_width(s,original,loads,policy,edit,pitch):
    """Only original, untouched strokes. No reassignment of earlier requested widths."""
    options=dict(fixed=policy["preserve_nets"],compact=policy["compact_nets"])
    r=inspect(s,loads,pitch=pitch,tracks=True,sections=True,**options)
    info=guide.analyze(s,r,**options)
    old={k[:8] for k in edit.get("tracks",{})}
    keep={t.uuid for t in original.board.tracks if t.uuid and t.uuid[:8] not in old}
    runs=[]
    for net,row in info["nets"].items():
        if (net not in policy["editable_nets"] or net in edit.get("width",{}) or row["policy"]!="review"):
            continue
        for t in row.get("tracks",()):
            if t["uuid"] not in keep:
                t["locked"]=True
        runs.extend(dict(net=net,**g) for g in focus._runs(row,s.thickness))
    if not runs:
        return dict(unavailable="no new width branch")
    win=max(runs,key=lambda t:t["isolated_saving_W"])
    win["edit"]=dict(tracks={k[:8]:v for k,v in win.pop("edits").items()})
    return win


def augment(root,key,tag,name,*,method):
    base,r=checked(root,key)
    d,m=subject(root,key,tag)
    if not m or m["assisted"] or m["status"]!="checked":
        raise ValueError("need an exact ordinary edit")
    child=root/"trials"/key/name
    child.mkdir(parents=True)
    prior=read(d/"request.json")
    evidence=root/"evidence"/key/tag
    q=evidence/"native"
    s=Snapshot(d/PCB).with_refill(read(q/"support.json")["stamp"])
    report=read(evidence/"measured.json")
    loads=read(base/"loads.json")
    policy=assist.intent(s,loads,read(base/"checks.json"))
    policy["editable_nets"]=read(base/"geometry.json")["editable_nets"]
    if report["board_sha256"]!=m["files"][".kicad_pcb"]:
        raise ValueError("different reviewed edit")
    start=time.perf_counter()
    if method in ("spread","fin"):
        plan=focus_probe.spread(s,report,policy=policy,mode="via" if method=="spread" else "fin")
    elif method=="width":
        plan=extra_width(s,Snapshot(base/PCB),loads,policy,prior,read(evidence/"grade.json")["pitch"])
    else:
        raise ValueError("unknown method")
    plan["wall_s"]=time.perf_counter()-start
    save(child/"plan.json",plan)
    fresh={}
    if "edit" in plan:
        fresh=deepcopy(prior)
        if method in ("spread","fin"):
            for kind,items in plan["edit"]["geometry"].items():
                fresh.setdefault("geometry",{}).setdefault(kind,[]).extend(items)
        else:
            ids=fresh.setdefault("tracks",{})
            if {k[:8] for k in ids}&set(plan["edit"]["tracks"]):
                raise ValueError("unchanged proposal required")
            ids.update(plan["edit"]["tracks"])
    result=realize(base,r,child,fresh)
    result.update(method=method,origin=dict(id=tag,edit_sha256=m["edit_sha256"],files=m["files"],
        plan_sha256=sha(child/"plan.json")))
    save(child/"summary.json",result)
    print(key,name,tag,result["status"],plan.get("unavailable"),result.get("detail"),
          plan.get("peak_rise_K",plan.get("isolated_saving_W")),flush=True)
    return result
