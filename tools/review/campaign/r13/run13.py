# SPDX-License-Identifier: GPL-3.0-or-later
"""Reproduce paired first starts with the R12 pilot and two independent R13 options.

Requires the same Linux PYTHONPATH as route12.py. The common jobs are
generated and collected using seed10.py with sessions.ps1 -SingleTurn.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pilot
from experiment9 import read, save, sha
from route12 import posed, BUDGET
from sources12 import verify

base_decision = pilot.decision


def decision(args, snapshot, intent, runner):
    if args.arm in ("fit", "raw"):
        return base_decision(args, snapshot, intent, runner)
    loads, checks, fixed, drive = intent
    req = read(args.pose)["requested"]
    if set(req).intersection(fixed):
        raise ValueError("invalid original poses")
    spec = dict(fixed=fixed, requested=req, drive=drive, seed=args.seed, limit=3,
                exit_capacity=True)
    pilot.save(runner.out/"request.json", spec)
    flags = ["start.kicad_pcb", "--layout", "request.json"]
    if loads:
        flags.extend(["--loads", "loads.json"])
    if checks:
        flags.extend(["--checks", "checks.json"])
    full = runner.reviewer("layout", flags, output="layout.json", accept=(0,1))
    if (full["board_sha256"]!=snapshot.saved.board_sha256 or full["inputs"]["spec"]!=spec
            or full["inputs"]["loads"]!=loads or full["inputs"]["checks"]!=checks):
        raise ValueError("reviewer inputs differ")
    runner.ledger["solver_version"] = full["solver_version"]
    runner.ledger["request_sha256"] = full["request_sha256"]
    report = full["placement"]
    if not report["alternatives"]:
        return report, None
    plan = report["exit_plan"]
    wanted = plan["suggested" if args.arm=="capacity" else "independent"]
    if not wanted:
        return report, None
    (choice,) = [r for r in report["alternatives"] if r["id"]==wanted]
    return report, choice


def run(a):
    root = a.root.resolve()
    jobs = read(root/"common/inputs.json")
    pins = verify(root/"selection")
    expected = {(b,s) for b,case in pins.items() for s in case["seeds"]}
    if len(jobs)!=len(expected) or {(j["board"],j["seed"]) for j in jobs.values()}!=expected:
        raise ValueError("incomplete paired sample")
    pilot.decision = decision

    def trial(k):
        j = jobs[k]
        d = Path(j["data"])
        if pins[j["board"]]["inputs"]["start.kicad_pcb"]!=j["pcb"] or sha(d/"start.kicad_pcb")!=j["pcb"]:
            raise ValueError("changed board")
        folder = root/"runs"/k
        folder.mkdir(exist_ok=True,parents=True)
        for arm in a.arms:
            poses = posed(root/"common",k,j)
            if poses is None:
                save(folder/(arm+".skip"),dict(status="missing drawing",board=j["board"],seed=j["seed"]))
                continue
            out = folder/arm
            pose = folder/(arm+".json")
            save(pose,dict(requested=poses))
            peer = {"fit":"raw","independent":"capacity"}.get(arm)
            shared = [folder/peer] if peer and (folder/peer/"result.json").exists() else []
            args = SimpleNamespace(data=d,source=None,wheel_python=a.python,placement_only=False,
                                   reuse=[],share_route=shared,pose=pose,competition=None,seat_from=None,
                                   optional_reserve=False,out=out,seed=j["seed"],arm=arm,
                                   time=BUDGET["time_s"],rounds=BUDGET["rounds"],pitch=BUDGET["pitch_mm"],
                                   cad=a.cad,plan_only=False,v1=False,intent=None,reserve=None,
                                   reservation_id="all")
            pilot.experiment(args)
            row = read(out/"result.json")
            if row.get("source_intact") is not True or row.get("start_sha256")!=j["pcb"]:
                raise ValueError("source changed")
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(trial,jobs))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root","cad","python"):
        p.add_argument(name,type=Path)
    p.add_argument("arms",choices=("raw","fit","capacity","independent"),nargs="+")
    p.add_argument("--workers",type=int,default=3)
    run(p.parse_args())
