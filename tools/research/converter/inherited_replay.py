# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read-only non-release replay under a single KiCad project.

Use a cold unrouted host AND its original human board as references.
Only the exact common subset of static findings is eligible for the
paired diagnostic. No board passes release, including the human board.

Run with COLD HUMAN FINAL OUTPUT [PHASE1 PHASE2 ...]. FINAL supplies the
rule deck for every KiCad refill and DRC. Host axes use the production
evaluator's inferred operating conditions. The sheet probe uses nominal
switching terminal currents and checks sensitivity to pitch. The sample
range is not a bound on continuum error. Refilled zone area excludes
unfilled track and pad copper. All outputs are evidence for investigation
only. This tool neither edits boards nor invokes the release pipeline.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def errors(drc):
    return [v for v in drc["violations"] if v["severity"] == "error"]


def signature(v):
    # Preserve the full measured description (including limit and distance),
    # every object ID, position, description and the multiplicity of findings.
    if v["type"] not in {"copper_edge_clearance", "items_not_allowed", "unresolved_variable"}:
        return None
    items = v.get("items")
    if not items or not v.get("description") or any(
            not i.get("uuid") or not i.get("description") or not {"x", "y"} <= i.get("pos", {}).keys()
            for i in items):
        return None
    canonical = dict(v, items=sorted(items, key=lambda i: json.dumps(i, sort_keys=True)))
    return json.dumps(canonical, sort_keys=True, allow_nan=False)


def compare(original, cold, current):
    def counts(report):
        return Counter(key for v in errors(report) if (key := signature(v)))
    available = counts(original) & counts(cold)
    matched, unmatched = [], []
    for v in errors(current):
        key = signature(v)
        if key and available[key]:
            available[key] -= 1
            matched.append(v)
        else:
            unmatched.append(v)
    return dict(inherited=matched, other=unmatched, opens=len(current["unconnected_items"]))


def netlist(board):
    return Counter((f.ref, f.lib_id, f.value, p.number, p.net) for f in board.footprints for p in f.pads)


def probe(path, board, cell):
    import shapely as sh
    from haslam.stage import switching, study, population
    from haslam.route.critical_recheck import fills_of
    from haslam.excite import evaluate
    from haslam.physics.coverage import verified
    fills = fills_of(path)
    result = {}
    try:
        drive, _ = switching.terminals(board, cell)
        solver = study.Study(drive, switching.state_weights(drive), (cell["nets"]["gnd"],),
                             switching.switch_nodes(cell), tuple(cell.get("sensitive", ())),
                             pitches=(.3, .2, .15), sheet_only=True)
        routing, samples = solver.assess(board, fills)
        result["fine_loss_W"] = {n: float(w) for n, w in routing.field["loss"].items()}
        result["zone_area_mm2"] = {
            n: {layer: sh.union_all(gs).area for layer, gs in fills.get(n, {}).items()}
            for n in drive}
        result["sheet"] = [dict(pitch_mm=p, **s) for p, s in zip(solver.pitches, samples, strict=True)]
    except Exception as exc:
        result["sheet_error"] = str(exc)
    try:
        ev = evaluate.evaluate(str(path), pitch=.42, cell_pitch=.21, nsub=2, n_corners=2,
                               fills=fills, log=lambda *_: None)
        result["coverage"] = dict(verified=bool(verified(ev)), complete=bool(ev["total"]["complete"]),
                                  cells=len(ev["cells"]), missing=ev["capabilities"].get("missing"))
        if all(result["coverage"][k] for k in ("verified", "complete", "cells")):
            result["host"] = population.objectives(ev)
    except Exception as exc:
        result["host_error"] = str(exc)
    return result


def replay(cold, human, project, candidates):
    from haslam.board.kicad_file import load
    from haslam.route import drc
    from haslam.stage import dispatch, mechanics
    from accept19n27 import via_pad_review
    source = load(cold)
    cells = [c for c in dispatch.recognize(source) if not c.get("reason")]
    if len(cells) != 1:
        raise ValueError("Expected one recognized specialist")
    cell, = cells
    anchors = mechanics.anchor_parts(source)
    records = {}
    out = dict(release_ready=False, scope="Diagnostic only. No production gates waived. "
               "Sheet probes are normalized, not measured loss. No supplied application intent.",
               cell=cell, rules={s: digest(project.with_suffix(s)) for s in (".kicad_pro", ".kicad_dru")
                                 if project.with_suffix(s).is_file()}, layouts=records)
    with TemporaryDirectory() as scratch:
        reports = {}
        for key, src in [("cold", cold), ("human", human), *candidates.items()]:
            start = monotonic()
            p = drc.stage_board(src, project, Path(scratch)/str(len(reports)))
            reports[key] = drc.run(str(p), str(p.parent/"drc.json"), cache=False)
            if key == "cold":
                out["cold_hash"] = digest(src)
                continue
            b = load(p)
            checked = compare(reports["human"], reports["cold"], reports[key])
            row = records[key] = dict(sha256=digest(src), drc=checked, mechanical=mechanics.inspect(b, anchors),
                                      same_pins=netlist(b) == netlist(source), via_pad=via_pad_review(b))
            if not checked["opens"] and row["same_pins"] and row["mechanical"]["clear"]:
                row.update(probe(p, b, cell))
            row["paired_diagnostic"] = bool("host" in row and "sheet" in row and not checked["other"]
                                            and not row["via_pad"]["unknown"] and not row["via_pad"]["findings"])
            row["seconds"] = monotonic() - start
            print(key, len(checked["inherited"]), "inherited,", len(checked["other"]), "other,",
                  row["paired_diagnostic"], round(row["seconds"], 1), "s", flush=True)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("cold", "human", "final", "output"):
        parser.add_argument(field, type=Path)
    parser.add_argument("phase", nargs="*", type=Path)
    args = parser.parse_args()
    candidates = {f"phase{i}": p for i, p in enumerate(args.phase, 1)}
    candidates["final"] = args.final
    report = replay(args.cold, args.human, args.final, candidates)
    with args.output.open("x") as f:
        json.dump(report, f, indent=2, allow_nan=False)


if __name__ == "__main__":
    main()
