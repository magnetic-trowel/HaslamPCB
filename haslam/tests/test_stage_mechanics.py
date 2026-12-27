# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Regression checks for host-bound switching placement."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
import shapely as sh

from haslam.joint.cli import default_argv
from haslam.stage import integrate,mechanics,pathways,switching


def part(ref,x,y,side="F",size=1):
    return NS(ref=ref,uuid=ref,side=side,x=x,y=y,rot=0,flags=[],lib_id="IC",value="",
              pads=[NS(net="S",x=x,y=y)],courtyard=[],courtyard_back=[],locked=True,
              body=[sh.box(-size,-size,size,size)])


def test_connectors_body_access_and_pose():
    j=part("J",3,7,size=2)
    j.lib_id="Connector_Horizontal"
    p=part("R",4,7)
    board=NS(footprints=[p,j],outline=[sh.box(0,0,30,15)])
    fixed={"J":NS(**vars(j))}
    assert mechanics.inspect(board,fixed)["overlap"][0]["kind"]==["body","body"]
    p.side="B"
    assert mechanics.inspect(board,fixed)["clear"]
    p.x,p.side=.75,"F"
    assert mechanics.inspect(board,fixed)["overlap"][0]["kind"][0]=="access"
    p.x=12
    j.rot=90
    assert mechanics.inspect(board,fixed)["moved"]==["J"]
    j.lib_id="Connector_Vertical"
    assert mechanics.access(j,board.outline[0].bounds) is None


def test_attached_keepout_moves_with_part():
    k=NS(footprint="L",outline=sh.box(2,-.2,4,.2),tracks=True,vias=True,layers=["F.Cu"])
    original=NS(footprints=[part("L",0,0)],keepouts=[k])
    moved=part("L",10,10)
    moved.rot=90
    t=NS(layer="F.Cu",start=(9,7),end=(11,7),width=.2)
    local=NS(footprints=[moved],tracks=[t],vias=[])
    with pytest.raises(ValueError,match="track"):
        switching.check_attached(original,local)
    t.layer="B.Cu"
    switching.check_attached(original,local)
    local.vias=[NS(x=10,y=7,size=.6)]
    with pytest.raises(ValueError,match="via"):
        switching.check_attached(original,local)


def test_congestion_predictions_against_line_intersection():
    links=[(0,5,10,5),(3,10,3,1),(8,9,0,0)]
    pts=np.array([[4.,5.],[3.,2.],[11.,12.]])
    expected=[sum(sh.box(x-1,y-1,x+1,y+1).intersection(
        sh.LineString([(a,b),(c,d)])).length for a,b,c,d in links) for x,y in pts]
    np.testing.assert_allclose(pathways.blocked_length(pts,(-1,-1,1,1),links),expected)


def test_control_does_not_reenter_specialist():
    argv=["run","in","out","--set","stages.stage_modules=offers",
          "--set=place.power_pull=i2r","--set=stages.stage_rank=score","--set","place.foo=1"]
    got=default_argv(argv,"out","alt","rep","wd")
    assert got[:5]==["run","in","alt","--set","place.foo=1"]
    assert len(got)==10


def test_complexity_is_a_tradeoff():
    m=dict(source={"engine":"M19m"},objectives=["watts"],values=[.01],
           vias=[{}],tracks=[dict(a=(0,0),b=(3,4))])
    v=integrate.variant_vector(m)
    assert v["trace_mm"]==5 and v["via_count"]==1
    w=dict(v,via_count=0,trace_mm=4)
    worse=dict(v,trace_mm=6)
    lower=dict(v,**{"W.stage":.001})
    front=integrate.non_dominated([dict(obj=a) for a in (v,w,worse,lower)])
    assert [r["obj"] for r in front]==[w,lower]


def test_transported_grid_mask_is_layer_specific():
    from haslam.stage.redistribute import Negotiated
    planner=object.__new__(Negotiated)
    planner.voids=()
    rule=NS(tracks=True,vias=True,layers=["F.Cu"])
    planner.areas=[(rule,sh.box(1.,1.,1.5,1.5),.2,.6)]
    planner.board=NS(stackup=NS(copper=['F.Cu','B.Cu']))
    grid=np.zeros((2,30,30),dtype=int)
    vias=np.zeros((30,30),dtype=int)
    planner.exclude(grid,vias,.1)
    assert grid[0,12,12]==vias[12,12]==-1
    assert grid[1,12,12]==grid[0,25,25]==vias[25,25]==0


def test_corridors_use_only_locked_terminals_of_other_nets():
    a,b,c,d=part("J1",2,6),part("J2",12,8),part("R",5,6),part("J3",10,4)
    c.locked=False
    d.pads[0].net="GND"
    assert pathways.corridors(NS(footprints=[a,b,c,d]),{"GND"})==[(12,8,2,6)]


def test_reference_requires_single_return(monkeypatch):
    a,b=part("J1",1,1),part("J2",3,3)
    a.pads[0].net,b.pads[0].net="GND","/secondary/GND"
    board=NS(footprints=[a,b],stackup=NS(copper=["F.Cu","B.Cu"]),zones=[],tracks=[],vias=[],
             outline=[sh.box(0,0,10,10)],rules=None)
    monkeypatch.setattr(mechanics,"load",lambda p:board)
    with pytest.raises(ValueError,match="unambiguous"):
        mechanics.reference_plane("unused")
    from haslam.stage import copper
    zones=[]
    monkeypatch.setattr(copper,"_append_zones",lambda p,z:zones.extend(z))
    b.pads[0].net="GND"
    mechanics.reference_plane("unused")
    assert len(zones)==1 and zones[0][:2]==("GND","B.Cu")
    assert sh.Polygon(zones[0][2][0]).equals(board.outline[0])
