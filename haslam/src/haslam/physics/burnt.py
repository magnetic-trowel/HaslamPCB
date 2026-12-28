# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Burnt connections of a routed board: copper that the current it is planned to carry heats past what the laminate
survives. A burnt track is an open track (user decision, 2026-12-28), so whoever ranks boards adds them to the
unconnected items (haslam.rank): else a router closes a 15 A connection with a signal's track and is rewarded for it.

    python -m haslam.physics.burnt BOARD.kicad_pcb [--intent FILE] [--design INPUT.kicad_pcb] [--json OUT]

What burns is damage, not a missed design limit: the temperature is that of the DC plan at its typical point
(haslam.physics.net_current.checked_plan), no margin on top, in the warmest ambient the intent states
(requirements.thermal.T_amb_C; else critical_physics.T_AMB_MAX_C), against the maximum operating temperature of FR-4
(critical_physics.T_LAMINATE_MAX_C). Copper is taken at its
resistance at that limit, where its heating settles whether it passes it. The temperature field is the width gate's
sheet solve (haslam.physics.copper_sheet), but each point sheds the heat of a track of its copper's width there (Film):
the gate's one film, a 5 mm track's, would overstate a 0.25 mm track's rise five times. Inner copper sheds as much as outer: IPC-2221 halves its ampacity by
assumption, and the measurements behind IPC-2152 found inner tracks no hotter.

One connected run of a net's copper above the limit, over its vias too, is one burnt connection. A net that is not
routed whole is solved part by part, each with the current that can flow in it: an open pin must not hide a track that
burns elsewhere on the net. The pin itself is KiCad's unconnected item and is not counted here.

A net is solved only when a track or a via of it could not carry all of the net's current were it endlessly long: on
most boards none, and then the pours are not refilled.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import shapely as sh

from haslam import materials as mat
from haslam.physics import copper_sheet, width

RISE_REF = 10.0     # K: the rise at which the films are fitted to IPC-2221, as in the width gate


@dataclass(frozen=True)
class Film:
    """Heat a copper face sheds, W/(mm^2 K), by the copper's width: the film with which an endless track of that width
    and thickness has IPC-2221's rise at its ampacity for RISE_REF."""
    t_mm: float
    top: float = width.W_SHEET

    def at(self, w):
        i = 1 / (np.asarray(w) * 1e-3 * self.t_mm * 1e-3)
        amps = width.ampacity(np.asarray(w), self.t_mm, RISE_REF)
        return amps * amps * width.RHO_CU * i / RISE_REF * 1e-3 / np.asarray(w)


def heating():
    """Resistance of copper at the laminate's limit over that at the reference temperature."""
    from haslam.route.critical_physics import T_LAMINATE_MAX_C
    return 1 + mat.ALPHA_CU * (T_LAMINATE_MAX_C - mat.T_REF_C)


def limit_k(ambient_c):
    """Rise (K) at the laminate's limit, of copper computed at the reference temperature's resistance."""
    from haslam.route.critical_physics import T_LAMINATE_MAX_C
    return (T_LAMINATE_MAX_C - ambient_c) / heating()


def _pads(board):
    """{net: [(REF.NUM, copper, layers)]}, one entry per shape of a pad."""
    from haslam.board.transform import to_board
    from haslam.place.legalize import pad_shape
    out = defaultdict(list)
    for fp in board.footprints:
        o, a, b = (np.array(to_board(*p, fp.x, fp.y, fp.rot, fp.side)) for p in ((0, 0), (1, 0), (0, 1)))
        turn = np.array([a - o, b - o])
        for p in fp.pads:
            if not p.net or not p.layers or not p.number:
                continue
            special = set(getattr(p, "layer_shapes", None) or ()) & set(p.layers)
            for lays, one in [([l for l in p.layers if l not in special], None)] + [([l], l) for l in sorted(special)]:
                lays = tuple(l for l in lays if l.endswith(".Cu"))
                if lays:
                    out[p.net].append((f"{fp.ref}.{p.number}", sh.transform(pad_shape(p, one), lambda q: q @ turn + o), lays))
    return out


def _outline(t):
    from haslam.route.arcs import track_coords
    return sh.LineString(track_coords(t)).buffer(t.width / 2)


