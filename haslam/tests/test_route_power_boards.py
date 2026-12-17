# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""bridge power_boards: start_necked off and the pin neck only on boards with a current-sized class."""
from haslam.route import bridge as B
from haslam.route.constraints import Plan, RoutingClass


def _plan(*classes):
    p = Plan(copper=["F.Cu", "B.Cu"])
    p.min_width = 0.127
    p.classes = {n: RoutingClass(n, [n + "_net"], n, {"F.Cu": w, "B.Cu": w}, (0.6, 0.3)) for n, w in classes}
    return p


def test_a_board_with_a_wide_class_gets_the_power_policy():
    s = B.router_settings(_plan(("sig", 0.25), ("pwr", 0.8)), {"power_boards": 1.4})
    assert s["autorouter.start_necked"] == "false" and s["automatic_neckdown"] == "true"


def test_a_board_without_one_routes_exactly_as_without_the_option():
    p = _plan(("sig", 0.25), ("mid", 0.3))
    assert B.router_settings(p, {"power_boards": 1.4}) == B.router_settings(p, {})
    p = _plan(("sig", 0.25), ("pwr", 0.8))
    assert "autorouter.start_necked" not in B.router_settings(p, {})


def test_the_policy_is_on_by_default_and_off_with_zero():
    assert B.DEFAULT_OPTS["power_boards"] == 1.4
    p = _plan(("sig", 0.25), ("pwr", 0.8))
    assert B.router_settings(p, dict(B.DEFAULT_OPTS))["autorouter.start_necked"] == "false"
    assert "autorouter.start_necked" not in B.router_settings(p, dict(B.DEFAULT_OPTS, power_boards=0))


def test_a_board_without_a_minimum_width_still_starts_its_wide_class_at_class_width():
    # KiCad's min track width 0: the neck is the narrowest class width, and the wide class still fails into
    # it; start_necked goes off, the pin neck (which needs the fork's floor) stays off
    p = _plan(("sig", 0.2), ("pwr", 0.458))
    p.min_width = 0.0
    s = B.router_settings(p, dict(B.DEFAULT_OPTS))
    assert s["autorouter.start_necked"] == "false" and s["automatic_neckdown"] == "false"
