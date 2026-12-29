# SPDX-License-Identifier: GPL-3.0-or-later
"""Cross-check branch current attribution without a routing or a field library."""
import itertools
import math
import random

import pytest
import shapely as sh

from haslam.board.model import NetClass, Zone
from haslam.review.dc import Snapshot
from haslam.review.layout_search import propose
from haslam.review.layout_tree import feeder_tree
from test_review_dc import pad, pcb
from test_review_r10layout import FRAME


def _reference(nodes, width):
    # Independent Kruskal construction, using explicit partitions. Sum the
    # injections on either side of each cut rather than accumulating a flow.
    coords = {n:(x,y) for n,x,y,_ in nodes}
    currents = {n:v for n,_,_,v in nodes}
    def length(a,b):
        u,v = sorted(abs(x-y) for x,y in zip(coords[a],coords[b]))
        return v+(math.sqrt(2.)-1.)*u
    links = {k:set() for k in coords}
    def component(a, skip):
        found = {a,skip}
        todo = [a]
        for key in todo:
            extra = links[key]-found
            found.update(extra)
            todo.extend(extra)
        return todo
    selected = []
    for d,a,b in sorted((length(a,b),a,b) for a,b in itertools.combinations(sorted(coords),2)):
        if b not in component(a,None):
            selected.append((d,a,b))
            links[a].add(b)
            links[b].add(a)
    return sum(d*sum(currents[n] for n in component(a,b))**2/width for d,a,b in selected)


def test_compares_with_independent_trees_and_balanced_terminal_currents():
    rng = random.Random(707)
    for size in range(2,16):
        for _ in range(8):
            loads = [rng.randrange(-4,5) for i in range(size-1)]
            loads.append(-sum(loads))
            nodes = [(str(i),rng.randrange(6),rng.randrange(6),v) for i,v in enumerate(loads)]
            rng.shuffle(nodes)
            answer = feeder_tree(nodes,.43)
            assert answer["weighted_squares_A2"]==pytest.approx(_reference(nodes,.43))
            assert answer==feeder_tree(list(reversed(nodes)),.43)
            injection = {n:0 for n,*_ in nodes}
            for branch in answer["branches"]:
                injection[branch["source"]] += branch["current_A"]
                injection[branch["sink"]] -= branch["current_A"]
            assert injection=={n:i for n,_,_,i in nodes}


def test_dc_scaling_width_and_unexcited_tap():
    nodes = [("A",0,0,1),("B",3,2,0),("C",6,0,-1)]
    answer = feeder_tree(nodes,.5)
    assert answer["weighted_squares_A2"]==pytest.approx(4*(1+2*math.sqrt(2)))
    assert [t["current_A"] for t in answer["branches"]]==[1,1]
    reverse = [(n,x,y,-2*v) for n,x,y,v in nodes]
    assert feeder_tree(reverse,1)["weighted_squares_A2"]==2*answer["weighted_squares_A2"]
    assert feeder_tree(nodes,0) is None
    assert feeder_tree(nodes[:-1],.5) is None
    assert feeder_tree(nodes+[nodes[1]],.5) is None


def test_layout_proxy_omits_planes_and_does_not_select_a_winner(tmp_path):
    s = Snapshot(pcb(tmp_path,FRAME+pad("J",-8)+pad("U",7)+pad("X",0,3)))
    s.board.rules.netclasses["Default"] = NetClass("Default",clearance=.15,track_width=.25)
    spec = dict(fixed=["J","U"],requested={"X":[0,3,0]})
    loads = {"V":{"J.1":1,"U.1":-1}}
    plan = propose(s,spec,loads=loads)
    row = plan["alternatives"][0]
    assert row["kind"]=="exact"
    cost = row["estimates"]["trace_tree_A2_squares"]
    assert cost==pytest.approx((15+6*(math.sqrt(2)-1))/.25)
    assert row["routing"]["trace_tree"]["largest"]["net"]=="V"
    assert "trace_tree_A2_squares" in plan["frontier_axes"]
    s.board.zones.append(Zone("z","","V",["B.Cu"],sh.box(-9,-4,9,4)))
    plan = propose(s,spec,loads=loads)
    row = plan["alternatives"][0]
    assert row["estimates"]["trace_tree_A2_squares"] is None
    assert "trace_tree" not in row["routing"]
    assert "trace_tree_A2_squares" not in plan["frontier_axes"]
