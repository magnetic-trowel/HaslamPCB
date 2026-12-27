# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A generated offer's old operating point must not inject into a new host."""
import math
from types import SimpleNamespace

import pytest

from haslam.board.model import Footprint, Pad
from haslam.excite import beliefs
from haslam.physics import feeds
from haslam.stage import integrate


def test_host_refresh_replaces_generated_pin_set(monkeypatch):
    current = {"Q1.3": .75, "Q2.1": .65, "L1.1": -1.4}
    old = {"U1.8": 1.4, "L1.1": -1.4}
    mods = [("old", dict(source={"engine": "M19m"}, feeds=old)),
            ("new", dict(feeds_source="derived", feeds=old))]
    monkeypatch.setattr(beliefs, "board_facts", lambda *_: {"load": 1.4})
    monkeypatch.setattr(feeds, "pad_currents", lambda b, facts: current.copy() if facts["load"] == 1.4 else {})
    assert integrate.stage_feeds(mods) == {}
    assert integrate.feed_currents(None, "host", mods) == current
    # With no plan, the old U1 map still cannot serve as a present-day load.
    monkeypatch.setattr(feeds, "pad_currents", lambda *_: {})
    assert integrate.feed_currents(None, "host", mods) == {}


def test_preserve_legacy_user_feeds_and_explicit_zero(monkeypatch):
    monkeypatch.setattr(beliefs, "board_facts", lambda *_: None)
    monkeypatch.setattr(feeds, "pad_currents", lambda *_: {"J1.1": 2., "J2.2": 1., "J3.1": -3.})
    mods = [("legacy", dict(feeds={"J1.1": 3.})),
            ("declared", dict(source={"engine": "M19m"}, feeds_source="explicit", feeds={"J2.2": 0.})),
            ("next", dict(source={"engine": "M19m"}, feeds={"J1.1": 5.}))]
    assert integrate.feed_currents(None, "host", mods) == {"J1.1": 3., "J2.2": 0., "J3.1": -3.}


def part(*contacts):
    pads = [Pad(num, net, "smd", "rect", (1, 1), x, 0, 0, 10+x, 0) for num, net, x in contacts]
    fp = Footprint("U1", "", "", "u", 10, 0, 0, "F", False, pads=pads)
    return SimpleNamespace(footprints=[fp])


def test_repeated_pin_one_current_and_union_of_physical_contacts():
    b = part(("1", "P", 0), ("1", "P", 0), ("1", "P", .5), ("1", "P", 2), ("2", "P", 4))
    inj = {"U1.1": 2., "U1.2": -1.}
    ref, pins, x, y, amp, radius = feeds.by_net(b, inj)["P"][0]
    assert (ref, pins, amp) == ("U1", ["1", "2"], 1.)
    assert x == pytest.approx(10 + (.25*1.5 + 2 + 4)/3.5)
    assert y == pytest.approx(0)
    assert math.pi * radius**2 == pytest.approx(3.5)
    assert feeds.by_net(b, inj, skip={"u"}) == {}


def test_conflicting_pin_nets_cannot_consume_one_current_twice():
    b = part(("1", "P", 0), ("1", "G", 2))
    with pytest.raises(ValueError, match="ambiguous feed pin U1.1"):
        feeds.by_net(b, {"U1.1": 1.})
