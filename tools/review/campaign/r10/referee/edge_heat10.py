# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplement the frozen public DC-only field ledgers with cut-cell heat solves.

Run 'bind' with the original backend. Run 'study' with only the indicated
thermal files changed. Never upgrade the primary receipt or exclude a failure.
"""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from hashlib import sha256
import math
from pathlib import Path
import time

import numpy as np

import lock10 as lock
import run10

FILES=("em/kicad.py","em/thermal.py","excite/heat.py")


def sources():
    import haslam
    base=Path(haslam.__file__).resolve().parent
    return {str(p.relative_to(base).as_posix()):lock.sha(p) for p in sorted(base.rglob("*.py"))
            if "review" not in p.relative_to(base).parts}


def matched(audit,root):
    manifest=lock.read(root/"manifest.json")
    rows=lock.read(audit)
    if lock.seal(rows)!=manifest:
        raise ValueError("changed experiment inputs")
    jobs={rec["job"]:(r,rec) for r,rec in zip(rows,manifest["rows"],strict=True)}
    return manifest["manifest_sha256"],jobs


def bind(audit,root,out):
    run10.independent()
    digest,jobs=matched(audit,root)
    codes={s:run10.fingerprint(s) for s in ("native","field")}
    plan={}
    for key in sorted(jobs):
        path=root/key
        native=run10.read_cached(path,codes["native"],key,"native")
        if not native["strict"]:
            continue
        field=run10.read_cached(path,codes["field"],key,"field")
        if not field or len(field["grids"])<2 or field["inputs"]["drives"]:
            raise ValueError("this supplement requires two DC-only meshes")
        messages=[]
        for grid in field["grids"]:
            terminal=grid["terminal"]
            if "thermal" not in terminal:
                messages.append(terminal["thermal_error"])
        plan[key]=dict(errors=messages,files={s:lock.sha(path/(s+".json")) for s in codes})
    if out.exists():
        raise ValueError("use a new plan path")
    lock.write(out,dict(program=lock.sha(__file__),manifest=digest,codes=codes,
                        backend=run10.backend(),source=sources(),jobs=plan))
    print(len(jobs),len(plan),sum(bool(v["errors"]) for v in plan.values()),lock.sha(out))


def balance(loss,part,actual,area,film,temperature):
    """Audit sources, then sum convection on each external face independently."""
    declared=loss+math.fsum(part.values())
    q=float(np.sum(actual))
    if not (math.isfinite(q) and q>0 and np.all(actual>=0) and
            math.isclose(q,declared,rel_tol=1e-10,abs_tol=0)):
        raise ArithmeticError("unconserved thermal input")
    convection=float(film*np.sum((temperature[0]+temperature[-1])*area))
    residual=abs(convection-q)/q
    if not (np.isfinite(temperature).all() and np.min(temperature)>=-1e-9 and
            math.isfinite(residual) and residual<=1e-6):
        raise ArithmeticError("thermal balance failed")
    return dict(injected_W=q,to_air_W=convection,energy_relative=residual,
                rise_K=float(temperature.max()))


def solve(bm,branches,dc,settings):
    import fields10 as f
    import shapely as sh
    m=bm.m
    legacy=f.heat._substrate_mask(m,bm.b)
    lamina=f.heat.substrate_cells(bm)
    air=settings["h_W_m2K"]
    model=f.thermal.Thermal(m,bm.b.stackup.gaps,h=air,substrate=lamina)
    outline=sh.union_all(bm.b.outline)
    holes=sh.union_all(list(f.heat._nonplated_holes(bm.b)))
    actual_area=outline.difference(holes).area
    area=float(np.sum(model.face_area_m2))*1e6
    if not (actual_area>0 and math.isclose(actual_area,area,rel_tol=1e-9)):
        raise ArithmeticError("laminate area disagrees with mechanical outline")
    copper=branches.joule(dc.power)
    if not math.isclose(float(copper.sum()),dc.values["loss_W"],rel_tol=1e-10):
        raise ArithmeticError("lost branch power")
    parts=np.zeros_like(copper)
    for ref,watts in settings.get("part_W",{}).items():
        if not watts:
            continue
        mask=np.zeros_like(copper,dtype=bool)
        for token,pads in bm.pads.items():
            if bm.fp_of[token].ref!=ref:
                continue
            for layer,g,pad in pads:
                l=bm.li[layer]
                mask[l]|=m.cells_under(l,g,pad.net)
        mask[:,~lamina.active]=False
        if not mask.any():
            raise ValueError("unresolved part contact")
        parts[mask]+=watts/int(mask.sum())
    q=parts+copper
    result=balance(dc.values["loss_W"],settings.get("part_W",{}),q,model.face_area_m2,
                   air,model.solve(q))
    return dict(**result,old_excluded_copper_W=float(copper[:,~legacy].sum()),
                partial_cells=int(np.sum((lamina.area>0)&(lamina.area<1))),
                outline_relative=abs(area-actual_area)/actual_area)


def measure(path,board,fills,cfg,grid):
    import fields10 as f
    f.canonical_order(board)
    board.stackup,_,_=f.evaluate.assume_stackup(board)
    msize=grid["pitch_mm"]
    nsub=grid["nsub"]
    bm=f.BoardMesh(str(path),f.evaluate.board_window(board),msize,nsub=nsub,
                   b=board,fills=fills,topology="check")
    m=bm.m
    if (grid["mesh_sha256"]!=sha256(m.lab.tobytes()+m.cov.tobytes()).hexdigest()
        or bm.n_bridges or any(bm.topology[k] for k in ("splits","joins","unresolved"))):
        raise ValueError("changed electrical geometry")
    before=grid["terminal"]
    with f.em.Operator.temporary_kernels():
        ports,branches=f.ports(bm,cfg,nsub)
        dc,=ports([{k:i for row in cfg["loads"].values() for k,i in row.items()}],0.)
    delta=abs(dc.values["loss_W"]/before["dc"]["loss_W"]-1)
    if not delta<=f.SOLVE_TOL:
        raise ArithmeticError("changed electrical dissipation")
    row=dict(pitch_mm=msize,mesh_sha256=grid["mesh_sha256"],dc_relative=delta,
             copper_W=dc.values["loss_W"],before_K=before.get("thermal",{}).get("rise_K"),
             previous_error=before.get("thermal_error"))
    try:
        row.update(solve(bm,branches,dc,cfg["thermal"]))
    except (ArithmeticError,ValueError) as exc:
        row["error"]=str(exc)
    return row


def job(item, *, root,out,plan,stamp):
    run10.independent()
    import inputs10
    from verify import plain
    tic=time.perf_counter()
    key,(row,rec)=item
    folder=root/key
    target=out/(key+".json")
    if rec!=lock.bind(row):
        raise ValueError("changed layout")
    for stage,digest in plan["jobs"][key]["files"].items():
        if lock.sha(folder/(stage+".json"))!=digest:
            raise ValueError("changed sealed result")
    native,field=[run10.read_cached(folder,plan["codes"][s],key,s) for s in ("native","field")]
    path,board,fills=run10.native_sources(folder,native)
    cfg=inputs10.inputs(row["data"],board)
    if not native["strict"] or plain(cfg)!=field["inputs"] or cfg["drives"]:
        raise ValueError("changed eligibility or excitation")
    if target.exists():
        record=lock.read(target)
        if (record.pop("sha256")!=lock.digest(record) or record["experiment"]!=stamp or
                record["job"]!=key):
            raise ValueError("inconsistent supplemental receipt")
        return record
    rows=[measure(path,board,fills,cfg,g) for g in field["grids"]]
    run10.independent()
    record=plain(dict(job=key,experiment=stamp,board=rec["board"],grids=rows,
                      seconds=time.perf_counter()-tic))
    print(key[:10],rec["board"],[r.get("error",round(r.get("rise_K",0.),5)) for r in rows],
          round(record["seconds"],2),flush=True)
    lock.write(target,dict(record,sha256=lock.digest(record)))
    return record


def summary(records):
    grids=[g for record in records for g in record["grids"]]
    ok=[g for g in grids if "rise_K" in g]
    previous=[r for r in records if any(g["previous_error"] for g in r["grids"])]
    def both(r):
        return all("rise_K" in g for g in r["grids"])
    def max_value(key):
        return max((g[key] for g in ok),default=None)
    spread=[max(g["rise_K"] for g in r["grids"])-min(g["rise_K"] for g in r["grids"])
            for r in records if both(r)]
    return dict(saved=len(records),previously_incomplete=len(previous),
                now_complete=sum(map(both,records)),recovered=sum(map(both,previous)),
                resolutions=len(grids),resolved=len(ok),errors=Counter(g["error"] for g in grids if "error" in g),
                maximum_excluded_copper_W=max_value("old_excluded_copper_W"),
                maximum_electrical_change=max_value("dc_relative"),maximum_energy_error=max_value("energy_relative"),
                maximum_area_error=max_value("outline_relative"),
                maximum_shift_K=max((abs(g["rise_K"]-g["before_K"]) for g in ok if g["before_K"] is not None),default=None),
                maximum_grid_spread_K=max(spread,default=None),
                median_grid_spread_K=float(np.median(spread)) if spread else None,
                worker_seconds=math.fsum(r["seconds"] for r in records))


def study(audit,root,out,path,expected,workers):
    run10.independent()
    if lock.sha(path)!=expected:
        raise ValueError("wrong plan")
    plan=lock.read(path)
    manifest,jobs=matched(audit,root)
    current=sources()
    changed={k for k in current.keys()|plan["source"].keys() if current.get(k)!=plan["source"].get(k)}
    if (manifest!=plan["manifest"] or lock.sha(__file__)!=plan["program"] or changed!=set(FILES) or
            run10.backend()["versions"]!=plan["backend"]["versions"]):
        raise ValueError("changed inputs, software or evaluator")
    stamp=dict(plan_sha256=expected,field=run10.fingerprint("field"),
               changes={p:current[p] for p in FILES})
    out.mkdir(parents=True,exist_ok=True)
    task=partial(job,root=root,out=out,plan=plan,stamp=stamp)
    order=sorted(plan["jobs"],key=lambda k:not plan["jobs"][k]["errors"])
    with ProcessPoolExecutor(workers) as pool:
        rows=list(pool.map(task,[(k,jobs[k]) for k in order]))
    if matched(audit,root)[0]!=manifest or current!=sources() or lock.sha(__file__)!=plan["program"]:
        raise ValueError("changed inputs during run")
    stats=summary(rows)
    print(stats)
    by_family={n:summary([r for r in rows if r["board"]==n]) for n in sorted({r["board"] for r in rows})}
    lock.write(out/"heat-summary.json",dict(**stamp,manifest=manifest,totals=stats,families=by_family))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("action",choices=("bind","study"))
    for arg in ("audit","root","plan"):
        p.add_argument(arg,type=Path)
    p.add_argument("--out",type=Path)
    p.add_argument("--expected")
    p.add_argument("--workers",type=int,default=2)
    a=p.parse_args()
    if a.action=="bind":
        bind(a.audit,a.root,a.plan)
    elif a.out and a.expected and a.workers>0:
        study(a.audit,a.root,a.out,a.plan,a.expected,a.workers)
    else:
        p.error("supply --out, --expected and a positive worker count")
