# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent geometry checks for inner-plane placement and path forecasts."""
from types import SimpleNamespace as Obj
import numpy as np
import pytest
import shapely as sh
from haslam.review.plane_paths import attach, gap, detours
from haslam.review.trial_paths import Stroke, _assign
from collections import defaultdict,Counter


def fixture():
    zone=Obj(net="R",footprint="",teardrop=False,connect="yes",layers=["In1.Cu"],
             outline=sh.box(0,0,10,10))
    keep=Obj(footprint="",copperpour=True,layers=zone.layers,outline=sh.box(4,4,6,6))
    stack=Obj(copper=["F.Cu","In1.Cu","In2.Cu","B.Cu"])
    board=Obj(zones=[zone],outline=[zone.outline],stackup=stack,keepouts=[keep])
    score=Obj(owners={("P","J.1"):"J",("P","U.1"):"U",("R","U.2"):"U",("R","J.2"):"J"},
              pairs=[("P","J.1","U.1",1.),("R","U.2","J.2",1.)])
    return Obj(scene=Obj(board=board),score=score,legs=[(0,1,1.),(2,3,1.)],
               owner=[None,"U","U",None],net=["P","P","R","R"])


def test_plane_gap_and_paths():
    model=fixture()
    attach(model)
    p=model.inner
    assert p.reference=={"P":"R"}
    assert not p.projected("B.Cu","P",[])
    areas=p.projected("F.Cu","P",[])
    a,b=(1.,5.),(9.,5.)
    center=sh.LineString([a,b])
    assert gap(center,areas)==2.
    assert gap(center,[sh.box(0,0,5,10),sh.box(5,0,10,10)])==4.
    alternatives=list(detours(a,b,.2,areas))
    assert len(alternatives)==2
    routes=[Stroke((0,1),"P","F.Cu",.2,.15,path) for path in [(a,b),*alternatives]]
    chosen,=_assign(routes,{"P"},defaultdict(Counter),lambda s:gap(sh.LineString(s.points),areas))
    assert chosen.points!=(a,b)
    assert gap(sh.LineString(chosen.points),areas)==pytest.approx(0,abs=1e-12)
    assert gap(center,p.projected("F.Cu","P",[("*","P",None,sh.box(2,4,3,6),0.)]))==3.


def test_boundaries_and_no_return():
    m=fixture()
    attach(m)
    b=np.zeros((3,4,4))
    b[:,3]=[1,1,2,2]
    b[:,2]=[[1,1,2,2],[3,4,4,5],[4,4,5,5]]
    inside,edge,cut=m.inner.costs(b)
    assert inside<edge<cut
    m=fixture()
    m.score.pairs.pop()
    attach(m)
    assert not m.inner.reference
    m=fixture()
    m.scene.board.stackup.copper=["F.Cu","B.Cu"]
    attach(m)
    assert not hasattr(m,"inner")
