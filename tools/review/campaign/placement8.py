# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired replay of placement decisions, separate from copper-only trials.

Run in an empty campaign directory with cad.py, data/ and checker/{cold8,verify}.py
copied from a frozen R8 campaign. Use the R8 review environment for planning.

    python placement8.py stage R7_CAMPAIGN R7_QUEUE
    python placement8.py plan
    python placement8.py run --router-path ROUTER --verify-path BACKEND --projected R7_CAMPAIGN/projection
    python placement8.py full --verify-path BACKEND
    PYTHONPATH=BACKEND python placement8.py report --output ../analysis/reference

`raw --verify-path BACKEND` grades archives only, so it can run concurrently
with `plan`. For pipelining, use `route --router-path ROUTER` in place of
`run`, then `dc --follow --verify-path BACKEND` once the raw checks finish.
Alternatively, while `raw` runs, use `dc --follow --new-only` for generated
routes. Disjoint workers can use `--shard 0/2` and `--shard 1/2`.
Do not run two graders over the same keys at once. Set the same KiCad, JVM,
and single-threaded numerical environment as R7. Verification runs in a
separate process and never feeds plans. Keep private response files outside
this tree. Pose rollbacks use the stock seed. The refined choice is the first
corridor suggestion, defaulting to the joint choice. Neither selects by outcome.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import statistics
import subprocess
import sys
from time import perf_counter


DEV = {"buck5","down1","usb1","linear","analog1","up1"}
FIELD = {"buck5","buck6","up3","down1","linear","analog1","usb1"}
ARMS = ("ordinary","measure","suggest","combined")
VARIANTS = ("raw","stock","auto","local","joint","refined")
EXTENSIONS = (".kicad_pcb",".kicad_pro",".kicad_dru")
BUDGET = 95
ROUNDS = 2


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8-sig"))


def dump(obj):
    return json.dumps(obj,sort_keys=True,allow_nan=False,separators=(",",":"))


def save(path,obj):
    path = Path(path)
    temp = path.with_suffix(".part")
    temp.write_text(dump(obj),encoding="utf-8")
    temp.replace(path)


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def files(base):
    return {ext:sha(base.with_suffix(ext)) for ext in EXTENSIONS if base.with_suffix(ext).exists()}


