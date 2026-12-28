# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched ordinary placement crossover, separate from both primary comparisons.

    python placement8_crossover.py stage REVISED MATCHED
    cd MATCHED
    python placement8_crossover.py route --router-path ROUTER
    python placement8.py dc --new-only --follow --verify-path BACKEND
    python placement8_crossover.py humans REFERENCE
    python placement8.py full --verify-path BACKEND
    PYTHONPATH=BACKEND python placement8.py report --output ../analysis/matched
    python placement8_crossover.py compare REVISED --reports ../analysis

After staging, the route and DC lines can run concurrently. Sync the identical
human references only after their full checks have finished. No routed file or
outcome from the primary methods enters this run. Keep the same user decisions,
router, two rounds, 95 s nominal allowance, original planning times and checker.
"""
from __future__ import annotations

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import shutil
from statistics import median
from time import perf_counter

import placement8 as replay
from placement8_contention import pressure
from placement8_refresh import identity, sync


def assignments(rows):
    """Six Williams sequences balanced for position and first-order carryover.

    Each seed sees two copies of each order. Each board sees three orders.
    After aliasing, the first occurrence of a physical input owns the route.
    """
    names = sorted({replay.trial(k)[0] for k in rows})
    if len(names)!=12 or len(rows)!=36 or len(replay.VARIANTS)!=6:
        raise ValueError("expected 12 ordinary boards, three seeds and six controls")
    result = {}
    for j,seed in enumerate(("211","347","569")):
        # Offset by an even number so every board visits three distinct orders.
        for i,name in enumerate(names):
            shift = i+2*j
            job = f"{name}-{seed}-ordinary"
            order = [replay.VARIANTS[(shift+k)%6] for k in (0,1,5,2,4,3)]
            keys = list(dict.fromkeys(rows[job][v] for v in order))
            result[job] = dict(order=order,keys=keys)
    transitions = Counter((a,b) for d in result.values() for a,b in zip(d["order"],d["order"][1:]))
    positions = Counter((i,a) for d in result.values() for i,a in enumerate(d["order"]))
    if (len(transitions)!=30 or set(transitions.values())!={6}
            or len(positions)!=36 or set(positions.values())!={6}):
        raise ValueError("unbalanced assignments")
    return result


def stage(root,out):
    if root.is_relative_to(out) or out.is_relative_to(root):
        raise ValueError("use an empty, separate output directory")
    src = replay.read(root/"plan.json")
    rows = {k:r for k,r in src["rows"].items() if r["arm"]=="ordinary"}
    source = replay.sha(root/"plan.json")
    pairing = root/"pairing.json"
    if pairing.is_file() and source!=replay.read(pairing)["candidate"]:
        raise ValueError("changed revised campaign")
    keys = {r[v] for r in rows.values() for v in replay.VARIANTS}
    # Never copy any route data or times, including those of the raw controls.
    pool = {k:dict(origin="new",**{a:src["pool"][k][a]
                                  for a in ("group","name","route_key","place")}) for k in keys}
    if len({r["route_key"] for r in pool.values()})!=len(keys):
        raise ValueError("unmerged equivalent poses")
    pool.update({k:src["pool"][k] for k in src["human"].values()})
    schedule = assignments(rows)
    if sorted(k for item in schedule.values() for k in item["keys"])!=sorted(keys):
        raise ValueError("ambiguous assignment")
    if set(src["field_keys"])-pool.keys():
        raise ValueError("incomplete field cohort")
    out.mkdir(parents=True,exist_ok=False)
    for name in ("checker","data"):
        shutil.copytree(root/name,out/name)
    shutil.copyfile(root/"cad.py",out/"cad.py")
    if identity(root)!=identity(out):
        raise ValueError("source or checker changed")
    (out/"plans").mkdir()
    for group,entry in src["inputs"].items():
        path = replay.inputs(group)
        if replay.files(root/path)!=entry["files"]:
            raise ValueError("source changed")
        replay.copy_files(root/path,out/path)
        for f in (group,group+"-ordinary"):
            p = Path("plans")/(f+".json")
            shutil.copyfile(root/p,out/p)
    plan = dict(rows=rows,pool=pool,inputs=src["inputs"],human=src["human"],field_keys=src["field_keys"],
                schedule=schedule,source=source,version=src["version"])
    replay.save(out/"plan.json",plan)
    print(len(keys),"distinct inputs for",len(rows)*len(replay.VARIANTS),"logical calls")
    print("plan",replay.sha(out/"plan.json"))


def route(plan,router,workers):
    if os.getenv("HASLAM_STEP_CACHE"):
        raise ValueError("disable routing step cache")
    schedule = assignments(plan["rows"])
    if schedule!=plan["schedule"]:
        raise ValueError("changed assignments")
    start = perf_counter()

    def group(job):
        failures = []
        for i,key in enumerate(schedule[job]["keys"]):
            row = plan["pool"][key]
            path = replay.board(key).with_name("timing.json")
            old = path.with_name("complete.json").exists()
            before = pressure()
            try:
                result = replay.reroute(key,row,plan["inputs"][row["group"]],router,None)
                if not old:
                    replay.save(path,dict(before=before,after=pressure(),job=job,position=i))
                elif not path.is_file():
                    raise ValueError("missing timing checkpoint")
                print(job,i,key,result["route_status"],result["route_seconds"],
                      round(perf_counter()-start,2),flush=True)
            except Exception as exc:
                print(job,i,key,"failed",type(exc).__name__,flush=True)
                failures.append(key)
        return failures

    # Run all methods for a start on the same worker, back-to-back. Queue the
    # independently chosen field sample first to let the cold checks overlap.
    with ThreadPoolExecutor(workers) as pool:
        jobs = sorted(schedule,key=lambda j:not replay.selected(j))
        failures = [key for failed in pool.map(group,jobs) for key in failed]
    replay.save("route_status.json",dict(failures=failures,elapsed=perf_counter()-start,workers=workers))
    if failures:
        raise RuntimeError(f"failed routes {failures}")


def compare(plan,source,reports):
    """Repeated same-pose runs measure router variability, not placer changes."""
    if source==Path.cwd() or replay.sha(source/"plan.json")!=plan["source"]:
        raise ValueError("expected the exact source of this crossover")
    prior,now = (reports/name for name in ("candidate","matched"))
    for root,out in ((source,prior),(Path.cwd(),now)):
        if replay.read(out/"summary.json")["plan_sha256"]!=replay.sha(root/"plan.json"):
            raise ValueError("complete both integrity reports first")
    a,b = (replay.read(out/"samples.json") for out in (prior,now))
    original = replay.read(source/"plan.json")
    items = {}
    for k,row in plan["pool"].items():
        if row["origin"]=="human":
            continue
        if (b[k]["origin"]!="new" or any(row[field]!=original["pool"][k][field]
                                        for field in ("place","group","route_key"))):
            raise ValueError("pose or route source changed "+k)
        timing = replay.read(replay.board(k).with_name("timing.json"))
        items[k] = dict(board=row["name"],origin=a[k]["origin"],before=a[k]["outcome"],after=b[k]["outcome"],
                        before_s=a[k]["route_s"],after_s=b[k]["route_s"],timing=timing)
    baseline,matched = (replay.read(out/"pairs.json") for out in (prior,now))
    repeated = {}
    for comparison in baseline:
        scores = Counter()
        for job,record in matched[comparison].items():
            first = baseline[comparison][job]
            if (first["candidate"],first["reference"])!=(record["candidate"],record["reference"]):
                raise ValueError("pair changed "+job)
            x,y = (p["comparison"].get("probe_W") for p in (first,record))
            if not record["changed"]:
                scores["same_placement"]+=1
            elif x not in ("lower","higher") or y not in ("lower","higher"):
                scores["unresolved"]+=1
            else:
                scores["agrees" if x==y else "reverses"]+=1
        repeated[comparison] = scores
    pressure_samples = [s["cpu_wait"]["avg60"] for r in items.values() for s in r["timing"].values()
                        if isinstance(s,dict) and "cpu_wait" in s]
    result = dict(distinct=len(items),transitions=Counter(r["before"]+" to "+r["after"] for r in items.values()),
                  median_host_wait_60s_percent=median(pressure_samples) if pressure_samples else None,
                  sample_count=len(pressure_samples),probe_direction=repeated)
    replay.save(reports/"reroutes.json",items)
    replay.save(reports/"repeatability.json",result)
    print(result["distinct"],"matched reroutes",result["transitions"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="mode",required=True)
    create = cmd.add_parser("stage")
    create.add_argument("source",type=Path)
    create.add_argument("out",type=Path)
    cmd.add_parser("humans").add_argument("reference",type=Path)
    audit = cmd.add_parser("compare")
    audit.add_argument("source",type=Path)
    audit.add_argument("--reports",type=Path,required=True)
    run = cmd.add_parser("route")
    run.add_argument("--router-path",required=True)
    run.add_argument("--workers",type=int,choices=(1,2),default=2)
    args = parser.parse_args()
    if args.mode=="stage":
        return stage(args.source.resolve(),args.out.resolve())
    plan = replay.read("plan.json")
    if args.mode=="route":
        return route(plan,args.router_path,args.workers)
    if args.mode=="compare":
        return compare(plan,args.source.resolve(),args.reports)
    ref = args.reference.resolve()
    if ref==Path.cwd() or identity(ref)!=identity(Path(".")):
        raise ValueError("use matching, independently checked reference data")
    sync(ref,plan,plan["human"].values())


if __name__=="__main__":
    main()
