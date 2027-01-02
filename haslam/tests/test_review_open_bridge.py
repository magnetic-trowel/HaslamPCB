# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import pytest
import shapely as sh

from haslam.review.open_bridge import candidates,endpoints,redundant,shortest


def test_visibility_detour():
    free=sh.box(0,0,10,10)-sh.box(4,4,6,6)
    path=shortest((1,5),(9,5),free)
    assert len(path)==4 and free.covers(sh.LineString(path))
    assert shortest((1,5),(9,5),free-sh.box(4,0,6,10)) is None


def test_redundancy_requires_intact_branches():
    t=NS(uuid="T",start=(0,0),end=(2,0))
    pieces={"T":sh.box(-.1,-.1,2.1,.1),"a":sh.box(-.2,-.2,.2,.2),"b":sh.box(1.8,-.2,2.2,.2)}
    assert not redundant(t,pieces)
    pieces["other"]=sh.LineString([(0,0),(1,-1),(2,0)]).buffer(.15)
    assert redundant(t,pieces)
    pieces["c"]=sh.box(.9,0,1.1,1)
    assert not redundant(t,pieces)


def test_open_requires_matching_location():
    pad=NS(uuid="pad",net="A",number="1")
    track=NS(uuid="line",net="A",layer="F.Cu",start=(3.,2.),end=(4.,2.),width=.2)
    s=NS(board=NS(footprints=[NS(pads=[pad],ref="J")],tracks=[track],rules=NS(track_min=.1)),
         pads={"A":[("J.1",sh.box(0,1,2,3),["F.Cu"])]})
    items=[dict(uuid="line",pos=dict(x=3.,y=2.)),dict(uuid="pad",pos=dict(x=1.,y=2.))]
    report=dict(coordinate_units="mm",unconnected_items=[dict(items=items)])
    assert endpoints(s,report)==((1.,2.),(3.,2.),track)
    items[1]["pos"]["x"]=3.
    assert endpoints(s,report) is None
    with pytest.raises(ValueError):
        endpoints(s,dict(report,coordinate_units="in"))


def test_release_only_when_enabled_and_redundant():
    rules=NS(clearance=.1,netclasses={},edge_clearance=.1,hole_clearance=.1)
    blocker=NS(uuid="block",net="B",layer="F.Cu",width=.2,mid=None,locked=False,start=(5.,0.),end=(5.,10.))
    board=NS(rules=rules,nets={},outline=[sh.box(0,0,10,10)],tracks=[blocker],vias=[],keepouts=[])
    pieces=[("a",sh.box(4.9,-.1,5.1,.5),["F.Cu"]),("b",sh.box(4.9,9.5,5.1,10.1),["F.Cu"])]
    s=NS(board=board,pads={"B":pieces},_holes=[])
    t=NS(net="A",layer="F.Cu",width=.2)
    def route(enabled):
        return list(candidates(s,(4.,5.),(6.,5.),t,enabled))
    assert not route(True)
    # Complete a separate copper loop outside the local search window.
    pieces.append(("c",sh.LineString([(5.,.4),(1.,.4),(1.,9.6),(5.,9.6)]).buffer(.05),["F.Cu"]))
    assert not route(False)
    assert route(True)==[([(4.,5.),(6.,5.)],blocker)]
    blocker.locked=True
    assert not route(True)


def test_detour_requires_permission_and_intact_contacts():
    rules=NS(clearance=.1,netclasses={},edge_clearance=.1,hole_clearance=.1,track_min=.1)
    blocker=NS(uuid="side",net="B",layer="F.Cu",width=.2,mid=None,locked=False,start=(5.,1.),end=(5.,9.))
    board=NS(rules=rules,nets={},outline=[sh.box(0,0,10,10)],tracks=[blocker],vias=[],keepouts=[])
    lands=[("a",sh.box(4.9,.9,5.1,1.1),["F.Cu"]),("b",sh.box(4.9,8.9,5.1,9.1),["F.Cu"])]
    s=NS(board=board,pads={"B":lands},_holes=[])
    track=NS(net="A",layer="F.Cu",width=.2)
    def route(*names):
        return list(candidates(s,(4.,5.),(6.,5.),track,False,detour=names))
    assert not route() and not route("A")
    (bridge,(old,new)),=route("B")
    assert old is blocker and new[0]==old.start and new[-1]==old.end
    assert sh.LineString(bridge).distance(sh.LineString(new))>=.3
    blocker.locked=True
    assert not route("B")
    blocker.locked=False
    lands.append(("tap",sh.box(4.9,6.,5.1,6.4),["F.Cu"]))
    assert not route("B")
