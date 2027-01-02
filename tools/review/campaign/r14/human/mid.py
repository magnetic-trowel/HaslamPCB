# SPDX-License-Identifier: GPL-3.0-or-later
"""Supplemental matched contact sensitivity using the same solver at 214 and 200 µm."""
from pathlib import Path
import os, time, resource
import grade_fv_active as fv
from grade_fv_active import g, lock, fields, plain, dc10, score10

G = Path(os.environ["G"])
PLAN = "b35aafdcc5015cd2a88920e8811432ad1d9d4a5e351363df1136ca5524f75ac3"
PITCH = [.214,.2]

def check():
    if not __debug__ or lock.sha(G/"plan/fieldplan.json") != PLAN:
        raise ValueError("frozen field plan required, run without -O")
    return g.pin(G/"plan")

def key(job):
    return dict(job=job,fieldplan=PLAN,reference=lock.sha(dc10.__file__),script=lock.sha(fv.__file__),diagnostic=lock.sha(__file__))

def active(job,human):
    path=Path("mid")/(job+".json")
    row=g.readpacket(path)
    assert row["binding"]==key(job)
    dc=row["dc"]
    assert dc["pitches_mm"]==PITCH
    assert row["axes"]==(plain(score10.finite_volume(dc)) if dc["complete"] else {})
    return row

def run():
    plan=check()
    folder=G/"both-rails"
    model=fv.active_module()
    seen=set()
    Path("mid").mkdir(exist_ok=True)
    for row,rec in g.frozen(folder,folder/"audit.json"):
        job=rec["job"]
        if os.environ.get("JOB") and job!=os.environ["JOB"]:
            continue
        if job in seen:
            continue
        seen.add(job)
        native,saved=g.entry(folder,plan,row,rec)
        if not native["strict"]:
            print(job[:8],"native hold")
            continue
        human=rec["arm"]=="human"
        dest=Path("mid")/(job+".json")
        if not dest.exists():
            _,b,fills=saved
            cfg=fields.inputs(row["data"],b)
            start=time.process_time()
            try:
                dc=plain(model.dc_study(b,fills,cfg,pitches=tuple(PITCH)))
            except (RuntimeError,MemoryError,ArithmeticError,ValueError) as exc:
                dc=dict(complete=False,error=type(exc).__name__,pitches_mm=PITCH)
            axes=score10.finite_volume(dc) if dc["complete"] else {}
            g.save(dest,dict(binding=key(job),dc=dc,axes=axes,
                     cpu_s=time.process_time()-start,peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))
        out=active(job,human)
        print(job[:8],out["dc"]["complete"],out["dc"].get("seconds"),out.get("peak_kib"))

if __name__=="__main__":
    run()
