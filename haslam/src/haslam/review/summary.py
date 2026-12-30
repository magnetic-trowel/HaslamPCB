# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded review for an editor. Never discard the underlying measurements."""
from collections import Counter
from hashlib import sha256
import json


def digest(value):
    data = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return sha256(data.encode()).hexdigest()


def _object(pairs):
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("duplicate JSON field")
    return row


def read_json(path):
    """Use one strict reader for direct inputs, portfolios and report replay."""
    return parse_json(path.read_text(encoding="utf-8-sig"))


def parse_json(text):
    """Reject ambiguous and non-finite input, including in project files."""

    def number(token):
        import math
        value = float(token)
        if not math.isfinite(value):
            raise ValueError("expected finite JSON numbers")
        return value
    return json.loads(text, object_pairs_hook=_object,
                      parse_float=number, parse_constant=number)


def mesh_stalled(fine):
    return bool(fine.get("same_mesh") or fine.get("denser") is False or
                fine.get("same_node_counts") or fine.get("unrefined_legs"))


def uncertain_refinement(fine):
    return "error" in fine or mesh_stalled(fine) or bool(fine.get("sign_reversal"))


def unresolved_drive(fine):
    """Signed mutual transfer is evaluated after the imposed drive.

    A sign reversal in that receiver cannot change the prescribed-current
    solution. Still require an actual refinement and keep its sign veto
    on every coupling measurement and design decision.
    """
    signs = fine.get("sign_reversal")
    if isinstance(signs,list) and signs and all(s in ("mutual_nH","shared_ohm") for s in signs):
        return "error" in fine or mesh_stalled(fine)
    return uncertain_refinement(fine)


def compare_refinements(change, before, after):
    """Compare paired measurements only when both layouts actually refined."""
    samples = {"before": before.get("refinement", {}), "after": after.get("refinement", {})}
    blocked = {}
    for side, fine in samples.items():
        if uncertain_refinement(fine):
            blocked[side] = {k: fine[k] for k in ("error", "same_mesh", "denser", "same_node_counts",
                                                  "unrefined_legs", "sign_reversal") if k in fine}
        elif any(k not in fine for k in change):
            blocked[side] = {"error": "missing refined measurement"}
    if blocked:
        change.update(unresolved=True, unresolved_refinement=blocked)
        return
    refined = {k: samples["after"][k] - samples["before"][k] for k in change}
    change.update(refined=refined, sign_reversal=[k for k,v in refined.items() if change[k]*v < 0])


def needs_review(finding):
    """Keep the first action and the sorted evidence consistent about uncertainty."""
    change = finding.get("change", {})
    return bool("error" in finding or "attribution_errors" in finding or finding.get("unavailable")
                or finding.get("unverified_links")
                or change.get("unresolved") or change.get("sign_reversal")
                or uncertain_refinement(finding.get("refinement", {}))
                or finding.get("sign_reversal") or finding.get("loss_direction", "").startswith("unresolved"))


def contact_limits(report):
    """Summarize contacts for which the sheet's idealization could matter."""
    c = report["connectivity"]
    if not c.get("contact_limits"):
        return None
    relevant = set(report.get("results",{})) | set(report.get("two_pad",{})) | set(c["split_nets"])
    for row in report.get("checks",{}).get("loops",{}).values():
        relevant.update(leg["net"] for path in ("drive","receiver") for leg in row.get(path,{}).get("legs",()))
    items = [r for r in c["contact_limits"] if not relevant or r["net"] in relevant]
    if not items:
        return None
    absent = [r for r in items if not r["alternate_path"]]
    info = dict(by_net=dict(Counter(r["net"] for r in items)), without_alternate=len(absent))
    if absent:
        info.update(witness=absent[0], scope="A point or unresolved contact cannot prove continuity.")
    else:
        info["scope"] = "Finite paths exist. Ideal point contacts can understate resistance."
    return info


