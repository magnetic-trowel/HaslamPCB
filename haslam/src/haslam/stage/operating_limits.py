# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-route conditional operating limits. Never change intent or the selected layout."""

import hashlib
import itertools
import json
import math
from copy import deepcopy
from pathlib import Path

from haslam.route.critical_modules import DT_MAX_K

SCHEMA = "haslam.operating-limits/1"

# what a model or its inputs can fail with: a missing or unsupported input (ValueError, its subclasses FactsError,
# thermal.MissingInput, physics' Unsupported), a numerical failure (ArithmeticError) or an unreadable file (OSError).
# They are recorded as missing evidence; any other exception is a bug and is reported as one (state internal_error).
MODEL_ERRORS = (ValueError, ArithmeticError, OSError)


def number(value):
    if (
        isinstance(value, bool)
        or not isinstance(value, (int, float))
        or not math.isfinite(value)
    ):
        raise ValueError("expected a finite number")
    return float(value)


def boundary(evaluate, low, high, requested, resolution, steps=8):
    """Find the first observed loss of feasibility. Do not cross holes in evidence."""
    low, high, requested, resolution = map(number, (low, high, requested, resolution))
    if not low <= requested <= high or high <= low or resolution <= 0 or steps < 2:
        raise ValueError("invalid scan or request outside domain")
    samples = {}

    def probe(x):
        if x not in samples:
            samples[x] = evaluate(x)
        return samples[x]["state"]

    grid = sorted(
        {
            requested,
            low,
            high,
            *(low + (high - low) * i / steps for i in range(1, steps)),
        }
    )
    for x in grid:
        probe(x)
    # A coarse sweep may jump directly from DCM to overload. Probe the
    # unsupported boundary before concluding that no usable sample exists.
    for left, right in itertools.pairwise(grid):
        if probe(left) == "unknown" and probe(right) == "exceeds":
            while right - left > resolution:
                mid = (left + right) / 2
                if mid in (left, right) or probe(mid) == "within_model":
                    break
                if probe(mid) == "unknown":
                    left = mid
                else:
                    right = mid
    grid = sorted(samples)
    valid = [x for x in grid if probe(x) == "within_model"]
    out = {
        "domain": [low, high],
        "requested": requested,
        "at_request": samples[requested],
        "limit": None,
        "bracket": None,
        "resolution": resolution,
        "state": "unresolved",
    }
    if not valid:
        if all(probe(x) == "exceeds" for x in grid):
            out["state"] = "no_sample_within_limits"
    else:
        first, last = valid[0], valid[-1]
        out.update(first_observed_within=first, highest_observed_within=last)
        if any(probe(x) != "within_model" for x in grid if first < x < last):
            out["state"] = "disconnected_or_unknown"
        elif last == high:
            out["state"] = "search_ceiling_reached"
        else:
            right = grid[grid.index(last) + 1]
            while probe(right) == "exceeds" and right - last > resolution:
                mid = (right + last) / 2
                if mid in (last, right):
                    break
                if probe(mid) == "within_model":
                    last = mid
                else:
                    right = mid
            out.update(
                highest_observed_within=last,
                edge=samples[last],
                next_point=samples[right],
            )
            if probe(right) == "exceeds" and right - last <= resolution:
                out.update(state="bracketed", limit=last, bracket=[last, right])
    out["samples"] = [[x, samples[x]["state"]] for x in sorted(samples)]
    return out


