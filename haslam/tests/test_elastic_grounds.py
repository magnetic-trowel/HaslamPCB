# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.grounds on synthetic designs (no KiCad): SPEC syntax, 'none' changes nothing, each scheme runs,
the served rule of part-attached vias, the automatic choice."""
import math

import numpy as np
import pytest
from shapely.geometry import LineString, Point, box

from haslam.elastic import grounds, io, loop
from haslam.elastic import plan as planner
from haslam.elastic import relax
from haslam.elastic.fixtures import toy
from haslam.elastic.model import Body, Design, NetSpec, PadShape

RUN = dict(seed=1, budget=1e6, plan_rounds=4, draw_rounds=2, log=lambda *a: None)


def _poured(d, share=1.0):
    """The toy's GND poured on both layers over `share` of the width (from the left)."""
    x0, y0, x1, y1 = d.outline.bounds
    area = box(x0, y0, x0 + share * (x1 - x0), y1)
    d.pours = [("GND", L, area) for L in d.layers]
    d.pour_rules = {("GND", L): dict(clearance=0.2, min_thickness=0.2, connect="thermal") for L in d.layers}
    return d


def _fingerprint(d, plan, drawn):
    bands = [(b.net, tuple(b.a), tuple(b.b), [(L, [tuple(round(v, 6) for v in p) for p in pts]) for L, pts in b.path])
             for b in plan.bands]
    tracks = sorted((t["net"], t["layer"], tuple(round(v, 6) for v in t["a"]), tuple(round(v, 6) for v in t["b"]),
                     round(t["width"], 6)) for t in drawn.tracks)
    vias = sorted((v.net, round(v.x, 6), round(v.y, 6)) for v in drawn.vias)
    poses = [(round(b.x, 6), round(b.y, 6), round(b.theta, 6)) for b in d.bodies]
    return bands, tracks, vias, poses


def test_parse_and_format():
    assert grounds.parse("none") == [] and grounds.parse("") == [] and grounds.parse(None) == []
    t = grounds.parse("vias,plane=30:hop=10:iso,skeleton=hyb+thin+guard")
    assert t == [("vias", None, {}), ("plane", "30", {"hop": "10", "iso": "1"}),
                 ("skeleton", "hyb+thin+guard", {})]
    assert grounds.parse(grounds.fmt(t)) == t
    with pytest.raises(ValueError):
        grounds.parse("bogus")


@pytest.mark.parametrize("plane", [False, True])
def test_none_reproduces_the_engine_without_grounds(plane):
    """--ground none: same plan, same drawn copper, same poses as a run that never heard of ground schemes."""
    runs = []
    for g in (None, "none"):
        d = toy(n_passives=8, n_ics=2, seed=3, plane=plane)
        plan, drawn, _rep = loop.run(d, ground=g, **RUN)
        runs.append(_fingerprint(d, plan, drawn))
        if g == "none":
            assert not [k for k in vars(d) if k.startswith("ground_") and k not in ("ground_schemes",
                                                                                   "ground_report",
                                                                                   "ground_terms")]
    assert runs[0] == runs[1]


@pytest.mark.parametrize("spec", ["vias", "vias,plane=30", "plane=10:iso=1:merge=5:relief=1:ret=3", "vias,plane=phys,retvias",
                                  "local:oneport:keep,retvias", "skeleton", "skeleton=rfs+ring",
                                  "grid=6:dir=1.5:link=0.25", "sheet", "auto"])
def test_each_scheme_runs(spec):
    d = _poured(toy(n_passives=8, n_ics=2, seed=3, plane=True))
    plan, drawn, rep = loop.run(d, ground=spec, **RUN)
    assert plan.bands and "ground" in rep
    assert rep["ground"]["spec"] != "none" or spec == "auto"


