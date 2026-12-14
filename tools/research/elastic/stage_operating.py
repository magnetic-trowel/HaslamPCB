# SPDX-License-Identifier: GPL-3.0-or-later
"""Offline replay of stock stage_synth outputs. No stage or intent edits."""
import argparse
from collections import Counter
from copy import deepcopy
import hashlib
import json
import math
from pathlib import Path
import resource
from time import monotonic

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.route import drc
from haslam.stage import cells, dc_screen, feedback, interface, ledger, thermal
from haslam.stage import operating_cases as oc
from stage_capacity import annotate
from stage_synth import source_circuit, measured_quotes


def rss():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024


def prepare(full, group, module, report, nominal):
    path = Path(module["source"]["stage_board"])
    checks = interface.InterfaceChecks()
    contract = checks.contract(full, group)
    if Counter(e["net"] for e in module["escapes"]) != Counter(contract.external):
        raise ValueError("exit contract mismatch")
    board = load(str(path))
    contract.check(board)
    oc.check_widths(board, module["escapes"])
    raw = drc.run(path, report, cache=False)
    verdict = drc.summary(raw)
    verdict["warnings"] = sum(v.get("severity") == "warning" for v in raw["violations"])
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(str(verdict))
    fills = checks.fills(path)
    interface._verify_ports(path, module["escapes"], fills=fills)
    quotes = measured_quotes(path, module["cells"], nominal, report, fills=fills)
    return oc.Mesh(board, fills), verdict, quotes


def measure(mesh, module, group, plan, facts, points, quotes, fine):
    board, fills = mesh.board, mesh.fills
    exits = deepcopy(module["escapes"])
    for e in exits:
        pins = {f"{fp.ref}.{p.number}" for fp in board.footprints for p in fp.pads if p.net == e["net"]}
        known = pins & plan["injection"].keys()
        e["port"]["current_A"] = abs(math.fsum(plan["injection"][k] for k in known)) if known else None
    trial = dict(ports=[], escapes=exits)
    annotate(trial, board, fills, group, facts)
    for field in ("phase_stress", "output_stress"):
        for path in trial[field]["results"]:
            path["capacity"] = oc.terminal_capacity(board, exits, path)
    scene = thermal.Scene(board, fills, plan, exits, pitch=.175 if fine else .35,
                          budget=58000 if fine else 14500, grid_factory=mesh)
    trial["dc_screen"] = dc_screen.qualify(scene.rows)
    t = trial["thermal"] = thermal.summarize(scene, scene.solve(capture=True))
    if t["state"] == "estimated" and not t["total_W"]:
        t["state"] = "unexcited"
    loops = {}
    for key, op in points.items():
        amps = op["I_switch"] if op["I_switch"] is not None else op["I"]
        loops[key] = cells.loop_quote(quotes[key], amps, op["f"])
    for c in group:
        op = points[c["id"]]
        op["winding"] = oc.winding(c["class"], op)
    status = oc.assess(trial)
    if any(value is None for value in loops.values()) and status["state"] == "estimated":
        status.update(state="partial", gaps=["missing loop quote"])
    return scene, dict(status, copper_W=t.get("copper_W"), loop_estimate_W=loops,
                points=points, **trial)


def run(doc, dest, dense=False, fine=False, frequency=None):
    dest.mkdir(parents=True)
    data = json.loads(doc.read_text())
    work = doc.with_suffix(".work")
    src = Path(data["board"])
    full = source_circuit(src, load(str(work / "board.kicad_pcb")))
    full.path = str(src)
    facts = json.loads((work / "operating.json").read_text())["facts"]
    brief = build(full, facts=False)
    by = {c["id"]: c for c in brief["structures"] if c["kind"] == "commutation_cell"}
    records = {k: ledger.stage_facts(full, c, dict(brief=brief, intent=facts)) for k, c in by.items()}
    cases = list(oc.envelope(facts, records, dense))
    for key, hz in (frequency or {}).items():
        if key not in by or "f_sw_Hz" in facts["cells"][key] or not math.isfinite(hz) or hz <= 0:
            raise ValueError("unsupported frequency probe")
        changed = deepcopy(facts)
        changed["cells"][key]["f_sw_Hz"] = hz
        cases.append((f"frequency-{key}", "challenge", changed))
    out = dict(board_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),
               scope="isolated, partial loss estimates, independent terminal stresses",
               records=records, failures=data["failed"], candidates=[], fine=fine, cases=cases)

    def save():
        (dest / "envelope.json").write_text(json.dumps(out, indent=2, allow_nan=False))

    save()
    sessions = []
    for i, m in enumerate(data["modules"]):
        entry = dict(cells=m["cells"], rows={}, stage=m["source"]["stage_board"])
        out["candidates"].append(entry)
        start = monotonic()
        try:
            group = [by[k] for k in m["cells"]]
            mesh, entry["drc"], entry["quotes"] = prepare(full, group, m, dest / f"{i}.drc.json", facts)
            sessions.append((entry, mesh, m, group))
        except (ValueError, RuntimeError, KeyError, OSError) as exc:
            entry["rejected"] = str(exc)
        entry.update(verify_s=monotonic()-start, rss_MiB=rss())
        save()
    if not sessions:
        return
    controlling = {}
    for name, role, point in cases:
        start = monotonic()
        try:
            plan = thermal.package_plan(full, point)
            plan_s = monotonic() - start
        except (ValueError, ArithmeticError, RuntimeError) as exc:
            for entry, *_ in sessions:
                entry["rows"][name] = dict(state="unsupported", reason=str(exc))
            save()
            continue
        for entry, mesh, m, group in sessions:
            start = monotonic()
            try:
                points = {c["id"]: cells._operating_point(full, c, point) for c in group}
                for c in group:
                    oc.check_point(c["class"], points[c["id"]])
                scene, row = measure(mesh, m, group, plan, point, points, entry["quotes"], fine)
                margin = row.get("margin_K")
                if role != "challenge" and margin is not None and margin < controlling.get(mesh, (0.,))[0]:
                    controlling[mesh] = margin, scene
            except (ValueError, ArithmeticError, RuntimeError, KeyError) as exc:
                row = dict(state="unsupported", reason=str(exc))
            entry["rows"][name] = dict(row, role=role, plan_s=plan_s, solve_s=monotonic()-start, rss_MiB=rss())
            print(entry["cells"], name, row["state"], row.get("margin_K"), row.get("reason"), flush=True)
            save()
    for entry, mesh, m, group in sessions:
        available = [(r["margin_K"], n) for n, r in entry["rows"].items()
                     if r.get("margin_K") is not None and r["role"] != "challenge"]
        if available:
            value, name = min(available)
            entry["controlling"] = name
            if value < 0:
                row = entry["rows"][name]
                scene = controlling[mesh][1]
                anchor = next(f for f in mesh.board.footprints if f.ref == m["anchor"]["ref"])
                tick = monotonic()
                try:
                    row["thermal"]["requests"] = thermal.spreading(
                        scene, mesh.fills, row["thermal"], group, row["escapes"], anchor)
                    entry["proposal"] = next(feedback.proposals(row, group), None)
                except (ValueError, ArithmeticError, RuntimeError, KeyError) as exc:
                    entry["proposal_error"] = str(exc)
                entry["proposal_s"] = monotonic() - tick
    save()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("doc", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--dense", action="store_true")
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--frequency", type=json.loads, help="JSON map of cell id to probe Hz")
    run(**vars(parser.parse_args()))
