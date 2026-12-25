# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Antennas and their feeds: haslam.circuit.radio_module, haslam.physics.rfline, the place terms and the hazards."""
import pytest
import shapely
from shapely.geometry import Point, box

from haslam.board.model import Board, Footprint, Keepout, Net, Pad, Rules, Stackup
from haslam.circuit import brief, radio_module as RM
from haslam.physics import rfline as RL


def module(x=30.0, y=30.0, rot=0.0, value="BT-740", lib="eRFModule:BT740", end=10.0, ref="U1", rf_net=""):
    """A castellated module 16 x (20 + end): pads along the lower 20 mm of both sides and the bottom, the antenna
    end (y < -10, library frame) without pads."""
    pads = []
    for k in range(16):
        side = -1 if k % 2 else 1
        net = ("GND", "+3V3", "TX", "RX")[k] if k < 4 else f"IO{k}"
        pads.append(("%d" % (k + 1), side * 7.4, -9.0 + 2.4 * (k // 2), net, ""))
    pads.append(("17", 0.0, 9.4, rf_net, "ANT"))
    fp = Footprint(ref=ref, value=value, lib_id=lib, uuid=ref, x=x, y=y, rot=rot, side="F", locked=False,
                   courtyard=[box(-8.2, -10.0 - end, 8.2, 10.2)])
    for n, lx, ly, net, fn in pads:
        fp.pads.append(Pad(number=n, net=net, kind="smd", shape="rect", size=(1.2, 0.8), lx=lx, ly=ly, lrot=0.0,
                           x=x + lx, y=y + ly, layers=["F.Cu"], pinfunction=fn))
    return fp


def part(ref, x, y, nets, lib="Resistor_SMD:R_0402", value="1k", locked=False, size=0.6):
    fp = Footprint(ref=ref, value=value, lib_id=lib, uuid=ref, x=x, y=y, rot=0.0, side="F", locked=locked,
                   courtyard=[box(-1, -0.5, 1, 0.5)])
    for i, n in enumerate(nets):
        fp.pads.append(Pad(number=str(i + 1), net=n, kind="smd", shape="rect", size=(size, size), lx=i - 0.5, ly=0.0,
                           lrot=0.0, x=x + i - 0.5, y=y, layers=["F.Cu"]))
    return fp


def board(*fps, keepouts=()):
    nets = {p.net: Net(p.net) for f in fps for p in f.pads if p.net}
    return Board(path="", version=20240108, footprints=list(fps), nets=nets, outline=[box(0, 0, 100, 80)],
                 keepouts=list(keepouts), rules=Rules(clearance=0.2),
                 stackup=Stackup(copper=["F.Cu", "B.Cu"], cu_thickness=[0.035, 0.035], gaps=[1.51], er=[4.5]))


def test_antenna_end_from_the_pad_free_end():
    b = board(module(rot=90.0))
    m = RM.integrated(b)["U1"]
    assert m["basis"] == "pad_free_end" and m["f_Hz"] == 2.45e9
    x0, y0, x1, y1 = m["section"].bounds
    assert (x0, y0, x1) == (-8.2, -20.0, 8.2) and -9.6 < y1 < -9.3        # library frame, up to the first pads


def test_what_is_no_integrated_antenna():
    # pads up to every edge (a U.FL variant or a GNSS receiver), a connected antenna pin, a part that is no radio
    assert RM.integrated(board(module(end=1.0))) == {}
    assert RM.integrated(board(module(rf_net="ANT"), part("AE1", 60, 60, ["ANT"], value="Antenna"))) == {}
    assert RM.integrated(board(module(value="LCD-1602", lib="Display:LCD"))) == {}
    # a radio by its library's own name only: the project library holds its connectors too
    assert RM.integrated(board(module(value="TYPE-C-31", lib="ESP32 PROJECT:USB_C"))) == {}


def test_a_known_module_without_a_shown_section_is_reported():
    from haslam.place.antenna import hazards
    b = board(module(value="ESP32-WROOM-32", lib="mine:WROOM", end=1.0))
    assert RM.integrated(b)["U1"]["section"] is None
    assert [h["code"] for h in hazards(b, {})] == ["antenna_section_unknown"]


def test_the_footprint_s_own_keepout_comes_first():
    ko = Keepout(uuid="k", name="", layers=["F.Cu"], outline=box(24, 10, 36, 18), tracks=True, copperpour=True, footprint="U1")
    m = RM.integrated(board(module(), keepouts=[ko]))["U1"]
    assert m["basis"] == "keepout" and m["section"].equals(box(-6, -20, 6, -12))
    assert RM.drawn_keepouts(board(module(), keepouts=[ko])) == []            # KiCad and haslam honour it already
    # a rule area left behind on another part of the board says nothing about this module
    far = Keepout(uuid="k", name="", layers=["F.Cu"], outline=box(80, 60, 90, 70), tracks=True, footprint="U1")
    assert RM.integrated(board(module(), keepouts=[far]))["U1"]["basis"] == "pad_free_end"


def test_pours_and_tracks_keep_out_of_the_section_unless_a_pad_needs_them():
    from haslam.route.ref_planes import pour_regions
    b = board(module())
    ant = Point(30, 15)
    assert not any(g.contains(ant) for g in pour_regions(b, "B.Cu", "GND", 0.2))
    assert any(g.contains(Point(30, 30)) for g in pour_regions(b, "B.Cu", "GND", 0.2))
    b = board(module(), part("R1", 30, 15, ["TX", "GND"], locked=True))
    assert RM.routing_keepouts(b) == [] and any(g.contains(ant) for g in pour_regions(b, "B.Cu", "GND", 0.2))


def test_line_impedance_and_mismatch():
    # 1.51 mm FR-4: 2.8 mm of microstrip, or 1.2 mm beside a pour 0.2 mm away
    assert RL.width_for(50, 1.51, 4.5) == pytest.approx(2.84, abs=0.05)
    assert RL.width_for(50, 1.51, 4.5, 0.2) == pytest.approx(1.23, abs=0.05)
    assert RL.z0(0.4, 0.2, 4.5, 50.0)[0] == pytest.approx(RL.z0(0.4, 0.2, 4.5)[0], rel=0.02)
    assert RL.mismatch_db(50.0, 30, 2.45e9, 3.0) == pytest.approx(0.0, abs=1e-9)
    losses = [RL.mismatch_db(137.0, l, 915e6, 3.0) for l in (3, 6, 12, 33, 60, 120)]
    assert losses == sorted(losses) and losses[0] < 0.1 and losses[3] > 3.0


def terms(b):
    from haslam.physics.place_terms import Terms
    return Terms(b, brief.build(b))


def near_field(b, x, y, rot=0.0):
    t = terms(b)
    rows = t.breakdown({"U1": (x, y, rot, "F")})
    return next(r for r in rows if r["id"] == "ant:U1:space")


def test_the_near_field_term_prefers_the_edge_and_the_antenna_outward():
    b = board(module())
    mid = near_field(b, 50, 40)["value"]
    out = near_field(b, 50, 20.5)["value"]             # antenna end at the top edge
    inward = near_field(b, 50, 11, 180.0)["value"]     # the same edge, antenna pointing into the board
    corner = near_field(b, 8.5, 20.5)["value"]
    assert corner < out < 0.5 < inward <= mid + 0.05 and mid > 1.0


def test_the_placer_reserves_the_section_and_lets_it_overhang():
    from haslam.place.problem import Problem
    P = Problem.build(board(module(), part("R1", 60, 60, ["TX", "GND"])))
    p = next(q for q in P.parts if q.ref == "U1")
    assert p.overhang and p.rots[0].board[1] > -10.5                     # only the pads stay on the board
    own = shapely.union_all([box(*r) for r in p.rots[0].own_rects])
    assert own.contains(Point(0, -15))


def test_an_antenna_far_inside_the_board_is_a_hazard():
    from haslam.place.antenna import hazards
    b = board(module())
    assert [h["code"] for h in hazards(b, {"U1": (50, 40, 0, "F")})] == ["antenna_over_board"]
    assert hazards(b, {"U1": (50, 20.5, 0, "F")}) == []


def radio_and_jack(value="RFM95W", pin="ANT"):
    u = module(value=value, lib="mine:M", end=1.0, rf_net="FEED")
    u.pads[-1].pinfunction = pin
    j = part("J1", 60, 38, ["FEED", "GND"], lib="Connector_Coaxial:SMA_Vertical", value="SMA", size=2.0)
    return board(u, j)


def test_feed_width_is_50_ohm_or_the_narrowest_land():
    b = radio_and_jack()
    a = next(s for s in brief.build(b)["structures"] if s["kind"] == "antenna")
    assert a["reaches"] and a["f_Hz"] == 915e6
    w = RL.feed_widths(b, brief.build(b))
    assert w == {"FEED": {"F.Cu": 0.8, "B.Cu": 0.8}}                     # the module's 0.8 mm land
    # a coax jack on a part that is no radio (a probe output) is not claimed to be a 50 ohm feed
    b = radio_and_jack("OPA365", "OUT")
    assert RL.feed_widths(b, brief.build(b)) == {}


def test_a_long_feed_costs_its_mismatch():
    from haslam.physics import priors
    b = radio_and_jack()
    t = terms(b)
    def value(x):
        return next(r for r in t.breakdown({"U1": (30, 30, 0, "F"), "J1": (x, 39.4, 0, "F")}) if r["id"] == "ant:J1")["value"]
    near, far = value(36), value(63)
    alpha = priors.WORLD["feed_alpha_db_mm"]
    assert near < 0.15 and far > 2 * 33 * alpha                         # not the line's own loss alone


def test_a_module_whose_text_says_antenna_is_a_module():
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import classify_part
    u = module(value="ESP32-S3-MINI-1", lib="mine:ESP32S3MINI1")
    u.fields = {"Description": "WiFi module, PCB antenna"}
    nl = Netlist.from_board(board(u, part("AE1", 60, 60, ["ANT", "GND"], value="Antenna")))
    assert classify_part(nl.parts["U1"])[0] in ("module", "ic") and classify_part(nl.parts["AE1"])[0] == "antenna"
