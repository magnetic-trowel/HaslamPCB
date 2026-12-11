# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The switch node's side effects priced alike everywhere: the voltage edge through the layout's C_m into every
neighbouring net's victims (haslam.em.cprice.victim_node, haslam.excite.evaluate.edge_coupling), the stage search's
internal gap between the switch-node corridor and the other pours (haslam.stage.copper partition sw_gap, sw_gap_mm),
and the critical router's switch-node capacitance (route.critical_modules._swnode_watts)."""
import math
from types import SimpleNamespace

import pytest

from haslam.em import cprice as CP
from haslam.excite.circuit import Circuit


def test_edge_gain_inductive_node_is_its_resistive_drop_plus_l_di_dt():
    V, tv, R, L = 12.0, 2e-9, 0.05, 1e-9
    assert CP.edge_gain(V, tv, R, math.inf, L) == pytest.approx(V / tv * (R + L / tv))
    # a node with neither (shorted at every frequency) takes nothing
    assert CP.edge_gain(V, tv, 0.0, math.inf, 0.0) == 0.0
    # the R || C branch is unchanged
    assert CP.edge_gain(V, 1e-10, 3e4, 5e-12) == pytest.approx(V / 5e-12, rel=1e-3)


def _rail():
    """RAIL decoupled to GND by a capacitor past its self-resonance at the edge (5 mOhm, 1 nH, 1 uF); an IC's die
    node behind its package (50 mOhm, 1 nH) with 1 nF of die capacitance to its ground."""
    c = Circuit("GND")
    c.z("C1", "RAIL", "GND", lambda w: 5e-3 + 1j * w * 1e-9 + 1 / (1j * w * 1e-6), kind="C")
    c.z("U:pkg", "RAIL", "U:RAIL", lambda w: 0.05 + 1j * w * 1e-9, kind="pkg")
    c.z("U:die", "U:RAIL", "U:gnd", lambda w: 0.1 + 1 / (1j * w * 1e-9), kind="die")
    c.z("U:gpkg", "GND", "U:gnd", lambda w: 0.05 + 1j * w * 1e-9, kind="pkg")
    return c


def test_a_supply_victim_is_read_at_its_die_through_the_rails_decoupling():
    """The edge's current enters the rail's copper and is read at the IC's die (a transfer impedance): at 2 ns the
    decoupled rail is inductive, so the node is R + L, not a capacitance (which read nothing)."""
    o = SimpleNamespace(name="supply:U:RAIL", kind="supply", a="U:RAIL", b="U:gnd", pa=None, pb=None,
                        meta=dict(rail="RAIL"))
    R, C, L = CP.victim_node(_rail(), o, 2e-9)
    assert math.isinf(C) and 0.5e-9 < L < 5e-9 and R >= 0.0
    assert CP.edge_gain(12.0, 2e-9, R, C, L) > 0.0


def _bd():
    """A buck's switch node SW with a bootstrap capacitor to BST (rides the edge), an inductor to VOUT and a rail
    RAIL beside it."""
    c = _rail()
    c.z("L1", "SW", "VOUT", lambda w: 0.02 + 1j * w * 4.7e-6, kind="L")
    c.z("CB", "SW", "BST", lambda w: 1 / (1j * w * 1e-7), kind="C")
    c.z("CO", "VOUT", "GND", lambda w: 5e-3 + 1j * w * 1e-9 + 1 / (1j * w * 22e-6), kind="C")
    c.z("RV", "BST", "GND", lambda w: 1e4, kind="R")
    bd = SimpleNamespace(circuit=c)
    brief = dict(structures=[dict(kind="commutation_cell", id="c1", sw="SW")])
    src = SimpleNamespace(name="cell:c1", kind="cell", meta=dict(sw="SW", V=12.0, cell="c1"))
    obs = [SimpleNamespace(name="supply:U:RAIL", kind="supply", a="U:RAIL", b="U:gnd", pa=None, pb=None, bound=0.165,
                           meta=dict(rail="RAIL")),
           SimpleNamespace(name="victim:fb:BST", kind="victim", a="GND", b="BST", pa=None, pb=None, bound=0.01,
                           meta=dict(net="BST")),
           SimpleNamespace(name="victim:fb:VOUT", kind="victim", a="GND", b="VOUT", pa=None, pb=None, bound=0.01,
                           meta=dict(net="VOUT"))]
    cval = {"cell:c1": [dict(V_V=12.0, t_v_s=2e-9)]}
    return bd, brief, [src], obs, cval


