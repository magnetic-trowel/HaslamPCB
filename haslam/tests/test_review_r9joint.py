# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The simultaneous allocation must be independent of JSON order."""
import json
from itertools import permutations

import pytest

from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from haslam.review.refine import project
from test_review_r9switching import specimen


def setup(tmp_path):
    board,loads = specimen(tmp_path)
    board.with_suffix(".kicad_pro").write_text(json.dumps({
        "net_settings":{"classes":[{"name":"Default","clearance":.15}]},
        "board":{"design_settings":{
        "rules":{"min_track_width":.12,"min_clearance":.15}}}}))
    s = Snapshot(board)
    report = inspect(s,loads,pitch=.5)
    def allocate(tracks):
        return project(s,report,{"geometry":{"tracks":list(tracks)}})
    return allocate


def line(net,y,width):
    return dict(net=net,layer="B.Cu",start=[1.,y],end=[10.,y],width=width)


def test_pair_budget_is_exposed_and_satisfied(tmp_path):
    allocate = setup(tmp_path)
    req = [line("P",1.,.98),line("G",2.30,1.70)]
    a = allocate(req)
    notice, = [c for c in a["changes"] if "max_sum_mm" in c]
    assert notice["max_sum_mm"] == pytest.approx(2.30)
    assert notice["requested_sum_mm"] == pytest.approx(2.68)
    assert set(notice["indices"]) == {0,1}
    assert notice["nets"] == [req[i]["net"] for i in notice["indices"]]
    result = a["alternative"]["geometry"]["tracks"]
    w1, w2 = [r["width"] for r in result]
    assert 2.29999 <= w1+w2 <= 2.30
    assert w1/w2 == pytest.approx(.98/1.70,abs=1.e-6)
    assert allocate(reversed(req))["alternative"]["geometry"]["tracks"] == result[::-1]
    assert [t["width"] for t in req] == [.98,1.70]


def test_incompatible_and_irrelevant_pairs(tmp_path):
    allocate = setup(tmp_path)
    a,b = line("P",1.,.7),line("G",1.1,.5)
    blocked = allocate([a,b])
    assert not blocked["alternative"]
    assert "reroute" in blocked["changes"][0]["reason"]
    for other in (dict(b,net="P"),dict(b,layer="F.Cu")):
        assert len(allocate([a,other])["alternative"]["geometry"]["tracks"])==2


def test_three_way_gate(tmp_path):
    allocate = setup(tmp_path)
    req = [line("P",1.,.98),line("G",2.3,1.70),line("S",3.,1.2)]
    outcomes = set()
    for batch in permutations(req):
        a = allocate(batch)
        out = {r["net"]:r["width"] for r in a["alternative"]["geometry"]["tracks"]}
        assert out["P"]+out["G"] <= 2.30
        assert out["G"]+out["S"] <= 1.10
        assert min(out.values())>=.12
        outcomes.add(tuple(sorted(out.items())))
    assert len(outcomes)==1
