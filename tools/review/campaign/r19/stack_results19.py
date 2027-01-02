# SPDX-License-Identifier: GPL-3.0-or-later
"""Track controlled 4-layer stack changes and assess comparable intervals only."""
from argparse import ArgumentParser
from pathlib import Path
import csv
from collections import Counter

from select19 import read,stamp,check
from haslam.review.dc import Snapshot


def signature(path):
    x=Snapshot(path).board
    poses=sorted((f.uuid,f.x,f.y,f.side,f.rot) for f in x.footprints)
    tracks=sorted((t.net,t.layer,t.width,t.start,t.end) for t in x.tracks)
    vias=sorted((v.net,v.x,v.y,v.drill,v.size) for v in x.vias)
    return poses,tracks,vias


def scores(directory):
    data={}
    for r in csv.DictReader((directory/"intervals.csv").open()):
        if r["arm"]=="human":
            continue
        k=int(r["seed"]),r["arm"],r["key"],r["method"]
        check(k not in data)
        data[k]=r
    return data


def compare(root,board):
    study=root/"lead/four"/("independent-"+board)
    scores4=scores(study)
    main=root/"clean"/("both-"+board)
    pairs=scores(main)
    if board=="dimmer":
        recovered=scores(root/"clean/independent-recovery-dimmer")
        pairs.update({k:r for k,r in recovered.items() if k[1]=="fit"})
    manifest=read(study/"nominations.json")
    core=read(study/"judgments.json")["records"]
    for item in manifest:
        s,k=item["seed"],item["arm"]
        if k=="human":
            continue
        file=Path(item["file"])
        origin="recovery/runs" if board=="dimmer" and k=="fit" else "runs"
        source=root/"runner"/origin/f"{board}-{s}"/k/"board.kicad_pcb"
        check(stamp(file)==item["files"][".kicad_pcb"] and stamp(source)==read(source.parent/"result.json")["sha256"])
        identical=signature(file)==signature(source)
        row,=[r for r in core if r["arm"]==k and r["seed"]==s]
        check(stamp(file)==row["file_sha"])
        for key in sorted(set(pairs)|set(scores4)):
            if key[:2]!=(s,k):
                continue
            a,b=pairs.get(key,{}),scores4.get(key,{})
            valid=identical and a and b and a["strict"]==b["strict"]=="True"
            decision="no pair"
            if valid:
                if a["pitches_mm"]!=b["pitches_mm"]:
                    decision="different grids"
                else:
                    decision=("lower" if float(b["high"])<float(a["low"]) else
                              "higher" if float(a["high"])<float(b["low"]) else "overlap")
            yield dict(board=board,seed=s,arm=k,same_pose_tracks_vias=identical,
                       source=stamp(source),copy=stamp(file),strict4=row["strict"],
                       axis=key[2],method=key[3],decision=decision,
                       **{field+str(i):r.get(field) for i,r in ((2,a),(4,b))
                          for field in ("pitches_mm","low","median","high")})


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    a=parser.parse_args()
    rows=[x for b in ("dimmer","bridge") for x in compare(a.root,b)]
    with a.out.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(Counter((r["board"],r["decision"]) for r in rows))
