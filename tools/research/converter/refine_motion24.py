# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit, resume or summarize motion24.py matched trials without modifying parents."""
import argparse
from collections import Counter, defaultdict
from contextlib import contextmanager
import json
import math
import os
from pathlib import Path
import shutil
import tempfile
import time

from audit_delivery27 import coverage, digest, drc_clean, frontier, read, require

OPERATORS=("placement","vias","copper","return_access")
DC="loss.copper"


def physical_loops(row):
    mapping=row.get("physical_loops")
    if mapping is None:
        return row["selected"]
    require(set(mapping)==set(row["selected"]) and all(mapping.values()),"lost physical loop")
    return [leg for ids in mapping.values() for leg in ids]


def evidence(root):
    """Map labels by output digest. Parent directory names vary across cases."""
    costs=read(root/"costs.json")
    require(set(costs)=={"incumbent",*OPERATORS} and costs["incumbent"]["status"]=="verified",
            "incomplete operator panel")
    records={v["output"]:name for name,v in costs.items() if v["status"]=="verified"}
    require(len(records)==sum(v["status"]=="verified" for v in costs.values()),"duplicate edited output")
    rows={}
    for path in sorted(root.glob("*/fitness.json")):
        row=read(path)
        require(row["tag"]==path.parent.name,"wrong trial folder")
        output=digest(path.parent/"out.kicad_pcb")
        require(output in records and output==row["output"],"changed board")
        name=records[output]
        trial=costs[name]
        require(name not in rows and row["retained"] and row["mechanical"]["clear"] and
                trial["retained"] and not any(x[k] for x in (trial,row) for k in ("errors","opens"))
                and trial["axes"]==row["axes"] and row["selected"],"failed or stale motion screen")
        if name!="incumbent":
            require(row["parent_sha"]==costs["incumbent"]["output"],"wrong motion parent")
        coverage(row["coverage"],physical_loops(row))
        for cell,filename in row["selected"].items():
            require(Path(filename).name==filename and
                    read(path.parent/"offers"/filename)["source"]["cell"]==cell,"wrong retained candidate")
        require(digest(path.parent/"independent/out.kicad_pcb")==output,"wrong DRC subject")
        drc_clean(read(path.parent/"independent/drc.json"))
        rows[name]=row
    require(rows.keys()==set(records.values()),"missing verified candidate")
    return costs,rows


def bindings(folder,rows):
    names=["costs.json","in.kicad_pcb","plane.kicad_pcb","dispatch.json","components.json","power-model.json"]
    paths=[folder/k for k in names]
    for row in rows.values():
        local=folder/row["tag"]
        paths.extend(local/name for name in ("fitness.json","member.json","independent/drc.json","independent/out.kicad_pcb"))
        paths.extend(local.glob("out.*"))
        paths.extend(local/"offers"/name for name in row["selected"].values())
    return {p.relative_to(folder).as_posix():digest(p) for p in paths if p.is_file()}


def validate_copy(source,target):
    costs,rows=evidence(source)
    require(evidence(target)==(costs,rows) and bindings(source,rows)==bindings(target,rows),
            "changed trial input, start a new output directory")
    return costs,rows


@contextmanager
def writer(destination):
    """Single Linux writer. Also guard the original one-off refinement driver."""
    import fcntl
    destination.mkdir(parents=True,exist_ok=True)
    fd=os.open(destination,os.O_RDONLY)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        for proc in Path("/proc").glob("[0-9]*"):
            try:
                args=(proc/"cmdline").read_bytes().split(b"\0")
                if any(a.split(b"/")[-1]==b"refine.py" for a in args):
                    require((proc/"cwd"/"matched").resolve()!=destination,"legacy refinement still running")
            except (FileNotFoundError,ProcessLookupError,PermissionError):
                continue
        yield
    finally:
        os.close(fd)


def prepare(source,target):
    """Publish a complete copy before any solves. Preserve interrupted work."""
    if not target.exists():
        evidence(source)
        with tempfile.TemporaryDirectory(dir=target.parent) as stage:
            tmp=Path(stage)/"copy"
            shutil.copytree(source,tmp)
            validate_copy(source,tmp)
            tmp.rename(target)
    return validate_copy(source,target)


def point_front(scores):
    require(scores and len({frozenset(v) for v in scores.values()})==1,"incomparable axes")
    require(all(v and all(math.isfinite(x) for x in v.values()) for v in scores.values()),"invalid score")
    def dominates(a,b):
        return all(a[k]<=b[k] for k in a) and any(a[k]<b[k] for k in a)
    return sorted(name for name,b in scores.items() if not any(dominates(a,b) for a in scores.values()))



