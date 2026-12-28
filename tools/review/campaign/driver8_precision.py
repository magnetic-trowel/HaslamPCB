# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit saved public review exchanges without rerunning a solver, editor or model."""
import argparse
from collections import Counter, defaultdict
import math
from pathlib import Path
from statistics import fmean, median

import driver8 as d
from driver8_identity import rebind
from fixtures8 import read, save, sha


def stats(seq):
    """Tail quantiles use the nearest rank, including the slowest cases."""
    values = sorted(seq)
    if not values:
        return None
    return dict(n=len(values),mean=fmean(values),median=median(values),max=values[-1],
                **{f"p{x}":values[math.ceil(x*len(values)/100)-1] for x in (90,95,99)})


def precision(request, card):
    """Reconstruct the displayed coarse and fine measurements and trial forecasts."""
    if "trial" not in card:
        return {}
    errors = {}
    def check(name,shown,value,digits=5):
        if shown!=float(f"{value:.{digits}g}"):
            raise ValueError(f"{name} disagrees with the saved measurement")
        errors[name] = abs(shown-value)
    results = request["results"]
    rail = card["largest_rail"]
    net = rail["net"]
    source = results[net]
    if (source["loss_W"]!=max(s["loss_W"] for s in results.values()) or
            source["worst_sink"]!=rail["sink"] or len(results)!=card["rail_count"]):
        raise ValueError("incorrect leading rail")
    fine = [s["refinement"] for s in results.values()]
    if card["sample"]!="coarse" or any(x["pitch_mm"]!=card["fine"]["pitch_mm"] for x in fine):
        raise ValueError("incorrect mesh label")
    check("total_uW",card["total_uW"],math.fsum(s["loss_W"] for s in results.values())*1e6,6)
    check("fine_uW",card["fine"]["probe_uW"],math.fsum(s["loss_W"] for s in fine)*1e6,6)
    check("fine_mV",card["fine"]["worst_mV"],max(s["drop_V"] for s in fine)*1e3,6)
    amps = math.fsum(i for i in source["injection_A"].values() if i>0)
    check("rail_A",rail["A"],amps)
    check("rail_uW",rail["uW"],source["loss_W"]*1e6)
    check("rail_mV",rail["mV"],source["drop_V"]*1e3)
    check("path_mohm",rail["path_mohm"],1e3*source["loss_W"]/amps**2)
    check("via_uW",rail["via_uW"],math.fsum(v[4] for v in source["vias"])*1e6)
    tracks = request["guide"]["nets"]
    check("shared_uW",rail["shared_uW"],tracks[net]["shared_or_pour_W"]*1e6)
    stroke = card["largest_exclusive_stroke"]
    raw, = [s for s in tracks[stroke["net"]]["tracks"] if s["uuid"]==stroke["uuid"]]
    if raw["exclusive_loss_W"]!=max(s["exclusive_loss_W"] for n in tracks.values() for s in n["tracks"]):
        raise ValueError("incorrect leading exclusive stroke")
    check("exclusive_uW",stroke["exclusive_uW"],raw["exclusive_loss_W"]*1e6)
    check("length_mm",stroke["length_mm"],raw["length_mm"])
    for i,(shown,value) in enumerate(zip(stroke["signed_A"] or [],raw["signed_A_range"] or [],strict=True)):
        check("current_"+str(i)+"_A",shown,value)
    trial = card["trial"]
    edit = request["assist"]["variants"][0]
    delta = edit.get("estimated_delta_W",{})
    voltage = edit.get("estimated_drop_V",{})
    if trial.get("estimated_delta_W",{}).keys()!=delta.keys():
        raise ValueError("missing or extra net estimate")
    for n,value in delta.items():
        check("delta_W/"+n,trial["estimated_delta_W"][n],value)
    affected = set(edit.get("nets",[])) | set(edit.get("exposed_planes",[]))
    if "estimated_total_uW" in trial:
        if not affected or not affected<=results.keys()&delta.keys():
            raise ValueError("partial power estimate shown as complete")
        power = math.fsum(s["loss_W"]+delta.get(n,0) for n,s in results.items())
        check("estimate_uW",trial["estimated_total_uW"],power*1e6,6)
    if "estimated_worst_mV" in trial:
        if not affected or not affected<=results.keys()&voltage.keys():
            raise ValueError("partial voltage estimate shown as complete")
        worst = max(voltage.get(n,s["drop_V"]) for n,s in results.items())
        check("estimate_mV",trial["estimated_worst_mV"],worst*1e3,6)
    return errors