def _parts(tracks, vias, pads, fills, copper):
    """The net's copper as connected parts: [(tracks, vias, pads, fills)]. Pads of one number are one terminal."""
    from scipy import sparse
    from scipy.sparse.csgraph import connected_components
    items = [("t", t, _outline(t), (t.layer,)) for t in tracks]
    items += [("v", v, sh.Point(v.x, v.y).buffer(v.size / 2), copper) for v in vias]
    items += [("p", p, p[1], p[2]) for p in pads]
    items += [("f", (l, g), g, (l,)) for l, gs in fills.items() for g in gs]
    links = []
    for layer in copper:
        on = [i for i, it in enumerate(items) if layer in it[3]]
        if on:
            geoms = [items[i][2] for i in on]
            a, b = sh.STRtree(geoms).query(geoms, predicate="dwithin", distance=1e-6)
            links.append((np.array(on)[a], np.array(on)[b]))
    first = {}
    same = [(i, first.setdefault(it[1][0], i)) for i, it in enumerate(items) if it[0] == "p"]
    a = np.concatenate([x for x, _ in links] + [np.array([i for i, _ in same], int)])
    b = np.concatenate([x for _, x in links] + [np.array([j for _, j in same], int)])
    _, label = connected_components(sparse.coo_matrix((np.ones(len(a)), (a, b)), shape=(len(items),) * 2), directed=False)
    out = []
    for k in range(label.max() + 1):
        mine = [it for it, l in zip(items, label) if l == k]
        pour = defaultdict(list)
        for kind, x, *_ in mine:
            if kind == "f":
                pour[x[0]].append(x[1])
        out.append(([x for kind, x, *_ in mine if kind == "t"], [x for kind, x, *_ in mine if kind == "v"],
                    [x for kind, x, *_ in mine if kind == "p"], dict(pour)))
    return out


def _flow(inj, pads):
    """({terminal: A}, total A) that can flow between the terminals of one connected part, or ({}, 0). Where the rest of
    the net is open, sources and loads do not balance: the smaller side flows."""
    here = {k: inj[k] for k in dict.fromkeys(p[0] for p in pads) if inj.get(k)}
    give, take = sum(v for v in here.values() if v > 0), -sum(v for v in here.values() if v < 0)
    amps = min(give, take)
    if amps <= 0:
        return {}, 0.0
    return {k: v * amps / (give if v > 0 else take) for k, v in here.items()}, amps


def _might(tracks, vias, amps, t_of, limit):
    """Whether any track or via, endlessly long and with all the current, would pass the limit."""
    def over(w, layer):
        t = t_of.get(layer, mat.CU_1OZ_MM)
        return width.ipc_rise(amps, w, t, RISE_REF) > limit
    if any(over(w, l) for w, l in {(t.width, t.layer) for t in tracks}):
        return True
    from haslam.route.critical_physics import via_current
    return any(amps > via_current(d, dT=limit) for d in {v.drill for v in vias})


def _runs(field, vias, limit):
    """[(hottest K, (x, y, layer))] of the connected runs of triangles above the limit; vias join the layers."""
    pieces = []
    for layer, tri, temp in field:
        hot = temp > limit
        if hot.any():
            polys = sh.polygons(tri[hot])
            for g in sh.get_parts(sh.union_all(sh.buffer(polys, 1e-6))):
                on = np.flatnonzero(sh.intersects(polys, g))
                k = on[np.argmax(temp[hot][on])]
                pieces.append((g, float(temp[hot][k]), (*tri[hot][k].mean(axis=0).round(3).tolist(), layer)))
    group = list(range(len(pieces)))

    def root(i):
        while group[i] != i:
            i = group[i]
        return i
    for v in vias:
        land = sh.Point(v.x, v.y).buffer(v.size / 2)
        met = [i for i, p in enumerate(pieces) if p[0].distance(land) <= 1e-6]
        for i in met[1:]:
            group[root(i)] = root(met[0])
    best = {}
    for i, (_g, k, at) in enumerate(pieces):
        best[root(i)] = max(best.get(root(i), (0.0, None)), (k, at), key=lambda x: x[0])
    return sorted(best.values(), key=lambda x: -x[0])


