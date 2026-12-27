# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent derivative and rigid motion checks for the discrete routing loop."""
from types import SimpleNamespace as NS
import numpy as np
import pytest
from haslam.stage.relax_host import flow,Relax


def test_two_paths_and_gradient():
    # A three ohm branch in parallel with two series resistors totalling five.
    x=np.array([[0.,0.],[3.,0.],[0.,1.6]])
    edges=np.array([[0,1],[0,2],[2,1]])
    src=np.array([2.,-2.,0.])
    def power(y):
        return flow(y,src,edges,np.ones(3))
    p,g=power(x)
    assert p==pytest.approx(4*15/8)
    assert np.allclose(g.sum(axis=0),0)
    for i,j in np.ndindex(x.shape):
        delta=np.zeros_like(x)
        delta[i,j]=1e-5
        approx=(power(x+delta)[0]-power(x-delta)[0])/2e-5
        assert g[i,j]==pytest.approx(approx,abs=1e-8)


def example(monkeypatch):
    from haslam.stage import relax_host as rh
    def part(ref,x,y):
        return NS(ref=ref,x=x,y=y,pads=[NS(number='1')])
    parts=[part('A',2.,4.),part('B',3.,4.),part('J',12.,4.)]
    box=lambda f:np.array([f.x-.4,f.y-.4,f.x+.4,f.y+.4])
    monkeypatch.setattr(rh,'envelope',box)
    monkeypatch.setattr(Relax,'pad_bounds',staticmethod(box))
    for f in parts:
        f.pads[0].x,f.pads[0].y=f.x,f.y
    b=NS(footprints=parts,outline=[NS(bounds=(0.,0.,14.,10.))],
         stackup=NS(cu_thickness=[.07,.07]),rules=NS(edge_clearance=.5),
         tracks=[NS(net='V',start=(2,4),end=(12,4))])
    return Relax(b,[['A','B']],{'V':{'A.1':1,'J.1':-1}},
                 {'V':.1},[[.1,0]],{'A':1.,'J':1.},'G')


def test_legalized_descent(monkeypatch):
    m=example(monkeypatch)
    delta,history=m.descend()
    assert history[0]==pytest.approx(.1)
    assert np.all(np.diff(history)<0) and history[-1]<history[0]
    assert delta[0,0]>0 and np.all(delta[-1]==0)
    assert np.allclose(delta*8,np.rint(delta*8))
    assert m.legal(delta)
    assert m.thermal(delta)>m.thermal_ref


def test_edge_margin_and_locks(monkeypatch):
    m=example(monkeypatch)
    d=m.zero.copy()
    d[0,0]=-1.375
    assert m.legal(d,guard=False)
    assert not m.legal(d)
    d[0,0]=9
    assert not m.legal(d)
    d[0,0]=0
    d[1,1]=.125
    assert not m.legal(d)
