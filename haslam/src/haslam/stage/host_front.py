# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare delivered host alternatives under common, explicit constraints."""
import hashlib
import json
import math
from pathlib import Path

from . import front, host_feeds


def audit(path, modules):
    """Bind Elastic's final audit and forced module variants to this board."""
    path = Path(path)
    report = json.loads((path.parent / "report.json").read_text())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    limits = report["operating_limits"]
    if limits["board_sha256"] != digest:
        raise ValueError("stale delivered board")
    unknown = host_feeds.check_host(report, [host_feeds.tagged(m) for m in modules])
    if report["plane_audit"]["hazards"]:
        raise ValueError("return-plane hazard")
    heat = report["stages"]["final"]["thermal"]
    if heat["state"] != "estimated":
        raise ValueError("unresolved package temperature")
    gaps = []
    if "rise_K" in limits.get("scenario", {}) and heat["peak_rise_K"] > limits["scenario"]["rise_K"]:
        gaps.append("explicit host rise limit")
    if unknown:
        gaps.append("unknown interface currents")
    for k in ("unresolved_rails", "unresolved_packages", "outside_class_limits"):
        if heat[k]:
            gaps.append(k)
    # Retain the legacy report verbatim for traceability. The default rise
    # goal in that report is not a universal constraint for ranking.
    return dict(board_sha256=digest, unknown=unknown, gaps=gaps,
                operating_status=limits["state"], requested=limits["requested"],
                metrics=dict(rise_K=heat["peak_rise_K"], junction_C=heat["junction_C"],
                             host_W=heat["total_W"]))


def archive(rows, *, limits, objectives):
    """Worst-case front under identical loads. Preserve unresolved alternatives separately."""
    if not rows or not objectives or not set(limits) <= set(objectives):
        raise ValueError("missing candidate or incompatible limits")
    if not all(math.isfinite(v) for v in limits.values()):
        raise ValueError("nonfinite limit")
    scope = next(iter(rows.values()))["scope"]
    scores, blocked, feasible = {}, {}, {}
    for name, data in rows.items():
        if data["scope"] != scope:
            raise ValueError("unmatched loads, mesh, conditions or contacts")
        point = {k: data["metrics"][k] for k in objectives}
        if not all(math.isfinite(v) for v in point.values()):
            raise ValueError("missing or nonfinite metric")
        scores[name] = point
        reasons = list(data["gaps"])+[k for k, bound in limits.items() if point[k] > bound]
        if reasons:
            blocked[name] = reasons
        else:
            feasible[name] = point

    def nondominated(points):
        return sorted(i for i, p in points.items() if not any(
            front.dominates(q, p, objectives) for q in points.values()))
    return dict(scores=scores, blocked=blocked, diagnostic=nondominated(scores),
                frontier=nondominated(feasible), verified=False)


