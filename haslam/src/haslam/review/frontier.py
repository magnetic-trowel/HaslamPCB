# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative partial order on explicit physical axes from full reports."""
import math
from pathlib import Path

from .summary import digest, mesh_stalled, read_json


def axis_row(report, section, key, metric):
    """Both the direct frontier and portfolio replay must see the same physical samples."""
    if section=="results":
        return report["results"].get(key,{})
    rows = report.get("checks",{}).get(section,{})
    if section=="heat" and metric=="contact_rise_K":
        def contact(level):
            values = level.get(metric,{})
            return dict(level,contact_rise_K=values.get(key))
        board = rows.get("board",{})
        return dict(contact(board),refinement=contact(board.get("refinement",{})))
    return rows.get(key,{})


def _ranges(report, axes):
    out, pitches = [], []
    repeated = False
    for section, key, metric in axes:
        row = axis_row(report,section,key,metric)
        if section == "loops" and row.get("unverified_links"):
            raise ValueError("verify external loop links")
        if section == "returns":
            from .returns import concerns
            if concerns(row).get("unverified"):
                raise ValueError("conditional return coverage")
            samples = [row[metric]]
        else:
            fine = row["refinement"]
            if section=="heat" and not fine.get("error"):
                if any(s.get("area_distributed_induced_W") for s in (row,fine)):
                    raise ValueError("unresolved spatial distribution of induced heat")
                if row.get("mesh_sha256")==fine.get("mesh_sha256") or not fine.get("denser"):
                    repeated = True
            if fine.get("sign_reversal"):
                raise ValueError("sign reversal across refinement")
            # Keep checking all axes. A repeated mesh must never mask missing
            # measurements just because it came first in the manifest.
            if mesh_stalled(fine) or ("nodes" in row and fine.get("nodes") == row["nodes"]):
                repeated = True
            pitches.append((row.get("pitch_mm"), fine.get("pitch_mm")))
            samples = [row[metric], fine[metric]]
            for level in (row,fine):
                if section == "loops":
                    samples.extend(level.get("kernel_intervals",{}).get(metric,()))
                if metric in level.get("grid_check",{}):
                    samples.append(level["grid_check"][metric])
        if not all(type(x) in (int, float) and math.isfinite(x) for x in samples):
            raise ValueError("invalid sample")
        if min(samples) < 0 < max(samples):
            raise ValueError("sign reversal across refinement")
        out.append([min(map(abs, samples)), max(map(abs, samples))])
    return out, pitches, repeated


def _dominates(a, b):
    # Overlapping intervals are unresolved. Equal ranges are not proof of
    # equality except for identical point measurements.
    return (all(x[1] <= y[0] for x,y in zip(a,b))
            and any(x[1] < y[0] for x,y in zip(a,b)))


def intent_issues(report):
    """Legacy preflight data alone cannot demonstrate a post-edit recheck."""
    stamp = report.get("inspect",{}).get("intent_sha256")
    if "intent" in report:
        if (not isinstance(report["intent"],dict) or not isinstance(report.get("intent_conflicts"),list)
                or stamp is not None and stamp!=digest(report["intent"])):
            return ["rerun review with the original intent"]
        return report["intent_conflicts"]
    if stamp is not None and stamp!=digest({}):
        return ["rerun review with the original intent"]
    return []


