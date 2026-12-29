# SPDX-License-Identifier: GPL-3.0-or-later
"""Controlled leave-one-connection-out study. For released benchmark copies only.

Pass a manifest of [{id, file, pcb_sha256}] and an empty output path.
All source and result branches are measured on isolated copies. No edits
to source PCBs, lock status, rule sets or native acceptance criteria.
"""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

from haslam.review import drawing, stage
from haslam.review.dc import Snapshot
from haslam.route.arcs import track_coords


def save(path, data):
    with path.open("x") as f:
        json.dump(data,f,allow_nan=False,sort_keys=True,indent=1)


def read(path):
    return json.loads(path.read_bytes())


def length(track):
    points = track_coords(track)
    return sum(map(math.dist,points,points[1:]))


def native(folder, *, refill=False, save_open=False):
    args = [os.environ["HASLAM_KICAD_CLI"],"pcb","drc","--all-track-errors",
            "--format","json","-o","drc.json"]
    if refill:
        args.append("--refill-zones")
    if save_open:
        args.append("--save-board")
    subprocess.run([*args,"board.kicad_pcb"],cwd=folder,check=True,capture_output=True,timeout=150)
    payload = read(folder/"drc.json")
    return dict(opens=len(payload["unconnected_items"]),
                errors=dict(Counter(r["type"] for r in payload["violations"] if r["severity"]=="error")),
                warnings=dict(Counter(r["type"] for r in payload["violations"] if r["severity"]!="error")))


def candidates(s):
    b = s.board
    if b.copper or s.saved.artwork:
        return
    refused = {a.net for a in b.zones+b.vias} | {t.net for t in b.tracks if t.mid or t.locked or not t.uuid}
    for n,lands in sorted(s.pads.items()):
        if n in refused or n not in b.nets or not n or len(lands)!=2:
            continue
        tr = [t for t in b.tracks if t.net==n]
        if len({(t.width,t.layer) for t in tr})!=1:
            continue
        first = tr[0]
        keys = sorted(k for k,g,ls in lands if first.layer in ls and not g.is_empty and g.contains(g.centroid))
        if (len(set(keys))!=2 or keys[0].rsplit(".",1)[0]==keys[1].rsplit(".",1)[0]
                or len(s.connectivity["terminal_groups"].get(n,()))!=1):
            continue
        yield [n,first.layer,first.width,*keys],tr


def knockout(files, tr):
    # Only the selected connection and now stale fill caches may disappear.
    text = files[".kicad_pcb"].decode("utf-8")
    edits,_,_ = stage._source_edits(text,{},remove={t.uuid:"segment" for t in tr})
    chunks,cursor = [],0
    for a,b,v in edits:
        chunks.extend([text[cursor:a],v])
        cursor = b
    return {**files,".kicad_pcb":("".join(chunks)+text[cursor:]).encode("utf-8")}


def run(folder, row, save_open=False, few_bends=False):
    source = Path(row["file"])
    files = stage._files(source)
    if sha256(files[".kicad_pcb"]).hexdigest()!=row["pcb_sha256"]:
        raise ValueError("changed source")
    key = row["id"]
    if not re.fullmatch("[A-Za-z0-9_-]+", key):
        raise ValueError("invalid case name")
    d = folder/key
    d.mkdir()
    record = dict(id=key,sha256=row["pcb_sha256"])
    original = Snapshot(source)
    choices = list(candidates(original))
    if not choices:
        return dict(record,status="no_eligible_branch")
    contract,tr = min(choices,key=lambda c:sha256(json.dumps([key,c[0]]).encode()).digest())
    net,layer,width,*pins = contract
    record.update(contract=contract,before_mm=sum(map(length,tr)),pool=len(choices))
    stage._write(d/"original",files)
    record["before"] = native(d/"original")
    if record["before"]["errors"] or record["before"]["opens"]:
        return dict(record,status="source_rejected")
    stage._write(d/"open",knockout(files,tr))
    opened = d/"open"/"board.kicad_pcb"
    record["open"] = native(d/"open",refill=True,save_open=save_open)
    record["saved_fill"] = save_open
    if record["open"]["opens"]!=1 or record["open"]["errors"]:
        return dict(record,status="not_one_clean_open")
    request = dict(connect=contract,route_sensitive=[net])
    checks = dict(preserve_nets=[net])
    save(d/"request.json",request)
    # Exercise the strict initial-sensitive path on this synthetic challenge.
    start = time.perf_counter()
    s = Snapshot(opened)
    report = drawing.plan(s,request,checks=checks,intent=None)
    record["screen_s"] = time.perf_counter()-start
    save(d/"report.json",report)
    if not report["options"]:
        return dict(record,status="abstain")
    tick = time.perf_counter()
    mode = "miter" if few_bends and any(r["id"]=="miter" for r in report["options"]) else "connect"
    record["variant"] = mode
    receipt = drawing.write(s,read(d/"report.json"),mode,d/"repair")
    record["stage_s"] = time.perf_counter()-tick
    save(d/"receipt.json",receipt)
    trial = Snapshot(d/"repair"/"board.kicad_pcb")
    retained = [t for t in original.board.tracks if t.net!=net]
    actual = [t for t in trial.board.tracks if t.net!=net]
    new = [t for t in trial.board.tracks if t.net==net]
    if (retained!=actual or original.board.vias!=trial.board.vias or
            {(t.layer,t.width) for t in new}!={(layer,width)} or
            net in trial.connectivity["split_nets"] or files!=stage._files(source)):
        raise ValueError("route identity, contact or source check failed")
    record.update(after_mm=sum(map(length,new)),after=native(d/"repair",refill=True),
                  old_segments=len(tr),new_segments=len(new),
                  preview=report.get("initial",{}).get("fill_preview"),
                  revised=report.get("initial",{}).get("return_web"),
                  kept_segments=len(retained),kept_vias=len(trial.board.vias))
    clean = not(record["after"]["opens"] or record["after"]["errors"])
    return dict(record,status="repaired" if clean else "rejected")


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("manifest",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--jobs",type=int,choices=(1,2),default=1)
    p.add_argument("--save-open",action="store_true",help="Save native fill caches for the open fixture")
    p.add_argument("--few-bends",action="store_true",help="Exercise the miter option whenever available")
    args = p.parse_args()
    jobs = read(args.manifest)
    if len({row["id"] for row in jobs})!=len(jobs):
        raise ValueError("duplicate ID")
    args.out.mkdir()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        rows = []
        for row in pool.map(lambda job:run(args.out,job,args.save_open,args.few_bends),jobs):
            rows.append(row)
            print(row["id"],row["status"],flush=True)
    save(args.out/"summary.json",rows)
    print(dict(Counter(r["status"] for r in rows)))


if __name__=="__main__":
    main()
