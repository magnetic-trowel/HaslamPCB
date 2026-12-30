# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure each unique eligible saved candidate once. Carry input through every arm."""
from pathlib import Path
import resource
import time

from experiment9 import PCB, files, read, save, sha
from fidelity import gate9
from haslam.review import choices, spokes, trade
from haslam.review.dc import Snapshot
from routed12 import checked
from compare12 import rights
from support12 import check_parent

DEFAULT = ["loss","routing"]
ARMS = dict(control=("origin","plain"), deterministic=("automatic","local"),
            hybrid=("origin","hybrid"), guided=("origin","critic"))


def subject(root,key,source):
    base,row=checked(root,key)
    if source=="input":
        return base,None
    d=root/"trials"/key/source
    meta=read(d/"summary.json")
    if meta["status"]!="checked":
        return None,meta
    if files(d/PCB)!=meta["files"] or sha(d/"request.json")!=meta["edit_sha256"]:
        raise ValueError("reviewed geometry changed")
    if not gate9.current(meta["proof"],base/PCB,d/PCB,read(d/"request.json"),
                         **rights(base,row),assisted=meta["assisted"],source_sha256=row["files"][".kicad_pcb"],
                         saved_sha256=meta["files"][".kicad_pcb"]):
        raise ValueError("changed fidelity receipt")
    return d,meta


def measure(root,key,source,pitch=.5):
    base,row=checked(root,key)
    d,meta=subject(root,key,source)
    dest=root/"evidence"/key/source
    if d is None:
        return None
    if (dest/"grade.json").exists():
        grade=read(dest/"grade.json")
        if grade["source"]!=files(d/PCB) or grade["pitch"]!=pitch:
            raise ValueError("stale measurement")
        return grade["record"]
    dest.mkdir(parents=True)
    q=root/"preflight"/key if source=="input" else dest/"native"
    if not (q/"support.json").exists():
        check_parent(q,d/PCB)
    support=read(q/"support.json")
    if (support["files"]!=[files(d/PCB),files(q/PCB)] or support["images_sha256"]!=sha(q/"images.json")
            or not read(q/"native.json")["clear"]):
        raise ValueError("native readback changed")
    cpu=time.process_time()
    wall=time.perf_counter()
    seen=files(d/PCB)
    s=Snapshot(d/PCB).with_refill(support["stamp"])
    loads=read(base/"loads.json")
    checks=read(base/"checks.json")
    r=trade.measure(s,loads,checks,pitch)
    record=trade.record(r)
    choices.fabrication(s,record)
    prior=spokes.observe(Snapshot(base/PCB))
    record["thermal_relief"]=spokes.changes(spokes.observe(s),prior,limit=0)
    if record["board_sha256"]!=seen[".kicad_pcb"] or seen!=files(d/PCB):
        raise ValueError("measurement changed source")
    grade=dict(record=record,source=seen,pitch=pitch,cpu_s=time.process_time()-cpu,
               wall_s=time.perf_counter()-wall,process_peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
               native_support_sha256=sha(q/"support.json"),fast_warnings=support["fast_warnings"],same_net=support["same_net"])
    save(dest/"measured.json",r)
    save(dest/"grade.json",grade)
    print(key,source,round(grade["cpu_s"],2),record["issues"][:1],
          round(record["samples"].get("probe_W",[0])[-1]*1e6,3) if "probe_W" in record["samples"]else "unknown",flush=True)
    return record