def point(result, rise, barrel=False):
    if result["state"] not in ("conditional", "estimated"):
        return {"state": "unknown", "reason": result["state"]}
    peak = number(result["peak_rise_K"])
    total = number(result["total_W"])
    if total < 0 or abs(number(result["energy_residual_W"])) > 1e-6 * max(total, 1):
        return {"state": "unknown", "reason": "thermal energy mismatch"}
    failures = []
    if peak > rise:
        failures.append("board_rise")
    margins = {}
    for ref, p in result["packages"].items():
        margins[ref] = number(p["limit_C"]) - number(p["junction_C"])
        if margins[ref] < 0:
            failures.append("package:" + ref)
    out = {
        "peak_rise_K": peak,
        "rise_margin_K": rise - peak,
        "total_W": total,
        "failures": failures,
        "copper_W": number(result["copper_W"]),
    }
    if margins:
        ref = min(margins, key=margins.get)
        out.update(
            limiting_package=ref,
            package_margin_K=margins[ref],
            limiting_package_C=result["packages"][ref]["junction_C"],
        )
    unresolved = False
    if barrel:
        audit = result["barrels"]
        unresolved = audit["state"] not in (
            "screened",
            "no_barrels",
            "over_limit",
        ) or bool(audit["unresolved_nets"])
        if audit["max_utilization"] is not None:
            out["max_barrel_rms_ratio"] = number(audit["max_utilization"])
            if out["max_barrel_rms_ratio"] > 1:
                failures.append("via_rms")
        out.update(
            input_A=result["input_A"],
            output_A=result["output_A"],
            winding_peak_A=result["peak_A"],
            ripple_pp_A=result["ripple_pp_A"],
        )
    if unresolved:
        out["reason"] = "unresolved via sections"
    return dict(
        out,
        state="exceeds" if failures else "unknown" if unresolved else "within_model",
    )


def at_ambient(plan, ambient):
    # Keep slopes referenced to absolute temperature. Scene rebuilds sink offsets.
    p = dict(plan, parts=deepcopy(plan["parts"]), ambient=ambient)
    for part in p["parts"].values():
        part["W"] += part["slope"] * (ambient - plan["ambient"])
        if part["W"] < 0:
            raise ValueError("negative extrapolated power")
    return p


def copper_limits(rows):
    """Scale a fixed distribution only. Upstream and downstream loads remain coupled."""
    limits = {}
    unknown = []
    for row in rows:
        if row["state"] != "nominal":
            unknown.append(row["net"])
            continue
        rise = number(row["rise_K"])
        via = number(row.get("max_via_util", 0.0))
        if rise < 0 or via < 0:
            raise ValueError("negative path result")
        ratio = max(math.sqrt(rise / DT_MAX_K), via)
        if ratio > 0:
            limits[row["net"]] = {
                "scale": 1 / ratio,
                "drop_mV": row["drop_mV"],
                "rise_K": rise,
                "constraint": "via" if via >= math.sqrt(rise / DT_MAX_K) else "trace",
            }
    over = [net for net, v in limits.items() if v["scale"] < 1]
    return {
        "state": "exceeds"
        if over
        else "unknown"
        if unknown or not limits
        else "within_model",
        "unresolved": unknown,
        "over_limit": over,
        "by_net": limits,
        "scope": "DC only, scale all injections in proportion, fixed splits",
    }


def fixed(scene, rise, span):
    """Reuse the actual sheet map and thermal network, rebuilding ambient offsets."""
    from copy import copy

    from .thermal import sink_temperature

    bad = [r["net"] for r in scene.rows if r["state"] != "nominal"]
    plan = scene.plan
    if (
        scene.isolated
        or scene.unknown
        or scene.missing
        or bad
        or plan.get("shortfalls")
    ):
        return {
            "state": "unknown",
            "reason": "incomplete packages, loads or sheets",
            "unresolved_nets": bad,
        }
    if not (scene.p.any() or scene.q.any()):
        return {"state": "unknown", "reason": "no modeled excitation"}
    if any("region" in s for s in plan["sinks"]) and len(scene.temps) != sum(
        "region" in s for s in plan["sinks"]
    ):
        return {"state": "unknown", "reason": "unmapped sink"}
    network = scene._network()

    def solve(t):
        trial = copy(scene)
        trial.plan = at_ambient(plan, t)
        trial.p = scene.p + scene.s * (t - plan["ambient"])
        trial.temps = [sink_temperature(i, s, plan["vals"], t) for i, s in enumerate(plan["sinks"]) if "region" in s]
        return point(trial.solve_sources(network), rise)

    out = boundary(solve, *span, plan["ambient"], 0.25, steps=4)
    return {
        "state": out["at_request"]["state"],
        "ambient_C": out,
        "actual_pitch_mm": scene.grid.pitch,
        "dc_over_limit": [r["net"] for r in scene.rows if r.get("over_limit")],
    }