def present(report, *, limit=5, evidence=None):
    if report.get("schema") != "haslam.review.dc/1":
        raise ValueError("expected a full haslam.review.dc/1 report")
    c = report["connectivity"]
    delta = report.get("change", {})
    conditional = set(c["conditional_nets"])
    refill = set(c["refill_required"])
    index = {}
    rows = []

    def record(kind, key, data, **brief):
        token = digest([kind, key])[:16]
        if token in index:
            raise ValueError("ambiguous evidence identifier")
        index[token] = data
        rows.append(dict(id=token, kind=kind, **brief))

    for contact in c["possible_shorts"]:
        record("contact", [contact["layer"], sorted(contact["nets"])], contact, **contact)
    for net in c["split_nets"]:
        groups = c["terminal_groups"][net]
        record("split", net, groups, net=net, groups=len(groups),
               examples=[g[0] for g in groups[:3]], conditional=net in conditional)
    for net in sorted(refill):
        record("refill", net, [r for r in report["zone_layers"] if r["net"] == net], net=net)
    for net in delta.get("changed_terminals", []):
        record("terminals_changed", net, c["terminal_groups"].get(net, []), net=net)
    for section, kind, measure in [("results", "loaded", "loss_W"), ("two_pad", "unloaded", "resistance_ohm")]:
        # Ordering within each mode is for display only. Never compare ohms to watts.
        values = report[section]
        changes = delta.get(section, {})
        for net in sorted(values.keys() | changes.keys(), key=lambda n: (-values.get(n, {}).get(measure, 0), n)):
            value = values.get(net, {})
            change = changes.get(net, {})
            brief = {k: value[k] for k in ("error", measure, "drop_V", "worst_sink", "rise_K") if k in value}
            if change:
                brief["change"] = change
            if "refinement" in value:
                brief["refinement"] = value["refinement"]
            if "width_probe" in value:
                trials = value["width_probe"].get("trials", [])
                brief["width_trials"] = len(trials)
                brief["solved_trials"] = sum("delta_W" in t for t in trials)
                brief["probe_sensitivity"] = sum(bool(t.get("sign_reversal") or
                                                      t.get("loss_direction", "").startswith("unresolved"))
                                                 for t in trials)
                if trials:
                    # Show one measured experiment. Preserve the user order
                    # and the complete trial list in the evidence.
                    supported = [t for t in trials if t.get("loss_direction") == "lower_on_both_meshes"
                                 and not t.get("sign_reversal")]
                    solved = [t for t in trials if "delta_W" in t]
                    example = (supported or solved or trials)[0]
                    brief["example_width_trial"] = {k:v for k,v in example.items() if k != "blocked"}
                    if example.get("blocked"):
                        brief["highest_loss_blocked_stroke"] = example["blocked"][0]
            if value.get("vias"):
                brief["highest_loss_via"] = max(value["vias"], key=lambda v: v[-1])
            if value.get("mesh_peaks"):
                brief["mesh_peak"] = max(value["mesh_peaks"], key=lambda p: sum(x*x for x in p["J_A_mm2"]))
            if "attribution" in value:
                layers = value["attribution"]
                failures = {l: d["error"] for l, d in layers.items() if "error" in d}
                if failures:
                    brief["attribution_errors"] = failures
                else:
                    brief["shared_or_pour_W"] = sum(d["shared_or_pour_W"] for d in layers.values())
                    candidates = [t for d in layers.values() for t in d["tracks"] if t["exclusive_loss_W"] > 0]
                    if candidates:
                        brief["highest_exclusive_loss_track"] = max(candidates, key=lambda t: t["exclusive_loss_W"])
            extra = {}
            if kind=="loaded" and net in report.get("guide",{}).get("nets",{}):
                extra["guide"]=report["guide"]["nets"][net]
            record(kind, net, dict(value=value, change=change, groups=c["terminal_groups"].get(net, []), **extra),
                   net=net, conditional=net in conditional, **brief)

    for kind, checks in report.get("checks", {}).items():
        prior = delta.get("previous_checks", {}).get(kind, {})
        for key, row in checks.items():
            axes = ("uncovered_mm", "projected_mm", "drive_area_mm2", "drive_resistance_ohm","drive_copper_nH", "sense_V",
                    "pulse_W", "charge_W", "switching_W", "node_pF", "peak_rise_K", "peak_board_C",
                    "mutual_nH","copper_partial_nH", "shared_ohm", "magnetic_V", "shared_V", "delta_W", "delta_V", "delta_K")
            brief = {k: row[k] for k in (*axes, "error", "reference", "unavailable", "loss_direction",
                                         "closure_sensitive", "copper_partial_error", "sign_reversal", "unverified_links") if k in row}
            if kind == "edits" and isinstance(row.get("request"), dict):
                brief["experiment"] = row["request"].get("kind")
            if row.get("warnings"):
                brief["warnings"] = row["warnings"][:3]
            if kind == "returns" and "error" not in row:
                brief["transitions"] = dict(Counter(t["status"] for t in row["transitions"]))
            if kind == "suggest":
                brief["hypotheses"] = len(row.get("hypotheses", []))
            if "refinement" in row:
                fine = row["refinement"]
                brief["refinement"] = {k: fine[k] for k in ("error", "sign_reversal", "same_node_counts",
                                                          "copper_partial_unresolved", "same_mesh", "denser", "unrefined_legs") if k in fine}
            if kind == "loops" and "model" in row:
                brief["model"] = row["model"]
            if kind == "sense":
                brief.update({k:row[k] for k in ("net","positive","negative","one_port") if k in row})
                if "refinement" in row:
                    brief["refinement"]["sense_V"] = row["refinement"]["sense_V"]
            if kind=="contacts" and "error" not in row:
                brief.update(source=row["source"],model=row["model"],
                             samples={n:[dict(taps=v["taps"],loss_W=v["loss_W"],drop_V=v["drop_V"])
                                         for v in nets] for n,nets in row["nets"].items()})
            old = prior.get(key)
            if old is not None and kind != "edits" and delta.get("design_changed"):
                brief["change"] = dict(unresolved=True, design_changed=True)
            elif old is not None and kind != "edits":
                brief["change"] = {k: row[k]-old[k] for k in axes
                                   if isinstance(row.get(k), (int,float)) and isinstance(old.get(k), (int,float))}
                if old.get("unverified_links") or row.get("unverified_links"):
                    brief["change"] = dict(unresolved=True, reason="verify links between components")
                elif "error" in old or "error" in row or any((k in old) != (k in row) for k in axes):
                    brief["change"]["unresolved"] = True
                elif kind in ("loops","sense","switching","heat") and ("refinement" in old or "refinement" in row):
                    compare_refinements(brief["change"], old, row)
                elif kind == "returns":
                    from .returns import concerns
                    unverified = [side for side, value in (("before", old), ("after", row))
                                  if concerns(value).get("unverified")]
                    if unverified:
                        brief["change"].update(unresolved=True, return_unverified=unverified)
            record(kind, [report["checks_sha256"], key], dict(value=row, previous=old), request=key, **brief)
    header = {k: report[k] for k in ("board_sha256", "design_sha256", "preserved_sha256", "solver_version",
                                    "loads_sha256", "checks_sha256", "coverage",
                                    "assumptions", "via_columns", "fill_inputs_sha256", "refill_evidence",
                                    "teardrops") if k in report}
    if delta:
        header["before_sha256"] = delta["before_sha256"]
        if delta.get("design_changed"):
            header["design_changed"] = True
    if limits:=contact_limits(report):
        header["contact_limits"] = limits
    if "inspect" in report:
        info = report["inspect"]
        pre, survey = info["preflight"], info["survey"]
        header["inspect"] = dict(overview=info["overview"], intent_sha256=info["intent_sha256"],
                                 scenarios=list(info["scenarios"]), scope=pre["scope"],
                                 warnings=survey["warnings"])
        if info["scenarios"]:
            header["inspect"]["matching_scenarios"] = info.get("matching_scenarios", [])
        for key in ("conflicts", "unresolved", "hypotheses", "unresolved_roles"):
            items = pre[key] if key in pre else survey[key]
            header["inspect"][key+"_count"] = len(items)
            header["inspect"][key] = items[:limit] if limit else items
    if "copper" in report:
        copper = report["copper"]
        trials = copper["trials"]
        header["copper"] = dict(model=copper["model"], measured=copper["measured"],
                                limit=copper["limit"], total=len(trials),
                                unavailable=sum("unavailable" in t for t in trials),
                                errors=sum("error" in t for t in trials),
                                trials=trials[:limit] if limit else trials)
    if "thermal_relief" in report:
        from .readback import spoke_notice as notice
        notice(report,header,limit=limit)
    if evidence is not None:
        if evidence not in index:
            raise ValueError("unknown evidence ID for this report")
        return dict(schema="haslam.review.evidence/1", **header,
                    finding=next(r for r in rows if r["id"] == evidence), evidence=index[evidence])

    def priority(r):
        change = r.get("change", {})
        if r["kind"] in ("contact", "split", "refill", "terminals_changed") or (r["kind"] == "parts" and "error" in r):
            return 0
        if needs_review(r):
            return 1
        if (r.get("uncovered_mm") or (r["kind"] == "returns" and r.get("warnings")) or
                any(r.get("transitions", {}).get(k) for k in ("no_direct_contact", "unmapped_contact"))):
            return 2
        if any(change.get(metric, 0) > 0 for metric in ("loss_W", "drop_V", "rise_K", "resistance_ohm")):
            return 2
        return 3

    rows.sort(key=priority)
    first = rows[0] if rows else {}
    action = {
        "parts": "Check the requested footprint and pin map against the schematic and datasheet.",
        "suggest": "Verify the proposed component roles and leg order before requesting loop analysis.",
        "preserve_nets": "Preserve the identified geometry while evaluating other paths.",
        "returns": "Inspect reference gaps and transitions against the intended return and refilled copper.",
        "loops": "Compare loop geometry and signed coupling at both pitches under identical excitation.",
        "switching": "Compare pulse-path and switch-node charging costs on the refilled copper.",
        "sense": "Check the voltage between the named taps at both pitches under the same loads.",
        "contacts": "Check the contact assumptions and signed tap voltages with the original loads.",
        "edits": "Check trial constraints and verify the realized geometry on a copy.",
        "contact": "Inspect the contact and check for an intentional net tie or jumper.",
        "split": "Check the listed terminal groups against the intended connection and refilled copper.",
        "refill": "Refill the affected pours in the editor and repeat the review.",
        "terminals_changed": "Verify pad assignments and schematic changes before comparing performance.",
        "loaded": "Compare a width or return-path edit under the same loads and inspect both drop and loss.",
        "unloaded": "Supply simultaneous pad currents including the return before interpreting power loss.",
    }.get(first.get("kind"), "Supply explicit pad currents or request two-pad resistance measurements.")
    if first.get("unverified_links"):
        action = "Verify loop order and links between components before using these estimates."
    elif first and priority(first) == 1:
        action = "Resolve the missing measurement or mesh disagreement before ranking this change."
    elif first.get("example_width_trial"):
        trial = first["example_width_trial"]
        if trial.get("loss_direction") == "lower_on_both_meshes" and not trial.get("sign_reversal"):
            action = "Check the trial's pending constraints, then refill and verify the edit on a copy."
        elif trial.get("unavailable"):
            action = "Inspect the skipped reasons before trying another width or route."
        else:
            action = "Resolve numerical uncertainty before crediting this width change."
    inspection = header.get("inspect", {})
    if inspection.get("scenarios") and not inspection.get("matching_scenarios") and not rows:
        action = "Pass one complete scenario's loads object via --loads with --intent."
    if inspection.get("conflicts_count"):
        action = "Check the preflight witnesses before editing or routing."
    if header.get("design_changed"):
        action = "Confirm the changed design before comparing measurements."
    from .readback import precision_notice
    precision_notice(report, header, limit)
    if "neighbors" in delta:
        from .neighbors import direct
        direct(delta,header,limit)
    return dict(schema="haslam.review.summary/1", **header, counts=dict(Counter(r["kind"] for r in rows)),
                missing=sum("error" in r or "attribution_errors" in r or "error" in r.get("refinement", {})
                            or r.get("change", {}).get("unresolved", False) for r in rows),
                connectivity_changes={k: delta[k] for k in ("possible_shorts", "split_nets") if k in delta},
                fill_status=dict(Counter(r["status"] for r in report["zone_layers"])),
                warnings=report["warnings"][:3], warning_count=len(report["warnings"]),
                findings=rows[:limit] if limit else rows, total=len(rows), next_experiment=action)
