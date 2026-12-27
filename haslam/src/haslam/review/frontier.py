# SPDX-License-Identifier: GPL-3.0-or-later
"""Conservative partial order on explicit physical axes from full reports."""
import json
import math
from pathlib import Path

from .summary import digest


def _ranges(report, axes):
    out = []
    for section, key, metric in axes:
        if section == "results":
            row = report["results"][key]
        else:
            row = report["checks"][section][key]
        if section == "returns":
            if row.get("warnings"):
                raise ValueError("conditional return coverage")
            samples = [row[metric]]
        else:
            fine = row["refinement"]
            if fine.get("same_node_counts") or fine.get("sign_reversal"):
                raise ValueError("unresolved refinement")
            if "nodes" in row and fine.get("nodes") == row["nodes"]:
                raise ValueError("unchanged node count")
            samples = [row[metric], fine[metric]]
        if not all(type(x) in (int, float) and math.isfinite(x) for x in samples):
            raise ValueError("invalid sample")
        out.append([min(map(abs, samples)), max(map(abs, samples))])
    return out


def _dominates(a, b):
    # Overlapping intervals are unresolved. Equal ranges are not proof of
    # equality except for identical point measurements.
    return (all(x[1] <= y[0] for x,y in zip(a,b))
            and any(x[1] < y[0] for x,y in zip(a,b)))


def compare(reports, axes):
    allowed = {"results": {"drop_V", "loss_W", "rise_K"},
               "returns": {"uncovered_mm"},
               "loops": {"drive_area_mm2", "drive_resistance_ohm", "mutual_nH",
                         "shared_ohm", "magnetic_V", "shared_V"}}
    if not isinstance(axes, list) or not axes or any(
            not isinstance(a, list) or len(a) != 3 or not all(isinstance(k, str) for k in a)
            or a[2] not in allowed.get(a[0], ()) for a in axes):
        raise ValueError("supply explicit [section, name, metric] axes")
    if not isinstance(reports, dict) or len(reports) < 2:
        raise ValueError("supply two or more named full reports")
    groups = {}
    unresolved = {}
    for name, r in reports.items():
        if r.get("schema") != "haslam.review.dc/1":
            raise ValueError("use full review reports")
        c = r["connectivity"]
        terminals = {k: sorted(p for group in groups_ for p in group)
                     for k, groups_ in c["terminal_groups"].items()}
        signature = digest([r["solver_version"], r["loads_sha256"], r.get("checks_sha256"),
                            r["assumptions"], terminals])
        if any("error" in row for rows in r.get("checks", {}).values() for row in rows.values()):
            unresolved[name] = "resolve requested check failures"
            continue
        if c["possible_shorts"] or c["split_nets"] or c["refill_required"]:
            unresolved[name] = "resolve contacts, split nets or stale pours"
            continue
        try:
            ranges = _ranges(r, axes)
        except (KeyError, TypeError, ValueError) as exc:
            unresolved[name] = f"missing or uncertain measurement ({exc})"
            continue
        groups.setdefault(signature, {})[name] = dict(board_sha256=r["board_sha256"], ranges=ranges,
                                                     conditional_nets=c["conditional_nets"])
    for group in groups.values():
        for name, row in group.items():
            row["dominated_by"] = [k for k, other in group.items() if k != name
                                   and _dominates(other["ranges"], row["ranges"])]
    return dict(schema="haslam.review.frontier/1", axes=axes, groups=groups, unresolved=unresolved,
                coverage="Minimize magnitudes on selected axes within each matched group. "
                         "Mesh samples are not bounds. Check saved fills, operating intent and native DRC.")


def load(path):
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or set(data) != {"axes", "reports"} or not isinstance(data["reports"], dict):
        raise ValueError("expected reports and axes")
    return compare({k: json.loads((path.parent/Path(p)).read_text(encoding="utf-8"))
                    for k,p in data["reports"].items()}, data["axes"])
