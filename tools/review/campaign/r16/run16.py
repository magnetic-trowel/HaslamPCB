# SPDX-License-Identifier: GPL-3.0-or-later
"""R16 paired experiment. Keep the R15 routing and author policy fixed."""
from argparse import ArgumentParser
from pathlib import Path
import run15 as primary
import runalternate15 as alternate
from run15 import read, save, sha


BASE = "5341f31d6f6d5d05f9d6c64f1c78836153d448c796a5d379435d25f7ef5176e0"
SEEDS = {23017, 58757}


def bind(root):
    # These two historical names refer to the previous release in the
    # paired harness. Only the release identifier and schedule change.
    primary.R14_DIGEST = alternate.R14_DIGEST = BASE
    primary.SEEDS = SEEDS
    pins, cases = primary.sealed(root)
    if len(pins)!=4:
        raise ValueError("expected four sealed circuits")
    for case in cases:
        data = Path(case["data"])
        _, checks, _, _ = primary.pilot.inputs(data)
        if not checks.get("heat",{}).get("part_W") or checks["heat"]!=read(data/"thermal.json"):
            raise ValueError("missing heat inputs")
        if not checks.get("loops") or not all(v.get("receiver") for v in checks["loops"].values()):
            raise ValueError("missing receiver")


def original(root, key, job):
    """Bind the exact offered option before the author sees the revision."""
    first=root/"runs"/key/"capacity"
    trial=read(first/"result.json")
    previous=root/"capacity2"/"jobs"/key/"previous.json"
    if not (key==job["board"]+"-"+str(job["seed"]) and trial["seed"]==job["seed"]
            and trial["name"]==job["board"] and trial["start_sha256"]==job["pcb"]
            and trial["source_intact"] and trial["planner_sha256"]==alternate.FROZEN):
        raise ValueError("wrong initial attempt")
    rows={name:sha(first/name) for name in
          ("layout.json","plan.json","decision.json","request.json","result.json",
           "checks.json","loads.json","start.kicad_pcb") if (first/name).exists()}
    report=read(first/"layout.json") if "layout.json" in rows else {}
    plan=read(first/"plan.json") if "plan.json" in rows else {}
    if plan:
        if (report["placement"]!=plan or report["board_sha256"]!=job["pcb"]
                or report["inputs"]["spec"]!=read(first/"request.json")
                or report["inputs"]["checks"]!=read(first/"checks.json")
                or report["inputs"]["loads"]!=read(first/"loads.json")):
            raise ValueError("different saved inputs")
    offered=plan.get("exit_plan",{}).get("advice")
    if offered:
        alternate.advice(first)
        if offered!=read(previous).get("alternate_placement"):
            raise ValueError("unaltered original advice required")
    return dict(seed=job["seed"], board=job["board"], files=rows,
                feedback_sha256=sha(previous), advice_id=(offered or {}).get("alternative"))


def seal(root,write=False):
    dest=root/"original-offers.json"
    entries={k:original(root,k,j) for k,j in primary.inputs(root).items()}
    if write and not dest.exists():
        save(dest,entries)
    if read(dest)!=entries:
        raise ValueError("original reports changed after feedback")
    print("advice",sum(bool(x["advice_id"]) for x in entries.values()),"of",len(entries),sha(dest))


def main(a):
    root=a.root.resolve()
    bind(root)
    if a.digest:
        alternate.FROZEN=a.digest
    elif a.task=="alternate" or getattr(a,"arm","")=="capacity2" or set(getattr(a,"slots",[]))&primary.R15:
        raise ValueError("supply the frozen R16 wheel digest")
    if a.task=="prepare":
        primary.questions(root,a.spool,a.arm)
        if a.arm=="capacity2":
            seal(root,True)
    elif a.task=="collect":
        if a.arm=="capacity2":
            seal(root)
        primary.seed10.collect(root/a.arm,a.spool)
    elif a.task=="run":
        if "capacity2" in a.slots:
            seal(root)
        primary.run(a)
    elif a.task=="alternate":
        seal(root)
        a.runner=root
        alternate.main(a)
        seal(root)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="task",required=True)
    for name in ("prepare","collect","run","alternate"):
        p=sub.add_parser(name)
        p.add_argument("root",type=Path)
        p.add_argument("--digest")
        if name in ("prepare","collect"):
            p.add_argument("spool",type=Path)
            p.add_argument("arm",choices=["common",*primary.FIRST])
        else:
            p.add_argument("cad",type=Path)
            p.add_argument("base",type=Path)
            p.add_argument("--current",type=Path,required=name=="alternate")
            p.add_argument("--workers",type=int,default=4)
            p.add_argument("--resume",action="store_true")
            if name=="run":
                p.add_argument("slots",nargs="+",choices=primary.ORDER)
    main(parser.parse_args())
