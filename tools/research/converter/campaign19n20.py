# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Run one independent search with end-to-end CPU receipts at each scored delivery."""
from pathlib import Path
import json
import resource
import shutil
import sys
import time
from unittest.mock import patch
from haslam.stage import population as pop, dispatch


def cpu():
    return sum(r.ru_utime+r.ru_stime for r in map(resource.getrusage,
               (resource.RUSAGE_SELF,resource.RUSAGE_CHILDREN)))


class Exhausted(Exception):
    pass


def run(work,arm,name,seed,count=2,*,previous=None,seconds=75,backport=False):
    src=work/"sources"/name
    root=work/f"{arm}-{name}-{seed}"
    times=[]
    spent=elapsed=0.
    if previous is None:
        root.mkdir(exist_ok=False)
        for f in ("in.kicad_pcb","plane.kicad_pcb","dispatch.json","switching.sqlite"):
            if (src/f).exists():
                shutil.copyfile(src/f,root/f)
    else:
        receipt=json.loads((previous/"receipts"/(root.name+".run.json")).read_text())
        times=receipt["slots"]
        spent,elapsed=receipt["cpu"],receipt["wall"]
        if len(times)>=count or [s["tag"] for s in times]!=[f"p{i}" for i in range(len(times))]:
            raise ValueError("need a shorter contiguous checkpoint")
        shutil.copytree(previous/root.name,root)
        if any(dispatch.digest(root/f)!=digest for f,digest in receipt["inputs"].items()):
            raise ValueError("changed checkpoint")
    initial=[]
    if (src/"parent").exists():
        key=(src/"parent").read_text().strip()
        if previous is None:
            shutil.copytree(src/key,root/key)
        initial.append(json.loads((root/key/"fitness.json").read_text()))
    if previous is not None and (initial[0]["output"] if initial else None)!=receipt["parent"]:
        raise ValueError("changed parent")
    original=pop.route
    evaluate=pop.evaluate_member
    def limited(*args,**kw):
        if len(times)>=count:
            raise Exhausted
        start=cpu()
        if backport:
            # Explicit ablation for an older implementation without shares.
            import subprocess
            invoke=subprocess.run
            def reserve(cmd,*a,**opts):
                if isinstance(cmd,list) and cmd[1:4]==["-m","haslam.joint.cli","run"]:
                    cmd=cmd+["--set",f"loop.place_share={20/seconds}","--set","loop.route_share=0.9"]
                return invoke(cmd,*a,**opts)
            with patch.object(subprocess,"run",reserve):
                result=original(*args,**kw)
        else:
            result=original(*args,**kw)
        times.append(dict(tag=result["tag"],routing=cpu()-start,local=result.get("local",{})))
        return result

    def scored(*args,**kw):
        start=cpu()
        result=evaluate(*args,**kw)
        if times and result["tag"]==times[-1]["tag"]:
            times[-1].update(score=cpu()-start,cpu=cpu()-before,wall=time.monotonic()-begin)
            pop.save(root/"slots.json",times)
        return result

    begin=time.monotonic()-elapsed
    before=cpu()-spent
    with patch.object(pop,"route",limited),patch.object(pop,"evaluate_member",scored):
        try:
            pop.evolve(root,count,seed+1,seconds,initial=initial,trials=12)
        except Exhausted:
            pass
    if len(times)!=count or any("cpu" not in t for t in times):
        raise ValueError("unscored route")
    pop.save(work/"receipts"/(root.name+".run.json"),dict(arm=arm,board=name,seed=seed,slots=times,
             wall=time.monotonic()-begin,cpu=cpu()-before,seconds=seconds,backport=backport,
             parent=initial[0]["output"] if initial else None,
             inputs={f:dispatch.digest(root/f) for f in ("in.kicad_pcb","plane.kicad_pcb","dispatch.json")}))


if __name__=="__main__":
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("work",type=Path)
    parser.add_argument("arm",choices=("m19","m20"))
    parser.add_argument("name")
    parser.add_argument("seed",type=int)
    parser.add_argument("count",type=int,nargs="?",default=2)
    parser.add_argument("previous",type=Path,nargs="?")
    parser.add_argument("--seconds",type=int,default=75)
    parser.add_argument("--backport",action="store_true")
    args=parser.parse_args()
    run(args.work.resolve(),args.arm,args.name,args.seed,args.count,
        previous=args.previous,seconds=args.seconds,backport=args.backport)
