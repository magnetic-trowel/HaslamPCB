# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-trial loss-only reassessment. Run solve in the isolated 0.17.3 wheel."""
from argparse import ArgumentParser
import csv
from pathlib import Path
import json
import time
from collections import Counter


def read(path):
    return json.loads(path.read_text())


def solve(root,out):
    from haslam_review.review import __version__
    from haslam_review.review.families import dc_recheck
    if __version__!="0.17.3":
        raise ValueError("use recorded experimental version")
    for scope,folder in (("copper","copper/portfolios"),("lead","lead/followup"),
                         ("recovery","copper/recovery/portfolios")):
        for f in sorted((root/folder).glob("*/report.json")):
            start=time.monotonic()
            d=read(f)
            r=dc_recheck(f,d,read(f.parent/"portfolio.json"))
            item=dict(arm=f.parent.name,trial=f.parent.parent.name,sha256=d["board_sha256"],
                      time=time.monotonic()-start,result=r)
            dest=out/(scope+'-'+f.parent.name+'-dc.json')
            with dest.open("x") as stream:
                json.dump(item,stream)


def table(path):
    with path.open(newline="") as f:
        return list(csv.DictReader(f))


def audit(source,root):
    rows=[]
    for scope,folder in (("main",root),("recovery",root/"recovery")):
        trials=table(folder/"copper-trials.csv")
        leaders=table(folder/"copper-leaders.csv")
        for trial in table(folder/"copper-fields.csv"):
            old,new=trial["before"],trial["after"]
            if (trial["axis"]!="dc_W" or trial["after_used"]!="True"
                    or new not in (old+"balanced",old+"combined")):
                continue
            board,seed=trial["board"],trial["seed"]
            key=board+"-"+seed
            prefix="recovery" if scope=="recovery" else "lead" if board=="dimmer" else "copper"
            data=read(source/(prefix+"-"+key+"-dc.json"))
            if data["arm"]!=key:
                raise ValueError("unbound decision")
            detail=data["result"]
            names={}
            for label in (old,new):
                t,=[r for r in trials if (r["board"],r["seed"],r["arm"])==(board,seed,label)]
                n=t["representative"] or label
                if data["sha256"].get(n)!=t["saved"]:
                    match,=[r for r in trials if (r["board"],r["seed"],r["arm"])==(board,seed,n)]
                    if not match["physical"] or match["physical"]!=t["physical"] or data["sha256"].get(n)!=match["saved"]:
                        raise ValueError("unmatched screen")
                names[label]=n
            a,b=[detail["by_layout"][names[n]]["loss_W"] for n in (old,new)]
            minimum=detail["isolated_minimum"]
            winner,=[r for r in leaders if (r["board"],r["seed"],r["group"],r["axis"])==(board,seed,"R19","dc_W")]
            direction="lower" if b[1]<a[0] else "higher" if b[0]>a[1] else "overlap"
            rows.append(dict(scope=scope,board=board,seed=seed,parent=old,child=new,
                             parent_low_W=a[0],parent_high_W=a[1],child_low_W=b[0],child_high_W=b[1],
                             direction=direction,reference=trial["independent"],isolated=minimum,
                             full_leaders=winner["leaders"],status=winner["status"],screen_s=data["time"]))
    with (root.parent/"dc-audit.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(Counter((r["scope"],r["direction"],r["reference"]) for r in rows))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("action",choices=("solve","audit"))
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    args=p.parse_args()
    (solve if args.action=="solve" else audit)(args.root,args.out)
