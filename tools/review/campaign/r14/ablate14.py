# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare one software-only placement, and a second without a revision call.

Run separately from run14. The first arm sees a netlist and probes only.
The second reuses the original author's poses and excludes the attempted
placement. It never sees retry poses, outcomes of other arms or field data.
"""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace
import os

import pilot
from registered14 import submitted
from run14 import Stages, decide, inputs, posed, read, save, sha, wheel, R13_DIGEST

FROZEN = "ed3fb81f18f763dbc0ceaead3b2ba751e81fe3cdb961f1f1fb447e61d5d03dfa"


def case(root, key, j, name, args):
    original = root/"runs"/key
    folder = args.work/"runs"/key
    folder.mkdir(parents=True,exist_ok=True)
    out = folder/name
    if (out/"result.json").exists():
        if args.resume:
            return
        raise FileExistsError(out)
    missing = folder/(name+".skip")
    if missing.exists():
        if args.resume:
            return
        raise FileExistsError(missing)
    drawing, prior = {},None
    if name=="alternate":
        first = original/"capacity"
        if not (first/"result.json").exists():
            raise ValueError("wait for the sealed R14 first trial")
        initial = posed(root/"common",key,j)
        if (first/"decision.json").exists():
            prior = read(first/"decision.json").get("id")
        if not initial or not prior:
            save(missing,dict(reason="no author or no checked R14 first ID"))
            return
        drawing = initial
    if name in ("instruct","both"):
        if not args.notes or read(args.notes/"inputs.json")[key]!=j:
            raise ValueError("missing or changed skill brief")
        drawing = posed(args.notes,key,j)
        if drawing is None and name=="instruct":
            save(missing,dict(reason="no parseable poses"))
            return
    proposal = folder/(name+".json")
    save(proposal,dict(requested=drawing or {}))
    peers = [p for p in [original/"raw",original/"fit",original/"capacity",folder/"autonomous",folder/"instruct"]
             if p!=out and (p/"result.json").is_file() and (p/"placed.kicad_pcb").is_file()]
    options = SimpleNamespace(data=Path(j["data"]),source=None,wheel_python=args.base,
                planner=args.current,planner_sha=FROZEN,
                placement_only=False,reuse=[],share_route=peers,pose=proposal,competition=None,
                seat_from=None,optional_reserve=False,out=out,seed=j["seed"],
                arm="raw" if name=="instruct" else "layout",slot="capacity",prior_id=prior,time=210,rounds=2,pitch=.5,
                cad=args.cad,plan_only=False,v1=False,intent=None,reserve=None,reservation_id="all")
    try:
        pilot.experiment(options)
    except Exception:
        if not (out/"result.json").exists():
            raise
    receipt = read(out/"result.json")
    if receipt["start_sha256"]!=j["pcb"] or not receipt["source_intact"]:
        raise ValueError("source changed")
    if name=="alternate" and (out/"decision.json").exists():
        new = read(out/"decision.json").get("id")
        expected = read(original/"capacity/plan.json")["exit_plan"]["route_order"]
        if not new or new!=next((k for k in expected if k!=prior),None):
            raise ValueError("different alternate")
    print(key,name,receipt.get("status"),flush=True)


def main(a):
    if wheel(a.base)!=R13_DIGEST or wheel(a.current)!=FROZEN:
        raise ValueError("changed software")
    if int(os.environ["HASLAM_FR_SLOTS"])<a.workers or os.environ["HASLAM_FR_XMX"]!="2g":
        raise ValueError("resource settings differ")
    jobs = inputs(a.runner)
    pilot.decision = decide
    pilot.Stages = Stages
    def run(k):
        for arm in a.arms:
            case(a.runner,k,jobs[k],arm,a)
    with ThreadPoolExecutor(a.workers) as pool:
        keys = sorted(jobs,key=lambda k:sha256(k.encode()).digest())
        list(pool.map(run,keys))
    rows = []
    for k,j in jobs.items():
        for arm in a.arms:
            folder = a.work/"runs"/k/arm
            board = folder/"board.kicad_pcb"
            if submitted(folder):
                rows.append(dict(board=j["board"],seed=j["seed"],arm=arm,
                                 file=str(board.resolve()),sha256=sha(board)))
    save(a.work/("submitted-"+"-".join(a.arms)+".json"),rows)


if __name__=="__main__":
    p = ArgumentParser()
    for key in ("runner","work","cad","base","current"):
        p.add_argument(key,type=Path)
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--resume",action="store_true")
    p.add_argument("--notes",type=Path)
    p.add_argument("arms",nargs="+",choices=["autonomous","alternate","instruct","both"])
    main(p.parse_args())
