# SPDX-License-Identifier: GPL-3.0-or-later
"""Re-rate frozen refilled geometry without changing placement or routing. Diagnostics only."""
import argparse
import csv
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.physics.feeds import pad_currents
from haslam.route import drc
from haslam.route.critical_recheck import fills_of
from haslam.stage.dc_screen import screen
from haslam.stage.escape import lane_width
from haslam.stage.options import operating_facts
from stage_synth import boundary_currents, groups_of, measured_quotes, source_circuit


def rate(root, out):
    for case, path in enumerate(sorted(root.glob("*/stage.json")), 1):
        doc = json.loads(path.read_text())
        if not doc["modules"]:
            continue
        src = path.parent / "board.kicad_pcb"
        full = source_circuit(src, load(str(path.parent / "stage.work/board.kicad_pcb")))
        cells = [s for s in build(full, facts=False)["structures"] if s["kind"] == "commutation_cell"]
        ids = [{c["id"] for c in g["cells"]} for g in groups_of(cells, {})]
        facts = operating_facts(src)
        plan = pad_currents(full, facts)
        for index, module in enumerate(doc["modules"]):
            row = dict(case=case, module=index, cells=len(module["cells"]), exits=len(module["ports"]),
                       status="unresolved", narrow=None, unknown=None, solved=None, over=None, loop_W=None)
            row["group"] = ids.index(set(module["cells"]))
            pcb = module["source"]["stage_board"]
            try:
                board = load(pcb)
                channels = module["escapes"]
                currents = boundary_currents(full, set(module["parts"]), {p["net"] for p in channels}, facts)
                for entry in channels:
                    entry["port"]["current_A"] = entry["current_A"] = currents.get(entry["net"])
                row["unknown"] = sum(p["net"] not in currents for p in channels)
                row["narrow"] = sum(p["port"]["w_mm"] + 0.0002 < lane_width(
                    board, p["net"], currents.get(p["net"]), p["port"]["layer"]) for p in channels)
                report = out / f"{case}-{index}.drc.json"
                check = drc.run(pcb, report)
                if check.get("unconnected_items") or any(v["severity"] == "error" for v in check["violations"]):
                    row["status"] = "drc"
                else:
                    fills = fills_of(pcb)
                    nets = screen(board, fills, channels, plan)
                    row["solved"] = sum(n["state"] == "nominal" for n in nets)
                    row["over"] = sum(n.get("over_limit", False) for n in nets)
                    quotes = measured_quotes(pcb, module["cells"], facts, report, fills=fills)
                    row["loop_W"] = sum(q["quote_W"] for q in quotes.values())
                    row["status"] = "rejected" if row["over"] or row["narrow"] else "provisional"
            except Exception as exc:
                print(case, index, repr(exc), flush=True)
            print(row, flush=True)
            yield row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path, help="complete stage_batch directory, all projects required")
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "rerated.csv").open("w") as f:
        for i, row in enumerate(rate(args.root, args.out)):
            if i == 0:
                writer = csv.DictWriter(f, list(row))
                writer.writeheader()
            writer.writerow(row)
            f.flush()
