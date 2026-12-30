# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched, secondary contact-resolution diagnostic on an existing two-grid sweep."""
from __future__ import annotations
from pathlib import Path
from collections import Counter
import argparse
import math
import resource
import time
import numpy as np
import shapely as sh
import dc10 as d
import score10 as s
import gates12 as g
from gates12 import l, r, i, plain


def extra(pitches):
    fine, coarse = sorted(pitches)
    h = round(math.sqrt(fine*coarse),6)
    if not fine<h<coarse:
        raise ValueError("no representable additional pitch")
    return h


def gaps(shapes, pitch, phase):
    """Find electrode footprints that contain no Cartesian center at this shift."""
    rows=[]
    nodes=d.fv8._contacts(shapes)
    for sheet in shapes:
        metal=sh.union_all([sheet.metal]+[pad.shape for pad in sheet.contacts])
        for island in sh.get_parts(metal):
            touches=[p for p in sheet.contacts if island.intersection(p.shape).area>0]
            if len({nodes[p.name] for p in touches})<2:
                continue
            origin=np.array(island.bounds[:2])-(1.+np.array(phase))*pitch
            for p in touches:
                lo,hi=np.array(p.shape.bounds).reshape(2,2)
                (x0,y0),(x1,y1)=(np.ceil((lo-origin)/pitch).astype(int),
                                  np.floor((hi-origin)/pitch).astype(int)+1)
                x=origin[0]+np.arange(x0,x1)*pitch
                y=origin[1]+np.arange(y0,y1)*pitch
                if np.any(sh.intersects_xy(p.shape,x[None,:],y[:,None])):
                    continue
                center=(lo+hi)*.5
                nearest=origin+np.round((center-origin)/pitch)*pitch
                rows.append(dict(kind="via" if p.name.startswith("via:") else "pad",
                                 span_mm=(hi-lo).tolist(),
                                 closest_to_center_mm=float(np.linalg.norm(nearest-center))))
    return rows


def diagnose(board,fills,cfg,prior):
    missing=[]
    for mode in ("rails","overlay_rails"):
        for rail,v in prior.get(mode,{}).items():
            for result in v["samples"]:
                if result.get("error")!="unresolved contact, refine":
                    continue
                metal=fills if mode=="rails" else d.quantization(fills)[0]
                pins={token:0. for t in cfg["sense"].values() if t["net"]==rail
                      for token in (t["positive"],t["negative"])}
                electrodes={**pins,**cfg["loads"][rail]}
                models,links=d.fv8.net_model(d.fv_input(metal),board,rail,electrodes)
                if result["contact"]=="wall":
                    models=d.wall(models,board.vias)
                phase=result["phase"]
                h=result["pitch_mm"]
                new=extra(prior["pitches_mm"])
                missing.append(dict(mode=mode,contact=result["contact"],phase=phase,pitch_mm=h,
                                    coarse_gaps=gaps(models,h,phase),
                                    intermediate_gaps=gaps(models,new,phase)))
    return missing


def merge(first, second):
    fine=min(first["pitches_mm"]); new=extra(first["pitches_mm"])
    assert second["pitches_mm"]==[new]
    for key in ("thickness_mm","rho_ohm_mm","barrel_wall_mm","overlay"):
        assert first[key]==second[key]
    result=dict(first,pitches_mm=[new,fine],complete=True)
    for table in ("rails","overlay_rails"):
        if table not in first:
            assert table not in second
            continue
        assert set(first[table])==set(second[table])
        result[table]={}
        for name,old in first[table].items():
            q=second[table][name]
            assert q["injection_A"]==old["injection_A"]
            rows=q["samples"]+[t for t in old["samples"] if t["pitch_mm"]==fine]
            valid=not old.get("error") and not q.get("error") and all("error"not in t for t in rows)
            result[table][name]=dict(old,samples=rows,complete=valid)
            result["complete"] &= valid
    if result["complete"]:
        score=s.finite_volume(result)
        return dict(complete=True,pitches_mm=[new,fine],metrics=score)
    return dict(complete=False,pitches_mm=[new,fine])


def check(root,folder,out,boards,diagnostic=False):
    pin=g.pin(folder)
    labels=g.frozen(root,root/"audit.json")
    jobs={rec["job"]:(row,rec)for row,rec in labels if rec["board"]in boards}
    out.mkdir(exist_ok=True,parents=True)
    for job,(row,rec) in jobs.items():
        own=root/job
        prior=r.read_cached(own,pin["dc"],job,"dc")
        if not prior:continue
        h=extra(prior["pitches_mm"])
        stamp=dict(schema="supplementary.contact/12",job=job,board=rec["board"],program=l.sha(__file__),
                   original=l.sha(own/"dc.json"),prior_complete=prior["complete"],added_mm=h)
        path=out/(job+".json")
        if path.exists():
            old=g.readpacket(path)
            assert all(old[k]==v for k,v in stamp.items())
            continue
        start=time.perf_counter(); cpu=time.process_time()
        native=r.read_cached(own,pin["native"],job,"native")
        assert native["strict"]
        _,board,fills=r.native_sources(own,native)
        cfg=i.inputs(row["data"],board)
        causes=diagnose(board,fills,cfg,prior)
        if diagnostic:
            if causes:
                print(rec["board"],row["arm"],row["id"],h,len(causes),causes[0]["coarse_gaps"][:1],
                      "new empty electrodes",sum(len(a["intermediate_gaps"]) for a in causes),flush=True)
            continue
        scan=plain(d.dc_study(board,fills,cfg,pitches=[h]))
        updated=merge(prior,scan)
        result=dict(**stamp,diagnostic=causes,sweep=scan,supplement=updated,
                    elapsed_s=time.perf_counter()-start,cpu_s=time.process_time()-cpu,
                    peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        g.save(path,plain(result))
        print(rec["board"],rec["arm"],rec["id"],"primary",prior["complete"],
              "additional",updated["complete"],round(result["elapsed_s"],1),flush=True)

if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("root",type=Path)
    cli.add_argument("plan",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("boards",nargs="+")
    cli.add_argument("--diagnostic",action="store_true")
    a=cli.parse_args()
    check(a.root,a.plan,a.out,set(a.boards),a.diagnostic)