def converter(
    board, fills, plan, cell, op, dev, request, rise, span, mesh, *, jobs=None
):
    """One fixed export geometry. Vary one axis per solve, holding the other fixed."""
    from . import cycle_export, thermal

    lo, hi = map(number, request["search_A"])
    if lo <= 0 or not lo <= op["I"] <= hi or hi <= lo:
        raise ValueError("positive search_A must contain requested current")
    if (
        op.get("I_switch") is not None
        and (op.get("sources") or {}).get("I_switch_A") != "class prior"
        and (
            cell["class"] != "buck"
            or not math.isclose(op["I_switch"], op["I"])
            or request.get("switch_tracks_output") is not True
        )
    ):
        raise ValueError("independent switch current cannot be rescaled")
    export = cycle_export.Export(
        board,
        fills,
        cell,
        plan,
        feed=request["feed"],
        load=request["load"],
        split=request.get("split"),
        **mesh,
    )
    # This cache lives for one fixed board, grid, sink pattern and package contact set.
    networks = []

    def network(*a, **kw):
        if not networks:
            networks.append(thermal.Thermal(*a, **kw))
        return networks[0]

    seen = {}
    injections = {}

    def solve(t, i):
        if (t, i) not in seen:
            p = at_ambient(plan, t)
            operating = dict(op, I=i)
            if cell["class"] == "buck" and op.get("I_switch") is not None:
                operating["I_switch"] = i
            r = export.solve(
                p, operating, dev, network_factory=network, tolerance_W=1e-6
            )
            seen[t, i] = point(r, rise, True)
            if "mean_injection" in r:
                injections[t, i] = r["mean_injection"]
            if "pitch_mm" in r:
                seen[t, i]["actual_pitch_mm"] = r["pitch_mm"]
        return seen[t, i]

    t, i = plan["ambient"], op["I"]
    current = boundary(lambda x: solve(t, x), lo, hi, i, 0.01)
    ambient = boundary(lambda x: solve(x, i), *span, t, 0.25, steps=4)
    from . import dc_screen

    def copper_case(load):
        flow = injections.get((t, load))
        if not flow:
            return {"state": "unknown"}
        rows = dc_screen.screen(
            export.mesh.board, fills, [], flow, pitch=mesh["sheet_pitch"]
        )
        return dict(output_A=load, **copper_limits(rows))

    electrical = {"requested": copper_case(i)}
    if current["limit"] is not None:
        electrical["thermal_edge"] = copper_case(current["limit"])
    curve = []
    for temp in request.get("ambient_cases_C", []):
        temp = number(temp)
        if not span[0] <= temp <= span[1]:
            raise ValueError("ambient case outside search domain")
        curve.append(
            {
                "ambient_C": temp,
                "output_A": boundary(lambda x, at=temp: solve(at, x), lo, hi, i, 0.01),
            }
        )
    extra = {}
    if "supply_cases" in request:
        from .source_veto import witnesses

        points = {
            "requested": current["at_request"],
            "thermal_edge": current.get("edge")
            if current["limit"] is not None
            else None,
        }
        tables = []
        extra["supply"] = witnesses(
            export, request, points, op["f"], retain=tables.append
        )
        if request.get("rebalance_supply"):
            from .supply_heat import sweeps

            job = {
                "export": export,
                "plan": plan,
                "op": op,
                "dev": dev,
                "request": request,
                "witnesses": extra["supply"],
                "rise": rise,
                "network": network,
                "tables": tables,
            }
            if jobs is not None:
                jobs.append(job)
            else:
                extra["fixed_impedance"] = sweeps(**job)
    return {
        **extra,
        "state": solve(t, i)["state"],
        "output_A": current,
        "ambient_C": ambient,
        "mean_paths": electrical,
        "current_at_ambient": curve,
        "scope": "single CCM export with fixed shares, thermal and driven via RMS only",
        "solved_points": len(seen),
        "device_prior": {
            "dcr_ohm": dev["dcr"],
            "ron_ohm": dev["ron"],
            "vf_V": dev["vf"],
        },
    }


