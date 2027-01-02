# SPDX-License-Identifier: GPL-3.0-or-later
"""Run frozen R14 second opportunities. No external model sessions."""
from argparse import ArgumentParser
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import csv
import os
from pathlib import Path
import random

from experiment9 import sha, save, read
from run14 import R13_DIGEST, inputs, trial, wheel, pilot, decide, Stages
from runfeedback14 import schedule, SEED, ARMS

DIGEST = "ed3fb81f18f763dbc0ceaead3b2ba751e81fe3cdb961f1f1fb447e61d5d03dfa"


def path_for(work,arm):
    return work/"native"/arm


def link(src,dst):
    if dst.is_symlink() and dst.resolve(strict=True)==src.resolve(strict=True):
        return
    if not src.is_dir():
        raise ValueError("missing source")
    dst.symlink_to(src.resolve(),target_is_directory=True)


def setup(runner,work):
    plan = read(work/"schedule.json")
    if schedule(runner)!={k:v for k,v in plan.items() if k!="prompts"}:
        raise ValueError("schedule drift")
    jobs = read(work/"inputs.json")
    groups = defaultdict(list)
    assignments = defaultdict(dict)
    records = []
    for t in plan["rows"]:
        arm,slot,k = t["arm"],t["slot"],t["case"]
        if k in assignments[arm]:
            raise ValueError("duplicate session")
        src = work/"jobs"/slot
        event = read(src/"session.json")
        if event["question"]!=plan["prompts"][slot]:
            raise ValueError("wrong prompt")
        usage = event.get("usage") or {}
        records.append(dict(**t,question=event["question"],response=event["response"],
                            failed=event.get("failed"),author_s=event.get("duration"),
                            input_tokens=usage.get("input_tokens"),cached=usage.get("cached_input_tokens"),
                            output_tokens=usage.get("output_tokens")))
        assignments[arm][k] = jobs[slot]
        groups[k].append(arm)
        dst = path_for(work,arm)/"capacity2"/"jobs"
        dst.mkdir(exist_ok=True,parents=True)
        link(src,dst/k)
        runs = path_for(work,arm)/"runs"/k
        runs.mkdir(exist_ok=True,parents=True)
        link(runner/"runs"/k/"capacity",runs/"capacity")
    if len(groups)!=16 or any(sorted(v)!=sorted(ARMS) for v in groups.values()):
        raise ValueError("unbalanced groups")
    for arm in ARMS:
        dest = path_for(work,arm)/"capacity2"/"inputs.json"
        if not dest.exists():
            save(dest,assignments[arm])
        if read(dest)!=assignments[arm]:
            raise ValueError("changed model assignment")
    rng = random.Random(SEED+1)
    for group in groups.values():
        rng.shuffle(group)
    for target,report in (("sessions.json",records),("order.json",dict(groups))):
        dst = work/target
        if dst.exists() and read(dst)!=report:
            raise ValueError("changed receipts")
        if not dst.exists():
            save(dst,report)
    print("sessions",len(records),"order",sha(work/"order.json"),flush=True)
    return groups


def run(a):
    if wheel(a.base)!=R13_DIGEST or wheel(a.current)!=DIGEST:
        raise ValueError("incorrect treatment wheels")
    if (int(os.environ["HASLAM_FR_SLOTS"])!=4 or os.environ["HASLAM_FR_XMX"]!="2g" or
            a.workers not in range(1,5)):
        raise ValueError("different resources")
    a.digest = DIGEST
    source = inputs(a.runner)
    groups = setup(a.runner,a.work)
    pilot.decision = decide
    pilot.Stages = Stages

    def group(k):
        prior = []
        for arm in groups[k]:
            root = path_for(a.work,arm)
            attempts = root/"runs"/k
            # Reuse only the initial or an earlier matched feedback route.
            # Peer names are aliases understood by the frozen trial harness.
            for alias,peer in zip(("raw","fit","retry"),prior):
                link(peer,attempts/alias)
            trial(root,k,source[k],"capacity2",a)
            final = attempts/"capacity2"
            result = read(final/"result.json")
            if result.get("native_policy_sha256")!=read(attempts/"capacity"/"result.json")["native_policy_sha256"]:
                raise ValueError("native policy drift")
            prior.append(final)
            print("finished",k,arm,flush=True)

    with ThreadPoolExecutor(a.workers) as pool:
        list(pool.map(group,groups))


def publish(a):
    from registered14 import submitted
    from options14 import bundle
    source = inputs(a.runner)
    groups = setup(a.runner,a.work)
    batches = defaultdict(list)
    evidence = []
    for key in sorted(groups):
        j = source[key]
        b,s = j["board"],j["seed"]
        human = bundle(Path(j["data"])/"human.kicad_pcb")
        for arm in ("capacity",*ARMS):
            directory = (a.runner/"runs"/key/"capacity" if arm=="capacity"
                         else path_for(a.work,arm)/"runs"/key/"capacity2")
            pcb = directory/"board.kicad_pcb"
            ticket = directory/"result.json"
            r = read(ticket) if ticket.exists() else {}
            if r and (r["start_sha256"]!=j["pcb"] or not r["source_intact"] or r["name"]!=b or r["seed"]!=s):
                raise ValueError("unbound trial")
            h = None
            if submitted(directory):
                h = sha(pcb)
                if bundle(pcb)!={**human,".kicad_pcb":h}:
                    raise ValueError("different project")
                batches[b].append(dict(board=b,seed=s,arm=arm,file=str(pcb.resolve()),sha256=h))
            stages = r.get("stages",{})
            evidence.append(dict(board=b,seed=s,arm=arm,status=r.get("status","skip"),sha256=h,
                                 attempted=r.get("attempted",False),shared=bool(r.get("shared_stages")),
                                 wall_s=r.get("total_s"),planning_s=r.get("plan_s"),
                                 peak_KiB=r.get("peak_stage_rss_KiB"),
                                 cpu_s=sum(t.get("user_s",0)+t.get("system_s",0)
                                           for t in stages.values()) if stages else None))
    if len(evidence)!=80:
        raise ValueError("missing opportunities")
    dest = a.lead/"ablation"
    dest.mkdir(exist_ok=True)
    for b,rows in batches.items():
        target = dest/("feedback-"+b+".json")
        if target.exists() and read(target)!=rows:
            raise ValueError("changed batch")
        temp = target.with_suffix(".new")
        save(temp,rows)
        temp.replace(target)
    with (a.lead/"feedback-cost.csv").open("w",newline="") as f:
        w = csv.DictWriter(f,fieldnames=evidence[0])
        w.writeheader()
        w.writerows(evidence)
    print("bound",sum(map(len,batches.values())))


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("runner",type=Path)
    p.add_argument("work",type=Path)
    sub = p.add_subparsers(dest="action",required=True)
    sub.add_parser("setup")
    q = sub.add_parser("run")
    for flag in ("cad","base","current"):
        q.add_argument(flag,type=Path)
    q.add_argument("--workers",type=int,default=4)
    q.add_argument("--resume",action="store_true")
    sub.add_parser("publish").add_argument("lead",type=Path)
    args = p.parse_args()
    if args.action=="setup":
        setup(args.runner,args.work)
    elif args.action=="run":
        run(args)
    else:
        publish(args)
