# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Offline cross-check from individual receipts. No Haslam imports or CSV input."""
import csv
import json
import math
import sys
from itertools import combinations
from pathlib import Path
from statistics import median


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def frontier(points):
    # Sweep the first axis. Keep equal points under every distinct identity.
    result={}
    for key in sorted(points,key=points.get):
        x,y,z=points[key]
        if all(p==(x,y,z) or p[1]>y or p[2]>z for p in result.values()):
            result[key]=(x,y,z)
    return result


def validate_gate(points,stage):
    """Check every reported rejection against its actual finer-mesh witness."""
    keep=set(stage["retained"])
    if not keep<=points.keys() or points.keys()-keep!=stage["witnesses"].keys():
        raise ValueError("unaccounted or foreign layout")
    for key,competitors in stage["witnesses"].items():
        if not competitors or any(j==key or j not in points for j in competitors):
            raise ValueError("bad witness "+key)
        if not any(points[j]!=points[key] and all(a<=b for a,b in zip(points[j],points[key]))
                   for j in competitors):
            raise ValueError("unverified elimination "+key)


def refinement(folder,matched,challenge,axes):
    """Challenge only members with an extra solve. Do not impute the others."""
    report={}
    for board,pts in matched.items():
        extra={}
        for key in pts:
            f=folder/(key+".holdout.json")
            if f.exists():
                sample=read(f)
                v=tuple(sample["values"][a] for a in axes)
                if sample["pitch"]!=.10 or not all(math.isfinite(x) and x>=0 for x in v):
                    raise ValueError(key)
                extra[key]=v
        if not extra:
            continue
        fine=frontier(extra)
        stage=challenge[board]["matched"]
        report[board]=dict(sample=sorted(extra),front_010=sorted(fine),
                           front_014=sorted(frontier({k:pts[k] for k in extra})),
                           absent_from_gate=sorted(set(fine)-set(stage["retained"])))
        tested={}
        for key,competitors in stage["witnesses"].items():
            if key in extra and all(j in extra for j in competitors):
                tested[key]=[j for j in competitors if extra[j]!=extra[key] and
                             all(a<=b for a,b in zip(extra[j],extra[key]))]
        report[board].update(witnesses_010=tested,
                             untested=sorted(set(stage["witnesses"])-tested.keys()),
                             vectors_014_checked=len({pts[k] for k in stage["fine"] if k in extra}))
        # Compare every same-host pair at the same refinement level.
        # A direction that flips even once is unsafe as a universal rule.
        levels={k:read(folder/(k+".probe.json"))["values"] for k in extra}
        for i,a in enumerate(axes):
            deltas=[abs(extra[k][i]-pts[k][i]) for k in extra]
            signs_by_pair=[]
            for j,k in combinations(extra,2):
                rows=[levels[t][a]+[extra[t][i]] for t in (j,k)]
                signs_by_pair.append({(x>y)-(x<y) for x,y in zip(*rows)})
            signs=[(pts[j][i]-pts[k][i])*(extra[j][i]-extra[k][i]) for j,k in combinations(extra,2)]
            report[board][a]=dict(agree=sum(x>0 for x in signs),reverse=sum(x<0 for x in signs),
                                  tied=signs.count(0),max_abs_step=max(deltas),
                                  all_five_agree=sum(len(t)==1 and 0 not in t for t in signs_by_pair),
                                  ever_reverse=sum({1,-1}<=t for t in signs_by_pair))
    return report


def export_checks(folder,matched,challenge,report,axes):
    """Keep post-selection evidence separate from the original nominations."""
    with (folder/"matched.csv").open("w",newline="",encoding="utf8") as f:
        writer=csv.writer(f)
        writer.writerow(("board","layout","retained","front_014","loss_mW_014","L_nH_014",
                         "pickup_mV_014","phase_min_mV_014","phase_max_mV_014",
                         "front_010_in_subset","loss_mW_010","L_nH_010","pickup_mV_010"))
        for board,points in sorted(matched.items()):
            stage=challenge[board]["matched"]
            subset=report.get(board,{})
            for key,(loss,loop,peak) in sorted(points.items()):
                phase=["",""]
                path=folder/(key+".phase.json")
                if path.exists():
                    readings=read(path)["phases"].get("board",{}).get("peak_V",[])
                    if readings:
                        if readings[0]!=peak or len(readings)!=4:
                            raise ValueError("inconsistent phase probe "+key)
                        phase=[min(readings)*1000,max(readings)*1000]
                post=[""]*4
                if key in subset.get("sample",[]):
                    sample=read(folder/(key+".holdout.json"))["values"]
                    x,y,z=(sample[a] for a in axes)
                    post=[key in subset["front_010"],x*1000,y,z*1000]
                writer.writerow((board,key,key in stage["retained"],key in stage["fine"],
                                 loss*1000,loop,peak*1000,*phase,*post))


