# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Regression fixtures for fresh routing and isolated ground returns."""
from types import SimpleNamespace as NS
import numpy as np
import pytest
import shapely as sh
from haslam.stage.distribution import Distribution


def host():
    return NS(stackup=NS(copper=['F.Cu','B.Cu'],cu_thickness=[.07,.07],gaps=[.66]),
              outline=[sh.box(0,0,20,10)],rules=None,footprints=[],tracks=[],vias=[])


def test_unexcited_plane_islands():
    b=host()
    fills={'GND':{'F.Cu':[sh.box(1,1,6,6),sh.box(10,1,18,6)],'B.Cu':[sh.box(0,0,20,10)]}}
    model=Distribution(b,{}, {}, {},'GND',{})
    taps=model.bridges(b,fills,[])
    assert len(taps)==2
    for v in taps:
        assert all(any(g.covers(sh.Point(v['x'],v['y']).buffer(.3)) for g in parts)
                   for parts in fills['GND'].values())
    b.vias=[NS(**v) for v in taps]
    assert not model.bridges(b,fills,[])


def test_transfer_cost_protects_return():
    b=host()
    xy=np.array([[2.,4.]])
    t=NS(start=(1,4),end=(10,4),net='V',layer='F.Cu',width=.2)
    line=sh.LineString([t.start,t.end])
    def benefit(w):
        m=Distribution(b,{('V','F.Cu'):[(xy,np.array([.001]))]}, {'V':1.}, {},'GND',
                       {'F.Cu':[(xy+.3,np.array([w]))]})
        return m(t,line)[0]
    assert benefit(.002)==0<benefit(0.)


def test_maze_detour_and_impossible_path():
    pytest.importorskip('numba')
    from haslam.stage.gridhost import pathfind
    grid=np.zeros((2,50,30),np.int32)
    grid[:,[0,-1],:]=-1
    grid[:,:,[0,-1]]=-1
    grid[0,25,:]=-1
    holes=np.zeros_like(grid[0])
    d=np.full(grid.size,100000000,np.int32)
    def go():
        return pathfind(grid,holes,d,np.empty_like(d),np.empty_like(d),(3,10),(47,10),1,False,False)
    path=go()
    assert np.any(path[:,2]==1)
    assert np.all(d==100000000)
    holes.fill(-1)
    assert len(go())==0


def test_reject_existing_copper():
    pytest.importorskip('numba')
    from haslam.stage.gridhost import route
    b=host()
    b.tracks=[object()]
    with pytest.raises(ValueError,match='incoming copper'):
        route(b,1)
