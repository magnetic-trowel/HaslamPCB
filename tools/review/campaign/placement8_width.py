# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exploratory initial-width alternative, isolated from the placement comparisons.

In a fresh folder with the pinned router on PYTHONPATH, use the existing
placement8_crossover.py campaign as MATCHED.

    python placement8_width.py stage MATCHED
    python placement8_width.py route MATCHED --router-path ROUTER
    python placement8_width.py dc MATCHED --verify-path BACKEND
    python placement8_width.py full MATCHED --verify-path BACKEND
    PYTHONPATH=BACKEND python placement8_width.py report MATCHED

One seed x all seven ordinary field cases. No selection on measured quality.
The injected function is local to the child CLI process. No files or rules
in the board, original run, router, or independent verifier are modified.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import math
import os
from pathlib import Path
import shutil
import sys
from unittest.mock import patch

import placement8 as replay
from placement8_contention import run_one, telemetry
from placement8_refresh import identity


def proposal(board, loads, roles):
    """Equal current per width until one paired feed reaches its pad width.

    For a common copper thickness, minimizing sum(L I² / w) for a fixed
    sum(L w) gives w proportional to |I|. Take the broadest such proposal
    within all feeding lands. This is one Pareto candidate. It imposes no
    loss or heating threshold. The router retains its own limits and can
    neck or fail. Poured and compact nets are left to the normal planner.
    """
    if roles.get("preserve_nets"):
        raise ValueError("starting from reset copper cannot promise unchanged protected routes")
    if len(board.stackup.copper)!=2:
        raise ValueError("pilot limited to the two-layer campaign")
    pads = defaultdict(list)
    for f in board.footprints:
        for p in f.pads:
            pads[p.net,f"{f.ref}.{p.number}"].append(min(p.size))
    skip = {}
    feeds = {}
    for net, taps in loads.items():
        if net in roles["compact"]:
            skip[net]="compact"
            continue
        if any(z.net==net for z in board.zones):
            skip[net]="poured"
            continue
        amps = sum(a for a in taps.values() if a>0)
        if (not all(math.isfinite(a) for a in taps.values()) or not amps
                or not math.isclose(amps,-sum(a for a in taps.values() if a<0))):
            raise ValueError("unbalanced current on "+net)
        ends = {p:max(pads[net,p],default=0.) for p,a in taps.items() if a}
        if not all(w>0 and math.isfinite(w) for w in ends.values()):
            raise ValueError("missing land on "+net)
        feeds[net]=dict(amps=amps,lands_mm=ends,feed_mm=min(ends.values()))
    if not feeds:
        raise ValueError("no eligible legs")
    scale = min(r["feed_mm"]/r["amps"] for r in feeds.values())
    for row in feeds.values():
        row["target_mm"]=row["amps"]*scale
    return dict(feeds=feeds,excluded=skip,mm_per_amp=scale)


def apply(item,args):
    """Add soft targets before the pinned planner limits and class matching."""
    from haslam.route import cli, constraints
    old_widths,old_plan = constraints.current_widths,constraints.plan
    feeds = item["proposal"]["feeds"]
    records = []
    def widths(path,opts,copper):
        result = old_widths(path,opts,copper)
        for n,r in feeds.items():
            target = result.setdefault(n,{})
            for layer in copper:
                target[layer]=max(target.get(layer,0.),r["target_mm"])
        return result
    def plan(*a,**kw):
        p = old_plan(*a,**kw)
        records.append({n:rc.widths for rc in p.classes.values() for n in rc.nets if n in feeds})
        return p
    with patch.object(constraints,"current_widths",widths),patch.object(constraints,"plan",plan):
        code = cli.main(args)
    if not records or set(feeds)!=set(records[0]):
        raise ValueError("incomplete planner coverage")
    replay.save(replay.board(item["key"]).with_name("classes.json"),records)
    return code


def stage(root):
    from haslam.board.kicad_file import load
    if Path("selection.json").exists():
        raise ValueError("use a new output directory")
    parent = replay.read(root/"plan.json")
    items = []
    for name in sorted(replay.FIELD):
        seed = "347"
        job = f"{name}-{seed}-ordinary"
        key = parent["rows"][job]["joint"]
        folder = (root/replay.board(key)).parent
        src, = folder.glob("attempt*/placed.kicad_pcb")
        data = root/"data"/name
        roles = replay.read(data/"roles.json")
        if replay.read(data/"checks.json").get("preserve_nets"):
            raise ValueError("cannot reset protected copper")
        row = proposal(load(src),replay.read(data/"loads.json"),roles)
        before = telemetry(replay.read(folder/"route.json"))
        items.append(dict(job=job,name=name,key=key,seed=seed,proposal=row,before=before,
                          input=str(src.relative_to(root)),files=replay.files(src)))
        print(name,{n:round(r["target_mm"],5) for n,r in row["feeds"].items()})
    for d in ("checker","data"):
        shutil.copytree(root/d,d)
    shutil.copyfile(root/"cad.py","cad.py")
    replay.save("selection.json",dict(source=replay.sha(root/"plan.json"),items=items,
                                      inputs=identity(root),script=replay.sha(__file__)))


