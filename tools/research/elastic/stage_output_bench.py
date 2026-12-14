#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Screen a verified campaign at full output. Preserve the nominal campaign and write proposals separately."""

from argparse import ArgumentParser
import json
from pathlib import Path
from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks
from haslam.stage.options import operating_facts
from haslam.stage.output_capacity import stress
from stage_thermal_report import write
from stage_synth import source_circuit


def assess(index, doc, out, repair):
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    board = source_circuit(src, load(str(src.parent / "stage.work" / src.name)))
    board.path = str(src)
    facts = operating_facts(src)
    by = {s["id"]: s for s in build(board, facts=False)["structures"] if s["kind"] == "commutation_cell"}
    checks = InterfaceChecks()
    rows = []
    for g, r in enumerate(data["groups"]):
        cells = [by[c] for c in r["cells"]]
        targets = [c for c in cells if c["class"] in ("buck", "boost")]
        if not targets:
            continue
        dest = out / f"{index}-{g}"
        dest.mkdir(parents=True, exist_ok=True)
        m = next((m for m in data["modules"] if m["cells"] == r["cells"]), None)
        a = z = None
        failure = ""
        if m:
            path = m["source"]["stage_board"]
            b = load(str(path))
            checks.contract(board, cells).check(b)
            a = stress(b, checks.fills(path), cells, facts, m["escapes"])
            (dest / "audit.json").write_text(json.dumps(a))
            if a["state"] == "overload" and repair:
                from stage_geometry import repair_bridge

                try:
                    prop = repair_bridge(
                        m, board, facts, cells, checks, dest / "repair", corners=True, stress_fn=stress
                    )
                    z = prop["output_stress"]
                    (dest / "candidate.json").write_text(json.dumps(prop))
                except Exception as exc:
                    (dest / "failure.txt").write_text(repr(exc))
                    failure = type(exc).__name__
        for j, c in enumerate(targets):
            row = dict(case=index, group=g, cell=j, topology=c["class"], state="missing_module", failure=failure)
            for prefix, record in (("", a), ("repaired_", z)):
                if not record:
                    continue
                x = record["results"][j]
                row[prefix + "state"] = (
                    "input_leg"
                    if x["state"] == "input_leg"
                    else "unresolved"
                    if x["state"] != "nominal"
                    else "overload"
                    if x["over_limit"]
                    else "estimated"
                )
                for k in (
                    "declared_A",
                    "load_A",
                    "port_width_mm",
                    "full_output_width_mm",
                    "meets_full_output",
                    "rise_K",
                    "rise_delta_K",
                    "max_via_util",
                    "drop_mV",
                    "loss_W",
                ):
                    row[prefix + k] = x.get(k)
            rows.append(row)
    return rows


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("campaign", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--repair", action="store_true")
    ap.add_argument("--cases", type=int, nargs="+")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    rows = []
    for i, p in enumerate(sorted(a.campaign.glob("*/stage.json")), 1):
        if not a.cases or i in a.cases:
            here = assess(i, p, a.out, a.repair)
            rows.extend(here)
            print(i, [r["state"] for r in here], flush=True)
            write(a.out / "outputs.csv", rows)
