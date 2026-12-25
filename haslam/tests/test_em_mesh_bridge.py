# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.mesh: a thin track whose raster cells a fine-pitch neighbour of another net already owns stays
connected (bridge_gaps), with its resistance."""
import pytest

from haslam.em import solve as ES
from haslam.em.mesh import Layer, Mesh


def test_a_thin_track_squeezed_by_a_neighbour_stays_connected():
    m = Mesh.over(0, -2, 6, 2, 0.25, [Layer("T", 0.0, 0.035, 1)])
    m.paint_line(0, "A", [(0.2, 0.05), (5.8, 0.05)], 0.15)          # painted first: owns row 0
    # B detours through A's row (0.15 mm away, the same raster cells) between two points above it
    m.paint_line(0, "B", [(1.0, 1.0), (1.0, 0.2), (5.0, 0.2), (5.0, 1.0)], 0.15)
    assert m.bridge_gaps() >= 1
    m.terminal("a0", 0, xy=(0.2, 0.05), net="A")
    m.terminal("a1", 0, xy=(5.8, 0.05), net="A")
    m.terminal("b0", 0, xy=(1.0, 1.0), net="B")
    m.terminal("b1", 0, xy=(5.0, 1.0), net="B")
    net = ES.Network(m)
    c = {t: int(net.comp[net.term_node[t]]) for t in ("a0", "a1", "b0", "b1")}
    assert c["a0"] == c["a1"] and c["b0"] == c["b1"] and c["a0"] != c["b0"]



def test_a_chain_end_cell_taken_by_other_copper_is_no_terminal():
    """Two thin A tracks meet at a point inside B's copper, so both chains stop short and an end bridge joins their last
    cells; afterwards another net takes one of those cells (a pad's centre cell, painted after the thin tracks:
    obd-solar's BB_SW2 chain end under a VBUS pad). The bridge must not ask for a terminal there: it raised "terminal
    bridge:eN:a: no copper under it" and failed the whole mesh (the 1 mm quote mesh of haslam.excite.cellquote)."""
    m = Mesh.over(0, -2, 6, 2, 0.25, [Layer("T", 0.0, 0.035, 1)])
    for x in (2.6, 2.875, 3.125, 3.4):
        m.paint_line(0, "B", [(x, -1.0), (x, 1.0)], 0.2)               # B first: owns a band around x = 3
    m.paint_line(0, "A", [(0.2, 0.05), (3.0, 0.05)], 0.15)
    m.paint_line(0, "A", [(3.0, 0.05), (5.8, 0.05)], 0.15)
    ends = [e for e in m.ends if e[1] == "A" and e[3] is not None and e[5] > 0]
    assert len(ends) >= 2                                              # both chains stopped short of x = 3
    for e in ends:
        m.lab[0][e[3]] = m.net_id("C")                                  # their end cells are another net's now
    m.bridge_gaps()                                                     # no ValueError
    # and the A track stays one piece: each taken end walks inward along its own chain to copper still the net's, so the
    # mesh does not build with a net split in two (a quote on it read L 0.0 nH through the open piece)
    m.terminal("a0", 0, xy=(0.2, 0.05), net="A")
    m.terminal("a1", 0, xy=(5.8, 0.05), net="A")
    net = ES.Network(m)
    assert net.comp[net.term_node["a0"]] == net.comp[net.term_node["a1"]]


def test_a_track_cut_by_the_window_keeps_its_resistance_per_length():
    """The bars of a track that leaves the window carried the length of the whole segment."""
    def R(x1):
        m = Mesh.over(0, 0, 10, 4, 0.25, [Layer("F", 0, 0.035, 1)])
        m.paint_line(0, "S", [(1.1, 2.1), (x1, 2.1)], 0.3)
        m.terminal("a", 0, xy=(1.1, 2.1), net="S")
        m.terminal("b", 0, xy=(9.1, 2.1), net="S")
        v, _ = ES.potentials(m, {"a": 1.0, "b": -1.0}, 0.0)
        return (v["a"] - v["b"]).real
    assert R(40.0) == pytest.approx(R(9.9), rel=0.02)
