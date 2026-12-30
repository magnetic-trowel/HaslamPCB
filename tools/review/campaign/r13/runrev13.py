# SPDX-License-Identifier: GPL-3.0-or-later
"""Generate blinded PCB revision requests and run the three second opportunities.

The R12 policy is route12.hybrid. R13 receives its own native diagnostics,
exit hints, and local measurements only. No independent outcome can enter.
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from hashlib import sha256

import coach10
from experiment9 import read, save, sha
from retry10 import message
from seed10 import emit
import pilot
from route12 import options, posed, BUDGET
from run13 import decision, base_decision
from sources12 import verify

FOLLOW = {"raw":"retry", "fit":"coach", "capacity":"revise"}
ARMS = {"retry":"retry", "hybrid":"coach", "capacity2":"revise"}


def prep(root, spool, first):
    destination = root/FOLLOW[first]
    jobs, prompts = {}, {}
    for k,j in read(root/"common/inputs.json").items():
        d = root/"common/jobs"/k
        if sha(d/"problem.json")!=j["identity"]:
            raise ValueError("stale problem")
        problem = read(d/"problem.json")
        original = posed(root/"common",k,j)
        attempt = root/"runs"/k/first
        prev,reserve = coach10.previous(attempt,j,dict(requested=original) if original else None,
                                        problem,assisted=first!="raw")
        if first=="capacity" and (attempt/"decision.json").exists():
            trial = read(attempt/"decision.json")
            prev["estimated_straight_tree_conflicts_before_routing"] = trial["routing"]["exit_capacity"]
        out = destination/"jobs"/k
        out.mkdir(parents=True)
        save(out/"problem.json",problem)
        save(out/"previous.json",prev)
        jobs[k] = dict(j,previous=sha(out/"previous.json"))
        if reserve:
            save(out/"reserve.json",reserve)
            jobs[k]["reserve"] = sha(out/"reserve.json")
        prompts[k] = message(problem,read(out/"previous.json"))
    save(destination/"inputs.json",jobs)
    emit(spool,prompts)


def run(a):
    root = a.root.resolve()
    pins = verify(root/"selection")
    jobs = read(root/"common/inputs.json")
    approvals = read(root/"roles/roles.json")
    def select(args, snapshot, intent, runner):
        policy = decision if args.arm=="capacity" else base_decision
        return policy(args, snapshot, intent, runner)
    pilot.decision = select

    def trial(row):
        k,slot = row
        j = jobs[k]
        if pins[j["board"]]["inputs"]["start.kicad_pcb"]!=j["pcb"]:
            raise ValueError("wrong board")
        d = root/"runs"/k
        arm = dict(retry="raw",hybrid="layout",capacity2="capacity")[slot]
        folder = root/ARMS[slot]
        follow = read(folder/"inputs.json")[k]
        if any(follow.get(n)!=v for n,v in j.items()):
            raise ValueError("changed start")
        meta, reserve = None, None
        if slot=="capacity2":
            poses = posed(folder,k,j)
            if poses is None:
                poses = posed(root/"common",k,j)
        else:
            poses, meta, _ = options(d,k,j,slot,approvals)
        if poses is None:
            save(d/(slot+".skip"),dict(status="missing drawing",board=j["board"],seed=j["seed"]))
            return
        if slot!="retry" and "reserve" in follow:
            reserve = folder/"jobs"/k/"reserve.json"
            if sha(reserve)!=follow["reserve"]:
                raise ValueError("changed routing instruction")
        pose = d/(slot+".json")
        save(pose,dict(requested=poses))
        extra = None
        if meta:
            extra = d/(slot+".options.json")
            save(extra,meta)
        peer = {"retry":"raw","capacity2":"capacity","hybrid":"fit"}[slot]
        prior = d/peer
        out = d/slot
        args = SimpleNamespace(data=Path(j["data"]),source=None,
                    wheel_python=a.current if slot=="capacity2" else a.previous,
                    placement_only=False,reuse=[],share_route=[prior] if not reserve and
                    (prior/"result.json").exists() else [],pose=pose,competition=extra,
                    seat_from=None,optional_reserve=bool(reserve),out=out,seed=j["seed"],arm=arm,
                    time=BUDGET["time_s"],rounds=BUDGET["rounds"],pitch=BUDGET["pitch_mm"],
                    cad=a.cad,plan_only=False,v1=False,intent=None,reserve=reserve,reservation_id="all")
        pilot.experiment(args)
        result = read(out/"result.json")
        if not result["source_intact"] or result["start_sha256"]!=j["pcb"]:
            raise ValueError("changed source")

    # Interleave arms before including another seed. Deterministic case order.
    order = sorted(jobs,key=lambda k:sha256(k.encode()).digest())
    queue = [(k,slot) for k in order for slot in a.arms]
    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(trial,queue))


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    sub = p.add_subparsers(required=True,dest="action")
    before = sub.add_parser("prepare")
    before.add_argument("root",type=Path)
    before.add_argument("spool",type=Path)
    before.add_argument("first",choices=FOLLOW)
    after = sub.add_parser("run")
    for name in ("root","cad","previous","current"):
        after.add_argument(name,type=Path)
    after.add_argument("arms",choices=ARMS,nargs="+")
    after.add_argument("--workers",type=int,default=1)
    a = p.parse_args()
    if a.action=="prepare":
        prep(a.root.resolve(),a.spool,a.first)
    else:
        run(a)
