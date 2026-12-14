# SPDX-License-Identifier: GPL-3.0-or-later
"""Combine private replays of one source and load. Never transfer between projects."""
from collections import Counter
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks
from stage_synth import source_circuit, groups_of
from stage_polish import prefer


def admissible(m, contract):
    return (m.get("verification") == "isolated_refill" and m.get("interface_complete")
            and set(m["parts"]) == {r for _,r in contract.parts}
            and Counter(p["net"] for p in m["ports"]) == Counter(contract.external)
            and set(m["quotes"]) == set(m["cells"])
            and all(q["state"]=="ok" for q in m["quotes"].values())
            and not m.get("dc_screen", {}).get("over_limit"))


def select(base, offers, out):
    doc = json.loads(base.read_text())
    src = Path(doc["board"]).absolute()
    full = source_circuit(src, load(str(src.parent/"stage.work/board.kicad_pcb")))
    full.path = str(src)
    cells = [s for s in build(full, facts=False)["structures"] if s["kind"] == "commutation_cell"]
    checks = InterfaceChecks()
    result = []
    changed = False
    groups = groups_of(cells, {})
    if len(groups) != len(doc["groups"]):
        raise ValueError("group count changed")
    for i,g in enumerate(groups):
        row = doc["groups"][i]
        ids = [c["id"] for c in g["cells"]]
        if row["cells"] != ids:
            raise ValueError("group identity changed")
        contract = checks.contract(full, g["cells"])
        row["required"] = len(contract.external)
        best = None
        for name, candidates in [("baseline",doc["modules"]), *offers.items()]:
            for m in candidates:
                if m["cells"] != ids:
                    continue
                if Path(m["source"]["board"]).absolute().parent.resolve() != src.parent.resolve():
                    raise ValueError("different source or operating directory")
                if not admissible(m,contract):
                    continue
                if best is None or prefer(best, m):
                    best, row["choice"] = m, name
        if best is None:
            row.setdefault("error", "membership or exit contract changed")
            continue
        if "error" in row:
            row["initial_error"] = row.pop("error")
        changed |= row["choice"] != "baseline"
        row.update(verification="isolated_refill", ports=len(best["ports"]), capacity_verified=False)
        result.append(best)
    doc["modules"] = result
    doc["failed"] = [r for r in doc["groups"] if "error" in r]
    out.mkdir(exist_ok=True, parents=True)
    (out/"stage.json").write_text(json.dumps(doc))
    return changed


def read(path):
    return json.loads(path.read_text())["modules"] if path.exists() else []


if __name__ == "__main__":
    import argparse
    from stage_stress import stress
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--offer", action="append", default=[], help="NAME=folder with a stage.json per board")
    args = ap.parse_args()
    for path in sorted(args.base.glob("*/stage.json")):
        offers = {name: read(Path(folder)/path.parent.name/"stage.json")
                  for name,folder in (arg.split("=",1) for arg in args.offer)}
        dest = args.out/path.parent.name
        select(path, offers, dest)
        stress(dest/"stage.json",dest)