def slice_front(scores):
    """Diagnostic projection only. Do not change the delivery axes."""
    keys=(DC,"pickup.peak","loop_nH")
    if not all(set(keys)<=v.keys() for v in scores.values()):
        return None
    return point_front({tag:{k:v[k] for k in keys} for tag,v in scores.items()})


def baseline(costs,rows):
    scores={name:r["axes"] for name,r in rows.items()}
    moves={}
    for name in OPERATORS:
        run=costs[name]
        event=dict(status=run["status"],cpu_s=run["cpu_s"])
        if name in rows:
            proposal=(rows[name].get("local") or {}).get("proposal") or {}
            move=proposal.get("move") or {}
            shift=move.get("shift")
            if shift:
                event["shift_um"]=1e3*math.hypot(*shift)
            if "score_gain" in move:
                event["proposal_gain"]=move["score_gain"]
            event.update(actual=run["operator"],delta_W=scores[name][DC]-scores["incumbent"][DC])
        moves[name]=event
    return dict(moves=moves,front=point_front(scores),projected=slice_front(scores))

def directions(coarse, fine, child, parent, reliable):
    def sign(x):
        return int(x>0)-int(x<0)
    relation=("lower" if child[1]<parent[0] else "higher" if parent[1]<child[0] else "overlap")
    if coarse==0 or fine==0:
        direction="both_tied" if coarse==fine else "screen_tied" if coarse==0 else "fine_tied"
    else:
        direction="agree" if sign(coarse)==sign(fine) else "reversed"
    return dict(screen=coarse,fine=fine,direction=direction,interval=relation,reliable=reliable,
                delta_bounds=[child[0]-parent[1],child[1]-parent[0]])


def shifted_escapes(pop,tag):
    """Identify which pre-shift envelopes failed the diagonal challenge."""
    if tag not in pop["shifted"]:
        return []
    samples=pop["samples"][tag]+[pop["refined"][tag],pop["confirmed"][tag]]
    monitored=pop.get("monitored_axes",(DC,"pickup.peak","loop_nH"))
    missed=[]
    for key,value in pop["shifted"][tag]["values"].items():
        rows=samples if key in monitored else samples[-2:]
        endpoints=[b[key]+sign*abs(b[key]-a[key]) for a,b in zip(rows,rows[1:]) for sign in (-1,1)]
        if not min(endpoints)<=value<=max(endpoints):
            missed.append(key)
    return sorted(missed)


def analyze(costs,rows,pop):
    tags={name:r["tag"] for name,r in rows.items()}
    labels={tag:name for name,tag in tags.items()}
    require(pop.get("clean") and set(labels)==pop["coverage"].keys()==pop["assurance"]["members"].keys(),
            "missing refinement")
    certified=frontier(pop,set(labels))
    score={name:r["axes"] for name,r in rows.items()}
    screen=point_front(score)
    grids={".32":{}, ".24":{}, ".18":{}, ".14":{}}
    for name,tag in tags.items():
        proof=pop["assurance"]["members"][tag]
        require(proof["output"]==rows[name]["output"] and proof["retained"],"wrong refined board")
        levels=pop["coverage"][tag]
        require(sorted(levels)==proof["verification_levels"],"inconsistent mesh ledger")
        for receipt in levels.values():
            coverage(receipt,physical_loops(rows[name]))
        grids[".32"][name],grids[".24"][name]=pop["samples"][tag]
        for pitch,key in ((".18","refined"),(".14","confirmed")):
            if tag in pop[key]:
                grids[pitch][name]=pop[key][tag]
        require(all("0"+pitch in levels for pitch,g in grids.items() if name in g),"unaudited mesh")
    common={k:g for k,g in grids.items() if g.keys()==tags.keys()}
    pitch=next(reversed(common))
    fine=common[pitch]
    point=point_front(fine)
    robust=sorted(labels[t] for t in certified)
    parent="incumbent"
    out={}
    for name,tag in tags.items():
        if name==parent:
            continue
        keys=score[name].keys()
        require(keys==fine[name].keys(),"refinement changed axes")
        reliable=all(t in pop["confirmed"] and t not in pop["unstable"] for t in (tag,tags[parent]))
        axes={}
        for k in sorted(keys):
            value=directions(score[name][k]-score[parent][k],fine[name][k]-fine[parent][k],
                             pop["bounds"][tag][k],pop["bounds"][tags[parent]][k],reliable)
            value["matched_deltas"]={p:g[name][k]-g[parent][k] for p,g in common.items()}
            if all(t in pop["shifted"] for t in (tag,tags[parent])):
                def diagonal(t):
                    return pop["shifted"][t]["values"][k]
                value["matched_deltas"][".14 diagonal"]=diagonal(tag)-diagonal(tags[parent])
            if k=="pickup.peak" and all(t in pop["phase_checks"] for t in (tag,tags[parent])):
                for j,axis in enumerate(("x","y","diagonal"),start=1):
                    value["matched_deltas"][".14 "+axis]=(pop["phase_checks"][tag]["peak_V"][j]-
                                                           pop["phase_checks"][tags[parent]]["peak_V"][j])
            value["marginal"]=max(0.,min(g[k] for n,g in fine.items() if n!=name)-fine[name][k])
            axes[k]=value
        out[name]=dict(actual=costs[name]["operator"],cpu_s=costs[name]["cpu_s"],axes=axes,
                       unique_best=[k for k,v in axes.items() if v["marginal"]>0])
    projection=slice_front(fine)
    screened=slice_front(score)
    return dict(projected=projection,projected_screen=screened,
                lost_on_projection=sorted(set(projection or [])-set(screened or [])),
                pitch_mm=float(pitch),screen=screen,point=point,retained=robust,
                monitored_axes=pop.get("monitored_axes",[DC,"pickup.peak","loop_nH"]),
                shifted_escapes={n:shifted_escapes(pop,t) for n,t in tags.items()},
                unstable=sorted(labels[t] for t in pop["unstable"]),
                representative=labels[pop["representative"]],edits=out,dc_W={n:g[DC] for n,g in fine.items()},
                missed_by_screen=sorted(set(point)-set(screen)),lost=sorted(set(point)-set(robust)),
                costs={k:{x:v[x] for x in ("status","cpu_s")} for k,v in costs.items()},
                checks={n:sorted(pop["coverage"][t]) for n,t in tags.items()})


