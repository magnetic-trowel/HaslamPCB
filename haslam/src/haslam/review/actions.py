# SPDX-License-Identifier: GPL-3.0-or-later
"""Short editor messages. Keep the full measurements for audit and selection."""
from .summary import needs_review, present
from .frontier import compare


def _manufacturing(report, out):
    from .dc_paths import notice
    notice(report, out)
    if empty := report.get("refill_evidence",{}).get("empty_zone_layers"):
        out["editor_asserted_empty_layers"] = len(empty)
    if evidence := report.get("teardrops"):
        out["teardrops"] = {key: evidence[key] for key in
                            ("enabled_items", "generated_zones", "generated_with_fill", "action")}
    assumptions = report.get("assumptions",{})
    if "assumed" in (assumptions.get("stackup"),assumptions.get("copper_source")):
        out["build"] = {k:assumptions[k] for k in ("stackup","copper_source","copper_mm") if k in assumptions}


def compact(report, limit=5):
    summary = present(report, limit=0)
    rows, trials = [], []
    for item in summary["findings"]:
        row = {k:v for k,v in item.items() if k in {
            "id","kind","net","request","error","unavailable","warnings","drop_V","loss_W","rise_K",
            "closure_sensitive","drive_copper_error","drive_copper_nH","copper_partial_error","copper_partial_nH","mutual_nH","drive_area_mm2","drive_resistance_ohm","uncovered_mm","change","conditional",
            "sense_V","positive","negative","pulse_W","charge_W","switching_W","node_pF","peak_board_C","peak_rise_K",
            "nets","layer","xy_mm","sign_reversal","transitions","attribution_errors",
            "reference","projected_mm","shared_ohm","shared_V","magnetic_V","experiment","delta_W",
            "delta_V","delta_K","loss_direction","worst_sink","highest_exclusive_loss_track",
            "highest_loss_via","shared_or_pour_W","hypotheses","resistance_ohm","unverified_links"}}
        kind = item["kind"]
        if kind in ("returns", "loops", "edits"):
            value = report["checks"][kind][item["request"]]
            if value.get("gaps"):
                row["longest_gap"] = max(value["gaps"], key=lambda gap: gap["length_mm"])
            for key in ("shared_by_net_ohm", "excitation", "geometry", "skipped", "refined", "contact_layers"):
                if key in value:
                    row[key] = value[key]
            if kind == "edits" and isinstance(value.get("request"), dict):
                row["net"] = value["request"].get("net")
            if kind == "loops":
                row["mesh"] = {k:v for k,v in value.get("refinement", {}).items()
                               if k in ("drive_copper_nH","drive_copper_error","copper_partial_nH","copper_partial_error","closure_sensitive",
                                        "copper_partial_unresolved","mutual_nH", "shared_ohm", "magnetic_V", "shared_V")}
        if "refinement" in item:
            row.setdefault("mesh", {}).update({k:v for k,v in item["refinement"].items()
                           if k in ("error","delta_W","delta_V","delta_K","same_node_counts","sign_reversal",
                                    "same_mesh","denser","unrefined_legs","sense_V")})
        rows.append(row)
        if item["kind"]!="loaded":
            continue
        for trial in report["results"][item["net"]].get("width_probe",{}).get("trials",[]):
            action = {k:v for k,v in trial.items() if k in {
                "uuid","width_mm","delta_W","delta_V","delta_K","loss_direction","unavailable",
                "sign_reversal","skipped","error","pending","layer","start_mm","end_mm"}}
            if trial.get("blocked"):
                first = trial["blocked"][0]
                action["blocked"] = [first["uuid"], first["reason"]]
                action["blocked_stroke"] = first
            trials.append(dict(net=item["net"], **action))
    trials.sort(key=lambda r:(r.get("loss_direction")!="lower_on_both_meshes",r.get("delta_W",0)))
    def take(items):
        return items[:limit] if limit else items
    out = dict(schema="haslam.review.actions/1", board_sha256=report["board_sha256"],
               solver=report["solver_version"], loads_sha256=report["loads_sha256"],
               missing=summary["missing"], findings=take(rows), total=len(rows),
               warnings=summary["warnings"], warning_count=summary["warning_count"],
               trials=take(trials), trial_count=len(trials), fill_status=summary["fill_status"],
               coverage="Screen only. Confirm intent, reroute, refill and verify. Retrieve omitted evidence by ID.")
    out["next_experiment"] = summary["next_experiment"]
    if "fill_precision" in summary:
        out["fill_precision"] = summary["fill_precision"]
    _switching(report,out)
    _manufacturing(report, out)
    if "contact_limits" in summary:
        out["contact_limits"] = summary["contact_limits"]
    changes = report.get("change",{}).get("protected_changes")
    from .neighbors import direct
    direct(report.get("change"),out,limit)
    if changes:
        out["protected_changes"] = dict(changes,layers=take(changes["layers"]),layer_count=len(changes["layers"]))
    if report.get("intent_conflicts"):
        out["intent_conflicts"] = take(report["intent_conflicts"])
    if "lands" in report:
        from .assist import land_summary
        out["lands"]=land_summary(report["lands"], limit)
        if "previous_lands" in report.get("change", {}):
            out["previous_lands"]=land_summary(report["change"]["previous_lands"], limit)
    if "thermal_relief" in report:
        out["thermal_relief"] = report["thermal_relief"]
    if "guide" in report:
        from .assist import brief
        out["guide"]=brief(report["guide"],detail=report["guide"]["detail"],limit=limit)
        if report["guide"]["detail"]=="rails":
            from .layout_feedback import feedback
            out["replan"]=feedback(report,limit)
        if "assist" in report:
            from .assist import preview
            out["assist"]=preview(report,limit)
        elif "policy" in report["guide"]:
            out["guide"]["policy"]=report["guide"]["policy"]
    if "copper" in report:
        copper = report["copper"]
        rows = copper.get("trials", [])
        usable = [dict(index=i, **row) for i,row in enumerate(rows)
                  if row.get("geometry") and not row.get("error") and not row.get("unavailable")]
        out["copper"] = dict(total=len(rows), available=len(usable), trials=take(usable),
                             model=copper.get("model"), details="Full report contains failed and blocked trials")
    if "inspect" in report:
        info = report["inspect"]
        pre, survey = info["preflight"], info["survey"]
        view = out["inspect"] = dict(overview=info["overview"], scenarios=list(info["scenarios"]),
                                     warnings=survey["warnings"], intent_sha256=info["intent_sha256"])
        if info["scenarios"]:
            view["matching_scenarios"] = summary["inspect"]["matching_scenarios"]
        for key in ("conflicts", "unresolved", "hypotheses", "unresolved_roles"):
            data = pre[key] if key in pre else survey[key]
            view[key], view[key+"_count"] = take(data), len(data)
        if pre["conflicts"]:
            out["next_experiment"] = "Check the preflight witnesses before editing or routing."
    if "placement" in report:
        p=report["placement"]
        out["placement"]=dict(scope=p["scope"], baseline=p["baseline"], count=len(p["frontier"]),
                              fallback_extents=p.get("fallback_extents", []),
                              alternatives=take(p["alternatives"]))
        if "projection" in p:
            out["placement"]["projection"]=p["projection"]
        if "saved_pair_access" in p:
            out["placement"]["saved_pair_access"]=p["saved_pair_access"]
        if "conflicts" in p:
            out["placement"].update(conflicts=take(p["conflicts"]),reason=p.get("reason"),
                                    conflicts_count=len(p["conflicts"]),coverage=p["coverage"])
    return out


