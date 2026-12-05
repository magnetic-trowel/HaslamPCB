# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verification of haslam.em.topology on random synthetic boards.

1. reference(): the pad/via partition against a brute-force one (all pairs of same-net, same-layer copper
   within TOUCH_MM, plus each via's and through-hole pad's layers), and unchanged when the tracks and vias
   are given in another order.
2. _bridge(): a track that lost one cell is bridged over the two-cell gap with R = rho * gap / (pitch * t) and
   1 nH/mm; a second check then finds no split. (Two or more lost cells: nc_topology_bridge_chain.py, a bug.)

Run: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_topology_reference.py
"""
import itertools

import numpy as np
from shapely.geometry import LineString, Point, box

from haslam.board.model import Board, Footprint, Pad, Stackup, Track, Via
from haslam.em import topology as T
from haslam.em.kicad import BoardMesh
from haslam.em.mesh import Mesh

P = 0.25


def _pad(num, net, x, y, w, h, layers=("F.Cu",), drill=0.0):
    return Pad(number=str(num), net=net, kind="thru_hole" if drill else "smd", shape="rect", size=(w, h), lx=x, ly=y,
               lrot=0.0, x=x, y=y, layers=list(layers), drill=drill)


def _board(pads, tracks=(), vias=()):
    fp = Footprint(ref="U1", value="", lib_id="", uuid="", x=0.0, y=0.0, rot=0.0, side="F", locked=False,
                   pads=list(pads))
    st = Stackup(copper=["F.Cu", "B.Cu"], cu_thickness=[0.035, 0.035], gaps=[1.5], er=[4.5])
    return Board(path="synthetic.kicad_pcb", version=1, footprints=[fp], tracks=list(tracks), vias=list(vias),
                 stackup=st)


def random_board(rng):
    pads, tracks, vias = [], [], []
    nets = ["A", "B", "C"]
    for k in range(14):
        th = rng.random() < 0.2
        pads.append(_pad(k + 1, nets[int(rng.integers(3))], float(rng.uniform(0, 12)), float(rng.uniform(0, 12)), 0.6, 0.6,
                         layers=("F.Cu", "B.Cu") if th else (("F.Cu",) if rng.random() < 0.6 else ("B.Cu",)),
                         drill=0.3 if th else 0.0))
    for k in range(30):
        a = rng.uniform(0, 12, 2)
        b = np.clip(a + rng.uniform(-5, 5, 2), 0, 12)
        if rng.random() < 0.5:                     # start on a pad, so clusters form
            p = pads[int(rng.integers(len(pads)))]
            a, net = np.array([p.x, p.y]), p.net
            layer = p.layers[int(rng.integers(len(p.layers)))]
        else:
            net, layer = nets[int(rng.integers(3))], ("F.Cu", "B.Cu")[int(rng.integers(2))]
        tracks.append(Track(uuid=f"t{k}", net=net, layer=layer, width=0.2, start=tuple(map(float, a)), end=tuple(map(float, b))))
        if rng.random() < 0.4:
            vias.append(Via(uuid=f"v{k}", net=net, x=float(b[0]), y=float(b[1]), size=0.6, drill=0.3, layers=["F.Cu", "B.Cu"]))
    return pads, tracks, vias


def brute(pads, tracks, vias):
    """{item: cluster id} by all-pairs touching, per net and layer."""
    nodes = []
    for p in pads:
        for l in p.layers:
            nodes.append((p.net, l, ("pad", f"U1.{p.number}"), box(p.x - 0.3, p.y - 0.3, p.x + 0.3, p.y + 0.3)))
    for k, v in enumerate(vias):
        for l in ("F.Cu", "B.Cu"):
            nodes.append((v.net, l, ("via", k), Point(v.x, v.y).buffer(v.size / 2, quad_segs=8)))
    for k, t in enumerate(tracks):
        nodes.append((t.net, t.layer, ("track", k), LineString([t.start, t.end]).buffer(t.width / 2, quad_segs=8)))
    par = list(range(len(nodes)))

    def find(i):
        while par[i] != i:
            i = par[i]
        return i
    for i, j in itertools.combinations(range(len(nodes)), 2):
        a, b = nodes[i], nodes[j]
        if a[2] == b[2] or (a[0] == b[0] and a[1] == b[1] and a[3].distance(b[3]) <= T.TOUCH_MM):
            par[find(i)] = find(j)
    return {nd[2]: find(i) for i, nd in enumerate(nodes) if nd[2][0] != "track"}


def partition(d):
    g = {}
    for k, v in d.items():
        g.setdefault(v, set()).add(k)
    return sorted(sorted(map(str, s)) for s in g.values())


def main():
    rng = np.random.default_rng(0)
    bad = perm_bad = 0
    n = 40
    for trial in range(n):
        pads, tracks, vias = random_board(rng)
        win = (-1, -1, 13, 13)
        bm = BoardMesh(None, win, P, b=_board(pads, tracks, vias), fills={}, topology=None)
        ref = T.reference(bm)
        bad += partition(ref) != partition(brute(pads, tracks, vias))
        # another order of tracks and vias (via items are indexed: map them back)
        tp = list(rng.permutation(len(tracks)))
        vp = list(rng.permutation(len(vias)))
        bm2 = BoardMesh(None, win, P, b=_board(pads, [tracks[i] for i in tp], [vias[i] for i in vp]), fills={}, topology=None)
        ref2 = {(k if k[0] == "pad" else ("via", int(vp[k[1]]))): v for k, v in T.reference(bm2).items()}
        perm_bad += partition(ref) != partition(ref2)
    print(f"1. reference(): {n} random boards (14 pads, 30 tracks, ~12 vias, 3 nets, 2 layers): {bad} differ from "
          f"the brute-force partition, {perm_bad} change with the order of tracks and vias")

    print("2. _bridge(): a 20 mm track that lost one cell")
    for k in (1,):
        pads = [_pad("a", "S", 0.0, 0.0, 0.6, 0.6), _pad("b", "S", 20.0, 0.0, 0.6, 0.6)]
        bm = BoardMesh(None, (-1, -1, 21, 1), P, b=_board(pads, [Track(uuid="t", net="S", layer="F.Cu", width=0.127,
                                                                    start=(0.0, 0.0), end=(20.0, 0.0))]), fills={}, topology=None)
        j = bm.m.cell(2.0, 0.0)[0]
        cols = sorted(rng.choice(np.arange(8, 76, 3), size=k, replace=False))       # never adjacent: k + 1 pieces
        for i in cols:
            bm.m.lab[0, j, i] = -1
        comp0 = bm.m.copper_components()
        npieces = len({int(c) for c in comp0[0, j, 4:80] if c >= 0})
        rep = T.check(bm)
        br = [q for q in bm.m.lumped if q.name == "bridge:S"]
        gaps = sorted(b["gap_mm"] for b in rep["bridged"])
        Rs = sorted(q.R for q in br)
        want_R = Mesh.RHO_CU_OHM_MM * 2 * P / (P * 0.035)
        again = T.check(bm, repair=False)
        print(f"   k = {k}: raster pieces {npieces}, bridges {len(br)} (want {npieces - 1}), gaps {set(gaps)} mm (want "
              f"{{{2 * P}}}), R {Rs[0] * 1e3:.4f}..{Rs[-1] * 1e3:.4f} mohm (rho gap / (p t) = {want_R * 1e3:.4f}), "
              f"L {br[0].L * 1e9:.3f} nH; splits on a second check: {len(again['splits'])}")


if __name__ == "__main__":
    main()