def _one_part_design(via_inside_pour):
    """One 2-pad part on F.Cu, pad 1 on GND; GND poured on B.Cu over the left half only."""
    pads = [PadShape("C1", "1", "GND", box(-1.0, -0.4, -0.4, 0.4), ("F.Cu",)),
            PadShape("C1", "2", "SIG", box(0.4, -0.4, 1.0, 0.4), ("F.Cu",))]
    c1 = Body("C1", ("C1",), pads, box(-1.3, -0.7, 1.3, 0.7), part_poses={"C1": (0, 0, 0, "F")})
    c1.x, c1.y = (5.0 if via_inside_pour else 15.0), 5.0
    nets = {"GND": NetSpec("GND", 0.25, 0.2, 0.2, plane=True, pins=[(0, 0)]),
            "SIG": NetSpec("SIG", 0.25, 0.2, 0.2, pins=[(0, 1)])}
    d = Design(bodies=[c1], nets=nets, outline=box(0, 0, 20, 10), layers=["F.Cu", "B.Cu"],
               plane_layers={"B.Cu": "GND"}, min_clearance=0.2, min_width=0.2)
    d.pours = [("GND", "B.Cu", box(0, 0, 10, 10))]
    d.pour_rules = {}
    return d


@pytest.mark.parametrize("inside", [True, False])
def test_attached_via_serves_only_inside_the_pour(inside):
    d = _one_part_design(inside)
    grounds.apply(d, "vias=all")
    assert len(d.ground_slots) == 1 and d.bodies[0].copper
    assert d.ground_served(0, 0) == ("served" if inside else None)
    # the written via and strap ride with the part
    vias, tracks = io.slot_items(d, d.bodies[0])
    assert len(vias) == 1 and tracks


@pytest.mark.parametrize("policy,inside", [
    ({}, True), ({"via_in_pad": False}, False), ({"via_in_pad": True}, True),
    ({"via_in_pad": True, "price_per_via_in_pad": 0.2}, False),
])
def test_exposed_pad_respects_via_permission_and_pricing(policy, inside):
    pads = [PadShape("U1", "9", "GND", box(-1.5, -1.5, 1.5, 1.5), ("F.Cu",))]
    u1 = Body("U1", ("U1",), pads, box(-2, -2, 2, 2), x=5, y=5, part_poses={"U1": (0, 0, 0, "F")})
    d = Design(bodies=[u1], nets={"GND": NetSpec("GND", 0.25, 0.2, 0.2, plane=True, pins=[(0, 0)])},
               outline=box(0, 0, 10, 10), layers=["F.Cu", "B.Cu"], plane_layers={"B.Cu": "GND"},
               min_clearance=0.2, min_width=0.2)
    d.pours = [("GND", "B.Cu", box(0, 0, 10, 10))]
    d.power_policy = policy
    grounds.apply(d, "vias=all")
    s = d.ground_slots[0]
    if inside:
        assert s["strap_width"] == 0 and abs(s["via"][0]) < 1e-9 and abs(s["via"][1]) < 1e-9
    else:
        assert s["strap_width"] > 0 and max(map(abs, s["via"])) > 1.5


def test_module_copper_bonds_pads():
    """Pads one body's own copper joins need no band (plan._module_bonds)."""
    d = _one_part_design(True)
    d.bodies[0].pads[1].net = "GND"
    d.nets["GND"].pins = [(0, 0), (0, 1)]
    del d.nets["SIG"]
    assert len(planner._bonded_groups(d, [(0, 0), (0, 1)])) == 2
    from haslam.elastic.model import Copper
    d.bodies[0].copper.append(Copper("GND", box(-0.8, -0.1, 0.8, 0.1), ("F.Cu",)))
    assert len(planner._bonded_groups(d, [(0, 0), (0, 1)])) == 1


def test_speedups_give_the_same_groups_and_tree(monkeypatch):
    d = toy(n_passives=30, n_ics=4, seed=5, plane=True)
    relax.seed(d, seed=0)
    pins = [(bi, pi) for bi, b in enumerate(d.bodies) for pi in range(len(b.pads))]
    groups, slow_t, fast_t = planner._bonded_groups(d, pins), [], []
    planner._tree(d, "X", groups, slow_t)
    monkeypatch.setattr(planner, "TREE_CACHE", 0)
    planner._tree(d, "X", groups, fast_t)
    assert slow_t == fast_t                      # edge for edge, ties included
    monkeypatch.setattr(planner, "BOND_TREE", 0)
    assert sorted(map(sorted, groups)) == sorted(map(sorted, planner._bonded_groups(d, pins)))


