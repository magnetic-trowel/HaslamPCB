# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from feedback_fields14 import ALL,conclusion,rows
from test_assay14 import record


def test_same_start_requires_both_repeats():
    assert conclusion(["higher"]*4)=="higher"
    assert conclusion(["lower"]*3+["overlap"])=="intermittent"
    assert conclusion(["lower"]*3+["missing"])=="incomplete"
    assert conclusion(["lower"]*2+["higher","no pair"])=="reversal"
    with pytest.raises(ValueError):
        conclusion(["higher"]*3)


def test_missing_revisions_can_retain_the_original():
    first=record((1.,2.))
    first["fv_mm"]=[.125,.15]
    fields=first["measurements"]["paired"]["axes"]["dc_W"]
    for k in ("wall","land","overlay_wall","overlay_land"):
        fields[k]=fields["peec"]
    data=dict.fromkeys(ALL,None)
    data["capacity"]=first
    seen=list(rows("sockets",12721,data))
    stats={r["phase"]:r for label,r in seen if label=="starts" and r["axis"]=="dc_W"}
    assert stats["retained"]["same"]==4
    assert stats["revision"]["no_pair"]==4
    assert len(seen)==150
