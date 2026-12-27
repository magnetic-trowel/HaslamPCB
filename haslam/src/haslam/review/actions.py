# SPDX-License-Identifier: GPL-3.0-or-later
"""Short editor messages. Keep the full measurements for audit and selection."""
from .summary import present
from .frontier import compare


def compact(report, limit=5):
    summary = present(report, limit=0)
    rows, trials = [], []
    for item in summary["findings"]:
        row = {k:v for k,v in item.items() if k in {
            "id","kind","net","request","error","unavailable","warnings","drop_V","loss_W","rise_K",
            "mutual_nH","drive_area_mm2","drive_resistance_ohm","uncovered_mm","change","conditional",
            "nets","layer","xy_mm","sign_reversal","transitions","attribution_errors",
            "reference","projected_mm","shared_ohm","shared_V","magnetic_V","experiment","delta_W",
            "delta_V","delta_K","loss_direction","worst_sink","highest_exclusive_loss_track",
            "highest_loss_via","shared_or_pour_W","hypotheses","resistance_ohm"}}
        kind = item["kind"]
        if kind in ("returns", "loops", "edits"):
            value = report["checks"][kind][item["request"]]
            if value.get("gaps"):
                row["longest_gap"] = max(value["gaps"], key=lambda gap: gap["length_mm"])
            for key in ("shared_by_net_ohm", "excitation", "geometry", "skipped", "refined"):
                if key in value:
                    row[key] = value[key]
            if kind == "edits" and isinstance(value.get("request"), dict):
                row["net"] = value["request"].get("net")
            if kind == "loops":
                row["mesh"] = {k:v for k,v in value.get("refinement", {}).items()
                               if k in ("mutual_nH", "shared_ohm", "magnetic_V", "shared_V")}
        if "refinement" in item:
            row.setdefault("mesh", {}).update({k:v for k,v in item["refinement"].items()
                           if k in ("error","delta_W","delta_V","delta_K","same_node_counts","sign_reversal")})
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
