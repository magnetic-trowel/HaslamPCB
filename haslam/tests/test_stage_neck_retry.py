# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Retry obligations of a rejected neck profile (`neck_profile.attach_retry`, `check_retry`)."""
import pytest

from haslam.stage.neck_profile import attach_retry, check_retry


def test_retry_contract():
    old = dict(phase_stress=dict(results=[]), output_stress=dict(results=[]),
               dc_screen=dict(results=[dict(net=k, state="nominal", loss_W=.1, drop_mV=1,
                                            rise_K=1) for k in ("drive", "return")]))
    move = ("neck", ("drive",), 4, {"margin_mm": .1})
    record = {}
    attach_retry(record, old, move, [dict(net="return")], move)
    assert record["obligations"] == ["drive", "return"]
    assert record["retry_profile"][3]["recheck_paths"] == record["affected_paths"]
    assert "recheck_paths" not in move[3]
    with pytest.raises(ValueError):
        check_retry(record, old, dict(old, dc_screen=dict(results=[])))
    assert record["obligations"]
    check_retry(record, old, old)
    assert not record["obligations"]


def test_unpriced_neighbor_stays_pending():
    old = {k: dict(results=[]) for k in ("phase_stress", "output_stress", "dc_screen")}
    record = {}
    attach_retry(record, old, ("neck", ("a",), 2, {}), [dict(net="b")], None)
    with pytest.raises(ValueError, match="unpriced"):
        check_retry(record, old, old)


@pytest.mark.parametrize("field", ["loss_W", "drop_mV", "rise_K"])
def test_retry_cannot_hide_regression(field):
    from copy import deepcopy

    parent = dict(phase_stress=dict(results=[]), output_stress=dict(results=[]),
                  dc_screen=dict(results=[dict(net=k, state="nominal", loss_W=.1, drop_mV=1,
                                               rise_K=1) for k in ("a", "b")]))
    record = {}
    attach_retry(record, parent, ("neck", ("a",), 2, {}), [dict(net="b")], None)
    trial = deepcopy(parent)
    trial["dc_screen"]["results"][0][field] *= .5
    trial["dc_screen"]["results"][1][field] *= 1.001
    with pytest.raises(ValueError, match="regression"):
        check_retry(record, parent, trial)
    assert record["obligations"] == ["a", "b"]
