# SPDX-License-Identifier: GPL-3.0-or-later
"""Choose one testable question on a saved routed board, keeping all alternatives."""
from collections import defaultdict
from math import fsum, isfinite

from . import access_guard, assist, concepts, readback, returns, switching


def _number(value):
    return type(value) in (float,int) and isfinite(value)


def _samples(row, *fields):
    """Show both signed samples. Never flatten a reversal into a precise zero."""
    fine = row.get("refinement",{})
    out = {}
    for field in fields:
        if _number(row.get(field)):
            values = [row[field]]
            if _number(fine.get(field)):
                values.append(fine[field])
            out[field] = [float(f"{v:.6g}") for v in values]
    if fine.get("error"):
        out["refinement_error"] = fine["error"]
    if fine.get("same_mesh") or fine.get("same_node_counts"):
        out["repeated_mesh_or_node_count"] = True
    if fine.get("sign_reversal") or any(min(v)<0<max(v) for v in out.values() if isinstance(v,list)):
        out["polarity_unresolved"] = True
    return out


def _runs(rail, thickness):
    """A connected width opportunity, stopping at forks, arcs and unpriced sections."""
    by_end, choices = defaultdict(list), {}
    for t in rail.get("tracks",[]):
        uid = t["uuid"]
        for p in (t["start_mm"],t["end_mm"]):
            by_end[t["layer"],*p].append(uid)
        w = t["trial"].get("width_mm")
        if (t["locked"] or not uid or t.get("arc_mid_mm") or not _number(w) or
                not 0 < t["width_mm"] < w or t["exclusive_loss_W"] <= 0):
            continue
        a = t.get("signed_A_range")
        if a and min(a)<0<max(a):
            continue
        choices[uid] = t
    edges = defaultdict(set)
    for ends in by_end.values():
        if len(ends)==2 and all(i in choices for i in ends):
            a,b = ends
            edges[a].add(b)
            edges[b].add(a)
    while choices:
        run, todo = [], [next(iter(choices))]
        while todo:
            k = todo.pop()
            if k in choices:
                run.append(choices.pop(k))
                todo.extend(sorted(edges[k]))
        # Current redistribution and neighbouring pours are not in this priority estimate.
        def estimate(t):
            return t["exclusive_loss_W"]*(1-t["width_mm"]/t["trial"]["width_mm"])
        lead = max(run,key=estimate)
        shape = {k:lead[k] for k in ("uuid","layer","start_mm","end_mm","width_mm",
                                      "exclusive_loss_W","signed_A_range")}
        a = lead.get("signed_A_range")
        h = thickness.get(lead["layer"])
        if a and h:
            shape["max_section_avg_abs_A_mm2"] = max(map(abs,a))/(h*lead["width_mm"])
        yield dict(lead=shape, edits={t["uuid"]:t["trial"]["width_mm"] for t in run},
                   isolated_saving_W=fsum(estimate(t) for t in run))


def _heat(row):
    """Actual declared power, independently of contact temperature ordering."""
    info = readback.heat_notice(row)
    sources = row["assumptions"]["input"]["part_W"]
    fine = row.get("refinement",{})
    info.update(part_W=row["part_W"], dc_W=row["dc_W"], pulse_W=row["pulse_W"],
                sources=len(sources), plated_holes=row.get("plated_holes"))
    if sources:
        warmest = info.get("warmest_source_contact",{}).get("ref")
        largest = max(sources,key=sources.get)
        info["leading_sources"] = {k:dict(part_W=sources[k],contact_rise_K=[
            r["contact_rise_K"][k] for r in (row,fine) if k in r.get("contact_rise_K",{})])
            for k in dict.fromkeys((largest,warmest)) if k in sources}
    return info


