# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.pair_geometry: planes, targets, and what a board's rules leave unsaid."""
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box

from haslam.board import stackup as ST
from haslam.board.model import Footprint, Keepout, Net, NetClass, Pad, Rules, Stackup, Track, Zone
from haslam.physics import pair_geometry as G

CU4 = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
CU6 = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]


def test_width_meets_the_target_and_is_the_same_on_both_outer_layers():
    st = ST.fab_default(CU4, 1.6)
    a, b = (G.pair_geometry(st, l, {"In1.Cu", "In2.Cu"}, 90.0, 0.15, 0.1) for l in ("F.Cu", "B.Cu"))
    assert a.ok and a.z == pytest.approx(90, abs=0.5) and a.width == b.width and (a.plane, b.plane) == ("In1.Cu", "In2.Cu")
    assert a.z_etch[0] < a.z < a.z_etch[1]
    assert G.pair_geometry(st, "F.Cu", {"In2.Cu"}, 90.0, 0.15, 0.1).width > 1.5 * a.width       # the plane is a core further


def test_inner_layer_between_planes_is_narrower_than_outer():
    st = ST.fab_default(CU6, 1.6)
    inner = G.pair_geometry(st, "In2.Cu", {"In1.Cu", "In3.Cu"}, 100.0, 0.15, 0.05)
    env = G.cross_section(st, "In2.Cu", {"In1.Cu", "In3.Cu"})
    assert inner.ok and env["top_plane"] and env["mask"] is None and env["plane"] == "In3.Cu"
    assert env["above"][0][0] == pytest.approx(st.gaps[1] + st.cu_thickness[2])


def test_no_plane_and_too_thin_a_dielectric_give_reasons_not_numbers():
    two = Stackup(["F.Cu", "B.Cu"], [0.035] * 2, [1.51], [4.5])
    r = G.pair_geometry(two, "F.Cu", set(), 90.0, 0.15, 0.1)
    assert not r.ok and "no reference plane" in r.reason
    thin = Stackup(CU4, [0.035] * 4, [0.05, 1.3, 0.05], [4.1, 4.6, 4.1])
    r = G.pair_geometry(thin, "F.Cu", {"In1.Cu"}, 100.0, 0.15, 0.2)
    assert not r.ok and "narrowest track" in r.reason


def test_targets_come_from_the_interface_or_a_class_named_for_one():
    assert G.target_of("usb2")[:3] == (90.0, 76.5, 103.5)
    assert G.target_of("usb2", "USB_85R")[0] == 85 and G.target_of("unknown", "DIFF100")[0] == 100
    assert G.target_of("unknown", "Default") is None and G.target_of("can") is None
    assert [G.class_ohms(x) for x in ("90R", "Diff_100_OHM", "50R", "Power", "3V3", "DP90", "USB", "POWER_10A")] == [90, 100, 50, None, None, 90, None, None]


def test_name_pairs_reads_fast_pairs_only():
    got = G.name_pairs(["/u/USB_D+", "/u/USB_D-", "USB_DP", "USB_DM", "ETH_TX_P", "ETH_TX_N", "LED_P", "LED_N", "BAT+", "BAT-"])
    assert {(p, n) for p, n, _ in got} == {("/u/USB_D+", "/u/USB_D-"), ("USB_DP", "USB_DM"), ("ETH_TX_P", "ETH_TX_N")}


def _pads(ref, x, pitch=2.0, w=1.0, h=0.4):
    """A part whose pads D+ and D- leave along x, `pitch` apart in y."""
    pads = [Pad(number=str(i), net=n, kind="smd", shape="rect", size=(w, h), lx=0.0, ly=i * pitch, lrot=0.0, x=x, y=8 + i * pitch, layers=["F.Cu"])
            for i, n in enumerate(("USB_D+", "USB_D-"))]
    return Footprint(ref=ref, value="", lib_id="", uuid=ref, x=x, y=8.0, rot=0.0, side="F", locked=False, pads=pads)


def _zone(layer, outline, net="GND", priority=0):
    return Zone(uuid="", name="", net=net, layers=[layer], outline=outline, priority=priority)


def _board(netclass, cu=CU4, zones=(), parts=None, tracks=()):
    st = Stackup(cu, [0.035] * len(cu), [0.2, 1.1, 0.2] if len(cu) == 4 else [1.51], [4.4, 4.6, 4.4] if len(cu) == 4 else [4.5])
    rules = Rules(clearance=0.15, track_min=0.1, edge_clearance=0.5, netclasses={"Default": NetClass("Default", 0.15, 0.2, diff_pair_width=0.2, diff_pair_gap=0.25),
                                                             **({netclass.name: netclass} if netclass else {})})
    nc = netclass.name if netclass else "Default"
    return NS(nets={n: Net(name=n, netclass=nc) for n in ("USB_D+", "USB_D-")}, stackup=st, rules=rules, zones=list(zones), outline=[box(0, 0, 20, 20)],
              footprints=[_pads("J1", 3), _pads("U1", 9)] if parts is None else parts, tracks=list(tracks), keepouts=[])


BRIEF = dict(diff_pairs=[dict(p="USB_D+", n="USB_D-", interface="usb2")])


