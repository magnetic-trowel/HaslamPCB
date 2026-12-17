# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import dataclass
import json

from haslam.stage import builder as b


def test_proposals():
    def broken():
        yield 1
        raise ValueError("unknown contacts")
    a, c, issue, d = b.interleave([broken, lambda: [2, 3]])
    assert (a, c, d) == (1, 2, 3)
    assert issue[0] == "planning" and "contacts" in issue[-1]["failure"]


def test_record_without_mutating_retries():
    @dataclass
    class Pose:
        x: float
    edits = (("pose", ("rail",), 1., dict(proposal=Pose(1.25))),)
    assert json.loads(json.dumps(b.record_edits(edits)))[0][-1]["proposal"]["x"] == 1.25
    assert isinstance(edits[0][-1]["proposal"], Pose)
