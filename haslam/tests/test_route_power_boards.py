# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""bridge power_boards: start_necked off and the pin neck only on boards with a class whose current needs more
copper than the neck width (constraints.current_classes)."""
from haslam.route import bridge as B
from haslam.route import constraints as C
from haslam.route.constraints import Plan, RoutingClass


def _plan(*classes, need=None, neck=0.127, min_width=0.127):
    p = Plan(copper=["F.Cu", "B.Cu"])
    p.min_width = min_width
    p.neck_width = neck
    p.classes = {n: RoutingClass(n, [n + "_net"], n, {"F.Cu": w, "B.Cu": w}, (0.6, 0.3)) for n, w in classes}
    p.current_classes = C.current_classes(p, need or {})
    return p


def test_a_class_whose_need_exceeds_the_neck_gets_the_power_policy():
    p = _plan(("sig", 0.25), ("pwr", 0.8), need={"pwr_net": 0.5})
    assert p.current_classes == ["pwr"]
    s = B.router_settings(p, {"power_boards": True})
    assert s["autorouter.start_necked"] == "false" and s["automatic_neckdown"] == "true"


def test_a_wide_class_whose_current_the_neck_carries_routes_as_before():
    # the class width alone says nothing: the neck carries this current
    p = _plan(("sig", 0.25), ("pwr", 0.8), need={"pwr_net": 0.1})
    assert p.current_classes == []
    assert B.router_settings(p, {"power_boards": True}) == B.router_settings(p, {})


def test_no_neck_width_no_policy():
    p = _plan(("sig", 0.25), ("pwr", 0.8), need={"pwr_net": 0.5}, neck=None)
    assert p.current_classes == []


def test_the_policy_is_on_by_default_and_off_with_zero():
    assert B.DEFAULT_OPTS["power_boards"] is True
    p = _plan(("sig", 0.25), ("pwr", 0.8), need={"pwr_net": 0.5})
    assert B.router_settings(p, dict(B.DEFAULT_OPTS))["autorouter.start_necked"] == "false"
    for off in (0, "0", False):
        assert "autorouter.start_necked" not in B.router_settings(p, dict(B.DEFAULT_OPTS, power_boards=off))


def test_a_board_without_a_minimum_width_still_starts_its_current_class_at_class_width():
    # KiCad's min track width 0: the neck is the narrowest class width, and the class still fails into it;
    # start_necked goes off, the pin neck (which needs the fork's floor) stays off
    p = _plan(("sig", 0.2), ("pwr", 0.458), need={"pwr_net": 0.3}, neck=0.2, min_width=0.0)
    s = B.router_settings(p, dict(B.DEFAULT_OPTS))
    assert s["autorouter.start_necked"] == "false" and s["automatic_neckdown"] == "false"
