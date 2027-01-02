# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared R17 draft for both deterministic revisions and one blind author."""
import math
from rundraft17 import AGAIN,base,common,geometry,retry10,seed10,read,save,sha


def evolve(root,key,job,slot):
    binding,loss=base(root,key,job)
    if not loss or slot not in ("hybrid","capacity2"):
        raise ValueError("missing losses or unknown condition")
    spec=dict(rounds=3,loss_W=loss,parent_sha256=binding["sha256"])
    if slot=="capacity2":
        rails=read(root/"runs"/key/"fit"/"measured.json")["results"]
        spec["j_eff_A_mm2"]={net:value for net in loss
              if type(value:=rails[net].get("j_eff_A_mm2")) in (int,float)
              and math.isfinite(value) and value>0}
    return spec


def prompts(root,spool,jobs):
    retry10.AGAIN=AGAIN
    packets,questions,index={},{},{}
    for key,job in jobs.items():
        binding,problem,native,_,_=common(root,key,job)
        folder=root/"retry/jobs"/key
        folder.mkdir(parents=True)
        save(folder/"problem.json",problem)
        save(folder/"previous.json",native)
        packets[key]=dict(job,previous=sha(folder/"previous.json"))
        questions[key]=retry10.message(problem,read(folder/"previous.json"))
        index[key]=binding
    save(root/"retry/inputs.json",packets)
    seed10.emit(spool/"retry",questions)
    save(root/"drafts.json",index)


def validate(root,jobs):
    frames=read(root/"drafts.json")
    packets=read(root/"retry/inputs.json")
    if set(frames)!=set(jobs) or set(packets)!=set(jobs):
        raise ValueError("changed draft slate")
    for key,job in jobs.items():
        if base(root,key,job)[0]!=frames[key]:
            raise ValueError("changed parent")
        folder=root/"retry/jobs"/key
        receipt=packets[key]
        if (any(receipt.get(k)!=v for k,v in job.items()) or
                sha(folder/"problem.json")!=job["identity"] or
                sha(folder/"previous.json")!=receipt["previous"]):
            raise ValueError("changed revision packet")
        previous=read(folder/"previous.json")
        if set(previous)-{"requested","native","routed_draft","error"}:
            raise ValueError("privileged native revision")
        if frames[key]["sha256"]:
            chosen=read(root/"runs"/key/"fit/decision.json")
            if previous["requested"]!=chosen["place"] or "routed_draft" not in previous:
                raise ValueError("different shared parent")
