# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline shadow probes on the frozen R20 wheel. No grade or author access."""
import csv,json,sys,time
from pathlib import Path
from hashlib import sha256
from unittest.mock import patch

from haslam_review.review import joint_search,trial_place,trial_paths,plane_paths,sketch
from haslam_review.review.dc import Snapshot

DIGEST="01db8ae60a8bc4ded8adceebc2c746b645476137d5cb002ccd4da01a602fc300"


def read(p):
    return json.loads(p.read_bytes())


def estimate(root):
    case=root.parent.name
    original=read(root/"plan.json")
    spec=read(root/"request.json")
    snap=Snapshot(root/"start.kicad_pcb")
    opts=dict(solve=True,checks=read(root/"checks.json"),loads=read(root/"loads.json"))
    chosen=original["exit_plan"].get("evolved")
    if spec["evolve"]["parent_sha256"]!=sha256((root.parent/"fit/board.kicad_pcb").read_bytes()).hexdigest():
        raise ValueError("wrong parent")
    ranks=[]
    paths={}
    order=joint_search.rank
    inspect=trial_place.inspect
    def compare_rank(rows):
        real=order(rows)
        stripped=[dict(r,estimates={k:v for k,v in r["estimates"].items() if k not in
                     ("plane_edge_cost","return_gap_mm","trial_return_gap_mm")}) for r in rows]
        shadow=order(stripped)
        if real:
            ranks.append((real[0]["id"],shadow[0]["id"]))
        return real
    def compare_paths(m,state,loads,intent,row):
        inspect(m,state,loads,intent,row)
        _,_,wires,pins=trial_paths.route(m.scene,state,loads,m.sensitive,m.planes,intent)
        shadow=[dict(net=p.net,face=p.face,width_mm=p.width,pins=[pins[i][1] for i in p.request],
                     xy_mm=[list(q) for q in p.points]) for p in wires]
        def key(w):
            return (w["net"],tuple(w["pins"]),w["face"],w["width_mm"],tuple(map(tuple,w["xy_mm"])))
        paths[row["id"]]=sorted(map(key,shadow))!=sorted(map(key,row["trial_paths"]))
    start=time.monotonic()
    with patch.object(joint_search,"rank",compare_rank),patch.object(trial_place,"inspect",compare_paths):
        actual=sketch.planning(snap,spec,**opts)["placement"]
    actual=json.loads(json.dumps(actual,allow_nan=False))
    if actual["exit_plan"].get("evolved")!=chosen or actual["evolution"]!=original["evolution"]:
        raise ValueError("nonreproducible evolution on "+case)
    if actual["alternatives"]!=original["alternatives"]:
        raise ValueError("changed candidate estimates or paths on "+case)
    with patch.object(plane_paths,"attach",lambda model:None):
        off=sketch.planning(snap,spec,**opts)["placement"]
    old=read(root.parent/"hybrid/plan.json")
    off_id=off["exit_plan"].get("evolved")
    old_id=old["exit_plan"].get("evolved")
    return dict(case=case,selected=chosen,r19_id=old_id,no_plane_id=off_id,
                matches_r19_without_plane=off_id==old_id,choice_changed=chosen!=off_id,
                rank_calls=len(ranks),same_pool_top_changes=sum(i!=j for i,j in ranks),
                final_same_pool_no_rank=ranks[-1][1] if ranks else None,
                ranked_offers=sum(len(g["offers"]) for g in actual["evolution"]["generations"]),
                pose_sets=len(paths),changed_path_sets=sum(paths.values()),
                selected_path_changed=paths.get(chosen),elapsed_s=time.monotonic()-start)


if __name__=="__main__":
    root=Path(sys.argv[1])
    wheel,=Path(sys.executable).parents[2].glob("*.whl")
    if sha256(wheel.read_bytes()).hexdigest()!=DIGEST:
        raise ValueError("wrong wheel")
    cases=sorted(p.parent for p in (root/"runs").glob("*/capacity2/plan.json"))
    rows=[]
    for p in cases:
        row=estimate(p)
        rows.append(row)
        print(row["case"],row["choice_changed"],row["same_pool_top_changes"],row["changed_path_sets"],flush=True)
    with (root/"ablate.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
