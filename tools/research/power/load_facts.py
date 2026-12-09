# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Operating-load facts for evaluating a board's power stages at a realistic load, standing in for what the design
LLM states in its intent (the evaluator otherwise takes an export connector's sustained draw as a small prior).

    load_facts.py OUT_DIR BOARD_ID [BOARD_ID ...] [--power-frac 0.6] [--mcu-frac 0.1]

Per commutation cell: the rated output current R (haslam.stage.ledger's own rating source: the datasheet's
I_out max, else the inductor's rating, else the part table, else the class rating). The board's role decides the
load (the user's guidance for stating loads): when the stage's output rail leaves the board through a connector
the board exists to convert power, load = power_frac x R, drawn through that connector (parts.<conn>.I_A_by_rail
and I_sustained_A_by_rail on the rail); otherwise the rail powers on-board parts (an MCU and a few peripherals),
cells.<id>.I_out_A = mcu_frac x R. Each statement carries its `why`. Writes OUT_DIR/<board>.facts.json (merged
over the board's own intent facts, which win where they state the same key) and prints the classification.
"""
import argparse
import copy
import json
import os
import sys
from pathlib import Path

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))


def rating(board, cell):
    """(R amps, source text) the ledger derives I_out from, or (None, why)."""
    from haslam.stage import ledger as LG
    rec = LG.stage_facts(board, cell)["I_out_A"]
    if rec.get("source") in ("stated", "intent"):
        return None, f"I_out stated ({rec.get('basis')})"
    f_hi = LG.PRIORS["I_frac_of_rating"][2]
    hi = (rec.get("interval") or [None, None])[1]
    if hi is None:
        return None, "no rating"
    return hi / f_hi, rec.get("basis") or ""


def classify(board, brief, cell):
    """(role, connectors on the output rail): 'power' when the stage's output leaves through a connector."""
    members = {cell.get(k) for k in ("controller", "inductor", "rectifier")} | set((cell.get("switches") or {}).values())
    for k in ("caps", "input_caps", "output_caps"):
        members |= set(cell.get(k) or [])
    vout = cell.get("vout")
    parts = brief.get("parts") or {}
    conns = []
    for fp in board.footprints:
        if fp.uuid in members or not any(p.net == vout for p in fp.pads):
            continue
        if (parts.get(fp.uuid) or {}).get("kind") == "connector":
            conns.append(fp.ref)
    return ("power" if conns else "onboard"), sorted(conns)


PASSIVE = {"resistor", "capacitor", "inductor", "ferrite", "connector", "testpoint", "mounting", "jumper", "fiducial"}


def consumers(board, brief, cell):
    """{ref: supply pads on the cell's output rail} of the active parts it powers on the board (not the stage's own
    members, not passives): where an on-board load draws its current."""
    members = {cell.get(k) for k in ("controller", "inductor", "rectifier")} | set((cell.get("switches") or {}).values())
    for k in ("caps", "input_caps", "output_caps"):
        members |= set(cell.get(k) or [])
    parts = brief.get("parts") or {}
    out = {}
    for fp in board.footprints:
        if fp.uuid in members or (parts.get(fp.uuid) or {}).get("kind") in PASSIVE:
            continue
        n = sum(1 for p in fp.pads if p.net == cell.get("vout"))
        if n:
            out[fp.ref] = n
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("out_dir")
    ap.add_argument("boards", nargs="+")
    ap.add_argument("--power-frac", type=float, default=0.6)
    ap.add_argument("--mcu-frac", type=float, default=0.1)
    ap.add_argument("--role", action="append", default=[], metavar="BOARD:CELL=power|onboard:WHY",
                    help="the LLM's judgment where the connector test cannot tell (a charger's battery pads, an "
                         "amplifier's supply): sets the role and records why")
    a = ap.parse_args(argv)
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.intent.facts import facts_of, for_board
    out = Path(a.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for bid in a.boards:
        path = CORPUS / "boards" / bid / "board.kicad_pcb"
        b = load(str(path))
        brief = build(b, facts=False)
        doc, _p = for_board(path)
        f = copy.deepcopy(facts_of(doc)) if doc else {}
        for cell in [s for s in brief.get("structures") or [] if s.get("kind") == "commutation_cell"]:
            R, src = rating(b, cell)
            role, conns = classify(b, brief, cell)
            judged = None
            for r in a.role:
                key, val = r.split("=", 1)
                if key == f"{bid}:{cell['id']}":
                    role, judged = val.split(":", 1)
                    break
            if R is None:
                print(f"{bid[:40]:40} {cell['id']:22} {role:8} skip: {src}")
                continue
            frac = a.power_frac if role == "power" else a.mcu_frac
            amps = round(frac * R, 4)
            why = (f"stated load for evaluation: {frac:g} x the stage's rated output {R:.3g} A ({src}); "
                   + (f"the output rail {cell.get('vout')} leaves the board through {', '.join(conns) or 'its load'} "
                      f"(a power conversion stage)" if role == "power" else
                      f"the output rail {cell.get('vout')} powers on-board parts only (MCU-class board)"))
            if judged:
                why += f"; role set by the design's judgment: {judged}"
            if role == "power" and conns:
                sinks = {conns[0]: 1}
            else:
                # on-board loads: the stated current split over the rail's active parts by their supply pads on it
                # (the evaluator's own split of a part's current over its rails)
                sinks = consumers(b, brief, cell)
            tot = sum(sinks.values())
            for ref, n in sinks.items():
                d = f.setdefault("parts", {}).setdefault(ref, {})
                for key in ("I_A_by_rail", "I_sustained_A_by_rail"):
                    d.setdefault(key, {}).setdefault(cell["vout"], round(amps * n / tot, 4))
                d.setdefault("why", why)
            c = f.setdefault("cells", {}).setdefault(cell["id"], {})
            c.setdefault("I_out_A", amps)
            c.setdefault("why", why)
            print(f"{bid[:40]:40} {cell['id']:22} {role:8} R {R:6.3g} A -> {amps:6.3g} A  into "
                  f"{', '.join(f'{r} {amps * n / tot:.3g}' for r, n in sinks.items()) if tot else 'NOTHING (no load part)'}")
        (out / f"{bid}.facts.json").write_text(json.dumps(f, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