def test_auto_chooses_by_pour():
    full = _poured(toy(n_passives=8, n_ics=2, seed=3, plane=True))
    assert grounds.choose(full)[0] == grounds.AUTO_PLANE
    part = _poured(toy(n_passives=8, n_ics=2, seed=3, plane=True), share=0.25)
    assert grounds.choose(part)[0] == grounds.AUTO_NOPLANE


def _two_part_line(L=40.0, W=30.0):
    """Two 2-pad parts on F.Cu joined by SIG along y = W/2 (a straight victim trace from x = 5 to L - 5), their
    other pads on GND; GND poured on both layers over the whole board. No brief: SIG has no budget."""
    bodies, pins = [], {"SIG": [], "GND": []}
    for k, x in enumerate((5.0, L - 5.0)):
        sgn = 1 if k == 0 else -1
        pads = [PadShape(f"R{k}", "1", "SIG", box(-0.3, -0.3, 0.3, 0.3), ("F.Cu",)),
                PadShape(f"R{k}", "2", "GND", box(-0.3, 1.2, 0.3, 1.8), ("F.Cu",))]
        b = Body(f"R{k}", (f"R{k}",), pads, box(-0.6, -0.6, 0.6, 2.1), part_poses={f"R{k}": (0, 0, 0, "F")})
        b.x, b.y = x, W / 2
        bodies.append(b)
        pins["SIG"].append((k, 0))
        pins["GND"].append((k, 1))
    nets = {"SIG": NetSpec("SIG", 0.25, 0.2, 0.2, pins=pins["SIG"]),
            "GND": NetSpec("GND", 0.5, 0.2, 0.2, pins=pins["GND"])}
    d = Design(bodies=bodies, nets=nets, outline=box(0, 0, L, W), layers=["F.Cu", "B.Cu"],
               plane_layers={"B.Cu": "GND"}, min_clearance=0.2, min_width=0.2)
    return _poured(d)


def test_phys_slot_closed_form_and_a_cut_across_a_trace():
    """The slot form is the docs' mu0 l / (2 ln(4l/g)); a new cut straight across a trace pays, summed over its
    length, that trace's W times the closed form for the shortest hop (the kernel spread integrates to it)."""
    from haslam.elastic.grounds import plane as PL
    for l, g in ((20.0, 0.5), (10.0, 0.4), (5.0, 0.1)):
        assert abs(float(PL.slot_dl(l, g)) - 4e-7 * math.pi * 1e6 * l / (2 * math.log(4 * l / g))) < 1e-9
    assert abs(float(PL.slot_dl(20.0, 0.5)) - 2.48) < 0.01           # fields-emi-budget.md case B: 2.48 nH
    d = _two_part_line()
    grounds.apply(d, "plane=phys:dc=0:post=0")
    pl = [s for s in d.ground_schemes if s.name == "plane"][0]
    ph = pl.shadow
    d.ground_update(d, None)
    ys = np.linspace(0.0, 30.0, 30001)
    f = d.ground_field("B.Cu", np.full(len(ys), 20.0), ys)
    total = float(np.trapezoid(f, ys)) if hasattr(np, "trapezoid") else float(np.trapz(f, ys))
    ns = d.nets["SIG"]
    lmin = ns.width + 2 * ns.clearance + 2 * ns.via_size + 2 * ph.pc
    want = float(PL.slot_dl(lmin, ph.g)) / PL.lprime(ns.width, ph.h)        # no budget: W = 1 / L'
    # the kernel's share inside the board (+-15 mm at h = 1.53: (2/pi) atan(15/h))
    share = 2 / math.pi * math.atan(15.0 / ph.h)
    assert abs(total - want * share) < 0.02 * want
    assert d.ground_field("F.Cu", [20.0], [15.0])[0] == 0.0


