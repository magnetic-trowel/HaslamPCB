# SPDX-License-Identifier: GPL-3.0-or-later
from forecast14 import observe, sign, score
from test_assay14 import record

import pytest


def test_strict_or_unresolved():
    a = record((1., 2.))
    b = record((3., 4.), "b")
    from compare14 import required_models
    for v in (a,b):
        v["fv_mm"]=[.15,.18]
        methods=v["measurements"]["paired"]["axes"]["dc_W"]
        methods.update({m:dict(methods["peec"]) for m in required_models("axes","dc_W")})
    def judged():
        return {k:v for _, k, v in observe(a, b, {"opens":0}, {"opens":1})}
    assert judged()["opens"] == "lower"
    assert judged()["dc_W"] == "lower"
    assert judged()["loop_H"] == "missing"
    a["measurements"]["paired"]["probe_mm"] = [.25, .5]
    assert judged()["dc_W"] == "missing"
    a["strict"] = False
    assert judged()["dc_W"] == "no pair"
    assert judged()["opens"] == "lower"
    assert all(v == "no pair" for _,_,v in observe(a, None, {}, {}))


def test_honest_ties_and_nonfinite_inputs():
    assert score("same", "lower") == "flat"
    assert score("higher", "higher") == "agree"
    assert score("higher", "lower") == "reverse"
    assert score("missing", "lower") == "no prediction"
    for result in ("missing", "no pair", "overlap", "mixed", "same"):
        assert score("lower", result) == result
    with pytest.raises(ValueError):
        sign(float("nan"), 1.)
