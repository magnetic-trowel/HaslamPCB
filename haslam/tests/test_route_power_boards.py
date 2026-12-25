# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""bridge power_boards: per net. Every net with a planned current (constraints.current_nets) goes to the fork's
autorouter.current_net_widths_um (never started necked, necked down at pins, retried at its need before the neck);
nets without one, and the board-wide settings, route as before."""
from haslam.route import bridge as B
from haslam.route import constraints as C
from haslam.route.constraints import Plan, RoutingClass


def _plan(*classes, need=None, neck=0.127, min_width=0.127):
    p = Plan(copper=["F.Cu", "B.Cu"])
    p.min_width = min_width
    p.neck_width = neck
    p.classes = {n: RoutingClass(n, nets, n, {"F.Cu": w, "B.Cu": w}, (0.6, 0.3)) for n, w, nets in classes}
    p.current_nets = C.current_nets(p, need or {})
    return p


def test_every_net_with_a_planned_current_is_listed_whatever_its_need_against_the_neck():
    # a need below the neck still lists the net: a necked start would lay its current on the neck for the whole
    # connection (diode663: copper loss x2), whether or not the neck carries it without heating
    p = _plan(("sig", 0.25, ["a", "GND"]), ("pwr", 0.8, ["V"]), need={"V": 0.5, "GND": 0.04, "gone": 0.3})
    assert p.current_nets == {"V": 0.5, "GND": 0.04}
    s = B.router_settings(p, {"power_boards": True})
    assert s["autorouter.current_net_widths_um"] == "GND:40,V:500"


def test_board_wide_settings_do_not_change_with_currents():
    p = _plan(("sig", 0.25, ["a"]), ("pwr", 0.8, ["V"]), need={"V": 0.5})
    q = _plan(("sig", 0.25, ["a"]), ("pwr", 0.8, ["V"]))
    s, t = B.router_settings(p, {"power_boards": True}), B.router_settings(q, {"power_boards": True})
    s.pop("autorouter.current_net_widths_um")
    assert s == t and "autorouter.start_necked" not in s and s["automatic_neckdown"] == "false"


def test_no_neck_width_no_list():
    p = _plan(("sig", 0.25, ["a"]), ("pwr", 0.8, ["V"]), need={"V": 0.5}, neck=None)
    assert p.current_nets == {}
    assert "autorouter.current_net_widths_um" not in B.router_settings(p, dict(B.DEFAULT_OPTS))


def test_the_policy_is_on_by_default_and_off_with_zero():
    assert B.DEFAULT_OPTS["power_boards"] is True
    p = _plan(("sig", 0.25, ["a"]), ("pwr", 0.8, ["V"]), need={"V": 0.5})
    assert "autorouter.current_net_widths_um" in B.router_settings(p, dict(B.DEFAULT_OPTS))
    for off in (0, "0", False):
        assert "autorouter.current_net_widths_um" not in B.router_settings(p, dict(B.DEFAULT_OPTS, power_boards=off))


def test_a_board_without_a_minimum_width_lists_its_current_nets_too():
    # KiCad's min track width 0: the neck is the narrowest class width; the fork's per-net pin neck is floored there
    p = _plan(("sig", 0.2, ["a"]), ("pwr", 0.458, ["V"]), need={"V": 0.3}, neck=0.2, min_width=0.0)
    s = B.router_settings(p, dict(B.DEFAULT_OPTS))
    assert s["autorouter.current_net_widths_um"] == "V:300" and s["automatic_neckdown"] == "false"


def test_the_routers_item_order_follows_the_seed_and_seed_0_changes_nothing():
    p = _plan(("sig", 0.25, ["a"]))
    base = B.router_settings(p, dict(B.DEFAULT_OPTS))
    assert "autorouter.item_order_seed" not in base
    assert B.router_settings(p, dict(B.DEFAULT_OPTS, seed=0)) == base
    for repair in (False, True):
        a, b = (B.router_settings(p, dict(B.DEFAULT_OPTS, seed=s), repair=repair) for s in (2, 4))
        assert a.pop("autorouter.item_order_seed") == "2" and b.pop("autorouter.item_order_seed") == "4"
        assert a == b == B.router_settings(p, dict(B.DEFAULT_OPTS), repair=repair)