def measurements(data, cases, max_relative):
    """Summarize full coherent AC solves, retaining the identity of each load case."""
    from .broadband import spectrum, impedance_peaks
    model, errors, banks, identity = data
    validation = [v["relative"] for v in errors.values() if v["held_out"]]
    if not cases or not validation or not all(math.isfinite(v) and v >= 0 for v in validation) or not 0 < max_relative < math.inf or max(validation) > max_relative:
        raise ValueError("missing scenarios or insufficient field accuracy")
    results, details = {}, {}
    for name, case in cases.items():
        caps = banks[0].parts
        source = case.get("source_RL")
        series = []
        if caps[0] is None:
            if source is None:
                raise ValueError("missing physical source")
            series.append((*source, None))
            caps = caps[1:]
        elif source is not None:
            raise ValueError("no extracted source path")
        scales = case["scales"]
        if isinstance(scales, dict):
            names = banks[0].names[-len(caps):]
            if len(names) != len(scales) or set(names) != set(scales):
                raise ValueError("missing or unexpected capacitor references")
            scales = [scales[name] for name in names]
        series.extend((r,l,x*c) for (c,r,l),x in zip(caps, scales, strict=True))
        result = spectrum(model, series, case["pulses"], fundamental_Hz=case["frequency_Hz"],
                          harmonics=case["harmonics"], resolve_edges=case.get("resolve_edges", False))
        results[name] = dict(ac_copper_W=result["copper_W"], ac_parts_W=result["external_W"],
                             capacitor_A=max(result["branch_rms_A"][-len(caps):]),
                             ripple_V=max(result["vpp_upper_V"]), rms_V=max(result["sink_rms_V"]))
        details[name] = dict(spectrum=result)
        if "edge_upper_V" in result:
            results[name]["edge_ripple_V"] = max(result["edge_upper_V"])
        if "grid_Hz" in case:
            peaks = impedance_peaks(model, series, case["grid_Hz"])
            details[name]["peaks"] = peaks
            results[name]["peak_ohm"] = max(p["peak_ohm"] for p in peaks)
    if any(row.keys() != next(iter(results.values())).keys() for row in results.values()):
        raise ValueError("unmatched impedance coverage")
    return dict(cases=results, details=details, max_relative=max(validation),
                metrics={k:max(x[k] for x in results.values()) for k in next(iter(results.values()))},
                basis=(identity, tuple((b.names,b.parts,b.signature) for b in banks)))


def export_summary(points, *, buck, edge_s):
    """Separate Stage 12 loss accounting from the broadband AC diagnostic. points are the last two levels of the
    export refinement (export_load): the converged pair is the mesh-convergence evidence, metrics the worse of both."""
    if len(points) < 2 or any(p["state"] != "conditional" for p in points):
        raise ValueError("need refined conditional export evidence")
    if len({p["pitch_mm"] for p in points}) < 2:
        raise ValueError("no independent thermal refinement")
    fine = min(points, key=lambda p:p["pitch_mm"])
    gaps = set()
    for point in points:
        if (point["output_A"] != fine["output_A"] or point["terminals"] != fine["terminals"]
                or point["switching_Hz"] != fine["switching_Hz"]):
            raise ValueError("unmatched connector scenario")
        gaps.update("package limit "+ref for ref in point["high_parts"])
        if (point["barrels"]["state"] not in ("screened","no_barrels","over_limit")
                or point["barrels"]["unresolved_nets"]):
            gaps.add("unresolved barrel coverage")
    f = fine["switching_Hz"]
    current = fine["output_A" if buck else "input_A"]
    duty = fine["duty"] if buck else 1-fine["duty"]
    pulse = dict(current_A=current, duty=duty, edge_fraction=edge_s*f,
                 ripple_pp_A=fine["ripple_pp_A"]*(1 if buck else -1), phase_turns=0.)
    metrics = {"export_"+key:max(p[key] for p in points)
               for key in ("conversion_loss_W","junction_C","peak_rise_K")}
    # Legacy via utilization uses the common rise target. Report current
    # directly so a project can supply a qualified via limit independently.
    metrics["barrel_rms_A"] = max((s["rms_A"] for p in points
                                   for s in p["barrels"]["sections"]),default=0.)
    return dict(metrics=metrics, gaps=sorted(gaps), frequency_Hz=f, pulses=[pulse])


_EXPORTS = {}
"""Solved export levels, keyed by board content, terminals and pitch: (point, measured level memory kB)."""


def _export_change(a, b, ambient):
    """Largest relative change between two export levels of the conversion loss and of every package's junction
    rise above ambient; None when the levels resolve different package contacts (not comparable, not converged)."""
    if a["packages"].keys() != b["packages"].keys():
        return None
    pairs = [(a["conversion_loss_W"], b["conversion_loss_W"])]
    pairs += [(a["packages"][r]["junction_C"]-ambient, b["packages"][r]["junction_C"]-ambient) for r in b["packages"]]
    worst = 0.
    for x, y in pairs:
        if x != y:
            if not y:
                return None
            worst = max(worst, abs(x-y)/abs(y))
    return worst


