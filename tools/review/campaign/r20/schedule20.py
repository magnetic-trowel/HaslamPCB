# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the packaged scheduler without access to independent referee grades."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

from select19 import read, stamp, check, save


def subset(aliases, treatment):
    families=("fit","retry","hybrid")+(("capacity2",) if treatment else ())
    ops=("combined","balanced")+(("guarded",) if treatment else ())
    groups={aliases[k]:[] for k in families if k in aliases}
    assigned=set(groups)
    roles={}
    for k in families:
        if k not in aliases:
            continue
        parent=aliases[k]
        for op in ops:
            n=aliases.get(k+op)
            if n is None or n in assigned:
                continue
            groups[parent].append(n)
            roles[n]=op
            assigned.add(n)
    if not assigned:
        return None
    return dict(draft=aliases.get("fit",next(iter(groups))),groups=groups,roles=roles)


def run(src,work,wheel,treatment):
    work.mkdir(exist_ok=True,parents=True)
    b=read(src/"binding.json")
    for name in ("portfolio","proof","aliases","charge"):
        check(b[name+"_sha256"]==stamp(src/(name+".json")))
    doc=read(src/"portfolio.json")
    groups=subset(read(src/"aliases.json"),treatment)
    info=dict(binding=stamp(src/"binding.json"),wheel=stamp(wheel),shared="fit" in read(src/"aliases.json"),
              status="insufficient distinct candidates",steps={})
    if not groups:
        save(work/"seal.json",info)
        return
    selected=set(groups["groups"])|set(groups["roles"])
    check(selected<=set(doc["boards"]))
    if treatment:
        check(selected==set(doc["boards"]))
    for k in ("boards","routes","refill_records","proposals"):
        if k in doc:
            doc[k]={n:v for n,v in doc[k].items() if n in selected}
            if not doc[k]:
                del doc[k]
    hashes={n:stamp(Path(v)) for n,v in doc["boards"].items()}
    info["boards"]=hashes
    for k,v in (("portfolio",doc),("groups",groups),("charge",read(src/"charge.json"))):
        f=work/(k+".json")
        if not f.is_file():
            save(f,v)
        check(read(f)==v)
    def call(name,flags):
        output=work/(name+".json")
        ticket=work/(name+".ticket")
        args=["/usr/bin/time","-o",name+".time","-f","%e %U %S %M",sys.executable,
              "-B","-m","haslam_review.review",*flags]
        if not ticket.exists():
            with output.open("xb") as out,(work/(name+".err")).open("xb") as err:
                code=subprocess.call(args,cwd=work,env=dict(os.environ,PATH="/nonexistent",
                                 PYTHONPATH=str(wheel),PYTHONHASHSEED="7"),stdout=out,stderr=err)
            wall,u,s,rss=(work/(name+".time")).read_text().splitlines()[-1].split()
            save(ticket,dict(code=code,wall=float(wall),cpu=float(u)+float(s),kib=int(rss),
                 sha256=stamp(output),wheel=stamp(wheel),binding=info["binding"],flags=flags))
        t=info["steps"][name]=read(ticket)
        check(t["sha256"]==stamp(output) and t["wheel"]==stamp(wheel)
              and t["binding"]==info["binding"] and t["flags"]==flags)
        if t["code"] in (0,1) and output.stat().st_size:
            return read(output)
    if len(hashes)>1:
        paths=["--portfolio","portfolio.json","--families","groups.json"]
        info["status"]="failed"
        if treatment:
            preview=call("preview",paths+["--copper-preview"])
            if preview:
                check(preview["board_sha256"]==hashes)
                info["preview"]=preview.get("compare_next",[])
        report=call("report",paths+["--tradeoffs","--charge","charge.json","--refine"])
        if report and report.get("board_sha256")==hashes:
            hand=call("handoff",["--report","report.json","--handoff","--families","groups.json"])
            if hand:
                check(hand["case_sha256"]==report["case_sha256"])
                main=hand["routed_feedback"]
                check(set(main["retain"])==set(hashes))
                info.update(status=hand["status"],check_first=main.get("check_first"),
                            choices=main.get("choices"),dc=hand.get("dc_recheck",{}).get("dc_choices"),
                            holds=sorted(report["holds"]))
    check(hashes=={n:stamp(Path(v)) for n,v in doc["boards"].items()})
    save(work/"seal.json",info)
    print(work,info["status"],info.get("check_first"),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("src",type=Path)
    p.add_argument("work",type=Path)
    p.add_argument("wheel",type=Path)
    p.add_argument("--control",action="store_true")
    args=p.parse_args()
    run(args.src,args.work.resolve(),args.wheel.resolve(),not args.control)
