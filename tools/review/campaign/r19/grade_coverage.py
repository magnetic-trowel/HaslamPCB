# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only checks on registered probes. Separate worker timings and reused payoffs."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path

from grade_copper import BOARDS, HEADER, PLAN, g, lock
from grade_join import receipts


def field_log(root,materialized):
    paths=list(root.glob("fieldjobs-*.json"))
    if len(paths)==1:
        log=g.readpacket(paths[0])
        if (log["code"]["manifest"]!=lock.sha(root/"manifest.json") or log["code"]["plan"]!=PLAN
                or log["code"]["audit"]!=lock.sha(root/"audit.json")):
            raise ValueError("changed field program")
    elif materialized and not paths:
        # The original dispatcher returns before writing a log on 100% cache hits.
        # Validate all expected job / pitch / window bindings. Never infer fresh time.
        import dispatch12
        done,todo=dispatch12.tasks(root,root.parent/"plan",())
        if todo:
            raise ValueError("incomplete field cache")
        if not done:
            # No PCB in this cohort passed a requested topology, so the
            # dispatcher also returns without a timer. Verify both the empty
            # measurement set and a completed, manifest-bound field stage.
            stage=lock.read(root/"history/field/0000.json")
            verdict=g.readpacket(root/"judgments.json")
            if (stage["stage"]!="field" or stage["manifest"]!=verdict["manifest"]
                    or any(r["fields"] for r in verdict["records"])
                    or any(root.glob("*/probe-*.json"))):
                raise ValueError("inconsistent empty field set")
        log={"jobs":done}
    else:
        raise ValueError("field timing receipt missing or ambiguous")
    extra={}
    if materialized:
        warm=root/"warm-exclusive.json"
        extra=dict(warm_sha256=None,warm_wall_s=0.,warm_probes=0)
        if warm.exists():
            w=g.readpacket(warm)
            import dispatch12 as d
            expected=dict(dispatch=d.__file__,probe=d.p.__file__,gates=g.__file__,
                          warm=materialized,
                          plan=root.parent/"plan/fieldplan.json",manifest=root/"manifest.json",
                          audit=root/"audit.json")
            if any(w["code"][k]!=lock.sha(v) for k,v in expected.items()):
                raise ValueError("changed warm binding")
            for k,v in w["jobs"].items():
                if v["status"]!="measured" or log["jobs"][k]["status"]!="cached":
                    raise ValueError("inconsistent precomputation")
                log["jobs"][k]=v
            extra.update(warm_sha256=lock.sha(warm),warm_wall_s=w["elapsed_s"],warm_probes=len(w["jobs"]))
    return log,lock.sha(paths[0]) if paths else None,extra


def summary(root, out,materialized=False):
    baselines=root.name=="human"
    boards=BOARDS if baselines else (root.name.split("-")[-1],)
    rows=[r for board in boards for r in receipts(root,board).values()]
    for key in ("intervals.csv","heat.csv","gallery/index.html"):
        if not baselines and lock.sha(root/key)!=lock.sha(out/root.name/key):
            raise ValueError("inconsistent export")
    score=g.readpacket(root/"judgments.json")
    timing=lock.read(root/"dc-timing.json")
    if score["manifest"]!=timing["manifest_sha256"]:
        raise ValueError("unbound FV timing")
    log,log_sha,extra=field_log(root,materialized)
    index={r["job"]:r for r in rows}
    active=[r for r in rows if (r["arm"]=="human" if baselines else r["strict"] and r["arm"]!="human")]
    unique={r["artifact_sha"] for r in active}
    measured=[]
    statuses=Counter()
    kcl=[]
    energy=[]
    for k,v in log["jobs"].items():
        job,spacing=k.split("-",1)
        row=index[job]
        statuses[v["status"]]+=1
        if v["status"] not in ("measured","verified replay") and not (materialized and v["status"]=="cached"):
            continue
        packet=g.readpacket(root/job/("probe-"+spacing+".json"))
        bind=packet["binding"]
        if (bind["job"],bind["board"],bind["fieldplan"],packet["pitch_mm"])!=(
                job,row["board"],HEADER,float(spacing)):
            raise ValueError("unbound probe")
        field=row["fields"].get(spacing,{})
        if "mesh" in field:
            if packet["mesh_sha256"]!=field["mesh"]:
                raise ValueError("changed field mesh")
            if field["kcl"] is not None:
                kcl.append(abs(field["kcl"]))
            if field["energy"] is not None:
                energy.append(abs(field["energy"]))
        if v["status"]=="measured":
            measured.append(v)
    dct=timing["phases"]["dc"]
    if set(dct)-index.keys():
        raise ValueError("unregistered FV job")
    with (root/"heat.csv").open() as stream:
        solved={r["artifact"] for r in csv.DictReader(stream) if r["median"]}
    complete={r["artifact_sha"] for r in active if r["measurements"].get("paired",{}).get("complete")}
    stages={}
    for phase in ("native","fv","support","field","report","gallery"):
        receipt=lock.read(root/"history"/phase/"0000.json")
        if receipt["manifest"]!=score["manifest"] or receipt["stage"]!=phase:
            raise ValueError("wrong stage receipt")
        stages[phase+"_stage_s"]=receipt["elapsed_s"]
    return dict(study=root.name,records=len(active),unique_artifacts=len(unique),
                unique_complete=len(complete),unique_with_area_heat=len(unique&solved),
                fv_complete_records=sum(r["fv_complete"] for r in active),
                **stages,fv_jobs=len(dct),
                fv_reused_or_cached=sum(r["stages"].get("dc") in ("reused","cached") for r in dct.values()),
                field_measured=len(measured),
                field_replayed=statuses["verified replay"],
                field_other=sum(statuses.values())-len(measured)-statuses["verified replay"],
                measured_field_cpu_s=sum(r["cpu_s"] for r in measured),
                max_measured_field_worker_KiB=max((r["peak_kib"] for r in measured),default=None),
                reported_kcl_count=len(kcl),max_abs_kcl=max(kcl,default=None),
                max_abs_energy_residual=max(energy,default=None),field_log_sha256=log_sha,**extra,
                fieldplan=HEADER,manifest=score["manifest"],judgments=lock.sha(root/"judgments.json"))


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("work",type=Path)
    parser.add_argument("exports",type=Path)
    parser.add_argument("csv",type=Path)
    parser.add_argument("--materialized",type=Path,metavar="WARM_SCRIPT")
    args=parser.parse_args()
    targets=[args.work/"human",*(p.parent for p in sorted(args.work.glob("*/exported")))]
    summaries=[summary(s,args.exports,args.materialized) for s in targets]
    with args.csv.open("w",newline="") as stream:
        writer=csv.DictWriter(stream,fieldnames=list(summaries[0]))
        writer.writeheader()
        writer.writerows(summaries)
    print(len(summaries),lock.sha(args.csv))
