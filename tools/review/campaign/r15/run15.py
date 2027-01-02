# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired R15 study, adapted from run14. Both planners get the same trial policy."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import os
import json
import subprocess

import coach10
import pilot
import seed10
from experiment9 import read, save, sha
from retry10 import message
from route12 import posed
from sources12 import verify

SEEDS = {17431, 49367}
FIRST = {"retry":"raw", "hybrid":"fit", "capacity2":"capacity"}
ORDER = ("raw", "fit", "capacity", "retry", "hybrid", "capacity2")
R15 = {"capacity", "capacity2"}
R14_DIGEST = "e666667d647b641ed0213f2f06c3368fbc823581817260e54033e2148b153082"
BASE = pilot.decision


def sealed(root):
    enrolled = root/"selection"
    pins = verify(enrolled)
    if not pins or any(set(j["seeds"])!=SEEDS for j in pins.values()):
        raise ValueError("unregistered schedule")
    casefiles = read(enrolled/"public.json")
    expected = {(b,s) for b in pins for s in SEEDS}
    if {(j["name"],s) for j in casefiles for s in j["seeds"]}!=expected:
        raise ValueError("mismatched sample")
    return pins, casefiles


def inputs(root):
    pins, _ = sealed(root)
    control = root/"common"
    jobs = read(control/"inputs.json")
    if len(jobs)!=len(pins)*len(SEEDS):
        raise ValueError("trial count")
    for k,j in jobs.items():
        if (k!=j["board"]+"-"+str(j["seed"]) or j["seed"] not in SEEDS or
                j["pcb"]!=pins[j["board"]]["inputs"]["start.kicad_pcb"] or
                sha(Path(j["data"])/"start.kicad_pcb")!=j["pcb"] or
                sha(control/"jobs"/k/"problem.json")!=j["identity"]):
            raise ValueError("changed start")
    return jobs


def questions(root, spool, arm):
    if arm=="common":
        _, cases = sealed(root)
        for case in cases:
            checks = read(Path(case["data"])/"checks.json")
            loops = checks.get("loops", {})
            if not loops or any(not x.get("receiver") or not x.get("drive") for x in loops.values()):
                raise ValueError("incomplete transient port declaration")
            preview = seed10.material(Path(case["data"]))
            shown = preview.get("separate_transient_tests", {})
            if any(shown.get(k,{}).get("receiver")!=v["receiver"] for k,v in loops.items()):
                raise ValueError("incomplete author briefing")
        seed10.build(cases, root/arm, spool)
        inputs(root)
        return
    jobs, prompts = {}, {}
    first = FIRST[arm]
    for k,j in inputs(root).items():
        problem = read(root/"common/jobs"/k/"problem.json")
        trial = root/"runs"/k/first
        initial = posed(root/"common",k,j)
        if (trial/"result.json").exists() and (trial/"decision.json").exists() and (
                (trial/"drc.json").is_file() or (trial/"preflight.json").is_file()):
            prev,reserve = coach10.previous(trial,j,dict(requested=initial or {}),problem,assisted=arm!="retry")
            if arm!="retry":
                decision = read(trial/"decision.json")
                routing = decision.get("routing",{})
                for field in ("exit_capacity","route_trials","receiver_paths"):
                    if field in routing:
                        prev["estimated_"+field] = routing[field]
                if (trial/"plan.json").is_file():
                    advice = read(trial/"plan.json").get("exit_plan",{}).get("advice")
                    if advice:
                        prev["alternate_placement"] = advice
        else:
            # A missing or malformed reply still consumes the original turn.
            prev,reserve = dict(error="No native diagnostics available", requested=initial or {}),None
        new = root/arm/"jobs"/k
        new.mkdir(parents=True)
        save(new/"problem.json",problem)
        save(new/"previous.json",prev)
        jobs[k] = dict(j,previous=sha(new/"previous.json"))
        if reserve:
            save(new/"reserve.json",reserve)
            jobs[k]["reserve"] = sha(new/"reserve.json")
        prompts[k] = message(problem,read(new/"previous.json"))
    save(root/arm/"inputs.json",jobs)
    seed10.emit(spool,prompts)


def decide(a,snapshot,intent,runner):
    if a.arm=="raw":
        return BASE(a,snapshot,intent,runner)
    loads,checks,fixed,drive = intent
    req = read(a.pose)["requested"]
    if set(req).intersection(fixed):
        raise ValueError("fixed pose")
    spec = dict(fixed=fixed,requested=req,drive=drive,seed=a.seed,
                limit=5, exit_capacity=True, route_trials=True)
    # Only layout construction and staging use the treatment wheel.
    # The common CAD, router, reserve stage and electrical reader stay pinned.
    runner.wheel = a.planner
    runner.ledger["planner_sha256"] = a.planner_sha
    pilot.save(runner.out/"request.json",spec)
    flags = ["start.kicad_pcb","--layout","request.json"]
    if loads:
        flags += ["--loads","loads.json"]
    if checks:
        flags += ["--checks","checks.json"]
    try:
        report = runner.reviewer("layout",flags,output="layout.json",accept=(0,1))
    except (json.JSONDecodeError,subprocess.CalledProcessError,subprocess.TimeoutExpired) as exc:
        # Preserve the failed planning charge. Never stage its output.
        runner.ledger["planner_failure"] = type(exc).__name__
        runner.ledger.pop("failed_stage",None)
        runner.wheel = a.wheel_python
        if not req:
            return None,None
        a.arm = "raw"
        runner.ledger["literal_fallback"] = True
        return None,dict(kind="literal fallback",place=req)
    if (report["board_sha256"]!=snapshot.saved.board_sha256 or report["inputs"]["spec"]!=spec
            or report["inputs"]["loads"]!=loads or report["inputs"]["checks"]!=checks):
        raise ValueError("reviewer inputs differ")
    runner.ledger["solver_version"] = report["solver_version"]
    runner.ledger["request_sha256"] = report["request_sha256"]
    plan = report["placement"]
    order = plan.get("exit_plan",{}).get("route_order",[])
    if plan["alternatives"] and not order:
        raise ValueError("missing routing order")
    wanted = next((i for i in order if i!=a.prior_id),None)
    if wanted is not None:
        (choice,) = [r for r in plan["alternatives"] if r["id"]==wanted]
        return plan,choice
    runner.wheel = a.wheel_python
    if not req or order:
        return plan,None
    # No checked pose available. Spend the opportunity on the author's
    # unmodified drawing subject to the same native and referee gates.
    a.arm = "raw"
    runner.ledger["literal_fallback"] = True
    return plan,dict(kind="literal fallback",place=req)