def test_unstated_rules_get_a_proposal_stated_ones_are_judged_and_kept():
    r, = G.for_board(_board(None), BRIEF)
    assert "stated" not in r and r["derived"]["gap"] == 0.15 and r["assumed"] == ["planes"]
    h, = G.hazards([r])
    assert h["code"] == "pair_impedance_unstated" and f"{r['derived']['width']:g} mm" in h["fix"]
    r, = G.for_board(_board(NetClass("USB", 0.15, 0.6, diff_pair_width=0.6, diff_pair_gap=0.15)), BRIEF)
    assert r["stated"]["z"] < 76.5 and [x["code"] for x in G.hazards([r])] == ["pair_impedance_off"]
    r, = G.for_board(_board(NetClass("USB", 0.15, 0.24, diff_pair_width=0.24, diff_pair_gap=0.15)), BRIEF)
    assert not G.hazards([r])


def test_two_layers_say_why_and_from_which_length_it_matters():
    from haslam.circuit.edges import interface_edge
    r, = G.for_board(_board(None, ["F.Cu", "B.Cu"]), BRIEF)
    half_edge = interface_edge("usb2")["t_r_ns"] * 1e3 / 2                # the edge table's value, whatever it is
    assert "derived" not in r and r["matters_from_mm"] * G.surface_delay(ST.fab_default(["F.Cu", "B.Cu"], 1.6)) == pytest.approx(half_edge, rel=0.05)
    assert [x["code"] for x in G.hazards([r])] == ["pair_no_impedance"]


WHOLE, LEFT, RIGHT = box(0.5, 0.5, 19.5, 19.5), box(0.5, 0.5, 6, 19.5), box(6, 0.5, 19.5, 19.5)


def test_a_plane_counts_where_the_pair_runs():
    of = lambda *z, **k: G.for_board(_board(None, zones=z, **k), BRIEF)[0]           # noqa: E731
    r = of(_zone("In1.Cu", WHOLE))
    assert r["derived"]["plane"] == "In1.Cu" and not r["assumed"]
    r = of(_zone("In1.Cu", box(0.5, 0.5, 11, 19.5)))                      # half the board, under both parts
    assert r["derived"]["plane"] == "In1.Cu" and r["assumed"] == ["route between the pins"]
    big = box(5, 0.5, 19.5, 19.5)                                         # most of the board, not under J1
    r = of(_zone("In1.Cu", big))
    assert "derived" not in r and "In1.Cu" in r["reason"] and [h["code"] for h in G.hazards([r])] == ["pair_no_impedance"]
    assert "derived" not in of(_zone("In1.Cu", LEFT), _zone("In1.Cu", RIGHT, net="+5V"))          # a split under the pair
    assert "derived" in of(_zone("In1.Cu", LEFT), _zone("In1.Cu", RIGHT))                         # one net in two pieces
    assert "derived" not in of(_zone("In1.Cu", WHOLE), _zone("In1.Cu", RIGHT, net="+5V", priority=1))
    assert "derived" not in of(_zone("In1.Cu", big), _zone("In2.Cu", WHOLE))       # half of it over In1, half over In2
    b = _board(None, zones=[_zone("In1.Cu", WHOLE)])
    b.keepouts = [Keepout(uuid="", name="", layers=["In1.Cu"], outline=box(5, 8, 7, 12), copperpour=True)]
    assert "derived" not in G.for_board(b, BRIEF)[0]                               # a hole in the pour, on the way
    b.keepouts[0].outline = box(15, 15, 16, 16)
    assert "derived" in G.for_board(b, BRIEF)[0]


def test_routed_pairs_are_judged_on_their_own_path_and_layer():
    def run(layer, y):
        pts = [(3, 8), (3, y), (9, y), (9, 8)]
        return [Track(uuid="", net=n, layer=layer, width=0.2, start=(a[0], a[1] + d), end=(b[0], b[1] + d))
                for n, d in (("USB_D+", 0), ("USB_D-", 0.35)) for a, b in zip(pts, pts[1:])]
    strip = _zone("In1.Cu", box(0.5, 6, 19.5, 12))
    assert "derived" in G.for_board(_board(None, zones=[strip], tracks=run("F.Cu", 9)), BRIEF)[0]
    assert "derived" not in G.for_board(_board(None, zones=[strip], tracks=run("F.Cu", 17)), BRIEF)[0]
    r, = G.for_board(_board(None, zones=[_zone("In1.Cu", WHOLE), _zone("In2.Cu", WHOLE)], tracks=run("B.Cu", 9)), BRIEF)
    assert (r["layer"], r["derived"]["plane"]) == ("B.Cu", "In2.Cu")


def test_parts_not_placed_yet_need_a_whole_plane():
    out = [_pads("J1", 30), _pads("U1", 40)]
    assert "derived" in G.for_board(_board(None, zones=[_zone("In1.Cu", WHOLE)], parts=out), BRIEF)[0]
    r, = G.for_board(_board(None, zones=[_zone("In1.Cu", box(0.5, 0.5, 15, 19.5))], parts=out), BRIEF)
    assert "derived" not in r and "not placed" in r["reason"]