def ideal_bound(plan, kind, op, dev, rise):
    """The increasing conduction floor can exclude current, never authorize it."""
    from .cycle_export import cooling_floor

    def floor(i):
        return cooling_floor(plan, kind, dict(op, I=i), dev, goal=rise)

    result = floor(op["I"])
    # For these supported topologies conduction is at least quadratic in
    # winding current. No device is run at the hypothetical ceiling.
    from haslam import materials

    resistance = dev["dcr"] * (
        1 + materials.ALPHA_CU * (plan["ambient"] - materials.T_REF_C)
    )
    right = math.sqrt(2 * plan["h"] * plan["area"] * 1e-6 * rise / resistance)
    if kind == "boost":
        right *= op["V_in"] / op["V_out"]
    left = 0.0
    for _ in range(36):
        mid = (left + right) / 2
        try:
            excluded = floor(mid)["state"] == "additional_cooling"
        except ValueError as exc:
            if str(exc) != "no passive power balance":
                raise
            excluded = True
        if excluded:
            right = mid
        else:
            left = mid
    result["ideal_upper_bound_A"] = right
    return result


def feedback(report):
    advice = []
    if report.get("host_blockers"):
        advice.append(
            "Resolve host checks before treating any operating point as usable."
        )
    if report.get("cooling", {}).get("state") == "additional_cooling" or any(
        b["state"] == "additional_cooling"
        for b in report.get("individual_bounds", {}).values()
    ):
        advice.append(
            "Spreading alone cannot meet the rise target in this model. Check lower-loss parts, airflow or a measured sink path."
        )
    checks = report.get("checks", {})
    for axis in ("output_A", "ambient_C"):
        v = checks.get(axis, {})
        requested = v.get("at_request", {})
        failures = requested.get("failures", [])
        if "via_rms" in failures:
            advice.append(
                "Rework the overloaded via path and recheck RMS current in each section."
            )
        if "board_rise" in failures:
            advice.append(
                "Reduce dissipated power or improve heat removal at the requested load."
            )
        for f in failures:
            if f.startswith("package:"):
                advice.append(
                    f"Check losses, ratings and thermal path for {f.split(':', 1)[1]}."
                )
        if v.get("state") == "bracketed" and requested.get("state") == "exceeds":
            advice.append(
                "Discuss lower load or ambient requirements, or redesign and rerun. Preserve the original request."
            )
    if report.get("dc", {}).get("over_limit"):
        advice.append(
            "Review trace width and via current on "
            + ", ".join(report["dc"]["over_limit"])
            + "."
        )
    if report.get("missing"):
        advice.append("Supply missing evidence before approving an operating range.")
    return list(dict.fromkeys(advice))


def ambient_span(plan, facts):
    """([low, high] C, basis) of the ambient search when the request states none, from the parts and the facts: up to
    the lowest junction limit of the board's dissipating parts (above it that part exceeds its limit with no heat at
    all, so nothing above can pass), down to the low end of the ambient the facts state, else of the heat band's
    labelled prior (thermal.environment_priors); always containing the requested ambient."""
    from .thermal import environment_priors

    ambient = number(plan["ambient"])
    limits = {ref: number(p["limit_C"]) for ref, p in plan["parts"].items()}
    prior = environment_priors(facts)["T_amb_C"]
    low = min(prior.lo, ambient)
    if limits:
        ref = min(limits, key=limits.get)
        high, top = max(limits[ref], ambient), f"the lowest junction limit, {ref}'s {limits[ref]:g} C"
    else:
        high, top = max(prior.hi, ambient), f"the high end of the ambient ({prior.source})"
    return [low, high], (f"from the low end of the ambient ({prior.source}: {prior.basis}) to {top}")