def measured(path,nets):
    from haslam.board import geom
    from haslam.board.kicad_file import load
    b = load(path)
    poses = sorted((f.ref,f.side,round(f.rot%360,6)%360,round(f.x,6),round(f.y,6)) for f in b.footprints)
    lengths = {n:Counter() for n in nets}
    for t in b.tracks:
        if t.net in lengths:
            xy = geom.arc_points(t.start,t.mid,t.end) if t.mid else (t.start,t.end)
            lengths[t.net][t.width]+=sum(math.dist(a,c) for a,c in zip(xy,xy[1:]))
    return replay.digest(poses),lengths


def report(root,items):
    sys.path.insert(0,str(Path("checker").resolve()))
    from cold8 import pair
    data = {}
    for item in items:
        key = item["key"]
        parent = root/replay.checked(key)
        output = replay.checked(key)
        before,after = [replay.read(d/"stats.json") for d in (parent,output)]
        for d,s in ((parent,before),(output,after)):
            if (s["status"]!=("done" if s["clean"] else "dc") or not replay.trusted(item["name"],s)
                    or replay.sha(d/"board.kicad_pcb")!=s["refilled_sha256"]
                    or replay.sha(d/"drc.json")!=s["drc_sha256"]
                    or replay.sha(d/"audit.json")!=s["audit_sha256"]):
                raise ValueError("field or identity evidence missing")
        nets = replay.read(Path("data")/item["name"]/"loads.json").keys()
        pose,base = measured(parent/"board.kicad_pcb",nets)
        p,actual = measured(output/"board.kicad_pcb",nets)
        if p!=pose or pose!=measured(root/item["input"],nets)[0]:
            raise ValueError("placement changed")
        row = replay.read(replay.board(key).with_name("run.json"))
        classes = replay.read(replay.board(key).with_name("classes.json"))
        evidence = pair(after,before)
        sample = [s["dc"]["0.25"].get("sum_probe_loss_W") for s in (before,after)]
        print(item["name"],before["clean"],after["clean"],evidence.get("probe_W"),sample)
        data[item["job"]]=dict(key=key,proposal=item["proposal"],planned_mm=classes,
            parent_lengths_mm=base,candidate_lengths_mm=actual,comparison=evidence,
            sample_W=sample,native_clean=[before["clean"],after["clean"]],
            route_s=[row[k]["seconds"] for k in ("before","after")],check_s=after["elapsed"])
    replay.save("summary.json",data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("stage","route","dc","full","report"))
    parser.add_argument("source",type=Path)
    parser.add_argument("--router-path")
    parser.add_argument("--verify-path")
    args = parser.parse_args()
    root = args.source.resolve()
    if root.is_relative_to(Path.cwd()) or Path.cwd().is_relative_to(root):
        parser.error("use a separate pilot folder")
    if args.action=="stage":
        return stage(root)
    document = replay.read("selection.json")
    if (replay.sha(root/"plan.json")!=document["source"] or replay.sha(__file__)!=document["script"]
            or identity(root)!=document["inputs"] or identity(Path("."))!=document["inputs"]):
        raise ValueError("changed parent, rule, probe or verifier")
    items = document["items"]
    if args.action=="report":
        return report(root,items)
    if args.action=="route" and (not args.router_path or os.getenv("HASLAM_STEP_CACHE")):
        parser.error("supply the pinned router and disable its step cache")
    for i,item in enumerate(items):
        key = item["key"]
        if args.action=="route":
            entry = [sys.executable,Path(__file__).resolve(),"_apply",str(i)]
            row = run_one(root,item,args.router_path,cli=entry)
            print(key,row["after"]["status"],row["after"]["seconds"],flush=True)
        else:
            if not args.verify_path:
                parser.error("supply the pinned checker")
            row = replay.read(replay.board(key).with_name("run.json"))
            entry = dict(name=item["name"],origin="width",files=row["files"])
            print(key,replay.verify(key,entry,args.verify_path,full=args.action=="full"),flush=True)


if __name__=="__main__":
    if sys.argv[1:2]==["_apply"]:
        first = replay.read("selection.json")["items"][int(sys.argv[2])]
        raise SystemExit(apply(first,sys.argv[3:]))
    main()
