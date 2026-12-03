# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A width_check.py netlist for a corpus board, which has no haslamsynth netlist (no per-net i_max).

    corpus_netlist.py BOARD.kicad_pcb OUT.json [--margin 3] [--operating FACTS.json] [--copper-from HUMAN.kicad_pcb]
                      [--tiers declared,dc_plan,part_rating,rail_return,copper]

Nets: the circuit brief's rails, grounds and switch nodes (haslam.circuit.brief), each with the current of the first
estimate tier that covers it (synth/scripts/net_current.py, the estimator width_check.py uses for nets a design does
not state): declared (the operating facts' nets.I_A) > dc_plan (margin x the evaluator's DC plan current, per net;
margin defaults to power_copper's current_margin, 3) > part_rating (fuse hold current, USB VBUS 0.5 A; regulator,
ferrite, inductor, connector ratings) > rail_return (a ground: its largest rail) > copper (what the net's own wide
copper carries at the gate's limit). Per net: `i_max`, `tier`, `i_max_src` (the evidence), `confidence` (high /
medium fail the gate, low only warns), `shape` (the flow to spread it with), `v` = [the brief's volts] when it has
one, `kind` = power / ground / switching. `--copper-from`: take the copper tier from another file of the same board
(the human layout, when BOARD is a router's output: judge the router against the designer's copper, not its own).
`--tiers dc_plan` gives corpus-combo's plan-only netlist (with per-net plan currents). `board.trace_rise_c` = 10 C
(width_check's default). Coverage before / after: docs/research/routing/power-net-track-width.md (W11.2).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "llm-design" / "synth" / "scripts"))


def build(board_path, margin=None, operating=None, tiers=None, copper_from=None):
    import net_current as NC
    est, meta = NC.estimate(board_path, operating=operating, margin=margin, tiers=tiers, copper_from=copper_from)
    nets = [est[n] for n in sorted(est)]
    by = Counter(f"{d['tier']}/{d['confidence']}" for d in nets)
    return dict(board=dict(trace_rise_c=10.0), nets=nets,
                source=dict(kind="corpus_netlist", estimator="net_current", margin=meta["margin"],
                            plan_error=meta["plan_error"], power_nets=meta["power_nets"], judged=len(nets),
                            by_tier=dict(sorted(by.items())), tiers=meta["tiers"], copper_from=copper_from and
                            str(copper_from)))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--margin", type=float, default=None)
    ap.add_argument("--operating")
    ap.add_argument("--copper-from", help="the copper tier from this board file (the human layout)")
    ap.add_argument("--tiers", help="comma list of estimate tiers (default all)")
    a = ap.parse_args(argv)
    op = json.loads(Path(a.operating).read_text()) if a.operating else None
    nl = build(a.board, a.margin, op, a.tiers.split(",") if a.tiers else None, a.copper_from)
    Path(a.out).write_text(json.dumps(nl, indent=1))
    s = nl["source"]
    print(f"corpus_netlist: {s['judged']} of {s['power_nets']} power nets with a current; by tier {s['by_tier']}"
          + (f"; no DC plan ({s['plan_error']})" if s["plan_error"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
