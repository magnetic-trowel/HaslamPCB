# SPDX-License-Identifier: GPL-3.0-or-later
"""Present stored physical observations without importing geometry and field solvers."""


def spoke_notice(report, out, *, limit=1):
    """Keep compact results small. The full record includes unresolved cases."""
    info = report.get("thermal_relief")
    if info and (info["advisory_count"] or info["other_reductions"] or info["skipped"] or
                 info.get("unverified_count") or any(k!="observed" for k in info.get("states",{}))):
        out["thermal_relief"] = dict(advisory_count=info["advisory_count"],
                                    advisories=info["advisories"][:limit or None],
                                    other_reductions=info["other_reductions"],
                                    skipped=info["skipped"],verify="Check thermal reliefs after native refill.")
        row = out["thermal_relief"]
        for key in ("minimum_spokes","rule_source","states","observed_counts"):
            if key in info:
                row[key] = info[key]
        if info.get("unverified_count"):
            row.update(unverified_count=info["unverified_count"],
                       unverified=info["unverified"][:limit or None],
                       reason="Zero or one saved relief path. Check the effective minimum in the editor. "
                              "A trace can connect a pad electrically while its relief remains incomplete.")


def precision_notice(report, out, limit=3):
    alerts = report["connectivity"].get("fill_precision")
    if not alerts:
        return
    examples = alerts[:limit or None]
    out["fill_precision"] = dict(count=len(alerts),examples=examples,
        action="Inspect near-coincident same-net fill edges. Copper union changes at 1 nm precision. "
               "Compare both DC solves and regenerate the join before relying on a ranking.")
    for net in sorted({a["net"] for a in examples}):
        row = report["results"].get(net,{})
        if "grid_check" in row:
            fine = row.get("refinement",{})
            out["fill_precision"].setdefault("loss_W",{})[net] = [
                [v.get("loss_W"),v.get("grid_check",{}).get("loss_W")] for v in (row,fine) if v]


def heat_notice(row):
    readings = [r for r in (row,row.get("refinement",{})) if "peak_board_C" in r]
    if not readings:
        return dict(error=row.get("error","unresolved board heat"))
    last = readings[-1]
    out = dict(peak_board_C=[float(f"{r['peak_board_C']:.6g}") for r in readings],
               hotspot_mm=last["xy_mm"],layer=last["layer"],injected_W=last["board_W"],
               scope="Only declared heat and loaded copper. This is a steady board estimate, not a junction limit.")
    if all("linear_solver" in r for r in readings):
        out["linear_solver"] = [r["linear_solver"] for r in readings]
    if all("thermal_grid" in r for r in readings):
        out["thermal_step_mm"] = [r["thermal_grid"]["step_mm"] for r in readings]
        if reason := row["thermal_grid"].get("adjustment"):
            out["thermal_adjustment"] = reason
    if "pin_sharing" in row:
        cases = [v.get("pin_sharing",{}) for v in readings]
        if all(v.get("status")=="ok" for v in cases):
            out["pin_sharing"] = dict(status="ok",parts=cases[0]["parts"],
                equal_pin_rise_K=[v["equal"]["peak_rise_K"] for v in cases],
                scope="Unspecified packages change together. Declared shares stay fixed.")
        else:
            entry = next(v for v in cases if v.get("status")!="ok")
            out["pin_sharing"] = dict(status=entry.get("status","unavailable"),
                                      reason=entry.get("reason","missing equal-pin case"))
    if "through_contacts" in row:
        out["through_contacts"] = contact_notice(contact_probes(row))
    if "balance_limit" in last:
        out["balance_limit"] = last["balance_limit"]
    if last["contact_rise_K"]:
        ref = max(last["contact_rise_K"],key=last["contact_rise_K"].get)
        out["warmest_source_contact"] = dict(ref=ref, rise_K=last["contact_rise_K"][ref])
        if support := last.get("contact_support",{}).get(ref):
            out["warmest_source_contact"].update(face=support["face"],union_mm2=support["union_mm2"],
                                                 lands=len(support["lands"]))
    if last["area_distributed_induced_W"]:
        out["check_induced_heat_W"] = last["area_distributed_induced_W"]
    if "refinement" in row and not row["refinement"].get("denser"):
        out["unresolved"] = row["refinement"].get("error","no denser thermal mesh")
    return out