def assess(board, facts, request, get_fills, mesh):
    from . import cells, cycle, thermal

    plan = thermal.package_plan(board, facts)
    rise = number(request.get("rise_K", DT_MAX_K))
    ambient = number(plan["ambient"])
    if "ambient_search_C" in request:
        span, span_basis = list(map(number, request["ambient_search_C"])), "the request's ambient_search_C"
    else:
        span, span_basis = ambient_span(plan, facts)
    if (
        len(span) != 2
        or not -273.15 < span[0] <= ambient <= span[1]
        or span[0] == span[1]
        or rise <= 0
    ):
        raise ValueError("invalid temperature domain")
    missing = []
    report = {
        "requested": {"ambient_C": ambient, "rise_K": rise},
        "ambient_search_C": {"span": span, "basis": span_basis},
        "missing": missing,
        "film_W_m2K": plan["h"],
        "assumptions": plan["notes"],
        "assumed": plan["assumed"],
        "shortfalls": plan["shortfalls"],
    }
    if plan["unknown"] or plan["shortfalls"]:
        missing.append("complete package powers and delivery at requested loads")
    if not plan["cells"]:
        if set(request) - {"ambient_search_C", "rise_K"}:
            raise ValueError("export request requires a supported converter")
        scene, _, report["mesh"] = thermal.converge(board, get_fills(), plan, **mesh)
        report.update(
            scope="thermal only, fixed sustained loads",
            checks=fixed(scene, rise, span),
            dc=copper_limits(scene.rows),
        )
        return report

    # Ordinary runs often have no connector scenario. Keep per-cell
    # exclusion bounds, without summing competing or cascaded exports.
    if len(plan["cells"]) != 1:
        report["individual_bounds"] = {}
        for c in plan["cells"]:
            if c["class"] not in ("buck", "boost") or c.get("topology") not in (
                None,
                c["class"],
            ):
                continue
            try:
                op = cells._operating_point(board, c, facts)
                if op["sources"].get("I_out_A") == "intent":
                    bound = ideal_bound(
                        plan, c["class"], op, cycle.device(board, facts, c, plan), rise
                    )
                    report["individual_bounds"][c["id"]] = dict(
                        bound, requested_A=op["I"]
                    )
            except MODEL_ERRORS as exc:
                report["individual_bounds"][c["id"]] = {"state": "unknown", "reason": f"{type(exc).__name__}: {exc}"}
        missing.append("joint simultaneous converter load model")
        report["cells"] = [c["id"] for c in plan["cells"]]
        return report
    cell = plan["cells"][0]
    if cell["class"] not in ("buck", "boost") or cell.get("topology") not in (
        None,
        cell["class"],
    ):
        missing.append("supported buck or boost operating model")
        return report
    op = cells._operating_point(board, cell, facts)
    report["requested"].update(
        cell=cell["id"],
        output_A=op["I"],
        input_V=op["V_in"],
        output_V=op["V_out"],
        switching_Hz=op["f"],
        sources=op["sources"],
    )
    if op["sources"].get("I_out_A") != "intent":
        missing.append("explicit output demand in intent")
        return report
    dev = cycle.device(board, facts, cell, plan)
    try:
        report["cooling"] = ideal_bound(plan, cell["class"], op, dev, rise)
    except ValueError as exc:
        report["cooling"] = {"state": "unknown", "reason": str(exc)}
    if not {"feed", "load", "search_A", "cell"} <= request.keys():
        missing.append(
            "explicit cell, physical feed and load pairs, search_A and any repeated-pad split"
        )
        return report
    if request["cell"] != cell["id"]:
        raise ValueError("cell does not match final host")
    if plan["shortfalls"]:
        return report
    try:
        fills = get_fills()
        # Refine both meshes (thermal raster and copper sheet) by halving until two successive levels bracket the
        # same limits within the searches' own resolutions, bounded only by memory (thermal.Grid coarsens and says
        # so; a level no finer than the last stops the refinement).
        levels, level, history = [], dict(mesh), []
        while True:
            jobs = []
            try:
                row = converter(
                    board, fills, plan, cell, op, dev, request, rise, span, level, jobs=jobs
                )
            except MemoryError:
                if not levels:
                    raise
                # the failed allocation is the measurement: keep the levels already solved
                history.append(dict(pitch_mm=level["pitch"], sheet_pitch_mm=level["sheet_pitch"],
                                    state="memory_bound", note="this level ran out of memory"))
                state = "memory_bound"
                break
            pitch = row["output_A"]["at_request"].get("actual_pitch_mm")
            history.append(dict(pitch_mm=pitch, sheet_pitch_mm=level["sheet_pitch"], state=row["state"],
                                output_A_bracket=row["output_A"]["bracket"],
                                ambient_C_bracket=row["ambient_C"]["bracket"]))
            if levels and (pitch is None or pitch >= levels[-1][0]["output_A"]["at_request"].get("actual_pitch_mm", 0)):
                history[-1]["note"] = "memory bound: no finer thermal mesh fits"
                state = "memory_bound"
                break
            levels.append((row, jobs))
            if len(levels) > 1 and meshes_agree(levels[-2][0], row):
                state = "converged"
                break
            level = dict(level, pitch=level["pitch"] / 2, sheet_pitch=level["sheet_pitch"] / 2)
        if len(levels) < 2:
            raise ValueError("no second mesh level fits in memory to check the first")
        (coarse, coarse_jobs), (fine, fine_jobs) = levels[-2], levels[-1]
        jobs = coarse_jobs + fine_jobs
        report["mesh"] = dict(state=state, history=history)
        report["coarse"] = coarse
        report["checks"] = fine
        report["comparison"] = compare_meshes(coarse, report["checks"])
        report["dc"] = report["checks"]["mean_paths"]["requested"]
        if "supply_cases" in request:
            from .source_veto import review

            report["supply_review"] = review(
                coarse["supply"], report["checks"]["supply"]
            )
            if request.get("rebalance_supply"):
                from .supply_heat import attach
                from .thermal_witness import matched

                matched(jobs, (coarse, report["checks"]), report["supply_review"])
                attach(report["supply_review"], coarse, report["checks"])
        report["not_modeled"] = [
            "other rail currents",
            "independent switch drive",
            "DCM",
            "connector pulse sharing",
        ]
    except MODEL_ERRORS as exc:
        missing.append(f"export model: {type(exc).__name__}: {exc}")
    return report


