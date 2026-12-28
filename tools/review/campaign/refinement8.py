# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure the public geometry against a fixed Cartesian witness at finer pitches.

Run after fv8_audit.py --cards from the same campaign with the public source
checkout. Repeated meshes are recorded and excluded from extra levels.
"""
import argparse
from collections import Counter
import math
from pathlib import Path
from statistics import mean,median
from time import perf_counter

from fixtures8 import read,save
from fv8_audit import checked,sha
from haslam.physics import copper_sheet
from haslam.review.dc import Snapshot,_mesh

PITCHES=(.5,.25,.125,.0625,.03125,.015625)


def sample(snapshot,net,drive,h,adaptive):
    start=perf_counter()
    b=snapshot.board
    count=Counter(k for k,g,l in snapshot.pads[net])
    if any(count[k]!=1 for k in drive):
        raise ValueError("ambiguous input")
    contacts=[(k if count[k]==1 else f"{k}#{i}",g,l) for i,(k,g,l) in enumerate(snapshot.pads[net])]
    amps=math.fsum(v for v in drive.values() if v>0)
    dist={k:v/amps for k,v in drive.items() if v}
    r=copper_sheet.evaluate(net,b.tracks,b.vias,contacts,snapshot.fills.get(net,{}),
          dist,snapshot.thickness,b.stackup.thickness,dict.fromkeys(snapshot.z,0.),
          pitch=h,z=snapshot.z,adaptive=adaptive,electrical_only=True,loss_map="review")
    stamp=_mesh((l,xy) for l,xy,j,w in r["density"])
    p=r["power"]*amps*amps
    if not adaptive and h==.25:
        direct=snapshot.solve(net,drive,pitch=h)
        if direct["mesh_sha256"]!=stamp["mesh_sha256"] or not math.isclose(p,direct["loss_W"],rel_tol=1.e-10):
            raise ValueError("public reference drift")
    return dict(**stamp,pitch_mm=h,loss_W=p,drop_V=r["drop"]*amps,s=perf_counter()-start,nodes=r["nodes"])


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("witness",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--checks",type=Path)
    args=p.parse_args()
    data=read(args.witness)
    rows=[]
    for r in data["rows"]:
        key,arm,net=(r[k] for k in ("key","arm","net"))
        source=checked(Path("."),args.checks,key,arm)
        if r["board_sha256"]!=sha(source.board) or not r["estimate_W"]>0:
            raise ValueError("unmatched FV reference")
        drive=read(source.loads)[net]
        board=Snapshot(source.board)
        for adaptive in (False,True):
            used=set()
            for h in PITCHES:
                info=dict(key=key,arm=arm,net=net,adaptive=adaptive,pitch_mm=h,
                          reference_W=r["estimate_W"],reference_V=mean(r["fv_V"][-2:]))
                try:
                    row=sample(board,net,drive,h,adaptive)
                except (copper_sheet.Unsupported,copper_sheet.OpenCircuit) as exc:
                    rows.append(dict(info,unavailable=str(exc)))
                    break
                if row["mesh_sha256"] in used:
                    rows.append(dict(info,repeated=True))
                    break
                used.add(row["mesh_sha256"])
                rows.append(dict(info,**row,gap_pct=100*(row["loss_W"]/info["reference_W"]-1),
                                 drop_gap_pct=100*(row["drop_V"]/info["reference_V"]-1)))
        print(key,arm,net,len(rows),flush=True)
    summary=[]
    for adaptive in (False,True):
        by_rail={}
        for h in PITCHES:
            active=[r for r in rows if r["adaptive"]==adaptive and r["pitch_mm"]==h and "gap_pct" in r]
            for r in active:
                by_rail[(r["key"],r["arm"],r["net"])]=r
            if not active:
                continue
            latest=list(by_rail.values())
            summary.append(dict(adaptive=adaptive,pitch_mm=h,new=len(active),available=len(latest),
                max_abs_pct=max(abs(r["gap_pct"]) for r in latest),
                median_abs_pct=median(abs(r["gap_pct"]) for r in latest),
                median_drop_abs_pct=median(abs(r["drop_gap_pct"]) for r in latest),
                max_drop_abs_pct=max(abs(r["drop_gap_pct"]) for r in latest),
                median_s=median(r["s"] for r in active)))
            print(summary[-1],flush=True)
    save(args.out,dict(witness=sha(args.witness),rows=rows,summary=summary))


if __name__=="__main__":
    main()
