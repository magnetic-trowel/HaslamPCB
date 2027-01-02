# SPDX-License-Identifier: GPL-3.0-or-later
"""One post-hoc human diagnostic at the sole common topology-approved pitch.

Runs in a fresh directory. Never publishes a probe to a reference study.
"""
import argparse
import hashlib
from pathlib import Path
import resource
import time


def run(work):
    # One invocation, no pool or numerical search. Never relax an existing cap.
    previous=resource.getrlimit(resource.RLIMIT_AS)
    cap=min(v for v in (*previous,6144*2**20) if v!=resource.RLIM_INFINITY)
    resource.setrlimit(resource.RLIMIT_AS,(cap,cap))
    if not __debug__ or cap<5352*2**20:
        raise RuntimeError("insufficient budget or disabled assertions")
    import warm12 as warm
    import probe12 as p
    from probe12 import l,g,i,f
    from grade_plan_check import PLAN_SHA,FILE_SHA

    root=work/"both-register"
    folder=work/"plan"
    dest=work/"human-register-015"
    board="register"
    job="c3ab275bb5e202c377a6fae326c4bd4d439c6b0d962297fa5a3a8c3ccb0be33f"
    pitch=0.15
    if f is not warm.f or l.sha(folder/"fieldplan.json")!=FILE_SHA:
        raise ValueError("unexpected settings")
    plan=g.pin(folder)
    if l.digest(plan)!=PLAN_SHA:
        raise ValueError("changed fieldplan")
    group=g.frozen(root,root/"audit.json")
    support=root/"support"/"register.json"
    s=g.readpacket(support)
    if (s["lock"]!=l.digest([rec for _,rec in group]) or s["selected"]["paired"]!=[pitch]
            or job not in s["groups"]["human"] or job not in s["groups"]["paired"]
            or not any(x["pitch"]==pitch and job in x["passed"] for x in s["trace"])):
        raise ValueError("not a common pitch")
    row,rec=next((r,q) for r,q in group if q["job"]==job and r["arm"]=="human")
    binding,cf,sources,asked=p.pages(root,folder,row,rec)
    requirement,=[k for k in cf["requirements"] if k["pitch_mm"]==pitch]
    if (pitch in asked or requirement["predicted_MiB"]!=5352
            or requirement["max_panels"]!=619520 or binding["fieldplan"]!=PLAN_SHA):
        raise ValueError("unexpected diagnostic request")
    native,saved=g.entry(root,plan,row,rec)
    if not native["strict"] or saved is None:
        raise ValueError("not strict")
    path,pcb,fills=saved
    g.normal(pcb,cf)
    cfg=i.inputs(row["data"],pcb)
    if cfg["drives"]:
        raise ValueError("DC only")
    binding=dict(binding,schema="r14.single-common/1",diagnostic=l.sha(__file__),
                 support=l.sha(support),native=l.sha(root/job/"native.json"),address_cap=cap,
                 requirement=requirement)
    start=time.perf_counter()
    cpu=time.process_time()
    bm,diag=g.mesh(path,pcb,fills,cf["window_mm"],pitch)
    if diag or bm.m.pitch!=pitch:
        raise ValueError("unsupported topology")
    grid=hashlib.sha256(bm.m.lab.tobytes()+bm.m.cov.tobytes()).hexdigest()
    doc=dict(binding=binding,primary_credit=False,pitch_mm=pitch,nsub=2,shape=bm.m.lab.shape,
             window_mm=cf["window_mm"],mesh_sha256=grid,stackup=pcb.stackup.to_dict(),
             inputs=cfg,topology=bm.topology)
    if sources["sources"]:
        doc["electric"]=p.electrostatic(bm,sources)
    doc["terminal"],doc["details"]=p.observed(bm,cfg)
    p.r.independent()
    if (l.bind(row)!=rec or binding["program"]!=l.sha(p.__file__) or binding["gates"]!=l.sha(g.__file__)
            or binding["support"]!=l.sha(support) or binding["native"]!=l.sha(root/job/"native.json")):
        raise ValueError("changed input")
    doc.update(seconds=time.perf_counter()-start,cpu_s=time.process_time()-cpu,
               peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    dest.mkdir()
    file=dest/"single.json"
    g.save(file,doc)
    print("field",l.sha(file),doc["peak_kib"],flush=True)
    check=g.readpacket(file)
    with f.em.Operator.temporary_kernels():
        result=warm.restore(bm,cfg,check)
    g.save(dest/"heat.json",dict(primary_credit=False,primary=l.sha(file),job=job,pitch_mm=pitch,
                                 grid=grid,binding=warm.code(),board=board,**result))
    print("heat",l.sha(dest/"heat.json"),g.readpacket(dest/"heat.json")["status"])


if __name__=="__main__":
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument("work",type=Path)
    run(a.parse_args().work)
