# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage modules for the M3 pipeline (haslam.stage.integrate) from a stage search's output (search.py).

    m3_modules.py SEARCH_DIR OUT_DIR [--facts FACTS_DIR] [--boards ID ...] [--objectives watts,emission]

Per <board>.<cell>.pareto.json in SEARCH_DIR a small menu of stages from the search's own Pareto set
(haslam.stage.integrate.menu_members: of the members not dominated on watts and resources, the lowest-watts one, the
lowest-resources one and the knee at the set's own end-to-end exchange rate; fewer when the set has fewer; the
lowest-watts member alone without a resources objective). Each member's judged board
(<board>.<cell>.t<trial>.kicad_pcb) is exported with haslam.stage.macro.export (hot-loop copper held, soft spreading
zone apart) to OUT_DIR/<board>/<cell>.module.json (lowest watts), <cell>.knee.module.json, <cell>.lean.module.json,
with:
- menu: role ("watts" | "knee" | "resources"), the member's judged watts and its resources (mm^2 of routing displaced
  in the search's context);
- exchange.lambda_W_per_mm2: integrate.exchange_rate on the search's own Pareto set around the lowest-watts member,
  the same on every variant of the cell (None without a resources objective or a leaner member); the pipeline picks
  the variant on the placed board with it (integrate.choose);
- feeds {"REF.NUM": A}: the evaluator's DC plan of the board (haslam.physics.feeds.pad_currents: every pad's own
  current, positive into the copper) under the search's facts (FACTS_DIR/<board>.facts.json): what the placer's
  power-feed term (power_pull i2r) and the port prices (PST9) pull the stage toward;
- currents {vin, vout, gnd} (A) from the ledger at the same facts (reported; the pipeline reads feeds);
- source.trial, objectives, values, and the trial's knobs (haslam.stage.integrate.legalize synthesizes the copper
  again from them when the stage, moved, is not legal on the placed board).
Modules are hardware-specific data: they stay local (never committed).
"""
import argparse
import json
import sys
from pathlib import Path


def currents(board_path, cell, facts):
    from haslam.stage.ledger import stage_facts
    d = stage_facts(str(board_path), cell, {"intent": facts} if facts else None)
    v = {k: (x.get("value") if isinstance(x, dict) else x) for k, x in d.items()}
    try:
        io, vi, vo, eta = float(v["I_out_A"]), float(v["V_in_V"]), float(v["V_out_V"]), float(v.get("eta") or 1.0)
    except (KeyError, TypeError, ValueError):
        return None
    return dict(vin=vo * io / (vi * eta), vout=io, gnd=io)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("search_dir")
    ap.add_argument("out_dir")
    ap.add_argument("--facts", default=None)
    ap.add_argument("--boards", nargs="*", default=None)
    ap.add_argument("--objectives", default=None,
                    help="comma list: the study's objective order, for Pareto files written before search.py stored it")
    a = ap.parse_args(argv)
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.physics.feeds import pad_currents
    from haslam.stage.integrate import exchange_rate, menu_members
    from haslam.stage.macro import export
    out = Path(a.out_dir)
    rows = []
    for pj in sorted(Path(a.search_dir).glob("*.pareto.json")):
        d = json.loads(pj.read_text())
        board, cell = d["board"], d["cell"]
        if a.boards and board not in a.boards:
            continue
        tag = pj.name[len(board) + 1:-len(".pareto.json")]
        par = [p for p in d.get("pareto") or [] if p.get("values")]
        objs = (d.get("objectives") or list((par[0].get("objectives") or {}).keys() if par else [])
                or (a.objectives.split(",") if a.objectives else []))
        if not par or "watts" not in objs:
            rows.append(dict(board=board, cell=cell, module=None, why="no Pareto member with watts"))
            continue
        iw = objs.index("watts")
        members = menu_members(par, objs)
        best = members[0][1]
        lam = exchange_rate(par, objs, best["trial"])
        facts = None
        if a.facts and (Path(a.facts) / f"{board}.facts.json").exists():
            facts = json.loads((Path(a.facts) / f"{board}.facts.json").read_text())
        for role, mem in members:
            bp = pj.parent / f"{board}.{tag}.t{mem['trial']}.kicad_pcb"
            if not bp.exists():
                rows.append(dict(board=board, cell=cell, role=role, module=None, why=f"{bp.name} missing"))
                continue
            b = load(str(bp))
            st = next((s for s in build(b, facts=False).get("structures") or [] if s.get("id") == cell), None)
            m = export(str(bp), st)
            m["source"].update(trial=mem["trial"], search=str(pj))
            res = mem["values"][objs.index("resources")] if "resources" in objs else None
            m.update(objectives=objs, values=mem["values"], knobs=mem.get("knobs") or {},
                     menu=dict(role=role, watts=mem["values"][iw], resources_mm2=res, members=len(members)),
                     exchange=dict(lambda_W_per_mm2=lam,
                                   rule="smallest dW/dR from the lowest-watts Pareto member to one using less "
                                        "routing room"))
            m["currents"] = currents(bp, cell, facts)
            try:
                m["feeds"] = {k: round(v, 6) for k, v in pad_currents(b, facts).items()}
            except Exception as e:  # noqa: BLE001 - no DC plan: the module states no currents (reported)
                m["feeds"], m["feeds_error"] = {}, f"{type(e).__name__}: {e}"
            (out / board).mkdir(parents=True, exist_ok=True)
            f = out / board / (f"{tag}.module.json" if role == "watts" else
                               f"{tag}.{'lean' if role == 'resources' else role}.module.json")
            f.write_text(json.dumps(m, indent=1))
            rows.append(dict(board=board, cell=cell, role=role, module=str(f), trial=mem["trial"],
                             watts=mem["values"][iw], resources_mm2=res, lam=lam, feeds=len(m["feeds"]),
                             feeds_error=m.get("feeds_error")))
    print(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
