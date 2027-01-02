# SPDX-License-Identifier: GPL-3.0-or-later
"""Report signed transfer at specified excitations on matched full-solver meshes.

Each axis stays in its own units. No coherent sum is implied. These
quasistatic field coefficients cannot predict emissions or system response.
"""
from argparse import ArgumentParser
from collections import Counter
from math import fsum,isfinite,isclose
from pathlib import Path

from compare14 import (SMALL,LARGE,eligible,reference,support,
                       validated,write,read)


def ratio(x,bound):
    if not isfinite(bound) or bound<=0 or not isfinite(x):
        raise ValueError("invalid passive normalization")
    return abs(x)/bound


def observe(c,amp,didt):
    values=dict(magnetic_V=didt*c["copper_mutual_H"],common_V=amp*c["shared_ohm"])
    for key,ref in (("magnetic_V","inductive_V"),("common_V","shared_V")):
        if not isclose(values[key],c[ref],rel_tol=1e-12,abs_tol=1e-19):
            raise ValueError("different loop excitation")
    for tag,a,dual,n in (("magnetic","copper_mutual_H","reciprocal_H","energy_bound_H"),
                         ("common","shared_ohm","reciprocal_ohm","passivity_bound_ohm")):
        values[tag+"_fraction"]=ratio(c[a],c[n])
        values[tag+"_reciprocity_residual"]=ratio(c[a]-c[dual],c[n])
    return values


def electrostatic(f,net,sink):
    out={}
    for family,row in (f.get("electrical") or {}).items():
        source=row.get("sources",{}).get(net)
        if source is None:
            continue
        v=source["victims"][sink]
        prefix="electric_"+family+"_"
        if v["physical_pair"] and source["physical_column"]:
            out[prefix+"receiver_C_per_V"]=v["induced_C_per_V"]
            out[prefix+"external_C_per_V"]=source["world_F"]
            out[prefix+"fraction"]=ratio(v["induced_C_per_V"],v["passivity_bound_F"])
            out[prefix+"reciprocity_residual"]=ratio(
                v["induced_C_per_V"]-v["reverse_C_per_V"],v["passivity_bound_F"])
        out[prefix+"solver_residual"]=source["residual"]
    return out


def points(r,scope,spec,net,sink):
    q=r.get("measurements",{}).get(scope,{})
    grid=support(q)
    if not grid:
        return []
    seen=set()
    detail=[]
    (name,signal),=spec["loops"].items()
    for mm in grid:
        f,=[f for k,f in r["fields"].items() if float(k)==mm]
        if f["mesh"] in seen:
            raise ValueError("repeated mesh")
        seen.add(f["mesh"])
        single=dict(pitch_mm=mm,mesh=f["mesh"],terminal=not f.get("terminal_error"),
                   thermal=f.get("thermal") is not None,electric=not f.get("electric_error"))
        if single["terminal"]:
            x=f["loops"][name]
            k=observe(x["coupling"],signal["current_A"],signal["di_dt_A_per_s"])
            single.update(k,kcl_relative=f["kcl"],energy_relative=f["energy"])
        if single["electric"]:
            single.update(electrostatic(f,net,sink))
        if single["thermal"]:
            tr=f["thermal"]
            if not isclose(tr["part_W"],fsum(spec["watts"].values()),rel_tol=1e-12,abs_tol=1e-16):
                raise ValueError("different component powers")
            single["heat_balance"]=tr["energy_relative"]
        detail.append(single)
    return detail


def ranges(details):
    if len(details)<2:
        return {}
    out={}
    for tag in ("magnetic_V","common_V","electric_panel_receiver_C_per_V",
                "electric_coverage_receiver_C_per_V"):
        if all(tag in p for p in details):
            a,b=min(p[tag] for p in details),max(p[tag] for p in details)
            out.update({tag+"_min":a,tag+"_max":b,tag+"_crosses_zero":a<=0<=b})
    return out


def process(path,scope):
    d=validated(path/"judgments.json")
    root=Path(__file__).resolve().parent
    probes=read(root/"sources14.json")
    board={v["name"]:v for v in read(root/"terminals14.json").values()}
    memo={}
    for r in d["records"]:
        if not (eligible(r) or reference(r)) or scope=="all" and r["arm"]=="human":
            continue
        b=r["board"]
        src,=probes[b]["sources"]
        sink,=src["victims"]
        cfg=board[b]
        data=points(r,scope,cfg,src["net"],sink)
        key=b,r["artifact_sha"]
        if key in memo:
            if memo[key]!=data:
                raise ValueError("inconsistent repeat")
            continue
        memo[key]=data
        loop,=cfg["loops"].values()
        base=dict(study=path.name,scope="generated" if scope=="all" else "paired",
                  board=b,artifact=key[1],human=r["arm"]=="human",strict=eligible(r),
                  current_A=loop["current_A"],di_dt_A_per_s=loop["di_dt_A_per_s"])
        yield dict(base,grids=len(data),**ranges(data)),[dict(base,**p) for p in data]


def main(grade,out,partial):
    files=[]
    for b in sorted(SMALL|LARGE):
        p=grade/("both-"+b)
        if not partial or (p/"judgments.json").is_file():
            files.append(p)
    ranges_list,details=[],[]
    for p in files:
        for scope in ("paired","all"):
            for a,prob in process(p,scope):
                ranges_list.append(a)
                details.extend(prob)
    out.mkdir()
    write(out/"coupling.csv",ranges_list)
    write(out/"observations.csv",details)
    d=[q for q in details if q["scope"]=="paired"]
    print("paired probes",len(d))
    for k in sorted({k for q in d for k in q if k.endswith(("fraction","residual","relative","balance"))}):
        obs=[r[k] for r in d if k in r]
        print(k,len(obs),max(obs))
    print("crossings",dict(Counter(k for q in ranges_list if q["scope"]=="paired"
                                 for k,v in q.items() if k.endswith("crosses_zero") and v)))


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("grade",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--partial",action="store_true")
    main(**vars(ap.parse_args()))
