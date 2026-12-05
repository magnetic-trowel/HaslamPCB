# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.grounds on synthetic designs (no KiCad): SPEC syntax, 'none' changes nothing, each scheme runs,
the served rule of part-attached vias, the automatic choice."""
import pytest
from shapely.geometry import box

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


def test_exposed_pad_takes_its_via_inside():
    pads = [PadShape("U1", "9", "GND", box(-1.5, -1.5, 1.5, 1.5), ("F.Cu",))]
    u1 = Body("U1", ("U1",), pads, box(-2, -2, 2, 2), x=5, y=5, part_poses={"U1": (0, 0, 0, "F")})
    d = Design(bodies=[u1], nets={"GND": NetSpec("GND", 0.25, 0.2, 0.2, plane=True, pins=[(0, 0)])},
               outline=box(0, 0, 10, 10), layers=["F.Cu", "B.Cu"], plane_layers={"B.Cu": "GND"},
               min_clearance=0.2, min_width=0.2)
    d.pours = [("GND", "B.Cu", box(0, 0, 10, 10))]
    grounds.apply(d, "vias=all")
    s = d.ground_slots[0]
    assert s["strap_width"] == 0 and abs(s["via"][0]) < 1e-9 and abs(s["via"][1]) < 1e-9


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


def test_phys_plane_price_follows_the_returns():
    """plane=phys: near the floor where nothing returns, higher under the other nets' paths (tension-weighted),
    the drawer's hop price in between, ground itself free."""
    d = _poured(toy(n_passives=8, n_ics=2, seed=3, plane=True))
    grounds.apply(d, "plane=phys:rs=2:floor=0.5:dc=0")
    pl = [s for s in d.ground_schemes if s.name == "plane"][0]
    d.ground_update(d, None)
    x0, y0, x1, y1 = d.outline.bounds
    corner = d.ground_field(pl.layer, [x0 + 0.5], [y0 + 0.5])[0]
    seg = pl.shadow.segs[0]
    mid = d.ground_field(pl.layer, [0.5 * (seg[0] + seg[2])], [0.5 * (seg[1] + seg[3])])[0]
    assert abs(corner - 0.5) < 1e-6
    assert mid >= 0.5 + 2.0 * min(pl.shadow.w) - 1e-9
    assert d.ground_field("F.Cu", [0.5 * (seg[0] + seg[2])], [0.5 * (seg[1] + seg[3])])[0] == 0.0
    assert 1.5 <= d.ground_draw_cost("SIG", pl.layer) and d.ground_draw_cost(pl.G, pl.layer) == 1.0