def copy_files(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    for ext in files(src):
        shutil.copyfile(src.with_suffix(ext),dst.with_suffix(ext))
    if files(src)!=files(dst):
        raise RuntimeError("incomplete PCB copy")


def trial(job):
    name,seed,arm = job.split("-")
    if not name.isalnum() or seed not in ("211","347","569") or arm not in ARMS:
        raise ValueError(f"unexpected trial {job}")
    return name,seed,arm


def split(name,seed):
    if name not in DEV:
        return "new_family"
    return "new_seed" if seed=="569" else "development"


def selected(job):
    name,_,arm = trial(job)
    return name in FIELD and arm=="ordinary"


def inputs(group):
    return Path("inputs")/group/"input.kicad_pcb"


def board(key):
    return Path("pool")/key/"board.kicad_pcb"


def trusted(name,status):
    src = Path("data")/name
    required = [Path("cad.py"),Path("checker/cold8.py"),Path("checker/verify.py"),
                src/"fixed.json",src/"human.kicad_pcb",src/"checks.json",src/"loads.json"]
    required.extend(q for q in (src/"roles.json",src/"reference.kicad_pro",src/"reference.kicad_dru")
                    if q.is_file())
    return all(status.get("sources",{}).get(p.name)==sha(p) for p in required)


def checked(key):
    return Path("checks")/key


def archived(src,dst,stats,seed):
    status = read(stats)
    report = read(src/"route.json")
    if not (status.get("status")=="done" and status["input_sha256"]==sha(src/"board.kicad_pcb")
            and str(report["seed"])==seed and report["budget_s"]==BUDGET
            and report["opts"]["rounds"]==ROUNDS and report["opts"]["passes"]==0):
        raise ValueError(f"unverified or incompatible archive for {dst.parent.name}")
    copy_files(src/"board.kicad_pcb",dst)
    shutil.copyfile(src/"route.json",dst.with_name("route.json"))
    return dict(origin="archive",files=files(dst),route_seconds=report["seconds"],
                route_status=report["status"],replay_seconds=0.)


def stage(root,queue):
    jobs = read(root/"manifest.json")
    if len(jobs)!=144 or len(set(jobs))!=144 or Path("staged.json").exists():
        raise ValueError("expect a fresh R8 placement campaign and the complete R7 manifest")
    staged = dict(rows={},inputs={},pool={},human={})
    for job in jobs:
        name,seed,arm = trial(job)
        group = f"{name}-{seed}"
        source = root/"runs"/job/"A"
        parent = inputs(group)
        data = root/"data"/name/seed
        fixed = sorted(read(data/"place.json")["fixed"]["refs"])
        if group not in staged["inputs"]:
            copy_files(source/"input.kicad_pcb",parent)
            staged["inputs"][group]=dict(files=files(parent),fixed=fixed)
        if staged["inputs"][group]!=dict(files=files(source/"input.kicad_pcb"),fixed=fixed):
            raise ValueError(f"unequal starts for {group}")
        # Only the pose command leaves the local response directory.
        text = read(queue/(job+".1.json"))["text"]
        cmd = json.loads(text[text.index("{"):text.rindex("}")+1])
        request = cmd.get("place",{})
        if any(k in cmd for k in ("width","tracks","geometry","addition")):
            raise ValueError("not a placement-only decision")
        if "option" in cmd:
            if request or arm not in ("suggest","combined"):
                raise ValueError("ambiguous option")
            request = read(data/"options.json")["alternatives"][cmd["option"]]["place"]
        if set(request).intersection(fixed):
            raise ValueError("fixed component request")
        key = "raw_"+job
        archived_row = archived(source,board(key),root/"checks"/job/"A"/"stats.json",seed)
        staged["pool"][key] = dict(**archived_row,name=name,group=group,place=request)
        staged["rows"][job] = dict(group=group,arm=arm,split=split(name,seed),raw=key,request=request)
        if name not in staged["human"]:
            ref = Path("data")/name/"human.kicad_pcb"
            key = "human_"+name
            staged["human"][name] = key
            staged["pool"][key] = dict(name=name,origin="human",files=files(ref),replay_seconds=0.)
    if len(staged["inputs"])!=36:
        raise ValueError("expected four paired decisions per input board")
    save("staged.json",staged)
    print("verified stage",len(jobs),"archived,",len(staged["inputs"]),"distinct inputs",flush=True)


def verify(key,entry,backend,full=False):
    folder = checked(key)
    folder.mkdir(parents=True,exist_ok=True)
    path = (Path("data")/entry["name"]/"human.kicad_pcb" if entry["origin"]=="human" else board(key))
    if files(path)!=entry["files"]:
        raise ValueError(f"candidate changed for {key}")
    stats = folder/"stats.json"
    status = read(stats) if stats.is_file() else {}
    if full and status.get("status") not in ("dc","done"):
        raise ValueError("complete DC checks first")
    if full and not status["clean"]:
        return "infeasible"
    if status.get("status") not in (("done",) if full else ("dc","done")):
        cmd = [sys.executable,"checker/cold8.py",entry["name"],str(path),str(folder)]
        if not full:
            cmd.append("--dc-only")
        with (folder/"check.log").open("ab") as log:
            subprocess.run(cmd,env=dict(os.environ,PYTHONPATH=backend),stdout=log,stderr=log,
                           timeout=2400 if full else 600,check=True)
        status = read(stats)
    if (status.get("input_files")!=entry["files"] or status.get("input_sha256")!=sha(path)
            or not trusted(entry["name"],status)
            or status.get("status") not in (("done",) if full else ("dc","done"))
            or status.get("parent_files") is not None):
        raise RuntimeError(f"mismatched or incomplete checks for {key}")
    return "clean" if status["clean"] else "flagged"


def grade(pool,backend,keys,full=False):
    failures = []
    for key in keys:
        try:
            result = verify(key,pool[key],backend,full=full)
            print(key,result,flush=True)
        except Exception as exc:
            print(key,type(exc).__name__,flush=True)
            failures.append(key)
    if failures:
        raise RuntimeError(f"failed checks for {failures}")


def moves(snapshot,poses):
    # Absolute positions really identical on the writer's nanometre grid
    # share one route. Keep exact angles, including non-cardinal poses.
    refs = {f.ref: (f.x,f.y,f.rot) for f in snapshot.board.footprints}
    def canonical(x,y,a):
        return (round(x*1e6),round(y*1e6),float(a%360))
    return {k:canonical(*p) for k,p in sorted(poses.items()) if canonical(*p)!=canonical(*refs[k])}


def timed(fn,*args,**kwargs):
    start = perf_counter()
    value = fn(*args,**kwargs)
    return dict(elapsed=perf_counter()-start,result=value)


def plan():
    from haslam.review import placement,settle
    from haslam.review.dc import Snapshot
    version = {k.__name__:sha(k.__file__) for k in (placement,settle)}
    if Path("plan.json").exists():
        raise ValueError("plan already frozen")
    campaign = read("staged.json")
    pool = campaign["pool"]
    by_group = defaultdict(list)
    for job,row in campaign["rows"].items():
        by_group[row["group"]].append(job)
    campaign["version"] = version
    saved = Path("plans")
    saved.mkdir(exist_ok=True)
    # Start with the matched ordinary/full cohort. No route results
    # influence decisions or search weights.
    order = sorted(by_group,key=lambda key:(key.split("-")[0] not in FIELD,key))
    for group in order:
        name,seed = group.split("-")
        src = inputs(group)
        source = campaign["inputs"][group]
        if files(src)!=source["files"]:
            raise ValueError(f"changed start for {group}")
        data = Path("data")/name
        fixed = source["fixed"]
        loads = read(data/"loads.json")
        drive = read(data/"checks.json")["loops"]["bypass"]["drive"]
        spec = dict(group=group,inputs=source,loads=loads,drive=drive,version=version)
        snapshot = Snapshot(src)
        jobs = sorted(by_group[group],key=lambda j:ARMS.index(trial(j)[2]))
        raw = {j:campaign["rows"][j]["raw"] for j in jobs}

        def identity(poses):
            return digest([group,source["files"],moves(snapshot,poses),BUDGET,ROUNDS])

        duplicates = {}
        for key in raw.values():
            pool[key]["route_key"] = identity(pool[key]["place"])
            duplicates.setdefault(pool[key]["route_key"],key)

        def register(poses,own=None):
            token = identity(poses)
            if own and pool[own]["route_key"]==token:
                # Compare an unchanged request to its own actual execution.
                return own
            if token in duplicates:
                return duplicates[token]
            key = f"{group}_{token[:20]}"
            pool[key] = dict(name=name,group=group,place=poses,route_key=token,origin="new")
            duplicates[token] = key
            return key

        def proposals(job,req):
            key = digest([spec,req,job])
            path = saved/(job+".json")
            if path.exists():
                record = read(path)
                if record["key"]!=key:
                    raise ValueError(f"input changed for {job}")
                return record
            record = dict(key=key)
            if job!=group:
                record["local"] = timed(placement.project,snapshot,req,fixed=fixed)
            record["joint"] = timed(settle.propose,snapshot,req,fixed=fixed,loads=loads,drive=drive)
            save(path,record)
            return record

        stock = register({})
        default = proposals(group,{})["joint"]
        auto = next(iter(default["result"]["alternatives"]),{"kind":"rollback","place":{}})
        source.update(stock=stock,auto=register(auto["place"]),auto_kind=auto["kind"],auto_s=default["elapsed"])
        for job in jobs:
            row = campaign["rows"][job]
            req = row["request"]
            plans = proposals(job,req)
            prior = plans["local"]["result"]["projection"]
            options = plans["joint"]["result"]["alternatives"]
            joint = next(iter(options),{"kind":"rollback","place":{}})
            refined = next((p for p in options if p["kind"]=="corridor"),joint)
            row.update(stock=stock,auto=source["auto"],local=register(prior["place"],raw[job]),
                       joint=register(joint["place"],raw[job]),refined=register(refined["place"],raw[job]),
                       local_kind=prior["status"],joint_kind=joint["kind"],refined_kind=refined["kind"],
                       local_s=plans["local"]["elapsed"],joint_s=plans["joint"]["elapsed"])
        print(group,"ready",len(duplicates),"distinct placement inputs",flush=True)
    campaign["field_keys"] = sorted({campaign["rows"][job][k] for job in campaign["rows"]
                                     if selected(job) for k in VARIANTS}
                                    | {campaign["human"][name] for name in FIELD})
    save("plan.json",campaign)
    print("frozen",Counter(entry["origin"] for entry in pool.values()),flush=True)


def projections(root,campaign):
    """Index already verified R7 local replays, ignoring their scores entirely."""
    if not root:
        return {}
    available = {}
    rows = campaign["rows"]
    for existing in sorted(root.rglob("plan.json")):
        folder = existing.parent
        job = folder.name
        if job not in rows or not (folder/"checked"/"stats.json").is_file():
            continue
        source = campaign["inputs"][rows[job]["group"]]
        if files(folder/"input.kicad_pcb")!=source["files"]:
            continue
        pose = read(existing)["projection"]["place"]
        token = digest([rows[job]["group"],pose])
        available.setdefault(token,folder)
    return available


def command(cmd,folder,timeout=180,env=None,allow=None):
    with (folder/"commands.log").open("ab") as log:
        proc = subprocess.run(list(map(str,cmd)),stdout=log,stderr=log,timeout=timeout,env=env)
        if proc.returncode and not (allow and allow.is_file()):
            proc.check_returncode()


def reroute(key,entry,source,router,previous):
    folder = board(key).parent
    folder.mkdir(parents=True,exist_ok=True)
    mark = folder/"complete.json"
    if mark.exists():
        state = read(mark)
        if state["files"]!=files(board(key)) or state["route_key"]!=entry["route_key"]:
            raise ValueError("changed route checkpoint")
        return state
    group = entry["group"]
    seed = group.split("-")[1]
    if files(inputs(group))!=source["files"]:
        raise ValueError("changed routing input")
    if previous:
        state = dict(entry,**archived(previous,board(key),previous/"checked"/"stats.json",seed))
        state["origin"]="projection"
        save(mark,state)
        return state
    start = perf_counter()
    attempt = folder/("attempt"+str(1+len(list(folder.glob("attempt*")))))
    attempt.mkdir()
    src,placed,routed,out = [attempt/(n+".kicad_pcb") for n in ("input","placed","routed","board")]
    copy_files(inputs(group),src)
    cad = [os.environ["HASLAM_KICAD_PYTHON"],"cad.py"]
    command([*cad,src,placed,dump(dict(place=entry["place"],reset_routes=True))],attempt)
    report = attempt/"route.json"
    command([sys.executable,"-m","haslam.route.cli","route",placed,routed,"--seed",seed,
             "--time",BUDGET,"--rounds",ROUNDS,"--no-finish","--recheck","off","--report",report],
            attempt,timeout=360,
            env=dict(os.environ,PYTHONPATH=router,HASLAM_FR_XMX="1g",HASLAM_FR_SLOTS="4"),allow=routed)
    command([*cad,routed,out,"{}"],attempt)
    run = read(report)
    if (str(run["seed"])!=seed or run["budget_s"]!=BUDGET or run["opts"]["rounds"]!=ROUNDS
            or run["opts"]["passes"]!=0):
        raise RuntimeError("routing budget or flags changed")
    copy_files(out,board(key))
    shutil.copyfile(report,folder/"route.json")
    state = dict(entry,files=files(board(key)),route_seconds=run["seconds"],route_status=run["status"],
                 replay_seconds=perf_counter()-start)
    save(mark,state)
    return state


def route(campaign,router,archive,workers=2):
    previous = projections(archive,campaign)
    pool = campaign["pool"]
    # Interleave jobs within a group. Sort by hash, never by variant or scores.
    keys = sorted((k for k,row in pool.items() if row["origin"]=="new"),
                  key=lambda k:(k not in campaign["field_keys"],pool[k]["group"],k))
    failures = []
    start = perf_counter()
    with ThreadPoolExecutor(workers) as executor:
        futures = {}
        for key in keys:
            e = pool[key]
            prior = previous.get(digest([e["group"],e["place"]]))
            f = executor.submit(reroute,key,e,campaign["inputs"][e["group"]],router,prior)
            futures[f] = key
        for i,f in enumerate(as_completed(futures),1):
            key = futures[f]
            try:
                row = f.result()
                print(i,len(keys),key,row["origin"],row["route_status"],row["route_seconds"],
                      round(perf_counter()-start,2),flush=True)
            except Exception as exc:
                print(i,len(keys),key,"failed",type(exc).__name__,flush=True)
                failures.append(key)
    save("route_status.json",dict(failures=failures,elapsed=perf_counter()-start,workers=workers))
    if failures:
        raise RuntimeError(f"failed routes {failures}")


def complete(pool):
    result = {}
    for key,row in pool.items():
        if row["origin"]!="new":
            result[key] = row
            continue
        path = board(key).with_name("complete.json")
        if path.exists():
            updated = read(path)
            if updated["route_key"]!=row["route_key"]:
                raise ValueError("unexpected candidate key")
            result[key] = updated
    return result


def checker_keys(campaign,full=False,new_only=False,shard="0/1"):
    """Partition by stable plan order so the arrival order can have no effect."""
    first,total = map(int,shard.split("/"))
    if not 0<=first<total:
        raise ValueError("expected a zero-based index and positive worker count, e.g. 0/2")
    keys = campaign["field_keys"] if full else campaign["pool"]
    if new_only:
        keys = [k for k in keys if campaign["pool"][k]["origin"]=="new"]
    if full:
        # Hand off each board's human and paired copper-edit parents first.
        # Scheduling changes no membership, geometry or measurement.
        order = {}
        for job,row in sorted(campaign["rows"].items()):
            if selected(job):
                for k in (campaign["human"][trial(job)[0]],row["stock"],row["joint"]):
                    order.setdefault(k,len(order))
        return sorted(keys,key=lambda k:(order.get(k,len(order)),k))[first::total]
    return sorted(keys,key=lambda k:(k not in campaign["field_keys"],k))[first::total]


def check_all(campaign,backend,follow=False,full=False,new_only=False,shard="0/1"):
    from time import sleep
    keys = checker_keys(campaign,full,new_only,shard)
    pending = dict.fromkeys(keys)
    failures = []
    while pending:
        ready = complete({k:campaign["pool"][k] for k in pending})
        if not ready:
            if not follow or Path("route_status.json").exists():
                failures.extend(pending)
                break
            sleep(2.)
            continue
        for key,row in ready.items():
            pending.pop(key)
            try:
                status = verify(key,row,backend,full=full)
                print(len(keys)-len(pending),len(keys),key,status,flush=True)
            except Exception as exc:
                print(key,"failed",type(exc).__name__,flush=True)
                failures.append(key)
    if failures:
        raise RuntimeError(f"unverified candidates {failures}")


def summarize(pairs):
    native = Counter()
    directions = defaultdict(Counter)
    changed = defaultdict(Counter)
    scored = []
    tradeoffs = Counter()
    for row in pairs:
        native[row["native"]]+=1
        result = row["comparison"]
        counter = {k:v for k,v in result.items() if k not in ("per_net","unavailable","field_unavailable")}
        for metric in ("probe_W","drop_V"):
            counter.setdefault(metric,"unavailable")
        axes = (counter["probe_W"],counter["drop_V"])
        if "unavailable" in axes:
            tradeoffs["unavailable"]+=1
        elif "overlap" in axes:
            tradeoffs["ambiguous"]+=1
        elif "lower" in axes and "higher" in axes:
            tradeoffs["tradeoff"]+=1
        elif "lower" in axes:
            tradeoffs["improves"]+=1
        elif "higher" in axes:
            tradeoffs["worsens"]+=1
        else:
            tradeoffs["same_samples"]+=1
        for metric,value in counter.items():
            directions[metric][value]+=1
            if row["changed"]:
                changed[metric][value]+=1
        if row["fine_ratio"] is not None:
            scored.append(row["fine_ratio"])
    return dict(n=len(pairs),changed=sum(r["changed"] for r in pairs),native=native,
                direction=dict(directions),changed_direction=dict(changed),dc_order=tradeoffs,
                median_fine_probe_ratio=statistics.median(scored) if scored else None,
                fine_probe_count=len(scored))


def padless_advisories(layout):
    """Side audit only. A padless body might be artwork or a physical assembly.

    The frozen checker omits these from its mechanical test. Do not alter
    acceptance based on these footprint envelopes without assembly evidence.
    """
    import shapely as sh
    from haslam.board.transform import courtyard

    def shapes(f):
        return {side:sh.union_all(polys) for side,kind in
                ((f.side,"extent"),("F" if f.side=="B" else "B","opposite"))
                if (polys:=courtyard(f,which=kind))}
    fixtures = [(f,shapes(f)) for f in layout.footprints if not f.pads]
    if not fixtures:
        return []
    parts = [(f,shapes(f)) for f in layout.footprints if f.pads]
    reports = []
    for f,outer in fixtures:
        for part,layers in parts:
            for side in sorted(outer.keys() & layers.keys()):
                area = outer[side].intersection(layers[side]).area
                if area:
                    reports.append(dict(padless=f.ref,part=part.ref,layer=side,area_mm2=area,
                                        courtyard=bool(f.courtyard or f.courtyard_back),
                                        excluded_from_bom="exclude_from_bom" in f.attrs,
                                        excluded_from_positions="exclude_from_pos_files" in f.attrs))
    return reports


def pose_audit(campaign,pool):
    """Check moves on the routed files, including stationary and duplicate refs."""
    from haslam.board.kicad_file import load
    originals = {g:load(inputs(g)) for g in campaign["inputs"]}
    result,advisories = {},{}
    # Distinguish honoring an edit from returning a clean stock placement.
    by_group = {}
    for group,parent in originals.items():
        names = Counter(f.ref for f in parent.footprints)
        by_group[group] = {f.ref:(f.x,f.y,f.rot) for f in parent.footprints if names[f.ref]==1}
    for key,row in pool.items():
        path = Path("data")/row["name"]/"human.kicad_pcb" if row["origin"]=="human" else board(key)
        layout = load(path)
        advisories[key] = padless_advisories(layout)
        if row["origin"]=="human":
            continue
        group = row["group"]
        parent = originals[group]
        source = campaign["inputs"][group]
        if files(inputs(group))!=source["files"]:
            raise ValueError(f"changed start for {group}")
        moves = row["place"]
        if {f.ref for f in parent.footprints if f.locked or f.ref in source["fixed"]}.intersection(moves):
            raise ValueError(f"attempted fixed move for {key}")

        def locations(footprints,change):
            records = []
            for part in footprints:
                x,y,a = change.get(part.ref,(part.x,part.y,part.rot))
                records.append((part.ref,part.side,round(x*1e6),round(y*1e6),round(a%360,6)%360))
            return Counter(records)

        wanted = locations(parent.footprints,moves)
        actual = locations(layout.footprints,{})
        if actual!=wanted:
            raise ValueError(f"routed pose mismatch in {key}: {list((wanted-actual).elements())[:3]}")
        result[key] = sum((wanted-locations(parent.footprints,{})).values())
    return result,advisories,by_group


def intent_audit(campaign,pool,starts,samples):
    """Measure placement correction, independent of electrical ranking.

    The previous audit verified that the router actually delivered these
    poses. A repeated request for the original pose is not a movement.
    Compare translations separately from rotations to avoid inventing a
    price in millimetres per degree.
    """
    def pose(p):
        x,y,a = p
        return round(x*1e6),round(y*1e6),round(a%360,6)%360

    out = {}
    for job,row in campaign["rows"].items():
        start = starts[row["group"]]
        req = {n:pose(p) for n,p in row["request"].items()}
        actions = {n for n,p in req.items() if pose(start[n])!=p}
        if not actions:
            continue
        out[job] = {}
        for variant in ("raw","stock","local","joint","refined"):
            key = row[variant]
            moves = pool[key]["place"]
            # No implicit change to any non-requested part is allowed.
            if any(pose(start[n])!=pose(p) for n,p in moves.items() if n not in req):
                raise ValueError("unrequested movement on "+job)
            actual = {n:pose(moves.get(n,start[n])) for n in req}
            distances = [math.dist(actual[n][:2],p[:2])/1e6 for n,p in req.items()]
            out[job][variant] = dict(
                clean=samples[key]["clean"],requested=len(req),actions=len(actions),
                unchanged=all(pose(start[n])==p for n,p in actual.items()),
                exact=actual==req,
                exact_actions=sum(actual[n]==req[n] for n in actions),
                wrong_angles=sum(actual[n][2]!=p[2] for n,p in req.items()),
                rms_mm=math.sqrt(statistics.mean(d*d for d in distances)),
                max_mm=max(distances))
    return out


def intent_summary(records):
    edits = [r for r in records if not r["unchanged"]]
    return dict(n=len(records),edits=len(edits),clean_edits=sum(r["clean"] for r in edits),
                clean_rollbacks=sum(r["clean"] and r["unchanged"] for r in records),
                exact=sum(r["exact"] for r in records),
                exact_actions=sum(r["exact_actions"] for r in records),
                actions=sum(r["actions"] for r in records),
                wrong_angles=sum(r["wrong_angles"] for r in records),
                median_rms_mm=statistics.median(r["rms_mm"] for r in records) if records else None,
                max_mm=max((r["max_mm"] for r in records),default=None))


def proxy_audit(campaign,comparisons):
    """How predictive were geometric suggestions on independently scored edits?

    A proxy describes the placement alone. The measured comparison includes
    the actual router's response. Count the auto control once per start.
    """
    records = defaultdict(list)
    for job,row in campaign["rows"].items():
        result = read(Path("plans")/(job+".json"))["joint"]["result"]
        picks = result["alternatives"]
        if picks:
            first = picks[0]["estimates"]
            records["joint_vs_raw"].append((job,result["baseline"],first))
            for a in picks:
                if a["kind"]=="corridor":
                    records["refined_vs_joint"].append((job,first,a["estimates"]))
                    break
        if row["arm"]=="ordinary":
            auto = read(Path("plans")/(row["group"]+".json"))["joint"]["result"]
            if auto["alternatives"]:
                records["auto_vs_stock"].append((job,auto["baseline"],auto["alternatives"][0]["estimates"]))
    signals = [("distribution_squares","probe_W"),("distribution_squares","drop_V"),
               ("direct_mm","probe_W"),("blocked_mm","probe_W"),("net_span_mm","probe_W"),
               ("drive_mm","max_L_loop_nH"),("fan_mm2","max_L_loop_nH"),
               ("fan_mm2","worst_pickup.peak")]
    counts = defaultdict(lambda:defaultdict(Counter))
    for action,items in records.items():
        for job,before,after in items:
            pair = comparisons[action][job]
            if not pair["changed"]:
                continue
            section = "development" if campaign["rows"][job]["split"]=="development" else "holdout"
            for proxy,metric in signals:
                observed = pair["comparison"].get(metric,"unavailable")
                x,y = before[proxy],after[proxy]
                if x is None or y is None:
                    category = "no_proxy"
                elif x==y:
                    category = "no_change_predicted"
                elif observed not in ("lower","higher"):
                    category = observed
                else:
                    category = "agrees" if (y<x)==(observed=="lower") else "opposite"
                counts[section+"_"+action][proxy+"_vs_"+metric][category]+=1
    return counts


def dc_frontier(row,evidence):
    """Only eliminate a layout with decisive paired DC evidence.

    This describes routed probe dissipation and maximum drop over the two
    sampled meshes. Overlap leaves candidates unresolved. Other objectives
    such as coupling, mechanics beyond the native checks and timing are not
    ranked here. No placement proposal or fallback uses this outcome.
    """
    keys = {v:row[v] for v in (*VARIANTS,"human")}
    def axes(a,b):
        result = evidence(a,b)
        return tuple(result.get(k,"unavailable") for k in ("probe_W","drop_V"))
    measured = {k for k in keys.values() if axes(k,k)==("same samples","same samples")}
    better = {}
    for key in sorted(measured):
        better[key] = []
        for other in sorted(measured-{key}):
            values = axes(other,key)
            if "lower" in values and all(x in ("lower","same samples") for x in values):
                better[key].append(other)
    reference = keys["human"]
    machine = {k for k in measured-{reference} if set(better[k])<={reference}}
    rivals = measured-{reference}
    return dict(eligible=sorted(measured),dominators=better,machine=sorted(machine),
                including_human=[k for k,b in better.items() if not b],
                distinct_methods=sorted(v for v,k in keys.items() if k in machine and
                                        list(keys.values()).count(k)==1),
                compared_human=reference in measured and any("unavailable" not in axes(k,reference)
                                                            for k in rivals),
                improves_human=bool(better.get(reference)),
                worse_than_human=bool(rivals) and all(reference in better[k] for k in rivals))


def report(campaign,output):
    sys.path.insert(0,str(Path("checker").resolve()))
    from cold8 import pair

    rows = campaign["rows"]
    pool = complete(campaign["pool"])
    if pool.keys()!=campaign["pool"].keys():
        raise ValueError("incomplete route pool")
    poses,advisories,starts = pose_audit(campaign,pool)
    output.mkdir(parents=True,exist_ok=True)
    save(output/"pose_audit.json",poses)
    save(output/"padless_advisories.json",advisories)
    stats = {}
    for key,entry in pool.items():
        status = read(checked(key)/"stats.json")
        candidate = (Path("data")/entry["name"]/"human.kicad_pcb"
                     if entry["origin"]=="human" else board(key))
        if (status.get("status") not in ("dc","done") or status.get("input_files")!=entry["files"]
                or status.get("parent_files") is not None or files(candidate)!=entry["files"]
                or not trusted(entry["name"],status)
                or sha(checked(key)/"board.kicad_pcb")!=status["refilled_sha256"]
                or sha(checked(key)/"audit.json")!=status["audit_sha256"]
                or sha(checked(key)/"drc.json")!=status["drc_sha256"]):
            raise ValueError(f"mismatched or incomplete {key}")
        stats[key]=status
    for job,row in rows.items():
        row["human"] = campaign["human"][trial(job)[0]]

    def sample(key):
        s = stats[key]
        e = pool[key]
        route = (read(board(key).with_name("route.json")) if e["origin"]!="human" else {})
        if route and (route["status"]!=e["route_status"] or route["seconds"]!=e["route_seconds"]
                      or route["budget_s"]!=BUDGET or route["opts"]["rounds"]!=ROUNDS):
            raise ValueError("route evidence changed for "+key)
        engine = (route.get("router") or {}).get("report") or {}
        phases = engine.get("phases") or {}
        # A host timeout can discard the session after the router internally
        # connected all nets. Never convert that telemetry into acceptance.
        reason = ("clean" if s["clean"] else "no_session" if route.get("status")=="no_session"
                  else "contract" if s["contract_issues"] else "geometry"
                  if not s["geometry"]["mechanical"]["clear"] else "opens" if s["opens"] else "native")
        return dict(clean=s["clean"],contract=s["contract_issues"],errors=s["errors"],opens=s["opens"],
                    mechanical=s["geometry"]["mechanical"]["clear"],distinct_mesh=s["distinct_mesh"],
                    probe_W={h:v["sum_probe_loss_W"] for h,v in s["dc"].items()},status=s["status"],
                    origin=e["origin"],route_s=e.get("route_seconds"),replay_s=e["replay_seconds"],
                    route_status=route.get("status"),route_wall_s=(route.get("budget") or {}).get("wall_s"),
                    router_timeout=(route.get("router") or {}).get("timed_out"),
                    outcome=reason,router_load_s=phases.get("load_s"),unrouted_end=phases.get("unrouted_end"),
                    slot_wait_s=engine.get("slot_wait_s"),
                    verify_s=s["elapsed"],input_sha256=s["input_sha256"])

    samples = {k:sample(k) for k in pool}
    save(output/"samples.json",samples)
    intent = intent_audit(campaign,pool,starts,samples)
    save(output/"intent.json",intent)

    def planning(row,variant):
        if variant=="auto":
            return campaign["inputs"][row["group"]]["auto_s"]
        if variant=="local":
            return row["local_s"]
        return row["joint_s"] if variant in ("joint","refined") else 0.

    # Accept a route only after the host's independent mechanical, DRC and
    # identity checks. No choice can depend on the physics results.
    def try_in_order(row,order):
        attempted = []
        chosen = None
        for variant in order:
            key = row[variant]
            if key in attempted:
                continue
            attempted.append(key)
            if samples[key]["clean"]:
                chosen = variant
                break
        seconds = sum(samples[k]["route_s"] for k in attempted)
        return dict(attempted=attempted,chosen=chosen,service_s=seconds+row["joint_s"])

    policies = {"joint_then_stock":("joint","stock"),
                "joint_then_corridor_then_stock":("joint","refined","stock")}
    policy_rows = {p:{j:try_in_order(row,order) for j,row in rows.items()} for p,order in policies.items()}
    save(output/"fallbacks.json",policy_rows)

    def policy_summary(trials):
        return dict(n=len(trials),selected=Counter(t["chosen"] or "none" for t in trials),
                    clean=sum(bool(t["chosen"]) for t in trials),
                    mean_attempts=statistics.mean(len(t["attempted"]) for t in trials),
                    mean_service_s=statistics.mean(t["service_s"] for t in trials),
                    median_service_s=statistics.median(t["service_s"] for t in trials))

    @lru_cache(None)
    def evidence(first,second):
        return pair(stats[first],stats[second])

    def comparison(job,a,b):
        candidate,reference = rows[job][a],rows[job][b]
        s,t = stats[candidate],stats[reference]
        native = { (True,True):"clean_pair",(True,False):"rescued",
                   (False,True):"regressed",(False,False):"both_flagged"}[s["clean"],t["clean"]]
        result = evidence(candidate,reference)
        ratio = None
        if "probe_W" in result and result["probe_W"]!="unavailable":
            x,y = [k["dc"]["0.25"]["sum_probe_loss_W"] for k in (s,t)]
            if y:
                ratio = x/y
        return dict(candidate=candidate,reference=reference,native=native,changed=candidate!=reference,
                    comparison=result,fine_ratio=ratio)

    checks = [("local","raw"),("joint","raw"),("joint","local"),("refined","joint"),
              ("refined","local"),("joint","stock"),("refined","stock"),("auto","stock"),
              ("joint","auto"),("refined","auto"),("raw","stock")]
    checks.extend((k,"human") for k in VARIANTS)
    comparisons = {a+"_vs_"+b:{job:comparison(job,a,b) for job in rows} for a,b in checks}
    save(output/"pairs.json",comparisons)
    save(output/"proxy_audit.json",proxy_audit(campaign,comparisons))
    fronts = {j:dc_frontier(r,evidence) for j,r in rows.items()}
    save(output/"dc_frontiers.json",fronts)

    def audit(jobs,variant):
        keys = [rows[j][variant] for j in jobs]
        samples_here = [samples[k] for k in keys]
        costs = [s["route_s"] for s in samples_here if s["route_s"] is not None]
        plans = [planning(rows[j],variant) for j in jobs]
        charges = [x+y for x,y in zip(plans,costs)]
        walls = [s["route_wall_s"] for s in samples_here if s["route_wall_s"] is not None]
        return dict(n=len(keys),unique=len(set(keys)),clean=sum(s["clean"] for s in samples_here),
                    outcomes=Counter(s["outcome"] for s in samples_here),
                    mechanical=sum(s["mechanical"] for s in samples_here),
                    open_layouts=sum(bool(s["opens"]) for s in samples_here),
                    open_total=sum(s["opens"] for s in samples_here),
                    route_status=Counter(s["route_status"] or "reference" for s in samples_here),
                    router_timeouts=sum(bool(s["router_timeout"]) for s in samples_here),
                    no_session_after_zero_unrouted=sum(s["route_status"]=="no_session" and s["unrouted_end"]==0
                                                       for s in samples_here),
                    median_route_wall_s=statistics.median(walls) if walls else None,
                    failed_contract=sum(bool(s["contract"]) for s in samples_here),
                    failed_native=sum(bool(s["errors"]) for s in samples_here),
                    native_categories=Counter(e for s in samples_here for e in s["errors"]),
                    distinct_mesh=sum(all(s["distinct_mesh"].values()) for s in samples_here),
                    scorable_dc=sum(s["clean"] and all(s["distinct_mesh"].values()) and
                                    all(v is not None for v in s["probe_W"].values()) for s in samples_here),
                    full=sum(s["clean"] and s["status"]=="done" for s in samples_here),
                    median_planning_s=statistics.median(plans) if costs else None,
                    median_service_s=statistics.median(charges) if charges else None,
                    mean_service_s=statistics.mean(charges) if charges else None,
                    charged_seconds=sum(costs),median_route_s=statistics.median(costs) if costs else None)

    def summarize_group(jobs):
        methods = (*VARIANTS,"human")
        preflight = Counter()
        for j in jobs:
            row = rows[j]
            original = samples[row["raw"]]
            if not row["request"]:
                preflight["no_requested_poses"]+=1
            elif original["route_status"]=="no_session":
                preflight["no_router_session"]+=1
            else:
                decision = "exact" if row["joint_kind"]=="exact" else "conflict"
                preflight[decision+("_native_clean" if original["clean"] else "_native_flagged")]+=1
        return dict(n=len(jobs),groups=len({rows[j]["group"] for j in jobs}),
                    preflight=preflight,
                    dc_frontiers=dict(
                        nonempty=sum(bool(fronts[j]["machine"]) for j in jobs),
                        unique_contributions=Counter(v for j in jobs for v in fronts[j]["distinct_methods"]),
                        comparable_human=sum(fronts[j]["compared_human"] for j in jobs),
                        some_improve_human=sum(fronts[j]["improves_human"] for j in jobs),
                        all_worse_than_human=sum(fronts[j]["worse_than_human"] for j in jobs)),
                    requested_edits={v:intent_summary([intent[j][v] for j in jobs if j in intent])
                                     for v in ("raw","stock","local","joint","refined")},
                    statuses={v:Counter(rows[j][v+"_kind"] for j in jobs)
                              for v in ("joint","local","refined")},
                    placements={v:audit(jobs,v) for v in methods},
                    fallback={p:policy_summary([trials[j] for j in jobs]) for p,trials in policy_rows.items()},
                    comparisons={k:summarize([r[j] for j in jobs]) for k,r in comparisons.items()})

    groups = defaultdict(list)
    for job,row in rows.items():
        name,seed,arm = trial(job)
        section = row["split"]
        cohort = "development" if section=="development" else "holdout"
        categories = {"all",section,cohort,cohort+"_"+arm,cohort+"_"+name,"family_"+name,"arm_"+arm}
        if selected(job):
            categories.add("field_cohort")
        for k in sorted(categories):
            groups[k].append(job)
    def coverage(keys):
        def count(items):
            return dict(n=len(items),clean=sum(samples[k]["clean"] for k in items),
                        full=sum(samples[k]["status"]=="done" for k in items),
                        usable={axis:sum(evidence(k,k).get(axis)=="same samples" for k in items)
                                for axis in ("probe_W","drop_V","max_L_loop_nH","worst_loss.copper",
                                             "worst_pickup.peak","worst_overshoot.peak")})
        return dict(logical=count(keys),distinct=count(sorted(set(keys))))

    panels = {}
    for cohort in ("all","holdout","field_cohort"):
        for methods in (("raw","joint","stock"),VARIANTS,(*VARIANTS,"human")):
            label = "raw_joint_stock" if len(methods)==3 else "six" if len(methods)==6 else "six_and_human"
            panels[cohort+"_"+label] = coverage([rows[j][k] for j in groups[cohort] for k in methods])
    timings = {key:[row[key] for row in rows.values()] for key in ("joint_s","local_s")}
    timings["auto_s"] = [r["auto_s"] for r in campaign["inputs"].values()]
    borrowed = set(read("pairing.json")["reused"]) if Path("pairing.json").exists() else set()
    sources = Counter(r["origin"] for r in pool.values())
    charges = dict(logical_calls=len(rows)*len(VARIANTS),
                   distinct_pose_keys=len({r["route_key"] for r in pool.values() if "route_key" in r}),
                   actual_routes=sum(r["origin"]!="human" for r in pool.values()),
                   seconds_by_origin={o:sum(r.get("route_seconds",0.) for r in pool.values() if r["origin"]==o)
                                      for o in sources if o!="human"},
                   verifier_seconds=sum(s["verify_s"] for s in samples.values()),
                   shared_decisions=len(borrowed),
                   changed_input_verifier_seconds=sum(s["verify_s"] for k,s in samples.items() if k not in borrowed),
                   sources=sources,
                   planning={k:dict(total=sum(v),median=statistics.median(v),maximum=max(v))
                             for k,v in timings.items()})
    out = dict(charges=charges,coverage=panels,groups={k:summarize_group(jobs) for k,jobs in groups.items()},
               field_checks=Counter(samples[k]["status"] for k in campaign["field_keys"]),
               versions=campaign["version"],plan_sha256=sha("plan.json"),
               scope=["Replayed first placement decisions. Four arms share each board and seed.",
                      "new_family indicates a new board fixture. Some share a circuit class with development.",
                      "Probe totals sum independent test loads. Fine ratios describe the 0.25 mm sample only.",
                      "DC order compares disjoint two-mesh samples of probe power and maximum drop.",
                      "Unresolved DC ties survive. Count unique contributions only for an unshared placement key.",
                      "Native mechanical acceptance omits padless bodies. Separate overlap advisories require review.",
                      "Service seconds use planning plus router-reported seconds. They exclude common start, model and independent checks.",
                      "Route charges include each logical use. See origins and unique counts for reused layouts."])
    save(output/"summary.json",out)
    print("holdout",out["groups"]["holdout"]["n"],"counts include repeated controls within seed")
    for method,r in out["groups"]["holdout"]["placements"].items():
        print(method,r["clean"],"/",r["n"],"clean",r["unique"],"unique")
    print("cost",charges)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action",required=True)
    stage_p = cmd.add_parser("stage")
    stage_p.add_argument("campaign",type=Path)
    stage_p.add_argument("queue",type=Path)
    cmd.add_parser("plan")
    for task in ("raw","route","dc","run","full"):
        options = cmd.add_parser(task)
        if task!="route":
            options.add_argument("--verify-path",required=True)
        if task in ("route","run"):
            options.add_argument("--router-path",required=True)
            options.add_argument("--projected",type=Path,help="reuse verified R7 projections")
            options.add_argument("--workers",type=int,default=2,choices=(1,2))
        if task=="dc":
            options.add_argument("--follow",action="store_true")
            options.add_argument("--new-only",action="store_true")
        if task in ("dc","full"):
            options.add_argument("--shard",default="0/1")
    cmd.add_parser("report").add_argument("--output",type=Path,required=True)
    args = parser.parse_args()
    if args.action=="stage":
        return stage(args.campaign,args.queue)
    if args.action=="plan":
        return plan()
    if args.action=="raw":
        pool = read("staged.json")["pool"]
        return grade(pool,args.verify_path,pool)
    campaign = read("plan.json")
    if args.action=="report":
        return report(campaign,args.output)
    if args.action in ("route","run"):
        route(campaign,args.router_path,args.projected,args.workers)
    if args.action in ("run","dc","full"):
        check_all(campaign,args.verify_path,getattr(args,"follow",False),args.action=="full",
                  getattr(args,"new_only",False),getattr(args,"shard","0/1"))


if __name__=="__main__":
    main()
