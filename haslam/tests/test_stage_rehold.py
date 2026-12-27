# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A subset hold must keep the moves that freed the surviving module."""
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from haslam.joint import stages
from haslam.stage import integrate


def board(x, routes, pinned=False):
    return NS(footprints=[NS(uuid="cap", x=x, y=1, rot=90, side="front", locked=pinned)],
              tracks=[NS(uuid=u, locked=True) for u in routes], vias=[])


@ pytest.mark.parametrize("fault", [None, "locked", "missing", "duplicate", "pose", "fixed", "skipped"])
def test_partial_rehold_uses_actual_poses_and_preserves_route(tmp_path, monkeypatch, fault):
    st = stages.HaslamStages.__new__(stages.HaslamStages)
    st.opts = {}
    placed, replaced, held = [tmp_path / (stem + ".kicad_pcb") for stem in ("initial", "new", "out")]
    boards = {placed: board(1, ["fixed"], fault == "locked"),
              replaced: board(2, ["fixed", "good", "rejected"])}
    st._load = boards.__getitem__
    monkeypatch.setattr(stages, "_require_check_room", lambda: None)
    modules = [("good.json", {"source": {"cell": "A"}})]

    def write(src, dst, poses):
        assert src == placed and poses == {"cap": (2, 1, 90, "front")}
        boards[dst] = board(2, ["fixed"])

    def hold(src, dst, keep, **kwargs):
        assert keep == modules
        if src == placed:
            Path(dst).write_text("fallback")
            return {"held": []}
        assert [t.uuid for t in boards[src].tracks] == ["fixed"]
        routes = ["fixed", "good"]
        if fault == "missing":
            routes.remove("fixed")
        if fault == "duplicate":
            routes.append("good")
        boards[dst] = board(3 if fault == "pose" else 2, routes)
        if fault == "fixed":
            boards[dst].tracks[0].locked = False
        Path(dst).write_text("new")
        return {"held": [] if fault == "skipped" else [dict(cell="A", via_uuids=["good"])]}

    st._write_poses = write
    monkeypatch.setattr(integrate, "hold", hold)
    report = {}
    result = st._rehold(placed, replaced, held, modules, set(), {}, print, report)
    assert report["reused_placement"] == (fault is None)
    assert integrate.held_cells(result) == ({"A"} if fault is None else set())
    assert held.read_text() == ("new" if fault is None else "fallback")
    assert list(tmp_path.iterdir()) == [held]
