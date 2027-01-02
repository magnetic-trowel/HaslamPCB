# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest
from show_chime14 import check,shared_midpoint


def test_signed_support_and_aliases():
    docs={k:dict(seed=4,strict=k!="original") for k in ("a","b","original")}
    roles={"a":{"p","q"},"b":{"r"}}
    def record(k):
        return dict(job=k,seed="4",arms="|".join(roles[k]),
                    pitches_mm="[0.1,0.2]",loss_low_W="1",loss_high_W="2",
                    drop_low_V="0",drop_high_V="1",sense_low_V="2",sense_high_V="3")
    data=[record("a"),record("b")]
    assert check(docs,roles,data)[1]==(.1,.2)
    with pytest.raises(ValueError):
        check(docs,roles,data[:1])
    for field,bad in (("arms","p"),("seed","5"),("loss_low_W","nan"),
                      ("pitches_mm","[0.1,0.3]"),("drop_low_V","3")):
        copy=deepcopy(data)
        copy[0][field]=bad
        with pytest.raises(ValueError):
            check(docs,roles,copy)


def test_only_paired_midpoint_can_change_interval():
    start={"a":1,"b":1,"c":2,"d":2,"e":3}
    assert shared_midpoint(start,{"a","c","d"})=={"c","d"}
    assert shared_midpoint(start,{"a","c","e"})==set()
    with pytest.raises(ValueError):
        shared_midpoint(start,{"a","b","x"})