def meshes_agree(coarse, fine):
    """Two mesh levels of the export agree: the same state at the request on both axes, and the same limit within
    the search's own resolution (or no limit on either)."""
    for axis in ("output_A", "ambient_C"):
        a, b = coarse[axis], fine[axis]
        if a["state"] != b["state"] or a["at_request"]["state"] != b["at_request"]["state"]:
            return False
        if (a["limit"] is None) != (b["limit"] is None):
            return False
        if a["limit"] is not None and abs(a["limit"] - b["limit"]) > a["resolution"]:
            return False
    return True


def compare_meshes(coarse, fine):
    """Preserve both estimates. Equal grids and DC conflicts cannot corroborate an edge."""
    rows = [coarse, fine]
    points = [row["output_A"] for row in rows]
    pitches = [p.get("edge", {}).get("actual_pitch_mm") for p in points]
    brackets = [p["bracket"] for p in points]
    result = {
        "thermal_brackets_A": brackets,
        "actual_pitches_mm": pitches,
        "state": "unresolved",
    }
    if None in brackets or None in pitches or pitches[1] >= pitches[0]:
        return result
    if any(
        r["mean_paths"].get("thermal_edge", {}).get("state") != "within_model"
        for r in rows
    ):
        return dict(result, state="DC veto at thermal edge")
    a, b = brackets
    return dict(
        result,
        state="overlap" if max(a[0], b[0]) <= min(a[1], b[1]) else "mesh_sensitive",
        spread_A=abs(a[0] - b[0]),
    )


