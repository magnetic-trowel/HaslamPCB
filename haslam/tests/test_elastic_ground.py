# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.ground on synthetic designs (no KiCad): islands, DC, HF return breaks, field, bridges, slots."""
import math

import numpy as np
import pytest
import shapely
from shapely.geometry import Point, box

from haslam.elastic import ground as G
from haslam.elastic import io
from haslam.elastic.fixtures import toy
from haslam.elastic.model import Band, Body, Design, NetSpec, Plan, PadShape


def _part(name, x, y, layer="B.Cu", net="GND"):
    pad = PadShape(name, "1", net, box(-0.5, -0.5, 0.5, 0.5), (layer,))
    b = Body(name, (name,), [pad], box(-0.8, -0.8, 0.8, 0.8), x=x, y=y, part_poses={name: (0.0, 0.0, 0.0, "F")})
    return b


def neck_design(neck, layers=("F.Cu", "B.Cu")):
    """GND poured on B.Cu as two lobes joined by a neck `neck` mm wide (6 mm long, centred on y = 6); pad PA in the
    big left lobe, PB in the smaller right one."""
    pa, pb = _part("PA", 4.0, 6.0), _part("PB", 26.0, 6.0)
    gnd = NetSpec("GND", 0.25, 0.2, 0.2, tension=0.3, plane=True, pins=[(0, 0), (1, 0)])
    nets = {"GND": gnd, "SIG": NetSpec("SIG", 0.25, 0.2, 0.2), "HOT": NetSpec("HOT", 0.3, 0.2, 0.2, tension=3.0,
                                                                              current=0.2)}
    d = Design(bodies=[pa, pb], nets=nets, outline=box(0, 0, 30, 12), layers=list(layers),
               plane_layers={"B.Cu": "GND"}, min_clearance=0.2, min_width=0.2, edge_clearance=0.3)
    pour = shapely.union_all([box(0, 0, 12, 12), box(18, 2, 30, 10), box(11, 6 - neck / 2, 19, 6 + neck / 2)])
    d.pours = [("GND", "B.Cu", pour)]
    d.pour_rules = {("GND", "B.Cu"): dict(clearance=0.3, min_thickness=0.25, connect="thermal")}
    return d


def plan_of(*bands):
    return Plan(portals=[], bands=list(bands), meshes={})


def along_neck():
    return Band("SIG", (0, 0), (1, 0), 0.25, path=[("B.Cu", [(10.0, 6.0), (20.0, 6.0)])])


def test_band_in_neck_isolates_pad_and_widening_rejoins():
    st = G.solve(neck_design(1.0), plan_of(along_neck()))
    assert len(st.islands) == 1
    isl = st.islands[0]
    assert isl["names"] == [("PB", "1")] and isl["why"] == "cut by bands"
    assert ("SIG" in {n for _b, n in isl["cut"]})
    rep = st.report()
    assert rep["islands"]["count"] == 1 and rep["islands"]["items"][0]["pads"] == ["PB.1"]
    # the cut is priced high: the planner sees what strands the pad
    assert st.field("B.Cu", [15.0], [6.0])[0] >= G.K_CUT
    wide = G.solve(neck_design(3.0), plan_of(along_neck()))
    assert wide.islands == []


def test_dc_current_crowds_in_the_neck():
    d = neck_design(3.0)
    d.pad_currents = {"PA.1": 0.5, "PB.1": -0.5}
    st = G.solve(d, plan_of())
    F = st.fills[0]
    J = st.J[0]
    x, y = F.centroid[int(np.argmax(J))]
    assert 11.0 <= x <= 19.0 and abs(y - 6.0) <= 1.5
    dc = st.report()["dc"]["GND"]
    assert dc["solved"] and dc["source_pad"] == "PB.1" and dc["worst_pad"] == "PA.1"
    # a 3 mm x 6 mm neck of 0.5 mOhm/sq at 0.5 A: at least 0.5 mV across it, and under 10 mV for the whole path
    assert 0.5 < dc["worst_drop_mV"] < 10.0
    assert dc["dissipation_mW"] == pytest.approx(dc["worst_drop_mV"] * 0.5, rel=1e-3)   # P = V I
    # field: high in the neck, near the base far from the current
    neck_f = st.field("B.Cu", [15.0], [6.0])[0]
    far_f = st.field("B.Cu", [1.0], [11.0])[0]
    assert neck_f > far_f + 0.5
    assert far_f < G.BASE_REF + 0.2
    assert st.field("F.Cu", [15.0], [6.0])[0] == 0.0          # nothing poured there
    assert st.field("B.Cu", [15.0], [0.5])[0] == 0.0          # off the pour


