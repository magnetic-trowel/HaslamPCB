# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.rail_clear: which routing items a corridor rips."""
from shapely.geometry import box

from haslam.route import rail_clear as RC


def _track(uuid, net, a, b, width=0.2, layer="F.Cu"):
    return dict(kind="track", uuid=uuid, net=net, layer=layer, a=a, b=b, width=width)


def test_foreign_takes_other_nets_copper_reaching_into_the_corridor():
    geo = {"F.Cu": box(0, 0, 10, 2)}
    listing = [
        _track("in", "SIG", (1, 1), (9, 1)),                       # centreline inside
        _track("edge", "SIG", (1, 2.08), (9, 2.08), width=0.2),    # centreline outside, copper reaches in
        _track("out", "SIG", (1, 3), (9, 3)),                      # clear of it
        _track("rail", "+5V", (1, 1), (9, 1)),                     # a rail: never ripped
        _track("pre", "SIG", (1, 1), (9, 1)),                      # the input's pre-route
        _track("other_layer", "SIG", (1, 1), (9, 1), layer="B.Cu"),
        dict(kind="via", uuid="via", net="SIG", pos=(5, 2.1), size=0.6),   # vias: any layer
    ]
    got = {r["uuid"] for r in RC.foreign(listing, geo, {"+5V", "GND"}, {"pre"})}
    assert got == {"in", "edge", "via"}


def test_foreign_counts_locked_router_copper():
    geo = {"F.Cu": box(0, 0, 10, 2)}
    listing = [dict(_track("lm", "SIG", (1, 1), (9, 1)), locked=True)]
    assert [r["uuid"] for r in RC.foreign(listing, geo, set(), set())] == ["lm"]
