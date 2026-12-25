# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""What the holes in a net's planes and pours cost: added resistance and voltage at the board's own DC currents.

Antipads that merge into a slot, foreign tracks through a plane and pours cut into necks all remove copper a supply or
return current would use. The cost is measured, not counted: the net's copper is solved as resistive sheets
(haslam.em.mesh, KiCad's own fill) with the currents of the DC plan (haslam.excite.dc.planned_injections), once as it
is and once with copper added:

  holes    every hole of every fill piece filled
  outline  the net's zones filled to their whole outline inside the board, as if nothing else were on those layers

By Rayleigh's monotonicity law adding copper never raises the loss of a resistive sheet, so the difference to `holes`
is an upper bound on what any repair of the holes can gain, and the difference to `outline` one on what any change to
the pours' interior can. A small bound clears the board's perforation; a large one is not yet a defect (a hole may be a
connector's own pads).

Per net: I_A (sum of the injected currents), P_mW, added_mV (the largest rise of the potential difference between two
current-carrying pads) and added_mohm = (P - P_filled) / I^2. The high-frequency side, the detour of a signal's return
round a hole under it, is haslam.physics.return_path's.

    analyze(board, brief=None, fills=None, injections=None) -> {net: row}
    python -m haslam.physics.plane_cuts BOARD [-o OUT.json]
"""
from __future__ import annotations

import json
import math

from shapely.geometry import Polygon
from shapely.ops import unary_union

PITCH_MM = 0.25         # raster cell; edge cells carry their true copper share (haslam.em.mesh)
CELLS_MAX = 600_000     # cell-layers of one solve: a larger board gets a coarser raster, reported as pitch_mm


def _polys(g):
    return [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and not p.is_empty]


def filled(per_layer):
    """{layer: [Polygon]} with every hole of every fill piece filled."""
    return {ly: _polys(unary_union([Polygon(p.exterior) for g in ps for p in _polys(g)])) for ly, ps in per_layer.items()}


def outlines(board, net, per_layer):
    """{layer: [Polygon]}: the net's zone outlines inside the board, with its fills (which other zones may shape)."""
    edge = unary_union(board.outline) if getattr(board, "outline", None) else None
    out = {}
    for ly, ps in filled(per_layer).items():
        gs = [z.outline for z in board.zones if z.net == net and ly in z.layers and z.outline is not None and not z.teardrop]
        g = unary_union([o.buffer(0) for o in gs]) if gs else Polygon()
        if edge is not None and not edge.is_empty:
            g = g.intersection(edge)
        out[ly] = _polys(unary_union([g] + ps))
    return out


def solve(board, net, per_layer, inj, pitch):
    """(potentials {token: V}, loss W) of `net`'s copper with these fills; None when its copper does not close."""
    from haslam.em.kicad import BoardMesh
    from haslam.em.solve import potentials
    x0, y0, x1, y1 = bounds(board, net, per_layer)
    m = BoardMesh(None, (x0, y0, x1, y1), pitch, nsub=1, b=board, fills={net: per_layer}, nets=[net])
    for t in inj:
        m.pad(t)
    V, info = potentials(m.m, inj, 0.0, read=list(inj))
    if info["unbalanced"] or not info["converged"]:
        return None
    V = {t: float(v.real) for t, v in V.items()}
    return V, sum(inj[t] * V[t] for t in inj)


def bounds(board, net, per_layer):
    from haslam.board import transform
    bs = [g.bounds for ps in per_layer.values() for g in ps]
    bs += [(min(t.start[0], t.end[0]), min(t.start[1], t.end[1]), max(t.start[0], t.end[0]), max(t.start[1], t.end[1]))
           for t in board.tracks if t.net == net]
    for f in board.footprints:
        for p in f.pads:
            if p.net == net:
                x, y = transform.pad_xy(f, p)
                bs.append((x, y, x, y))
    return min(b[0] for b in bs) - 2, min(b[1] for b in bs) - 2, max(b[2] for b in bs) + 2, max(b[3] for b in bs) + 2


def added_mv(V, V0):
    """The largest rise (mV) of a potential difference between two pads from V0 to V."""
    d = [V[t] - V0[t] for t in V]
    return 1e3 * (max(d) - min(d))


def net_row(board, net, per_layer, inj, pitch=PITCH_MM, variants=("holes", "outline")):
    amps = sum(a for a in inj.values() if a > 0)
    x0, y0, x1, y1 = bounds(board, net, per_layer)
    cells = (x1 - x0) * (y1 - y0) / pitch ** 2 * len(board.stackup.copper)
    pitch = pitch * math.sqrt(max(1.0, cells / CELLS_MAX))
    row = dict(I_A=round(amps, 4), pads=len(inj), pitch_mm=round(pitch, 3), layers=sorted(per_layer),
               fill_mm2=round(sum(g.area for ps in per_layer.values() for g in ps), 1))
    got = solve(board, net, per_layer, inj, pitch)
    if got is None:
        return dict(row, open=True)
    V, P = got
    row.update(P_mW=P * 1e3, R_mohm=1e3 * P / amps ** 2, spread_mV=1e3 * (max(V.values()) - min(V.values())))
    for name in variants:
        per = filled(per_layer) if name == "holes" else outlines(board, net, per_layer)
        ref = solve(board, net, per, inj, pitch)
        if ref is None:
            continue
        row[name] = dict(added_mV=added_mv(V, ref[0]), added_mohm=1e3 * (P - ref[1]) / amps ** 2,
                         added_mW=1e3 * (P - ref[1]))
    return row


def by_net(board, injections):
    """{net: {REF.NUM: A}} of the injections that balance on their net."""
    net_of = {f"{f.ref}.{p.number}": p.net for f in board.footprints for p in f.pads if p.net}
    out = {}
    for t, a in injections.items():
        if net_of.get(t):
            out.setdefault(net_of[t], {})[t] = a
    return {n: d for n, d in out.items()
            if any(a > 0 for a in d.values()) and abs(sum(d.values())) <= 1e-3 * sum(abs(a) for a in d.values())}


def analyze(board, brief=None, fills=None, injections=None, pitch=PITCH_MM):
    from pathlib import Path

    from haslam.board.kicad_file import load
    b = load(board) if isinstance(board, (str, Path)) else board
    if fills is None:
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(b.path)
    if injections is None:
        from haslam.excite.dc import planned_injections
        injections = planned_injections(b, None, brief=brief, per_net=True)
    out = {}
    for net, inj in sorted(by_net(b, injections).items()):
        if fills.get(net):
            try:
                out[net] = net_row(b, net, fills[net], inj, pitch)
            except (ValueError, KeyError) as e:          # a pad with no copper on the raster: this net is not judged
                out[net] = dict(error=f"{type(e).__name__}: {e}"[:200])
    return out


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog="python -m haslam.physics.plane_cuts", description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    text = json.dumps(analyze(a.board), indent=1)
    if a.out:
        with open(a.out, "w") as f:
            f.write(text)
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