def test_inner_layers_that_carry_tracks_are_no_assumed_planes():
    t = Track(uuid="", net="X", layer="In1.Cu", width=0.2, start=(1, 1), end=(5, 1))
    r, = G.for_board(_board(None, tracks=[t]), BRIEF)
    assert "derived" not in r


def test_the_gap_widens_when_the_narrowest_track_is_too_low():
    st = ST.fab_default(CU6, 1.6)
    g = G.pair_geometry(st, "F.Cu", {"In1.Cu"}, 100.0, 0.15, 0.127)
    assert g.ok and g.gap > 0.15 and g.width == pytest.approx(0.127, abs=0.002) and g.z == pytest.approx(100, abs=0.5)
    wide = G.pair_geometry(st, "F.Cu", {"In1.Cu"}, 100.0, 0.15, 0.4)
    assert not wide.ok and "any gap" in wide.reason


def test_a_width_that_cannot_leave_the_pads_is_not_proposed():
    fine = [_pads("J1", 3, pitch=0.5, h=0.3), _pads("U1", 9)]
    zones = [_zone("In2.Cu", WHOLE)]                                      # the only plane is a core away: about 0.5 mm wide
    r, = G.for_board(_board(None, zones=zones, parts=fine), BRIEF)
    assert "derived" not in r and "J1" in r["reason"] and "mm wide" in r["reason"]
    assert "derived" in G.for_board(_board(None, zones=zones), BRIEF)[0]
    paste = Pad(number="", net="", kind="smd", shape="rect", size=(0.3, 0.3), lx=0.0, ly=0.2, lrot=0.0, x=3, y=8.2, layers=["F.Paste"])
    j = _pads("J1", 3)
    j.pads.append(paste)                                                  # a paste opening is no copper
    assert "derived" in G.for_board(_board(None, zones=zones, parts=[j, _pads("U1", 9)]), BRIEF)[0]
    finer = _pads("J1", 3, pitch=0.3, h=0.2)
    way = [Track(uuid="", net=n, layer="In1.Cu", width=0.2, start=(3.4, a), end=(8.6, b))      # ends inside the pads
           for n, a, b in (("USB_D+", 8, 8), ("USB_D-", 8.3, 10))]
    r, = G.for_board(_board(None, zones=zones, parts=[finer, _pads("U1", 9)], tracks=way), BRIEF)      # its pads are on another layer
    assert r["layer"] == "In1.Cu" and "derived" in r
    assert G.pad_conflict(G._lands(finer, "F.Cu"), ("USB_D+", "USB_D-"), r["derived"]["width"], r["gap"])
    assert "derived" in G.for_board(_board(None, zones=[_zone("In1.Cu", WHOLE)], parts=fine), BRIEF)[0]


def test_copper_stated_as_zero_thick_is_a_reason():
    st = Stackup(CU4, [0.0] * 4, [0.2, 1.1, 0.2], [4.4, 4.6, 4.4])
    r = G.pair_geometry(st, "F.Cu", {"In1.Cu"}, 90.0, 0.15, 0.1)
    assert not r.ok and "thickness" in r.reason and G.impedance_of(st, "F.Cu", {"In1.Cu"}, 0.2, 0.15) is None


def test_a_stated_width_without_a_whole_plane_is_reported():
    half = [_zone("In1.Cu", box(5, 0.5, 19.5, 19.5))]                     # not under J1
    for nc in (NetClass("USB", 0.15, 0.24, diff_pair_width=0.24, diff_pair_gap=0.15), NetClass("USB", 0.15, 0.24)):      # pair, track only
        r, = G.for_board(_board(nc, zones=half), BRIEF)
        assert r["stated"]["width"] == 0.24 and r["stated"]["z"] is None and "derived" not in r
        h, = G.hazards([r])
        assert h["code"] == "pair_no_impedance" and "In1.Cu" in h["message"] and "stated" in h["message"]
    # a proposal that fails for another reason says nothing against the stated width
    fine = [_pads("J1", 3, pitch=0.5, h=0.3), _pads("U1", 9)]
    ok = NetClass("USB", 0.15, 0.5, diff_pair_width=0.5, diff_pair_gap=0.15)
    r, = G.for_board(_board(ok, zones=[_zone("In2.Cu", WHOLE)], parts=fine), BRIEF)
    assert "reason" in r and not G.hazards([r])


def test_the_outline_is_worked_out_once(monkeypatch):
    b = _board(None, zones=[_zone("In1.Cu", WHOLE)])
    b.outline = [box(i, 0, i + 1, 20) for i in range(20)]
    for k in range(30):
        b.nets.update({n: Net(name=n) for n in (f"USB{k}_D+", f"USB{k}_D-")})
    brief = dict(diff_pairs=[dict(p=f"USB{k}_D+", n=f"USB{k}_D-", interface="usb2") for k in range(30)])
    seen, real = [], G.unary_union
    monkeypatch.setattr(G, "unary_union", lambda g: seen.append(g is b.outline) or real(g))
    assert len(G.for_board(b, brief)) == 30 and sum(seen) == 1