def test_phys_slot_is_priced_at_the_margin():
    """A cut already on the plane (last plan) is a slot: one more mm of it costs every victim already crossing it
    d dL_slot / dl at the slot's own length (two victims, twice that); joining it from within the fill's merge reach
    pays the same, and the closed form's derivative is the formula's."""
    from haslam.elastic.grounds import plane as PL
    from haslam.elastic.model import Band, Plan
    l, g, e = 12.0, 1.0, 1e-5
    assert abs(PL.slot_ddl(l, g) - (float(PL.slot_dl(l + e, g)) - float(PL.slot_dl(l - e, g))) / (2 * e)) < 1e-6
    assert abs(PL.slot_dlk(l, g) - ((l + e) * float(PL.slot_dl(l + e, g)) - (l - e) * float(PL.slot_dl(l - e, g)))
               / (2 * e)) < 1e-6

    def run(n_victims):
        d = _two_part_line()
        d.nets["CUT"] = NetSpec("CUT", 0.2, 0.2, 0.2, pins=[])
        grounds.apply(d, "plane=phys:dc=0:solve=0")
        ph = [s for s in d.ground_schemes if s.name == "plane"][0].shadow
        bands = [Band("SIG", a, b, 0.25, path=[("F.Cu", [(5.0, y), (35.0, y)])])
                 for y, a, b in ((15.0, (0, 0), (1, 0)), (13.0, (1, 0), (0, 0)))[:n_victims]]
        bands.append(Band("CUT", (0, 0), (1, 0), 0.2, path=[("B.Cu", [(20.0, 9.0), (20.0, 21.0)])]))
        d.ground_update(d, Plan(portals=[], bands=bands))
        return d, ph
    d, ph = run(1)
    assert len(ph.slots) == 1
    s1 = ph.slots[0]
    want = ph.W["SIG"] * PL.slot_ddl(s1["l"], s1["g"])
    assert abs(s1["marg"] - want) < 1e-9 * want
    reach = 0.2 / 2 + ph.pc + ph.mt / 2 - 0.05
    assert d.ground_field("B.Cu", [20.0 + reach], [10.0])[0] >= s1["marg"] - 1e-9       # joining from the side
    _d2, ph2 = run(2)
    assert abs(ph2.slots[0]["marg"] - 2 * s1["marg"]) < 1e-6 * s1["marg"]


def test_phys_cuts_closer_than_the_fill_merge_into_one_slot():
    """Two cuts whose fill between is narrower than the pour's minimum width are one slot (KiCad drops that fill);
    farther apart they are two."""
    from haslam.elastic.model import Band, Plan

    def slots(gap):
        d = _two_part_line()
        d.nets["CUT"] = NetSpec("CUT", 0.2, 0.2, 0.2, pins=[])
        grounds.apply(d, "plane=phys:dc=0:solve=0")
        ph = [s for s in d.ground_schemes if s.name == "plane"][0].shadow
        sig = Band("SIG", (0, 0), (1, 0), 0.25, path=[("F.Cu", [(5.0, 15.0), (35.0, 15.0)])])
        x2 = 20.0 + 0.2 + gap            # centre lines: copper edge to copper edge = gap
        cuts = [Band("CUT", (0, 0), (1, 0), 0.2, path=[("B.Cu", [(x, 9.0), (x, 21.0)])]) for x in (20.0, x2)]
        d.ground_update(d, Plan(portals=[], bands=[sig] + cuts))
        return ph, len(ph.slots)
    ph, _n = slots(1.0)
    need = 2 * ph.pc + ph.mt                 # fill between two cuts survives only this wide
    assert slots(need - 0.05)[1] == 1
    assert slots(need + 0.05)[1] == 2


