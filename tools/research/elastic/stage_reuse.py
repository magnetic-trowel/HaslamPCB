# SPDX-License-Identifier: GPL-3.0-or-later
"""Reopen saved module copper on the same design at a newly defined load."""
import argparse
from collections import Counter
from copy import deepcopy
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.physics.feeds import pad_currents
from haslam.route import critical_write, drc
from haslam.stage import wire
from haslam.stage.dc_screen import screen, qualify
from haslam.stage.escape import _current_width
from haslam.stage.interface import InterfaceChecks
from haslam.stage.options import operating_facts
from stage_synth import source_circuit, boundary_currents, measured_quotes, export


def reuse(module, dst, cells, full, facts, checks):
    contract = checks.contract(full, cells)
    exits = deepcopy(module["escapes"])
    if Counter(e["net"] for e in exits) != Counter(contract.external):
        raise ValueError("different source exit contract")
    src = Path(module["source"]["stage_board"])
    critical_write.stage(src, dst.parent, dst.stem)
    report = dst.with_suffix(".interface-drc.json")
    verdict = drc.summary(drc.run(dst, report))
    if verdict["errors"] or verdict["unconnected"]:
        raise ValueError(f"saved refill failed {verdict}")
    b = load(str(dst))
    contract.check(b)
    currents = boundary_currents(full, {r for _,r in contract.parts}, contract.external, facts)
    narrow = set()
    for e in exits:
        p = e["port"]
        p["current_A"] = e["current_A"] = currents.get(e["net"])
        if p["w_mm"] + .0001 < _current_width(b, p["current_A"], p["layer"]):
            narrow.add(e["net"])
    b, fills = wire.movable_ports(dst, cells, full, checks, exits, relocate=narrow)
    dc = qualify(screen(b, fills, exits, pad_currents(full, facts)))
    if dc["over_limit"] or narrow.intersection(dc["unresolved"]):
        raise ValueError("nominal copper limit or unresolved transition")
    quotes = measured_quotes(dst, module["cells"], facts, report, fills=fills)
    candidate = export(dst, cells, quotes, 1., outside_of=full, interface=dict(nets=exits), fills=fills)
    candidate.update(interface_policy=dict(method="reuse", widened=len(narrow)), dc_screen=dc,
                     capacity_verified=False, source=dict(board=str(full.path), stage_board=str(dst)))
    return candidate


def rescore(folder, out):
    src = folder/"board.kicad_pcb"
    full = source_circuit(src, load(str(folder/"stage.work/board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    cells = {s["id"]:s for s in build(full, facts=False)["structures"]}
    checks = InterfaceChecks()
    result = dict(board=full.path, modules=[], failed=[])
    out.mkdir(exist_ok=True, parents=True)
    for i,m in enumerate(json.loads((folder/"stage.json").read_text())["modules"]):
        try:
            candidate = reuse(m, out/f"candidate-{i}.kicad_pcb", [cells[k] for k in m["cells"]], full, facts, checks)
            result["modules"].append(candidate)
        except Exception as exc:
            result["failed"].append(dict(cells=m["cells"], error=f"{type(exc).__name__}: {exc}"))
    (out/"stage.json").write_text(json.dumps(result))
    print(folder.name, len(result["modules"]), result["failed"], flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    for p in sorted(args.root.resolve().glob("*/stage.json")):
        out = args.out.resolve()/p.parent.name
        if not (out/"stage.json").exists():
            rescore(p.parent, out)
