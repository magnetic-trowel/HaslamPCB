# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""power_copper.track_content_key: the widening order among equally valued tracks follows the copper, not the uuids
an import draws afresh (identical runs widened differently: mylife rgb +12V, 978.40 vs 978.11 mm)."""
import random

from haslam.board.model import Track
from haslam.route.power_copper import track_content_key


def _tracks(uuids):
    geo = [("GND", "F.Cu", 0.25, (0.0, 0.0), (5.0, 0.0)), ("GND", "F.Cu", 0.25, (5.0, 0.0), (5.0, 3.0)),
           ("GND", "B.Cu", 0.25, (1.0, 1.0), (2.0, 1.0)), ("+12V", "F.Cu", 0.4, (3.0, 3.0), (0.0, 3.0))]
    return [Track(uuid=u, net=n, layer=l, width=w, start=a, end=b) for u, (n, l, w, a, b) in zip(uuids, geo)]


def test_the_order_does_not_depend_on_the_uuids():
    rng = random.Random(1)
    orders = set()
    for _ in range(20):
        uu = [f"{rng.getrandbits(64):016x}" for _ in range(4)]
        orders.add(tuple((t.net, t.layer, t.start, t.end) for t in sorted(_tracks(uu), key=track_content_key)))
    assert len(orders) == 1


def test_a_track_and_its_reverse_sort_alike():
    a = Track(uuid="1", net="N", layer="F.Cu", width=0.2, start=(0.0, 0.0), end=(1.0, 0.0))
    b = Track(uuid="2", net="N", layer="F.Cu", width=0.2, start=(1.0, 0.0), end=(0.0, 0.0))
    assert track_content_key(a) == track_content_key(b)
