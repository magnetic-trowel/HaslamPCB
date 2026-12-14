# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate controlling inductances for current, capacity and board loss."""

from . import cycle_band, cycle_supply


def enrich(table, args, original):
    """Retain partial evidence even when one search cannot close."""
    for row in original["cases"]:
        name = row["name"]
        spec = args[name]
        try:
            rating = cycle_band.envelope(table, {name: spec})["cases"][0]
            row["rating_band"] = {k: v for k, v in rating.items() if k != "witness"}
        except (TypeError, ValueError, KeyError, ArithmeticError, RuntimeError) as exc:
            row["rating_band"] = {"state": "unsupported", "reason": str(exc)}
        # A branch can dominate every via. Preserve the independently
        # controlling span even if its normalized ratio is smaller.
        if spec.get("branch_limits_A") or spec.get("source_limit_A") is not None:
            only_spans = {
                k: v
                for k, v in spec.items()
                if k not in ("source_limit_A", "branch_limits_A")
            }
            try:
                spans = cycle_band.envelope(table, {name: only_spans})["cases"][0]
                row["span_band"] = {k: v for k, v in spans.items() if k != "witness"}
            except (
                TypeError,
                ValueError,
                KeyError,
                ArithmeticError,
                RuntimeError,
            ) as exc:
                row["span_band"] = {"state": "unsupported", "reason": str(exc)}
        try:
            for count in (64, 256, 1024):
                try:
                    result = cycle_band.board_loss(
                        table,
                        additional_H=spec["additional_H"],
                        count=count,
                        **spec["case"],
                    )
                except cycle_supply._InsufficientHarmonics:
                    if count == 1024:
                        raise
                    continue
                if result["converged"]:
                    break
            row["loss_band"] = {k: v for k, v in result.items() if k != "witness"}
        except (TypeError, ValueError, KeyError, ArithmeticError, RuntimeError) as exc:
            row["loss_band"] = {"state": "unsupported", "reason": str(exc)}


def distinct(record):
    """Merge only equal external increments for a single named scenario."""
    selected = {}
    for label in ("requested", "thermal_edge"):
        for row in record.get(label, {}).get("cases", []):
            for objective, w in (
                ("external", row),
                ("rating", row.get("rating_band", {})),
                ("span", row.get("span_band", {})),
                ("loss", row.get("loss_band", {})),
            ):
                if "witness_added_H" not in w:
                    continue
                key = (row["name"], w["witness_added_H"])
                hit = selected.setdefault(
                    key,
                    {
                        "name": row["name"],
                        "category": row["category"],
                        "witness_added_H": key[1],
                        "harmonics": 0,
                        "drivers": [],
                    },
                )
                hit["harmonics"] = max(hit["harmonics"], w["harmonics"])
                hit["drivers"].append(label + "/" + objective)
    return list(selected.values())


def review_bands(review, label, record):
    """A failed enclosure never supplies clearance or hides an observed violation."""
    for tag in ("requested", "thermal_edge"):
        for row in record.get(tag, {}).get("cases", []):
            key = label + "/" + tag + "/" + row["name"]
            rating = row.get("rating_band", {})
            loss = row.get("loss_band", {})
            for kind, band in (("rating", rating), ("loss", loss)):
                if not band.get("converged") or band.get("state") == "unresolved":
                    review["incomplete"].append(key + "/" + kind)
            if "span_band" in row:
                spans = row["span_band"]
                if not spans.get("converged") or spans.get("state") == "unresolved":
                    review["incomplete"].append(key + "/span")
                if spans.get("state") == "over_limit" and spans.get(
                    "control"
                ) != rating.get("control"):
                    group = (
                        "required_vetoes"
                        if row["category"] == "required"
                        else "probe_alerts"
                    )
                    review[group].append(
                        {
                            "point": key + "/span",
                            "ratio": spans["worst_utilization"],
                            "control": spans["control"],
                        }
                    )
            if rating.get("state") == "over_limit":
                target = (
                    "required_vetoes"
                    if row["category"] == "required"
                    else "probe_alerts"
                )
                review[target].append(
                    {
                        "point": key + "/rating",
                        "ratio": rating["worst_utilization"],
                        "control": rating["control"],
                    }
                )
            review.setdefault("fixed_drive_bands", []).append(
                {
                    "point": key,
                    "category": row["category"],
                    "utilization": rating.get("worst_utilization"),
                    "reference_board_W": loss.get("worst_board_W"),
                    "span_utilization": row.get("span_band", rating).get(
                        "worst_utilization"
                    ),
                    "span_added_H": row.get("span_band", rating).get("witness_added_H"),
                    "rating_added_H": rating.get("witness_added_H"),
                    "loss_added_H": loss.get("witness_added_H"),
                }
            )