def summary(report):
    """Compact LLM feedback. Never substitute a conduction bound for a passing current."""
    out = {
        "state": report["state"],
        "verified": False,
        "requested": report.get("requested"),
        "blockers": report.get("host_blockers", []) + report.get("missing", []),
    }
    if "error" in report:
        out["error"] = report["error"]
    if report.get("assumed"):
        # the values the facts do not state, assumed from the parts or labelled priors: what to state to firm them up
        out["assumptions"] = [
            {k: r.get(k) for k in ("subject", "what", "value", "interval", "source", "fact")}
            for r in report["assumed"]
        ]
    checks = report.get("checks", {})
    if "supply_review" in report:
        out["supply_review"] = report["supply_review"]
    if "individual_bounds" in report:
        out["individual_ideal_bounds"] = report["individual_bounds"]
    if "comparison" in report:
        out["current"] = report["comparison"]
    for axis in ("ambient_C", "output_A"):
        if axis in checks:
            scan = checks[axis]
            out[axis] = {
                "state": scan["state"],
                "thermal_bracket": scan["bracket"],
                "failures": scan["at_request"].get("failures", []),
                "next_constraint": scan.get("next_point", {}).get("failures", []),
            }
    if "cooling" in report:
        out["necessary_cooling"] = report["cooling"]
    out["next_actions"] = report.get("next_actions", [])
    return out


