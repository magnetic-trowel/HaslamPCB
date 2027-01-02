# SPDX-License-Identifier: GPL-3.0-or-later
"""Two experiments with distinct denominators. Shared first author and shared later fit."""
from argparse import ArgumentParser
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from types import SimpleNamespace
import os
import run15 as base
import rundraft18 as draft
from run15 import pilot,read,save,sha,seed10,wheel

CONTROL="f5be8d7a8b0620eb5521f0f10751e6f6400e03a8416037848a87cddb383d5ef1"
SEEDS={25117,62057}
FIRST=("raw","fit","capacity")
SECOND=("retry","hybrid","capacity2")


def setup():
    base.SEEDS=SEEDS
    base.R14_DIGEST=CONTROL
    base.FIRST=dict(retry="fit")
    draft.retry10.AGAIN=draft.AGAIN


def select(plan,revision):
    selection=plan.get("exit_plan",{})
    order=selection.get("route_order",[])
    wanted=selection.get("evolved") if revision else next(iter(order),None)
    if not wanted:
        return None
    if not isinstance(wanted,str):
        raise ValueError("unrecognized plan ID")
    choice,=[x for x in plan["alternatives"] if x["id"]==wanted]
    return choice


def decide(a,snapshot,intent,runner):
    if a.slot in ("raw","retry"):
        return base.decide(a,snapshot,intent,runner)
    loads,checks,fixed,drive=intent
    spec=dict(fixed=fixed,requested=read(a.pose)["requested"],drive=drive,seed=a.seed,
              limit=5,exit_capacity=True,route_trials=True)
    revision=a.slot in ("hybrid","capacity2")
    if revision:
        spec["evolve"]=a.evolve
        runner.ledger["draft_sha256"]=a.evolve["parent_sha256"]
    else:
        spec["author_first"]=True
    if set(spec["requested"]).intersection(fixed):
        raise ValueError("moved fixed terminal")
    runner.wheel=a.planner
    runner.ledger["planner_sha256"]=a.planner_sha
    pilot.save(runner.out/"request.json",spec)
    flags=["start.kicad_pcb","--layout","request.json","--loads","loads.json","--checks","checks.json"]
    report=runner.reviewer("layout",flags,output="layout.json",accept=(0,1))
    if (report["board_sha256"]!=snapshot.saved.board_sha256 or report["inputs"]["spec"]!=spec
            or report["inputs"]["loads"]!=loads or report["inputs"]["checks"]!=checks):
        raise ValueError("planner data mismatch")
    runner.ledger.update(solver_version=report["solver_version"],request_sha256=report["request_sha256"])
    plan=report["placement"]
    choice=select(plan,revision)
    if revision and not choice:
        runner.ledger["held"]="no evolved offer"
    if revision and choice and choice["place"]==spec["requested"]:
        raise ValueError("evolved offer repeats requested pose")
    return plan,choice


def deterministic(root,k,j,a,slot):
    parent=root/"runs"/k
    out=parent/slot
    hold=out.with_suffix(".skip")
    if (out/"result.json").exists() or hold.exists():
        if a.resume:
            return
        raise FileExistsError(out)
    binding,loss=draft.base(root,k,j)
    if not binding["sha256"] or not loss:
        save(hold,dict(board=j["board"],seed=j["seed"],status="no measured fit loss"))
        return
    proposal=parent/(slot+".json")
    save(proposal,dict(requested=read(parent/"fit/decision.json")["place"]))
    peers=[parent/x for x in base.ORDER[:base.ORDER.index(slot)] if (parent/x/"result.json").is_file()]
    opts=SimpleNamespace(data=Path(j["data"]),source=None,wheel_python=a.base,
            planner=a.current if slot=="capacity2" else a.base,
            planner_sha=a.digest if slot=="capacity2" else CONTROL,placement_only=False,reuse=[],
            share_route=peers,pose=proposal,competition=None,seat_from=None,
            optional_reserve=False,out=out,seed=j["seed"],arm="layout",slot=slot,
            time=210,rounds=2,pitch=.5,cad=a.cad,plan_only=False,v1=False,intent=None,
            reserve=None,reservation_id="all",
            evolve=draft.evolve(root,k,j,slot))
    try:
        pilot.experiment(opts)
    except Exception:
        if not (out/"result.json").exists():
            raise
    receipt=read(out/"result.json")
    if not receipt["source_intact"] or receipt["start_sha256"]!=j["pcb"]:
        raise ValueError("source changed")
    print("recorded",k,slot,flush=True)


def run(a):
    root=a.root.resolve()
    jobs=base.inputs(root)
    if wheel(a.base)!=CONTROL or (set(a.slots)&base.R15 and
            (not a.current or not a.digest or wheel(a.current)!=a.digest)):
        raise ValueError("unbound control or treatment")
    if int(os.environ["HASLAM_FR_SLOTS"])<a.workers or os.environ["HASLAM_FR_XMX"]!="2g":
        raise ValueError("resource settings changed")
    if set(a.slots)&set(SECOND):
        draft.validate(root,jobs)
    pilot.decision=decide
    pilot.Stages=base.Stages
    def process(k):
        for slot in a.slots:
            if slot in ("hybrid","capacity2"):
                deterministic(root,k,jobs[k],a,slot)
            else:
                base.trial(root,k,jobs[k],slot,a)
    keys=sorted(jobs,key=lambda k:sha256(k.encode()).digest())
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(process,keys))
    if set(a.slots)&set(SECOND):
        draft.validate(root,jobs)


def main(a):
    setup()
    jobs,cases=base.sealed(a.root)
    if len(jobs)!=4:
        raise ValueError("unexpected case count")
    for row in cases:
        _,checks,_,_=pilot.inputs(Path(row["data"]))
        if not checks.get("heat",{}).get("part_W"):
            raise ValueError("missing thermal sources")
    if a.task=="run":
        run(a)
    elif a.task=="prepare":
        if a.arm=="common":
            base.questions(a.root,a.spool/"common","common")
        else:
            draft.prompts(a.root,a.spool,base.inputs(a.root))
            draft.validate(a.root,base.inputs(a.root))
            print("drafts",sha(a.root/"drafts.json"))
    else:
        if a.arm!="common":
            draft.validate(a.root,base.inputs(a.root))
        seed10.collect(a.root/a.arm,a.spool/a.arm)


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="task",required=True)
    for name in ("prepare","collect","run"):
        p=sub.add_parser(name)
        p.add_argument("root",type=Path)
        if name=="run":
            p.add_argument("cad",type=Path)
            p.add_argument("base",type=Path)
            p.add_argument("--current",type=Path)
            p.add_argument("--digest")
            p.add_argument("--workers",type=int,default=4)
            p.add_argument("--resume",action="store_true")
            p.add_argument("slots",nargs="+",choices=base.ORDER)
        else:
            p.add_argument("spool",type=Path)
            p.add_argument("arm",choices=("common","paired") if name=="prepare" else
                           ("common","retry"))
    main(parser.parse_args())
