# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage modules for the M3 pipeline (haslam.stage.integrate) from a stage search's output (search.py).

    m3_modules.py SEARCH_DIR OUT_DIR [--facts FACTS_DIR] [--boards ID ...] [--objectives watts,emission]

Per <board>.<cell>.pareto.json in SEARCH_DIR: the chosen stage is the Pareto member with the lowest "watts" (the
evaluator's stage cost; pre-registered rule, no knee or weights). Its judged board (<board>.<cell>.t<trial>.kicad_pcb)
is exported with haslam.stage.macro.export (hot-loop copper held, soft spreading zone apart) to
OUT_DIR/<board>/<cell>.module.json, with:
- exchange.lambda_W_per_mm2: integrate.exchange_rate on the search's own Pareto set (None without a resources
  objective or a leaner member);
- currents {vin, vout, gnd} (A) for PST9 from the ledger at the search's facts (FACTS_DIR/<board>.facts.json):
  I_vout = I_out, I_vin = V_out I_out / (V_in eta) (power balance), I_gnd = I_out (the load's return);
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
    from haslam.stage.integrate import exchange_rate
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
        best = min(par, key=lambda p: p["values"][iw])
        bp = pj.parent / f"{board}.{tag}.t{best['trial']}.kicad_pcb"
        if not bp.exists():
            rows.append(dict(board=board, cell=cell, module=None, why=f"{bp.name} missing"))
            continue
        b = load(str(bp))
        st = next((s for s in build(b, facts=False).get("structures") or [] if s.get("id") == cell), None)
        m = export(str(bp), st)
        m["source"].update(trial=best["trial"], search=str(pj))
        m.update(objectives=objs, values=best["values"], knobs=best.get("knobs") or {},
                 exchange=dict(lambda_W_per_mm2=exchange_rate(par, objs, best["trial"]),
                               rule="smallest dW/dR to a Pareto member using less routing room"))
        facts = None
        if a.facts and (Path(a.facts) / f"{board}.facts.json").exists():
            facts = json.loads((Path(a.facts) / f"{board}.facts.json").read_text())
        m["currents"] = currents(bp, cell, facts)
        (out / board).mkdir(parents=True, exist_ok=True)
        f = out / board / f"{tag}.module.json"
        f.write_text(json.dumps(m, indent=1))
        rows.append(dict(board=board, cell=cell, module=str(f), trial=best["trial"], watts=best["values"][iw],
                         lam=m["exchange"]["lambda_W_per_mm2"], currents=m["currents"]))
    print(json.dumps(rows, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
