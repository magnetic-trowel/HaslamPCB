# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from haslam.physics.build import with_planned_heat


def test_planned_heat_takes_the_brief_confidence_in_the_part(monkeypatch):
    import haslam.excite.dc as dc
    monkeypatch.setattr(dc, "planned_part_heat", lambda board, facts: {"U1": 1.0, "U2": 1.0})
    brief = {"parts": {"a": {"ref": "U1", "confidence": 0.83}, "b": {"ref": "U2", "confidence": 0.41}},
             "structures": []}
    out = with_planned_heat(object(), brief, {"parts": {}})
    rows = {s["part"]: s for s in out["structures"]}
    assert rows["a"]["confidence"] == 0.83 and rows["b"]["confidence"] == 0.41
    assert all(s["assumed"] and "DC plan" in s["basis"] for s in rows.values())