def replay(folder,receipts):
    meta=read(folder/"results.json")
    challenge=read(folder/"challenge.json")
    axes=("loss.copper","loop_nH","pickup.peak")
    full,matched={},{}
    stats={}
    for arm in ("m19","m20"):
        ok=wall=complete=0
        times=[]
        ladder=[]
        first={}
        count=0
        meta_arm=meta["totals"][arm+"-all"]
        for board in meta["boards"]:
            for seed in meta["seeds"]:
                name=f"{arm}-{board}-{seed}"
                run=read(receipts/(name+".run.json"))
                peer=read(receipts/(("m19" if arm=="m20" else "m20")+f"-{board}-{seed}.run.json"))
                if (peer["inputs"],peer["parent"])!=(run["inputs"],run["parent"]):
                    raise ValueError(name)
                if (run["arm"],run["board"],run["seed"])!=(arm,board,seed):
                    raise ValueError("wrong receipt "+name)
                slots=run["slots"]
                count+=len(slots)
                if not slots or len({s["tag"] for s in slots})!=len(slots):
                    raise ValueError("missing or repeated tag "+name)
                for metric in ("cpu","wall"):
                    stamp=[0]+[s[metric] for s in slots]
                    if not (math.isfinite(run[metric]) and stamp[-1]<=run[metric] and
                            all(x<y for x,y in zip(stamp,stamp[1:]))):
                        raise ValueError("invalid cumulative "+metric+" "+name)
                times.append(run["cpu"])
                valid=[]
                for s in run["slots"]:
                    key=name+"-"+s["tag"]
                    c=read(folder/(key+".check.json"))
                    feasible=not c["errors"] and not c["opens"] and c["mechanical"] and c["retained"]
                    if c["tag"]!=s["tag"] or bool(feasible)!=c["eligible"]:
                        raise ValueError("inconsistent check "+key)
                    if not feasible:
                        continue
                    if not c["witness"] or not c["eligible"]:
                        raise ValueError(key)
                    valid.append(s)
                    probe=read(folder/(key+".probe.json"))
                    v=probe["values"]
                    if (probe["pitches"]!=[.32,.24,.18,.14] or
                            any(len(v[a])!=4 or not all(math.isfinite(x) and x>=0 for x in v[a])
                                for a in axes)):
                        raise ValueError("bad mesh ladder "+key)
                    p=tuple(v[a][3] for a in axes)
                    if not all(math.isfinite(n) and n>=0 for n in p):
                        raise ValueError(key)
                    full.setdefault(board,{})[key]=p
                    if s["cpu"]<=peer["cpu"]:
                        matched.setdefault(board,{})[key]=p
                    ladder.append(v)
                if valid:
                    first[name]=valid[0]["cpu"]
                complete+=bool(valid)
                ok+=any(s["cpu"]<=peer["cpu"] for s in valid)
                wall+=any(s["wall"]<=peer["wall"] for s in valid)
        stats[arm]=dict(cpu_matched=ok,wall_matched=wall,searches_ok=complete,eligible=len(ladder))
        if any(meta["totals"][arm+"-all"][k]!=v for k,v in stats[arm].items()):
            raise ValueError("yield mismatch")
        fixed={t:sum(x<=float(t) for x in first.values()) for t in meta_arm["fixed_cpu"]}
        if (fixed!=meta_arm["fixed_cpu"] or not math.isclose(math.fsum(times),meta_arm["cpu"]) or
                meta_arm["slots"]!=count):
            raise ValueError("budget mismatch")
        stats[arm].update(cpu_total=math.fsum(times),median_cpu=median(times),fixed_cpu=fixed)
        for a in axes:
            values=[v[a] for v in ladder]
            def held(t):
                d=max(abs(t[1]-t[0]),abs(t[2]-t[1]))
                return min(t[:3])-d<=t[3]<=max(t[:3])+d
            relative=[abs(t[3]-t[2])/t[3] for t in values if t[3]]
            stats[arm][a]=dict(held=sum(map(held,values)),
                               final_relative_step=median(relative) if relative else None)
    for label,boards in (("full",full),("matched",matched)):
        stats[label]={}
        for board,pts in boards.items():
            expected=challenge[board][label]
            validate_gate(pts,expected)
            front=frontier(pts)
            if set(front)!=set(expected["fine"]) or set(front)-set(expected["retained"]):
                raise ValueError("front mismatch "+board)
            stats[label][board]=dict(points=len(pts),distinct=len(set(pts.values())),
                frontier=len(front),vectors=len(set(front.values())),
                **{a:len({p for k,p in front.items() if k.startswith(a)}) for a in ("m19","m20")})
    stats["post_selection"]=refinement(folder,matched,challenge,axes)
    export_checks(folder,matched,challenge,stats["post_selection"],axes)
    (folder/"replay.json").write_text(json.dumps(stats,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    replay(*map(Path,sys.argv[1:]))