def contact_probes(row, extra=None):
    """Capture matched probes by case, never as unrelated global extremes."""
    if "through_contacts" not in row:
        return None
    levels = [row] + ([row["refinement"]] if "refinement" in row else [])
    if extra is not None:
        levels.append(extra)
    probes = [level.get("through_contacts", {}) for level in levels]
    first = probes[0]
    info = dict(mode=first["mode"], status="unavailable")
    if all(z.get("status") == "not_applicable" for z in probes):
        return dict(info, status="not_applicable", reason=first["reason"])
    for level,p in zip(levels,probes):
        if p.get("status") != "ok":
            return dict(info, reason=p.get("reason", "missing contact refinement"))
        origin = p.get("recovery", {}).get("original_mesh_sha256", p["mesh_sha256"])
        if not origin or origin != level.get("mesh_sha256"):
            return dict(info, reason="contact evidence on a different thermal mesh")
        if (first["pattern_sha256"], first["board_sha256"]) != (p["pattern_sha256"], p["board_sha256"]):
            return dict(info, reason="contact geometry or board changed within refinement")
    samples, envelopes = {}, []
    for p in probes:
        for case, response in p["probes"].items():
            envelopes.extend(response["independent_K"])
            for side in ("mount", "half", "fillet"):
                values = samples.setdefault(case+"/"+side, {})
                for key, value in response[side].items():
                    values.setdefault(key, []).append(value)
    for level in levels:
        envelopes.append(level["peak_rise_K"])
    return dict(info, status="ok", pattern_sha256=first["pattern_sha256"],
                board_sha256=first["board_sha256"], samples=samples,
                shifted_levels=sum("recovery" in p for p in probes),
                independent_K=[min(envelopes), max(envelopes)],
                heated_packages=first["heated_packages"], plated_pads=first["plated_pads"])


def contact_notice(info):
    out = {k:info[k] for k in ("status","mode","reason","heated_packages","plated_pads",
                               "independent_K","shifted_levels") if k in info}
    if info["status"] == "ok":
        out["scope"] = ("Mounted, equal and opposite land heat with the same plated walls. "
                        + ("Includes a solid Cu pin probe. " if info["mode"] == "lands_and_pin" else "")
                        + "Mounted-face readings and an independent board-rise envelope in K. "
                        "Ranking samples matching contacts only. "
                        "Pin fit and solder coverage unknown.")
    return out


def _owned(record):
    info = record.get("through_contacts")
    if info and info["status"] == "ok" and info["board_sha256"] != record.get("board_sha256"):
        return dict(status="unavailable", reason="contact evidence on a different board")
    return info


def _matched(a, b):
    if not (a or b):
        return None
    if not a or not b:
        return "missing contact study"
    if a["status"] == b["status"] == "not_applicable":
        return None
    for item in (a,b):
        if item["status"] != "ok":
            return item["reason"]
    if a["pattern_sha256"] != b["pattern_sha256"]:
        return "different through-contact geometry, stack or loading"
    if a["samples"].keys() != b["samples"].keys():
        return "different contact scenarios"
    for name, axes in a["samples"].items():
        if axes.keys() != b["samples"][name].keys():
            return "different heated contacts"
    return None


def compare_contacts(record, base):
    """Retain original directions and identify contact-dependent conclusions."""
    from .trade import direction, interval
    a, b = (_owned(record), _owned(base))
    if not (a or b):
        return None
    if reason := _matched(a,b):
        return dict(status="unmatched", reason=reason, ranking="unavailable")
    out = contact_notice(a)
    if a["status"] != "ok":
        return out
    changed = {}
    for case, axes in a["samples"].items():
        for key, x in axes.items():
            old = direction(interval(record,key),interval(base,key))
            new = direction([min(x),max(x)], [min(b["samples"][case][key]),max(b["samples"][case][key])])
            if old != new:
                changed.setdefault(key, {"nominal":old})[case] = new
    out["ranking"] = "contact_dependent" if changed else "unchanged_in_matched_probes"
    if changed:
        out["changes"] = changed
    return out