def compare(reports, axes):
    allowed = {"results": {"drop_V", "loss_W", "rise_K", "j_eff_A_mm2", "concentration_W_A2_mm4"},
               "returns": {"uncovered_mm"},
               "heat": {"peak_rise_K", "contact_rise_K"},
               "sense": {"sense_V"},
               "loops": {"drive_area_mm2", "drive_resistance_ohm","drive_copper_nH", "mutual_nH","copper_partial_nH",
                         "shared_ohm", "magnetic_V", "shared_V"}}
    if not isinstance(axes, list) or not axes or any(
            not isinstance(a, list) or len(a) != 3 or not all(isinstance(k, str) for k in a)
            or a[2] not in allowed.get(a[0], ())
            or (a[0]=="heat" and a[2]=="peak_rise_K" and a[1]!="board") for a in axes):
        raise ValueError("supply explicit [section, name, metric] axes. "
                         "Use [heat, board, peak_rise_K] or [heat, reference, contact_rise_K] "
                         "for board heat and [results, net, rise_K] for per-net film cooling")
    if not isinstance(reports, dict) or len(reports) < 2:
        raise ValueError("supply two or more named full reports")
    groups = {}
    unresolved, retryable, legacy = {}, [], []
    for name, r in reports.items():
        if not isinstance(r, dict) or r.get("schema") != "haslam.review.dc/1":
            raise ValueError("use full review reports")
        c = r["connectivity"]
        conflicts = intent_issues(r)
        if conflicts:
            unresolved[name] = "unresolved intent: "+str(conflicts[0])
            continue
        terminals = {k: sorted(p for group in groups_ for p in group)
                     for k, groups_ in c["terminal_groups"].items()}
        if not r.get("design_sha256"):
            legacy.append(name)
        if not r.get("preserved_sha256"):
            unresolved[name] = "rerun review to fingerprint protected geometry and locks"
            continue
        zones = r.get("zone_layers")
        if not isinstance(zones, list) or any(not isinstance(z, dict) for z in zones):
            unresolved[name] = "rerun review to verify saved fill coverage"
            continue
        incomplete = [z for z in zones if z.get("status") != "saved_unverified"]
        if incomplete:
            z = incomplete[0]
            unresolved[name] = (f"{z.get('status') or 'unknown'} fill on {z.get('net') or '(no net)'} "
                                f"{z.get('layer', '?')} zone {z.get('id', '?')}")
            continue
        if any("error" in row or "error" in row.get("refinement", {})
               for row in r["results"].values()):
            unresolved[name] = "resolve requested load failures"
            continue
        if any("error" in row for rows in r.get("checks", {}).values() for row in rows.values()):
            unresolved[name] = "resolve requested check failures"
            continue
        if c["possible_shorts"] or c["split_nets"] or c["refill_required"]:
            unresolved[name] = "resolve contacts, split nets or stale pours"
            continue
        try:
            ranges, pitches, repeated = _ranges(r, axes)
        except (KeyError, TypeError, ValueError) as exc:
            unresolved[name] = f"missing or uncertain measurement ({exc})"
            continue
        if repeated:
            unresolved[name] = "unchanged node count or incomplete mesh refinement"
            retryable.append(name)
            continue
        signature = digest([r["solver_version"], r["loads_sha256"], r.get("checks_sha256"),
                            r["assumptions"], terminals, r.get("design_sha256"), r["preserved_sha256"], pitches])
        if "intent" in r:
            signature = digest([signature,r["intent"]])
        groups.setdefault(signature, {})[name] = dict(board_sha256=r["board_sha256"], ranges=ranges,
                                                     design_sha256=r.get("design_sha256"),
                                                     preserved_sha256=r["preserved_sha256"],
                                                     conditional_nets=c["conditional_nets"])
        if c.get("fill_precision"):
            groups[signature][name]["fill_precision"] = c["fill_precision"]
    for group in groups.values():
        for name, row in group.items():
            row["dominated_by"] = [k for k, other in group.items() if k != name
                                   and not (other.get("fill_precision") or row.get("fill_precision"))
                                   and _dominates(other["ranges"], row["ranges"])]
    return dict(schema="haslam.review.frontier/1", axes=axes, groups=groups, unresolved=unresolved,
                retryable=retryable, design_unverified=legacy,
                coverage="Minimize magnitudes on selected axes within each matched group. "
                         "Legacy reports without design fingerprints require manual design matching. "
                         "Mesh samples are not bounds. Check saved fills, operating intent and native DRC.")


def load(path):
    data = read_json(path)
    if not isinstance(data, dict) or set(data) != {"axes", "reports"} or not isinstance(data["reports"], dict):
        raise ValueError("expected reports and axes")
    return compare({k: read_json(path.parent/Path(p))
                    for k,p in data["reports"].items()}, data["axes"])
