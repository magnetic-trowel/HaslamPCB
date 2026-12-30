# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare deployed two-pitch measurements with the independent examiner.

The published application receives the original physical inputs only.
No grade is used in proposing or nominating a layout.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from itertools import combinations
from math import fsum, isfinite, sqrt
from pathlib import Path
from statistics import median
import json
import os
import subprocess
from time import perf_counter

from outcomes12 import coherent, in_scope, read


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def save(p,x):
    with p.open("x",encoding="utf-8") as stream:
        json.dump(x,stream,sort_keys=True,allow_nan=False)


def inputs(fixture):
    checks=read(fixture/"checks.json")
    roles=read(fixture/"roles.json")
    for k,s in (("compact_nets","compact"),("preserve_nets","preserve_nets")):
        if k in checks and checks[k]!=roles[s]:
            raise ValueError("unexpected role conflict")
        checks[k]=roles[s]
    if (fixture/"thermal.json").is_file():
        checks["heat"]=read(fixture/"thermal.json")
    if (fixture/"switching.json").is_file():
        raise ValueError("score only the preregistered steady and step cases")
    return read(fixture/"loads.json"),checks


def bounds(seq):
    if not all(isfinite(x) for x in seq):
        raise ValueError("invalid measurement")
    return dict(low=min(seq),high=max(seq),fine=seq[1])


def envelope(records,field,factor):
    """All resolutions and signed analytic bounds must support a direction."""
    estimates=[]
    limits=[]
    for entry in records:
        v=entry.get(field)
        if type(v) not in (float,int):
            return None,"unsupported"
        edge=entry.get("kernel_intervals",{}).get(field,[v,v])
        if len(edge)!=2 or not edge[0]<=v<=edge[1] or not all(map(isfinite,edge)):
            raise ValueError("invalid kernel interval")
        limits.extend(edge)
        estimates.append(v)
    if min(limits)<0<max(limits):
        return None,"sign unresolved"
    vals=[abs(v)*factor for v in limits]
    return dict(low=min(vals),high=max(vals),fine=abs(estimates[1])*factor),None


def summarize(report):
    rows=report["results"]
    levels=[list(rows.values()),[v.get("refinement",{}) for v in rows.values()]]
    axes,held={},{}
    def resolved(name,pair):
        if any(not item or item.get("error") for item in pair):
            held[name]="missing measurement"
            return False
        if (pair[1].get("same_mesh") or pair[1].get("same_node_counts")
                or pair[1].get("denser") is False):
            held[name]="repeated discretization or node count"
            return False
        if pair[1].get("unrefined_legs"):
            held[name]="some paths lack a distinct refined current solve"
            return False
        return True
    if rows and all([resolved("rail/"+n,[r,r.get("refinement",{})]) for n,r in rows.items()]):
        loss=[fsum(v["loss_W"] for v in items) for items in levels]
        axes["dc_W"]=bounds(loss)
        axes["max_drop_V"]=bounds([max(v["drop_V"] for v in items) for items in levels])
        if min(loss)>0:
            axes["concentration_A_mm2"]=bounds([
                sqrt(fsum(r["concentration_W_A2_mm4"] for r in items)/w)
                for items,w in zip(levels,loss)])
    specs={
        "heat":[("thermal_rise_K","peak_rise_K",1)],
        "sense":[("sense_V","sense_V",1)],
        "loops":[("loop_H","drive_copper_nH",1.e-9),("loop_area_mm2","drive_area_mm2",1),("copper_mutual_H","copper_partial_nH",1.e-9),
                  ("shared_ohm","shared_ohm",1)],
    }
    for group,mapping in specs.items():
        for key,row in report.get("checks",{}).get(group,{}).items():
            probe=[row,row.get("refinement",{})]
            if not resolved(group+"/"+key,probe):
                continue
            if any(q.get("unverified_links") for q in probe):
                held[group+"/"+key]="closure"
                continue
            for target,field,factor in mapping:
                name=target if group=="heat" else target+"/"+key
                if target=="copper_mutual_H" and any(q.get("closure_sensitive") for q in probe):
                    held[name]="closure"
                    continue
                value,error=envelope(probe,field,factor)
                if value and target=="loop_H" and "drive_copper_limit_nH" in probe[1]:
                    value["fine"]=probe[1]["drive_copper_limit_nH"]*factor
                if error:
                    held[name]=error
                else:
                    axes[name]=value
    return dict(values=axes,held=held)


