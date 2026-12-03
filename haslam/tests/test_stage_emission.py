# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.emission: CM drive against closed forms, vendor-rule keep-outs and checks."""
import math
import os
from types import SimpleNamespace

import numpy as np
import pytest

from haslam.em.mesh import Layer, Mesh
from haslam.em.static import Stack
from haslam.stage import emission as E

CORPUS = os.path.expanduser("~/haslam-boards/boards")
BUCK = os.path.join(CORPUS, "hasanberkdasar-buck-converter-buck-converter", "board.kicad_pcb")


def _sw_over_plane(a, b, h, er, pitch, extra=None):
    G = 40.0
    m = Mesh.over(-G / 2, -G / 2, G / 2, G / 2, pitch, [Layer("T", h, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(1, "GND", -G / 2, -G / 2, G / 2, G / 2)
    m.rect(0, "SW", -a / 2, -b / 2, a / 2, b / 2)
    for net, rect in (extra or {}).items():
        m.rect(0, net, *rect)
    Q, _ = E.sw_column(m, Stack([0.0, h * 1e-3], [er]), [h * 1e-3, 0.0], "SW")
    return m, Q


@pytest.mark.parametrize("a,b,h", [(5.0, 5.0, 1.5), (10.0, 10.0, 1.5), (3.0, 3.0, 1.5)])
def test_sw_plate_to_plane_matches_microstrip_closed_form_not_parallel_plate(a, b, h):
    m, Q = _sw_over_plane(a, b, h, 4.5, 0.25 if a > 4 else 0.125)
    r = E._summarise(m, Q, "SW", ["GND"], [], {})
    closed = E.plate_c(a, b, h, 4.5)
    assert r["C_sw_ref_F"] == pytest.approx(closed, rel=0.03)
    # on a 1.6 mm board the fringe is 35-120 % of eps A / h: parallel plates alone are not a usable estimate
    assert r["C_sw_ref_F"] > 1.3 * E.parallel_plate_c(a, b, h, 4.5)
    # the Maxwell column: SW's own charge = to the plane + to the world
    assert r["C_sw_self_F"] == pytest.approx(r["C_sw_ref_F"] + r["C_sw_world_F"], rel=1e-9)
    assert 0 < r["C_sw_world_F"] < 0.05 * r["C_sw_ref_F"]


def test_connector_coupling_falls_with_distance():
    out = []
    for gap in (1.0, 6.0):
        x0 = 2.5 + gap
        m, Q = _sw_over_plane(5.0, 5.0, 1.5, 4.5, 0.25, extra={"VBUS": (x0, -2.0, x0 + 4.0, 2.0)})
        X, Y = m.centres()
        mask = np.broadcast_to((X > x0 - 0.5) & (X < x0 + 4.5) & (abs(Y) < 2.5), m.lab.shape)
        r = E._summarise(m, Q, "SW", ["GND"], ["VBUS", "GND"], {"J1": mask})
        assert set(r["C_sw_io_F"]) == {"VBUS"}                 # the reference net is not an I/O coupling
        assert r["C_sw_conn_F"]["J1"] == pytest.approx(r["C_sw_io_F"]["VBUS"], rel=1e-6)
        out.append(r["C_sw_conn_F"]["J1"])
    assert out[0] > 3 * out[1] > 0


def test_operating_point_sources():
    V, T, basis = E.operating_point({"excite": {"V": 24.0, "t_sw_ns": 2.0}, "integrated_switches": True})
    assert V == (24.0, 24.0, 24.0) and T[0] == pytest.approx(2e-9) and T[1] <= 2e-9 <= T[2]
    V, _, basis = E.operating_point({"vin": "+12V", "excite": {}})
    assert V[0] == 12.0 and "name" in basis[0]
    assert E.operating_point({"vin": "VIN_3V3"})[0][0] == pytest.approx(3.3)
    V, T, _ = E.operating_point({"vin": "Net-(J1-Pin_1)", "integrated_switches": False})
    assert V == E.V_PRIOR and T[1:] == E.T_SW_PRIOR[False]


def test_rule_params_reject_unknown_and_merge_defaults():
    p = E._params({"no_gnd_around_sw": {"width": 2.0}, "quiet_zone": False})
    assert p == {"no_gnd_around_sw": {"width": 2.0, "clearance": None}}
    with pytest.raises(ValueError):
        E._params(["no_such_rule"])


def _pad(num, net, x, y):
    return SimpleNamespace(number=num, net=net, x=x, y=y, lx=x, ly=y, lrot=0.0, size=(1.0, 1.0), shape="rect",
                           layers=["F.Cu"], kind="smd", outline=None, layer_shapes={}, offset=(0.0, 0.0), rratio=0.0,
                           drill=0.0)


def test_inductor_start_winding_from_pad_names():
    ind = SimpleNamespace(uuid="L", pads=[_pad("S", "SW", -2, 0), _pad("F", "OUT", 2, 0)])
    b = SimpleNamespace(footprints=[ind])
    assert E.inductor_start_at_sw(b, {"inductor": "L", "sw": "SW"})["status"] == "ok"
    ind.pads = [_pad("S", "OUT", -2, 0), _pad("F", "SW", 2, 0)]
    assert E.inductor_start_at_sw(b, {"inductor": "L", "sw": "SW"})["status"] == "reversed"


@pytest.mark.skipif(not os.path.exists(BUCK), reason="local board corpus not present")
def test_rules_on_a_corpus_buck():
    from shapely.ops import unary_union

    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    b = load(BUCK)
    cell = next(s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell")
    rep = {}
    ko = E.rule_keepouts(b, cell, ["no_gnd_under_inductor", "no_gnd_around_sw", "filter_caps_through_pads",
                                   "solid_return_under_loop", "inductor_start_at_sw"], report=rep)
    by = E._by_uuid(b)
    ind = by[cell["inductor"]]
    under = unary_union(ko[cell["gnd"]]["F.Cu"])
    assert under.contains(E._extent(ind).centroid)            # ground kept out under the inductor body
    assert cell["sw"] not in ko                               # SW itself is never kept out of its own band
    sw_pad = next(p for p in ind.pads if p.net == cell["sw"])
    ring = E._pad_poly(ind, sw_pad).buffer(0.6).difference(E._pad_poly(ind, sw_pad).buffer(0.4))
    assert unary_union(ko[cell["vout"]]["F.Cu"]).intersection(ring).area > 0.5 * ring.area
    # every input cap's rail pad stays reachable: the fence never covers the pad itself
    vin_ko = unary_union(ko[cell["vin"]]["F.Cu"])
    for u in cell["caps"]:
        fp = by[u]
        pad = next(p for p in fp.pads if p.net == cell["vin"])
        assert vin_ko.intersection(E._pad_poly(fp, pad)).area == pytest.approx(0.0, abs=1e-9)
    assert rep["filter_caps_through_pads"]["status"] == "keepout"
    assert rep["solid_return_under_loop"]["status"] in ("solid", "cut", "no_plane")
    assert rep["inductor_start_at_sw"]["status"] == "unknown"   # a generic 12x12 footprint marks no start


def test_sw_band_leaves_the_switch_ics_own_pins_their_side(tmp_path):
    # a SW track from U1's SW pin to L1: the band around it covers U1's ground pin's surroundings, but the part nearer
    # to that pin than to the SW copper stays open to ground; farther along the track the band keeps ground out
    from shapely.geometry import Point
    from shapely.ops import unary_union

    from critical_fixtures import write_board
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route.critical_write import append_items, new_uuid
    p = write_board(tmp_path / "b")
    q = p.with_name("t.kicad_pcb")
    append_items(p, q, tracks=[("Net-(U1-SW)", "F.Cu", 0.3, (122.31, 110.0), (126.0, 110.0), new_uuid(), False)])
    b = load(q)
    cell = next(s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell")
    g = unary_union(E.rule_keepouts(b, cell, {"no_gnd_around_sw": {"width": 1.0}})["GND"]["F.Cu"])
    assert not g.contains(Point(123.3, 110.95))     # 0.46 mm from U1's GND pin, 0.8 mm from the SW track
    assert g.contains(Point(124.3, 110.6))          # along the track, away from the pin
