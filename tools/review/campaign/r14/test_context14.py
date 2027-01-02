# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
import pytest
from context14 import restrict, expected


def test_matching_set_preserves_sources_and_baseline():
    d=dict(boards=dict(a=1,b=2,c=3),refill_records=dict(b=55),
           routes=dict(b=77,a=12),proposals=dict(a=1,b=2,c=3),
           loads=[1,2,3],baseline="a")
    original=deepcopy(d)
    other=restrict(d,{"b"})
    assert d==original
    assert other==dict(boards=dict(a=1,c=3),routes=dict(a=12),
             proposals=dict(a=1,c=3),loads=[1,2,3],baseline="a")
    with pytest.raises(ValueError):
        restrict(d,{"a"})
    with pytest.raises(ValueError):
        restrict(dict(d,independent={}),{"b"})


def test_signed_refusal_is_not_an_identity_failure():
    d={"holds":{"paired":{"a":["protected geometry differs from blank"],
                          "b":["opposite sign with refinement"]}}}
    assert expected(d)=={"a"}