def branches(rms, limits):
    results = {}
    for key, limit in limits.items():
        i = int(key)
        if (
            str(i) != str(key)
            or not 0 <= i < len(rms)
            or isinstance(limit, bool)
            or not 0 < limit < float("inf")
        ):
            raise ValueError("invalid RMS branch limit")
        lo, hi = rms[i]
        results[str(i)] = (
            "over_limit" if lo > limit else "unresolved" if hi > limit else "screened"
        )
    return results


def hottest(rows):
    """Observed temperature comparisons only. Never mix requirements and probes."""
    result = {}
    for category in ("required", "probe"):
        subset = [
            x
            for x in rows
            if x["category"] == category and x["requested_rise_K"] is not None
        ]
        if not subset:
            continue
        peak = max(subset, key=lambda x: x["requested_rise_K"])
        result[category] = {
            key: peak[key]
            for key in ("point", "drivers", "requested_rise_K", "thermal_bracket_A")
        }
    return result


def common(coarse, fine, frozen):
    """Select once per host. Apply the same absolute circuit on every mesh."""
    points = {}

    def add(name, delta, count, drivers):
        item = points.setdefault(
            (name, delta),
            {"name": name, "witness_added_H": delta, "harmonics": 0, "drivers": []},
        )
        item["harmonics"] = max(item["harmonics"], count)
        item["drivers"].extend(drivers)

    for label, record in (("coarse", coarse), ("fine", fine)):
        for row in distinct(record):
            add(
                row["name"],
                row["witness_added_H"],
                row["harmonics"],
                [label + "/" + d for d in row["drivers"]],
            )
    for case in frozen["challenges"].values():
        add(
            case["parent"],
            case["added_H"],
            512,
            ["matched/" + k for k in case["targets"]],
        )
    return list(points.values())


def matched(jobs, grids, review):
    """Build both jobs before sweeping so no impedance depends on grid choice."""
    from .source_veto import scenarios
    from .supply_heat import sweeps

    if len(jobs) != 2:
        raise ValueError("need both thermal meshes")
    left, right = (g["supply"] for g in grids)
    try:
        cycle_supply.mesh_comparison(left["mesh"], right["mesh"])
        job = jobs[1]
        (table,) = job["tables"]
        args = scenarios(
            job["request"]["supply_cases"],
            grids[1]["output_A"]["at_request"],
            table["buck"],
            job["op"]["f"],
        )
        # Only topology and loss are frozen by this independent 512-term
        # check. Keep every rating on the original cases used for all runs.
        for case in args.values():
            case.pop("branch_limits_A", None)
        frozen = cycle_band.thermal_cases(table, args)
        review["matched_challenges"] = frozen["challenges"]
        for item in frozen["incomplete"]:
            review["incomplete"].append(
                f"matched {item['name']}/{item['target']}: {item['reason']}"
            )
    except (TypeError, ValueError, KeyError, ArithmeticError, RuntimeError) as exc:
        review["incomplete"].append("matched supply cases: " + str(exc))
        frozen = {"challenges": {}}
    selected = common(left, right, frozen)
    for job, grid in zip(jobs, grids, strict=True):
        grid["fixed_impedance"] = sweeps(**job, selected=selected)