def pitch_value(value):
    if value=="auto":
        return value
    pitch=float(value)
    if not isfinite(pitch) or pitch<=0:
        raise ValueError("pitch must be finite and positive")
    return pitch


def identity(spec):
    return sha256(json.dumps(spec,sort_keys=True,allow_nan=False).encode("utf-8")).hexdigest()


def measure(exe,out,record,fixture,path,pitch):
    if path.suffix!=".kicad_pcb" or sha(path)!=record["file_sha"]:
        raise ValueError("changed candidate")
    project={}
    base=fixture/"reference.kicad_pcb"
    for suffix in (".kicad_pro",".kicad_dru"):
        x,y=path.with_suffix(suffix),base.with_suffix(suffix)
        if x.exists()!=y.exists() or x.exists() and sha(x)!=sha(y):
            raise ValueError("project rules differ")
        if x.exists():
            project[suffix]=sha(x)
    loads,checks=inputs(fixture)
    spec=dict(version=sha(Path(__file__)),file=sha(path),project=project,pitch=pitch,loads=loads,
              checks=checks,entry=sha(exe),wheel=sha(next(exe.resolve().parents[2].glob("*.whl"))))
    dest=out/identity(spec)
    if (dest/"fast.json").exists():
        r=read(dest/"fast.json")
        if read(dest/"locked.json")!={"measurement":sha(dest/"fast.json")} or read(dest/"spec.json")!=spec or r["spec"]!=sha(dest/"spec.json") or r["hash"]!=sha(dest/"output.json"):
            raise ValueError("changed light screen")
        return r
    dest.mkdir()
    save(dest/"spec.json",spec)
    save(dest/"loads.json",loads)
    save(dest/"checks.json",checks)
    cmd=["/usr/bin/time","-f","%M %U %S","-o",dest/"rss",exe,path,"--checks",dest/"checks.json",
         "--loads",dest/"loads.json","--pitch",str(pitch),"--refine"]
    t=perf_counter()
    env=dict(os.environ)
    env.pop("PYTHONPATH",None)
    with (dest/"output.json").open("xb") as data,(dest/"log").open("xb") as log:
        rc=subprocess.run(cmd,env=env,stdout=data,stderr=log,stdin=subprocess.DEVNULL).returncode
    elapsed=perf_counter()-t
    timed=(dest/"rss").read_text().splitlines()[-1].split()
    meta=dict(spec=sha(dest/"spec.json"),hash=sha(dest/"output.json"),seconds=elapsed,returncode=rc,
              peak_kib=int(timed[0]),cpu_s=fsum(map(float,timed[1:])),values={},held={})
    if rc in (0,1):
        try:
            r=read(dest/"output.json")
        except (json.JSONDecodeError,UnicodeError):
            r={}
            meta["invalid_output"]=True
        if not isinstance(r,dict) or r.get("board_sha256")!=record["file_sha"] or r.get("schema")!="haslam.review.dc/1":
            meta["refused"]=True
        else:
            meta["pitch_plan"]=r.get("pitch_plan")
            c=r["connectivity"]
            if c["split_nets"] or c["possible_shorts"] or c["refill_required"]:
                meta["objection"]=True
            else:
                meta.update(summarize(r))
    save(dest/"fast.json",meta)
    save(dest/"locked.json",{"measurement":sha(dest/"fast.json")})
    return meta


def statistics(items):
    return dict(n=len(items),median=median(items),max=max(items)) if items else dict(n=0)


