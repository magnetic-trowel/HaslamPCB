# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Local geometry and screening invariants for negotiated changes."""
from types import SimpleNamespace as NS
import numpy as np
import shapely as sh
from haslam.stage.redistribute import Negotiated,spreading_width
from haslam.stage.commutate import pours
from trial19l import select


def test_connection_invalidation():
    obj=Negotiated.__new__(Negotiated)
    obj.pitch=.125
    obj.names=['rail']
    obj.release=set()
    obj.hits=0
    e=(1,1,(1,1,False),(3,1,True))
    path=np.array([[3,1,1],[2,1,1],[2,1,0],[1,1,0]])
    obj.prior={obj.key(e):path}
    grid=np.zeros((2,5,5),int)
    holes=np.zeros((5,5),int)
    assert obj.replay(e,grid,holes) is path
    holes[2,1]=-1
    assert obj.replay(e,grid,holes) is None
    holes[:]=0
    grid[1,2,1]=3
    assert obj.replay(e,grid,holes) is None
    grid[:]=0
    assert obj.replay((1,1,(1,1,False),(4,1,True)),grid,holes) is None
    obj.release.add('rail')
    assert obj.replay(e,grid,holes) is None


def sample():
    board=NS(outline=[sh.box(0,0,30,20)],footprints=[],stackup=NS(copper=['F','G','I','B']))
    plan=NS(board=board,aggressors=set(),physical={},voids=[sh.box(6,8,12,9.7)])
    return plan,[('rail',0,(5.,10.),(15.,10.))],np.array([.4]),[]


def test_asymmetric_width_and_clipped_pour():
    state=sample()
    margin=np.array([2.])
    width=spreading_width(state,['rail'],margin)
    assert .4<width[0]<4.4
    exclusion=state[0].voids[0]
    polygons=pours(state,['rail'],margin,exclude=[exclusion])
    assert polygons
    assert all(sh.Polygon(g['outline'],g['holes']).disjoint(exclusion) for g in polygons)
    state[0].voids=[]
    assert np.isclose(spreading_width(state,['rail'],margin)[0],4.4)


def test_dominance_and_signal_tradeoff():
    a=[1,1,1,1,1,1]
    assert select([[2,2,2,2,2,2],a])==1
    assert select([a,[1,1,1,1,.1,.1]])==1


def test_path_compaction_matches_per_cell_walk():
    from haslam.stage.gridhost import breakpoints
    rng=np.random.default_rng(791)
    for size in (1,2,179,1600):
        path=np.cumsum(rng.integers(-1,2,(size,3)),axis=0)
        path[:,2]=np.arange(size)//13%3
        expected=[i for i in range(1,size) if i==size-1 or path[i,2]!=path[i-1,2]
                  or not np.array_equal(2*path[i],path[i-1]+path[i+1])]
        assert breakpoints(path).tolist()==expected
