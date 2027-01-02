# SPDX-License-Identifier: GPL-3.0-or-later
"""Descriptive response to shown examples. Never used for routing or grading."""
from argparse import ArgumentParser
import csv
from math import dist
from pathlib import Path
from statistics import median
from runusage16 import equal_pose
from run16 import read,sha


def angle(x,y):
    return abs((x[2]-y[2]+180)%360-180)


def planar(x,y):
    return dist(x[:2],y[:2])


def summarize(before, author, after, examples):
    if not before.keys()==author.keys()==after.keys() or not examples.keys()<=before.keys():
        raise ValueError("different movable references")
    def matched(x,y):
        return sum(equal_pose({k:x[k]},{k:y[k]}) for k in x)
    result=dict(movable=len(before),model_changed=len(before)-matched(before,author),
                planner_changed=len(before)-matched(author,after),shown=len(examples))
    for stage,poses in (("author",author),("fitted",after)):
        result[stage+"_exact"]=matched(examples,poses)
        for dimension,fn in (("mm",planar),("deg",angle)):
            changes=[fn(poses[k],p)-fn(before[k],p) for k,p in examples.items()
                     if fn(before[k],p)>0]
            result[stage+"_"+dimension+"_requested"]=len(changes)
            result[stage+"_"+dimension+"_closer"]=sum(x<0 for x in changes)
            result[stage+"_"+dimension+"_farther"]=sum(x>0 for x in changes)
            result[stage+"_"+dimension+"_median_delta"]=median(changes) if changes else None
    return result


def report(root):
    for key in sorted(read(root/"common/inputs.json")):
        for arm,first,second in (("R15","fit","hybrid"),("R16","capacity","capacity2")):
            base=root/"runs"/key
            job=root/second/"jobs"/key
            previous=job/"previous.json"
            if sha(previous)!=read(root/second/"inputs.json")[key]["previous"]:
                raise ValueError("feedback changed")
            prompt=read(previous)
            advice=prompt["alternate_placement"]
            plan=read(base/first/"plan.json")
            initial=read(base/first/"decision.json")
            proposed,=[p for p in plan["alternatives"] if p["id"]==advice["alternative"]]
            if (plan["exit_plan"]["advice"]!=advice or initial["id"]!=advice["relative_to"]
                    or initial["place"]!=prompt["requested"]):
                raise ValueError("not the shown first choice")
            examples=advice["example_poses"]
            if any(proposed["place"][ref]!=pose for ref,pose in examples.items()):
                raise ValueError("example differs from offered drawing")
            author=read(base/(second+".json"))["requested"]
            if sha(job/"pose.json")!=read(job/"session.json")["pose"] or read(job/"pose.json")["requested"]!=author:
                raise ValueError("different author request")
            end=read(base/second/"decision.json")
            yield dict(case=key,arm=arm,initial_id=initial["id"],offered_id=proposed["id"],
                       revised_id=end["id"],**summarize(initial["place"],author,end["place"],examples))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    root=p.parse_args().root
    rows=list(report(root))
    with (root/"adoption.csv").open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=rows[0])
        w.writeheader()
        w.writerows(rows)
