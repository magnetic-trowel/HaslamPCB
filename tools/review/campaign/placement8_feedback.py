# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only pickup diagnostics on the ordinary placement panel.

Run with the pinned verifier on PYTHONPATH. Supply the installed 0.5.10
reviewer's Python. The reviewer reads only saved boards and explicit checks.
Use an independent output directory. The input campaigns remain immutable.

    python placement8_feedback.py MATCHED WIDTH FRESH_JOINT OUTPUT --wheel PYTHON

The two feedback receivers are fixture-specific diagnostics, never used to
choose a placement or recommendation. Geometry uses the supplied feedback
nets on the field observers and the last leg of each ordered bypass for
reference. No outcome threshold is used. Distinct alternatives on one
parent share both geometry and excitation and are not independent cases.
"""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
import sys


def read(p):
    return json.loads(Path(p).read_text())


def write(p,value):
    Path(p).write_text(json.dumps(value,allow_nan=False,sort_keys=True))


def sha(p):
    return sha256(Path(p).read_bytes()).hexdigest()


def request(drive):
    # Positive adjoint direction from the FB pin through each divider arm,
    # back through quiet ground to the controller, with ideal part closures.
    receivers = dict(lower=[["VSENSE","U1.4","R2.1"],["GND","R2.2","U1.6"]],
                     upper=[["VSENSE","U1.4","R1.2"],["+3.3V","R1.1","C3.2"],
                            ["GND","C3.1","U1.6"]])
    return dict(loops={n:dict(drive=drive,receiver=r) for n,r in receivers.items()})


def observe(matched,width,host,out):
    sys.path.insert(0,str((matched/"checker").resolve()))
    import cold8
    plan = read(matched/"plan.json")
    ind = host/"independent"
    check,match = read(ind/"checks.json"),read(ind/"matched.json")
    grade = read(width/"paired.json")
    if (match["failures"] or match["audit"]!=sha(ind/"checks.json")
            or check["plan"]!=sha(host/"driver"/"plan.json")
            or read(width/"selection.json")["source"]!=sha(matched/"plan.json")):
        raise ValueError("changed source population or missing grades")

    def control(folder):
        s = read(folder/"stats.json")
        if (s.get("error") or sha(folder/"board.kicad_pcb")!=s["refilled_sha256"]
                or s["status"]!=("done" if s["clean"] else "dc")):
            raise ValueError("incomplete control "+folder.name)
        return s

    records = {}
    for key,rec in sorted(match["records"].items()):
        name,seed = key.split("-")
        assignment = plan["rows"][key+"-ordinary"]
        joint = matched/"checks"/assignment["joint"]
        parent = control(joint)
        candidates = {"joint":joint}
        for label in ("selected","alternative"):
            trial = rec[label]
            if trial is None and check["records"][key][label] is None and label=="alternative":
                continue
            folder = ind/key/trial
            if (trial!=check["records"][key][label]
                    or sha(folder/"stats.json")!=check["records"][key]["rows"][trial]["verification_sha256"]):
                raise ValueError("different reviewed candidate")
            candidates["choice" if label=="selected" else label]=folder
        if key in grade:
            folder = width/"checks"/assignment["joint"]
            if sha(folder/"stats.json")!=grade[key]["width_stats_sha256"]:
                raise ValueError("different width candidate")
            candidates["width"]=folder
        for label in ("stock","auto","raw","local","refined"):
            folder = matched/"checks"/assignment[label]
            if folder not in candidates.values():
                candidates[label] = folder
        drive = read(matched/"data"/name/"checks.json")["loops"]["bypass"]["drive"]
        observations = [o for o in parent["excitation"]["0.32"]["observations"] if o["id"]=="pickup.peak"]
        victims = {n for o in observations for n in o["scope"]["to_nets"]}
        retained = {drive[-1][0]}
        sources = {n for o in observations for n in o["scope"]["from_nets"]} or {n for n,a,b in drive[:-1]}
        row = dict(victims=sorted(victims),reference=sorted(retained),sources=sorted(sources),candidates={})
        for label,folder in candidates.items():
            t = control(folder)
            if t["sources"]!=parent["sources"]:
                raise ValueError("different physics inputs")
            score = cold8.pair(t,parent)
            values = [cold8.observe(t["excitation"][str(p)],"pickup.peak") for p in cold8.FIELD] if t["clean"] else []
            row["candidates"][label] = dict(file=os.path.relpath(folder/"board.kicad_pcb",out),
                digest=t["refilled_sha256"],direction=score.get("worst_pickup.peak","unavailable"),
                pickup_V=[x[1] for x in values if x])
        records[key]=row
    write(out/"records.json",records)
    spec = request(read(matched/"data"/"buck5"/"checks.json")["loops"]["bypass"]["drive"])
    if (out/"checks.json").exists() and read(out/"checks.json")!=spec:
        raise ValueError("changed receiver")
    write(out/"checks.json",spec)


def geometry(s,net,row):
    import shapely as sh
    from haslam_review.review.trade import exposure
    m = exposure(s,[net])[net]
    face = defaultdict(float)
    for t in m["facing"]:
        face[t["net"]]+=t["mm2"]
    gaps = []
    parallel = 0.
    for layer,shapes in s._shapes.items():
        victim = [g for n,g,_ in shapes if n==net]
        sources = [g for n,g,_ in shapes if n in row["sources"]]
        if victim and sources:
            gaps.append(sh.union_all(victim).distance(sh.union_all(sources)))
    tracks = [t for t in s.board.tracks if t.net==net]
    for a in tracks:
        if a.mid or a.start==a.end:
            continue
        length = math.dist(a.start,a.end)
        u = tuple((x-y)/length for x,y in zip(a.end,a.start))
        for b in s.board.tracks:
            if b.net not in row["sources"] or b.layer!=a.layer or b.mid:
                continue
            dx,dy = (x-y for x,y in zip(b.end,b.start))
            if abs(u[0]*dy-u[1]*dx)>1e-9:
                continue
            lo,hi = sorted(sum(q*(x-y) for q,x,y in zip(u,p,a.start)) for p in (b.start,b.end))
            parallel+=max(0.,min(length,hi)-max(0.,lo))
    return dict(face_mm2=dict(face),source_gap_mm=min(gaps,default=None),
                reference_fraction=sum(face.get(n,0.) for n in row["reference"])/m["area_mm2"],
                projected_parallel_mm=parallel,track_chords_mm=sum(math.dist(t.start,t.end) for t in tracks))


def measure():
    from importlib.metadata import version
    from haslam_review.review.dc import Snapshot
    from haslam_review.review.summary import digest
    if version("haslam-review")!="0.5.10":
        raise ValueError("use the frozen reviewer")
    views,receivers = {},{}
    checks = digest(read("checks.json"))
    for key,row in read("records.json").items():
        for label,r in row["candidates"].items():
            if r["direction"]=="unavailable":
                continue
            path = Path(r["file"])
            if sha(path)!=r["digest"]:
                raise ValueError("board changed")
            snapshot = Snapshot(path)
            views[key,label] = {n:geometry(snapshot,n,row) for n in row["victims"]}
            if not key.startswith("buck5-") or label not in ("joint","choice","alternative","width"):
                continue
            parts = {f.ref:f.value.removesuffix("Ω") for f in snapshot.board.footprints}
            if parts["R1"]!="10k" or parts["R2"]!="5.9k":
                raise ValueError("different divider")
            for pitch,suffix in ((".5",""),(".6","-common")):
                report = Path(f"{key}-{label}{suffix}.json")
                if not report.exists():
                    cmd = [sys.executable,"-I","-B","-m","haslam_review.review",path,
                           "--checks","checks.json","--pitch",pitch,"--refine"]
                    write(report,json.loads(subprocess.check_output(cmd)))
                result = read(report)
                loops = result["checks"]["loops"]
                if (result["board_sha256"]!=r["digest"] or result["checks_sha256"]!=checks
                        or loops["lower"]["pitch_mm"]!=float(pitch)):
                    raise ValueError("stale receiver report")
                if suffix:
                    a,b = loops["lower"],loops["upper"]
                    for loop in (a,b):
                        fine = loop["refinement"]
                        if (loop.get("unverified_links") or fine.get("error") or fine["unrefined_legs"]
                                or fine["pitch_mm"]!=float(pitch)/2):
                            raise ValueError("incomplete receiver refinement")
                    # Exploratory superposition with C3 treated as an ideal AC short.
                    # The signed transfer remains available for inspection even when
                    # an arm changed polarity and no ordering may be drawn.
                    lo = [a["mutual_nH"],a["refinement"]["mutual_nH"]]
                    hi = [b["mutual_nH"],b["refinement"]["mutual_nH"]]
                    reversals = {n:v["refinement"]["sign_reversal"] for n,v in loops.items()}
                    receivers[key+"/"+label]=dict(lower_nH=lo,upper_nH=hi,reversals=reversals,
                        ideal_combined_nH=[(10*x+5.9*y)/15.9 for x,y in zip(lo,hi)],
                        shared_ohm=[v["shared_ohm"] for v in (a,a["refinement"])],
                        return_ohm=[v["receiver"]["legs"][-1]["resistance_ohm"] for v in (a,a["refinement"])])
    write("views.json",{k+"/"+v:d for (k,v),d in views.items()})
    write("receivers.json",receivers)


def compare(out):
    records,views = read(out/"records.json"),read(out/"views.json")
    changes = {}
    counts = defaultdict(lambda:defaultdict(Counter))
    for id,b in views.items():
        key,label = id.split("/")
        if label=="joint":
            continue
        a = views[key+"/joint"]
        row = records[key]
        direction = row["candidates"][label]["direction"]
        changed = []
        for n,v in b.items():
            old = a[n]
            for face,area in v["face_mm2"].items():
                if face in row["reference"]:
                    continue
                if old["face_mm2"].get(face,0.)==0. and area>0.:
                    changed.append("new_nonreference")
                    if face in row["sources"]:
                        changed.append("new_source")
            for metric,smaller in (("source_gap_mm",True),("reference_fraction",True),
                                   ("projected_parallel_mm",False),("track_chords_mm",False)):
                before,after = old[metric],v[metric]
                if (before is not None and after is not None and not math.isclose(before,after,abs_tol=1e-10)
                        and (after<before)==smaller):
                    changed.append(metric)
        changes[id]=dict(direction=direction,alerts=sorted(set(changed)))
        cohort = "review" if label in ("choice","alternative") else "width" if label=="width" else "other"
        for group in (cohort,"all"):
            for name in ["total",*set(changed)]:
                counts[group][name][direction]+=1
    candidates = [v["digest"] for r in records.values() for k,v in r["candidates"].items() if k!="joint"]
    write(out/"screen.json",dict(changes=changes,counts=counts,total=len(candidates),
          distinct=len(set(candidates)),eligible_boards=Counter(k.split("-")[0] for k in changes),
          eligible_parents=len({k.split("/")[0] for k in changes})))
    print(json.dumps(counts,indent=1))


if __name__=="__main__":
    if sys.argv[1:]==["measure"]:
        measure()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        for name in ("matched","width","host","output"):
            parser.add_argument(name,type=Path)
        parser.add_argument("--wheel",required=True)
        args = parser.parse_args()
        if any(args.output.resolve().is_relative_to(d.resolve()) for d in (args.matched,args.width,args.host)):
            parser.error("use an independent output directory")
        args.output.mkdir(parents=True,exist_ok=True)
        observe(args.matched,args.width,args.host,args.output)
        subprocess.run([args.wheel,"-I","-B",Path(__file__).resolve(),"measure"],cwd=args.output,check=True)
        compare(args.output)
