# SPDX-License-Identifier: GPL-3.0-or-later
"""Use a short neck only if the actual filled sheet can support it."""
from copy import deepcopy

from haslam.physics.feeds import pad_currents
from haslam.stage import wire
from haslam.stage.dc_screen import screen, qualify
from haslam.stage.escape import _current_width


def supported(dc, required):
    solved = {r["net"] for r in dc["results"] if r["state"] == "nominal"}
    return not dc["over_limit"] and set(required) <= solved


def planar_proposal(board, branches, external, strategy, *, compact):
    """A proposal to avoid a single bottleneck barrel. Verify actual current sharing afterwards."""
    from haslam.route.critical_physics import via_current
    from haslam.stage.escape import _spec, compact_via
    out = set()
    if strategy in (None, "pilot"):
        return out
    if strategy not in ("internal", "all"):
        raise ValueError("unexpected planar strategy")
    for net, amps in branches.items():
        _, size, drill = _spec(board, net)
        if compact:
            _, drill = compact_via(board.rules, size, drill)
        if amps > via_current(drill) and (strategy == "all" or net not in external):
            out.add(net)
    return out


def flexible(src, dst, cells, full, facts, checks, *, approach=None, compact=False, planar_strategy=None):
    from stage_synth import boundary_currents, measured_quotes, export
    from haslam.board.kicad_file import load
    contract = checks.contract(full, cells)
    currents = boundary_currents(full, {r for _, r in contract.parts}, contract.external, facts, include_internal=True)
    pilot = dst.with_suffix(".pilot.kicad_pcb")
    try:
        wire.spread_pose(src, pilot, cells, original=full, silk=True, corridor=True)
    except ValueError as exc:
        if "no distinct expanded" not in str(exc):
            raise
        pilot = src
    # A switch node with a test pad outside the stage can have zero exit
    # current but high local current. Size the branches and the exit separately.
    branches = boundary_currents(full, {r for _, r in contract.parts}, set(), facts, include_internal=True)
    planar = planar_proposal(load(str(pilot)), branches, contract.external, planar_strategy, compact=compact)
    lanes = wire.route(pilot, dst, cells, full, currents, checks, grid=.075, approach=approach,
                       adaptive=True, compact=compact, planar=planar)
    required = set(lanes["constricted"])
    exits = lanes["nets"]
    plan = pad_currents(full, facts)
    board = load(str(dst))
    required.update(t.net for t in board.tracks if t.width + 1e-4 < _current_width(board, branches.get(t.net), t.layer))
    constricted = sorted(required)
    fills = checks.fills(dst)
    dc = qualify(screen(board, fills, exits, plan))
    grew = False
    if not supported(dc, required):
        # Let the fill carry current through the throat where space permits.
        expanded = dst.with_suffix(".spread.kicad_pcb")
        exits = deepcopy(exits)
        from haslam.stage.dc_screen import width_feedback
        targets = width_feedback(dc["results"], board.tracks)
        for net in targets:
            layers = {t.layer for t in board.tracks if t.net == net}
            if planar_strategy:
                # Zones are clipped at both margins. Reserve one manufacturing
                # line width per side for the spreading trial.
                targets[net] += 2 * board.rules.track_min
            targets[net] = max(targets[net], *(_current_width(board, branches.get(net), l) for l in layers))
        board, fills = wire.overlaid(dst, expanded, cells, full, checks, exits, targets=targets, approach=approach)
        dst, grew = expanded, True
        required = set(required) | {r["net"] for r in dc["results"] if r["state"] == "nominal"}
        dc = qualify(screen(board, fills, exits, plan))
    bypass = {r["net"] for r in dc["results"] if r["external"] and r.get("max_via_util", 0.) > 1}
    if bypass and bypass == set(dc["over_limit"]):
        from haslam.route import critical_write
        other = dst.with_suffix(".bypass.kicad_pcb")
        critical_write.stage(dst, other.parent, other.stem)
        required.update(r["net"] for r in dc["results"] if r["state"] == "nominal")
        driven = {pin for pin, amps in plan.items() if amps}
        board, fills = wire.movable_ports(other, cells, full, checks, exits, approach=approach,
                                          relocate=bypass, bypass=dict.fromkeys(bypass, driven))
        dst = other
        dc = qualify(screen(board, fills, exits, plan))
    if not supported(dc, required):
        missing = set(required) - {r["net"] for r in dc["results"] if r["state"] == "nominal"}
        raise ValueError(f"nominal copper overload {dc['over_limit']} or missing DC coverage {sorted(missing)} on narrow branch")
    for e in exits:
        p = e["port"]
        if p["w_mm"] + .0001 < _current_width(board, currents.get(e["net"]), p["layer"]):
            raise ValueError("current width not restored at exit")
    quotes = measured_quotes(dst, [c["id"] for c in cells], facts, dst.with_suffix(".interface-drc.json"), fills=fills)
    m = export(dst, cells, quotes, 1., outside_of=full, interface=dict(nets=exits), fills=fills)
    m.update(interface_policy=dict(method="wire", adaptive=True, compact=compact, reservoir=grew,
                                   constricted=constricted, planar=sorted(planar), bypass=sorted(bypass)),
             dc_screen=dc, capacity_verified=False)
    return m, dst


def recover(doc, dest):
    """Add a final search to the unresolved groups of a saved campaign."""
    import json
    import time
    from pathlib import Path
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage.interface import InterfaceChecks
    from haslam.stage.options import operating_facts
    from stage_synth import wire_option, source_circuit
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    work = src.parent/"stage.work"
    full = source_circuit(src, load(str(work/"board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]:s for s in build(full, facts=False)["structures"]}
    checks = InterfaceChecks()
    dest.mkdir(exist_ok=True, parents=True)
    for i, row in enumerate(data["groups"]):
        if "error" not in row:
            continue
        cells = [by[k] for k in row["cells"]]
        out = dest/f"g{i}"
        out.mkdir(exist_ok=True)
        source = work/f"g{i}"
        errors = [r.get("error","") for r in [row, *row.get("retries",[])]]
        retry = any("walled after refill" in msg for msg in errors)
        flex = any("blocked" in msg or "nominal copper" in msg for msg in errors)
        plans = ([(wire_option, "alone.kicad_pcb")] if retry else [])
        if flex:
            plans.extend([(flexible, "cell-0-parent-0/t0/poses.kicad_pcb"), (flexible, "alone.kicad_pcb")])
        for j, (method, name) in enumerate(plans):
            pose = source/name
            if not pose.exists():
                continue
            start = time.monotonic()
            attempt = dict(pose=pose.stem, method=method.__name__)
            row.setdefault("retries", []).append(attempt)
            try:
                m, path = method(pose, out/f"candidate-{j}.kicad_pcb", cells, full, facts, checks)
                m["source"] = dict(board=str(src), stage_board=str(path))
                data["modules"].append(m)
                row["initial_error"] = row.pop("error")
                row.update(verification=m["verification"], ports=len(m["ports"]), capacity_verified=False)
                break
            except Exception as exc:
                attempt["error"] = f"{type(exc).__name__}: {exc}"[:500]
            finally:
                attempt["seconds"] = time.monotonic()-start
                print(i,attempt,flush=True)
    data["failed"] = [r for r in data["groups"] if "error" in r]
    (dest/"stage.json").write_text(json.dumps(data))
