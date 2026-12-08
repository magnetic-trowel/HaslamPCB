# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""critical_write.seeded_uuids: inside a scope, the uuids written are a function of the scope's seed (KiCad orders a
saved board's items by uuid, so random ones make the read-back order of a board differ from run to run)."""
import re

from haslam.route.critical_write import is_soft, new_uuid, seeded_uuids, soft_uuid, uuid_seed


def test_seeded_uuids_repeat_per_seed_and_nest():
    with seeded_uuids(uuid_seed("a", {"k": 1, "s": {"x", "y"}})):
        a = [new_uuid() for _ in range(3)]
        with seeded_uuids("inner"):
            inner = new_uuid()
        a.append(new_uuid())
    with seeded_uuids(uuid_seed("a", {"s": {"y", "x"}, "k": 1})):   # same key: dict and set order do not matter
        b = [new_uuid() for _ in range(3)]
        with seeded_uuids("inner"):
            assert new_uuid() == inner
        b.append(new_uuid())
    assert a == b and len(set(a)) == 4
    assert all(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", u) for u in a)
    with seeded_uuids("b"):
        assert new_uuid() != a[0]
        assert is_soft(soft_uuid())
    assert new_uuid() != new_uuid()                       # outside any scope: random
