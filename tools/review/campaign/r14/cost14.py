# SPDX-License-Identifier: GPL-3.0-or-later
"""Cost each arm as an independent opportunity. Keep actual reuse visible."""
from argparse import ArgumentParser
from pathlib import Path
from statistics import median

from compare14 import PRIMARY, SMALL, LARGE
from edits14 import write
from options14 import read, SEEDS, stamp
from registered14 import submitted

COUNTS={"Astra":("raw","retry"),"R13":("fit","hybrid"),"R14":("capacity","capacity2"),
        "instruct":("instruct",),"both":("both",),"autonomous":("autonomous",),
        "next":("capacity","alternate")}
FIRST=("raw","fit","capacity")


def model(path):
    file=path/"session.json"
    m=read(file)
    u=m["usage"] or {}
    return dict(session_sha=stamp(file),input=u.get("input_tokens"),
                output=u.get("output_tokens"),cached=u.get("cached_input_tokens"),
                model_s=m.get("duration"),poses=bool(m.get("pose")))


def attempt(root,k,a):
    sup=a in ("autonomous","alternate","instruct","both")
    work=root/("lead/supp" if sup else "runner")
    path=work/"runs"/k/a
    if a in ("autonomous","alternate"):
        q=dict(session_sha=None,input=0,output=0,cached=0,model_s=0,poses=None)
    else:
        jobs=root/"lead/instruct" if sup else root/"runner"/("common" if a in FIRST else a)
        q=model(jobs/"jobs"/k)
    submitted_pcb=submitted(path)
    token=q["input"]+q["output"] if q["input"] is not None and q["output"] is not None else None
    row=dict(case=k,scale="simple" if k.split("-")[0] in SMALL else "complex",arm=a,**q,
             tokens=token,submitted=submitted_pcb)
    if path.with_suffix(".skip").exists():
        return dict(row,status="skipped",paid_s=0,shared_s=0,actual_s=0,stage_cpu=0,shared_cpu=0,
                    estimated_plan_s=0,peak_KiB=0,cpu_gap=False)
    j=read(path/"result.json")
    stages=j.get("stages",{})
    shared=set(j.get("shared_stages",[]))
    if not shared.issubset(stages):
        raise ValueError("unknown reused stage")
    def cpu(stageset):
        return sum(stages[x].get("user_s",0)+stages[x].get("system_s",0) for x in stageset)
    pay=j["total_s"]
    replay=j.get("shared_s",0)
    if replay>pay:
        raise ValueError("bad reused duration")
    return dict(row,status=j.get("status"),failure=j.get("failure"),failed_stage=j.get("failed_stage"),
        paid_s=pay,shared_s=replay,actual_s=pay-replay,stage_cpu=cpu(stages),shared_cpu=cpu(shared),
        estimated_plan_s=j.get("plan_s",0),peak_KiB=j["peak_stage_rss_KiB"],
        cpu_gap=any("user_s" not in g or "system_s" not in g for g in stages.values()))


def stats(entries):
    by={x["case"] for x in entries}
    def total(key):
        return sum(x[key] for x in entries) if all(x[key] is not None for x in entries) else None
    def elapsed(r):
        return r["model_s"]+r["paid_s"]
    valid=total("model_s") is not None
    typical=median(sum(elapsed(r) for r in entries if r["case"]==k) for k in by) if valid else None
    return dict(n_cases=len(by),slots=len(entries),calls=sum(bool(x["session_sha"]) for x in entries),
                input=total("input"),output=total("output"),cached=total("cached"),
                gross=total("tokens"),model_s=total("model_s"),paid_s=total("paid_s"),
                shared_s=total("shared_s"),cpu_s=total("stage_cpu"),shared_cpu_s=total("shared_cpu"),
                incomplete_cpu=sum(r["cpu_gap"] for r in entries),
                peak_KiB=max(r["peak_KiB"] for r in entries),typical_s=typical,
                mean_s=(total("model_s")+total("paid_s"))/len(by) if valid else None)


def main(root,out,primary_only):
    entries={}
    stats_rows=[]
    for method,arms in COUNTS.items():
        if primary_only and method not in PRIMARY:
            continue
        for chance in range(len(arms)):
            for board in sorted(SMALL|LARGE):
                for s in SEEDS:
                    k=f"{board}-{s}"
                    a=arms[chance]
                    if (k,a) not in entries:
                        entries[k,a]=attempt(root,k,a)
            for scale in ("simple","complex","all"):
                eligible=[v for v in entries.values() if v["arm"] in arms[:chance+1] and
                           (scale=="all" or v["scale"]==scale)]
                stats_rows.append(dict(method=method,scope=scale,opportunities=chance+1,**stats(eligible)))
                if scale=="all":
                    z=stats_rows[-1]
                    print(method,chance+1,z["calls"],z["gross"],z["incomplete_cpu"],
                          *(round(z[key],2) if z[key] is not None else None for key in
                            ["model_s","paid_s","mean_s","typical_s","peak_KiB"]))
    out.mkdir(parents=True,exist_ok=True)
    write(out/"arm-cost.csv",stats_rows)
    write(out/"receipt-cost.csv",list(entries.values()))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--primary-only",action="store_true")
    main(**vars(p.parse_args()))
