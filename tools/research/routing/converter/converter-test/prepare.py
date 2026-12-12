# SPDX-License-Identifier: GPL-3.0-or-later
import json
from pathlib import Path

d = Path(__file__).resolve().parent
(d / "footprints/custom.pretty").mkdir(parents=True, exist_ok=True)
cfg = dict(outline=[76, 20], outline_required=True, fixed={}, holes=[], zones=[])


def add(r, x, y, pts, w=2, h=2):
    cfg["fixed"][r] = dict(x=x, y=y, rot=0)
    pads = "".join(
        f'(pad "{i}" smd rect (at {a} {b})(size {w} {h})(layers "F.Cu" "F.Mask"))' for i, a, b in pts
    )
    (d / "footprints/custom.pretty" / f"{r}TEST.kicad_mod").write_text(
        f'(footprint "{r}TEST" (version 20240108)(generator pcbnew)(layer "F.Cu")(attr smd){pads})'
    )


add("J1", 4, 6, [(1, 0, 0), (2, 0, 7)])
add("U1", 34, 6, [(1, 0, 0), (2, 0, 7), (3, 8, 0), (4, 8, 7)])
add("J2", 72, 6, [(3, 0, 0), (4, 0, 7)])
for i in range(4):
    add("X" + str(i + 1), 19 + 38 * (i // 2), 4.95 + 2.1 * (i % 2), [(1, 0, 0)], 16, 1)
(d / "board.json").write_text(json.dumps(cfg))
