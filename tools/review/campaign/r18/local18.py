# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the released offline selector on strictly qualified saved designs only."""
import os
import subprocess
import sys
from pathlib import Path
from argparse import ArgumentParser
from collections import Counter

import blind15
from blind15 import bind,read,stamp,pin
from options14 import bundle
from results18 import BOARDS,SEEDS,HERE,probes,direct,validated,eligible,write

TARGETS={"dc_uW":"dc_W","board_K":"thermal_rise_K",
         "drive_copper_nH/transient":"loop_H","copper_partial_pH/transient":"copper_mutual_H"}


def run(root,out,board,seed,baseline="fit",edition=18):
    name=f"{board}-{seed}"
    where=out/name
    where.mkdir(exist_ok=True)
    paths={}
    proofs={}
    for label in (baseline,"capacity2"):
        ticket=out/f"{name}-{label}.json"
        if not ticket.is_file():
            return "no qualified pair"
        proofs[label]=read(ticket)
        path=root/"runner/runs"/name/label/"board.kicad_pcb"
        if bundle(path)!=proofs[label]["files"]:
            raise ValueError("changed board")
        paths[label]=str(path)
    if len({v["board_sha256"] for v in proofs.values()})<2:
        return "same"
    data=root/"fresh/stable/data"/board
    checks=read(data/"checks.json")
    checks["heat"]=read(data/"thermal.json")
    doc=dict(blank=str(data/"start.kicad_pcb"),boards=paths,checks=checks,
             loads=read(data/"loads.json"),pitch_mm=.5,verify_axes=list(TARGETS))
    pin(where/"manifest.json",doc)
    pin(where/"proof.json",proofs)
    bound,_=bind(where)
    pin(where/"bound.json",bound)
    pin(where/"charge.json",read(HERE/f"sources{edition}.json")[board])
    app=Path(os.environ["R18_CLI"])
    pin(where/"digest.json",dict(program=stamp(app),menu=stamp(where/"bound.json"),
                                  charge=stamp(where/"charge.json")))
    for step,args in [("comparison",["--portfolio","bound.json","--charge","charge.json","--refine","--tradeoffs"]),
                      ("summary",["--report","comparison.json","--handoff"])]:
        file=where/(step+".json")
        if not file.exists():
            temp=file.with_suffix(".tmp")
            with temp.open("xb") as stream,file.with_suffix(".err").open("xb") as error:
                job=subprocess.run(["/usr/bin/time","-f","%e %U %S %M","-o",step+".time",
                                    sys.executable,"-I",app,*args],cwd=where,stdout=stream,stderr=error,
                                    env=dict(os.environ,PATH="/nonexistent"))
            if job.returncode not in (0,1) or not temp.stat().st_size:
                return "failed "+step
            temp.rename(file)
        if read(file)["solver_version"]!="0.16.0":
            raise ValueError("wrong executable")
    pin(where/"seal.json",dict(comparison=stamp(where/"comparison.json"),summary=stamp(where/"summary.json")))
    return read(where/"summary.json")["status"]


def grade(root,out,path,baseline="fit",edition=18):
    table=[]
    for b in BOARDS:
        rows=validated(root/"grade"/("both-"+b)/"judgments.json")["records"]
        for s in SEEDS:
            folder=out/f"{b}-{s}"
            if not (folder/"seal.json").exists():
                continue
            for field,h in read(folder/"seal.json").items():
                if stamp(folder/(field+".json"))!=h:
                    raise ValueError("modified selection")
            report=read(folder/"comparison.json")
            brief=read(folder/"summary.json")
            by={r["arm"]:r for r in rows if r["seed"]==s and eligible(r) and r["arm"] in (baseline,"capacity2")}
            if len(by)!=2 or report["board_sha256"]!={a:r["file_sha"] for a,r in by.items()}:
                raise ValueError("different drawing")
            info=report["verification"]
            seconds,_,_,rss=(folder/"comparison.time").read_text().splitlines()[-1].split()
            for key,target in TARGETS.items():
                axis,=[k for _,k in probes(b,HERE,edition) if k.partition("/")[0]==target]
                sign=direct(by["capacity2"],by[baseline],"axes",axis)
                leader={"lower":"capacity2","higher":baseline}.get(sign)
                result=info.get("refined",{}).get(key) if not report["holds"] else None
                reference=brief["baseline"]
                other="capacity2" if reference==baseline else baseline
                shift=brief.get("inspection_queue",{}).get("shifts",{}).get(key,{}).get(other)
                if shift and other==baseline:
                    shift="higher" if shift=="lower" else "lower"
                status=("held" if not shift else "unresolved" if not leader else
                        "confirmed" if shift==sign else "reversed")
                table.append(dict(shift=shift,shift_outcome=status,board=b,seed=s,metric=key,state=info["state"],seconds=seconds,peak_kib=rss,
                       coarse=info.get("original",{}).get(key),refined=info.get("refined",{}).get(key),
                       direction=sign,outcome="held" if not result else "unresolved" if not leader
                       else "confirmed" if result==leader else "reversed"))
    if table:
        write(path,table)
    print("paired",len(table)//len(TARGETS),Counter(r["outcome"] for r in table))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--evidence",action="store_true")
    p.add_argument("--grade",type=Path)
    a=p.parse_args()
    a.out.mkdir(exist_ok=True)
    if a.evidence:
        blind15.ARMS=("fit","capacity2")
        blind15.evidence(a.root,a.out)
    elif a.grade:
        grade(a.root,a.out,a.grade)
    else:
        for b in BOARDS:
            for s in SEEDS:
                print(b,s,run(a.root,a.out,b,s),flush=True)
