# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Move, turn or mirror a whole board with KiCad's own item operations (run by KiCad's Python; see evaluator_noise.py).

    python3 evaluator_noise_kicad.py JOBS.json      JOBS: [{src, dst, op, ...}]
op: save (read and write only), shift (dx, dy mm), turn (deg, about the board's middle), mirror (left-right, layers swapped).
Boards go through KiCad's plain reader and writer: no connectivity is built, so no copper changes its net."""
import json
import os
import sys
import tempfile

import pcbnew


def items(b):
    return list(b.GetFootprints()) + list(b.GetTracks()) + list(b.Zones()) + list(b.GetDrawings())


def main():
    io = pcbnew.PCB_IO_MGR
    with tempfile.TemporaryDirectory() as d:        # KiCad's image handlers, set up by a first LoadBoard
        p = os.path.join(d, "warm.kicad_pcb")
        with open(p, "w") as f:
            f.write('(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "8.0"))\n')
        pcbnew.LoadBoard(p)
    for j in json.load(open(sys.argv[1])):
        b = io.Load(io.KICAD_SEXP, j["src"])
        c = b.GetBoardEdgesBoundingBox().GetCenter()
        for it in items(b):
            if j["op"] == "shift":
                it.Move(pcbnew.VECTOR2I(pcbnew.FromMM(j["dx"]), pcbnew.FromMM(j["dy"])))
            elif j["op"] == "turn":
                it.Rotate(c, pcbnew.EDA_ANGLE(float(j["deg"]), pcbnew.DEGREES_T))
            elif j["op"] == "mirror":
                it.Flip(c, pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
            elif j["op"] != "save":
                raise SystemExit(f"unknown op {j['op']}")
        io.Save(io.KICAD_SEXP, j["dst"], b)
        print(j["op"], j["dst"], flush=True)


main()