def test_bridges_and_keep_on_a_narrow_neck():
    st = G.solve(neck_design(1.0), plan_of())
    assert st.islands == []
    necks = [b for b in st.bridges if b["kind"] == "neck"]
    assert necks and all(b["width"] < G.NECK_MAX for b in necks)
    assert any(("PB", "1") in b["names"] for b in necks)
    assert all(11.0 <= b["at"][0] <= 19.0 for b in necks)
    assert st.keep and all(L == "B.Cu" for L, _ in st.keep)
    assert st.field("B.Cu", [15.0], [6.0])[0] >= G.K_BRIDGE
    # a wide neck is no neck
    assert not [b for b in G.solve(neck_design(4.0), plan_of()).bridges if b["kind"] == "neck"]


def solid_design():
    d = neck_design(3.0)
    d.pours = [("GND", "B.Cu", box(0, 0, 30, 12))]
    return d


def hot_band():
    return Band("HOT", (0, 0), (1, 0), 0.3, path=[("F.Cu", [(3.0, 3.0), (27.0, 3.0)])])


def test_hot_band_over_solid_ground_has_no_break_and_a_slot_makes_one():
    st = G.solve(solid_design(), plan_of(hot_band()))
    assert st.breaks == []
    sh = st.shadow[0]
    F = st.fills[0]
    under = int(np.argmin(np.hypot(F.centroid[:, 0] - 15.0, F.centroid[:, 1] - 3.0)))
    away = int(np.argmin(np.hypot(F.centroid[:, 0] - 15.0, F.centroid[:, 1] - 10.5)))
    assert sh[under] > 3 * sh[away]
    assert st.field("B.Cu", [15.0], [3.0])[0] > st.field("B.Cu", [15.0], [10.5])[0] + 1.0
    # another net crosses under it on B.Cu: a 10 mm slot from y = 1 to 11
    slot = Band("SIG", (0, 0), (1, 0), 0.25, path=[("B.Cu", [(15.0, 1.0), (15.0, 11.0)])])
    st2 = G.solve(solid_design(), plan_of(hot_band(), slot))
    assert len(st2.breaks) == 1
    br = st2.breaks[0]
    assert br["net"] == "HOT" and br["ref"] == "B.Cu" and abs(br["at"][0] - 15.0) < 1.0
    # around the slot's nearer end (y = 1, 2 mm away) and back: about 2 x 2 mm plus the slot's width
    assert 2.0 < br["detour_mm"] < 12.0
    rep = st2.report()["breaks"]
    assert rep["count"] == 1 and rep["worst_nets"][0][0] == "HOT"


def test_hot_band_beside_on_its_own_layer():
    """No opposite pour: the return runs beside the band on its own layer, which the band itself does not cut."""
    d = solid_design()
    d.pours = [("GND", "F.Cu", box(0, 0, 30, 12))]
    d.pour_rules = {("GND", "F.Cu"): dict(clearance=0.3, min_thickness=0.25, connect="thermal")}
    for b in d.bodies:
        b.pads[0].layers = ("F.Cu",)
    st = G.solve(d, plan_of(hot_band()))
    assert st.breaks == [] and st.unreferenced == {}


def test_part_slots_ride_with_the_body_and_keep_others_off():
    d = toy(plane=True)
    slots = io.add_ground_slots(d, "auto")
    assert slots                   # toy GND pads are on F.Cu, the pour on B.Cu: every one needs a via
    for s in slots:
        b = d.bodies[s["body"]]
        assert b.copper[s["copper"][0]].layers == ("*",)
        assert b.outline.contains(Point(s["via"]).buffer(s["size"] / 2))
        pad = b.pads[s["pad"]]
        assert s["size"] / 2 + io.SLOT_GAP - 1e-6 <= pad.shape.distance(Point(s["via"])) <= s["size"] / 2 + 0.5
        for q in b.pads:
            if q.net != pad.net:
                assert q.shape.distance(Point(s["via"])) >= s["size"] / 2 + d.min_clearance - 1e-9
    s = slots[0]
    b = d.bodies[s["body"]]
    c = b.pads[s["pad"]].shape.centroid
    for x, y, th in ((10.0, 5.0, 0.0), (20.0, 9.0, 37.0), (14.0, 3.0, 211.0)):
        b.x, b.y, b.theta = x, y, th
        vias, tracks = io.slot_items(d, b)
        (px, py), = b.to_board([(c.x, c.y)])
        v = vias[[i for i, ss in enumerate(b.ground_slots) if ss is s][0]]
        assert math.hypot(v.x - px, v.y - py) == pytest.approx(math.hypot(s["via"][0] - c.x, s["via"][1] - c.y))
        assert b.place(b.copper[s["copper"][0]].shape).centroid.distance(Point(v.x, v.y)) < 1e-6
    # relax keeps other bodies' outlines off the slot vias
    from haslam.elastic import relax
    relax.seed(d, seed=0)
    relax.relax(d, seed=0, final=True)
    for s in slots:
        b = d.bodies[s["body"]]
        disc = b.place(Point(s["via"]).buffer(s["size"] / 2))
        for k, o in enumerate(d.bodies):
            if k != s["body"] and (o.side == b.side or o.both_sides):
                assert o.place(o.outline).intersection(disc).area < 1e-3, (b.name, o.name)