def realized(folder, card, request):
    """Separate the predictive value of a pre-refill estimate from display rounding."""
    path = folder/"trials/comparison.json"
    if not path.is_file():
        return {}
    q = read(path)
    label = "trial-01"
    if label in q["unresolved"] or label not in q["records"]:
        return {}
    x,y = [q["records"][k]["samples"] for k in (q["baseline"],label)]
    directions = d.directions(x,y)
    trials = card["trial"]
    estimates = {}
    for name,key,unit in (("estimated_total_uW","probe_W",1e6),("estimated_worst_mV","max_drop_V",1e3)):
        if name not in trials:
            continue
        before = card["total_uW"] if key=="probe_W" else max(
            r["drop_V"]*unit for r in request["results"].values())
        coarse,fine = y[key][0]*unit,y[key][-1]*unit
        estimates[name] = dict(delta=trials[name]-before,direction=directions[key],
                               predicted=trials[name],native_coarse=coarse,native_fine=fine,
                               abs_error=abs(trials[name]-fine),
                               relative_error=abs(trials[name]/fine-1) if fine else None,
                               before_fine=abs(trials[name]/coarse-1) if coarse else None,
                               grid_change=abs(coarse/fine-1) if fine else None)
    signs = Counter()
    for net,delta in trials.get("estimated_delta_W",{}).items():
        predicted = "lower" if delta<0 else "higher" if delta>0 else "same"
        signs[predicted+"_to_"+directions.get("loss_W/"+net,"unknown")] += 1
    return dict(net_forecasts=signs,estimates=estimates,selected=q["recommended"],frontier=label in q["frontier"],
                loss=directions["probe_W"],drop=directions["max_drop_V"])


def grids(request):
    """Check mesh identity and density independently of the requested pitches."""
    counts = Counter()
    for item in request["results"].values():
        fine = item.get("refinement",{})
        if "mesh_sha256" not in fine:
            counts["no_pair"] += 1
            continue
        repeated = fine["mesh_sha256"]==item["mesh_sha256"]
        denser = fine["sample_count"]>item["sample_count"]
        if (repeated,denser)!=(fine["same_mesh"],fine["denser"]):
            raise ValueError("incorrect mesh evidence")
        counts["repeated" if repeated else "denser" if denser else "changed_only"] += 1
    return counts


def case(key, info, before, after):
    old,new = (d.summarize(key,info,p) for p in (before,after))
    request,card = read(after/"request.json"),read(after/"next.json")
    ref,prior = rebind(read(before/"request.json"),read(before/"next.json"),request)
    d.guidance(after,new,request)
    failures = []
    for name,a,b in (("request",ref,request),("next",prior,card)):
        if d._digest(a)!=d._digest(b):
            failures.append(name)
    issued = (after/"output.json").is_file()
    if issued and sha(before/"output.json")!=sha(after/"output.json"):
        failures.append("output")
    if any(old.get(field)!=new.get(field) for field in ("parent","status","selected","alternative")):
        failures.append("decision or source")
    for name in old["rows"].keys()|new["rows"].keys():
        a,b = [row["rows"].get(name,{}) for row in (old,new)]
        if a.get("native")!=b.get("native") or a.get("status")!=b.get("status"):
            failures.append(name+"/native")
        paths = [p/"trials"/name/d.BOARD for p in (before,after)]
        if any(p.exists() for p in paths) and d.native_text(paths[0])!=d.native_text(paths[1]):
            failures.append(name+"/native_text")
    inputs = {field:new[field] for field in ("parent","loads_sha256","checks_sha256")}
    dc = {field:request[field] for field in ("board_sha256","loads_sha256","checks_sha256")}
    return dict(receipts=[old["receipt_sha256"],new["receipt_sha256"]],timing=new["timing"],
                dc_sha256=d._digest(dc),
                input_sha256=d._digest(inputs),shown_sha256=sha(after/"output.json") if issued else None,
                source_sha256=new["parent"][".kicad_pcb"],grids=grids(request),visible_B=new["compact_B"],
                shown=issued,status=new["status"],reissued=len(request["assist"]["variants"]),
                trials=len(new["rows"].keys()-{"input"}),differences=failures,
                sense=bool(request.get("checks",{}).get("sense")),
                display=precision(request,card),realized=realized(after,card,request))


