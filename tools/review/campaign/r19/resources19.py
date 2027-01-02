# SPDX-License-Identifier: GPL-3.0-or-later
"""Charge all frozen screens including holds, absent arms and failures."""
from argparse import ArgumentParser
from pathlib import Path
import csv
from select19 import read,stamp,check


def record(work,tag):
    path=work/"seal.json"
    d=read(path)
    info=read(work/"binding.json")
    check(stamp(work/"binding.json")==d["binding"])
    base=work.parent if tag=="R18" else work
    groups=read(base/"aliases.json")
    state=d["state"]
    if "fit" not in groups and tag in ("R18","R19"):
        state="no shared draft"
    row=dict(case=base.name,experiment=tag,distinct=len(read(work/"portfolio.json").get("boards",{})),
             state=state,log_state=d["state"],first=d.get("first"),withheld=" ".join(d.get("withheld",[])),
             seal_sha256=stamp(path),wheel=info["wheel"] if tag=="R18" else d["wheel"])
    for stage in ("report","handoff"):
        f=work/(stage+".time.json")
        wall=cpu=rss=code=None
        if tag=="R18" and stage in d:
            part=d[stage]
            check(part["sha256"]==stamp(work/(stage+".json")))
            wall,user,sys,rss=map(float,part["time"].split())
            cpu=user+sys
            code=part["status"]
        elif f.exists():
            part=read(f)
            check(part["sha256"]==stamp(work/(stage+".json")) and d["evidence"][f.name]==stamp(f))
            wall,cpu,rss,code=map(part.get,("wall_s","cpu_s","peak_kib","code"))
        for k,value in zip(("wall_s","cpu_s","max_KiB","code"),(wall,cpu,rss,code)):
            row[stage+"_"+k]=value
    return row


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    rows=[]
    for tag,parent in (("R19","copper/portfolios"),("retry only","lead/followup"),
                       ("recovery","copper/recovery/portfolios")):
        for item in sorted((a.root/parent).glob("*/seal.json")):
            rows.append(record(item.parent,tag))
            if tag=="R19":
                rows.append(record(item.parent/"control","R18"))
    check(sum(r["experiment"]=="R19" for r in rows)==8)
    with a.out.open("x",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
