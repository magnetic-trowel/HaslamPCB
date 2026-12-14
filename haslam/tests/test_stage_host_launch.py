# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from shapely.geometry import box, Point

from haslam.elastic import mesh, launch, relax
from haslam.elastic.model import Body, Copper, Design, NetSpec, PadShape
from haslam.stage.host_screen import decision


def example():
    layer = ("F.Cu",)
    pad = PadShape("A", "port", "power", Point(0, 0).buffer(.1), layer, port="lane")
    body = Body("A", ("A",), [pad], box(-1,-1,1,1), x=5., y=5.,
                copper=[Copper("power", box(-.5,-.5,.5,.5), layer)])
    return Design([body], {"power": NetSpec("power", .2, .2, .2)}, box(0,0,10,10), ["F.Cu","B.Cu"])


def test_launch():
    d = example()
    layer = mesh.build(d, "F.Cu")
    assert not layer.entries(0, 0)
    assert launch.exposed(d, layer, "F.Cu", (0, 0))
    assert not launch.exposed(d, layer, "B.Cu", (0, 0))
    d.bodies[0].side = "B"
    assert not launch.exposed(d, layer, "F.Cu", (0, 0))
    assert launch.exposed(d, mesh.build(d, "B.Cu"), "B.Cu", (0, 0))


def test_wrong_net_and_no_contact():
    d = example()
    layer = mesh.build(d, "F.Cu")
    c = d.bodies[0].copper[0]
    c.net = "other"
    assert not launch.exposed(d, layer, "F.Cu", (0, 0))
    c.net = "power"
    c.shape = box(.3,.3,.4,.4)
    assert not launch.exposed(d, layer, "F.Cu", (0, 0))


def test_no_crossing_keepout():
    d = example()
    d.keepouts.append((box(4,4,6,6), ("F.Cu",), {"tracks"}))
    assert not launch.exposed(d, mesh.build(d, "F.Cu"), "F.Cu", (0, 0))


def test_margin_stroke(tmp_path):
    p = tmp_path / "in.kicad_pcb"
    p.write_text('(kicad_pcb (version 20241229) (gr_line (start 0 0) (end 10 0) '
                 '(stroke (width 0.1) (type solid)) (layer "Margin")))')
    wall, = launch.margin_walls(p,.025)
    assert wall.bounds[3] == pytest.approx(.075)
    p.write_text(p.read_text().replace("Margin", "F.SilkS"))
    assert not launch.margin_walls(p,.025)


def test_margin_projection():
    d = example()
    d.margin_walls = [box(5.3,-1,5.4,11)]
    assert relax.legal(d)
    row, = launch.separate(d)
    assert row["displacement_mm"] == pytest.approx(.201, abs=1e-4)
    assert not relax.legal(d)
    assert not launch.separate(d)


def test_locked_and_blocked():
    d = example()
    d.margin_walls = [box(5.3,-1,5.4,11)]
    b = d.bodies[0]
    b.fixed = True
    assert not launch.separate(d)
    b.fixed = False
    d.keepouts.append((box(0,1,3.95,8), ("F.Cu",), {"footprints"}))
    move, = launch.separate(d)
    assert move["after"][0] > 5 and not relax.legal(d)
    b.x, b.y = 5, 5
    d.keepouts.append((box(6.05,1,10,8), ("F.Cu",), {"footprints"}))
    assert not launch.separate(d)
    assert (b.x,b.y) == (5,5)


def test_independent_limits():
    ok = dict(state="not_ruled_out")
    unknown = dict(state="unresolved")
    assert decision([]) == decision([ok, unknown]) == "unresolved"
    assert decision([ok, ok]) == "not_ruled_out"
    assert decision([unknown, dict(state="additional_cooling")]) == "additional_cooling"


def test_corner_around_neighbour():
    d = example()
    d.margin_walls = [box(5.3, -1, 5.4, 11)]
    d.bodies.append(Body("B", ("B",), [], box(2, 2, 3.9, 4.25), fixed=True))
    move, = launch.separate(d)
    assert move["after"][0] < 5 and move["after"][1] > 5.24
    assert not relax.legal(d)


def test_explicit_switch(monkeypatch):
    from types import SimpleNamespace as NS
    import haslam.stage as stage
    from haslam.stage import host_screen as api
    pads = [NS(number=str(i), net="sw" if i < 4 else "return") for i in range(1, 5)]
    board = NS(footprints=[NS(ref="P", pads=pads)])
    a = {"P.2": 1., "P.3": -1., "P.4": 2.}
    b = {"P.1": 1., "P.2": -1.}
    monkeypatch.setattr(stage, "cycle_export", NS(bind=lambda *args, **kw: (board, (a, b, {}))), raising=False)
    for kind, amps in [("buck", (1., 3.)), ("boost", (3., 1.))]:
        cell = {"class": kind, "sw": "sw"}
        clone, flow = api.switch_case(board, cell, {}, {}, *amps, {})
        assert clone is board
        assert flow == {"P.1": 1., "P.2": 2., "P.3": -3.}
        with pytest.raises(ValueError):
            api.switch_case(board, cell, {}, {}, *reversed(amps), {})
    a["P.3"] = -.9
    with pytest.raises(ValueError, match="unbalanced"):
        api.switch_case(board, cell, {}, {}, *amps, {})


def test_switch_cannot_lower_drive():
    from haslam.stage.host_screen import validate
    drives = [{"cell": "c", "rail": r, "current_A": 1.} for r in ("vin", "vout", "gnd")]
    with pytest.raises(ValueError, match="every driven"):
        validate({}, drives, {})
    with pytest.raises(ValueError, match="inconsistent"):
        validate({"c": dict(input_A=.9)}, drives, {})
