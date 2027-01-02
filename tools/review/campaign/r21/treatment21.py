# SPDX-License-Identifier: GPL-3.0-or-later
"""R21 coach and path arms. Native retry and aided retry both use literal poses."""
import json
import subprocess
import time
from pathlib import Path

import run18
from run18 import base, draft, read, save, sha, wheel

FEEDBACK=r"""
import json,sys
from pathlib import Path
from haslam_review.review.coach import feedback
f=Path(sys.argv[1])
def read(name):
    return json.loads((f/name).read_bytes())
notes=feedback(f/"board.kicad_pcb",read("checks.json"),read("loads.json"),read("drc.json"),
               read("measured.json") if (f/"measured.json").exists() else None)
print(json.dumps(notes,allow_nan=False))
"""


def questions(a,panel):
    if not a.digest or wheel(a.current)!=a.digest:
        raise ValueError("unbound coach")
    root=a.root
    draft.validate(root,panel)
    packets,questions={},{}
    frames=read(root/"drafts.json")
    for k,j in panel.items():
        f=root/"runs"/k/"fit"
        old=root/"retry/jobs"/k
        out=root/"capacity2/jobs"/k
        out.mkdir(parents=True)
        problem=read(old/"problem.json")
        previous=read(old/"previous.json")
        before=time.monotonic()
        if frames[k]["sha256"]:
            if sha(f/"board.kicad_pcb")!=frames[k]["sha256"]:
                raise ValueError("changed draft")
            call=subprocess.run([a.current,"-I","-B","-c",FEEDBACK,str(f)],check=True,
                               capture_output=True,timeout=180,text=True)
            previous["physics_review"]=json.loads(call.stdout)
        cost=time.monotonic()-before
        save(out/"problem.json",problem)
        save(out/"previous.json",previous)
        packets[k]=dict(j,previous=sha(out/"previous.json"),draft=frames[k]["sha256"],
                        coach_sha256=a.digest,coach_s=cost)
        questions[k]=draft.retry10.message(problem,previous)
    save(root/"capacity2/inputs.json",packets)
    draft.seed10.emit(a.spool/"capacity2",questions)
    validate(root,panel,a.digest)


def validate(root,panel,digest):
    aids=read(root/"capacity2/inputs.json")
    frames=read(root/"drafts.json")
    if set(aids)!=set(panel):
        raise ValueError("changed coached slate")
    for k,j in panel.items():
        f=root/"capacity2/jobs"/k
        rec=aids[k]
        info=read(f/"previous.json")
        advice=info.pop("physics_review",None)
        if (rec["coach_sha256"]!=digest or rec["draft"]!=frames[k]["sha256"]
                or sha(f/"previous.json")!=rec["previous"] or sha(f/"problem.json")!=j["identity"]
                or info!=read(root/"retry/jobs"/k/"previous.json")
                or bool(frames[k]["sha256"])!=(advice is not None)):
            raise ValueError("different coached parent")


def install(a):
    """Use R18 control plumbing. Intervene only at proposal and prewire boundaries."""
    if "capacity2" in a.slots:
        validate(a.root,base.inputs(a.root),a.digest)
    base.FIRST["capacity2"]="fit"
    deterministic,decide=run18.deterministic,run18.decide
    pilot=base.pilot
    experiment,reserve=pilot.experiment,pilot.reserve

    def revisions(root,k,j,args,slot):
        if slot!="capacity2":
            return deterministic(root,k,j,args,slot)
        if base.posed(root/slot,k,j) is None:
            dest=root/"runs"/k/(slot+".skip")
            if not (a.resume and dest.exists()):
                save(dest,dict(status="missing drawing",board=j["board"],seed=j["seed"]))
            return
        return base.trial(root,k,j,slot,args)

    def plan(opts,s,spec,runner):
        if opts.slot=="capacity2":
            return base.decide(opts,s,spec,runner)
        return decide(opts,s,spec,runner)

    def run(opts):
        if opts.slot=="capacity2":
            opts.arm="raw"
            # A matching pose can reuse the literal or R20 trial, never a prewired one.
        if opts.slot=="capacity":
            opts.reserve=opts.out/"selected-paths.json"
            opts.optional_reserve=True
            opts.share_route=[]
        else:
            opts.share_route=[p for p in opts.share_route if p.name!="capacity"]
        return experiment(opts)

    def lanes(runner,placed,request,variant,checks,controls):
        selected=read(runner.out/"decision.json")
        save(request,dict(trial_paths=selected.get("trial_paths",[])))
        runner.wheel=a.current
        try:
            return reserve(runner,placed,request,variant,checks,controls)
        finally:
            runner.wheel=a.base

    run18.deterministic=revisions
    run18.decide=plan
    pilot.experiment=run
    pilot.reserve=lanes
