# SPDX-License-Identifier: GPL-3.0-or-later
"""An independent, post-selection check of saved isolated candidates, with anonymous output."""
import argparse
from collections import Counter
import csv
import json
import math
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.route import drc
from haslam.stage import escape, interface
from haslam.stage.options import operating_facts
from stage_synth import groups_of, source_circuit, boundary_currents


def verify(doc, dest):
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    full = source_circuit(src, load(str(src.parent/"stage.work/board.kicad_pcb")))
    full.path = str(src)
    facts = operating_facts(src)
    cells = [s for s in build(full, facts=False)["structures"] if s["kind"]=="commutation_cell"]
    from haslam.stage.assembly import permissions, check_board
    policy = permissions(full, src, cells=cells)
    checks = interface.InterfaceChecks()
    dest.mkdir(parents=True, exist_ok=True)
    rows = []
    for i,g in enumerate(groups_of(cells, {})):
        ids = {c["id"] for c in g["cells"]}
        module = next((m for m in data["modules"] if set(m["cells"]) == ids), None)
        if not module:
            continue
        path = Path(module["source"]["stage_board"])
        contract = checks.contract(full, g["cells"])
        b = load(str(path))
        contract.check(b)
        interface.check_references(full.footprints,module["parts"])
        if Counter(module["parts"].keys()) != Counter(f.ref for f in b.footprints):
            raise ValueError("module export lost a checked footprint")
        if problems := check_board(b, policy):
            raise ValueError(f"fabrication permission failed: {problems[:3]}")
        exits = module["escapes"]
        if Counter(e["net"] for e in exits) != Counter(contract.external):
            raise ValueError("changed exit set")
        currents = boundary_currents(full, {r for _,r in contract.parts}, contract.external, facts)
        report = drc.run(path, dest/f"{i}.drc.json")
        verdict = drc.summary(report)
        interface._verify_ports(path, exits, fills=checks.fills(path))
        narrow = 0
        moved = changed_layer = moved_known = 0
        travel = 0.
        for e in exits:
            net, p = e["net"], e["port"]
            if currents.get(net) != p.get("current_A"):
                raise ValueError("stale boundary current")
            xy = p["x"], p["y"]
            floor = escape._current_width(b, currents.get(net), p["layer"])
            tracks = [t.width for t in b.tracks if t.net==net and t.layer==p["layer"]
                      and min(math.dist(xy,t.start), math.dist(xy,t.end)) <= .0002]
            narrow += int(p["w_mm"]+.0002 < floor or max(tracks,default=0.)+.0002 < max(floor,p["w_mm"]))
            if old := e.get("previous_port"):
                moved += 1
                moved_known += int(currents.get(net) is not None)
                changed_layer += int(p["layer"] != old["layer"])
                travel += math.dist((old["x"],old["y"]),xy)
        rows.append(dict(group=i, required=len(exits), current_unknown=len(contract.external-currents.keys()),
                         narrow=narrow, moved=moved, moved_known=moved_known, changed_layer=changed_layer,
                         shift_mm=round(travel,4), errors=verdict["errors"], opens=verdict["unconnected"],
                         warnings=sum(v["severity"]=="warning" for v in report["violations"]),
                         choice=data["groups"][i].get("choice"), scope=next((q["scope"] for q in module["quotes"].values()
                                 if q.get("scope")), "switching_loop")))
    (dest/"proof.json").write_text(json.dumps(rows))
    return rows


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root",type=Path)
    ap.add_argument("out",type=Path)
    args = ap.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    with (args.out/"proof.csv").open("w") as f:
        writer = None
        for case, doc in enumerate(sorted(args.root.glob("*/stage.json")),1):
            for r in verify(doc,args.out/doc.parent.name):
                if writer is None:
                    writer=csv.DictWriter(f, ["case",*r])
                    writer.writeheader()
                writer.writerow(dict(case=case,**r))
                f.flush()
