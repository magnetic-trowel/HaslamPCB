# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare unchanged wire trees with copper growth after a fresh independent refill."""
from pathlib import Path
from haslam.physics.feeds import pad_currents
from haslam.stage import wire
from haslam.stage.dc_screen import screen, qualify


def metrics(module):
    rows = module["dc_screen"].get("results", [])
    solved = {r["net"]:r for r in rows if r["state"]=="nominal"}
    return dict(loop_W=sum(q["quote_W"] for q in module["quotes"].values()),
                L_nH=sum(q["L_nH"] for q in module["quotes"].values()),
                R_mohm=sum(q["R_mohm"] for q in module["quotes"].values()),
                solved=len(solved), loss_W=sum(r["loss_W"] for r in solved.values()) if solved else None,
                rise_K=max((r["rise_K"] for r in solved.values()), default=None))


def prefer(before, after):
    def solved(m):
        return {r["net"] for r in m["dc_screen"].get("results", []) if r["state"]=="nominal"}
    if after["dc_screen"].get("over_limit") or solved(before) != solved(after):
        return False
    # A cost in watts cannot buy a failed rail. Compare like-for-like coverage.
    a, b = metrics(before), metrics(after)
    return (b["loop_W"] < a["loop_W"] and b["L_nH"] <= a["L_nH"] and
            b["R_mohm"] <= a["R_mohm"] and (not a["solved"] or
            (b["loss_W"] <= a["loss_W"] and b["rise_K"] <= a["rise_K"])))


def polish(module, src, dst, cells, full, facts, checks, *, approach=None):
    from stage_synth import measured_quotes, export
    from copy import deepcopy
    exits = deepcopy(module["escapes"])
    protect = False
    try:
        board, fills = wire.overlaid(src, dst, cells, full, checks, exits, approach=approach)
    except ValueError as error:
        if "ports walled" not in str(error):
            raise
        protect = True
        exits = deepcopy(module["escapes"])
        board, fills = wire.overlaid(src, dst, cells, full, checks, exits, protect=True, approach=approach)
    dc = qualify(screen(board, fills, exits, pad_currents(full, facts)))
    q = measured_quotes(dst, module["cells"], facts, dst.with_suffix(".interface-drc.json"), fills=fills)
    candidate = export(dst, cells, q, 1.0, outside_of=full, interface=dict(nets=exits), fills=fills)
    candidate.update(interface_policy=dict(module["interface_policy"], reservoir=True, guarded=protect,
                                           moved=sum("previous_port" in e for e in exits)),
                     dc_screen=dc, capacity_verified=False)
    return candidate


def experiment(job):
    import json
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage.interface import InterfaceChecks
    from haslam.stage.options import operating_facts
    from stage_synth import source_circuit
    case, doc, dest = job
    data = json.loads(doc.read_text())
    src = Path(data["board"])
    board = source_circuit(src, load(str(src.parent/"stage.work/board.kicad_pcb")))
    board.path = str(src)
    facts = operating_facts(src)
    cells = {s["id"]:s for s in build(board, facts=False)["structures"]}
    checks = InterfaceChecks()
    rows = []
    for m in data["modules"]:
        i = next(i for i, r in enumerate(data["groups"]) if r["cells"] == m["cells"])
        out = dest/f"g{i}"
        out.mkdir(exist_ok=True, parents=True)
        dst = out/"expanded.kicad_pcb"
        row = dict(case=case, group=i, before=metrics(m))
        try:
            candidate = polish(m, Path(m["source"]["stage_board"]), dst, [cells[k] for k in m["cells"]],
                               board, facts, checks)
            row.update(guarded=candidate["interface_policy"]["guarded"], after=metrics(candidate), selected=prefer(m, candidate),
                       over_limit=len(candidate["dc_screen"]["over_limit"]))
            if row["selected"]:
                candidate["source"] = dict(board=str(src), stage_board=str(dst))
                (out/"selected.json").write_text(json.dumps(candidate))
        except Exception as exc:
            row.update(error=f"{type(exc).__name__}: {exc}"[:300])
        print(row, flush=True)
        rows.append(row)
    dest.mkdir(exist_ok=True, parents=True)
    (dest/"comparison.json").write_text(json.dumps(rows))


if __name__ == "__main__":
    import argparse
    from concurrent.futures import ProcessPoolExecutor
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    jobs = [(i, p, args.out/p.parent.name) for i, p in enumerate(sorted(args.root.glob("*/stage.json")), 1)]
    with ProcessPoolExecutor(2, max_tasks_per_child=1) as pool:
        list(pool.map(experiment, jobs))
