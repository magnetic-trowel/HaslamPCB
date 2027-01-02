# SPDX-License-Identifier: GPL-3.0-or-later
import json
from types import SimpleNamespace
import numpy as np
import pytest
from haslam.review.placement_fields import Receivers
from haslam.review.layout_search import propose
from test_review_r10layout import fixture, LOADS, LOOP


def test_mutual_orientation_distance_and_reciprocity():
    model = SimpleNamespace(net=["A","A","B","B"],pin=list("1234"))
    boxes = np.array([[-.1,-.1,.1,.1],[.9,-.1,1.1,.1],[-.1,2-.1,.1,2+.1],[.9,2-.1,1.1,2+.1]])
    def value(d,r):
        f = Receivers(model,dict(loops={"x":dict(drive=[d],receiver=[r])}))
        return f.evaluate(boxes[None],explain=True)[1]["x"]["signed_nH"][-1]
    a,b = ["A","1","2"],["B","3","4"]
    v = value(a,b)
    dist = np.hypot(2.,.1)
    exact = .2*(np.arcsinh(1/dist)-np.hypot(1,dist)+dist)
    assert v == pytest.approx(exact,rel=.002)
    assert value(b,a)==pytest.approx(v)
    assert value(a,["B","4","3"])==pytest.approx(-v)
    boxes[2:,[1,3]]+=1
    assert 0<value(a,b)<v


def test_receiver_is_used_before_routing(tmp_path):
    s=fixture(tmp_path)
    loop=dict(drive=LOOP,receiver=[["SENSE","U.4","R.1"],["G","R.2","U.2"]])
    spec=dict(fixed=["P","J"],seed=201,limit=5,route_trials=True)
    checks=dict(loops={"sense":loop},preserve_nets=["SENSE"])
    r=propose(s,spec,loads=LOADS,checks=checks)
    assert r["exit_plan"]["receiver_paths"]["sense"]["shared_nets"]==["G"]
    for item in r["alternatives"]:
        m=item["estimates"]
        assert 0<=m["chord_pickup_nH"]<=m["uncancelled_nH"]+1.e-12
    assert len({v["estimates"]["chord_pickup_nH"] for v in r["alternatives"]})>1
    assert json.loads(json.dumps(r,allow_nan=False))==r
