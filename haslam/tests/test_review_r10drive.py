# SPDX-License-Identifier: GPL-3.0-or-later
"""Unresolved signed transfer cannot certify a winner or erase drive heating."""
from copy import deepcopy

import pytest

from haslam.review import switching, trade
from haslam.review.dc import Snapshot
from test_review_r9switching import specimen,stimulus


def test_drive_only_probe_ignores_receiver_sign_but_still_blocks_decision(tmp_path):
    path,loads=specimen(tmp_path)
    snapshot=Snapshot(path)
    settings=stimulus()
    report=trade.measure(snapshot,loads,settings,.5)
    reference=trade.record(report)
    assert not reference["issues"]
    loop=report["checks"]["loops"]["bypass"]
    loop["mutual_nH"]=-.1
    fine=loop["refinement"]
    fine.update(mutual_nH=.1,sign_reversal=["mutual_nH"])

    def update():
        report["checks"]["switching"]=switching.analyze(
            snapshot,settings["switching"],["S"],report["checks"]["loops"],True)
        return trade.record(report)

    row=update()
    assert row["issues"]==["coupling polarity reversed on bypass"]
    assert switching.brief(report)["S"]["receiver_polarity_unresolved"]==["bypass"]
    result=trade.rank({"test":row,"duplicate":deepcopy(row)},"test")
    assert not result["frontier"] and result["recommended"] is None
    data=trade.ranges(result)["choices"]["test"]
    assert data["unresolved_signed"]["mutual_nH/bypass"]==[-.1,.1]
    for axis in ("layout_W","pulse_W/S","charge_W/S","drive_area_mm2/bypass","drive_resistance_ohm/bypass"):
        assert axis in data["diagnostic_only"]
        assert row["samples"][axis]==pytest.approx(reference["samples"][axis])
    fine["same_mesh"]=True
    failed=update()
    assert "unresolved switching pair on S" in failed["issues"]
    assert "layout_W" not in failed["samples"]
    assert "drive_area_mm2/bypass" not in failed["samples"]
    assert "diagnostic_only" not in trade.ranges(trade.rank({"test":failed},"test"))["choices"]["test"]
