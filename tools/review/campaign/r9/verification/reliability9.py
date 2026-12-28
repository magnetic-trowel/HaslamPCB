# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate numerical refinement, physical-model sensitivity and verification cost."""
from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path
import statistics

import cold8
import score9
import verify


def shift(a,b):
    """Signed change divided by the larger magnitude. Preserve zero limits."""
    return (b-a)/max(abs(a),abs(b)) if a or b else 0.


def spread(rows):
    """Coordinatewise summary over distinct evidence in a matched cohort."""
    vectors = defaultdict(list)
    for row in rows:
        for name, val in row.items():
            vectors[name].append(val)
    return {k:dict(score9.interval(xs), median_abs=statistics.median(abs(x) for x in xs),
                   max_abs=max(abs(x) for x in xs)) for k,xs in sorted(vectors.items())}


def fv_changes(fv):
    """Compare pitch at fixed phase and phase at fixed pitch, never mix the axes."""
    powers = defaultdict(lambda:defaultdict(float))
    for row in fv["nets"].values():
        for v in row["samples"]:
            powers[v["pitch_mm"]][tuple(v["phase"])] += v["loss_W"]
    coarse, fine = powers[max(powers)], powers[min(powers)]
    return dict(
        pitch_worst=max(abs(shift(coarse[p],fine[p])) for p in fine),
        phase_fine=shift(min(fine.values()),max(fine.values())),
        phase_coarse=shift(min(coarse.values()),max(coarse.values())))


def assess(e,r):
    """Changes for one candidate. Every coordinate is a fraction or has a unit suffix."""
    if not r.get("identity") or r["issues"]:
        raise ValueError("need complete measurement support")
    grids = [str(h) for h in sorted(e["key"]["field_mm"],reverse=True)]
    tri = sorted(e["native"]["dc"].items(), key=lambda kv:-float(kv[0]))
    a,b = (e["static"][grids[i]] for i in (0,-1))
    dc = r["dc"]
    refinement = dict(
        triangle=shift(tri[0][1]["sum_probe_loss_W"],tri[-1][1]["sum_probe_loss_W"]),
        terminal_dc=shift(a["fixed_terminals"]["dc"]["watts"],b["fixed_terminals"]["dc"]["watts"]))
    for model in ("finite_volume","drill_wall"):
        if model in e:
            for k,v in fv_changes(e[model]).items():
                refinement[model+"_"+k] = v
    sensitivity = dict(
        triangle_to_FV=shift(dc["triangle_W"]["median"],dc["fv_W"]["median"]),
        FV_to_terminal=shift(dc["fv_W"]["median"],r["prescribed"]["DC_W"]["median"]))
    if "drill_wall" in r:
        sensitivity["FV_to_drill_wall"] = shift(dc["fv_W"]["median"],r["drill_wall"]["fv_W"]["median"])
    check = dict(
        terminal_power_relative=r["prescribed"]["energy_relative"],
        FV_power_relative=max(v["fv_max_energy_relative"] for v in dc["nets"].values()),
        FV_kcl_relative=max(v["fv_max_kcl_relative"] for v in dc["nets"].values()))
    if "closure_mm" in dc:
        check["vector_closure_mm"] = dc["closure_mm"]
    for sw,node in r["cases"]["nominal"]["nodes"].items():
        xs = sorted(node["samples"],key=lambda x:-x["global_pitch_mm"])
        coarse,fine = xs[0], xs[-1]
        tag = "" if len(r["cases"]["nominal"]["nodes"])==1 else sw+"/"
        for metric in ("pulse_W","declared_pickup_V","L_nH"):
            if all(metric in x for x in xs):
                refinement[tag+metric+"_fraction"] = shift(coarse[metric],fine[metric])
        for method in ("full","partial"):
            refinement[tag+method+"_panel_C"] = shift(
                coarse["static"][method]["C_F"],fine["static"][method]["C_F"])
        check[tag+"max_panel_residual"] = max(
            s["residual"] for x in xs for s in x["static"].values())
        check[tag+"positive_offdiag_F"] = max(
            s["nonphysical_offdiag_F"] for x in xs for s in x["static"].values())
        check[tag+"max_receiver_reciprocity_F"] = node["metrics"].get("reciprocity_max_F",0.)
        refinement[tag+"pulse_199_to_799"] = max(abs(shift(x["pulse_W"],x["pulse799_W"])) for x in xs)
        refinement[tag+"terminal_pulse"] = shift(
            a["fixed_terminals"]["drives"][sw]["nominal_pulse_W"],
            b["fixed_terminals"]["drives"][sw]["nominal_pulse_W"])
        sensitivity[tag+"panel_full_to_partial"] = shift(
            fine["static"]["full"]["C_F"],fine["static"]["partial"]["C_F"])
        sensitivity[tag+"coupled_to_terminal_pulse"] = shift(
            node["metrics"]["pulse_W"]["median"],r["prescribed"]["pulse_W"][sw]["median"])
        for mode, feedback in node["metrics"].get("feedback",{}).items():
            for net, response in feedback["victims"].items():
                if response is not None:
                    for model in ("full","partial"):
                        def value(x):
                            state = x["electrostatic_receivers"][model]["cases"][mode]
                            return state["feedback"][net]["fixed_potential_peak_A"]
                        refinement[f"{tag}induced_A_fraction/{mode}/{net}/{model}"] = shift(value(coarse),value(fine))
    return dict(refinement=refinement, model_sensitivity=sensitivity, residuals=check)


def profile(index,cache):
    report = score9.report(index,cache)
    stamps, timing = {}, defaultdict(list)
    for code,r in report["boards"].items():
        row = index["records"][code]
        hit = r["cache_hit"]
        samples = r["measurement_cache"]
        reused = sum(int(v["reused"]) for v in samples)
        label = ("receipt" if hit else "rejected" if not samples else
                 "whole_measurement" if len(samples)==reused else "partial" if reused else "cold")
        cost = dict(cpu_s=r["cpu_s"], wall_s=r["seconds"], peak_worker_KiB=r["worker_KiB"],
                    samples=len(samples), reused=reused)
        if not hit:
            timing[label].append(cost)
        stamps[code] = dict(board=r["board"], eligible=r["admissible"], scope=r["scope"],
                            state=row.get("state"), timing=label, **cost)
        if r.get("identity") and not r["issues"]:
            e = cold8.read(cache/code/"evidence.json")
            stamps[code].update(assess(e,r))
    changes = {}
    for board in sorted({r["board"] for r in stamps.values()}):
        cohort = [v for v in stamps.values() if v["eligible"] and v["board"]==board]
        changes[board] = dict(eligible=len(cohort),
            **{k:spread(v[k] for v in cohort) for k in ("refinement","model_sensitivity","residuals")})
    return dict(candidates=report["candidates"], distinct_evidence=stamps, by_board=changes,
                timings={k:spread(v) for k,v in timing.items()},
                manifest_sha256=index["manifest_sha256"], elapsed_s=index.get("elapsed_s"),
                workers=index.get("workers"))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("index",type=Path)
    cli.add_argument("cache",type=Path)
    cli.add_argument("out",type=Path)
    a=cli.parse_args()
    cold8._write(a.out,dict(profile(cold8.read(a.index),a.cache), index_sha256=verify.sha(a.index)))
