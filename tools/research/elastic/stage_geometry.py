#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay legacy exposed-pad classifications and exercise direct bridge phases.

The input campaign, projects and detailed diagnostics remain private. Use
stage_reconcile.py to independently prove any proposed candidate. A source
clearance violation is a blocker, even when no new errors were introduced.
"""

import argparse
from copy import deepcopy
import json
from pathlib import Path
import time

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.physics.feeds import pad_currents
from haslam.route import critical_write, drc
from haslam.stage import interface, wire
from haslam.stage.dc_screen import qualify, screen, width_feedback
from haslam.stage.options import operating_facts
from haslam.stage.phase_capacity import stress
from stage_flex import flexible
from stage_negotiate import output_audit
from stage_synth import export, measured_quotes, source_circuit, wire_option


def _metrics(s):
    return {r["net"]: r for r in s["results"] if r["state"] != "input_leg"}


def repair_bridge(
    module, full, facts, cells, checks, dest, *, corners=False, approach=None, stress_fn=stress, direct=False
):
    """Restore load-sized contacts and reinforce only excessive thermal paths.

    Keep nominal boundary currents on the returned module. The independently
    tested phase currents and their results travel in phase_stress.
    """
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    src = Path(module["source"]["stage_board"])
    exits = deepcopy(module["escapes"])
    original = {e["net"]: e["port"].get("current_A") for e in exits}
    b = load(str(src))
    start = stress_fn(b, checks.fills(src), cells, facts, exits, corners=corners)
    if start["state"] in ("unresolved", "not_applicable"):
        raise ValueError(f"bridge stress {start['state']}")
    rows = _metrics(start)
    for rec in exits:
        if rec["net"] in rows:
            rec["current_A"] = rec["port"]["current_A"] = rows[rec["net"]]["load_A"]
    narrow = {n for n, r in rows.items() if not r["meets_full_output"]}
    bypass = {
        n: {pin for group in r["terminal"] for pin in group}
        for n, r in rows.items()
        if r.get("max_via_util", 0.0) > 1 or (direct and r.get("over_limit"))
    }
    path = src
    if narrow or bypass:
        path = critical_write.stage(src, dest, "land")
        b, _ = wire.movable_ports(
            path,
            cells,
            full,
            checks,
            exits,
            relocate=narrow | set(bypass),
            bypass=bypass,
            approach=approach,
            driven_layers=direct,
        )
    base = path
    base_exits = deepcopy(exits)
    base_board = load(str(base))
    fills = checks.fills(path)
    state = stress_fn(b, fills, cells, facts, exits, corners=corners)
    history = [start, state]
    targets = {}
    priority = max([z.priority or 0 for z in base_board.zones] + [0])
    while state["state"] == "overload":
        hot = [r for r in state["results"] if r.get("over_limit")]
        if any(r["max_via_util"] > 1 or not r["meets_full_output"] for r in hot):
            # A short relaunch from a nearby track can newly overload a
            # barrel. Retry from the actual terminals, on their own layer.
            if not direct and any(r["net"] not in bypass for r in hot):
                return repair_bridge(
                    module,
                    full,
                    facts,
                    cells,
                    checks,
                    dest / "direct",
                    corners=corners,
                    approach=approach,
                    stress_fn=stress_fn,
                    direct=True,
                )
            raise ValueError("phase needs another layer transition or landing")
        requested = width_feedback(hot, base_board.tracks)
        if set(requested) != {r["net"] for r in hot}:
            raise ValueError("no phase trace for reinforcement")
        for n, width in requested.items():
            # The isolated strip estimate is only the first proposal. Double
            # the affected widths if clipping left a measurable overload.
            targets[n] = max(width, 2 * targets.get(n, 0.0))
        zones = wire.reinforce(base_board, targets, priority)
        path = critical_write.stage(base, dest, f"spread-{len(history) - 1}")
        with critical_write.seeded_uuids(critical_write.uuid_seed(base.read_bytes().hex(), zones)):
            critical_write.append_items(path, path, zones=zones)
        report = path.with_suffix(".interface-drc.json")
        verdict = drc.summary(drc.run(path, report))
        if verdict["errors"] or verdict["unconnected"]:
            raise ValueError(f"phase refill failed {verdict}")
        exits = deepcopy(base_exits)
        b, fills = wire.movable_ports(path, cells, full, checks, exits, approach=approach)
        after = stress_fn(b, fills, cells, facts, exits, corners=corners)
        history.append(after)
        if after["state"] == "overload":
            if max(r["rise_K"] for r in after["results"] if "rise_K" in r) >= max(
                r["rise_K"] - r["rise_delta_K"] for r in hot
            ):
                raise ValueError("phase widening made no resolved improvement")
        state = after
    (dest / "history.json").write_text(json.dumps(history))
    if state["state"] != "estimated":
        raise ValueError("unresolved phase stress")
    # An actual final refill rather than a cached proof of an intermediate state.
    report = dest / "final-drc.json"
    verdict = drc.summary(drc.run(path, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"phase proof failed {verdict}")
    b = load(str(path))
    checks.contract(full, cells).check(b)
    fills = checks.fills(path)
    interface._verify_ports(path, exits, fills=fills)
    for rec in exits:
        n = rec["net"]
        if n in rows:
            rec["port"]["design_current_A"] = rows[n]["load_A"]
            rec["current_A"] = rec["port"]["current_A"] = original[n]
    interface._verify_ports(path, exits, fills=fills)
    state = stress_fn(b, fills, cells, facts, exits, corners=corners)
    if state["state"] != "estimated":
        raise ValueError("post-refill stress failed")
    dc = qualify(screen(b, fills, exits, pad_currents(full, facts)))
    prior = {r["net"] for r in module["dc_screen"]["results"] if r["state"] == "nominal"}
    if dc["over_limit"] or not prior <= {r["net"] for r in dc["results"] if r["state"] == "nominal"}:
        raise ValueError("nominal coverage or rating lost")
    quotes = measured_quotes(path, [c["id"] for c in cells], facts, report, fills=fills)
    out = export(path, cells, quotes, 1.0, outside_of=full, interface=dict(nets=exits), fills=fills)
    audit = output_audit(b, cells, facts, exits)
    audit += [
        dict(
            cell=r["cell"],
            net=r["net"],
            I_out_A=r["load_A"],
            port_width_mm=r["port_width_mm"],
            full_output_width_mm=r["full_output_width_mm"],
            meets_full_output=r["meets_full_output"],
        )
        for r in state["results"]
        if "load_A" in r
    ]
    out.update(
        source=dict(module["source"], stage_board=str(path)),
        interface_policy=dict(module.get("interface_policy") or {}, phase_widths=targets),
        dc_screen=dc,
        output_audit=audit,
        capacity_verified=False,
    )
    out["phase_stress" if stress_fn is stress else "output_stress"] = state
    return out


def internal_clearance(full, contract, report):
    """Fixed intra-footprint copper gaps, certified by the source DRC itself."""
    inside = {uid for uid, _ in contract.parts}
    owners = {p.uuid: f.uuid for f in full.footprints if f.uuid in inside for p in f.pads if p.uuid}
    violations = []
    for v in report["violations"]:
        if v["type"] != "clearance" or v["severity"] != "error":
            continue
        pair = [it["uuid"] for it in v["items"]]
        if len(pair) == 2 and pair[0] in owners and owners[pair[0]] == owners.get(pair[1]):
            violations.append(dict(footprint=owners[pair[0]], pads=pair, reason=v["description"]))
    return violations


def replay(doc, index, output, cases):
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    work = src.parent / "stage.work"
    full = source_circuit(src, load(str(work / "board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]: s for s in build(full, facts=False)["structures"]}
    checks = interface.InterfaceChecks()
    for g, row in enumerate(data["groups"]):
        key = f"{index}-{g}"
        if not row.get("error") or (cases and key not in cases):
            continue
        before = time.monotonic()
        dest = output / key
        dest.mkdir(exist_ok=True, parents=True)
        if (dest / "candidate.json").exists():
            raise ValueError("use a fresh output directory")
        cells = [by[k] for k in row["cells"]]
        contract = checks.contract(full, cells)
        if "clearance" in row["error"]:
            pristine = critical_write.stage(src, dest, "pristine")
            witness = internal_clearance(full, contract, drc.run(pristine, dest / "pristine-drc.json"))
            if witness:
                (dest / "fixed-clearance.json").write_text(json.dumps(witness))
                print(key, "source pad gaps", len(witness), flush=True)
                continue
        blank = work / f"g{g}" / "alone.kicad_pcb"
        for name, method, kwargs in (
            ("wire", wire_option, {}),
            ("compact", flexible, dict(compact=True, planar_strategy="internal")),
        ):
            try:
                m, board = method(blank, dest / f"{name}.kicad_pcb", cells, full, facts, checks, **kwargs)
                m["source"] = dict(board=str(src), stage_board=str(board))
                m["output_audit"] = output_audit(load(str(board)), cells, facts, m["escapes"])
                if any(c["class"] == "half_bridge" for c in cells):
                    m = repair_bridge(m, full, facts, cells, checks, dest / f"{name}-phases", corners=True)
                if any(not a["meets_full_output"] for a in m["output_audit"]):
                    raise ValueError("undersized output")
                if "results" not in m["dc_screen"] or m["dc_screen"]["over_limit"]:
                    raise ValueError("missing or failed DC screen")
                (dest / "candidate.json").write_text(json.dumps(m))
                print(key, name, "isolated", len(m["ports"]), time.monotonic() - before, flush=True)
                break
            except (ValueError, RuntimeError) as exc:
                print(key, name, str(exc)[:240], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("output", type=Path)
    ap.add_argument("--cases", nargs="+", help="1-based board and 0-based group separated by a dash")
    args = ap.parse_args()
    for i, doc in enumerate(sorted(args.root.glob("*/stage.json")), 1):
        if args.cases and not any(k.startswith(f"{i}-") for k in args.cases):
            continue
        if json.loads(doc.read_text()).get("failed"):
            replay(doc, i, args.output.resolve(), args.cases)