def _evidence(report):
    checks = report.get("checks",{})
    loops, rails, gaps, runs = {}, {}, {}, []
    p = report["assist"]["policy"]
    allowed = set(p["editable_nets"])-set(p["preserve_nets"])-set(p["compact_nets"])
    for net,row in report["results"].items():
        if "error" in row:
            gaps["rail/"+net] = row["error"]
            continue
        rail = report["guide"]["nets"][net]
        out = rails[net] = _samples(row,"loss_W","drop_V","j_eff_A_mm2")
        out.update(access=rail["policy"])
        if "largest_via_section" in rail:
            x,y,side,i,w = rail["largest_via_section"]
            out["via"] = dict(at=[x,y],from_layer=side,downward_A=i,section_W=w,
                              total_barrel_W=rail["via_loss_W"],
                              distinct_xy=len({tuple(v[:2]) for v in row.get("vias",[])}))
        if "shared_or_pour_W" in rail:
            out["shared_or_pour_W"] = rail["shared_or_pour_W"]
        if "unavailable" in rail:
            gaps["sections/"+net] = rail["unavailable"]
        if net in allowed and rail["policy"]=="review":
            for run in _runs(rail,report["assumptions"]["copper_mm"]):
                runs.append(dict(net=net,**run))
    for name,row in checks.get("loops",{}).items():
        if "error" in row:
            gaps["loop/"+name] = row["error"]
            continue
        out = loops[name] = _samples(row,"drive_area_mm2","drive_resistance_ohm","drive_copper_nH","mutual_nH",
                                      "magnetic_V","shared_ohm","shared_V")
        legs = row.get("drive",{}).get("legs",[])
        if legs:
            out["drive"] = [[r["net"],r["source"],r["sink"]] for r in legs]
            out["leg_ohm"] = [r.get("resistance_ohm") for r in legs]
        if receiver:=row.get("receiver",{}).get("legs"):
            out["receiver"] = [[r["net"],r["source"],r["sink"]] for r in receiver]
        if row.get("shared_by_net_ohm"):
            out["shared_by_net_ohm"] = row["shared_by_net_ohm"]
        if row.get("unverified_links") or row.get("closure_sensitive"):
            out["check_closure"] = True
    sense = {}
    for name,row in checks.get("sense",{}).items():
        if "error" in row:
            gaps["sense/"+name] = row["error"]
        else:
            sense[name] = dict(net=row["net"],pads=[row["positive"],row["negative"]],
                               **_samples(row,"sense_V"))
    nodes = {}
    for net,row in switching.brief(report).items():
        if "error" in row:
            gaps["switching/"+net] = row["error"]
        else:
            nodes[net] = {k:row[k] for k in ("costliest_pulse_leg","pulse_uW","charge_uW",
                          "rms_ac_A","mesh","receiver_polarity_unresolved") if k in row}
    thermal = {}
    for k,row in checks.get("heat",{}).items():
        if "error" in row:
            gaps["heat/"+k] = row["error"]
        else:
            thermal[k] = _heat(row)
    paths = {}
    for name,row in checks.get("returns",{}).items():
        info = returns.concerns(row)
        if info.get("unverified"):
            gaps["returns/"+name] = info
        paths[name] = {k:row[k] for k in ("reference","uncovered_mm") if k in row}
    return dict(rails=rails,loops=loops,sense=sense,switching=nodes,heat=thermal,
                returns=paths,unavailable=gaps), runs


def _trials(report):
    rows = assist.options(report)["trials"]
    by_id = {r["id"]:r for r in rows}
    options = []
    for k in ("reference_forecast","return_forecast","taper_forecast","switch_forecast"):
        row = next((r for r in rows if k in r),None)
        if row:
            options.append((k.removesuffix("_forecast"),row))
    for purpose,select in (
        ("projected",lambda r:r["kind"]=="projected"),
        ("combined",lambda r:r.get("relation")=="preserves_projection"),
        ("automatic",lambda r:r["origin"]=="automatic"),
        ("contacts",lambda r:r["counts"].get("vias") or r["counts"].get("pours")),
        ("assembly",lambda r:r.get("thermal_reserve") or r.get("source")=="contact-reflow")):
        row = next(filter(select,rows),None)
        if row:
            options.append((purpose,row))
    fields = ("id","origin","kind","counts","relation","estimated_total_uW","estimated_layout_uW",
              "estimated_worst_mV","estimated_compact_added_mm2","edit_exposure")
    result = {purpose:{k:r[k] for k in fields if k in r} for purpose,r in options}
    for purpose,row in options:
        if purpose=="projected" and (info:=row.get("estimated_reflow")):
            small = {k:info[k] for k in ("available","reason","changed_parts","example") if k in info}
            for key in ("new_flags","cleared_flags"):
                if info.get(key):
                    small[key]=info[key][:3]
                    small[key+"_count"]=len(info[key])
            small["verify"]="Compare refilled lands and the assembly process. This is a preview."
            result[purpose]["estimated_reflow"]=small
    return result,len(by_id)