def report(grades,measurements,scope):
    errors=defaultdict(list)
    bias=defaultdict(list)
    relative=defaultdict(list)
    overlaps=Counter()
    decisions=defaultdict(Counter)
    games=defaultdict(dict)
    unique=set()
    for r in grades:
        j=r["job"]
        if j not in measurements or not in_scope(r,scope) or r["arm"]=="human":
            continue
        fast=measurements[j]["values"]
        gold=r["fv"] if scope=="FV" else r["measurements"][scope]["axes"]
        games[r["board"],r["seed"]][r["artifact_sha"]]=fast,gold
        if j in unique:
            continue
        unique.add(j)
        for field,x in fast.items():
            for label,ref in gold.get(field,{}).items():
                name=field.split("/",1)[0]+"/"+label
                delta=x["fine"]-ref["median"]
                bias[name].append(delta)
                errors[name].append(abs(delta))
                if ref["median"]!=0:
                    relative[name].append(abs(delta/ref["median"]))
                overlaps[name]+=x["high"]>=ref["low"] and ref["high"]>=x["low"]
    for group in games.values():
        for (a,x),(b,y) in combinations(group.values(),2):
            for field in x.keys() & y.keys():
                count=decisions[field.split("/",1)[0]]
                ref=coherent(x[field],y[field])
                if ref not in ("lower","higher"):
                    count["referee_unresolved"]+=1
                elif field not in a or field not in b:
                    count["unsupported"]+=1
                else:
                    sign=coherent({"review":a[field]},{"review":b[field]})
                    count["agreed" if sign==ref else "reversed" if sign in ("lower","higher")
                          else "screen_unresolved"]+=1
    return dict(complete_comparators=len(unique),distinct_per_pair_directions=decisions,
        errors={k:dict(absolute=statistics(v),bias_median=median(bias[k]),
                       relative_nonzero=statistics(relative[k]),overlap=overlaps[k]) for k,v in errors.items()})


def main(a):
    ref=read(a.judgments)
    files={}
    for p in a.manifests:
        for row in read(p):
            path=Path(row["file"])
            tag=sha(path)
            if row["pcb_sha256"]!=tag:
                raise ValueError("candidate digest differs from manifest")
            key=(row["board"],tag)
            f=Path(row["data"])
            if key in files and f!=files[key][0]:
                raise ValueError("incompatible fixture")
            files[key]=(f,path)
    eligible={r["job"]:r for r in ref["records"] if r["strict"] and r["arm"]!="human"}
    a.out.mkdir(exist_ok=True,parents=True)
    for r in eligible.values():
        if (r["board"],r["file_sha"]) not in files:
            raise ValueError("missing eligible file")
    def screen(r):
        return r["job"],measure(a.exe,a.out,r,*files[r["board"],r["file_sha"]],a.pitch)
    start=perf_counter()
    group={}
    for r in eligible.values():
        group[(r["board"],r["file_sha"])]=r
    with ThreadPoolExecutor(a.workers) as pool:
        seen=dict(pool.map(screen,group.values()))
    measured={key:seen[group[r["board"],r["file_sha"]]["job"]] for key,r in eligible.items()}
    res={k:report(ref["records"],measured,k) for k in ("nominal","nominated","all","FV")}
    times=[m["seconds"] for m in measured.values()]
    save(a.out/"calibration.json",dict(results=res,binding=sha(a.judgments),
        pitch=a.pitch,charged_seconds=statistics(times),sum_worker_s=fsum(times),elapsed_s=perf_counter()-start,
        peak_kib=max((v["peak_kib"] for v in measured.values()),default=None),
        status=Counter(v["returncode"] for v in measured.values()),
        refused=sum(v.get("refused",False) for v in measured.values()),
        rejected=sum(v.get("objection",False) for v in measured.values()),
        no_axes=sum(not v["values"] for v in measured.values()),
        withheld=Counter(reason for v in measured.values() for reason in v.get("held",{}).values()),
        scope="Distinct independent jobs. Electronically identical artifacts count once per start for directions. "
              "Screen and examiner require distinct supports. No inference of observed EMI."))
    print(len(measured),"matched saved jobs")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("judgments",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("exe",type=Path)
    p.add_argument("manifests",nargs="+",type=Path)
    p.add_argument("--pitch",type=pitch_value,default=.5)
    p.add_argument("--workers",type=int,default=2)
    main(p.parse_args())