def test_modes_and_no_slots_on_modules():
    d = toy(plane=True)
    assert io.add_ground_slots(d, "all")
    d2 = toy(plane=True)
    d2.bodies[1].refs = ("U1", "R9")          # a module: brings its own copper
    got = io.add_ground_slots(d2, "auto")
    assert all(s["body"] != 1 for s in got)


def test_slot_vias_join_the_layers():
    """A pad on F.Cu over a B.Cu pour joins it through its slot via (and is an island without)."""
    d = neck_design(3.0)
    d.bodies[1].pads[0].layers = ("F.Cu",)
    st = G.solve(d, plan_of())
    assert [i["names"] for i in st.islands] == [[("PB", "1")]]
    assert st.islands[0]["why"] == "off its pour, no via"
    io.add_ground_slots(d, "auto")
    assert len(d.ground_slots) == 1
    st2 = G.solve(d, plan_of())
    assert st2.islands == []
    assert st2.report()["vias"]["GND"]["vias"] == 1


def test_no_pours_everything_empty():
    d = toy(plane=False)
    st = G.solve(d, plan_of(Band("N1", (1, 0), (2, 0), 0.2, path=[("F.Cu", [(1, 1), (5, 5)])])))
    rep = st.report()
    assert rep["islands"]["count"] == 0 and rep["breaks"]["count"] == 0 and rep["bridges"]["count"] == 0
    assert rep["pours"] == {} and st.keep == []
    assert not st.field("F.Cu", [1.0, 2.0], [1.0, 2.0]).any()
    G.attach(d, st)
    assert d.ground_field is None and d.ground_keep == []
    assert G.strategy(d)["scheme"] in ("bottom_plane_cut_budget", "grid")


def test_strategy_names_a_scheme():
    d = neck_design(3.0)
    s = G.strategy(d, plan_of(along_neck()))
    assert s["scheme"] == "bottom_plane_cut_budget" and s["reference_layer"] == "B.Cu"
    assert s["reference_cut"]["total_mm"] == pytest.approx(10.0)
    d.layers = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    assert G.strategy(d)["scheme"] == "inner_plane"


def test_with_the_planner_deterministic_and_attached():
    from haslam.elastic import plan as P
    from haslam.elastic import relax
    d = toy(plane=True)
    io.add_ground_slots(d, "auto")
    relax.seed(d, seed=0)
    relax.relax(d, seed=0, final=True)
    pl = P.plan(d, seed=0)
    a = G.solve(d, pl).report()
    st = G.solve(d, pl)
    b = st.report()
    a.pop("seconds"), b.pop("seconds")
    assert a == b
    G.attach(d, st)
    xs, ys = np.array([5.0, 10.0]), np.array([5.0, 6.0])
    assert np.array_equal(d.ground_field("B.Cu", xs, ys), st.field("B.Cu", xs, ys))
    assert d.ground_field("B.Cu", xs, ys).min() >= G.BASE_REF - 1e-9      # B.Cu is all GND in the toy
    P.plan(d, seed=0)          # the planner reads the field and keep without complaint


def test_neck_cut_across_two_fills_is_one_neck_per_fill():
    """Regression (2026-12-05): GND necked on both layers at once, the far pad through-hole (on both): the minimum
    cut crosses both fills. Each fill gets its own neck with its own triangles; the old code took every cut
    triangle as the first fill's (an IndexError when the other fill had more triangles, a wrong neck otherwise)."""
    d = neck_design(1.0)
    th = PadShape("PB", "1", "GND", Point(0, 0).buffer(0.6, quad_segs=4), ("*",), drill=0.4)
    d.bodies[1] = Body("PB", ("PB",), [th], box(-0.8, -0.8, 0.8, 0.8), x=26.0, y=6.0,
                       part_poses={"PB": (0.0, 0.0, 0.0, "F")})
    pour_b = d.pours[0][2]
    # the top layer's pour: the same neck, finer lobes (more triangles than the bottom's, so a cross-index overflows)
    pour_f = shapely.union_all([pour_b, box(0, 0, 12, 12).difference(box(2, 2, 10, 10)).buffer(0)])
    d.pours = [("GND", "B.Cu", pour_b), ("GND", "F.Cu", pour_f.intersection(pour_b))]
    d.pour_rules[("GND", "F.Cu")] = dict(d.pour_rules[("GND", "B.Cu")])
    st = G.solve(d, plan_of())
    necks = [b for b in st.bridges if b["kind"] == "neck"]
    assert {b["layer"] for b in necks} == {"F.Cu", "B.Cu"}
    for b in necks:
        assert max(b["tris"]) < len(st.fills[b["fill"]].tris)
        assert st.fills[b["fill"]].layer == b["layer"]
