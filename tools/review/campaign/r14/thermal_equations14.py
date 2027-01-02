# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent sparse-LU control on every accepted thermal grid in a replay."""
import argparse
import csv
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter

from haslam_review.review import __version__, heat, heat_mesh
from haslam_review.review.session import Session


def read(p):
    return json.loads(p.read_bytes())


def stamp(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def scope(d):
    menu=read(d/"heat.json")
    spec=menu["checks"]["heat"]
    if ("film" in menu or "switching" in menu["checks"] or
            spec["solver"]!="layered" or spec["pin_sharing"]!="area_and_equal"):
        raise ValueError("unsupported control")
    return menu,spec


def direct(d,arm,out):
    resource.setrlimit(resource.RLIMIT_AS,(1400*1024**2,)*2)
    menu,spec=scope(d)
    pcb=Path(menu["boards"][arm])
    experiment=read(d/"run/screen.json")
    snapshot=Session().snapshot(pcb)
    board=stamp(pcb)
    if (board!=snapshot.saved.board_sha256 or board!=experiment["board_sha256"][arm]
            or board!=out.stem):
        raise ValueError("wrong saved board")
    if arm in menu.get("refill_records",{}):
        snapshot=snapshot.with_refill(menu["refill_records"][arm])
    field={key:{"injection_A":values} for key,values in menu["loads"].items()}
    h=menu["pitch_mm"]
    films=heat.validate(spec)
    surface=heat_mesh.geometry(snapshot)
    t=perf_counter()
    first=heat._capacity_sample(snapshot,spec,films,surface,field,{},h,True)
    second=first["refinement"]
    levels=[first,second]
    if "error" in second or second["same_mesh"] or not second["denser"]:
        raise ValueError("missing grid")
    # Recreate a third level only when it was actually requested.
    extension=experiment["confirmation"].get(arm,{}).get("thermal")
    if isinstance(extension,dict):
        third=heat._confirm_sample(snapshot,spec,films,surface,field,{},h/4,second)
        if (third["triangles"]!=extension["triangles"] or
                not isclose(third["peak_board_C"],extension["peak_board_C"],rel_tol=1e-10)):
            raise ValueError("inconsistent replay")
        levels.append(third)
    iterative_s=perf_counter()-t
    data=[]
    lu={k:v for k,v in spec.items() if k!="solver"}
    for i,base in enumerate(levels):
        t=perf_counter()
        ref=heat.sample(snapshot,lu,films,surface,field,{},h/(2**i),fine=i==1,
                        grid=base["thermal_grid"])
        lu_s=perf_counter()-t
        if (base["mesh_sha256"]!=ref["mesh_sha256"] or
                base["contact_support"]!=ref["contact_support"] or
                base["pin_sharing"]["status"]!="ok" or ref["pin_sharing"]["status"]!="ok"):
            raise ValueError("different discrete problem")
        for mode in ("area","equal"):
            a,b=(base,ref) if mode=="area" else (base["pin_sharing"]["equal"],ref["pin_sharing"]["equal"])
            if (a["mesh_sha256"]!=b["mesh_sha256"] or "linear_solver" in b or
                    not isclose(a["board_W"],b["board_W"],rel_tol=1.e-12) or
                    a["contact_rise_K"].keys()!=b["contact_rise_K"].keys()):
                raise ValueError("different source or solver")
            delta=max(abs(a["contact_rise_K"][k]-v) for k,v in b["contact_rise_K"].items())
            info=a["linear_solver"]
            data.append(dict(pcb=board,grid=i,mesh=a["mesh_sha256"],heat_input=mode,
                triangles=base["triangles"],nodes=base["nodes"],electrical_mm=h/2**i,
                thermal_mm=base["thermal_grid"]["step_mm"],part_and_board_W=a["board_W"],
                iterative_K=a["peak_rise_K"],lu_K=b["peak_rise_K"],
                peak_diff_K=abs(a["peak_rise_K"]-b["peak_rise_K"]),max_contact_diff_K=delta,
                pcg_balance=a["balance"],direct_balance=b["balance"],
                residual=info["relative_residual"],direct_node_residual=b["residual"],
                iteration=info["iterations"],restart_iteration=info.get("residual_restart"),
                restart_defect=info.get("restart_defect"),pair_lu_s=lu_s if mode=="area" else None,
                all_iterative_s=iterative_s if i==0 and mode=="area" else None,
                peak_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
    with out.open("x") as f:
        json.dump(data,f,allow_nan=False)


def check(work,out,board):
    if __version__!="0.12.8":
        raise ValueError("use the corresponding installed wheel")
    out.mkdir()
    cases={}
    jobs=[]
    for d in sorted(work.glob(board+"-*/heat.json")):
        menu,spec=scope(d.parent)
        for k,p in menu["boards"].items():
            key=stamp(p)
            fixed=menu["loads"],spec,menu["pitch_mm"]
            if key in cases:
                if cases[key]!=fixed:
                    raise ValueError("aliased copper under different heat conditions")
                continue
            cases[key]=fixed
            jobs.append([d.parent,k,key])
    results=[]
    for d,k,key in jobs:
        print(d.name,k,key[:10],flush=True)
        target=out/(key+".json")
        subprocess.run([sys.executable,"-I",str(Path(__file__).resolve()),str(d),str(target),
                        "--arm",k],check=True)
        results.extend(read(target))
    with (out/"controls.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(results[0]))
        w.writeheader()
        w.writerows(results)
    print("artifacts",len(cases),"systems",len(results))
    for k in ("peak_diff_K","max_contact_diff_K","residual","direct_node_residual","peak_KiB"):
        print(k,max(r[k] for r in results))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--arm")
    p.add_argument("--board",default="register")
    a=p.parse_args()
    if a.arm:
        direct(a.work,a.arm,a.out)
    else:
        check(a.work,a.out,a.board)
