# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline reference accounting. Include preparatory runs to capture fresh costs."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import json
import math
import re
import statistics
import gates12 as g
from gates12 import l


def stats(record):
    def distribution(key):
        a=[r[key] for r in record if r.get(key) is not None]
        if not a:
            return None
        return dict(n=len(a),total=math.fsum(a),median=statistics.median(a),maximum=max(a))
    return dict(events=len(record),wall_s=distribution("wall"),cpu_s=distribution("cpu"),
                max_worker_KiB=max((r["peak"] for r in record if r.get("peak") is not None), default=None),
                max_child_KiB=max((r["child"] for r in record if r.get("child") is not None), default=None))


def collect(roots, heat=None):
    events=[]; runs={}; seen={}; unique=set(); boards=set()
    def emit(root, stage, kind, key, wall=None, cpu=None, peak=None, child=None):
        if kind=="measured":
            unique.add((stage,key))
        events.append(dict(run=root.name,stage=stage,kind=kind,identity=key,
                           wall=wall,cpu=cpu,peak=peak,child=child))

    def once(root,stage,path,key):
        source=l.sha(path)
        if (stage,source) in seen:
            emit(root,stage,"same receipt",key)
            return
        d=g.readpacket(path)
        seen[stage,source]=key
        emit(root,stage,"measured",key,d.get("elapsed_s",d.get("seconds")),
             d.get("cpu_s"),d.get("peak_kib"))

    for root in roots:
        assert root.name not in runs and re.fullmatch(r"[A-Za-z0-9_.-]+",root.name)
        manifest=l.read(root/"manifest.json")
        labels=manifest["rows"]
        jobs={r["job"] for r in labels}
        boards.update(jobs)
        begin=len(events)
        history=defaultdict(list)
        for p in sorted((root/"history").glob("*/*.json")):
            q=l.read(p)
            assert q["manifest"]==manifest["manifest_sha256"]
            history[q["stage"]].append(dict(seconds=q["elapsed_s"],workers=q["workers"]))
        for k in ("native","dc"):
            dest=root/(k+"-timing.json")
            if not dest.exists():
                continue
            t=l.read(dest)
            assert t["manifest_sha256"]==manifest["manifest_sha256"]
            for job,q in t["phases"][k].items():
                assert job in jobs and q["job"]==job
                emit(root,k,q["stages"].get(k,"unspecified"),job,q["seconds"],q["cpu_s"],
                     q["worker_peak_KiB"],q["child_peak_KiB"])
        for dest in sorted(root.glob("fieldjobs-*.json")):
            t=g.readpacket(dest)
            assert t["code"]["manifest"]==l.sha(root/"manifest.json")
            for label,q in t["jobs"].items():
                assert label.split("-")[0] in jobs
                emit(root,"field",q["status"],label,q.get("seconds"),q.get("cpu_s"),q.get("peak_kib"))
        for p in sorted(root.glob("*/submitted_dc.json")):
            assert p.parent.name in jobs
            once(root,"human_dc",p,p.parent.name)
        for p in sorted((root/"support").glob("*.json")):
            once(root,"topology",p,p.stem)
        if (root/"changed.json").exists():
            changed=g.readpacket(root/"changed.json")
            assert changed["manifest"]==l.sha(root/"manifest.json")
            for j,pair in enumerate(changed["records"]):
                for end in ("before_raw","after_raw"):
                    for k,q in enumerate(pair.get(end,[])):
                        if "wall_s" in q:
                            emit(root,"changed_columns","measured",f"{root.name}-{j}-{end}-{k}",
                                 q["wall_s"],q["cpu_s"],q["peak_KiB"])
        if heat:
            for p in sorted((heat/root.name).glob("*/probe-*.json")):
                assert p.parent.name in jobs
                once(root,"area_thermal",p,p.parent.name+"-"+p.stem.removeprefix("probe-"))
        runs[root.name]=dict(manifest=manifest["manifest_sha256"],labels=len(labels),
            jobs=len(jobs),aliases=len(labels)-len(jobs),history=dict(history),
            selected=sum(r["chosen"] for r in labels),totals=stats(events[begin:]))
    grouped=defaultdict(lambda:defaultdict(list))
    for q in events:
        grouped[q["stage"]][q["kind"]].append(q)
    summary={stage:{kind:stats(items) for kind,items in groups.items()} for stage,groups in grouped.items()}
    fresh=[r for r in events if r["kind"]=="measured"]
    return dict(schema="independent-reference-resources/12",runs=runs,unique_bound_jobs=len(boards),
                totals=stats(events),measured=stats(fresh),unique_measured_passes=len(unique),
                by_stage=summary,events=events,
                interpretation=["These are independent verification costs. Count model and authoring costs separately.",
                    "Times sum recorded job durations. Wall-seconds are additive work, not elapsed campaign time.",
                    "Successful stage elapsed times appear in run history. Parallel runs can overlap.",
                    "KiB peaks are per process high-water marks. No aggregate or instantaneous memory claim.",
                    "Fresh measurements include actual repeated work. Verified reuse, cache checks and withheld jobs are separate.",
                    "Missing CPU or RSS samples have no inferred value. Excludes orchestration and unlogged interrupted tasks."])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("roots",type=Path,nargs="+")
    parser.add_argument("--heat",type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    result=collect(args.roots,args.heat)
    g.save(args.out,result)
    print(json.dumps(result["totals"],sort_keys=True))