def run(
    path,
    *,
    intent=None,
    request=None,
    host=None,
    pitch=0.175,
    sheet_pitch=0.125,
):
    """Report-only boundary. A failed analysis must not damage a finished route.

    pitch, sheet_pitch: the meshes' starting pitches (mm); each is refined until the reported quantities converge,
    bounded only by the memory available (assess, thermal.converge)."""
    out = {
        "schema": SCHEMA,
        "state": "unknown",
        "verified": False,
        "host_blockers": [],
        "not_checked": [
            "component absolute ratings",
            "unmodeled loads and currents",
            "transients and AC parasitics",
            "contact sharing and manufacturing limits",
            "hardware validation",
        ],
    }
    try:
        from haslam.board.kicad_file import load
        from haslam.intent.facts import check_facts, facts_of, sidecar
        from haslam.route.critical_recheck import fills_of

        path = Path(path).resolve()
        out["board_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        if host is None:
            out["host_blockers"].append("external host verdict required")
        else:
            judge = host.get("judge") or {}
            if (
                judge.get("invalid") != 0
                or judge.get("unconnected") != 0
                or "counts" not in judge
                or any(judge["counts"].values())
            ):
                out["host_blockers"].append("missing or failed final judge")
            if (host.get("plane_audit") or {}).get("hazards"):
                out["host_blockers"].append("return plane hazards")
            final = (host.get("stages") or {}).get("final") or {}
            if final and (
                final.get("status") != "connected_after_refill"
                or final.get("unauthorized_vias")
                or any(s.get("unknown_current") for s in final.get("stages", []))
            ):
                out["host_blockers"].append("unverified stage interface or currents")
        ip = Path(intent) if intent else sidecar(path)
        if not ip.is_file():
            raise ValueError("missing operating intent")
        raw = ip.read_bytes()
        out["intent_sha256"] = hashlib.sha256(raw).hexdigest()
        facts = facts_of(json.loads(raw))
        if not facts:
            raise ValueError("missing operating facts")
        check_facts(facts)
        spec = json.loads(Path(request).read_text()) if request else {}
        if not isinstance(spec, dict) or set(spec) - {
            "cell",
            "feed",
            "load",
            "search_A",
            "split",
            "switch_tracks_output",
            "rise_K",
            "ambient_search_C",
            "ambient_cases_C",
            "supply_cases",
            "extra_bypass_pairs",
            "rebalance_supply",
            "sink_trials_W_K",
        }:
            raise ValueError("unknown operating request fields")
        if "extra_bypass_pairs" in spec and "supply_cases" not in spec:
            raise ValueError("extra bypasses require supply cases")
        if "rebalance_supply" in spec and (
            type(spec["rebalance_supply"]) is not bool or "supply_cases" not in spec
        ):
            raise ValueError("rebalance_supply needs boolean and supply_cases")
        if "sink_trials_W_K" in spec and not spec.get("rebalance_supply"):
            raise ValueError("sink trials require rebalance_supply")
        out["scenario"] = spec
        mesh = {"pitch": pitch, "sheet_pitch": sheet_pitch}
        if not all(number(x) > 0 for x in mesh.values()):
            raise ValueError("positive mesh settings required")
        out["mesh_start"] = mesh
        out.update(
            assess(load(str(path)), facts, spec, lambda: fills_of(str(path)), mesh)
        )
        if ip.read_bytes() != raw:
            raise ValueError("intent changed during analysis")
        if out["board_sha256"] != hashlib.sha256(path.read_bytes()).hexdigest():
            raise ValueError("board changed during analysis")
        out["state"] = out.get("checks", {}).get("state", "unknown")
        if any(
            v["state"] == "additional_cooling"
            for v in out.get("individual_bounds", {}).values()
        ):
            out["state"] = "exceeds"
        if out.get("cooling", {}).get("state") == "additional_cooling":
            out["state"] = "exceeds"
        if out.get("dc", {}).get("state") == "exceeds":
            out["state"] = "exceeds"
        if out["state"] == "within_model" and (
            out["host_blockers"]
            or out.get("missing")
            or out.get("dc", {}).get("state") != "within_model"
        ):
            out["state"] = "unqualified"
        out["next_actions"] = feedback(out)
        if "supply_review" in out:
            review = out["supply_review"]
            if review.get("fixed_impedance_thermal"):
                out["next_actions"].append(
                    "Use the ampere sensitivities only to rank small changes near each thermal edge. Replay finite sink paths at demand and check all source and assembly limits."
                )
            if review["required_vetoes"]:
                out["host_blockers"].append(
                    "required supply case overload at indicated points"
                )
            if (
                review["incomplete"]
                or review["required_vetoes"]
                or review["probe_alerts"]
            ):
                out["next_actions"].append(
                    "Bound source impedance, include all effective bypasses and repeat the barrel RMS and electrothermal solves."
                )
            if out["state"] == "within_model":
                out["state"] = "unqualified"
            out["host_blockers"].append(
                "full impedance band has not been rebalanced into heat"
            )
        comparison = out.get("comparison", {}).get("state")
        if comparison is not None and comparison != "overlap":
            out["next_actions"].append(
                "Resolve the DC veto or refine the mesh and check the current range before using a thermal edge."
            )
        if (
            out.get("coarse", {}).get("state") == "exceeds"
            and out["state"] != "exceeds"
        ):
            out["state"] = "unqualified"
            out["host_blockers"].append("coarse grid rejected requested point")
        if out["state"] == "within_model":
            out["state"] = "conditional"
        out["summary"] = summary(out)
        json.dumps(out, allow_nan=False)
    except MODEL_ERRORS as exc:
        # missing or unsupported inputs: actionable, never a pass
        out = {
            "schema": SCHEMA,
            "state": "unknown",
            "verified": False,
            "missing": [f"{type(exc).__name__}: {exc}"],
            "next_actions": [
                "Correct the operating inputs or unresolved model and rerun on the final board."
            ],
        }
    except Exception as exc:  # noqa: BLE001 - a bug: keep the finished route, say so plainly, never as missing input
        import traceback

        out = {
            "schema": SCHEMA,
            "state": "internal_error",
            "verified": False,
            "error": {
                "type": type(exc).__name__,
                "message": str(exc),
                "where": traceback.format_exc(limit=-3).splitlines()[-6:],
            },
            "next_actions": ["Report the internal error; the analysis did not run."],
        }
    if "summary" not in out:
        out["summary"] = summary(out)
    return out


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board")
    parser.add_argument("--intent")
    parser.add_argument("--request")
    parser.add_argument("--output", "-o")
    parser.add_argument("--sheet-pitch-mm", type=float, default=0.125, help="starting sheet pitch (refined)")
    parser.add_argument("--thermal-pitch-mm", type=float, default=0.175, help="starting thermal pitch (refined)")
    args = parser.parse_args()
    report = run(
        args.board,
        intent=args.intent,
        request=args.request,
        sheet_pitch=args.sheet_pitch_mm,
        pitch=args.thermal_pitch_mm,
    )
    text = json.dumps(report, allow_nan=False)
    if args.output:
        Path(args.output).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