def show_heat(row,record,base):
    from .trade import direction,interval
    key = "board_rise_K"
    if key not in record["samples"]:
        return
    values = record["samples"][key]
    row.update(board_rise_K=[float(f"{x:.6g}") for x in values],
               board_heat=direction(interval(record,key),interval(base,key)))
    if record.get("grid_samples",{}).get(key):
        row["tested_board_rise_K"] = interval(record,key)
    if "through_contacts" in record or "through_contacts" in base:
        row["through_contacts"] = compare_contacts(record,base)
    contacts = [n for n in record["samples"] if n.startswith("contact_rise_K/")]
    if contacts:
        worst = max(contacts,key=lambda k:record["samples"][k][-1])
        row["warmest_source"] = dict(ref=worst.split("/",1)[1],rise_K=record["samples"][worst][-1])


def connection_context(c):
    """Display a bounded set of independent checks. Never excuse a contact."""
    out={}
    splits=c.get("split_nets",[])
    if splits:
        sample=[]
        for net in splits[:3]:
            groups=sorted((g for g in c["terminal_groups"][net] if g),
                          key=lambda g:(len(g),g[0]))
            if len(groups)<2:
                continue
            small,big=groups[0],groups[-1]
            sample.append(dict(net=net,groups=len(groups),separate=small[:3],group_pins=len(small),
                               other_group_example=big[0],conditional=net in c.get("conditional_nets",[])))
        if sample:
            out.update(splits=sample,split_count=len(splits),
                       inspect="Check the named groups against the schematic and filled copper. "
                               "The example pin identifies another island, not a routing endpoint.")
    ties=c.get("net_ties",[])
    if ties:
        # This is the solver's direct owner lookup. Never infer a tie
        # from a nearby short, particular net name or reference prefix.
        contacts=[(tie,x) for tie in ties for x in tie.get("external_contacts",[])]
        if contacts:
            tie,x=max(contacts,key=lambda t:t[1]["outside_member_pad_mm2"])
        else:
            tie=ties[0]
        context={k:tie[k] for k in ("ref","pads","nets","status","reason","hold",
                                      "bridges","unconfirmed_pads") if k in tie}
        if tie.get("pad_landings"):
            context["pad_landing_count"] = len(tie["pad_landings"])
        from .net_tie import contact_holds
        context["contact_holds"] = contact_holds(c)
        if contacts:
            context.update(external=x,external_count=len(contacts),
                check="Inspect this external copper against the declared member pads. "
                      "A declared tie does not authorize a separate contact. Refill and rerun native checks.")
        elif "possible_shorts" in context["contact_holds"]:
            context["check"]="Inspect the separate unassigned contact. A local tie cannot authorize it."
        elif tie.get("bridges"):
            context["check"]=("Confirm the intended jumper position against these pad groups. "
                              "Do not remove intentional copper. Joined currents need a combined sheet solve.")
        else:
            context["check"]="Check each declared pad and its physical bridge in the native editor."
        out.update(tie=context,tie_count=len(ties))
    return out


def refinement_context(problems):
    """Summarize all unresolved support types without copying full DC arrays."""
    from .summary import mesh_stalled
    groups={}
    for item in problems:
        fine=item.get("refinement",{})
        if "error" in item or "error" in fine:
            issue="solve_or_input"
        elif item.get("unverified_links"):
            issue="verify_links"
        elif mesh_stalled(fine):
            issue="repeated_grid" if fine.get("same_mesh") else "no_confirmed_refinement"
        elif fine.get("sign_reversal") or item.get("sign_reversal"):
            issue="polarity"
        else:
            issue="missing_or_uncertain"
        row=groups.setdefault(issue,dict(count=0,observations=[]))
        row["count"]+=1
        if len(row["observations"])<4:
            row["observations"].append(dict(kind=item["kind"],id=item["id"],
                name=item.get("net",item.get("request")),**{k:fine[k] for k in
                    ("nodes","same_mesh","denser","same_node_counts","sign_reversal") if k in fine}))
    return groups


def held_measurement(item):
    """Keep the finding id so the author can request the full evidence."""
    return {k:({a:b for a,b in v.items() if a not in ("vias","pad_V","ideal_pad_groups")}
               if k=="refinement" else v) for k,v in item.items()}
