# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""BUG: haslam.em.topology.check/_bridge leaves a connection open when the raster cuts it in two or more places
between items.

The check compares raster pieces only at pads and vias. A track that lost two cells is three raster pieces; the
middle one holds no pad or via, so the split lists only the two end pieces, _bridge measures the distance between
THOSE (the whole middle piece), finds it over MAX_BRIDGE_MM + 2 cells and refuses: the solve reads the net open,
though each gap is two cells and two bridges through the middle piece restore it.

Shown: a 20 mm track between two pads that lost k cells: bridges made (want k), whether the pads end in one piece,
and the same with the proposed fix (bridge_fixed below: the split's net's item-less raster pieces join the
spanning tree as stepping stones; bridges that only reach a stepping stone are dropped).

Run: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_topology_bridge_chain.py
"""
import numpy as np
from scipy.spatial import cKDTree

from haslam import materials as MAT
from haslam.board.model import Board, Footprint, Pad, Stackup, Track
from haslam.em import solve as ES
from haslam.em import topology as T
from haslam.em.kicad import BoardMesh
from haslam.em.mesh import Mesh

P = 0.25


def board():
    pads = [Pad(number=n, net="S", kind="smd", shape="rect", size=(0.6, 0.6), lx=x, ly=0.0, lrot=0.0, x=x, y=0.0,
                layers=["F.Cu"], drill=0.0) for n, x in (("a", 0.0), ("b", 20.0))]
    fp = Footprint(ref="U1", value="", lib_id="", uuid="", x=0.0, y=0.0, rot=0.0, side="F", locked=False, pads=pads)
    st = Stackup(copper=["F.Cu", "B.Cu"], cu_thickness=[0.035, 0.035], gaps=[1.5], er=[4.5])
    tr = Track(uuid="t", net="S", layer="F.Cu", width=0.127, start=(0.0, 0.0), end=(20.0, 0.0))
    return Board(path="synthetic.kicad_pcb", version=1, footprints=[fp], tracks=[tr], vias=[], stackup=st)


def cut_mesh(cols):
    bm = BoardMesh(None, (-1, -1, 21, 1), P, b=board(), fills={}, topology=None)
    j = bm.m.cell(2.0, 0.0)[0]
    for i in cols:
        bm.m.lab[0, j, i] = -1
    return bm


def joined(bm):
    ts = [bm.pad("U1.a"), bm.pad("U1.b")]
    net = ES.Network(bm.m)
    return int(net.comp[net.term_node[ts[0]]]) == int(net.comp[net.term_node[ts[1]]])


def bridge_fixed(bm):
    """topology.check's repair with stepping stones: per split, Kruskal over its pieces plus the item-less raster
    pieces of its net, edges no longer than the limit; a bridge is kept only if it lies on a path between two of
    the split's own pieces."""
    m = bm.m
    rep = T.check(bm, repair=False)
    comp = m.copper_components()
    with_items = {int(comp[c]) for cs in T._item_cells(bm).values() for c in cs}
    p = m.pitch
    zc = np.array([l.z + l.t / 2 for l in m.layers])
    done = []
    for s in rep["splits"]:
        nid = m.nets.index(s["net"])
        stones = sorted({int(c) for c in np.unique(comp[m.lab == nid])} - with_items)
        pcs = list(s["pieces"]) + stones
        idx = {pc: np.nonzero(comp == pc) for pc in pcs}
        pts = {pc: np.c_[m.x0 + (idx[pc][2] + 0.5) * p, m.y0 + (idx[pc][1] + 0.5) * p, T.Z_TIE * zc[idx[pc][0]]] for pc in pcs}
        trees = {pc: cKDTree(pts[pc]) for pc in pcs}
        edges = []
        for a in range(len(pcs)):
            for c in range(a + 1, len(pcs)):
                d, k = trees[pcs[c]].query(pts[pcs[a]])
                q = int(np.argmin(d))
                if float(np.hypot(*(pts[pcs[a]][q][:2] - pts[pcs[c]][int(k[q])][:2]))) <= T.MAX_BRIDGE_MM + 2 * p:
                    edges.append((float(d[q]), pcs[a], q, pcs[c], int(k[q])))
        dsu, tree = T._DSU(), []
        for e in sorted(edges):
            if dsu.find(e[1]) != dsu.find(e[3]):
                dsu.union(e[1], e[3])
                tree.append(e)
        own = set(s["pieces"])
        while True:                                   # drop bridges that only reach a stepping stone
            deg = {}
            for e in tree:
                deg[e[1]] = deg.get(e[1], 0) + 1
                deg[e[3]] = deg.get(e[3], 0) + 1
            keep = [e for e in tree if not any(deg[x] == 1 and x not in own for x in (e[1], e[3]))]
            if len(keep) == len(tree):
                break
            tree = keep
        for _, a, qa, c, qc in tree:
            ca = tuple(int(x[qa]) for x in idx[a])
            cb = tuple(int(x[qc]) for x in idx[c])
            d = float(np.hypot(*(pts[a][qa][:2] - pts[c][qc][:2])))
            dz = abs(zc[ca[0]] - zc[cb[0]])
            n = len(m.terminals)
            ta, tb = T._cell_terminal(m, f"topo:{n}:a", ca), T._cell_terminal(m, f"topo:{n}:b", cb)
            length = max(d, p)
            R = Mesh.RHO_CU_OHM_MM * length / (p * min(m.layers[ca[0]].t, m.layers[cb[0]].t))
            if dz > 0:
                R += Mesh.RHO_CU_OHM_MM * dz / MAT.barrel_area_mm2(0.3, T.PLATING_MM)
            m.part(ta, tb, R=R, L=Mesh.THIN_L_H_PER_MM * (length + dz), name=f"bridge:{s['net']}")
            done.append(d)
    return done


def main():
    for cols in ((40,), (20, 40), (20, 40, 60), (20, 23), (12, 30, 47, 70)):
        bm = cut_mesh(cols)
        rep = T.check(bm)
        nb = len([q for q in bm.m.lumped if q.name == "bridge:S"])
        bm2 = cut_mesh(cols)
        gaps = bridge_fixed(bm2)
        print(f"cells lost at columns {cols}: topology.check bridges {nb} (not bridged: "
              f"{[b['gap_mm'] for b in rep['not_bridged']]} mm), pads joined: {joined(bm)}   |   with stepping stones: "
              f"bridges {len(gaps)} over {sorted(set(round(g, 3) for g in gaps))} mm, pads joined: {joined(bm2)}")


if __name__ == "__main__":
    main()
