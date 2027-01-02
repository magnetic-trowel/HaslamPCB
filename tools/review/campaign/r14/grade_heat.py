# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit matching heat intervals without patching the primary judgments."""
from pathlib import Path
import argparse
import csv
import math
import shutil
import subprocess
import sys
import gates12 as gate
import lock10 as lock


def checked_reuse(root,old,dest):
    for packet in old.glob("*/*.json"):
        if not packet.name.startswith("probe-"):
            continue
        relative=packet.relative_to(old)
        target=dest/relative
        primary=root/relative
        if target.exists() or not primary.is_file():
            continue
        # The numerical scripts additionally verify every linked binding.
        if gate.readpacket(packet)["primary"]!=lock.sha(primary):
            continue
        target.parent.mkdir(exist_ok=True)
        shutil.copyfile(packet,target)


def run(work,name,workers,reuse):
    root=work/name
    primary=gate.readpacket(root/"judgments.json")
    ref=work/"ref12"
    plan=work/"plan"
    warm=root/"heat"
    split=root/"split"
    warm.mkdir(exist_ok=True)
    split.mkdir(exist_ok=True)
    for source in reuse:
        checked_reuse(root,source/"heat",warm)
    base=root/"balance.json"
    proof=root/"balance-split.json"
    def call(script,*args):
        return [sys.executable,"-u",str(ref/script),*map(str,args)]
    procs=[subprocess.Popen(call("warm12.py",root,plan,warm,"--workers",workers,"--division",i))
           for i in range(workers)]
    if any([p.wait() for p in procs]):
        raise RuntimeError("incomplete heat solve")
    subprocess.run(call("balance12.py",root,warm,base),check=True)
    subprocess.run(call("split12.py",root,plan,warm,split),check=True)
    subprocess.run(call("split_balance12.py",root,warm,split,base,proof),check=True)
    tabulate(root,primary,gate.readpacket(proof))


def tabulate(root,primary,proof):
    index={(r["board"],r["seed"],r["arm"],r["id"]):r for r in primary["records"]}
    table=[]
    for row in proof["records"]:
        key=row["board"],row["seed"],row["arm"],row["id"]
        source=index.pop(key)
        if source["job"]!=row["job"] or source["artifact_sha"]!=row["artifact"]:
            raise ValueError("different artifact")
        valid=row["submitted_human"] if row["arm"]=="human" else row["strict"]
        scope=row["scopes"].get("paired",{})
        pair=scope.get("pitches",[])
        d=scope.get("secondary")
        result=dict(board=key[0],seed=key[1],arm=key[2],artifact=row["artifact"],eligible=valid,
                    primary_complete=source["measurements"].get("paired",{}).get("complete",False),
                    split=scope.get("includes_split",False))
        if valid and d is not None:
            if (len(pair)!=2 or pair[0]==pair[1] or not all(math.isfinite(t) and t>0 for t in pair)
                    or not all(math.isfinite(t) and t>=0 for t in d.values())
                    or not d["low"]<=d["median"]<=d["high"]):
                raise ValueError("unusable matched interval")
            result.update(pitch1=pair[0],pitch2=pair[1],**d)
        table.append(result)
    if index:
        raise ValueError("missing rows")
    fields=["board","seed","arm","artifact","eligible","primary_complete","split",
            "pitch1","pitch2","low","median","high","grid_span","contact_span"]
    temp=root/"heat.partial"
    with temp.open("w",newline="") as stream:
        output=csv.DictWriter(stream,fieldnames=fields)
        output.writeheader()
        output.writerows(table)
    temp.replace(root/"heat.csv")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("name")
    parser.add_argument("--workers",type=int,choices=(1,2,3,4),default=1)
    parser.add_argument("--reuse",type=Path,action="append",default=[])
    args=parser.parse_args()
    import fcntl
    study=args.work.resolve()/args.name
    with (study/".thermal.lock").open("a") as token:
        fcntl.flock(token,fcntl.LOCK_EX)
        if not (study/"heat.csv").is_file():
            run(args.work.resolve(),args.name,args.workers,args.reuse)
