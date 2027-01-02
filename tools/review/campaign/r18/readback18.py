# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-read original samples with the packaged reader. Never overwrite a benchmark seal."""
from argparse import ArgumentParser
from pathlib import Path
import os
import json
import subprocess
import sys
from collections import Counter

from results18 import BOARDS, SEEDS, validated, eligible, direct, read, write
from local18 import TARGETS
from options14 import stamp


def readback(app,source,out):
    result=subprocess.run([sys.executable,"-IS",app,"--report",source,"--handoff"],
                          capture_output=True,env=dict(PATH="/nonexistent"))
    if result.returncode not in (0,1):
        raise ValueError(result.stderr[-200:])
    packet=json.loads(result.stdout)
    if packet["status"]!=read(source)["status"]:
        raise ValueError("reclassified frozen choice")
    out.write_bytes(result.stdout)
    return packet


def pair(root,app,out,b,s):
    name=f"{b}-{s}"
    f=root/"lead/own"/name
    src=f/"comparison.json"
    rep=read(src)
    if (f/"seal.json").exists() and stamp(src)!=read(f/"seal.json")["comparison"]:
        raise ValueError("different screen")
    brief=readback(app,src,out/(name+"-pair.json"))
    if (f/"summary.json").exists() and brief.get("inspection_queue")!=read(f/"summary.json").get("inspection_queue"):
        raise ValueError("different inspection")
    report=validated(root/"grade"/("both-"+b)/"judgments.json")
    active={q["arm"]:q for q in report["records"] if q["seed"]==s and q["arm"] in ("capacity2","fit")}
    if {k:v["file_sha"] for k,v in active.items() if eligible(v)}!=rep["board_sha256"]:
        raise ValueError("drawing changed")
    for k,target in TARGETS.items():
        key=target+("/transient" if "/" in k else "")
        sign=direct(active["capacity2"],active["fit"],"axes",key)
        other="fit" if rep["baseline"]=="capacity2" else "capacity2"
        guess=brief.get("inspection_queue",{}).get("shifts",{}).get(k,{}).get(other)
        if guess and other=="fit":
            guess={"lower":"higher","higher":"lower"}[guess]
        winner=rep["verification"].get("refined",{}).get(k) if not rep["holds"] else None
        hard={"capacity2":"lower","fit":"higher"}.get(winner)
        def judge(v):
            return ("held" if not v else "unresolved" if sign not in ("higher","lower")
                    else "confirmed" if v==sign else "reversed")
        yield dict(board=b,seed=s,metric=k,source=stamp(src),original=(f/"seal.json").exists(),
                   independent=sign,interval=hard,decision=judge(hard),shift=guess,hint=judge(guess))


if __name__=="__main__":
    p=ArgumentParser()
    for k in ("root","app","out"):
        p.add_argument(k,type=Path)
    p.add_argument("--joint",action="store_true")
    a=p.parse_args()
    saved=a.root/"lead/readback"
    saved.mkdir(exist_ok=True)
    if a.joint:
        data=[]
        for b in BOARDS:
            for s in SEEDS:
                name=f"{b}-{s}"
                f=a.root/"copper/portfolios"/name
                src=f/"report.json"
                seal=read(f/"seal.json")
                if not src.is_file() or not src.stat().st_size:
                    continue
                if stamp(src)!=seal["hashes"]["report"]:
                    raise ValueError("changed portfolio")
                brief=readback(a.app,src,saved/(name+"-joint.json"))
                first=brief.get("inspection_queue",{}).get("first")
                if seal["state"] in ("held","screen_only"):
                    assert read(f/"handoff.json").get("inspection_queue")==brief.get("inspection_queue")
                data.append(dict(board=b,seed=s,original=seal["state"],state=brief["status"],
                                 first=first,seal=stamp(f/"seal.json"),source=stamp(src)))
        write(a.out/"joint-replay.csv",data)
        print([(r["board"],r["seed"],r["original"],r["state"],r["first"]) for r in data])
    else:
        data=[v for b in BOARDS for s in SEEDS for v in pair(a.root,a.app,saved,b,s)]
        write(a.out/"pair-replay.csv",data)
        for k in TARGETS:
            group=[r for r in data if r["metric"]==k]
            print(k,Counter(r["decision"] for r in group),Counter(r["hint"] for r in group))
