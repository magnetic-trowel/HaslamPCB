# SPDX-License-Identifier: GPL-3.0-or-later
"""Public digest-only accounting on a private R21 work directory."""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
import shapely as sh

from haslam.review.dc import Snapshot
import run18
from run18 import base,draft,read,sha
from run15 import posed
from runstats15 import models
import run20,run21,treatment21


def pose_id(pose):
    value={k:[float(x),float(y),float(angle)%360] for k,(x,y,angle) in pose.items()}
    return sha256(json.dumps(value,allow_nan=False,sort_keys=True).encode()).hexdigest()


def route_info(path):
    """Omit the host's sentinel for a rejected no-plane hypothesis only."""
    def unique(pairs):
        if len(dict(pairs))!=len(pairs):
            raise ValueError("duplicate routing field")
        return dict(pairs)
    r=json.loads(path.read_bytes(),object_pairs_hook=unique)
    scores=(r.get("ref_planes") or {}).get("choice",{}).get("score",{})
    excluded=scores.pop("none",[])
    sentinels=sum(isinstance(x,float) and not math.isfinite(x) for x in excluded)
    json.dumps(r,allow_nan=False)
    return r,sentinels


def tracks(path):
    return Counter((t.net,t.layer,t.width,*sorted((tuple(t.start),tuple(t.end))))
                   for t in Snapshot(path).board.tracks)


def coverage(original,final):
    """Count unchanged segments, exact centerline union and geometric overlap separately."""
    length=covered=coincident=0.
    for n,l,w,a,b in original.elements():
        line=sh.LineString([a,b])
        conductors=[(u,sh.LineString([p,q])) for net,layer,u,p,q in final
                    if n==net and l==layer and u>=w]
        length+=line.length
        coincident+=line.intersection(sh.union_all([g for u,g in conductors])).length
        covered+=line.intersection(sh.union_all([g.buffer(u/2) for u,g in conductors])).length
    return dict(retained_segments=sum((original&final).values()),staged_mm=length,
                coincident_mm=coincident,centerline_in_copper_mm=covered)


