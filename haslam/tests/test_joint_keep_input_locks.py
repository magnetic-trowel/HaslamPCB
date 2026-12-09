# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""keep_input_locks: the routing the task input has locked stays locked through the joint loop's routes."""
from pathlib import Path

from haslam.joint import stages as S


def _stages(opts, monkeypatch, routing):
    st = S.HaslamStages.__new__(S.HaslamStages)
    st.opts = dict(opts)
    st.input = Path("/nonexistent/input.kicad_pcb")
    from haslam.route import critical_write as W
    monkeypatch.setattr(W, "routing", lambda path: routing)
    return st


ROUTING = [dict(uuid="v1", locked=True), dict(uuid="t1", locked=False), dict(uuid="v2", locked=True)]


def test_off_by_default_nothing_is_kept(monkeypatch):
    assert _stages({}, monkeypatch, ROUTING)._input_locks() == set()


def test_on_the_inputs_locked_routing_is_kept(monkeypatch):
    st = _stages({"keep_input_locks": 1}, monkeypatch, ROUTING)
    assert st._input_locks() == {"v1", "v2"}
    assert "keep_input_locks" in S.STAGE_KEYS
