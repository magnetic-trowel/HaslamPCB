# SPDX-License-Identifier: GPL-3.0-or-later
"""Join sealed audit indices and compare releases without optimizer utilities."""
from __future__ import annotations

import argparse
from collections import defaultdict
import math
from pathlib import Path
from statistics import median

import cold8
import duplicates9
import score9
import verify


def scenarios(a):
    """Single-loop nominal assumptions. A moving follower is an alternate drive."""
    fixed = a.get("conditional_layout_subtotal_W")
    if not fixed:
        return {}
    sw,node = next(iter(a["cases"]["nominal"]["nodes"].items()))
    metrics = node["metrics"]
    result = dict(fixed=fixed)
    tracking = metrics.get("feedback",{}).get("tracking")
    if not tracking:
        return result
    spec = a["operating_inputs"]["switch"]["nodes"][sw]
    c, = [v for v in spec["corners"] if v["name"]=="nominal"]
    coefficient = c["swing_V"]**2 * c["frequency_Hz"]
    keys = ("low","median","high")
    charge = {k:tracking["group_C_F"][k]*coefficient for k in keys}
    dc = dict(triangle=a["dc"]["triangle_W"],fv=a["dc"]["fv_W"])
    if "drill_wall" in a:
        dc["drill_wall"] = a["drill_wall"]["fv_W"]
    if "prescribed" in a:
        dc["terminal"] = a["prescribed"]["DC_W"]
    candidate = result["tracking"] = {}
    for model,conduction in dc.items():
        ac = a["prescribed"]["pulse_W"][sw] if model=="terminal" else metrics["pulse_W"]
        candidate[model] = {k:math.fsum([conduction[k],ac[k],charge[k]]) for k in keys}
    return result


def compact(row, assessment):
    status = assessment["native"]
    out = dict(board=row["board"],seed=row["seed"],arm=row["arm"],chosen=row["chosen"],
               code=row["code"],pcb=row["pcb_sha256"],refilled_sha256=assessment["refilled_sha256"],
               feasible_2d=status["geometry"]["feasible_2d"],
               strict_native=bool(status["strict"] and not status["original"]["errors"]
                   and not status["original"]["opens"] and not status["original"]["excluded_errors"]),
               errors=status["errors"],excluded_errors=status["excluded_errors"],opens=status["opens"],
               submitted_errors=status["original"]["errors"],submitted_opens=status["original"]["opens"],
               admissible=assessment["admissible"],issues=assessment["issues"],
               operating_check=assessment.get("operating_check"),scope=assessment["scope"],
               cache_hit=assessment.get("cache_hit"),field_only=assessment.get("field_only"),
               terminal_pulse_W=assessment.get("prescribed",{}).get("pulse_W"),
               seconds=assessment["seconds"],cpu_s=assessment["cpu_s"],peak_worker_KiB=assessment["worker_KiB"])
    out.update({k:row[k] for k in ("id","automatic","source_ordinal") if k in row})
    if "dc" in assessment:
        out["dc_W"] = {k:assessment["dc"][k] for k in ("triangle_W","fv_W")}
        if "prescribed" in assessment:
            out["dc_W"]["terminal_W"] = assessment["prescribed"]["DC_W"]
        if "drill_wall" in assessment:
            out["dc_W"]["drill_wall_W"] = assessment["drill_wall"]["fv_W"]
    if "nominal" in assessment["cases"]:
        out["nominal"] = {k:v["metrics"] for k,v in assessment["cases"]["nominal"]["nodes"].items()}
    out["nominal_layout_subtotal_W"] = assessment.get("conditional_layout_subtotal_W")
    out["nominal_scenario_W"] = scenarios(assessment)
    return out


def dominates(a,b):
    """Strict Pareto dominance of observed point estimates on matched axes."""
    if set(a)!=set(b) or any(len(a[k])!=len(b[k]) for k in a):
        raise ValueError("different metric supports")
    pairs = [(x["median"],y["median"]) for k in a for x,y in zip(a[k],b[k])]
    return all(x<=y for x,y in pairs) and any(x<y for x,y in pairs)


def projection(assessment,view):
    """Retain original outputs. These views display nominal trade-offs without weighting."""
    if view=="all":
        return score9.axes(assessment)
    if isinstance(view,tuple):
        mode,model = view
        value = scenarios(assessment).get(mode,{}).get(model)
        if not value:
            return {}
        out = {f"{mode}_subtotal_W/{model}":[value]}
        full = score9.axes(dict(assessment,cases={"nominal":assessment["cases"]["nominal"]}))
        out.update({k:v for k,v in full.items() if k in ("declared_pickup_V","victim_A")
                    or k.startswith("induced_A/"+mode+"/")})
        return out
    if view not in ("layout","layout_and_exposure"):
        raise ValueError("unknown frontier projection")
    sums = assessment.get("conditional_layout_subtotal_W")
    if not sums:
        return {}
    out = {"subtotal_W/"+method:[s] for method,s in sorted(sums.items())}
    if view=="layout_and_exposure":
        axes = score9.axes(dict(assessment,cases={"nominal":assessment["cases"]["nominal"]}))
        out.update({k:v for k,v in axes.items() if k in ("declared_pickup_V","victim_A")
                    or k.startswith("induced_A/")})
        if len(out)==len(sums):
            return {}
    return out


def envelope_dominates(a,b):
    """Each differing coordinate must be separated. Keep unresolved ties."""
    if set(a)!=set(b) or any(len(a[k])!=len(b[k]) for k in a):
        raise ValueError("different metric supports")
    signs = {score9.direction(x,y) for k in a for x,y in zip(a[k],b[k])}
    return "lower" in signs and signs<={"lower","equal"}


