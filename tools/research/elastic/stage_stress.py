# SPDX-License-Identifier: GPL-3.0-or-later
"""Fixed-layout endpoint test. Re-solve each DC plan, keeping explicit loads fixed."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.physics.feeds import pad_currents
from haslam.route.critical_recheck import fills_of
from haslam.stage.dc_screen import screen
from haslam.stage.escape import _current_width
from haslam.stage.options import operating_facts
from stage_synth import source_circuit


def scaled(facts, fraction):
    if not .30 <= fraction <= .95:
        raise ValueError("outside load range")
    data = deepcopy(facts)
    points = {c["I_out_fraction"] for c in data.get("cells", {}).values() if "I_out_fraction" in c}
    for p in data.get("parts", {}).values():
        if p.get("why") == "Assumed design allocation from generated rail shares":
            if len(points) != 1:
                raise ValueError("generated shares require one fraction per board")
            for field in ("I_A_by_rail", "I_sustained_A_by_rail"):
                for rail in p.get(field, {}):
                    p[field][rail] *= fraction/next(iter(points))
    for c in data.get("cells", {}).values():
        if "I_out_fraction" in c:
            c["I_out_A"] = c["I_out_A"] / c["I_out_fraction"] * fraction
            c["I_out_fraction"] = fraction
            c["why"] = f"load sensitivity at {fraction:g} of output-equivalent rating"
    return data


def stress(doc, out):
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    full = source_circuit(src, load(str(src.parent/"stage.work/board.kicad_pcb")))
    facts = operating_facts(src)
    output = []
    if any("I_out_fraction" in v for v in facts.get("cells", {}).values()) and data["modules"]:
        plans = {a:pad_currents(full, scaled(facts, a)) for a in (.3, .95)}
        for m in data["modules"]:
            path = m["source"]["stage_board"]
            board = load(path)
            fills = fills_of(path)
            group = next(i for i,g in enumerate(data["groups"]) if g["cells"] == m["cells"])
            for a, plan in plans.items():
                ports = deepcopy(m["escapes"])
                narrow = 0
                for entry in ports:
                    port = entry["port"]
                    ids = {f"{fp.ref}.{p.number}" for fp in board.footprints for p in fp.pads if p.net==entry["net"]}
                    known = ids & plan.keys()
                    I = abs(sum(plan[k] for k in sorted(known))) if known else None
                    port["current_A"] = I
                    narrow += int(_current_width(board, I, port["layer"]) > port["w_mm"]+.0002)
                rows = screen(board, fills, ports, plan)
                solved = [r for r in rows if r["state"]=="nominal"]
                output.append(dict(group=group, fraction=a, narrow=narrow, solved=len(solved),
                                   missing=len(rows)-len(solved), over=sum(r["over_limit"] for r in solved),
                                   worst_K=max((r["rise_K"] for r in solved), default=None),
                                   loss_W=sum(r["loss_W"] for r in solved) if solved else None))
    out.mkdir(exist_ok=True, parents=True)
    (out/"stress.json").write_text(json.dumps(output))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    for doc in sorted(args.root.glob("*/stage.json")):
        stress(doc, args.out/doc.parent.name)
