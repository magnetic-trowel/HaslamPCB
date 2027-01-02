# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage the exact original R15 advice without asking for new poses or reranking."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import csv
import os
import shutil

from registered14 import submitted
from options14 import bundle
from run15 import ORDER, R14_DIGEST, Stages, inputs, pilot, read, save, sha, wheel

FROZEN = "5341f31d6f6d5d05f9d6c64f1c78836153d448c796a5d379435d25f7ef5176e0"


def advice(first):
    plan = read(first/"plan.json")
    picked = read(first/"decision.json")
    offer = plan["exit_plan"]["advice"]
    target = offer["alternative"]
    if not target or offer["relative_to"] != picked["id"] or target == picked["id"]:
        raise ValueError("not an alternative to the actual first drawing")
    choice, = [x for x in plan["alternatives"] if x["id"] == target]
    control, = [x for x in plan["alternatives"] if x["id"] == picked["id"]]
    if control != picked or choice["place"] == picked["place"]:
        raise ValueError("different initial decision or duplicate physical drawing")
    return plan, choice


def stage(args, snapshot, intent, runner):
    first = args.first
    plan, choice = advice(first)
    original = read(first/"result.json")
    report = read(first/"layout.json")
    loads, checks, fixed, drive = intent
    if (original.get("planner_sha256") != FROZEN or
            report["board_sha256"] != snapshot.saved.board_sha256 or
            original["request_sha256"] != report["request_sha256"] or
            report["inputs"]["spec"] != read(first/"request.json") or
            report["inputs"]["loads"] != loads or report["inputs"]["checks"] != checks or
            plan != report["placement"]):
        raise ValueError("different saved layout request")
    for file in ("request.json", "layout.json"):
        shutil.copyfile(first/file, runner.out/file)
    runner.wheel = args.planner
    runner.ledger.update(planner_sha256=FROZEN, reused_report=sha(first/"layout.json"),
                         request_sha256=report["request_sha256"])
    return plan, choice


def execute(root, name, row, args):
    base = root/"runs"/name
    out = root/"alternate"/"runs"/name/"alternate"
    if args.resume and (out/"result.json").exists():
        return
    peers = [base/m for m in ORDER if (base/m/"result.json").is_file()]
    opts = SimpleNamespace(data=Path(row["data"]), source=None, wheel_python=args.base,
            planner=args.current, first=base/"capacity", placement_only=False, reuse=[],
            share_route=peers, pose=None, competition=None, seat_from=None,
            optional_reserve=False, out=out, seed=row["seed"], arm="layout", slot="alternate",
            time=210, rounds=2, pitch=.5, cad=args.cad, plan_only=False, v1=False,
            intent=None, reserve=None, reservation_id="all")
    try:
        pilot.experiment(opts)
    except Exception:
        if not (out/"result.json").is_file():
            raise
    print(name, read(out/"result.json")["status"], flush=True)


def publish(root, jobs):
    logs = []
    boards = {}
    for name,row in sorted(jobs.items()):
        b,s = row["board"],row["seed"]
        reference = bundle(Path(row["data"])/"human.kicad_pcb")
        records = boards.setdefault(b,[])
        first = root/"runs"/name/"capacity"
        revision = root/"runs"/name/"capacity2"
        plan, choice = advice(first)
        revised = read(revision/"decision.json") if (revision/"decision.json").exists() else {}
        revision_record = read(revision/"result.json")
        first_id = plan["exit_plan"]["advice"]["relative_to"]
        author = read(root/"runs"/name/"capacity2.json")["requested"]
        feedback = read(root/"capacity2"/"jobs"/name/"previous.json")
        if feedback.get("alternate_placement") != plan["exit_plan"]["advice"]:
            raise ValueError("author never received the alternate")
        change = {ref:pose for ref,pose in choice["place"].items()
                  if pose != feedback["requested"].get(ref)}
        for arm,folder in (("capacity",first),("alternate",root/"alternate/runs"/name/"alternate")):
            r = read(folder/"result.json")
            if (r["start_sha256"]!=row["pcb"] or not r["source_intact"] or
                r["seed"]!=s or r["name"]!=b or r.get("planner_sha256")!=FROZEN or
                r["native_policy_sha256"]!=read(first/"result.json")["native_policy_sha256"]):
                raise ValueError("unbound trial")
            decision = read(folder/"decision.json")
            if decision["id"] != (first_id if arm=="capacity" else choice["id"]):
                raise ValueError("different alternative")
            pcb = folder/"board.kicad_pcb"
            digest = None
            if submitted(folder):
                digest=sha(pcb)
                if bundle(pcb)!={**reference,".kicad_pcb":digest}:
                    raise ValueError("different rules")
                records.append(dict(board=b,seed=s,arm=arm,file=str(pcb.resolve()),sha256=digest))
            stages=r["stages"]
            logs.append(dict(board=b,seed=s,arm=arm,status=r["status"],sha256=digest,
                first_id=first_id,advice_id=choice["id"],decision_id=decision["id"],
                revision_id=revised.get("id"),model_exact=author==choice["place"],
                alternate_changes=len(change),
                model_matches_changes=sum(author.get(key)==pose for key,pose in change.items()),
                revision_pose_match=bool(revision_record.get("pose_sha256")) and
                    revision_record["pose_sha256"]==r.get("pose_sha256"),
                shared_trial_sha256=r.get("shared_trial_sha256"),
                result_sha256=sha(folder/"result.json"),attempted=r["attempted"],
                shared=bool(r.get("shared_stages")),wall_s=r["total_s"],
                planning_s=r.get("plan_s"),peak_KiB=r.get("peak_stage_rss_KiB"),
                failed_stage=r.get("failed_stage"),
                cpu_s=sum(x.get("user_s",0)+x.get("system_s",0) for x in stages.values())))
    with (root/"alternate-cost.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=logs[0])
        w.writeheader()
        w.writerows(logs)
    for b,rows in boards.items():
        dest=root/"alternate"/(b+".json")
        if dest.exists():
            if read(dest)!=rows:
                raise ValueError("changed manifest")
            continue
        tmp=dest.with_suffix(".new")
        save(tmp,rows)
        tmp.rename(dest)


def main(a):
    if wheel(a.base)!=R14_DIGEST or wheel(a.current)!=FROZEN:
        raise ValueError("wheel mismatch")
    if int(os.environ["HASLAM_FR_SLOTS"])<a.workers or os.environ["HASLAM_FR_XMX"]!="2g":
        raise ValueError("unmatched native budget")
    root=a.runner.resolve()
    jobs=inputs(root)
    for name in jobs:
        for slot in ORDER:
            folder=root/"runs"/name/slot
            if (folder/"result.json").exists()==folder.with_suffix(".skip").exists():
                raise ValueError("incomplete primary ledger")
        advice(root/"runs"/name/"capacity")
    pilot.decision=stage
    pilot.Stages=Stages
    with ThreadPoolExecutor(a.workers) as pool:
        keys=sorted(jobs,key=lambda k:sha256(k.encode()).digest())
        list(pool.map(lambda k:execute(root,k,jobs[k],a),keys))
    publish(root,jobs)


if __name__=="__main__":
    p=ArgumentParser()
    for key in ("runner","cad","base","current"):
        p.add_argument(key,type=Path)
    p.add_argument("--workers",type=int,default=4)
    p.add_argument("--resume",action="store_true")
    main(p.parse_args())
