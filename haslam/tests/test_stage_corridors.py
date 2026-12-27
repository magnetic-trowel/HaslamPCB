# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Moving banks, overlapping membership, copper guards and mesh reuse."""
from types import SimpleNamespace as NS
import numpy as np
import pytest
import shapely as sh
from haslam.stage.corridors import Corridor, Density, allocate, evaluate_cut, groups, route
from haslam.physics import copper_sheet as sheet


def track(a,b,net='V',w=.3):
    return NS(start=a,end=b,width=w,layer='F.Cu',net=net,mid=None)


def test_diagonal_bridges_and_reversal():
    for axis in (0,1):
        check_bridge(axis)


def check_bridge(axis):
    cut=Corridor(axis,1,3)
    a,b=(0,0),(2,2)
    pts=route(a,b,cut)
    assert pts==route(b,a,cut)[::-1]
    assert pts[1]==(1,1)
    assert pts[2][axis]==4
    assert pts[2][1-axis]==1
    assert sh.LineString(pts).length==pytest.approx(3+8**.5)
    assert route(a,(.1,.1),cut)==[a,(.1,.1)]


def test_conflict_and_loop_veto():
    parts=[NS(ref='D',x=1,y=1),NS(ref='Q',x=3,y=3)]
    b=NS(footprints=parts,tracks=[track((4,0),(8,0)),track((4,.4),(8,.4),'GND')])
    a,c=Corridor(0,2,2),Corridor(0,5,2)
    assert evaluate_cut(b,c,{}, {},{}) is None
    b.tracks.pop()
    assert allocate(b,[a,c],c,{}, {0:1},{})==a
    assert allocate(b,[a,c],c,{'V':1},{0:1},{('V','gate'):{'D','Q'}})==c


def test_channel_membership():
    nets=dict(J1=['V','D'],Q1=['G','D','0'],D1=['V','D'],R1=['G','0'],R2=['G','PWM'])
    b=NS(footprints=[NS(ref=r,pads=[NS(net=n) for n in pins]) for r,pins in nets.items()])
    h=groups(b)
    assert 'Q1' in h['D','gate'] & h['D','drive'] & h['0','return']
    assert 'J1' in h['V','rail'] & h['D','release']


def test_local_density_limits():
    b=NS(stackup=NS(copper=['F.Cu'],cu_thickness=[.035]))
    t=track((0,0),(2,0))
    field=Density(b,{('V','F.Cu'):[(np.array([[1.,0.],[1.,.2]]),np.array([1.,2.]))]},{'V':2})
    assert field(t,sh.LineString([t.start,t.end]))==(1.,2.)


def test_reuse_only_under_identical_geometry():
    sheet._mesh.cache_clear()
    sheet._solve.cache_clear()
    def test(hz,w):
        pads=[(str(x),sh.box(x-.1,-.1,x+.1,.1),['F.Cu']) for x in (0,4)]
        direction=-1. if hz else 1.
        return sheet.evaluate('V',[track((0,0),(4,0),w=w)],[],pads,{}, {'0':direction,'4':-direction},
                              {'F.Cu':.035},1.6,{'F.Cu':.001},hz=hz,
                              electrical_only=True,loss_map=True)['power']
    dc=test(0,.4)
    ac=test(1e6,.4)
    assert sheet._mesh.cache_info().hits==1
    assert test(0,.8)<dc
    assert sheet._mesh.cache_info().misses==2
    sheet._mesh.cache_clear()
    sheet._solve.cache_clear()
    assert ac==test(1e6,.4)


def test_field_transport_across_diagonal_split():
    from haslam.stage.corridors import transport
    t=track((1,0),(3,2))
    cut=Corridor(0,2,4)
    board=NS(tracks=[t])
    with pytest.raises(ValueError):
        transport(board,cut,[])
    fn=transport(board,cut,[(.002,1.)])
    assert fn(track((2,1),(6,1)),sh.LineString([(2,1),(6,1)]))==(.008,1.)


def test_split_growth_respects_opposite_layer_pickup():
    from haslam.stage.spread import proposals
    from unittest.mock import patch
    fb=track((10,1),(10,9),'FB')
    fb.layer='B.Cu'
    rail=track((2,5),(18,5))
    b=NS(stackup=NS(copper=['F.Cu','B.Cu'],gaps=[1.5]),tracks=[rail,fb],
         vias=[],footprints=[],outline=[sh.box(0,0,20,10)],rules=None)
    with patch('haslam.stage.spread.clearance',return_value=.2):
        spec=proposals(b,{},['V'],{'V':2.},profile=lambda t,l:(.01,2.),protected={'FB'})
    assert len(spec['zones'])==2
    for z in spec['zones']:
        assert sh.Polygon(z['outline']).distance(sh.LineString([fb.start,fb.end]))>=1.499