def rows(root,gates,digest):
    run18.SEEDS=run21.SEEDS
    run18.CONTROL=run21.CONTROL
    run18.setup()
    panel=base.inputs(root)
    bound=read(root/"drafts.json")
    run18.draft.validate(root,panel)
    treatment21.validate(root,panel,digest)
    coaches=read(root/"capacity2/inputs.json")
    with gates.open() as f:
        native=list(csv.DictReader(f))
    gates={(r["board"]+"-"+r["seed"],r["arm"]):r for r in native}
    if len(gates)!=len(native):
        raise ValueError("duplicate gate")
    sessions=models(root)
    calls={(m["key"],m["kind"]):m for m in sessions}
    if set(calls)!={(k,s) for k in panel for s in ("common","retry","capacity2")}:
        raise ValueError("missing author receipts")
    if len(calls)!=len(sessions):
        raise ValueError("repeated author task")
    for key,job in sorted(panel.items()):
        folder=root/"runs"/key
        prior={}
        fit=folder/"fit"/"decision.json"
        fit_pose=read(fit)["place"] if fit.is_file() else None
        binding=bound[key]
        for slot in base.ORDER:
            sub=folder/slot
            source="common" if slot in run18.FIRST else slot if slot!="hybrid" else None
            m=calls[key,source] if source else {}
            review=slot=="capacity2"
            feedback=(read(root/"capacity2/jobs"/key/"previous.json").get("physics_review")
                      if review else None)
            event=dict(case=key,board=job["board"],seed=job["seed"],slot=slot,
                       source=source,model_s=m.get("summed_s",0),
                       input_tokens=m.get("input_tokens",0),cached_input=m.get("cached",0),
                       output_tokens=m.get("output_tokens",0),model_failed=m.get("failed",False),
                       request_sha256=m.get("request_sha256"),response_sha256=m.get("response_sha256"),
                       coach_exposed=feedback is not None,coach_sha256=digest if review else None,
                       coach_s=coaches[key]["coach_s"] if review else None,
                       measurement_available="measured.json" in binding["files"],
                       draft_sha256=binding["sha256"] if slot in run18.SECOND else None)
            skip=sub.with_suffix(".skip")
            if skip.exists():
                why=read(skip)["status"]
                if why=="no measured fit loss":
                    if slot!="hybrid" or draft.base(root,key,job)[1]:
                        raise ValueError("invalid missing-loss skip")
                elif why!="missing drawing" or not source or posed(root/source,key,job) is not None:
                    raise ValueError("invalid missing-response skip")
                if (sub/"result.json").exists() or (key,slot) in gates:
                    raise ValueError("ambiguous skip")
                yield dict(event,status=why,result_sha256=sha(skip),local_s=0,attempted=False)
                continue
            r=read(sub/"result.json")
            receipt=sha(sub/"result.json")
            if (r["seed"]!=job["seed"] or r["start_sha256"]!=job["pcb"] or not r["source_intact"]
                or r["budget_s"]!=210 or r["rounds"]!=2 or r["pitch"]!=.5):
                raise ValueError("changed source or policy")
            actual=r.get("sha256")
            gate=gates.pop((key,slot),None)
            if bool(gate)!=bool(actual) or actual and (sha(sub/"board.kicad_pcb")!=actual or
                    gate["sha256"]!=actual or gate["strict"] not in ("True","False")):
                raise ValueError("unbound independent gate "+key+" "+slot)
            requested=read(sub.with_suffix(".json"))["requested"]
            author=posed(root/source,key,job) if source else fit_pose
            if requested!=(author or {}):
                raise ValueError("changed requested drawing")
            decision=read(sub/"decision.json") if (sub/"decision.json").exists() else {}
            delivered=decision.get("place")
            planned=slot in ("fit","capacity","hybrid")
            if decision and not planned and delivered!=requested:
                raise ValueError("literal drawing changed")
            if planned and decision:
                planner=run21.CONTROL if slot!="capacity" else digest
                if r.get("planner_sha256")!=planner:
                    raise ValueError("unexpected planner")
                req=read(sub/"request.json")
                plan=read(sub/"plan.json")
                if req["requested"]!=requested or req["limit"]!=5 or not req["route_trials"]:
                    raise ValueError("changed search")
                if slot=="hybrid":
                    if req["evolve"]!=run20.pressure(root,key,job,slot):
                        raise ValueError("changed evolution pressure")
                    wanted=plan["exit_plan"]["evolved"]
                else:
                    if not req["author_first"]:
                        raise ValueError("changed policy")
                    wanted=plan["exit_plan"]["route_order"][0]
                if wanted!=decision["id"]:
                    raise ValueError("selected wrong alternative")
            if delivered and fit_pose and set(delivered)!=set(fit_pose):
                raise ValueError("movable rows mismatch")
            shared=r.get("shared_trial_sha256")
            owner=slot
            if shared:
                owner,saved=prior[shared]
                if actual!=saved or owner=="capacity":
                    raise ValueError("changed shared physical result")
            prior[receipt]=(owner,actual)
            artwork=sub/("prewired.kicad_pcb" if "reservation" in r else "placed.kicad_pcb")
            route,nonfinite=route_info(sub/"route.json") if (sub/"route.json").exists() else (None,0)
            if route and sha(artwork)!=sha(Path(route["input"])):
                raise ValueError("different native input")
            if slot=="capacity" and (sub/"lanes.json").exists():
                lanes=read(sub/"lanes.json")
                paths=decision["trial_paths"]
                if (lanes["inputs"]["spec"]!={"trial_paths":paths} or
                        lanes["board_sha256"]!=sha(sub/"placed.kicad_pcb")):
                    raise ValueError("changed staged trial paths")
                event.update(forecast_paths=len(paths),eligible_paths=len(lanes["reservations"]))
                if "reservation" in r:
                    fresh=tracks(artwork)
                    if (sha(artwork)!=r["reservation"]["board_sha256"] or
                            sum(fresh.values())!=r["reservation"]["segments"]):
                        raise ValueError("different prewire or segments")
                    event["staged_segments"]=sum(fresh.values())
                    if actual:
                        event.update(coverage(fresh,tracks(sub/"board.kicad_pcb")))
            if route:
                plane=route.get("ref_planes") or {}
                engine=route.get("router") or {}
                stats=engine.get("report") or {}
                event.update(router_state=stats.get("final_state"),router_rc=engine.get("rc"),
                             process_killed=engine.get("timed_out"),router_cpu_s=stats.get("cpu_s"),
                             router_peak_MB=stats.get("peak_mb"),router_timeout_s=stats.get("job_timeout_s"),
                             slot_wait_s=stats.get("slot_wait_s"),native_s=route.get("seconds"),
                             internal_stop=stats.get("autorouter_stop"),
                             router_incomplete=stats.get("incomplete"),
                             router_passes=(stats.get("phases") or {}).get("route_passes"))
                event.update(omitted_nonfinite_no_plane_scores=nonfinite,plane_error=bool(plane.get("error")),
                             planes=" ".join(f"{l}={n}" for l,n in sorted(plane.get("nets",{}).items())))
            stages=list(r["stages"].values())
            yield dict(event,status=r["status"],owner=owner,result_sha256=receipt,
                       strict=gate["strict"] if gate else None,issues=gate["issues"] if gate else None,
                       failed_stage=r.get("failed_stage"),attempted=r["attempted"],
                       pre_errors=sum(r["pre_errors"].values()) if "pre_errors" in r else None,
                       opens=r.get("opens"),errors=sum(r["errors"].values()) if "errors" in r else None,
                       pose_sha256=pose_id(delivered) if delivered else None,
                       changed_vs_fit=(sum(pose_id({k:p})!=pose_id({k:fit_pose[k]})
                                           for k,p in delivered.items()) if delivered and fit_pose else None),
                       planner_sha256=r.get("planner_sha256"),board_sha256=actual,
                       route_input_sha256=sha(artwork) if route else None,
                       local_s=r["total_s"],shared_s=r.get("shared_s",0),
                       cpu_s=sum(s.get("user_s",0)+s.get("system_s",0) for s in stages),
                       stages_incomplete=any("user_s" not in s for s in stages),
                       peak_stage_KiB=r.get("peak_stage_rss_KiB"),
                       timeout=any(s.get("timeout") for s in stages))
    if gates:
        raise ValueError("unclaimed gates")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("gates",type=Path)
    parser.add_argument("digest")
    a=parser.parse_args()
    report=list(rows(a.root,a.gates,a.digest))
    names=dict.fromkeys(k for row in report for k in row)
    for slot in base.ORDER:
        g=[r for r in report if r["slot"]==slot]
        print(slot,Counter(r["status"] for r in g),sum(r.get("strict")=="True" for r in g),
              round(sum(r["local_s"] for r in g)),sum(r["input_tokens"] or 0 for r in g),
              sum(r["output_tokens"] or 0 for r in g))
    with (a.root/"summary.csv").open("x",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=names)
        writer.writeheader()
        writer.writerows(report)
