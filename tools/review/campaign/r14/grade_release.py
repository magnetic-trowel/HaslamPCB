# SPDX-License-Identifier: GPL-3.0-or-later
"""Validate and inventory sealed independent receipts without revealing source paths."""
from argparse import ArgumentParser
import csv
import math
from pathlib import Path
import re
import gates12 as gate
import lock10 as lock
from grade_plan_check import FILE_SHA, PLAN_SHA, check


def expected(work):
    lead=work.parent/"lead"
    host=work.parent/"runner/host"
    boards={h["board"] for h in lock.read(work/"plan/humans.json")}
    for b in sorted(boards):
        for phase in ("first","second","both"):
            yield phase+"-"+b,"primary-"+phase,b
    for c in lock.read(lead/"controls.json"):
        path=lead/"queued"/(c["study"]+".json")
        # Unchanged or abstaining slots stay in the separate control ledger.
        if path.is_file() and lock.read(path):
            yield "edit-"+c["study"],"shared",c["board"]
    for kind in ("ablation","feedback","host","pour"):
        src=lead if kind in ("ablation","feedback") else host
        with (src/(kind+"-cost.csv")).open() as stream:
            offered={r["board"] for r in csv.DictReader(stream) if r["sha256"]}
        if not offered<=boards:
            raise ValueError("unknown circuit")
        for b in sorted(offered):
            yield "independent-"+("" if kind=="ablation" else kind+"-")+b,kind,b


def receipt(work,name,role,b,public):
    if not re.fullmatch("[a-z0-9-]+",name):
        raise ValueError("unexpected label")
    p=work/name
    manifest=lock.read(p/"manifest.json")
    audit=lock.read(p/"audit.json")
    score=gate.readpacket(p/"judgments.json")
    heat=gate.readpacket(p/"balance-split.json")
    support=gate.readpacket(p/"support"/(b+".json"))
    binding=lock.read(p/"binding.json")
    if (binding["fieldplan_sha256"]!=FILE_SHA or score["fieldplan"]!=PLAN_SHA
            or support["fieldplan"]!=PLAN_SHA or support["board"]!=b
            or not (manifest["manifest_sha256"]==score["manifest"]==heat["primary"]
                    ==binding["manifest_sha256"]==lock.seal(audit)["manifest_sha256"])):
        raise ValueError("cohort binding mismatch in "+name)
    if (len(score["records"])!=len(heat["records"]) or len(audit)!=len(score["records"])
            or any(r["board"]!=b for r in score["records"])):
        raise ValueError("mismatched evidence count")
    acc=support.get("acceleration")
    extra={}
    if acc:
        proof=gate.readpacket(p/"acceleration.json")
        if (role.startswith("primary") or acc["primary"] or proof["independent_grade"]
                or acc["receipt"]!=lock.sha(p/"acceleration.json")
                or proof["selector"]!=support["program"]
                or proof["wrapper"]!=acc["replay"]
                or proof["decision_sha256"]!=lock.digest(proof["decisions"])
                or any(support[k]!=v for k,v in proof["decisions"].items())
                or any(proof[k]!=acc[k] for k in ("mesh_calls","replays"))):
            raise ValueError("unbound replay diagnostics")
        extra=dict(replay_receipt_sha256=acc["receipt"],fresh_mesh_calls=acc["mesh_calls"],
                   replayed_mesh_calls=acc["replays"])
    r=score["records"]
    strict=[v for v in r if v["strict"]]
    paired=[v for v in strict if v["measurements"].get("paired",{}).get("complete")]
    stages={}
    for stage in ("native","fv","support","field","report","gallery"):
        packet=lock.read(p/"history"/stage/"0000.json")
        value=packet["elapsed_s"]
        if (packet["manifest"]!=score["manifest"] or packet["stage"]!=stage
                or not math.isfinite(value) or value<0):
            raise ValueError("inconsistent stage timing")
        stages[stage+"_elapsed_s"]=value
    stages["supplemental_selector_s"]=proof["total_s"] if acc else 0.
    reasons={}
    for label,key in (("thermal","thermal"),("two valid field supports","grid_pair"),
                      ("FV support","fv"),("dc_W","dc")):
        reasons["missing_"+key+"_strict_artifacts"]=len({
            v["artifact_sha"] for v in strict
            if label in v["measurements"].get("paired",{}).get("missing",[])})
    reasons["missing_any_strict_artifacts"]=len({
        v["artifact_sha"] for v in strict
        if not v["measurements"].get("paired",{}).get("complete")})
    with (p/"heat.csv").open() as f:
        reasons["secondary_heat_eligible_artifacts"]=len({
            v["artifact"] for v in csv.DictReader(f) if v["eligible"]=="True" and v["median"]})
    if public:
        pub=public/name
        for f in ("intervals.csv","heat.csv","gallery/index.html"):
            if lock.sha(p/f)!=lock.sha(pub/f):
                raise ValueError("inconsistent export "+name)
    return dict(study=name,role=role,board=b,labels_with_controls=len(r),
                distinct_artifacts=len({v["artifact_sha"] for v in r}),
                strict_artifacts=len({v["artifact_sha"] for v in strict}),
                strict_paired_complete_artifacts=len({v["artifact_sha"] for v in paired}),
                fieldplan_file_sha256=FILE_SHA,fieldplan_header_sha256=PLAN_SHA,
                assessor_sha256=score["file"],manifest=score["manifest"],
                support_sha256=lock.sha(p/"support"/(b+".json")),
                judgments_sha256=lock.sha(p/"judgments.json"),
                balance_sha256=lock.sha(p/"balance-split.json"),
                heat_sha256=lock.sha(p/"heat.csv"),intervals_sha256=lock.sha(p/"intervals.csv"),
                generated_sha256=lock.sha(p/"generated.csv"),
                gallery_index_sha256=lock.sha(p/"gallery/index.html"),
                selector_mode="audited-replay" if acc else "original",
                **stages,**reasons,
                **dict(dict(replay_receipt_sha256="",fresh_mesh_calls="",replayed_mesh_calls=""),**extra))


def export(work,path,public=None,partial=False):
    keys=list(expected(work))
    planned={k[0] for k in keys}
    if len(keys)!=len(planned):
        raise ValueError("repeated study name")
    complete={p.parent.name for p in work.glob("*/generated.csv")}
    if not complete<=planned or (not partial and complete!=planned):
        raise ValueError("unexpected cohort set "+str(complete^planned))
    if not partial:
        print(check(work))
    rows=[receipt(work,*key,public) for key in keys if key[0] in complete]
    if len({r["assessor_sha256"] for r in rows})!=1:
        raise ValueError("changed assessor")
    temp=path.with_suffix(".new")
    with temp.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    temp.replace(path)
    print(len(rows),"of",len(planned),"cohorts",lock.sha(path))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("path",type=Path)
    p.add_argument("--public",type=Path)
    p.add_argument("--partial",action="store_true")
    export(**vars(p.parse_args()))
