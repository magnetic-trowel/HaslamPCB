# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the optional switch-node alternatives against independent geometry."""
from copy import deepcopy
import json

import pytest
import shapely as sh

from haslam.review import assist, switch_area
from haslam.review.actions import next_step
from haslam.review.dc import Snapshot
from haslam.review.stage import stage
from test_review_dc import pad,pcb
from test_review_r8assist import command
from test_review_r8distribute import PAIR
from test_review_r8reinforce import wire


def test_ideal_stripe_target():
    # A 1 by 12 stripe has R=12 squares. The full proposal triples
    # its width. The balance point has width sqrt(3), independent of I.
    extra = switch_area._target(12,24)
    assert 12+extra==pytest.approx(12*3**.5)
    width = 1+extra/12
    def distance(w):
        return (12-12/w)/(12-4)-(w-1)/(3-1)
    assert distance(width) > max(distance(w/100) for w in range(100,301))
    assert switch_area._target(12,0)==switch_area._target(0,24)==0
    assert switch_area._target(1e8,1e-7)==pytest.approx(5e-8)


def test_current_partition_and_blocked_side():
    whole = sh.box(0,-2,12,7)
    paths = [(sh.LineString([(0,y),(12,y)]),.2,i) for y,i in ((0,1.),(5,.5))]
    old = sh.union_all([sh.box(0,y-.1,12,y+.1) for y in (0,5)])
    result = switch_area._clip(whole,old,paths,13.2)
    assert result.difference(old).area==pytest.approx(13.2,abs=2e-5)
    # Equal lengths, twice the current gives twice the width.
    assert result.intersection(sh.LineString([(5,-2),(5,2)])).length==pytest.approx(1.)
    assert result.intersection(sh.LineString([(5,3),(5,7)])).length==pytest.approx(.5)
    one_side = sh.box(0,-.1,12,2)
    region = switch_area._clip(one_side,old,paths,9.6)
    assert region.bounds[1]==pytest.approx(-.1)
    assert region.bounds[3]==pytest.approx(.9)
    assert not region.difference(one_side).area
    assert switch_area._clip(one_side,old,[],3.) is None


def sample(tmp_path,capsys,lock=False):
    body = pad("A",0)+pad("B",12)+wire(0,12,1)
    body += pad("C",0,5,net="G")+pad("D",12,5,net="G")+wire(0,12,3,net="G",y=5,lock=lock)
    board=pcb(tmp_path,body)
    loads=tmp_path/"loads.json"
    loads.write_text(json.dumps(PAIR))
    checks=tmp_path/"checks.json"
    checks.write_text(json.dumps({"compact_nets":["G"]}))
    report=command(capsys,[str(board),"--loads",str(loads),"--checks",str(checks),
                           "--pitch",".5","--assist","--refine"])
    return board,report


def test_switch_edits_preserve_feed_and_stay_within_donor(tmp_path,capsys):
    path,r=sample(tmp_path,capsys)
    original=path.read_bytes()
    proposals=r["assist"]["variants"]
    def copper(t):
        return sh.union_all([sh.Polygon(p["ring"]) for p in
                  t["edit"].get("geometry",{}).get("pours",[]) if p["net"]=="G"])
    def fixed(t):
        edit=deepcopy(t["edit"])
        geom=edit["geometry"]
        geom["pours"]=[p for p in geom["pours"] if p["net"]!="G"]
        return edit
    first=proposals[0]
    full=copper(first)
    assert full.area>0 and first["kind"]=="paired"
    options=[t for t in proposals if t["kind"].startswith("switch-")]
    assert {t["kind"] for t in options}>={"switch-follow","switch-bridge"}
    source=Snapshot(path)
    for t in options:
        assert fixed(first)==fixed(t)
        assert full.buffer(2e-6).covers(copper(t)) or copper(t).is_empty
        if t["kind"]!="switch-held":
            assert 0<t["estimated_compact_added_mm2"]["G"]<first["estimated_compact_added_mm2"]["G"]
            assert t["estimated_delta_W"]["G"]<0
            assert t["estimated_drop_V"]["G"]>0
        else:
            assert copper(t).is_empty and "G" not in t["estimated_delta_W"]
        assert stage(source,r,t["id"],tmp_path/t["kind"])["variant"]==t["id"]
    assert path.read_bytes()==original
    card=next_step(r)["trial"]
    mid=card["limited_compact_additions"]
    assert mid["id"] in {x["id"] for x in options}
    assert mid["estimated_compact_added_mm2"]["G"]>0
    assert card["without_compact_additions"]["id"]!=mid["id"]
    assert not any("ring" in f for f in mid)
    options[-1]["estimated_compact_added_mm2"]["G"]=0
    with pytest.raises(ValueError,match="changed trial"):
        assist.options(r)


def test_locked_node_never_expanded(tmp_path,capsys):
    path,r=sample(tmp_path,capsys,lock=True)
    assert not any(t["kind"].startswith("switch-") for t in r["assist"]["variants"])
    assert not any(row.get("compact_additions") for row in assist.options(r)["trials"])
