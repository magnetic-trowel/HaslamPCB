# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Power trunks, offset width growth and blind SMD landing regressions."""
from types import SimpleNamespace as NS
import numpy as np
import pytest
import shapely as sh
from haslam.stage.shoulder import shoulders


def test_shoulder_preserves_every_old_point_and_keeps_clearance():
    b=NS(footprints=[],outline=[sh.box(0,0,16,10)])
    lines=[('BUS',0,(2.,5.),(14.,5.)),('RF',0,(2.,5.39),(14.,5.39))]
    before=np.array([.25,.16])
    shifted,width=shoulders(b,lines,before,[],['BUS'])
    assert width[0]>1 and shifted[0][2][1]<5
    assert shifted[1]==lines[1] and width[1]==before[1]
    for old,new,w,v in zip(lines,shifted,before,width):
        assert max(np.linalg.norm(np.subtract(a,c)) for a,c in zip(old[2:],new[2:]))<=(v-w)/2
    a,c=[sh.LineString(t[2:]) for t in shifted]
    assert a.distance(c)>=.166+width.sum()/2


def test_clearance_pricing_detours_without_a_hard_keepout():
    pytest.importorskip('numba')
    from haslam.stage.gridhost import pathfind
    g=np.zeros((1,81,41),np.int32)
    d=np.full(g.size,100000000,np.int32)
    fee=np.zeros_like(g,dtype=np.int16)
    fee[0,30:46,16:25]=40
    def go():
        return pathfind(g,g[0],d,d.copy(),d.copy(),(3,20),(76,20),1,False,False,fee,True)
    path=go()
    assert len(path) and not fee[0,path[:,0],path[:,1]].any()
    g[0,:,:20]=g[0,:,21:]=-1
    path=go()
    assert len(path) and fee[0,path[:,0],path[:,1]].any()


def test_shared_pin_number_cannot_drop_holes_or_displace_a_later_pin():
    from haslam.stage.trunks import Trunks
    pins=[(4,5,True),(10,5,True),(18,5,True)]
    pads=[NS(number=n,net='V',size=(1,1)) for n in ("1","1","2")]
    b=NS(footprints=[NS(ref='J',pads=pads)])
    t=Trunks({'V':{'J.1':np.array([2.]),'J.2':np.array([-2.])}})
    g=np.zeros((2,24,24),np.int32)
    edges=t.prepare(b,{'V':pins},g,g[0],[],.125,.2,.6,.2,None)
    assert {e[2:] for e in edges}=={(pins[0],pins[1]),(pins[0],pins[2])}
    assert [(e[2:],v) for e,v in t.trunks.items()]==[((pins[0],pins[2]),2.)]


def test_failed_signal_gets_a_turn_after_unsuccessful_trunk_first_search(monkeypatch):
    from haslam.stage.redistribute import Negotiated, Protected
    plan=Negotiated.__new__(Negotiated)
    plan.rounds=0
    plan.pair_masks=None
    plan.prioritize_after=4
    monkeypatch.setattr(Protected,"order",lambda self,*args:["power","feedback","gate"])
    def trial():
        return plan.order([],None,{"gate":10},None)
    for _ in range(4):
        assert trial()==["power","feedback","gate"]
    assert trial()==["gate","power","feedback"]


def test_sense_pad_cannot_be_a_stepping_stone():
    pytest.importorskip('numba')
    from haslam.stage.trunks import Trunks
    group=[NS(number=str(j)) for j in (1,2,3)]
    b=NS(footprints=[NS(ref='J',pads=group)])
    for pad in group:
        pad.net='V'
        pad.size=(1,1)
    nets={'V':[(4,5,True),(10,5,True),(18,5,True)]}
    t=Trunks({'V':{'J.1':np.array([3.,-5.]),'J.3':np.array([-3.,5.])}},{'J.2':'J.1'})
    g=np.zeros((2,24,24),np.int32)
    t.prepare(b,nets,g,g[0],[],.125,.16,.46,.16,None)
    trunk,=t.trunks
    leaf,=t.kelvin
    assert t.trunks[trunk]==5
    assert set(trunk[2:])=={nets['V'][0],nets['V'][2]}
    assert leaf[2:]==tuple(nets['V'][:2])


def test_via_in_pad_with_only_bottom_track():
    from haslam.physics.copper_sheet import evaluate
    pads=[(k,sh.box(x-.5,4.5,x+.5,5.5),['F.Cu']) for k,x in [('a',2.),('b',8.)]]
    vias=[NS(net='V',x=x,y=5.,size=.46,drill=.23,layers=['F.Cu','B.Cu'],type='through') for x in [2.,8.]]
    tracks=[NS(net='V',start=(2.,5.),end=(8.,5.),layer='B.Cu',mid=None,width=1.)]
    def loss(z):
        return evaluate('V',tracks,vias,pads,{},dict(a=1.,b=-1.),
                        {'F.Cu':.035,'B.Cu':.035},z,{'F.Cu':.001,'B.Cu':.001},
                        pitch=.25,electrical_only=True)['power']
    assert loss(1.6)>loss(.8)>0


def test_private_kelvin_identity_and_landing_mask():
    pytest.importorskip('numba')
    from haslam.stage.trunks import Kelvin
    b=NS(footprints=[NS(ref=r,pads=[NS(number='1',net='V',size=(1,1),x=x,y=5.)])
                     for r,x in [('PORT',2.),('SHUNT',7.),('SENSOR',5.)]])
    plan=Kelvin(b,{'V':{'PORT.1':np.array([3.]),'SHUNT.1':np.array([-3.])}},
                {'SENSOR.1':'SHUNT.1'})
    alias=plan.board.footprints[-1].pads[0].net
    assert alias!='V' and b.footprints[-1].pads[0].net=='V'
    nets={'V':[(16,40,True),(56,40,True)],alias:[(40,40,True)]}
    grid=np.ones((2,81,81),np.int32)
    plan.prepare(plan.board,nets,grid,grid[0],[],.125,.16,.46,.16,None)
    grid[0,55,40]=-1
    contact=plan.open_contact(grid,alias,2)
    assert grid[0,56,40]==2 and grid[0,55,40]==-1
    assert grid[1,56,40]==1 and grid[0,41,40]==1
    plan.close_contact(grid,contact)
    assert grid[0,56,40]==1
    tr,vs=plan.reconnect([(alias,1,(5.,5.),(7.,5.))],[dict(net=alias)])
    assert tr[0][0]==vs[0]['net']=='V'