def test_pairs_take_supply_rails_and_leave_out_only_nets_that_ride_the_edge():
    bd, brief, srcs, obs, cval = _bd()
    every = CP.CapPrices(bd, brief, srcs, obs, cval, log=lambda *a: None, kinds=("victim", "supply"))
    got = {(p["obs"], p["n"]) for p in every.pairs}
    # the rail beside the node and the output behind the inductor are victims; the bootstrap net rides the edge
    assert got == {("supply:U:RAIL", "RAIL"), ("victim:fb:VOUT", "VOUT")}
    # the router's default stays the named victim pins
    pins = CP.CapPrices(bd, brief, srcs, obs, cval, log=lambda *a: None)
    assert {p["obs"] for p in pins.pairs} == {"victim:fb:VOUT"}
    # `near` keeps only the nets a coupling solve found
    near = CP.CapPrices(bd, brief, srcs, obs, cval, log=lambda *a: None, kinds=("victim", "supply"),
                        near={"SW": {"RAIL"}})
    assert {p["n"] for p in near.pairs} == {"RAIL"}


def test_sw_gap_is_in_units_of_the_dielectric_under_the_stage_layer():
    from haslam.board.model import Stackup
    from haslam.stage.copper import sw_gap_mm
    st = Stackup(copper=["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"], cu_thickness=[0.035] * 4, gaps=[0.2, 1.0, 0.3],
                 er=[4.5] * 3, thickness=1.6, source="file")
    b = SimpleNamespace(stackup=st)
    assert sw_gap_mm(b, dict(layer="F.Cu"), 0.5) == pytest.approx(0.1)
    assert sw_gap_mm(b, dict(layer="B.Cu"), 1.0) == pytest.approx(0.3)
    assert sw_gap_mm(b, dict(layer="F.Cu"), 0.0) is None and sw_gap_mm(b, dict(layer="F.Cu"), None) is None