def repeated(axes):
    """Keep the envelope and a median over distinct receipts of the same layout."""
    def interval(values):
        return dict(low=min(v["low"] for v in values),high=max(v["high"] for v in values),
                    median=median(v["median"] for v in values))
    return {k:[interval(vals) for vals in zip(*(a[k] for a in axes))] for k in axes[0]}


def pareto(rows, boards, strict, view="all"):
    """Only within matched excitation, mesh and model cohorts. Retain ties."""
    cohorts = defaultdict(lambda:defaultdict(dict))
    for row in rows:
        a = boards[row["code"]]
        if not row["admissible"] or (strict and not row["strict_native"]):
            continue
        data = projection(a,view)
        if not data:
            continue
        key = cold8.digest([a["identity"],view,{k:len(v) for k,v in data.items()}])
        cohorts[key][row.get("geometry_sha256",row["code"])][row["code"]] = data
    report = []
    for key, aliases in cohorts.items():
        group = {k:repeated(list(values.values())) for k,values in aliases.items()}
        def expand(keys):
            return sorted(code for g in keys for code in aliases[g])
        beaten, unresolved = set(),set()
        for i,axes in group.items():
            for j,other in group.items():
                if i==j:
                    continue
                if dominates(axes,other):
                    beaten.add(j)
                if envelope_dominates(axes,other):
                    unresolved.add(j)
        report.append(dict(support_sha256=key, eligible=expand(group),
                           distinct_geometry=len(group),
                           metrics=sorted(next(iter(group.values()))),
                           nondominated_medians=expand(set(group)-beaten),
                           not_strictly_dominated_over_observed_envelopes=expand(set(group)-unresolved)))
    return report


def collect(paths,cache,*,nominal_only=False,partial=False):
    states, candidates, records, unavailable = {}, {}, {}, []
    for path in paths:
        index = cold8.read(path)
        sha = verify.sha(path)
        states[sha] = {k:index.get(k) for k in ("manifest_sha256","scope","workers","elapsed_s")}
        for row in index["candidates"]:
            code = row["code"]
            record = index["records"].get(code)
            if record is None or record.get("error"):
                unavailable.append(dict(**row,state="failed" if record else "pending",
                                        error_sha256=cold8.digest(record["error"]) if record else None))
                continue
            if code in records and records[code]["evidence_sha256"]!=record["evidence_sha256"]:
                raise ValueError("conflicting solver receipts")
            records[code] = record
            key = (row["board"],row["seed"],row["arm"],code,row["chosen"],
                   cold8.digest([row.get("id"),row.get("automatic")]))
            candidates[key] = row
    if unavailable and not partial:
        raise ValueError(f"{len(unavailable)} pending or failed results. Use --partial to inspect.")
    merged = dict(manifest_sha256=cold8.digest(states),candidates=list(candidates.values()),records=records)
    report = score9.report(merged,cache,nominal_only=nominal_only)
    boards = report["boards"]
    rows = [compact(r,boards[r["code"]]) for r in merged["candidates"]]
    replay = duplicates9.report(dict(candidates=rows),cache)
    geometries = replay["geometry_by_receipt"]
    for r in rows:
        if r["code"] in geometries:
            r["geometry_sha256"] = geometries[r["code"]]
    for comparison in report["comparisons"]:
        x,y = comparison["x"],comparison["y"]
        if x in geometries and y in geometries and geometries[x]==geometries[y]:
            comparison["same_geometry"] = True
            if "direction" in comparison:
                comparison["raw_numeric_direction"] = comparison["direction"]
                comparison["direction"] = dict.fromkeys(comparison["direction"],"equal")
                comparison.update(dominates=False, dominated=False)
    groups = defaultdict(list)
    for r in rows:
        groups[r["board"],r["seed"]].append(r)
    suites = []
    for (board,seed), group in sorted(groups.items()):
        for chosen in (True,False):
            subset = [r for r in group if not chosen or r["chosen"]]
            if subset:
                views = {view:dict(project=pareto(subset,boards,False,view),
                                   strict=pareto(subset,boards,True,view))
                         for view in ("layout","layout_and_exposure")}
                supports = {(mode,model) for r in subset
                            for mode,models in r["nominal_scenario_W"].items() for model in models}
                models = [dict(response=view[0],conductor=view[1],
                               project=pareto(subset,boards,False,view),
                               strict=pareto(subset,boards,True,view)) for view in sorted(supports)]
                suites.append(dict(board=board,seed=seed,selections_only=chosen,nominal_views=views,
                                   nominal_sensitivities=models,
                                   project=pareto(subset,boards,False),strict=pareto(subset,boards,True)))
    return dict(schema="haslam.review.verification/9",indices=states,unavailable=unavailable,
                candidates=rows,comparisons=report["comparisons"],frontiers=suites,
                admissible_geometry=replay["distinct_geometry"],repeated_measurements=replay["groups"],
                distinct_evidence=len(records),distinct_copper_files=len({r["pcb"] for r in rows}),
                distinct_refilled_files=len({r["refilled_sha256"] for r in rows}))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("cache",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument("indices",nargs="+",type=Path)
    cli.add_argument("--nominal-only",action="store_true")
    cli.add_argument("--partial",action="store_true")
    a = cli.parse_args()
    cold8._write(a.out,collect(a.indices,a.cache,nominal_only=a.nominal_only,partial=a.partial))
