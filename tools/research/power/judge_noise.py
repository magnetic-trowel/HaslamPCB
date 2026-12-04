# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The judge's resolution: how much one stage's judged terms move when only the mesh's position under it moves.

    judge_noise.py OUT.jsonl FACTS.json BOARD.kicad_pcb [N]

BOARD is a stage-alone trial board (search.py --context free). Its rectangular outline is redrawn N times (default 6)
shifted by fractions of the evaluator's pitch in x and y (the copper does not move; the mesh origin follows the
outline), each judged by the full evaluator as the search judges. One line per shift: terms, limit u (typ and worst),
loop L and R. The spread per objective is the smallest difference a comparison of two layouts can resolve at one
pitch; haslam.stage.front.RESOLUTION holds the measured values."""
import json
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))


def main(out, facts_path, board, n=6, pitch=0.25):
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite.evaluate import evaluate
    from haslam.intent.facts import facts_of
    from haslam.stage import alone as AL
    from haslam.stage import terms as T
    from p2_stage import drc_counts, set_project
    set_project(Path(board).name.split(".cell_")[0])        # the corpus board's project rules beside every copy
    b = load(board)
    cell = next(s for s in build(b, facts=False)["structures"] if s.get("kind") == "commutation_cell")
    facts, _ports = AL.port_facts(b, cell, facts_of(json.loads(Path(facts_path).read_text())))
    text = Path(board).read_text()
    m = re.search(r'\(start ([-\d.]+) ([-\d.]+)\)\s*\(end ([-\d.]+) ([-\d.]+)\)(?=[^()]*\(stroke(?:[^()]|\([^()]*\))*\)'
                  r'\s*\(fill \w+\)\s*\(layer "Edge\.Cuts"\))', text)
    x0, y0, x1, y1 = (float(v) for v in m.groups())
    tmp = Path(out).parent / (Path(out).stem + ".work")
    tmp.mkdir(parents=True, exist_ok=True)
    for i in range(n):
        dx, dy = pitch * i / n, pitch * ((2 * i) % n) / n
        p = tmp / f"s{i}.kicad_pcb"
        shutil.copy2(board, p)
        for ext in (".kicad_pro", ".kicad_dru"):
            if Path(board).with_suffix(ext).exists():
                shutil.copy2(Path(board).with_suffix(ext), p.with_suffix(ext))
        AL.set_outline(p, (x0 - dx, y0 - dy, x1 - dx, y1 - dy))
        drc_counts(p, tmp / f"s{i}.drc.json")
        ev = evaluate(str(p), drc=str(tmp / f"s{i}.drc.json"), log=lambda *a: None, intent=facts)
        v = T.alone_view(T.full_view(ev, cell["id"]))
        rec = dict(shift=[dx, dy], terms=T.term_sums(v), cost_W=T.cost_W(v), limit_u=T.limit_u(v),
                   limit_us={k: [x["us"] for x in ns] for k, ns in v["limits"].items()}, cell_row=v["cell_row"])
        with open(out, "a") as fh:
            fh.write(json.dumps(rec, default=float) + "\n")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]) if len(sys.argv) > 4 else 6)