def export_load(path, *, feed, load, split, start_mm):
    """One separately loaded converter with specified physical access, refined to convergence.

    The heat grid and the copper-sheet current solve are both resolutions of the same copper geometry, so they share
    one pitch: it starts at start_mm (the narrowest contact land, resolve()) and halves until the conversion loss and
    every junction rise change by less than broadband.TOL between levels, or until the next level's memory (the last
    level's times the larger of 4, since halving quadruples the cells of every planar grid, and the growth measured
    between the last two levels) is over the memory available (haslam.physics.memory.refuse_over: host, cgroup and
    address-space limits), or until a level's allocation fails. The last two levels are the
    mesh-convergence evidence for export_summary; the levels and the stopping state are returned in "resolution".
    Levels are cached per board content, so repeated calls cost nothing extra."""
    from copy import deepcopy
    from haslam.board.kicad_file import load as read
    from haslam.route.critical_recheck import fills_of
    from . import broadband, cycle_export, thermal, cells, cycle, options
    if not 0 < start_mm < math.inf:
        raise ValueError("invalid start pitch")
    board = read(str(path))
    facts = options.operating_facts(path)
    fills = fills_of(str(path))
    plan = thermal.package_plan(board, facts)
    cell, = plan["cells"]
    op = cells._operating_point(board,cell,facts)
    dev = cycle.device(board,facts,cell,plan)
    chain = (hashlib.sha256(Path(path).read_bytes()).hexdigest(),
             json.dumps(dict(feed=feed, load=load, split=split), sort_keys=True))

    def level(p):
        key = chain+(p,)
        if key not in _EXPORTS:
            rss = broadband._memory_kB("VmRSS")
            broadband._reset_peak()
            test = cycle_export.Export(board,fills,cell,plan,feed=feed,load=load,split=split,
                                       pitch=p,sheet_pitch=p)
            point = test.solve(plan,op,dev)
            del test
            peak = broadband._memory_kB("VmHWM")
            _EXPORTS[key] = (point, (peak-rss) if peak is not None and rss is not None else None)
        point, used = _EXPORTS[key]
        if point["state"] != "conditional":
            raise ValueError(f"export solve {point['state']} at {p} mm")
        return deepcopy(point), used

    from haslam.physics.memory import refuse_over
    pitch = start_mm
    point, used = level(pitch)
    points = [point]
    record = dict(start_mm=start_mm, tol=broadband.TOL, levels=[dict(pitch_mm=pitch, grid_mm=point["pitch_mm"], used_kB=used)])
    growth = 4.0                           # halving the pitch quadruples the cells of every planar grid ...
    while True:
        finer = pitch/2
        need = None if used is None else growth*used
        over = None if chain+(finer,) in _EXPORTS or need is None else \
            refuse_over(need*1024, f"the {finer:g} mm export level")
        if over:
            record.update(state="memory_bound", pitch_mm=pitch, next_need_kB=need, note=over)
            break
        try:
            fine, fine_used = level(finer)
        except MemoryError:                # the allocation itself is the measurement: keep the finished levels
            record.update(state="memory_bound", pitch_mm=pitch, next_need_kB=need,
                          note=f"the {finer:g} mm export level ran out of memory")
            break
        if used and fine_used:             # ... and the LU fill grows faster still: use the growth measured
            growth = max(4.0, fine_used/used)
        used = fine_used
        change = _export_change(points[-1], fine, plan["ambient"])
        record["levels"].append(dict(pitch_mm=finer, grid_mm=fine["pitch_mm"], used_kB=used, change=change))
        points.append(fine)
        pitch = finer
        if change is not None and change < broadband.TOL:
            record.update(state="converged", pitch_mm=pitch, change=change)
            break
    if len(points) < 2:
        raise ValueError(f"no independent thermal refinement: {record['note']}")
    result = export_summary(points[-2:],buck=cell["class"]=="buck",edge_s=op["t_i"])
    result["resolution"] = record
    return result
