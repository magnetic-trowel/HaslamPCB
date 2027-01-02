# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate paired intervention on each saved multilayer fit. No manual copper."""
import argparse
import json
from pathlib import Path
import os
import subprocess
import sys

from select19 import save,read,stamp,check


def issue(folder,source,data,wheel,cad,net):
    folder.mkdir(parents=True,exist_ok=True)
    flags=read(data/"checks.json")
    from haslam_review.review.dc import Snapshot
    snap=Snapshot(source)
    layers=list(snap.z)
    flags["layer_trials"]=dict(through_stack=layers,allow_through=[net],inner_rails=[net])
    # Only offer a duplicate sheet if the same net has another internal pour.
    # The production planner independently verifies saved metal and locks.
    repeat={l:z.net for l in layers[2:-1] for z in snap.board.zones
            if l in z.layers and any(z.net==v.net and layers[1] in v.layers for v in snap.board.zones)}
    flags["layer_trials"]["replace_inner"]=repeat
    save(folder/"checks.json",flags)
    registration=dict(parent=stamp(source),wheel=stamp(wheel),rail=net,stack=layers,
                      checks=stamp(folder/"checks.json"),loads=stamp(data/"loads.json"))
    save(folder/"trial.json",registration)
    path=folder/"batch"
    if not (path/"batch.json").is_file():
        with (folder/"stdout").open("xb") as out,(folder/"stderr").open("xb") as err:
            cmd=[sys.executable,"-B","-m","haslam_review.review",str(source),"--assist","--loads",
                 str(data/"loads.json"),"--checks",str(folder/"checks.json"),"--pitch","auto","--refine","--stage",str(path)]
            subprocess.call(cmd,env=dict(os.environ,PYTHONPATH=str(wheel),PATH="/nonexistent"),stdout=out,stderr=err)
    if not (path/"plane/receipt.json").exists():
        if not (path/"batch.json").exists():
            raise RuntimeError((folder/"stderr").read_text()[-480:])
        return None
    pcb=path/"plane/board.kicad_pcb"
    original=read(path/"plane/receipt.json")
    check(original["parent_sha256"]==stamp(source))
    if not (folder/"refill.json").exists():
        check(original["board_sha256"]==stamp(pcb))
        subprocess.run([str(cad),"pcb","drc","--save-board","--refill-zones","--format","json",
                        "-o",str(folder/"refill.json"),str(pcb)],check=True)
    after=Snapshot(pcb)
    trial,=[v for v in read(path/"report.json")["assist"]["variants"] if v["id"]==original["variant"]]
    import shapely as sh
    inner=after.fills.get(net,{}).get(trial["layer"],[])
    # A projected point falls in a drill hole. Look for one island
    # touching both barrel boundaries rather than testing the hole center.
    distances=[]
    for p in trial["landings"]:
        pt=sh.Point(p)
        radii=[v.size/2 for v in after.board.vias if v.net==net and (v.x,v.y)==tuple(p)]
        pads=[g for _,g,ll in after.pads[net] if trial["layer"] in ll and g.covers(pt)]
        distances.append({i for i,g in enumerate(inner)
                         if (radii and g.distance(pt)<max(radii)) or any(g.intersects(q) for q in pads)})
    joined=bool(inner and set.intersection(*distances))
    save(folder/"status.json",dict(saved=stamp(pcb),connected_island=joined,
            area_mm2=sum(g.area for g in inner),layer=trial["layer"],via_count=len(trial["edit"]["geometry"]["vias"])))
    return pcb if joined else None


def run(root,work,wheel,cad,sources,board,distinct=None):
    sys.path.insert(0,str(wheel))
    data=root/"fresh/release/data"/board
    net=read(sources)[board]["sources"][0]["net"]
    import csv
    gates=list(csv.DictReader((root/"clean/gates.csv").open()))
    rows=[]
    for seed in read(root/"fresh/release/pins.json")[board]["seeds"]:
        p=root/"runner/runs"/f"{board}-{seed}"/"fit"
        fit=p/"board.kicad_pcb"
        if not read(p/"result.json").get("sha256"):
            print(board,seed,"no fit")
            continue
        check(stamp(fit)==read(p/"result.json")["sha256"])
        gate,=[g for g in gates if g["board"]==board and int(g["seed"])==seed and g["arm"]=="fit"]
        check(gate["sha256"]==stamp(fit))
        if distinct:
            # A separate isolated-hole audit may support a diagnostic only.
            # Do not alter the original gate or score.
            witness,=[read(f)["result"] for f in distinct.glob("*/native.json")
                      if read(f)["result"]["saved_sha256"]==stamp(fit)]
            check(witness["strict"] and witness["submitted_clean"] and witness["refill_clean"])
        elif gate["strict"]!="True":
            print(board,seed,"native hold")
            continue
        trial=issue(work/board/str(seed),fit,data,wheel,cad,net)
        print(board,seed,"queued" if trial else "no supply",flush=True)
        if trial:
            for k,file in [("fit",fit),("supply",trial)]:
                rows.append(dict(board=board,seed=seed,arm=k,file=str(file),sha256=stamp(file)))
    if rows:
        target=work/(board+".json")
        save(target,rows)
        print(stamp(target))


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("wheel",type=Path)
    p.add_argument("board")
    p.add_argument("--isolated-hole-study",type=Path)
    a=p.parse_args()
    root=a.root.resolve()
    run(root,root/"lead/planes",a.wheel.resolve(),root/"copper/kicad.sh",
        Path(__file__).with_name("sources20.json"),a.board,a.isolated_hole_study)
