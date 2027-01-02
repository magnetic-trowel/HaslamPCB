# SPDX-License-Identifier: GPL-3.0-or-later
from accuracy14 import analyze,agreement,metric,summarize
import pytest


def test_do_not_count_abstentions_as_agreement():
    r=summarize(["held","missing","agree","agree","opposite","models differ","screen only"],[
        {"abs_error":"2","error_pct":"","includes_zero":"True"},
        {"abs_error":"2","error_pct":"45","includes_zero":"False"},
        {"abs_error":"","error_pct":"","includes_zero":"False"}])
    assert (r["pairs"],r["sign_tests"],r["agree"],r["opposite"])==(7,3,2,1)
    assert (r["drawings"],r["readable"],r["relative_n"],r["mid_abs_pct"])==(3,2,1,45)
    assert r["ref_zero_in_interval"]==1
    with pytest.raises(ValueError):
        summarize(["unknown"],[])


def test_no_benefit_from_easier_coverage():
    good={"eligible":"4","screen":"screen_only","comparable":"True"}
    held={**good,"screen":"held","comparable":"False"}
    shared=agreement({"a":good,"b":good},{"a":good,"b":held})
    assert shared=={"a"}
    d={(k,"dc_W","1","2"):dict(observed=v) for k,v in (("a","opposite"),("b","agree"))}
    rows=list(analyze("client",{"a":good,"b":good},d,{},shared))
    assert all(r["opposite"]==1 and r["agree"]==0 and r["pairs"]==1 for r in rows)
    with pytest.raises(ValueError):
        agreement({"a":good},{"a":dict(good,eligible="2")})
    assert metric("victim_F/+5V/CLK")=="victim_F"
