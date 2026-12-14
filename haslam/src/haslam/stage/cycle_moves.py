# SPDX-License-Identifier: GPL-3.0-or-later
"""Proposals only for generated, isolated stages. Always refill and recheck."""
from copy import deepcopy
import math
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.route import critical_write as writer
from . import escape


def direct_launch(src, dest, exits, cell, direction, *, amps, reach_mm):
    """Move the winding-side exit directly onto a short, full-width approach.

    The caller chooses an allowed cardinal direction. Old copper stays in
    place so this proposal never deletes a branch serving another pad.
    """
    if direction not in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        raise ValueError("need cardinal direction")
    if not all(math.isfinite(x) and x > 0 for x in (amps, reach_mm)):
        raise ValueError("invalid launch")
    if cell["class"] not in ("buck", "boost") or cell.get("topology") not in (None, cell["class"]):
        raise ValueError("need simple converter")
    net = cell["vin" if cell["class"] == "boost" else "vout"]
    ports = deepcopy(exits)
    entry, = [e for e in ports if e["net"] == net]
    b = load(str(src))
    ind, = [f for f in b.footprints if f.uuid == cell["inductor"]]
    pad, = [p for p in ind.pads if p.net == net]
    layer = ind.side+".Cu"
    if not escape._on(pad, layer):
        raise ValueError("inaccessible winding terminal")
    old = entry["port"]
    current = max(amps, abs(old.get("current_A") or 0.), abs(old.get("design_current_A") or 0.))
    width = max(old["w_mm"], math.ceil(1000*escape.lane_width(b, net, current, layer))/1000)
    start = pad.x, pad.y
    end = tuple(round(a + reach_mm*d, 6) for a, d in zip(start, direction))
    track = net, layer, width, start, end
    Path(dest).mkdir(parents=True)
    path = writer.stage(src, dest, "trial")
    with writer.seeded_uuids(writer.uuid_seed(Path(src).read_bytes().hex(), track)):
        writer.append_items(path, path, tracks=[(*track, writer.new_uuid(), False)])
    entry.update(previous_port=old, w_mm=width, length_mm=reach_mm, vias=0,
                 port=dict(old, x=end[0], y=end[1], layer=layer, w_mm=width, design_current_A=current))
    return path, ports
