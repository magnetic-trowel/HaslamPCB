# SPDX-License-Identifier: GPL-3.0-or-later
"""Additional, matched FV support for terminals missed by a coarse grid.

Build the common mesh schedule before computing loss. Never replace or
rewrite the primary receipts. A smaller pitch alone does not guarantee KCL,
island topology, transfer reciprocity or convergence.
"""
from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import math
from pathlib import Path
import time

import lock10 as lock
import run10


def contact_limit(shape):
    """A square lattice always has a point within pitch/sqrt(2) of a center.

    Use a contained disk, not a bounding box. If it is conservative we may
    spend more work but never snap a missed electrode onto a different bar.
    """
    if shape.is_empty or not shape.is_valid or shape.area<=0:
        raise ValueError("invalid electrode")
    boundary=shape.boundary
    centers=(shape.centroid,shape.representative_point())
    radius=max((boundary.distance(c) for c in centers if shape.contains(c)),default=0.)
    if not math.isfinite(radius) or radius<=0:
        raise ValueError("no interior electrode")
    return math.sqrt(2.)*radius


def schedule(pitches,bound):
    """Keep fine support identical. Round strict coarse clearance down to a nanometre."""
    coarse,fine=sorted(pitches,reverse=True)
    if not (math.isfinite(coarse) and math.isfinite(bound) and 0<fine<coarse):
        raise ValueError("two different positive pitches and finite contacts required")
    limit=(math.ceil(bound*1e6)-1)/1e6
    if not limit>fine:
        raise ValueError("contact requires a finer grid than the common cell budget allows")
    return [min(limit,coarse),fine]


def limits(board,fills,cfg):
    import dc10,fv8
    saved=dc10.fv_input(fills)
    for net,current in cfg["loads"].items():
        probes={s[p]:0. for s in cfg["sense"].values() if s["net"]==net for p in ("positive","negative")}
        sheets,links=fv8.net_model(saved,board,net,{**probes,**current})
        for sheet in [*sheets,*(dc10.wall(sheets,board.vias) if links else [])]:
            for contact in sheet.contacts:
                yield contact_limit(contact.shape)


def missed(dc):
    return any(s.get("error")=="unresolved contact, refine"
               for branch in ("rails","overlay_rails")
               for rail in dc.get(branch,{}).values() for s in rail.get("samples",[]))


def original(root,key,stage):
    return run10.read_cached(root/key,run10.fingerprint(stage),key,stage)


def inputs(root,item):
    import inputs10
    row,rec=item
    if lock.bind(row)!=rec:
        raise ValueError("revised layout, workload or selection")
    key=rec["job"]
    native=original(root,key,"native")
    if not native["strict"]:
        raise ValueError("requires a native-qualified layout")
    path,board,fills=run10.native_sources(root/key,native)
    return board,fills,inputs10.inputs(row["data"],board)


def evaluate(item, *, root,out,pitches):
    run10.independent()
    import dc10
    from verify import plain
    start=time.perf_counter()
    board,fills,cfg=inputs(root,item)
    key=item[1]["job"]
    if dc10.mesh_sizes(board,pitches)!=pitches:
        raise ValueError("mesh would change under the cell cap")
    result=plain(dc10.dc_study(board,fills,cfg,pitches=tuple(pitches)))
    if result["pitches_mm"]!=pitches:
        raise ValueError("unexpected mesh")
    run10.independent()
    receipt=dict(job=key,program=lock.sha(__file__),code=run10.fingerprint("dc"),
                 elapsed_s=time.perf_counter()-start,result=result)
    lock.write(out/(key+".json"),dict(receipt,sha256=lock.digest(receipt)))
    print(key[:10],result["complete"],round(receipt["elapsed_s"],2),flush=True)
    return key,result


def study(audit,root,out,workers):
    run10.independent()
    import score10
    manifest=lock.read(root/"manifest.json")
    rows=lock.read(audit)
    if manifest!=lock.seal(rows):
        raise ValueError("audit does not match frozen manifest")
    cohorts=defaultdict(dict)
    affected=set()
    for row,rec in zip(rows,manifest["rows"],strict=True):
        k=rec["job"]
        name=rec["board"],rec["case"]
        if k not in cohorts[name] and original(root,k,"native")["strict"]:
            cohorts[name][k]=(row,rec)
            if missed(original(root,k,"dc")):
                affected.add(name)
    out.mkdir(parents=True)
    reports={}
    for name in sorted(affected):
        support=cohorts[name]
        old={k:original(root,k,"dc") for k in support}
        before,={tuple(d["pitches_mm"]) for d in old.values()}
        bound=min(v for item in support.values() for v in limits(*inputs(root,item)))
        pitches=schedule(before,bound)
        if list(before)==pitches:
            raise ValueError("contact miss not explained by grid pitch")
        plan=dict(board=name[0],case=name[1],jobs=sorted(support),previous=list(before),
                  maximum_open_pitch_mm=bound,pitches_mm=pitches,manifest=manifest["manifest_sha256"])
        print(name[0],len(support),before,"to",pitches,flush=True)
        lock.write(out/(name[1]+"-plan.json"),plan)
        action=partial(evaluate,root=root,out=out,pitches=pitches)
        with ProcessPoolExecutor(workers) as pool:
            dc=dict(pool.map(action,support.values()))
        saved={}
        for key,value in dc.items():
            native=original(root,key,"native")
            field=original(root,key,"field")
            metrics=score10.metrics(native,value,field)
            saved[key]=dict(complete_before=old[key]["complete"],complete=value["complete"],
                            missed_before=missed(old[key]),missed_now=missed(value),
                            analysis=metrics)
        reports[name[1]]=dict(plan=plan,measurements=saved)
    if lock.seal(lock.read(audit))!=manifest:
        raise ValueError("changed inputs")
    lock.write(out/"secondary.json",reports)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("audit","root","out"):
        p.add_argument(k,type=Path)
    p.add_argument("--workers",type=int,default=2)
    a=p.parse_args()
    study(a.audit,a.root,a.out,a.workers)
