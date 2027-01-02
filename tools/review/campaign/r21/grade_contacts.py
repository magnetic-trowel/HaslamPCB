# SPDX-License-Identifier: GPL-3.0-or-later
"""Repeat coarse FV only at a common finer pitch. Bind exact prior fine samples."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import csv
import sys
from time import sleep

import contact_grid10
import gates12 as g
import grade_fv_active as fv
import lock10 as l
from verify import plain

COARSE={"camera":.175,"socket":.28,"edge":.2,"video":.14}


def merge(prior,new):
    old,fine=prior["pitches_mm"]
    coarse,=new["pitches_mm"]
    if not fine<coarse<old:
        raise ValueError("not a refinement")
    for key in ("overlay","thickness_mm","rho_ohm_mm","barrel_wall_mm"):
        if prior[key]!=new[key]:
            raise ValueError("input mismatch")
    new["pitches_mm"]=[coarse,fine]
    for kind in ("rails","overlay_rails"):
        if set(prior.get(kind,{}))!=set(new.get(kind,{})):
            raise ValueError("changed rails")
        for rail,data in new.get(kind,{}).items():
            ref=prior[kind][rail]
            if ref["injection_A"]!=data["injection_A"]:
                raise ValueError("changed excitation")
            samples=[q for q in ref["samples"] if q["pitch_mm"]==fine]
            def keys(rows):
                return sorted((q["contact"],q["phase"]) for q in rows)
            if not samples or keys(samples)!=keys(data["samples"]):
                raise ValueError("incomplete grid")
            data["samples"].extend(samples)
            data["complete"]=all("error" not in x for x in data["samples"])
            new["complete"] &= data["complete"]
    return new


def identity(row,rec,root,plan):
    job=rec["job"]
    primary=root/job/("submitted_dc.json" if row["arm"]=="human" else "dc.json")
    if not primary.exists():
        return
    packet=g.readpacket(primary)
    if packet["job"]!=job:
        raise ValueError("wrong DC input")
    prior=packet.get("dc") if row["arm"]=="human" else packet["result"]
    if not prior:
        return
    key=dict(job=job,primary=l.sha(primary),pcb=row["files"][l.PCB],script=l.sha(__file__),
             plan=l.sha(plan/"fieldplan.json"),reference=l.sha(fv.dc10.__file__),fv=l.sha(fv.dc10.fv8.__file__))
    return key,prior


def measure(work,root,row,rec):
    plan=work/"plan"
    key,prior=identity(row,rec,root,plan)
    target=work/"contacts"/(l.digest(key)+".json")
    if not target.exists():
        _,saved=g.entry(root,g.pin(plan),row,rec)
        if not saved:
            raise ValueError("native refusal")
        _,b,fills=saved
        cfg=fv.fields.inputs(row["data"],b)
        limit=min(contact_grid10.limits(b,fills,cfg))
        coarse=COARSE[row["board"]]
        module=fv.active_module()
        try:
            study=merge(prior,plain(module.dc_study(b,fills,cfg,pitches=(coarse,))))
            axes=plain(fv.score10.finite_volume(study)) if study["complete"] else {}
            item=dict(dc=study,axes=axes)
        except (ValueError,ArithmeticError) as error:
            item=dict(failure=type(error).__name__,axes={})
        g.save(target,dict(binding=key,limit_mm=limit,**item))
    result=g.readpacket(target)
    if result["binding"]!=key:
        raise ValueError("changed inputs")
    return key["job"][:10],bool(result["axes"]),result.get("failure","")


def roots(work):
    yield work/"human"
    for done in sorted(work.glob("batches/*/done")):
        yield done.parent/"audit"
    for study in sorted(work.glob("*/history/native/0000.json")):
        root=study.parents[2]
        if root.name.startswith(("edit-","both-","independent-")):
            yield root


def survey(work,follow):
    seen=set()
    active={}
    with ProcessPoolExecutor(max_workers=2,max_tasks_per_child=1) as pool:
        while True:
            for k in list(active):
                if active[k].done():
                    print(active.pop(k).result(),flush=True)
            if len(active)<2:
                for root in roots(work):
                    if len(active)>=2:break
                    for row,rec in g.frozen(root,root/"audit.json"):
                        info=identity(row,rec,root,work/"plan")
                        if not info or l.digest(info[0]) in seen:continue
                        key=l.digest(info[0])
                        path=work/"contacts"/(key+".json")
                        seen.add(key)
                        if path.exists():continue
                        active[key]=pool.submit(measure,work,root,row,rec)
                        if len(active)>=2:break
            if not active and (not follow or (work/"contacts-stop").exists()):
                break
            sleep(5)


if __name__=="__main__":
    survey(Path(sys.argv[1]).resolve(),"--follow" in sys.argv)

