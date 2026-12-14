# SPDX-License-Identifier: GPL-3.0-or-later
"""Private stage_batch / stage_reopen campaign comparison with anonymized rows.

Pass the pack, CSV output and repeat --arm NAME=DIRECTORY. Groups and required nets
come from the full circuits, independent of which experiments reached export.
"""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.circuit.brief import build
from haslam.stage.interface import InterfaceChecks
from stage_synth import groups_of, source_circuit


def failure(message):
    for needle, label in [
        ("recognition", "recognition"), ("membership", "membership"), ("nonunique source references", "duplicate_reference"), ("unauthorized", "fabrication"),
        ("no switching-loop quote", "electrical_model"), ("nominal copper", "thermal"), ("DC coverage", "thermal_model"), ("no distinct expanded", "placement"),
        ("footprint_type_mismatch", "footprint"), ("track_width", "width"),
        ("hole_to_hole", "drill_spacing"), ("silk_", "silkscreen"), ("clearance", "clearance"), ("via_dangling", "dangling_via"),
        ("track_dangling", "dangling_track"), ("creepage", "creepage"), ("blocked", "routing"),
        ("walled", "approach"), ("disconnected", "refill_graph"), ("no promotable", "core_search"),
        ("refill failed", "refill_drc"), ("core must", "core_drc"), ("no complete", "interface"), ("deadline", "deadline"),
    ]:
        if needle in message:
            return label
    return "other" if message else "unreported"


def measure(document, ids, external, members):
    result = dict(status="pending", quoted_cells=0, ports=0)
    if document is None:
        return result
    def matched(rows):
        return next((r for r in rows if set(r["cells"]) == ids), {})
    module = matched(document["modules"])
    group = matched(document.get("groups", []))
    error = matched(document["failed"]).get("error", "")
    result.update(status=failure(error), seconds=group.get("seconds", module.get("seconds")),
                  peak_kib=group.get("process_peak_kib"))
    if not module:
        if group.get("verification") == "isolated_refill" and group.get("ports") == len(external):
            result.update(ports=len(external), connectivity="isolated_refill")
        return result
    ports = module["ports"]
    if (module.get("verification") != "isolated_refill" or not module.get("interface_complete")
            or set(module["parts"]) != members or Counter(p["net"] for p in ports) != Counter(external)):
        result.update(status="contract")
        return result
    quotes = module["quotes"]
    if set(quotes) != ids or any(q.get("state") != "ok" for q in quotes.values()):
        result.update(status="electrical_model")
        return result
    def total(key):
        values = [q.get(key) for q in quotes.values()]
        return sum(values) if None not in values else None
    result.update(status="export", connectivity="isolated_refill", ports=len(ports),
                  missing_current=sum(p.get("current_A") is None for p in ports),
                  quoted_cells=len(ids), operating_points=sum("operating_point" in q for q in quotes.values()),
                  L_nH=total("L_nH"), R_mohm=total("R_mohm"), loop_W=total("quote_W"),
                  vias=len(module["vias"]), expanded=module.get("interface_policy", {}).get("expanded", False))
    sheet = (module.get("dc_screen") or {}).get("results") or []
    nominal = [n for n in sheet if n.get("state") == "nominal"]
    if sheet:
        result.update(dc_rows=len(sheet), solved=len(nominal),
                      over_limit=sum(n["over_limit"] for n in nominal),
                      worst_rise_K=max((n["rise_K"] for n in nominal), default=None),
                      worst_drop_mV=max((n["drop_mV"] for n in nominal), default=None),
                      max_via_util=max((n["max_via_util"] for n in nominal if "max_via_util" in n), default=None),
                      modeled_dc_W=sum(n["loss_W"] for n in nominal) if nominal else None)
    return result


def compare(pack, arms):
    for case, board in enumerate(sorted((pack / "boards").glob("*/board.kicad_pcb")), 1):
        roots = {name: path / board.parent.name for name, path in arms.items()}
        saved = next((r / "stage.work/board.kicad_pcb" for r in roots.values()
                      if (r / "stage.work/board.kicad_pcb").exists()), board)
        full = source_circuit(board, load(str(saved)))
        cells = [s for s in build(full, facts=False)["structures"] if s["kind"] == "commutation_cell"]
        checks = InterfaceChecks()
        docs = {name: json.loads((r / "stage.json").read_text()) if (r / "stage.json").exists() else None
                for name, r in roots.items()}
        for name, doc in docs.items():
            sheet = roots[name] / "sheet.json"
            if doc and sheet.exists():
                reports = {tuple(r["cells"]): r for r in json.loads(sheet.read_text())}
                for m in doc["modules"]:
                    if tuple(m["cells"]) in reports:
                        m["dc_screen"] = dict(results=reports[tuple(m["cells"])]["nets"])
        for index, g in enumerate(groups_of(cells, {})):
            ids = {c["id"] for c in g["cells"]}
            contract = checks.contract(full, g["cells"])
            for name, doc in docs.items():
                yield dict(case=case, group=index, cells=len(ids), required=len(contract.external),
                           arm=name, **measure(doc, ids, contract.external, {r for _, r in contract.parts}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pack", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--arm", action="append", required=True)
    args = parser.parse_args()
    arms = {k: Path(v) for k, v in (arm.split("=", 1) for arm in args.arm)}
    rows = list(compare(args.pack, arms))
    with args.out.open("w") as out:
        writer = csv.DictWriter(out, list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)
    for name in arms:
        arm = [r for r in rows if r["arm"] == name]
        print(name, len(arm), sum(r["required"] for r in arm), Counter(r["status"] for r in arm))
