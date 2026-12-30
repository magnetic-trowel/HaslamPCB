# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproducible, network-free steps between externally supplied answer receipts."""
from argparse import ArgumentParser
from pathlib import Path

from compare12 import checked, deterministic, guidance, isolated_cad, send_second
from experiment9 import PCB, execute, read, save, sha
from measure12 import ARMS, measure
from pair12 import publish
from routed12 import export
from support12 import check_parent


def assay(root,key,phase,review):
    base,r=checked(root,key)
    d=root/phase/key
    d.mkdir(parents=True)
    proof=read(root/"preflight"/key/"support.json")
    if proof["files"][0]!=r["files"]:
        raise ValueError("different refill")
    save(d/"refill.json",proof["stamp"])
    args=[review,base/PCB,"--loads",base/"loads.json","--checks",base/"checks.json",
          "--pitch","0.5","--refine","--assist","--refill-record",d/"refill.json"]
    if phase=="mixed":
        trial=root/"trials"/key/"origin"
        if sha(trial/"request.json")!=read(trial/"summary.json")["edit_sha256"]:
            raise ValueError("different original proposal")
        idea=read(trial/"request.json")
        save(d/"idea.json",{k:v for k,v in idea.items() if k in ("geometry","width","tracks")})
        args.extend(("--edit",d/"idea.json"))
    status=execute(d,"assist",args)
    if status["exit"] not in (0,1):
        raise ValueError("review failed; preserve stderr and exact request")
    result=read(d/"assist.out")
    if result["board_sha256"]!=r["files"][".kicad_pcb"]:
        raise ValueError("reviewed geometry changed")
    save(d/"stamp.json",dict(report=sha(d/"assist.out"),executable=sha(review)))


def step(root,task,*,review=None,arm=None,key=None):
    keys=read(root/"inputs.json")
    if key is not None:
        if key not in keys or task in ("spools","freeze"):
            raise ValueError("need a valid individual step")
        keys=[key]
    if task=="spools":
        # Both tasks include the identical status and DRC observations.
        send_second(root,"plain")
        hints={k:guidance(root,k,read(root/"input"/k/"assist.out")) for k in keys}
        send_second(root,"critic",hints)
        return
    if task=="freeze":
        return publish(root,root/"freeze")
    if task in ("input","mixed") and (not review or not review.is_file()):
        raise ValueError("supply the installed reviewer executable")
    for k in keys:
        base,_=checked(root,k)
        if task=="check":
            check_parent(root/"preflight"/k,base/PCB)
        elif task in ("input","mixed"):
            assay(root,k,task,review)
        elif task=="export":
            export(root,arm,k)
        elif task=="cad":
            isolated_cad(root,k,arm)
        elif task=="deterministic":
            for strategy in ("automatic","local","hybrid"):
                deterministic(root,k,strategy)
        elif task=="measure":
            for source in dict.fromkeys(["input",*(s for names in ARMS.values() for s in names)]):
                measure(root,k,source)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("task",choices=("check","input","export","cad","mixed","spools",
                                        "deterministic","measure","freeze"))
    parser.add_argument("--arm",choices=("origin","plain","critic"))
    parser.add_argument("--key")
    parser.add_argument("--review",type=Path)
    args=parser.parse_args()
    if (args.task in ("export","cad"))!=(args.arm is not None):
        parser.error("supply --arm only for export or cad")
    step(args.root.resolve(),args.task,review=args.review.resolve() if args.review else None,
         arm=args.arm,key=args.key)