def test_phys_emi_prices_a_slot_between_cable_connectors():
    """With two cable connectors, a cut under a fast net's return between them pays its common-mode spend
    (omega I(f) dL kappa against the cable budget), more than the same cut beside the connectors' current path."""
    from haslam.elastic.model import Band, Plan
    d = _two_part_line(L=60.0, W=40.0)
    for k, x in enumerate((20.0, 40.0)):
        pads = [PadShape(f"J{k}", "1", "GND", box(-0.5, -1.5, 0.5, 1.5), ("*",), drill=0.6),
                PadShape(f"J{k}", "2", "SIGJ", box(-0.5, 2.5, 0.5, 3.5), ("F.Cu",))]
        b = Body(f"J{k}", (f"J{k}",), pads, box(-0.8, -1.8, 0.8, 3.8), part_poses={f"J{k}": (0, 0, 0, "F")})
        b.x, b.y = x, 20.0
        d.bodies.append(b)
        d.nets["GND"].pins.append((len(d.bodies) - 1, 0))
        d.uuids[f"J{k}"] = f"u-J{k}"
    d.brief = {"nets": {"SIG": {"role": "signal", "edge": {"t_r_ns": 1.0}}, "+3V3": {"role": "rail", "volts": 3.3}},
               "parts": {"u-J0": {"external": "cable"}, "u-J1": {"external": "cable"}}}
    grounds.apply(d, "plane=phys:dc=0:post=0")
    pl = [s for s in d.ground_schemes if s.name == "plane"][0]
    ph = pl.shadow
    sig = Band("SIG", (0, 0), (1, 0), 0.25, path=[("F.Cu", [(5.0, 20.0), (55.0, 20.0)])])
    d.ground_update(d, Plan(portals=[], bands=[sig]))
    assert ph.pairs == 1 and ph.WE["SIG"] > 0
    xs = np.array([30.0, 30.0])
    ys = np.array([20.0, 20.0])
    with_emi = d.ground_field("B.Cu", xs, ys)[0]
    pl.p["emi"] = 0.0
    d.ground_update(d, Plan(portals=[], bands=[sig]))
    without = d.ground_field("B.Cu", xs, ys)[0]
    assert with_emi > without > 0
    pl.p["emi"] = 1.0
    d.ground_update(d, Plan(portals=[], bands=[sig]))
    mid = ph._je(np.array([30.0]), np.array([20.0]))[0]
    corner = ph._je(np.array([3.0]), np.array([3.0]))[0]
    assert mid > 4 * corner                 # the a-b current runs between the connectors, not behind them


def test_phys_quiet_plane_costs_the_copper():
    """Far from every other net's path the cut is nearly free: the band pays its own copper (factor ~1) and its vias
    their own inductance as length of trace."""
    from haslam.elastic.grounds import plane as PL
    d = _two_part_line(L=40.0, W=80.0)
    grounds.apply(d, "plane=phys:dc=0")
    pl = [s for s in d.ground_schemes if s.name == "plane"][0]
    ph = pl.shadow
    d.ground_update(d, None)
    under = d.ground_field("B.Cu", [20.0], [40.0])[0]
    quiet = d.ground_field("B.Cu", [20.0], [2.0])[0]
    assert quiet < 0.01 * under and quiet < 0.01
    assert abs(d.ground_via_cost - PL.via_l(ph.t, 0.15) / PL.lprime(0.25, ph.h)) < 1e-9
    assert 0.3 < d.ground_via_cost < 3.0
    assert d.ground_draw_cost("GND", "B.Cu") == 1.0 and d.ground_draw_cost("SIG", "F.Cu") == 1.0


def test_phys_isolating_cut_is_forbidden():
    """A cut that leaves a plane piece holding a ground pad off the main plane is closed (a keep area on the plane
    layer), not priced, and its band searched again."""
    from haslam.elastic.model import Band, Plan
    d = _two_part_line()
    th = PadShape("TP1", "1", "GND", Point(0, 0).buffer(0.5, quad_segs=4), ("*",), drill=0.3)
    tp = Body("TP1", ("TP1",), [th], box(-0.6, -0.6, 0.6, 0.6), part_poses={"TP1": (0, 0, 0, "F")})
    tp.x, tp.y = 20.0, 6.0
    d.bodies.append(tp)
    d.nets["GND"].pins.append((len(d.bodies) - 1, 0))
    d.nets["RING"] = NetSpec("RING", 0.3, 0.2, 0.2, pins=[])
    grounds.apply(d, "plane=phys:dc=0:solve=0")
    ring = [(17.0, 3.0), (23.0, 3.0), (23.0, 9.0), (17.0, 9.0), (17.0, 3.0)]
    band = Band("RING", (0, 0), (1, 0), 0.3, path=[("B.Cu", ring)])
    d.ground_update(d, Plan(portals=[], bands=[band]))
    keep = [g for L, g in d.ground_keep or [] if L == "B.Cu" and g.intersects(LineString(ring))]
    assert keep, "the isolating cut is closed to other nets"
    assert ("RING", (0, 0), (1, 0)) in d.ground_dirty


