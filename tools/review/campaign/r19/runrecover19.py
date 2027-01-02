# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate recovery study for frozen no-candidate fits. Never edit the primary."""
from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os

from run19 import SEEDS,R18
import run18 as control
from run18 import pilot,base,seed10,sha,read,save,draft,wheel,CONTROL
from runstats15 import models


def missing(root):
    for k,j in base.inputs(root).items():
        p=root/"runs"/k/"fit/result.json"
        receipt=read(p)
        if receipt["status"]=="no candidate" and not receipt.get("sha256"):
            if (receipt["start_sha256"]!=j["pcb"] or not receipt["source_intact"]
                    or receipt["planner_sha256"]!=CONTROL):
                raise ValueError("unbound primary hold")
            yield k,j,sha(p)


def recovered(root,jobs):
    return {k:j for k,j in jobs.items() if draft.base(root,k,j)[1]}


def publish(root,jobs,active,a):
    manifests={j["board"]:[] for j in jobs.values()}
    ledger=[]
    for k,j in jobs.items():
        for arm in ["fit","retry","capacity2"]:
            out=root/"runs"/k/arm
            if arm!="fit" and k not in active:
                ledger.append(dict(case=k,arm=arm,status="no measured recovery"))
                continue
            p=out/"result.json"
            if not p.exists():
                p=out.with_suffix(".skip")
            r=read(p)
            if r.get("planner_sha256")!={"fit":a.new_digest,"retry":None,"capacity2":R18}[arm]:
                raise ValueError("wheel mismatch")
            if arm=="capacity2":
                req=read(out/"request.json")
                if req["evolve"]!=draft.evolve(root,k,j,arm):
                    raise ValueError("mismatched recovery parent")
            if r.get("sha256"):
                path=out/"board.kicad_pcb"
                if sha(path)!=r["sha256"] or not r["source_intact"] or r["start_sha256"]!=j["pcb"]:
                    raise ValueError("changed board")
                manifests[j["board"]].append(dict(board=j["board"],seed=j["seed"],
                    arm=arm,file=str(path),sha256=r["sha256"]))
            ledger.append(dict(case=k,arm=arm,result_sha256=sha(p),status=r["status"],
                planner_sha256=r.get("planner_sha256"),board_sha256=r.get("sha256"),
                shared_trial_sha256=r.get("shared_trial_sha256"),shared_s=r.get("shared_s",0),
                total_s=r.get("total_s"),peak_KiB=r.get("peak_stage_rss_KiB"),
                opens=r.get("opens"),errors=sum((r.get("errors") or {}).values()),
                failed_stage=r.get("failed_stage")))
    save(root/"diagnostic.json",dict(primary_credit=False,holds=read(root/"holds.json"),
         sessions=[x for x in models(root) if x["kind"]=="retry"],trials=ledger))
    for board,entries in manifests.items():
        p=root/(board+".json")
        save(p,entries)
        print(board,len(entries),sha(p))


def main(a):
    control.SEEDS=SEEDS
    control.setup()
    root=a.root.resolve()/"recovery"
    jobs,holds={},{}
    for k,j,h in missing(root.parent):
        jobs[k],holds[k]=j,h
    if not jobs:
        raise ValueError("no held cases")
    if (wheel(a.new)!=a.new_digest or wheel(a.base)!=CONTROL or wheel(a.current)!=R18
           or os.environ["HASLAM_FR_XMX"]!="2g"):
        raise ValueError("wrong wheels or memory budget")
    a.digest=R18
    a.resume=False
    pilot.Stages=base.Stages
    def choose(opts,*args):
        if opts.slot=="fit":
            opts.planner,opts.planner_sha=a.new,a.new_digest
        return control.decide(opts,*args)
    pilot.decision=choose
    if a.task=="fit":
        root.mkdir()
        (root/"common").symlink_to(root.parent/"common",target_is_directory=True)
        save(root/"holds.json",holds)
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda k:base.trial(root,k,jobs[k],"fit",a),jobs))
        active=recovered(root,jobs)
        if active:
            draft.prompts(root,a.spool,active)
            draft.validate(root,active)
        print("recovered",len(active))
    if read(root/"holds.json")!=holds:
        raise ValueError("primary holds changed")
    active=recovered(root,jobs)
    if a.task=="revise" and active:
        draft.validate(root,active)
        seed10.collect(root/"retry",a.spool/"retry")
        def revise(k):
            base.trial(root,k,active[k],"retry",a)
            control.deterministic(root,k,active[k],a,"capacity2")
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(revise,active))
        draft.validate(root,active)
    if a.task=="revise" or not active:
        publish(root,jobs,active,a)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("task",choices=("fit","revise"))
    for name in ("root","spool","cad","base","current","new"):
        p.add_argument(name,type=Path)
    p.add_argument("new_digest")
    main(p.parse_args())
