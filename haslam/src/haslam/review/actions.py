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
            "nets","layer","xy_mm","sign_reversal","transitions","attribution_errors"}}
        if "refinement" in item:
            row["mesh"] = {k:v for k,v in item["refinement"].items()
                           if k in ("error","delta_W","delta_V","delta_K","same_node_counts","sign_reversal")}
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
    if "placement" in report:
        p=report["placement"]
        out["placement"]=dict(scope=p["scope"], baseline=p["baseline"], count=len(p["frontier"]),
                              alternatives=take(p["alternatives"]))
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