def test_plan_divides_the_plane_price_by_the_band_worth():
    """plan.py's ground_worth hook: a band worth w pays field / w per mm. With w = inf a field is no price at all:
    the plan equals the plan without any field."""
    def run(field, worth):
        d = _poured(toy(n_passives=6, n_ics=1, seed=5, plane=True))
        relax.seed(d, seed=1)
        d.ground_field = field
        if worth is not None:
            d.ground_worth = worth
        p = planner.plan(d, None, rounds=2)
        return [(b.net, [(L, [tuple(round(v, 6) for v in q) for q in pts]) for L, pts in b.path]) for b in p.bands]
    big = lambda L, xs, ys: np.full(len(np.asarray(xs).reshape(-1)), 1e3 if L == "B.Cu" else 0.0)   # noqa: E731
    zero = lambda L, xs, ys: np.zeros(len(np.asarray(xs).reshape(-1)))                           # noqa: E731
    assert run(big, lambda b: math.inf) == run(zero, None)
    assert run(big, None) != run(zero, None)


def test_phys_edge_budget_weighs_the_victim_not_the_cutter():
    """A signal with a known edge has a return-inductance budget (DV_INFO Z0 t_r): a cut under it costs more than
    under a plain trace, but its own length does not spend that budget, so its own band is worth plain copper."""
    from haslam.elastic.grounds import plane as PL
    from haslam.physics.return_path import DV_INFO, Z0
    d = _two_part_line()
    d.brief = {"nets": {"SIG": {"role": "signal", "edge": {"t_r_ns": 1.0}}}}
    grounds.apply(d, "plane=phys:dc=0")
    ph = [s for s in d.ground_schemes if s.name == "plane"][0].shadow
    d.ground_update(d, None)
    a = DV_INFO * Z0 * 1.0
    assert abs(ph.W["SIG"] - (1 / PL.lprime(0.25, ph.h) + 30.0 / a)) < 1e-6      # the trace is 30 mm long
    assert ph.worth_of["SIG"] == 1.0


def test_phys_edge_priors_only_for_switching_drivers():
    """A net without an edge in the brief gets one only when a switching output drives it (an IC pin of a driving
    type): the driving part's own edge from another net, else its class's stand-in edge. A net with no such pin,
    or an analog one, gets none. The current is C_load V / t_r on a short line, V / Z0 on an electrically long one."""
    from haslam.excite.models import C_PIN
    from haslam.excite.sources import DYNAMIC
    from haslam.physics.kernels import cprime_hj
    from haslam.physics.return_path import Z0
    d = _two_part_line()
    d.uuids.update({"R0": "u0", "R1": "u1"})
    d.brief = {"nets": {"SIG": {"role": "signal", "edge": {"t_r_ns": None}}, "+3V3": {"role": "rail", "volts": 3.3}},
               "parts": {}}
    grounds.apply(d, "plane=phys:dc=0")
    ph = [s for s in d.ground_schemes if s.name == "plane"][0].shadow
    ph._pt = {"SIG": {("R0", "input"), ("R1", "passive")}}
    assert ph._edge_priors(d.brief, {}) == {}                                # no switching output
    d.brief["parts"] = {"u0": {"kind": "ic", "subtype": "mcu"}}
    assert ph._edge_priors(d.brief, {}) == {}                                # an IC, but its pin is an input
    ph._pt = {"SIG": {("R0", "output"), ("R1", "input")}}
    assert ph._edge_priors(d.brief, {})["SIG"]["t_r_ns"] == DYNAMIC["mcu"][1] * 1e9
    assert ph._edge_priors(d.brief, {"OTHER": {"t_r_ns": 100.0, "refdes": "R0"}})["SIG"]["t_r_ns"] == 100.0
    d.brief["nets"]["SIG"]["role"] = "analog"
    assert ph._edge_priors(d.brief, {}) == {}
    # short line: C dV/dt; long line: V / Z0
    c = C_PIN * 1e12 + 30.0 * cprime_hj(0.25, ph.h, 4.5)
    assert abs(ph._signal_current("SIG", 10.0, 30.0, 3.3) - c * 3.3 / 10.0 * 1e-3) < 1e-12
    assert ph._signal_current("SIG", 0.1, 30.0, 3.3) == 3.3 / Z0