def aggregate(rows):
    latency = defaultdict(list)
    errors = defaultdict(list)
    actual = defaultdict(lambda: defaultdict(list))
    forecasts = Counter()
    choices = Counter()
    for r in rows:
        for step in r["timing"]:
            latency[step["task"]].append(step["wall_s"])
        latency["editor_free"].append(sum(step["wall_s"] for step in r["timing"] if step["task"]!="host"))
        latency["all"].append(sum(step["wall_s"] for step in r["timing"]))
        if r["shown"]:
            latency["complete"].append(sum(step["wall_s"] for step in r["timing"]))
        for name,delta in r["display"].items():
            errors[name.split("/")[0]].append(delta)
        value = r["realized"]
        if not value:
            continue
        for metric,item in value["estimates"].items():
            for field in ("relative_error","before_fine","grid_change","abs_error"):
                if item[field] is not None:
                    actual[metric][field].append(item[field])
        forecasts.update(value["net_forecasts"])
        choices.update(measured=1,selected=int(value["selected"]=="trial-01"),on_front=int(value["frontier"]),
                       lower=int(value["loss"]=="lower"),lower_both=int(value["loss"]==value["drop"]=="lower"))
    return dict(starts=len(rows),host=sum(r["shown"] for r in rows),sense=sum(r["sense"] for r in rows),
                reissued=sum(r["reissued"] for r in rows),trials=sum(r["trials"] for r in rows),
                differences=sum(bool(r["differences"]) for r in rows),
                wall_s={k:stats(v) for k,v in latency.items()},
                max_rounding_error={k:max(v) for k,v in errors.items()},
                first=choices,net_forecasts=forecasts,
                forecast_errors={k:{name:stats(seq) for name,seq in v.items()} for k,v in actual.items()})


def pooled(reports):
    """Pool observations rather than taking the mean of differently sized cohorts."""
    rows = []
    unique = {}
    repeated = defaultdict(list)
    evidence = {}
    mesh = Counter()
    for cohort,path in reports.items():
        report = read(path)
        evidence[cohort] = sha(path)
        for name,item in report["records"].items():
            rows.append(item)
            mesh.update(item["grids"])
            key = item["dc_sha256"]
            other = unique.setdefault(key,item)
            if any(item[k]!=other[k] for k in ("shown_sha256","status","display","grids")):
                raise ValueError("duplicate input changed its public result")
            repeated[key].append(cohort+"/"+name)
    return dict(reports=evidence,summary=aggregate(rows),grids=mesh,
                unique_sources=len({r["source_sha256"] for r in rows}),
                unique_bundles=len({r["input_sha256"] for r in rows}),
                distinct=aggregate(list(unique.values())),
                repeated=[v for v in repeated.values() if len(v)>1],
                visible_B=stats(r["visible_B"] for r in rows),
                total_visible_B=sum(r["visible_B"] for r in rows))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    p.add_argument("--before",required=True,type=Path)
    p.add_argument("--kit",required=True,type=Path)
    p.add_argument("--python",required=True,type=Path)
    p.add_argument("--partial",action="store_true")
    args = p.parse_args()
    jobs = d.plans()
    d.checked_plan(args.before,jobs)
    package = d.kit_identity(d.checked_plan(args.out,jobs),args.kit,args.python)
    records = {}
    for key,info in jobs.items():
        folder = args.out/key
        if args.partial and not (folder/"receipt.json").exists():
            continue
        records[key] = case(key,info,args.before/key,folder)
    summary = aggregate(list(records.values()))
    save(args.out/("partial-driver8-audit.json" if args.partial else "driver8-audit.json"),
         dict(summary=summary,package=package,records=records))
    print({k:v for k,v in summary.items() if k not in ("wall_s","max_rounding_error","forecast_errors")})


if __name__=="__main__":
    main()
