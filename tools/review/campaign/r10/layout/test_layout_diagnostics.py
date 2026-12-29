# SPDX-License-Identifier: GPL-3.0-or-later
"""Missing or ambiguous physical evidence cannot turn into a directional win."""
import json

import pytest

from diagnostics import audit, compare, signals


def bounded(a,b):
    return dict(low=a, high=b)


def test_every_grid_and_contact_model_must_agree():
    x = {"land":bounded(1,2),"wall":bounded(4,5)}
    y = {"land":bounded(3,4),"wall":bounded(6,7)}
    assert compare(x,y)=="lower"
    assert compare(y,x)=="higher"
    assert compare(x,dict(y,wall=bounded(1,2)))=="overlap"
    assert compare(x,dict(y,wall=bounded(5,7)))=="overlap"
    assert compare(x,{"land":bounded(3,4)})=="unavailable"


def forecast():
    rows = [dict(id=n,kind=n,estimates=dict(weighted_feed_mm=d,trace_tree_A2_squares=t))
            for n,d,t in (("joint",3.,1.),("aligned",1.,3.),("guided",2.,2.))]
    return signals({"alternatives":rows})


def test_menu_with_unknown_fit_keeps_only_verified_choices(tmp_path):
    predicted = forecast()
    assert predicted["paired"]["fit|guided"]=={"direct":1,"tree":-1,"both":0}
    first,second = tmp_path/"first",tmp_path/"second"
    first.write_text(json.dumps(dict(predictions={"case":dict(predicted,board="a",seed=0)})))
    rows = [dict(board="a",seed=0,arm=name,id=name,strict=True,submitted_sha256=name,
                 axes=dict(dc_W=dict(wall=bounded(i,i+.5))),chosen=True)
            for i,name in enumerate(("aligned","guided"))]
    second.write_text(json.dumps({"candidates":rows}))
    answer = audit(first,second)
    assert answer["directions"]["dc_W"]["direct"]=={"not_qualified":2,"agree":1}
    for row in answer["trials"]:
        assert row["before_routing"]=="fit" and not row["qualified"]
        assert row["comparisons"]["dc_W"]=="retained"
    # The very same fit is offered in two menus. Evidence must be identical.
    rows.extend(dict(r,id="fit",chosen=False) for r in rows[:2])
    second.write_text(json.dumps({"candidates":rows}))
    with pytest.raises(ValueError,match="inconsistent"):
        audit(first,second)
