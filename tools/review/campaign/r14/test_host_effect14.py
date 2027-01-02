# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from host_effect14 import envelope_identity,observations


def test_mixed_experiments():
    ref=dict(board="case",case="one",arm="human",artifact_sha="same",file_sha="same")
    d=dict(program="p",fieldplan="f",file="solver",records=[ref])
    envelope_identity([d,deepcopy(d)])
    for name in ("program","fieldplan","file"):
        with pytest.raises(ValueError):
            envelope_identity([d,dict(d,**{name:"other"})])
    for name in ("board","case","file_sha","artifact_sha"):
        with pytest.raises(ValueError):
            envelope_identity([d,dict(d,records=[dict(ref,**{name:"other"})])])


def test_different_support_or_missing_contact_evidence():
    def case(value):
        return dict(artifact_sha=str(value),strict=True,fv_mm=[.12,.15],
            measurements=dict(paired=dict(probe_mm=[.2,.3],complete=True,axes=dict(dc_W={
                name:dict(low=value,median=value,high=value,count=2)
                for name in ("peec","overlay_wall","overlay_land","land","wall")}))))
    def result(a,b):
        table=observations("sockets",12721,dict(host=a,pour=b),
                {"host":["host"],"pour":["pour"]},{},"host","pour")
        return next(r["decision"] for r in table if r["axis"]=="dc_W")
    a,b=case(1),case(2)
    assert result(a,b)=="lower"
    assert result(b,a)=="higher"
    assert result(a,dict(b,fv_mm=[.15,.121]))=="missing"
    assert result(a,dict(b,strict=False))=="no pair"
    del b["measurements"]["paired"]["axes"]["dc_W"]["land"]
    assert result(a,b)=="missing"
    b=case(2)
    b["measurements"]["paired"]["probe_mm"]=[.2,.25]
    assert result(a,b)=="missing"