def test_the_gap_keeps_the_other_pours_back_from_the_switch_node(tmp_path):
    """The partition's pours keep `sw_gap` from the switch-node corridor (their own routes and pads aside): less of
    their area lies within the gap of the switch node's copper than with the plain clearance."""
    from shapely.ops import unary_union

    from critical_fixtures import write_board
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import copper as C
    p = write_board(tmp_path / "b")
    b = load(p)
    cell = next(s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell")
    sw = cell["sw"]

    def near_area(out, gap):
        b2 = load(out)
        swc = [z.outline for z in b2.zones if z.net == sw and z.outline is not None]
        swc += [pp for _f, _p, pp in C._net_pads(b2, C.stage_info(b2, cell), sw, C.region_of(b2, C.stage_info(b2, cell), 2.0))]
        band = unary_union(swc).buffer(gap)
        return sum(z.outline.intersection(band).area for z in b2.zones
                   if z.net not in (sw, None, "") and z.outline is not None and "F.Cu" in (z.layers or []))
    C.synthesize(p, tmp_path / "s0.kicad_pcb", cell, board=b, fills={})
    C.synthesize(p, tmp_path / "s1.kicad_pcb", cell, board=load(p), fills={}, sw_gap=0.8)
    a0, a1 = near_area(tmp_path / "s0.kicad_pcb", 0.7), near_area(tmp_path / "s1.kicad_pcb", 0.7)
    assert a0 > 0.2 and a1 < 0.5 * a0


def test_the_gap_leaves_the_hot_loops_own_area_alone(tmp_path):
    """Inside the hot loop's area (the hull of its terminals' pads) the pours keep the plain clearance whatever the
    gap: a stage judged alone cannot price a loop the gap pinches (its capacitors are the only ones), so the gap
    trades only outside it."""
    from critical_fixtures import write_board
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.route.critical_recheck import pad_poly
    from haslam.stage import copper as C
    from shapely.ops import unary_union
    p = write_board(tmp_path / "b")
    b = load(p)
    cell = next(s for s in build(b, facts=False)["structures"] if s["kind"] == "commutation_cell")
    info = C.stage_info(b, cell)
    hull = unary_union([pad_poly(fp, q, info["layer"]) for fp, pads in info["loop"] for q in pads]).convex_hull
    assert hull.area > 0

    def inside(out):
        b2 = load(out)
        return sum(z.outline.intersection(hull).area for z in b2.zones
                   if z.net not in (cell["sw"], None, "") and z.outline is not None and info["layer"] in (z.layers or []))
    C.synthesize(p, tmp_path / "s0.kicad_pcb", cell, board=b, fills={})
    C.synthesize(p, tmp_path / "s1.kicad_pcb", cell, board=load(p), fills={}, sw_gap=0.8)
    a0, a1 = inside(tmp_path / "s0.kicad_pcb"), inside(tmp_path / "s1.kicad_pcb")
    assert a0 > 0 and a1 == pytest.approx(a0, rel=0.05)


def test_router_swnode_estimate_counts_pads_and_the_pour_beside_them():
    """The critical router's switch-node capacitance: pads and hops as microstrips (fringe included), more where
    another net's pour comes up beside them: above the old parallel plate of the hops alone."""
    from shapely.geometry import LineString, box

    from haslam.route import critical_modules as CM

    class Rt:
        net, segs, width = "SW", [("F.Cu", (0.0, 0.0), (5.0, 0.0))], 1.0

        def seg_w(self, i):
            return self.width
    pad = SimpleNamespace(net="SW", layers=frozenset({"F.Cu"}), geom=box(-1, -0.5, 0, 0.5), r=0.0)

    def ctx(zones):
        sp = SimpleNamespace(er=[4.5], cu=["F.Cu", "B.Cu"], zones=zones, pads=[pad],
                             eff=SimpleNamespace(clearance=lambda *a: SimpleNamespace(track_track=0.2)))
        return SimpleNamespace(sp=sp, rail_volts=lambda *a: 12.0)
    m = SimpleNamespace(spec=dict(sw="SW", rail="VIN", id="c1"), hops={"hop0": Rt()})
    h, f = 0.2, 1e6
    bare = CM._swnode_watts(ctx([]), m, h, f)
    plate = 0.5 * (8.854e-15 * 4.5 * 5.0 / h) * 144 * f
    assert bare > plate                                  # fringe and the pad
    gnd = box(-3, -3, 8, 3).difference(LineString([(-1, 0), (5, 0)]).buffer(0.7))
    beside = CM._swnode_watts(ctx([("GND", "F.Cu", gnd, {})]), m, h, f)
    assert beside > bare
    far = CM._swnode_watts(ctx([("GND", "F.Cu", box(20, 20, 30, 30), {})]), m, h, f)
    assert far == pytest.approx(bare, rel=1e-3)


def test_evaluator_reports_the_edge_coupling_and_the_stage_terms_read_it(tmp_path):
    """On the fixture buck the full evaluator reports coupling.edge observations (V peak, u against the victim's own
    bound) from the switch node into its neighbours, and haslam.stage.terms reads them as the limit "coupling"."""
    from critical_fixtures import write_board
    from haslam.excite.evaluate import evaluate
    from haslam.stage import terms as T
    p = write_board(tmp_path / "b")
    ev = evaluate(str(p), log=lambda *a: None, drc=False)
    obs = [o for o in ev["observations"] if o["id"] == "coupling.edge"]
    assert obs, ev["notes"]
    for o in obs:
        assert all(v >= 0 for v in o["values"]) and o["scope"]["kind"] == "edge_coupling"
    for o in [o for o in obs if o["scope"]["observer"].startswith("supply:")]:
        assert o["reference"]["value"] and o["u"][0] == pytest.approx(o["values"][0] / o["reference"]["value"],
                                                                      rel=1e-6)
    cid = obs[0]["scope"]["from_struct"]
    v = T.full_view(ev, cid)
    assert "coupling" in v["limits"] and "coupling" in T.limit_u(v)


def test_slew_bounds_inductive_edge_by_switch_di_dt():
    """An inductive victim's L di/dt from a displacement current is the switch's di/dt shared over the node's
    capacitance, not V / t_v^2: a corner pairing a tiny t_v with a slow commutation cannot ramp faster."""
    from haslam.em.cprice import edge_gain, slew
    v = {"I_pk_A": 2.0, "I_A": 1.5, "t_i_s": 2e-9, "C_sw_F": 400e-12}
    dd = slew(v, 100e-12)
    assert abs(dd - 2.0 / 2e-9 / 500e-12) < 1e-6 * dd
    assert slew({"I_A": 1.0}) is None
    Cm, L, V, tv = 1e-12, 2e-9, 12.0, 0.06e-9
    bounded = Cm * edge_gain(V, tv, 0.0, math.inf, L, dd)
    naive = Cm * edge_gain(V, tv, 0.0, math.inf, L)
    assert bounded == pytest.approx(Cm * L * dd)
    assert bounded < naive / 100
    # C_g / C_node of the switch's own L di/dt: never more than the whole loop's
    assert Cm * dd <= 2.0 / 2e-9
