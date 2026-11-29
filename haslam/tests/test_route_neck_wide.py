# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""opts neckdown_wide: the fork's autorouter.neckdown_net_classes and start_necked_exempt_classes carry the same
wide classes, and neither is sent when no class is wide enough."""
from haslam.route import bridge as B
from haslam.route.constraints import Plan, RoutingClass


def _plan():
    p = Plan(copper=["F.Cu", "B.Cu"])
    p.min_width = 0.127
    mk = lambda n, w, nets: RoutingClass(n, nets, n, {"F.Cu": w, "B.Cu": w}, (0.6, 0.3))   # noqa: E731
    p.classes = {"sig": mk("sig", 0.25, ["a"]), "pwr": mk("pwr", 0.8, ["b"]), "mid": mk("mid", 0.3, ["c"])}
    return p


def test_neckdown_wide_sends_the_wide_classes_to_both_settings():
    p = _plan()
    s = B.router_settings(p, {"neckdown": True})
    assert "autorouter.neckdown_net_classes" not in s and "autorouter.start_necked_exempt_classes" not in s
    s = B.router_settings(p, {"neckdown": True, "neckdown_wide": 1.5})
    assert s["autorouter.neckdown_net_classes"] == s["autorouter.start_necked_exempt_classes"] == "pwr"
    s = B.router_settings(p, {"neckdown": True, "neckdown_wide": 1.1})
    assert s["autorouter.neckdown_net_classes"] == s["autorouter.start_necked_exempt_classes"] == "mid,pwr"
    # no neck-down, or no class wide enough: neither setting
    for o in ({"neckdown_wide": 1.5}, {"neckdown": True, "neckdown_wide": 10}):
        s = B.router_settings(p, o)
        assert s["automatic_neckdown"] == "false"
        assert "autorouter.neckdown_net_classes" not in s and "autorouter.start_necked_exempt_classes" not in s
