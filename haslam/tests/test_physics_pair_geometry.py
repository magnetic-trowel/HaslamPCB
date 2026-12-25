# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.pair_geometry: planes, targets, and what a board's rules leave unsaid."""
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box

from haslam.board import stackup as ST
from haslam.board.model import Net, NetClass, Rules, Stackup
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
    r = G.pair_geometry(thin, "F.Cu", {"In1.Cu"}, 100.0, 0.15, 0.15)
    assert not r.ok and "narrowest track" in r.reason


def test_targets_come_from_the_interface_or_a_class_named_for_one():
    assert G.target_of("usb2")[:3] == (90.0, 76.5, 103.5)
    assert G.target_of("usb2", "USB_85R")[0] == 85 and G.target_of("unknown", "DIFF100")[0] == 100
    assert G.target_of("unknown", "Default") is None and G.target_of("can") is None
    assert [G.class_ohms(x) for x in ("90R", "Diff_100_OHM", "50R", "Power", "3V3", "DP90", "USB", "POWER_10A")] == [90, 100, 50, None, None, 90, None, None]


def test_name_pairs_reads_fast_pairs_only():
    got = G.name_pairs(["/u/USB_D+", "/u/USB_D-", "USB_DP", "USB_DM", "ETH_TX_P", "ETH_TX_N", "LED_P", "LED_N", "BAT+", "BAT-"])
    assert {(p, n) for p, n, _ in got} == {("/u/USB_D+", "/u/USB_D-"), ("USB_DP", "USB_DM"), ("ETH_TX_P", "ETH_TX_N")}


def _board(netclass, cu=CU4):
    st = Stackup(cu, [0.035] * len(cu), [0.2, 1.1, 0.2] if len(cu) == 4 else [1.51], [4.4, 4.6, 4.4] if len(cu) == 4 else [4.5])
    rules = Rules(clearance=0.15, track_min=0.1, netclasses={"Default": NetClass("Default", 0.15, 0.2, diff_pair_width=0.2, diff_pair_gap=0.25),
                                                             **({netclass.name: netclass} if netclass else {})})
    nc = netclass.name if netclass else "Default"
    return NS(nets={n: Net(name=n, netclass=nc) for n in ("USB_D+", "USB_D-")}, stackup=st, rules=rules, zones=[], outline=[box(0, 0, 20, 20)])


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
    r, = G.for_board(_board(None, ["F.Cu", "B.Cu"]), BRIEF)
    assert "derived" not in r and 40 < r["matters_from_mm"] < 60
    assert [x["code"] for x in G.hazards([r])] == ["pair_no_impedance"]
