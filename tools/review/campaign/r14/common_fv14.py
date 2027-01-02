# SPDX-License-Identifier: GPL-3.0-or-later
"""Four-terminal independent cut-face FV audit. Does not touch the official grade."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter

from common_return14 import pins, read, stimulus, row

PITCH = (.1625,.125)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def measure(study, index):
    import gates12 as g
    import inputs10
    import dc10
    import fv8
    plan = g.pin(study.parent/"plan")
    source, rec = g.frozen(study,study/"audit.json")[index]
    r = read(study/"judgments.json")["records"][index]
    if (not r["strict"] or rec["job"]!=r["job"] or rec["arm"]!=r["arm"]
            or rec["lock"]["files"][".kicad_pcb"]!=r["file_sha"]):
        raise ValueError("different or unqualified record")
    _, (_,board,fills) = g.entry(study,plan,source,rec)
    cfg = inputs10.inputs(source["data"],board)
    signal = cfg["loops"]["transient"]
    net, *ends = pins(signal)
    result = dc10.dc_study(board,fills,stimulus(signal),pitches=PITCH)
    samples = []
    issues = []
    for key in ("rails","overlay_rails"):
        if net not in result.get(key,{}):
            continue
        if "error" in result[key][net]:
            issues.append(result[key][net]["error"])
        for v in result[key][net]["samples"]:
            if "error" in v:
                issues.append(v["error"])
                continue
            transfer = v["sense"]["pickup"]
            samples.append(row(dict(pitch_mm=v["pitch_mm"], phase=list(v["phase"]),
                    contact=v["contact"], overlay=key=="overlay_rails"),
                    transfer["V"], transfer["reverse_V"],
                    kcl=max(v["kcl_relative"],transfer["reverse_kcl"]),
                    energy=max(v["energy_relative"],transfer["reverse_energy"])))
    item = dict(board=rec["board"], file=r["file_sha"], job=r["job"],
                measured_seconds=result["seconds"], net=net, terminals=ends, samples=samples,
                complete=result["complete"], grid=result["pitches_mm"], issues=sorted(set(issues)),
                versions=[sha(Path(m.__file__)) for m in (dc10, fv8, inputs10)])
    if result["complete"]:
        check_samples(item)
    return item


def check_samples(item):
    mm=item["grid"]
    d=item["samples"]
    if len(set(mm))!=2 or len(mm)!=2 or any(not math.isfinite(p) or p<=0 for p in mm):
        raise ValueError("not a grid pair")
    tags={s["contact"] for s in d}
    phases={tuple(s["phase"]) for s in d}
    variants={s["overlay"] for s in d}
    if (tags not in ({"land"},{"land","wall"}) or len(phases)!=2 or False not in variants):
        raise ValueError("missing models")
    from itertools import product
    nominal=set(product(tags,phases,mm,variants))
    used={(s["contact"],tuple(s["phase"]),s["pitch_mm"],s["overlay"]) for s in d}
    if len(d)!=len(nominal) or nominal!=used:
        raise ValueError("unmatched or repeated grid")
    for s in d:
        for key in ("forward_uohm","reverse_uohm","kcl","energy","residual_uohm"):
            if not math.isfinite(s[key]):
                raise ArithmeticError("non-finite sample")


def one(study, index, destination):
    resource.setrlimit(resource.RLIMIT_AS,(1200*1024**2,)*2)
    try:
        out = measure(study,index)
    except MemoryError:
        out = dict(complete=False, hold="memory")
    out["peak_KiB"] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    with destination.open("x") as f:
        json.dump(out,f,allow_nan=False,sort_keys=True)


def binding(study, record, version):
    return dict(board=record["board"],file=record["file_sha"],job=record["job"],case=record["case"],
                program=version,plan=sha(study.parent/"plan/fieldplan.json"))


def run(grade, out, limit):
    out.mkdir(exist_ok=True)
    version = [sha(Path(__file__)),sha(Path(__file__).with_name("common_return14.py"))]
    counts=Counter()
    todo=[]
    done=set()
    for prefix in ("both-", "edit-"):
        for fn in sorted(grade.glob(prefix+"*/judgments.json")):
            d=read(fn)
            manifest=read(fn.parent/"manifest.json")["rows"]
            for index,(rec,r) in enumerate(zip(manifest,d["records"],strict=True)):
                if (rec["job"]!=r["job"] or rec["arm"]!=r["arm"]
                        or rec["seed"]!=r["seed"] or rec["board"]!=r["board"]):
                    raise ValueError("mismatched order")
                if not r.get("strict"):
                    counts["not strict"]+=1
                    continue
                identity=(r["case"],r["file_sha"])
                if identity in done:
                    counts["alias"]+=1
                    continue
                done.add(identity)
                todo.append((fn.parent,index,r))
    print("unique",len(todo),flush=True)
    for study,index,r in todo:
        key=binding(study,r,version)
        lab=r["file_sha"]
        path=out/(lab+".json")
        if path.exists():
            old=read(path)
            # One drawing can occur in several sealed cohorts.
            if any(v!=old["key"].get(k) for k,v in key.items() if k!="job"):
                raise ValueError("stale drawing or stimulus")
            if old["result"]["complete"]:
                check_samples(old["result"])
            counts["cached"]+=1
            continue
        if limit and counts["ran"]>=limit:
            break
        print(study.name,r["arm"],r["seed"],lab[:10],end=" ",flush=True)
        tmp=out/(lab+".reading")
        log=out/(lab+".log")
        if tmp.exists():
            raise ValueError("unfinished record")
        start=perf_counter()
        with log.open("a") as f:
            child=subprocess.run([sys.executable,__file__,study,tmp,"--index",str(index)],stdout=f,stderr=f)
        elapsed=perf_counter()-start
        if child.returncode:
            print("failed",child.returncode,flush=True)
            counts["failure"]+=1
            continue
        value=read(tmp)
        if value["complete"]:
            if value["file"]!=lab or value["board"]!=r["board"]:
                raise ValueError("unbound port result")
            check_samples(value)
        counts["ran"]+=1
        counts["complete" if value["complete"] else "held"]+=1
        with path.open("x") as f:
            json.dump(dict(key=key,result=value,seconds=elapsed),f,allow_nan=False,sort_keys=True)
        print("ok" if value["complete"] else "hold",round(elapsed,2),value["peak_KiB"],flush=True)
    print(dict(counts),flush=True)
    if counts["failure"]:
        raise ValueError("inspect failed jobs")


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--index",type=int)
    p.add_argument("--limit",type=int)
    a=p.parse_args()
    if a.index is not None:
        one(a.grade,a.index,a.output)
    else:
        run(a.grade,a.output,a.limit)