def connections(board, inj, fills=None, ambient_c=None):
    """dict(burnt=[dict(net, amps, rise_c, x, y, layer)], unresolved={net: why}) of a loaded board under the planned
    terminal currents `inj` {"REF.NUM": A, positive into the copper}. `fills`: {net: {layer: [Polygon]}}, or a function
    that returns it (called only when a net must be solved). `ambient_c`: else the warmest a board is assumed to see."""
    from haslam.route.critical_physics import T_AMB_MAX_C
    copper = list(board.copper_layers) if getattr(board, "copper_layers", None) else list(board.stackup.copper)
    st = board.stackup
    t_of, z, thickness = {}, {}, board.thickness or 1.6
    if st is not None and st.copper == copper and len(st.gaps) == len(copper) - 1:
        t_of = dict(zip(copper, st.cu_thickness))
        depth = np.r_[0, np.cumsum([st.cu_thickness[k] / 2 + st.gaps[k] + st.cu_thickness[k + 1] / 2
                                    for k in range(len(copper) - 1)])]
    else:
        depth = np.linspace(0, thickness, len(copper))
    z = dict(zip(copper, depth.tolist()))
    limit = limit_k(T_AMB_MAX_C if ambient_c is None else ambient_c)
    tracks, vias = defaultdict(list), defaultdict(list)
    for t in board.tracks:
        if t.width > 0:
            tracks[t.net].append(t)
    for v in board.vias:
        vias[v.net].append(v)
    burnt, unresolved = [], {}
    for net, pads in sorted(_pads(board).items()):
        amps = _flow(inj, pads)[1]
        if not amps or not _might(tracks[net], vias[net], amps, t_of, limit):
            continue
        if callable(fills):
            fills = fills()
        pour = {l: list(gs) for l, gs in ((fills or {}).get(net) or {}).items() if gs}
        for ts, vs, ps, fl in _parts(tracks[net], vias[net], pads, pour, copper):
            flow, a = _flow(inj, ps)
            if not a or not _might(ts, vs, a, t_of, limit):
                continue
            layers = {t.layer for t in ts} | set(fl) | ({l for p in ps for l in p[2]} if vs else set())
            films = {l: Film(t_of.get(l, mat.CU_1OZ_MM)) for l in layers}
            try:
                r = copper_sheet.evaluate(net, ts, vs, ps, fl, flow, t_of, thickness, films, z=z, loss_map="review_triangles")
            except copper_sheet.OpenCircuit:
                continue                    # touching outlines that do not conduct: KiCad's unconnected item
            except (copper_sheet.Unsupported, sh.errors.GEOSException) as e:
                unresolved[net] = f"{type(e).__name__}: {e}"
                continue
            for k, (x, y, layer) in _runs([(l, tri, r["rise_map"][l] * a * a) for l, tri, _j, _w in r["density"]], vs, limit):
                burnt.append(dict(net=net, amps=round(a, 3), rise_c=round(k * heating(), 1), x=x, y=y, layer=layer))
    return dict(burnt=burnt, unresolved=unresolved)


def plan(board, path, intent=None):
    """(planned terminal currents {"REF.NUM": A}, warmest stated ambient or None, None), or ({}, None, why there is no
    plan) of a loaded board, under the DC plan of its circuit and its intent file (`intent`, else the one beside
    `path`)."""
    from haslam.excite.beliefs import board_facts, intent_value
    from haslam.physics.net_current import checked_plan
    try:
        facts = board_facts(intent, str(path))
        inj = checked_plan(board, facts)
    except (ValueError, KeyError, TypeError) as e:
        return {}, None, f"no DC plan ({type(e).__name__}: {e})"
    if not inj:
        return {}, None, "no DC plan: no rail with a source and a load"
    ambient = intent_value(facts, "requirements", "thermal", "T_amb_C")
    return inj, ambient[2] if ambient else None, None


def check(path, intent=None, board_path=None):
    """connections() of a board file under its plan(); `board_path`: the design a routed copy was made from, whose
    intent file is read. Without a plan: dict(burnt=[], unresolved={}, unchecked=why)."""
    from haslam.board.kicad_file import load
    board = load(path)
    inj, ambient, why = plan(board, board_path or path, intent)
    if why:
        return dict(burnt=[], unresolved={}, unchecked=why)

    def fills():
        from haslam.route.critical_recheck import fills_of
        return fills_of(path)
    return connections(board, inj, fills, ambient)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("--intent")
    ap.add_argument("--design", help="the board this one was routed from: its intent file is used")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    r = check(a.board, json.loads(Path(a.intent).read_text()) if a.intent else None, a.design)
    if a.json:
        Path(a.json).write_text(json.dumps(r, indent=1) + "\n")
    for b in r["burnt"]:
        print(f"burnt: {b['net']} {b['amps']:g} A, {b['rise_c']:g} K over ambient at ({b['x']:g}, {b['y']:g}) {b['layer']}")
    print(f"{len(r['burnt'])} burnt connection(s)" + (f"; unresolved {r['unresolved']}" if r["unresolved"] else "")
          + (f"; not checked: {r['unchecked']}" if r.get("unchecked") else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