def _switching(report, out):
    if report.get("checks",{}).get("switching"):
        from .switching import brief
        out["switching"] = brief(report)
        out["switching_scope"] = ("AC pulse and hard-edge board capacitance screen. Confirm mean loads, "
                                  "drive, corners and stack. Excludes device losses and package impedance.")


def _polarity_only(problems):
    from .summary import mesh_stalled
    for item in problems:
        fine = item.get("refinement",{})
        if (item.get("kind") not in ("sense","loops") or not fine.get("sign_reversal")
                or mesh_stalled(fine) or "error" in fine or "error" in item
                or item.get("change") or item.get("unverified_links") or item.get("unavailable")):
            return False
    return bool(problems)


def next_step(report):
    """One specific next step. Expand the same report for details or alternatives."""
    s = present(report, limit=0)
    c = report["connectivity"]
    out = dict(schema="haslam.review.next/1", board_sha256=report["board_sha256"],
               step=s["next_experiment"], scope="Saved-board screen only. Confirm schematic and native checks.")
    if "pitch_plan" in report:
        out["pitch_plan"] = report["pitch_plan"]
    _switching(report,out)
    _manufacturing(report, out)
    from .readback import spoke_notice as notice
    notice(report,out)
    if "fill_precision" in s:
        out["fill_precision"] = s["fill_precision"]
    from .assist import request_status
    if notice := request_status(report.get("assist",{})):
        out["requested_edit"]=notice
    if screening := report.get("assist",{}).get("preflight"):
        out["original_request"] = dict(
            conflict_count=screening["conflict_count"], advisory_count=screening["advisory_count"],
            first=(screening["conflicts"] or screening["advisories"] or [None])[0],
            detail="--edit with --preflight checks the request before projection. Verify the saved alternative separately.")
    if "contact_limits" in s:
        out["contact_limits"] = s["contact_limits"]
    if s["warning_count"]:
        out.update(warnings=s["warnings"], warning_count=s["warning_count"])
    if s["fill_status"]:
        out["fills"] = s["fill_status"]
    # Fill and connectivity failures take precedence, but tell the editor
    # which measurements they need to recover before asking for a rerun.
    failures = []
    for section, rows in {"results": report.get("results", {}), **report.get("checks", {})}.items():
        for key, row in rows.items():
            if "error" in row:
                failures.append(dict(section=section, key=key, error=row["error"]))
            elif "error" in row.get("refinement", {}):
                failures.append(dict(section=section, key=key, mesh="fine", error=row["refinement"]["error"]))
    if failures:
        out.update(blocked_measurements=failures[:3], blocked_count=len(failures))
    if thermal := report.get("checks",{}).get("heat"):
        from .readback import heat_notice
        out["board_heat"] = heat_notice(thermal["board"])
    if probes := report.get("checks",{}).get("sense"):
        out["sense"] = dict(list(probes.items())[:3])
        if len(probes)>3:
            out["sense_count"] = len(probes)
    inspection = report.get("inspect", {})
    placement = report.get("placement", {})
    pad_edges = (placement.get("baseline",{}).get("fixed_pad_edges")
                 or inspection.get("overview",{}).get("pad_edges",{}))
    if pad_edges.get("outside") or pad_edges.get("below_minimum"):
        out["pad_edges"] = pad_edges
    scenarios = inspection.get("scenarios", {})
    matches = inspection.get("matching_scenarios", [])
    if scenarios:
        out.update(loads_sha256=report["loads_sha256"], scenario_count=len(scenarios),
                   matching_scenarios=matches)
        if not matches:
            out["available_scenarios"] = sorted(scenarios)[:3]
        elif any(scenarios[k]["confidence"] == "inferred" for k in matches):
            out["inferred_scenarios"] = [k for k in matches if scenarios[k]["confidence"] == "inferred"]
    returns = report.get("checks", {}).get("returns", {})
    if returns:
        from .returns import concerns
        notices = []
        for finding in s["findings"]:
            if finding["kind"] == "returns":
                signal = finding["request"]
                flags = concerns(returns[signal])
                if flags:
                    notices.append(dict(id=finding["id"], signal=signal, **flags))
        if notices:
            notices.sort(key=lambda r: (not r.get("unverified"), -r.get("uncovered_mm", 0)))
            out.update(return_concerns=notices[:2], return_concern_count=len(notices))
    conflicts = inspection.get("preflight",{}).get("conflicts",[])
    if conflicts:
        return dict(out,step="Resolve fixed geometry and access before routing.",
                    witness=conflicts[0],conflicts=len(conflicts))
    if "circuit_review" in out:
        return dict(out, step=out["circuit_review"]["first"]["question"])
    if report.get("change",{}).get("design_changed"):
        return dict(out, step="Check the changed design before comparing physical results.")
    from .neighbors import direct
    direct(report.get("change"),out,3)
    if placement and not placement.get("alternatives"):
        out["step"] = placement.get("reason") or "Resolve placement constraints."
        if placement.get("conflicts"):
            out["witness"] = placement["conflicts"][0]
        return out
    if "pad_edges" in out and pad_edges["witness"]["fixed"]:
        return dict(out, step="Review fixed pad clearance against native outline rules before routing. "
                    "Moving other parts cannot change this clearance.")
    # Split nets on a bare pre-route placement are expected. A request
    # for a placement is distinct from permission to edit an open route.
    if (placement.get("unrouted") and c["split_nets"] and not c["possible_shorts"]
            and not c["refill_required"] and not failures and not report.get("results")
            and not report.get("intent_conflicts") and not s["fill_status"]):
        return dict(out,step="Route the placement on a copy. Resolve all split nets and repeat the checks.",
                    placement_id=placement["alternatives"][0]["id"],
                    alternatives=len(placement["alternatives"])-1, split_nets=len(c["split_nets"]))
    if c["split_nets"] or c["possible_shorts"] or c["refill_required"]:
        from .readback import connection_context
        if details := connection_context(c):
            out["connection_review"] = details
        return dict(out, witness=s["findings"][0], counts=s["counts"])
    if any(k!="saved_unverified" for k in s["fill_status"]):
        return dict(out, step="Resolve absent or unsupported zone fills in the editor and repeat.")
    problems = [r for r in s["findings"] if needs_review(r)]
    # A polarity flip makes a comparison unresolved. It cannot invalidate a
    # separately solved DC rail. Permit a reversible test on a copy, never
    # remove the polarity witness or relax the final portfolio gate.
    exploratory = (not failures and "assist" in report and "guide" in report
                   and not report.get("intent_conflicts") and _polarity_only(problems))
    if exploratory:
        out.update(witness=problems[0], problems=len(problems), experimental=True,
                   unresolved_axes=[dict(section=r["kind"],name=r["request"]) for r in problems])
    if problems and not exploratory:
        step = ("Verify loop order and links between components before using these estimates."
                if problems[0].get("unverified_links") else
                "Resolve missing inputs or numerical uncertainty before comparing changes.")
        from .readback import held_measurement, refinement_context
        evidence = refinement_context(problems)
        if {"repeated_grid","no_confirmed_refinement"} & evidence.keys():
            out["refinement_check"] = (
                "Keep this report. Repeat with --pitch auto --refine or a coarser first pitch. "
                "Confirm distinct samples and compare with the finest existing result. "
                "A repeated grid is not convergence.")
        return dict(out, step=step, unresolved_measurements=evidence,
                    witness=held_measurement(problems[0]), problems=len(problems))
    if scenarios and not matches:
        return dict(out, step="Pass one complete scenario's loads object via --loads with --intent. Check each state separately.")
    if "placement" in report:
        p=report["placement"]
        if p.get("conflicts"):
            return dict(out,step="Resolve placement constraints.",witness=p["conflicts"][0])
        if p.get("alternatives"):
            return dict(out,step="Route the first trial separately and compare it with the original.",
                        trial=p["alternatives"][0]["id"],alternatives=len(p["alternatives"])-1)
    if not report["results"]:
        return dict(out,step="Read the netlist. Supply balanced simultaneous pin currents including returns.",
                    resistance_paths=len(report.get("two_pad",{})))
    if "guide" not in report:
        # A successful load measurement is information, not a blocking
        # diagnostic. All failed and unresolved findings returned above.
        if s["findings"] and s["findings"][0]["kind"]=="loaded":
            return dict(out,measurement=s["findings"][0])
        return dict(out, witness=s["findings"][0]) if s["findings"] else out
    from .assist import brief
    g=report["guide"]
    info=brief(g, detail=g["detail"], limit=0)
    if any("unavailable" in r for r in info["rails"]):
        return dict(out,step="Resolve unavailable rails before optimizing copper.",
                    witness=next(r for r in info["rails"] if "unavailable" in r))
    if not info["rails"]:
        return out
    rail=max(info["rails"],key=lambda r:r["uW"])
    import math
    samples = list(report["results"].values())
    def total(rows):
        return float(f"{math.fsum(r['loss_W'] for r in rows)*1e6:.6g}")
    fine = [sample.get("refinement",{}) for sample in samples]
    out.update(largest_rail=rail,rail_count=len(info["rails"]),total_uW=total(samples),
               sample="coarse" if any(fine) else "single",pitch_mm=samples[0]["pitch_mm"])
    if "switching" in out:
        from .switching import next_costs
        next_costs(report,out)
    if all("loss_W" in r and "drop_V" in r for r in fine):
        out["fine"] = dict(pitch_mm=fine[0]["pitch_mm"],probe_uW=total(fine),
                           worst_mV=float(f"{max(r['drop_V'] for r in fine)*1e3:.6g}"))
    paths=info.get("traces",[])
    if paths:
        out["largest_exclusive_stroke"]=max(paths,key=lambda r:r["exclusive_uW"])
        out["interpretation"]="At equal length a thinner path has higher resistance. I²R sets absolute loss. Remeasure edits."
    if "lands" in report:
        z=report["lands"]
        out["assembly"]=dict(two_land_checked=z["checked"],complete=z["complete"],
                             warnings=len(z["warnings"]))
        if z["warnings"]:
            out["assembly"]["refs"]=[r["ref"] for r in z["warnings"][:3]]
    policy=g.get("policy",{})
    if policy:
        out["roles"]={k:policy[k] for k in ("compact_declared","compact_nets","preserve_nets")}
        from .neighbors import unpaired
        if drives := unpaired(report):
            out["roles"]["drive_without_receiver"] = drives
    if "assist" not in report:
        out["step"]="Inspect the costly path and its return. Request --assist to generate trial edits."
        return out
    from .assist import preview
    a=preview(report,1)
    if a.get("copper_choices"):
        out["copper_choices"]=a["copper_choices"]
    if a["warnings"] or a.get("errors"):
        out["cautions"]=a["warnings"][:2]
        if a.get("errors"):
            out["unresolved"]=a["errors"]
    if a["try_first"] is None:
        out["step"]="Keep the board. Review blocked changes and consider alternate placement."
        return out
    if a.get("adjustment_count"):
        out["adjustments"]=a["adjustment_count"]
        out["example_adjustment"]=a["adjustments"][0]
    if "projection" in report["assist"] and a["try_first"]["kind"]!="projected":
        out["proposal"]="Requested edit did not survive projection. This is a different trial."
    if paths:
        # A high loss is evidence, not an instruction to widen this stroke.
        # Pours can carry some of its current without resizing it. A paired
        # trial may also release plane area that the single-width test held.
        stroke = out["largest_exclusive_stroke"]
        net,uid = stroke["net"],stroke["uuid"]
        stroke["policy"] = g["nets"][net]["policy"]
        if uid:
            edit = report["assist"]["variants"][0]["edit"]
            width = edit.get("tracks",{}).get(uid)
            stroke["direct_resize_mm"] = width
            if width is not None:
                match = next((t for t in g["nets"][net]["tracks"] if t["uuid"]==uid),None)
                test = match["trial"] if match else {}
                block = test.get("blocker") or {}
                bound = test.get("centered_limit_mm")
                if block.get("kind")=="fill" and bound is not None and width>bound:
                    stroke["refill"] = dict(net=block["net"], fixed_fill_limit_mm=bound,
                        action="This width needs the fill to move. Recheck continuity and loss after refill.")
    out.update(trial=a["try_first"],alternatives=a["alternative_count"],
               step="Confirm roles and locks. Try this ID on a copy. Refill, run native checks and compare loss, drop, returns, coupling and assembly.")
    if "switching" in out:
        next_costs(report,out)
    if exploratory:
        out["step"] = ("Polarity changed with mesh refinement. Use the ID only as a separate experiment. "
                       "Check the signed ranges and refine before selecting any layout.")
    rejected=out.get("requested_edit",{})
    if rejected.get("status")=="not_offered":
        out["step"]=rejected["message"]+" Review its separate effects before staging any ID. "+(
            out["step"] if exploratory else "Check paths, return, switch area and coupling after refill.")
    return out


def route_trials(plan, route, axes):
    """Optional host adapter. The caller owns isolated copies, routing, refill and native checks.

    route(id, poses) returns (full_report, native_errors, opens). Include a new
    baseline, retain every record, and never compare placement estimates to
    measured results. No commands are read from design files.
    """
    rows, verified = {}, {}
    for item in [dict(id="baseline",place={}), *plan["alternatives"]]:
        key=item["id"]
        report,errors,opens=route(key,item["place"])
        if not all(type(v) is int and v>=0 for v in (errors,opens)):
            raise ValueError("native errors and opens must be measured")
        rows[key]=dict(proposal=item,report=report,errors=errors,opens=opens)
        if errors==opens==0:
            verified[key]=report
    return dict(rows=rows, frontier=compare(verified,axes) if len(verified)>1 else None)
