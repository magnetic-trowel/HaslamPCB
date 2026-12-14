# SPDX-License-Identifier: GPL-3.0-or-later
"""Recheck a verified stage at its assigned demand using isolated CCM current paths."""
import argparse
import hashlib
import json
from pathlib import Path
import resource
from time import monotonic

from haslam.board.kicad_file import load
from haslam.stage import cells, cycle, cycle_moves, cycle_envelope, operating_cases, thermal
from stage_operating import prepare
from stage_synth import source_circuit


DIRECTIONS = {"east": (1, 0), "west": (-1, 0), "north": (0, -1), "south": (0, 1)}


def run(doc, dest, **options):
    dest.mkdir(parents=True)
    try:
        return evaluate(doc, dest, **options)
    except (ValueError, KeyError, ArithmeticError, RuntimeError) as exc:
        (dest / "rejected.json").write_text(json.dumps(dict(
            verified=False, state="rejected", reason=str(exc), error=type(exc).__name__), indent=2))
        raise


def evaluate(doc, dest, index=0, fine=False, sweep=False, direction=None, reach_mm=None,
             amps=None, dense=False, loads=False, confirm=False):
    started = monotonic()
    data = json.loads(doc.read_text())
    module = data["modules"][index]
    key, = module["cells"]
    work = doc.with_suffix(".work")
    src = Path(data["board"])
    full = source_circuit(src, load(str(work / "board.kicad_pcb")))
    full.path = str(src)
    facts = json.loads((work / "operating.json").read_text())["facts"]
    plan = thermal.package_plan(full, facts)
    group = [c for c in plan["cells"] if c["id"] == key]
    cell, = group
    op = cells._operating_point(full, cell, facts)
    dev = cycle.device(full, facts, cell, plan)
    if any(x is not None for x in (direction, reach_mm, amps)):
        if direction not in DIRECTIONS or amps is None or reach_mm is None:
            raise ValueError("supply direction, reach and design amps together")
        path, exits = cycle_moves.direct_launch(module["source"]["stage_board"], dest / "proposal",
                                                 module["escapes"], cell, DIRECTIONS[direction],
                                                 amps=amps, reach_mm=reach_mm)
        module["source"]["stage_board"] = str(path.resolve())
        module["escapes"] = exits
    mesh, drc, quotes = prepare(full, group, module, dest / "drc.json", facts)
    # Pin the parent, design rules, boundary demand and evidence. A proposed
    # exit can move or grow, but its assigned current cannot change.
    contract = hashlib.sha256()
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        path = src.with_suffix(suffix)
        contract.update(hashlib.sha256(path.read_bytes() if path.exists() else b"").digest())
    terminals = sorted((e["net"], e["port"].get("current_A")) for e in module["escapes"])
    contract.update(json.dumps([facts, terminals], sort_keys=True, allow_nan=False).encode())
    report = dict(schema=2, contract=contract.hexdigest(), board=module["source"]["stage_board"], exits=module["escapes"],
                  cell=key, operating_point=op, model=dev, drc=drc, baseline_loop=quotes,
                  setup_s=monotonic()-started, points=[], verified=False,
                  scope="isolated CCM stress, modeled components, one commutating capacitor")
    cases = [("nominal", plan, op, dev),
             ("hot", thermal.package_plan(full, operating_cases.probe(facts, hot=True)), op, dev)]
    if loads:
        if "I_out_fraction" not in facts["cells"][key]:
            raise ValueError("only generated loads can be varied")
        for fraction in (.30, .60, .95):
            for hot in (False, True):
                varied = operating_cases.probe(facts, fraction=fraction, hot=hot)
                base = thermal.package_plan(full, varied)
                point = cells._operating_point(full, cell, varied)
                model = cycle.device(full, varied, cell, base)
                cases.append((f"load-{fraction:g}" + ("-hot" if hot else ""), base, point, model))
    report["case_names"] = [row[0] for row in cases]
    levels = [(.35, 14500)]
    if fine or confirm:
        levels.append((.175, 58000))
    if confirm:
        levels.append((.0875, 130500))
    report["levels"] = [pitch for pitch, _ in levels]
    for pitch, budget in levels:
        start = monotonic()
        basis = cycle.Cycle(mesh, module["escapes"], cell, plan, pitch=pitch, budget=budget,
                            sheet_pitch=.125 if dense else .25)
        basis_s = monotonic()-start
        for name, base, point, model in cases:
            for scale in ([1., .5, .25, 1.5] if sweep else [1.]):
                t = monotonic()
                result = basis.solve(base, point, dict(model, dcr=model["dcr"]*scale))
                row = dict(operating_point=point, model=model,
                           winding=cycle_envelope.winding_audit(result, model, base),
                           sheet_pitch_mm=.0625 if dense else .125, case=name, dcr_factor=scale, requested_pitch_mm=pitch, basis_s=basis_s,
                           ambient_C=base["ambient"], h_W_m2K=base["h"], shortfalls=base["shortfalls"],
                           solve_s=monotonic()-t, rss_MiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss/1024,
                           **result)
                report["points"].append(row)
                print(key, pitch, name, scale, result["state"], result.get("input_A"),
                      result.get("peak_rise_K"), flush=True)
                (dest / "cycle.json").write_text(json.dumps(report, indent=2, allow_nan=False))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("doc", type=Path)
    parser.add_argument("dest", type=Path)
    parser.add_argument("--index", type=int, default=0)
    parser.add_argument("--confirm", action="store_true", help="require a third thermal mesh")
    parser.add_argument("--fine", action="store_true")
    parser.add_argument("--sweep", action="store_true", help="probe winding resistance sensitivity")
    parser.add_argument("--loads", action="store_true", help="add generated-demand probes")
    parser.add_argument("--dense", action="store_true", help="halve electrical mesh pitch")
    parser.add_argument("--direction", choices=DIRECTIONS, help="trial launch on an unconstrained stage")
    parser.add_argument("--reach-mm", type=float)
    parser.add_argument("--amps", type=float, help="winding exit design current")
    run(**vars(parser.parse_args()))