class Stages(pilot.Stages):
    def __init__(self,out,ledger,wheel):
        super().__init__(out,ledger,wheel)
        self.common = self.wheel

    def stage(self,choice,placed,original):
        super().stage(choice,placed,original)
        self.wheel = self.common


def wheel(python):
    path, = python.parent.parent.parent.glob("*.whl")
    return sha(path)


def trial(root, k, j, slot, a):
    folder = root/"runs"/k
    folder.mkdir(exist_ok=True,parents=True)
    out = folder/slot
    if (out/"result.json").is_file() or (folder/(slot+".skip")).exists():
        if a.resume:
            return
        raise FileExistsError(out)
    prior = reserve = None
    session = root/(slot if slot in FIRST else "common")
    poses = posed(session,k,j)
    author = slot in ("raw","retry")
    if slot in FIRST:
        record = read(session/"inputs.json")[k]
        if any(record.get(n)!=v for n,v in j.items()):
            raise ValueError("changed revision case")
        p = folder/FIRST[slot]/"decision.json"
        if p.exists():
            prior = read(p).get("id")
        if "reserve" in record:
            reserve = session/"jobs"/k/"reserve.json"
            if sha(reserve)!=record["reserve"]:
                raise ValueError("changed prewire")
    if poses is None and author:
        save(folder/(slot+".skip"),dict(status="missing drawing",board=j["board"],seed=j["seed"]))
        return
    proposal = folder/(slot+".json")
    save(proposal,dict(requested=poses or {}))
    peers = [] if reserve else [folder/p for p in ORDER[:ORDER.index(slot)]
            if (folder/p/"result.json").is_file()]
    options = SimpleNamespace(data=Path(j["data"]),source=None,wheel_python=a.base,
                planner=a.current if slot in R15 else a.base,
                planner_sha=a.digest if slot in R15 else R14_DIGEST,
                placement_only=False,reuse=[],share_route=peers,pose=proposal,competition=None,
                seat_from=None,optional_reserve=bool(reserve),out=out,seed=j["seed"],
                arm="raw" if author else "layout",slot=slot,prior_id=prior,
                time=210,rounds=2,pitch=.5,cad=a.cad,plan_only=False,v1=False,intent=None,
                reserve=reserve,reservation_id="all")
    try:
        pilot.experiment(options)
    except Exception:
        if not (out/"result.json").exists():
            raise
        # The durable failed result consumes its slot. Never repeat it.
    row = read(out/"result.json")
    if not row["source_intact"] or row["start_sha256"]!=j["pcb"]:
        raise ValueError("changed source")
    print("recorded",k,slot,flush=True)


def run(a):
    root = a.root.resolve()
    jobs = inputs(root)
    if wheel(a.base)!=R14_DIGEST:
        raise ValueError("incorrect R14 wheel")
    if set(a.slots)&R15 and (not a.current or not a.digest or wheel(a.current)!=a.digest):
        raise ValueError("incorrect R15 wheel")
    if int(os.environ["HASLAM_FR_SLOTS"])<a.workers or os.environ["HASLAM_FR_XMX"]!="2g":
        raise ValueError("unexpected resource settings")
    pilot.decision = decide
    pilot.Stages = Stages
    def group(k):
        for slot in a.slots:
            trial(root,k,jobs[k],slot,a)
    keys = sorted(jobs,key=lambda k:sha256(k.encode()).digest())
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(group,keys))


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="task",required=True)
    for name in ("prepare","collect"):
        q = sub.add_parser(name)
        q.add_argument("root",type=Path)
        q.add_argument("spool",type=Path)
        q.add_argument("arm",choices=["common",*FIRST])
    q = sub.add_parser("run")
    for flag in ("root","cad","base"):
        q.add_argument(flag,type=Path)
    q.add_argument("--current",type=Path)
    q.add_argument("--digest")
    q.add_argument("--resume",action="store_true")
    q.add_argument("--workers",type=int,default=4)
    q.add_argument("slots",nargs="+",choices=ORDER)
    a = p.parse_args()
    if a.task=="prepare":
        questions(a.root.resolve(),a.spool,a.arm)
    elif a.task=="collect":
        seed10.collect(a.root/a.arm,a.spool)
    else:
        run(a)
