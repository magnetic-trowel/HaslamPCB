# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Attach Stage 12 source witnesses as separate, negative-only evidence."""

from . import cycle_supply


def scenarios(cases, point, buck, hz):
    """Only impedance and rating assumptions come from the request."""
    if not isinstance(cases, dict) or not cases:
        raise ValueError("supply_cases needs named scenarios")
    winding, port = ("output_A", "input_A") if buck else ("input_A", "output_A")
    result = {}
    for key, item in cases.items():
        if not isinstance(item, dict) or set(item) - {
            "category",
            "evidence",
            "case",
            "additional_H",
            "source_limit_A",
            "branch_limits_A",
        }:
            raise ValueError("unknown supply parameter")
        values = item["case"]
        if not isinstance(values, dict) or set(values) != {
            "resistance_ohm",
            "inductance_H",
            "capacitance_F",
        }:
            raise ValueError(
                "provide only resistance_ohm, inductance_H and capacitance_F"
            )
        result[key] = dict(
            item,
            case=dict(
                values,
                winding_A=point[winding],
                port_A=point[port],
                ripple_pp_A=point["ripple_pp_A"],
                frequency_Hz=hz,
            ),
        )
    return result


def witnesses(export, request, points, hz, *, retain=None):
    try:
        table = cycle_supply.extract(
            export, extra=request.get("extra_bypass_pairs", ())
        )
        if retain is not None:
            retain(table)
        # Keep the identity and mesh evidence. Do not serialize the response matrices.
        result = {
            "mesh": {
                k: table[k]
                for k in (
                    "mesh",
                    "patterns",
                    "isolated",
                    "rail",
                    "ground",
                    "buck",
                    "rail_ids",
                    "exits",
                    "active_nodes",
                    "requested_pitch_mm",
                )
            },
            "verified": False,
        }
        for label, point in points.items():
            if point and point.get("state") != "unknown":
                args = scenarios(request["supply_cases"], point, table["buck"], hz)
                if not request.get("rebalance_supply") and any(
                    "branch_limits_A" in a for a in args.values()
                ):
                    raise ValueError("branch limits require rebalance_supply")
                result[label] = cycle_supply.envelope(table, args)
                if request.get("rebalance_supply"):
                    from .thermal_witness import enrich

                    enrich(table, args, result[label])
        return result
    except (KeyError, TypeError, ValueError, ArithmeticError, RuntimeError) as exc:
        return {"verified": False, "error": str(exc)}


def review(coarse, fine):
    """Probe alarms stay visible without rewriting requirements. No clearance."""
    vetoes, alerts, incomplete = [], [], []
    result = {
        "verified": False,
        "required_vetoes": vetoes,
        "probe_alerts": alerts,
        "incomplete": incomplete,
        "thermal_rebalanced": False,
    }
    try:
        comparison = cycle_supply.mesh_comparison(coarse["mesh"], fine["mesh"])
        result["mesh"] = comparison
        if comparison["state"] != "more_nodes":
            incomplete.append(
                "no sheet refinement on " + ", ".join(comparison["stalled"])
            )
    except (KeyError, ValueError) as exc:
        incomplete.append("mesh comparison unavailable: " + str(exc))
    for mesh, record in (("coarse", coarse), ("fine", fine)):
        if "error" in record:
            incomplete.append(record["error"])
        if "requested" not in record:
            incomplete.append("missing requested point")
        for label in ("requested", "thermal_edge"):
            if label not in record:
                continue
            row = record[label]
            omitted = row["omitted_cell_caps"]
            if omitted:
                incomplete.append("omitted capacitors: " + ", ".join(omitted))
            for case in row["cases"]:
                key = f"{mesh}/{label}/{case['name']}"
                required = case["category"] == "required"
                if (
                    not case.get("converged")
                    or case["state"] in ("unresolved", "unsupported", "unknown_limit")
                    or case.get("witness_section_state") == "unresolved"
                ):
                    incomplete.append(key)
                if (
                    case["state"] == "over_limit"
                    or case.get("witness_section_state") == "over_limit"
                ):
                    target = vetoes if required else alerts
                    target.append(
                        {
                            "point": key,
                            "source_rms_A": case.get("worst_rms_A"),
                            "via_ratio": case.get("witness_peak_utilization"),
                        }
                    )
    result["incomplete"] = list(dict.fromkeys(incomplete))
    return result