def _target(group,evidence):
    """One concrete observation. Different dimensions are never pooled."""
    if group=="thermal":
        trial = next(iter(evidence["heat"].values()))
        return {k:trial[k] for k in ("warmest_source_contact","hotspot_mm","layer","unresolved") if k in trial}
    if group=="routing":
        pressure = [(row["uncovered_mm"],name) for name,row in evidence["returns"].items()
                    if row.get("uncovered_mm",0)>0]
        if pressure:
            value,name = max(pressure)
            return dict(probe=name,uncovered_mm=value)
    if group=="loss" and evidence["switching"]:
        # A named large pulse loss may live on intentionally constrained copper.
        pairs = [(r["pulse_uW"],name) for name,r in evidence["switching"].items()
                 if _number(r.get("pulse_uW"))]
        if pairs:
            _,name=max(pairs)
            return dict(node=name,**evidence["switching"][name])
    metrics = {
        "loop":("loops","drive_area_mm2"),
        "pickup":("loops","magnetic_V","mutual_nH"),
        "sensing":("sense","sense_V"),
        "routing":("rails","j_eff_A_mm2","drop_V"),
        "loss":("rails","loss_W")}
    if group not in metrics:
        return None
    table,*fields=metrics[group]
    for field in fields:
        candidates = [(max(map(abs,r[field])),name) for name,r in evidence[table].items() if r.get(field)]
        if candidates:
            _,name=max(candidates)
            row=evidence[table][name]
            flags = {k:row[k] for k in ("polarity_unresolved","check_closure","repeated_mesh_or_node_count",
                                        "refinement_error","access") if k in row}
            return dict(probe=name,metric=field,samples=row[field],**flags)


def assess(report, *, priorities=()):
    """Read a full --refine --assist report. No score or proposal authorizes an edit."""
    if (not isinstance(report,dict) or not report.get("guide",{}).get("nets") or
            report.get("assist",{}).get("schema")!="haslam.review.assist/1"):
        raise ValueError("one-fault review requires --loads, --refine and --assist")
    goals = concepts.priorities(priorities) if priorities not in ((),[]) else ["loss","routing"]
    access_guard.bound_intent(report)
    evidence,runs = _evidence(report)
    handles,total = _trials(report)
    loops,sense = evidence["loops"],evidence["sense"]
    rails = evidence["rails"]
    # Signed transfer and pickup describe different mechanisms. No conversion
    # to efficiency, emissions or a universal acceptance threshold is implied.
    options = {}
    if loops:
        if any("magnetic_V" in r or "mutual_nH" in r for r in loops.values()):
            options["pickup"] = ("Test magnetic pickup on the declared receiver. Compare signed shared return separately.", "return")
        options["loop"] = ("Trace each declared drive leg through its contacts and close the return. Compare area and loss together.", "return")
    if sense:
        options["sensing"] = ("Test signed sense voltage and shared return. Keep unloaded reference branches isolated.", "reference")
    if rails:
        if evidence["heat"]:
            options["thermal"] = ("Check the hottest source land, spreading path and opposite-face copper. Recheck assembly separately.", "taper")
        if runs or evidence["returns"] or any("via" in r for r in rails.values()):
            options["routing"] = ("Test the most loaded exit and its receiving metal before adding more drills.", "contacts")
        options["loss"] = (("Trace pulse loss through its actual contacts and return. Compare DC loss and charging separately."
                            if evidence["switching"] else
                            "Test one loaded path including both endpoints. Compare feed and return after refill."), "automatic")
    if report.get("lands",{}).get("checked"):
        options["fabrication"] = ("Inspect solder balance at the changed lands, thermal reliefs and added drills.", "assembly")
    key = next((k for k in [*goals,"loss","routing","loop","fabrication"] if k in options),None)
    out = dict(schema="haslam.review.focus/1",board_sha256=report["board_sha256"],priorities=goals,
               unmatched=[k for k in goals if k not in options], evidence=evidence,
               choices=handles,total_trials=total,retain_input=True,
               scope="Saved-board estimates. Samples are coarse then refined when available. "
               "Check current, keepouts, native refill, DRC, connectivity and Pareto trade-offs. "
               "Signed transfer is DC. Pickup assumes the declared field excitation, not measured EMI.")
    if key:
        question,method = options[key]
        out["focus"] = dict(group=key,question=question,trial=handles.get(method),
                            target=_target(key,evidence))
    if runs and "all" not in report["assist"].get("skipped",{}):
        run = max(runs,key=lambda t:(t["isolated_saving_W"],t["net"],t["lead"]["uuid"]))
        edits = run.pop("edits")
        out["local"] = dict(**run,edit=dict(tracks=edits),
            scope="Connected same-net width trial only. Isolated savings exclude redistribution, overlaps and moved fills. "
                  "Run --edit on this parent and remeasure. Keep intentional width transitions.")
    return out
