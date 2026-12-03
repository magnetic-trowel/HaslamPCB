# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A width_check.py netlist for a corpus board, which has no haslamsynth netlist (no per-net i_max).

    corpus_netlist.py BOARD.kicad_pcb OUT.json [--margin 3] [--operating FACTS.json]

Nets: the circuit brief's rails, grounds and switch nodes (haslam.circuit.brief) that the evaluator's DC plan
(haslam.excite.dc.planned_injections, the board's facts else class priors) gives a current. Per net:
- `i_max` = margin x the plan's typical current into the net's pads (sum of the positive injections); margin defaults
  to power_copper's current_margin (3), the repo's own typical-to-worst factor. Without load facts these currents are
  class priors (width-beyond-class: the plan covers ~30 % of corpus power nets), so the gate judges only those nets;
- `v` = [the brief's volts] when it has one; `kind` = power / ground / switching.
`board.trace_rise_c` = 10 C (width_check's default). The file records where each number came from.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

KIND = {"rail": "power", "ground": "ground", "switch_node": "switching"}


def build(board_path, margin=None, operating=None):
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build as brief_of
    from haslam.excite import dc as DC
    from haslam.route import power_copper as PC
    margin = PC.DEFAULTS["current_margin"] if margin is None else float(margin)
    board = load(Path(board_path))
    brief = brief_of(board)
    try:
        inj = DC.planned_injections(board, operating) or {}
        plan_err = None
    except Exception as e:      # noqa: BLE001 - no plan: an empty netlist (nothing judged)
        inj, plan_err = {}, f"{type(e).__name__}: {e}"
    net_of = {f"{f.ref}.{q.number}": q.net for f in board.footprints for q in f.pads if q.net}
    amps = defaultdict(float)
    for tok, a in inj.items():
        if a > 0 and net_of.get(tok):
            amps[net_of[tok]] += a
    nets = []
    for n, r in sorted((brief.get("nets") or {}).items()):
        role = (r or {}).get("role")
        if role not in KIND or amps.get(n, 0.0) <= 0:
            continue
        d = dict(name=n, kind=KIND[role], i_max=round(margin * amps[n], 6), i_typ=round(amps[n], 6),
                 i_source="dc plan x margin")
        if r.get("volts"):
            d["v"] = [float(r["volts"])]
        nets.append(d)
    return dict(board=dict(trace_rise_c=10.0), nets=nets,
                source=dict(kind="corpus_netlist", margin=margin, plan_error=plan_err,
                            power_nets=sum(1 for r in (brief.get("nets") or {}).values() if (r or {}).get("role") in KIND),
                            judged=len(nets)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--margin", type=float, default=None)
    ap.add_argument("--operating")
    a = ap.parse_args(argv)
    op = json.loads(Path(a.operating).read_text()) if a.operating else None
    nl = build(a.board, a.margin, op)
    Path(a.out).write_text(json.dumps(nl, indent=1))
    print(f"corpus_netlist: {nl['source']['judged']} of {nl['source']['power_nets']} power nets with a plan current")
    return 0


if __name__ == "__main__":
    sys.exit(main())
