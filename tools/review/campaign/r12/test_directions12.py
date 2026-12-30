# SPDX-License-Identifier: GPL-3.0-or-later
"""The evidence ledger keeps qualified baselines, missing support and disagreement separate."""
from copy import deepcopy
import pytest

from directions12 import fold,rows,COLS
from mix12 import selected


def test_fold():
    assert fold([])==""
    assert fold(["higher","higher"])=="higher"
    assert fold(["higher","reversal"])=="mixed"
    assert fold(["unavailable","lower"])=="unavailable"
    with pytest.raises(ValueError):
        fold(["?"])


def test_restore_missing_denominator():
    example=dict(board="hall",seed=2,movable=5,complete="held",evidence="held",signs={})
    ledger=dict(starts=[example],main={"held":1},available={"held":1},directions={},
                sensitivity={"unavailable":1},scheduled=1)
    actual=list(rows("placement","a-b","nominal",ledger))
    assert len(actual)==1 and actual[0][COLS.index("dc_W")]==""
    for override in [dict(scheduled=0),dict(starts=[example,example]),dict(available={}),
                     dict(main={}),dict(directions={"dc_W":{"higher":1}})]:
        with pytest.raises(ValueError):
            list(rows("placement","a-b","nominal",dict(deepcopy(ledger),**override)))


def test_parallel_offers_reject_policy_leakage():
    a=dict(strict=True,sha="one")
    b=dict(strict=True,sha="two")
    assert selected(dict(input=a,origin=a,automatic=b,local=a))==dict(input=a,automatic=b)
    assert selected(dict(input=a,origin=dict(b,strict=False),automatic=a,local=b))==dict(input=a)
    assert selected(dict(input=a,automatic=b,critic=b,hybrid=b))==dict(input=a,automatic=b)