def test_auto_two_terminal_power_return_keeps_power_width():
    d = toy(plane=True)
    d.plane_layers = {}
    d.nets["GND"].plane = False
    g = d.nets["GND"]
    assert len(g.pins) > 2
    g.power_limits = {"amps": 3.0}
    assert grounds.choose(d)[0] == grounds.AUTO_NOPLANE
    g.pins = g.pins[:2]
    assert grounds.choose(d)[0] == "local"
    g.power_limits = None
    assert grounds.choose(d)[0] == grounds.AUTO_NOPLANE
    g.power_limits = {"amps": 3.0}
    assert grounds.choose(_poured(d))[0] == grounds.AUTO_PLANE


FIXTURE = __import__("pathlib").Path(__file__).parent / "data" / "board" / "fixture.kicad_pcb"
_GND_POUR = '(net "GND")\n\t\t(layer "B.Cu")\n\t\t(uuid "00000000-0000-4000-8000-000000000155")'


def _zone_connects(text):
    """Pad types of the GND pads with their own zone connection solid."""
    from haslam.elastic.grounds import plane
    pads = [text[a:b] for a, b in plane._blocks(text, head="\t\t(pad ")]
    return [p.split()[2] for p in pads if '(net "GND")' in p and "(zone_connect 2)" in p]


@pytest.mark.parametrize("mode, pads", [("", 4), (" thru_hole_only", 1), (" yes", 0)])
def test_plane_keep_connects_pads_not_the_zone(tmp_path, mode, pads):
    """top=keep's solid connection is written on the ground pads (their own zone_connect), never by editing the
    board's zone: a benchmark task rejects any edit of its zones (it used to rewrite connect_pads to yes)."""
    from haslam.elastic.grounds import plane
    src = tmp_path / "src.kicad_pcb"
    src.write_text(FIXTURE.read_text().replace("(connect_pads\n\t\t\t(clearance 0.3)",
                                               f"(connect_pads{mode}\n\t\t\t(clearance 0.3)", 1))
    dst = tmp_path / "dst.kicad_pcb"
    dst.write_text(src.read_text())
    s = object.__new__(plane.Plane)
    s.layer, s.G, s._top = "In1.Cu", "GND", (("B.Cu",), "solid")
    assert s.post_write(str(dst)) == pads
    assert io.integrity(src, dst) == []                  # every zone as given
    kinds = _zone_connects(dst.read_text())
    assert len(kinds) == pads and (mode != " thru_hole_only" or kinds == ["thru_hole"])
    assert s.post_write(str(dst)) == 0                   # idempotent


def test_drop_modes_refuse_to_delete_board_zones(tmp_path):
    """plane top=drop and grid pour=drop would delete the board's own ground zones: refused, not written."""
    p = tmp_path / "b.kicad_pcb"
    txt = FIXTURE.read_text()
    assert _GND_POUR in txt
    p.write_text(txt.replace(_GND_POUR, _GND_POUR.replace('(layer "B.Cu")', '(layers "F.Cu" "B.Cu")'), 1))
    d = io.load(p)
    assert {L for n, L, _g in d.pours if n == "GND"} == {"F.Cu", "B.Cu"}
    with pytest.raises(ValueError, match="top=drop"):
        grounds.apply(d, "plane=phys:top=drop")
    with pytest.raises(ValueError, match="pour=drop"):
        grounds.apply(io.load(p), "grid:pour=drop")
