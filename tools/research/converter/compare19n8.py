# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent M19n.8 replay and Pareto audit. Run in the KiCad environment."""
import argparse
from pathlib import Path
import json
import math
import numpy as np
from haslam.board.kicad_file import load
from haslam.stage import dispatch
from compare19n6 import verify, comparison
from verify19n5 import inspect_geometry


def metrics(row,board,power,*,extended=True):
    vals={"loop_nH":max(c["L_loop_nH"] for c in row["loops"]),
          "loop_mohm":max(c["R_loop_mohm"] for c in row["loops"])}
    for o in row["observations"]:
        key=o["id"]
        if key in ("loss.copper","loss.copper_ac","overshoot.peak","pickup.peak","supply.peak",
                   "loss.swnode","heat.track","temp.junction","cable_cm.v","drop.rail"):
            x=o["values"][0]
            if x is not None:
                vals[key]=max(vals.get(key,x),x)
    if not extended:
        for key in ("loss.swnode","heat.track","temp.junction","cable_cm.v","drop.rail"):
            vals.pop(key,None)
    vals["signal_vias"]=sum(1 for v in board.vias if v.net and v.net not in power)
    vals["signal_mm"]=math.fsum(math.dist(t.start,t.end) for t in board.tracks
                                if t.net and t.net not in power)
    return vals


def front(low,high):
    strict=(high[:,None,:]<low[None,:,:]).any(axis=2)
    weak=(high[:,None,:]<=low[None,:,:]).all(axis=2)
    return np.flatnonzero(~(strict & weak).any(axis=0))


def audit(proof,observed):
    keys=list(proof["samples"])
    if set(keys)!=set(observed):
        raise ValueError("unaccounted eligible board")
    if not keys:
        return dict(point=[],conservative=[],unresolved=[])
    axes=sorted(observed[keys[0]][0])
    def vector(row):
        if sorted(row)!=axes:
            raise ValueError("unmatched metrics")
        return [row[k] for k in axes]
    rows=[]
    for key in keys:
        series=proof["samples"][key][:]
        if key in proof["refined"]:
            series.append(proof["refined"][key])
        if key in proof.get("confirmed",{}):
            series.append(proof["confirmed"][key])
        measures=np.asarray(list(map(vector,observed[key])))
        np.testing.assert_allclose(measures,list(map(vector,series)),rtol=1e-9,atol=1e-12)
        changes=np.abs(np.diff(measures,axis=0))
        lo=measures[1:]-changes
        hi=measures[1:]+changes
        lower,upper=lo[-1].copy(),hi[-1].copy()
        if "confirmed" in proof and "pickup.peak" in axes:
            j=axes.index("pickup.peak")
            lower[j]=min(lo[:,j])
            upper[j]=max(hi[:,j])
        lower=np.maximum(lower,[-np.inf if k.startswith("converter.") else 0 for k in axes])
        if "bounds" in proof:
            np.testing.assert_allclose(np.stack([lower,upper],axis=1),
                                       [proof["bounds"][key][k] for k in axes],rtol=1e-9,atol=1e-12)
        rows.append((lower,upper,measures[-1]))
    lower,upper,current=np.stack(rows).transpose(1,0,2)
    robust=[keys[i] for i in front(lower,upper)]
    point=[keys[i] for i in front(current,current)]
    if set(robust)!=set(proof["front"]) or not set(point)<=set(robust):
        raise ValueError("frontier mismatch")
    return dict(point=point,conservative=robust,unresolved=proof["unresolved"])


def replay(root,human,out):
    out.mkdir(parents=True,exist_ok=True)
    base=load(human)
    anchors={f.ref for f in load(root/"in.kicad_pcb").footprints if f.locked and f.pads}
    power={n for c in dispatch.recognize(base) for n in c["nets"].values()}
    state=json.loads((root/"population.json").read_text())
    from functools import partial
    check=partial(verify,evidence_root=root)
    ref=check(base,human,anchors,out/"human.json",.24)
    observed={}
    for r in state["members"]:
        if not r.get("output"):
            continue
        k=r["tag"]
        d=root/k
        p=d/"out.kicad_pcb"
        if dispatch.digest(p)!=r["output"]:
            raise ValueError("changed board")
        row=check(base,p,anchors,out/(k+".dense.json"),.24)
        if not row["clean"] or not r["retained"]:
            continue
        if not comparison(row,ref)["matched"]:
            raise ValueError("excitation mismatch")
        for name in r["selected"].values():
            inspect_geometry(json.loads((d/"offers"/name).read_text()),p)
        series=[check(base,p,anchors,out/(k+".fine.json"),.32),row]
        if k in state["refined"]:
            series.append(check(base,p,anchors,out/(k+".target.json"),.18))
        if k in state.get("confirmed",{}):
            series.append(check(base,p,anchors,out/(k+".confirm.json"),.14))
        if not all(s["clean"] for s in series):
            raise ValueError("inconsistent replay")
        extended=any(key in state["samples"][k][0] for key in
                     ("loss.swnode","heat.track","temp.junction","cable_cm.v","drop.rail"))
        observed[k]=[metrics(s,load(p),power,extended=extended) for s in series]
        from haslam.stage import host_models
        if host_models.required(root):
            deck=json.loads((root/"power-model.json").read_text())
            from haslam.route.critical_recheck import fills_of
            extra,_=host_models.solve(load(p),fills_of(p),deck)
            for values in observed[k]:
                values.update(extra)
    print(json.dumps(audit(state,observed)))


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for arg in ("root","human","out"):
        parser.add_argument(arg,type=Path)
    args=parser.parse_args()
    replay(args.root,args.human,args.out)