def summarize(hosts):
    totals=Counter()
    operators={}
    for h in hosts.values():
        for group in ("point","screen","retained","unstable","missed_by_screen","lost","projected","projected_screen","lost_on_projection"):
            totals[group]+=len(h[group] or [])
        totals["verified"]+=len(h["dc_W"])
    for name in OPERATORS:
        edits=[h["edits"][name] for h in hosts.values() if name in h["edits"]]
        counts=defaultdict(Counter)
        for e in edits:
            for k,v in e["axes"].items():
                c=counts[k]
                c[v["direction"]]+=1
                c["lower"]+=v["fine"]<0
                c["higher"]+=v["fine"]>0
                c["diagonal"]+=".14 diagonal" in v["matched_deltas"]
                c["unique_best"]+=v["marginal"]>0
                c["lower_interval"]+=v["interval"]=="lower"
                c["lower_stable"]+=v["interval"]=="lower" and v["reliable"]
                c["consistent_lower"]+=all(d<0 for d in v["matched_deltas"].values())
        operators[name]=dict(count=len(edits),cpu_s=sum(h["costs"][name]["cpu_s"] for h in hosts.values()),
                             contributions=sum(bool(e["unique_best"]) for e in edits),axes=counts)
    return dict(totals=totals,operators=operators)


def campaign(source,destination,*,resume=False):
    from contextlib import nullcontext
    source,destination=Path(source).resolve(),Path(destination).resolve()
    require(source!=destination and source not in destination.parents,"require separate output tree")
    paths=sorted(source.glob("*/costs.json"))
    require(paths,"no motion trials")
    hosts={}
    pending=[]
    original={}
    with (writer(destination) if resume else nullcontext()):
        for f in paths:
            src=f.parent
            original[src.name]=baseline(*evidence(src))
            target=destination/src.name
            result=target/"promotion.json"
            if not result.is_file():
                if not resume:
                    pending.append(src.name)
                    continue
                _,rows=prepare(src,target)
                from haslam.stage import promotion
                start=time.monotonic()
                print("refining",src.name,len(rows),flush=True)
                promotion.certify(target,list(rows.values()))
                print("seconds",time.monotonic()-start,flush=True)
            costs,rows=validate_copy(src,target)
            hosts[src.name]=analyze(costs,rows,read(result))
    return dict(completed=len(hosts),pending=pending,hosts=hosts,baseline=original,summary=summarize(hosts))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trials",type=Path)
    parser.add_argument("matched",type=Path)
    parser.add_argument("--resume",action="store_true",help="solve incomplete board groups sequentially")
    parser.add_argument("--out",type=Path)
    args=parser.parse_args()
    result=campaign(args.trials,args.matched,resume=args.resume)
    if args.out:
        if any(p.resolve() in args.out.resolve().parents for p in (args.trials,args.matched)):
            parser.error("keep output summaries outside the trial and refinement trees")
        args.out.write_text(json.dumps(result,allow_nan=False,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k not in ("hosts","baseline")},indent=2,allow_nan=False))


if __name__=="__main__":
    main()
