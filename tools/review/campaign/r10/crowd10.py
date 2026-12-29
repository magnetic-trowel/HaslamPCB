# SPDX-License-Identifier: GPL-3.0-or-later
"""Measure DC geometry signals with the installed reviewer and check trends against sealed fields."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
from itertools import combinations
import json
import math
from pathlib import Path
import resource
import statistics
from time import process_time, perf_counter


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    with path.open("x") as f:
        json.dump(obj,f,sort_keys=True,allow_nan=False,indent=1)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def magnitude(field, loads, pitch):
    """Compute both the isotropic statistic and its axis projection on the same triangular mesh."""
    from haslam_review import materials
    result={}
    p,c,axial=[],[],[]
    mesh={}
    holes={(v.net,v.x,v.y):materials.barrel_area_mm2(v.drill) for v in field.board.vias}
    for name,drive in loads.items():
        r=field.solve(name,drive,pitch=pitch,field=True)
        if "error" in r:
            raise ValueError(str(r["error"]))
        mesh[name]=r["mesh_sha256"]
        p.append(r["loss_W"])
        c.append(r["concentration_W_A2_mm4"])
        # The independent Cartesian model measures directional current elements
        # separately. Quantify this convention on the FEM field. Do not change
        # the installed isotropic measure to improve agreement on this test.
        w4=[]
        for row in r["field"].values():
            for (x,y),power in zip(row["J_A_mm2"],row["loss_W"],strict=True):
                if x or y:
                    w4.append(power*(x**4+y**4)/(x*x+y*y))
        for x,y,_,amps,watts in r["vias"]:
            w4.append(watts*(amps/holes[name,x,y])**2)
        axial.append(math.fsum(w4))
        result[name]=[p[-1],c[-1]]
    total=math.fsum(p)
    return dict(pitch=pitch,power=total,j=math.sqrt(math.fsum(c)/total),
                axial=math.sqrt(math.fsum(axial)/total),raw=result,mesh=mesh)


def run(args):
    root,out,fixture,meta,levels=args
    from haslam_review.review.dc import Snapshot
    from haslam_review.review.crowding import envelope
    job=meta["job"]
    dest=out/(job+".json")
    f=root/job/"native"/"refill.kicad_pcb"
    identity=dict(job=job,pcb=sha(f),loads=sha(fixture),levels=levels)
    if dest.exists():
        entry=read(dest)
        if entry["identity"]!=identity:
            raise RuntimeError("stale cached observation")
        return entry
    result=dict(identity=identity)
    t=perf_counter()
    cpu=process_time()
    try:
        s=Snapshot(f)
        if s.saved.board_sha256!=identity["pcb"] or s.connectivity["split_nets"] or s.connectivity["possible_shorts"]:
            raise ValueError("unconfirmed geometry")
        loads=read(fixture)
        readings=[magnitude(s,loads,h) for h in levels]
        unique=[k for k in loads if len({r["mesh"][k] for r in readings})!=len(levels)]
        draw=[[r["raw"][name] for r in readings] for name in loads]
        result.update(readings=readings,bounds=envelope(draw),repeated=unique,
                      grid_warning=bool(s.connectivity.get("fill_precision")))
    except (ArithmeticError,ValueError) as e:
        result.update(error=str(e))
    result.update(wall_s=perf_counter()-t,cpu_s=process_time()-cpu,
                  worker_peak_mib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024)
    save(dest,result)
    return result


def measure(root,out,fixtures,*,workers,levels):
    index=defaultdict(dict)
    for directory in fixtures:
        for f in directory.glob("*/loads.json"):
            index[f.parent.name][sha(f)]=f
    scores=read(root/"scores.json")
    manifest=read(root/"manifest.json")
    if manifest["manifest_sha256"]!=scores["manifest_sha256"]:
        raise ValueError("scores do not match manifest")
    rows={r["job"]:r for r in manifest["rows"]}
    tasks={}
    for t in scores["candidates"]:
        if not t["strict"] or "peec" not in t["axes"].get("concentration_A_mm2",{}):
            continue
        job=t["job"]
        if not (len(job)==64 and all(k in "0123456789abcdef" for k in job)):
            raise ValueError("invalid job ID")
        f=index[t["board"]][rows[job]["lock"]["fixture"]["loads.json"]]
        if sha(root/job/"native"/"candidate.kicad_pcb")!=t["submitted_sha256"]:
            raise ValueError("candidate changed")
        tasks[job]=(root,out,f,t,levels)
    out.mkdir(exist_ok=True,parents=True)
    t=perf_counter()
    print(len(tasks),"matched jobs",flush=True)
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for count,r in enumerate(pool.map(run,tasks.values()),1):
            if "error" in r or not count%25:
                print(count,r.get("error","ok"),flush=True)
    summarize(scores,out,perf_counter()-t)


def sign(a,b):
    return (a[0]>b[1])-(b[0]>a[1])


def summarize(scores,out,elapsed):
    jobs={}
    pairs=set()
    cohorts=defaultdict(set)
    for row in scores["candidates"]:
        job=row["job"]
        if row["strict"] and "peec" in row["axes"].get("concentration_A_mm2",{}):
            jobs[job]=row
            cohorts[row["case"],row["seed"]].add(job)
    for group in cohorts.values():
        pairs.update(combinations(sorted(group),2))
    obs={k:read(out/(k+".json")) for k in jobs}
    effective={k:v for k,v in obs.items() if "error" not in v}
    refs={k:jobs[k]["axes"]["concentration_A_mm2"]["peec"] for k in jobs}
    def med(name,rows=effective):
        return statistics.median(r[name] for r in rows.values())
    result=dict(source=scores["manifest_sha256"],eligible=len(obs),measured=len(effective),
                warnings=sum(r["grid_warning"] for r in effective.values()),
                repeated=sum(bool(r["repeated"]) for r in effective.values()),
                pairs=len(pairs),elapsed=elapsed,median_cpu=med("cpu_s"),median_wall=med("wall_s"),
                max_worker_mib=max(r["worker_peak_mib"] for r in effective.values()))
    for axis in ("j","axial"):
        for i in range(len(next(iter(effective.values()))["readings"])):
            vals={k:[m[axis] for m in r["readings"][:i+1]] for k,r in effective.items()}
            dev=[v[-1]/refs[k]["median"]-1 for k,v in vals.items()]
            directions=Counter()
            for a,b in sorted(pairs):
                if not {a,b}<=vals.keys():
                    directions["unavailable"]+=1
                    continue
                x,y=refs[a],refs[b]
                expected=sign([x["low"],x["high"]],[y["low"],y["high"]])
                def edges(k):
                    if axis=="j" and i+1==len(effective[k]["readings"]):
                        return effective[k]["bounds"]
                    return min(vals[k]),max(vals[k])
                pred=sign(edges(a),edges(b))
                if i and (any(effective[k]["grid_warning"] for k in (a,b)) or
                          any(any(len({r["mesh"][n] for r in effective[k]["readings"][:i+1]})<2
                                  for n in effective[k]["readings"][0]["mesh"]) for k in (a,b))):
                    directions["unconfirmed"]+=1
                elif not expected:
                    directions["reference_overlap"]+=1
                elif not pred:
                    directions["screen_overlap"]+=1
                else:
                    directions["agree" if pred==expected else "reverse"]+=1
            v=result[axis+str(i)]=dict(median_signed=statistics.median(dev),median_absolute=statistics.median(map(abs,dev)),
                                       directions=directions)
            if i:
                v["median_relative_change"]=statistics.median(abs(y[-1]/y[-2]-1) for y in vals.values())
    print(json.dumps(result),flush=True)
    save(out/"summary.json",result)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("scores",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("fixtures",type=Path,nargs="+")
    p.add_argument("--workers",type=int,default=2)
    p.add_argument("--levels",type=float,nargs="+",default=[.5,.25,.125])
    a=p.parse_args()
    measure(a.scores,a.out,a.fixtures,workers=a.workers,levels=a.levels)
