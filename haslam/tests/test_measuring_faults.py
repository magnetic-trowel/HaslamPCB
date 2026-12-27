# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Three faults of the physics numbers found by re-describing finished layouts: the return of a
capacitor on the back taken through the far plane, a cell window off the board solve's raster, a rail without a loss
counted as 0 mW."""
import math

import pytest
from place_terms_fixtures import NETS, board, cap0402, fp
from shapely.geometry import box

from haslam.board.model import Track, Via
from haslam.excite import hotloop as HL
from haslam.physics import rail_loss as RL
from haslam.physics.fastloop import m_self
from haslam.route import critical_recheck as CR

IN = ("In1.Cu", "In2.Cu")


def _decap(side):
    """U1 and C1 on `side` of a symmetric 4-layer board, GND on both inner planes, a GND via beside each GND pad."""
    outer = "F.Cu" if side == "F" else "B.Cu"
    m = 1 if side == "F" else -1        # a part on the back is mirrored in y; its via follows
    u = fp("U1", "Package_SO:SO-4", [("1", "3V3", 0, 0, 0.5, 0.5), ("2", "GND", 0, 3.0, 0.5, 0.5)], 30.0, 20.0, side=side)
    c = cap0402("C1", "3V3", "GND", 33.0, 20.0, side=side)
    for f in (u, c):
        for p in f.pads:
            p.layers = [outer]
    b = board([u, c], planes=[("GND", l) for l in IN])
    rb = CR.RoutedBoard(b, fills={}, brief=_brief())
    at = {(r, n): rb.terminal(f"uuid-{r}", [n]) for r, n in (("U1", "1"), ("U1", "2"), ("C1", "1"), ("C1", "2"))}
    xy = {k: (t["x"], t["y"]) for k, t in at.items()}
    b.tracks, b.vias = [], []

    def track(net, a, z):
        b.tracks.append(Track(uuid=f"t{len(b.tracks)}", net=net, layer=outer, width=0.3, start=a, end=z))
    track("3V3", xy["U1", "1"], xy["C1", "1"])
    for k in (("U1", "2"), ("C1", "2")):
        v = (xy[k][0], xy[k][1] + 0.8 * m)
        track("GND", xy[k], v)
        b.vias.append(Via(uuid=f"v{k[0]}", net="GND", x=v[0], y=v[1], size=0.6, drill=0.3, layers=["F.Cu", "B.Cu"]))
    fills = {"GND": {l: [box(0, 0, 60, 40)] for l in IN}}
    return CR.RoutedBoard(b, fills=fills, brief=_brief())


def _brief():
    return dict(nets=NETS, parts={"uuid-U1": dict(ref="U1", kind="ic"), "uuid-C1": dict(ref="C1", kind="capacitor")},
                structures=[])


@pytest.mark.parametrize("side, near", [("F", "In1.Cu"), ("B", "In2.Cu")])
def test_the_return_takes_the_near_plane_on_either_side(side, near):
    rb = _decap(side)
    p = CR.hop_pieces(rb, "GND", rb.terminal("uuid-C1", ["2"]), rb.terminal("uuid-U1", ["2"]))
    assert {q[1] for q in p if q[0] == "pour"} == {near}


def test_a_capacitor_reads_the_same_on_the_front_and_mirrored_to_the_back():
    v = [CR.pair_loop(_decap(s), "uuid-U1", ["1"], "uuid-C1", "3V3", "GND", ["2"]) for s in "FB"]
    assert v[0][1] == v[1][1] == 0
    assert v[0][0] == pytest.approx(v[1][0], rel=1e-6)


def test_a_barrel_costs_its_inductance_and_only_where_the_layer_changes():
    g = _decap("B").graph("GND")
    k = next(i for i, n in enumerate(g.nodes) if n[0] == "via")
    assert g.barrel(k, "B.Cu", "B.Cu") == g.barrel(k, None, "In1.Cu") == 0.0
    near, far = g.barrel(k, "B.Cu", "In2.Cu"), g.barrel(k, "B.Cu", "In1.Cu")
    assert 0 < near < far == pytest.approx(m_self(abs(g.z["B.Cu"] - g.z["In1.Cu"]), 0.15))


def test_a_cell_window_lies_on_the_board_raster_and_inside_the_board():
    bw = (10.03, 5.11, 40.03, 25.0)
    w = HL.on_raster((12.0, 6.0, 20.0, 12.3), bw, 0.25)
    for v, o in zip(w, (bw[0], bw[1]) * 2):
        assert math.isclose((v - o) / 0.25, round((v - o) / 0.25), abs_tol=1e-6)
    assert w[0] <= 12.0 and w[1] <= 6.0 and w[2] >= 20.0 and w[3] >= 12.3
    assert max(12.0 - w[0], 6.0 - w[1], w[2] - 20.0, w[3] - 12.3) < 0.25
    assert HL.on_raster(w, bw, 0.25) == pytest.approx(w)                 # already on it: unchanged
    assert HL.on_raster(bw, bw, 0.25) == bw                              # the whole board stays the whole board


REPORTS_A = {"VOUT": dict(selected=dict(loss_mw=10.0, side_mw=0.5)), "GND": dict(selected=dict(loss_mw=4.0)),
             "VIN": dict(selected=dict(loss_mw=7.0))}
REPORTS_B = {"VOUT": dict(selected=dict(loss_mw=9.0)),
             "GND": dict(status="unresolved", original=dict(fail=["duplicate pad tokens"])),
             "VIN": dict(status="unresolved", original=dict(fail=["injected terminals disconnected"], open=True))}


def test_a_rail_without_a_loss_is_named_and_never_counted_as_zero():
    a, b = RL.of_reports(REPORTS_A), RL.of_reports(REPORTS_B)
    assert a["VOUT"] == dict(loss_mw=10.5)
    assert b["GND"] == dict(why="duplicate pad tokens", open=False) and b["VIN"]["open"]
    r = RL.compare(a, b)
    assert (r["nets"], r["a_mw"], r["b_mw"]) == (["VOUT"], 10.5, 9.0)
    assert r["left_out"] == {"GND": (None, "duplicate pad tokens"), "VIN": (None, "injected terminals disconnected")}


def test_no_rail_solved_in_both_is_no_number():
    r = RL.compare(RL.of_reports({}), RL.of_reports(REPORTS_A))
    assert r["a_mw"] is None and r["b_mw"] is None and r["left_out"]["VIN"] == ("not reported", None)


def test_the_quotes_and_the_evaluator_take_the_same_cell_window():
    """One window rule for the evaluator and both quote engines: on the lines of the board solve's raster."""
    import inspect

    from haslam.excite import evaluate, hotloop
    assert inspect.signature(evaluate.evaluate).parameters["pitch"].default == hotloop.BOARD_PITCH
    bw = (0.1, 0.1, 30.1, 20.1)
    win = hotloop.cell_window((5.03, 6.07, 9.01, 8.02), 2.0, bw)
    assert win == hotloop.on_raster((3.03, 4.07, 11.01, 10.02), bw, hotloop.BOARD_PITCH)
    assert win[0] <= 3.03 and win[3] >= 10.02
