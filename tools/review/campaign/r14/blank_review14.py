# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay the isolated portable package on every strict two-attempt portfolio.

This post-freeze protocol binds actual blank and independent refill evidence.
No reference decisions or numerical answers are passed to the client.
"""
import argparse
import os
from pathlib import Path
from subprocess import run
import sys

from options14 import ARMS,SEEDS,read,stamp,save
from native_blank14 import stamps

PINS="73f33b99ec04123b25280d0749fc2c97358800de718f6540da791333880885d8"
SOURCES="4d41d4eaacd7ff3e61cd4fa644f700aca8ff5af90687a14cc6467d41b1d2be11"
PANEL=("gain","lights","sockets","scan","clip","register","rails","chime")


def plan(study,cases,pins,board,seed):
    import gates12
    import lock10
    if not __debug__:
        raise ValueError("native checks require assertions")
    folder=cases/board
    for name,sha in pins[board]["inputs"].items():
        if stamp(folder/name)!=sha:
            raise ValueError("enrolled input changed")
    enrolled={}
    for slot,proof in gates12.frozen(study,study/"audit.json"):
        if slot["seed"]!=seed:
            continue
        name=slot["arm"]
        if slot["board"]!=board or name not in (*ARMS,"human") or name in enrolled:
            raise ValueError("unmatched primary attempt")
        native=gates12.readpacket(study/proof["job"]/"native.json")
        path=Path(slot["file"])
        if (native["job"]!=proof["job"] or
                proof["lock"]["files"]!=lock10.hashes(lock10.board_files(path))):
            raise ValueError("changed board or receipt")
        if native["result"]["strict"]:
            enrolled[name]=path
    identities={}
    boards={}
    for a in (*ARMS,"human"):
        if a in enrolled:
            path=enrolled[a]
            ids=tuple(sorted(lock10.hashes(lock10.board_files(path)).items()))
            if ids not in identities:
                identities[ids]=a
                boards[a]=str(path.absolute())
    if not boards:
        raise ValueError("no eligible design")
    return dict(blank=str((folder/"start.kicad_pcb").absolute()),boards=boards,
                checks=read(folder/"checks.json"),loads=read(folder/"loads.json"),pitch_mm=.5)


def pin(path,value):
    if not path.exists():
        save(path,value)
    elif read(path)!=value:
        raise ValueError("stale input or output at "+path.name)


def exercise(study,seed,folder,manifest,source,python,tool):
    folder.mkdir(parents=True,exist_ok=True)
    pin(folder/"manifest.json",manifest)
    pin(folder/"charge.json",source)
    proof=stamps(study,folder/"manifest.json")
    pin(folder/"proof.json",proof)
    count=len(manifest["boards"])
    if count<2:
        pin(folder/"solo.json",dict(offers=list(manifest["boards"])))
        return "unopposed"
    bound=folder/"bound.json"
    if not bound.exists():
        run([sys.executable,Path(__file__).with_name("native_blank14.py"),folder],
            env={**os.environ,"PYTHONPATH":os.environ["REVIEW_CLIENT_PATH"]},check=True)
    signature=dict(tool=stamp(tool),migration=stamp(folder/"migration.json"),study=stamp(study/"manifest.json"),start=seed,
                   blank=stamp(Path(manifest["blank"])),bound=stamp(bound),
                   sources=stamp(folder/"charge.json"),proof=stamp(folder/"proof.json"))
    pin(folder/"context.json",signature)
    if (folder/"result.json").exists():
        old=read(folder/"result.json")
        if (old["context"]!=signature or old["screen"]!=stamp(folder/"screen.json") or
                old["timing"]!=stamp(folder/"timing")):
            raise ValueError("changed measurement")
        return "already assessed"
    pending=folder/"pending.json"
    with pending.open("xb") as f,(folder/"screen.log").open("xb") as log:
        p=run(["/usr/bin/time","-o","timing","-f","%e %U %S %M",python,"-I",tool,
               "--portfolio","bound.json","--charge","charge.json","--refine","--tradeoffs"],
              stdout=f,stderr=log,cwd=folder,env={**os.environ,"PATH":"/nonexistent"})
    if p.returncode not in (0,1) or not pending.stat().st_size:
        raise ValueError(f"review failed, exit {p.returncode}")
    measured=read(pending)
    if (measured["board_sha256"]!={k:v["board_sha256"] for k,v in proof.items()}
            or (p.returncode,measured["status"]) not in [(0,"screen_only"),(1,"held")]
            or stamp(tool)!=signature["tool"] or stamps(study,folder/"manifest.json")!=proof
            or stamp(folder/"migration.json")!=signature["migration"] or stamp(bound)!=signature["bound"] or stamp(Path(manifest["blank"]))!=signature["blank"]):
        raise ValueError("changed evidence or inconsistent assessment")
    pending.rename(folder/"screen.json")
    record=dict(context=signature,screen=stamp(folder/"screen.json"),timing=stamp(folder/"timing"))
    pin(folder/"result.json",record)
    return f'{count} options, {measured["status"]}, '+(folder/"timing").read_text().splitlines()[-1]


def main(grade,cases,out,python,tool,boards,partial):
    path=grade/"plan"
    if stamp(path/"pins.json")!=PINS or stamp(path/"sources.json")!=SOURCES:
        raise ValueError("not the registered study")
    pins,probes=[read(path/name) for name in ("pins.json","sources.json")]
    out.mkdir(exist_ok=True)
    pin(out/"package.json",{"tool":stamp(tool),"script":stamp(Path(__file__)),
                            "binder":stamp(Path(__file__).with_name("native_blank14.py"))})
    for b in boards or PANEL:
        folder=grade/("both-"+b)
        if partial and not (folder/"judgments.json").is_file():
            continue
        for s in SEEDS:
            doc=plan(folder,cases,pins,b,s)
            dst=out/f"{b}-{s}"
            print(dst.name,exercise(folder,s,dst,doc,probes[b],python,tool),flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser()
    for field in ("grade","cases","out","python","tool"):
        p.add_argument(field,type=lambda v:Path(v).absolute())
    p.add_argument("--boards",nargs="+",choices=PANEL)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
