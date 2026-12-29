# SPDX-License-Identifier: GPL-3.0-or-later
"""Charge shared stages and model transcripts once per arm. Exclude independent grading."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median

from experiment9 import read,sha
import lock10

ARMS = {"unaided":("literal","retry","raw","raw"),
        "r10":("hybrid","coach","fit","fit"),
        "r11":("r11","coach","fit","layout")}


def audit(root,spool):
    jobs = read(root/"origin/inputs.json")
    choices = read(root/"selections.json")
    prior = read(root/"priorities.json")
    if prior["receipt"]!=sha(spool/"prior/queue/intent.1.json"):
        raise ValueError("changed priority receipt")
    rows=[]
    for arm,(label,redraw,first,second) in ARMS.items():
        for key,job in jobs.items():
            q=choices[key+"-"+label]
            budget=Counter()
            def charge(r,scale=1):
                u=r.get("usage")
                if u is None:
                    raise ValueError("missing usage data")
                budget["model_s"]+=r["duration"]*scale
                budget["turns"]+=scale
                for n in ("input_tokens","output_tokens","cached_input_tokens","reasoning_output_tokens"):
                    budget[n]+=u.get(n,0)*scale
            for name in ("origin",redraw):
                p=spool/name/"queue"/(key+".1.json")
                record=read(root/name/"jobs"/key/"session.json")
                if record["response"]!=sha(p) or record["question"]!=sha(p.with_suffix(".in")):
                    raise ValueError("changed response")
                charge(record)
            if arm=="r11":
                charge(prior,1/len(jobs))
                budget["compare_s"]+=q["comparison_s"]
            elif q.get("eligible",0)>1:
                charge(dict(duration=q["seconds"],usage=q.get("usage")))
            stages=[]
            for folder,step in (("first",first),("contest" if arm=="r11" else "second",second)):
                p=root/folder/key/step/"result.json"
                if not p.exists():
                    stages.append(dict(status="no pose"))
                    continue
                r=read(p)
                if job["pcb"]!=r["start_sha256"] or r["seed"]!=job["seed"] or not r["source_intact"]:
                    raise ValueError("different trial")
                budget["local_s"]+=r["total_s"]
                measurements=r["stages"].get("measure",{}).get("wall_s",0.)
                budget["audit_screen_s"]+=measurements
                budget["plan_s"]+=r.get("plan_s",0.)
                budget["router_s"]+=r["stages"].get("route",{}).get("wall_s",0.)
                stages.append(dict(status=r["status"],opens=r.get("opens"),errors=r.get("errors",r.get("pre_errors")),
                                   wall_s=r["total_s"],peak_kib=r["peak_stage_rss_KiB"]))
            budget["gross_tokens"]=budget["input_tokens"]+budget["output_tokens"]
            budget["serial_s"]=budget["model_s"]+budget["local_s"]+budget["compare_s"]
            budget["workflow_s"]=budget["serial_s"]-(budget["audit_screen_s"] if arm=="unaided" else 0.)
            rows.append(dict(arm=arm,key=key,board=job["board"],seed=job["seed"],choice=q.get("choice"),
                             candidates=q["eligible"],stages=stages,**budget))
    totals={}
    for arm in ARMS:
        group=[r for r in rows if r["arm"]==arm]
        t=totals[arm]={k:round(sum(r.get(k,0) for r in group),3) for k in
              ("model_s","turns","input_tokens","cached_input_tokens","output_tokens","reasoning_output_tokens",
               "gross_tokens","local_s","router_s","plan_s","compare_s","audit_screen_s","serial_s","workflow_s")}
        t.update(starts=len(group),routed=sum(bool(r["candidates"]) for r in group),
                 nominated=sum(bool(r["choice"]) for r in group),
                 median_s=round(median(r["workflow_s"] for r in group),2),
                 peak_stage_mib=round(max(s.get("peak_kib",0) for r in group for s in r["stages"])/1024,1))
    return dict(totals=totals,trials=rows)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("spool",type=Path)
    args=p.parse_args()
    result=audit(args.root,args.spool)
    lock10.write(args.root/"costs.json",result)
    for arm,stats in result["totals"].items():
        print(arm,stats["nominated"],stats["gross_tokens"],round(stats["workflow_s"]))
