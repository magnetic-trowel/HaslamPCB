# SPDX-License-Identifier: GPL-3.0-or-later
"""Full electrostatic panel columns for prescribed common-mode sensitivity.

All quantities refer to a fixed-potential receiver. This does not solve the
feedback divider impedance, phase, bootstrap delays or the control loop.
"""
from __future__ import annotations

import argparse
import itertools
import math
from pathlib import Path
from time import perf_counter

import cold8
import measure9 as m
import verify


def specification(path, switches):
    d = cold8.read(path)
    groups = []
    for key in ("followers","victims"):
        names = d.get(key, [])
        if not isinstance(names,list) or not all(isinstance(n,str) and n for n in names):
            raise ValueError("invalid observer group")
        groups.extend(names)
    if len(groups) != len(set(groups)) or set(groups) & set(switches):
        raise ValueError("ambiguous driven and observed net sets")
    if not d.get("source") or not d.get("assumptions"):
        raise ValueError("missing observer evidence")
    if d.get("followers") and len(switches) != 1:
        raise ValueError("bootstrap tracking requires an identified source")
    return d


def sensitivity(columns, source, observers, point):
    """Return Maxwell submatrix and two idealized simultaneous-drive scenarios."""
    follow, victims = observers.get("followers",[]), observers.get("victims",[])
    nodes = [source,*follow,*victims]
    matrix = {i:{j:columns[j]["column_F"][i] for j in nodes} for i in nodes}
    differences = []
    for i,j in itertools.combinations(nodes,2):
        a,b = matrix[i][j], matrix[j][i]
        differences.append(dict(first=i, second=j, delta_F=abs(a-b),
            relative=abs(a-b)/max(abs(a),abs(b)) if a or b else 0.,
            physical_sign=a<=0 and b<=0))
    cases = {}
    v, f = point["swing_V"], point["frequency_Hz"]
    dvdt = v / min(point["rise_s"], point["fall_s"])
    for tag, moving in [("fixed",[source])]+([("tracking",[source,*follow])] if follow else []):
        slopes = {n:math.fsum(matrix[n][k] for k in moving) for n in nodes}
        equivalent = math.fsum(slopes[n] for n in moving)
        if not m.positive(equivalent):
            raise ValueError("non-positive modal capacitance")
        feedback = {}
        for n in victims:
            mutual = slopes[n]
            feedback[n] = dict(signed_F=mutual, absolute_C_per_edge=abs(mutual)*v,
                               fixed_potential_peak_A=abs(mutual)*dvdt,
                               physical_sign=all(matrix[n][k]<=0 for k in moving))
        cases[tag] = dict(moving=moving, charge_gradient_F=slopes, equivalent_F=equivalent,
                          group_swing_scale_W=equivalent*v*v*f, feedback=feedback)
    return dict(matrix_F=matrix, reciprocity=differences, cases=cases)


def evaluate(es, drives, observers, points, known=None):
    nets = list(drives)+observers.get("followers",[])+observers.get("victims",[])
    columns = dict(known or {})
    for n in nets:
        if n not in columns:
            columns[n] = m.electrostatics(es,n)
    return dict(columns=columns, excitation={sw:sensitivity(columns,sw,observers,points[sw])
                                             for sw in drives})


def study(folder, observed, pitch):
    tic = perf_counter()
    path = folder/"native"/"board.kicad_pcb"
    e = cold8.read(folder/"evidence.json")
    sha = verify.sha(path)
    if sha != e["native"]["refilled_sha256"]:
        raise ValueError("unsealed geometry")
    cfg = e["config"]
    observers = specification(observed, cfg["drives"])
    b,fills = m.read_board(path)
    b, changes = m.model_board(b,cfg)
    b.stackup,_,_ = m.evaluate.assume_stackup(b)
    bm = m.BoardMesh(str(path),m.evaluate.board_window(b),pitch,nsub=2,b=b,fills=fills)
    result = dict(source=sha, observers=observers, observers_sha256=verify.sha(observed),
                  topology=bm.topology, model_inputs=changes, pitch_mm=bm.m.pitch)
    for name, partial in (("full",False),("partial",True)):
        es = m.capacitive._solver(b,bm,partial)
        result[name] = evaluate(es, cfg["drives"], observers, cfg["points"]["nominal"])
    result.update(seconds=perf_counter()-tic)
    return verify.plain(result)


def entries(index, cache, manifest, only, seeds, arm):
    if verify.sha(manifest)!=cold8.read(index)["manifest_sha256"]:
        raise ValueError("manifest changed")
    for row in cold8.read(index)["candidates"]:
        if row["arm"]!=arm or (only and row["board"] not in only) or (seeds and row["seed"] not in seeds):
            continue
        match, = [x for x in cold8.read(manifest) if x["board"]==row["board"] and
                   x["seed"]==row["seed"] and x["arm"]==row["arm"] and
                   verify.sha(Path(x["file"]))==row["pcb_sha256"]]
        folder = cache/row["code"]
        receipt = cold8.read(folder/"receipt.json")
        if (verify.sha(folder/"evidence.json")!=receipt["evidence_sha256"]
                or cold8.digest(receipt["key"])!=row["code"]):
            raise ValueError("verification record changed")
        yield row,folder,Path(match["data"])/"observations.json"


def args(description):
    cli = argparse.ArgumentParser(description=description)
    cli.add_argument("index",type=Path)
    cli.add_argument("cache",type=Path)
    cli.add_argument("manifest",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("--pitch-mm",type=float,nargs="+",default=(.30,.20,.15,.10))
    cli.add_argument("--arm",default="r8-input")
    cli.add_argument("--seed",type=int,nargs="+")
    cli.add_argument("--only",nargs="+")
    return cli


if __name__=="__main__":
    a = args(__doc__).parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    for row,folder,observed in entries(a.index,a.cache,a.manifest,a.only,a.seed,a.arm):
        for pitch in a.pitch_mm:
            z = study(folder, observed, pitch)
            name = f'{row["board"]}-{row["seed"]}-{row["code"][:8]}-{pitch}'
            cold8._write(a.out/(name+".json"),z)
            for model in ("full","partial"):
                q = next(iter(z[model]["excitation"].values()))
                print(name, model, "C_fF, feedback_fF, peak_uA",
                      [(tag,round(c["equivalent_F"]*1e15,3),
                       [(k,round(t["signed_F"]*1e15,4),round(t["fixed_potential_peak_A"]*1e6,4))
                        for k,t in c["feedback"].items()]) for tag,c in q["cases"].items()],
                       "reciprocity fF",max((r["delta_F"]*1e15 for r in q["reciprocity"]),default=0.),
                       flush=True)
