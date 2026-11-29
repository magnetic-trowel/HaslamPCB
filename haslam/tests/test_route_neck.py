# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Neck-down settings of the Freerouting bridge (start_necked, neck_floor) and the width choice's opt guard
(obd-solar FRICTION.md #59-61: power nets routed whole at the board minimum)."""
from types import SimpleNamespace

from haslam.route import bridge, constraints


def _plan(neck=0.127, floor=0.25, minw=0.127):
    return SimpleNamespace(edge_clearance=0.3, neck_width=neck, min_width=minw, class_floor=floor,
                           pin_class={("U1", "1"): "c"})


def _opts(**kw):
    o = {**bridge.DEFAULT_OPTS, "ripup_cost_big": constraints.DEFAULTS["ripup_cost_big"],
         "ripup_big_pads": constraints.DEFAULTS["ripup_big_pads"]}
    o.update(kw)
    return o


def test_start_necked_is_off_by_default_and_can_be_restored():
    assert bridge.router_settings(_plan(), _opts())["autorouter.start_necked"] == "false"
    assert "autorouter.start_necked" not in bridge.router_settings(_plan(), _opts(start_necked=True))


def test_neck_floor_class_raises_the_neck_to_the_narrowest_class_width():
    assert bridge.router_settings(_plan(), _opts())["neck_width_um"] == "127"
    assert bridge.router_settings(_plan(), _opts(neck_floor="class"))["neck_width_um"] == "250"
    # never below the legal neck
    assert bridge.router_settings(_plan(floor=0.1), _opts(neck_floor="class"))["neck_width_um"] == "127"


def test_width_choice_ignores_a_non_positive_opt():
    strict = SimpleNamespace(min=0.127, max=None, opt=None)
    # KiCad's probe and the implicit "(diff pair)" rule give a P/N-named net without a dp width opt -1 nm
    w, mn, mx = constraints._width_choice([0.127, -1e-6, None], strict, 0.25)
    assert w == 0.25 and mn == 0.127
    w, _, _ = constraints._width_choice(None, SimpleNamespace(min=0.127, max=None, opt=-1e-6), 0.25)
    assert w == 0.25


def test_priority_wide_names_only_classes_wider_than_the_narrowest():
    from haslam.route import bridge as B
    from haslam.route.constraints import Plan, RoutingClass
    p = Plan(copper=["F.Cu", "B.Cu"])
    mk = lambda n, w, nets: RoutingClass(n, nets, n, {"F.Cu": w, "B.Cu": w}, (0.6, 0.3))   # noqa: E731
    p.classes = {"sig": mk("sig", 0.25, ["a"]), "pwr": mk("pwr", 0.8, ["b"]), "mid": mk("mid", 0.3, ["c"]),
                 "empty": mk("empty", 2.0, [])}
    assert B.priority_wide_classes(p, 0) == [] and B.priority_wide_classes(p, None) == []
    assert B.priority_wide_classes(p, 1.5) == ["pwr"]
    assert B.priority_wide_classes(p, 1.1) == ["mid", "pwr"]
    s = B.router_settings(p, {"priority_wide": 1.5})
    assert s["autorouter.priority_net_classes"] == "pwr"
    assert "autorouter.priority_net_classes" not in B.router_settings(p, {})


def test_neck_rewiden_and_steps_reach_the_fork_only_when_set():
    from haslam.route import bridge as B
    from haslam.route.constraints import Plan
    p = Plan(copper=["F.Cu", "B.Cu"])
    s = B.router_settings(p, {})
    assert "autorouter.neck_rewiden" not in s and "autorouter.neck_steps" not in s
    s = B.router_settings(p, {"neck_rewiden": 1, "neck_steps": 0.5})
    assert s["autorouter.neck_rewiden"] == "true" and s["autorouter.neck_steps"] == "0.5"
    assert "autorouter.neck_rewiden" not in B.router_settings(p, {"neck_rewiden": 0})


def test_neckdown_wide_names_the_wide_classes_only_with_neckdown_on():
    from haslam.route import bridge as B
    from haslam.route.constraints import Plan, RoutingClass
    p = Plan(copper=["F.Cu", "B.Cu"])
    p.min_width = 0.127
    mk = lambda n, w, nets: RoutingClass(n, nets, n, {"F.Cu": w, "B.Cu": w}, (0.6, 0.3))   # noqa: E731
    p.classes = {"sig": mk("sig", 0.25, ["a"]), "pwr": mk("pwr", 0.8, ["b"]), "mid": mk("mid", 0.3, ["c"])}
    # off by default: neck-down (when on) applies to every net, as before
    s = B.router_settings(p, {"neckdown": True})
    assert s["automatic_neckdown"] == "true" and "autorouter.neckdown_net_classes" not in s
    assert "autorouter.start_necked_exempt_classes" not in s
    s = B.router_settings(p, {"neckdown": True, "neckdown_wide": 1.5})
    assert s["automatic_neckdown"] == "true" and s["autorouter.neckdown_net_classes"] == "pwr"
    assert s["autorouter.start_necked_exempt_classes"] == "pwr"
    s = B.router_settings(p, {"neckdown": True, "neckdown_wide": 1.1})
    assert s["autorouter.neckdown_net_classes"] == s["autorouter.start_necked_exempt_classes"] == "mid,pwr"
    # no neck-down: nothing to restrict
    s = B.router_settings(p, {"neckdown_wide": 1.5})
    assert s["automatic_neckdown"] == "false" and "autorouter.neckdown_net_classes" not in s
    assert "autorouter.start_necked_exempt_classes" not in s
    # no class wide enough: no net necks (an empty list would mean every net to the fork)
    s = B.router_settings(p, {"neckdown": True, "neckdown_wide": 10})
    assert s["automatic_neckdown"] == "false" and "autorouter.neckdown_net_classes" not in s
    assert "autorouter.start_necked_exempt_classes" not in s
