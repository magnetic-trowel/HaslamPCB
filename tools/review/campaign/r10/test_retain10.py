# SPDX-License-Identifier: GPL-3.0-or-later
"""No CAD, model or per-case score is necessary for aggregation tests."""
import pytest
from retain10 import grade, public


def test_aggregation_keeps_choices_and_coverage_separate():
    labels=["base","a","b","c"]
    choices={"example":dict(menu=labels,primary="base",automatic="a",shortlist=["a","b","c"],
                            retained=labels,frontier=labels)}
    report=dict(cases={"example":dict(
        arms={"trial":dict(offers=labels,choice="base")},
        comparisons={"trial-vs-reference":dict(available={
            "loss":["a","c"],"transfer/one":["base","b"],"transfer/two":["c"]})})},
        totals={"trial-vs-reference":{"opportunity_loss":dict(available=1,taken=0),
                                      "opportunity_transfer":dict(available=2,taken=1)}})
    # Use the same alphabetical label order as a checked menu.
    choices["example"]["menu"]=sorted(labels)
    v=public(grade(choices,report,"trial","reference"))
    assert "cases" not in v and v["starts"]==1
    assert v["totals"]["transfer"]["primary"]==1
    assert v["totals"]["transfer"]["first_two"]==1
    assert v["totals"]["transfer"]["first_three"]==2
    assert v["totals"]["loss"]["automatic"]==1
    report["totals"]["trial-vs-reference"]["opportunity_loss"]["taken"]=1
    with pytest.raises(ValueError,match="independent totals"):
        grade(choices,report,"trial","reference")
    report["cases"]["example"]["comparisons"]["trial-vs-reference"]["available"]["loss"]=["nonexistent"]
    with pytest.raises(ValueError,match="unknown alternative"):
        grade(choices,report,"trial","reference")
