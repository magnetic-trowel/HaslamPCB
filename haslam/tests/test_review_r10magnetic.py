# SPDX-License-Identifier: GPL-3.0-or-later
"""Off-grid signed magnetic regression against independent direct sums."""
import math

import numpy as np
import pytest

from haslam.review import frontier, loops, magnetic, trade


def test_full_interaction_with_vertical_residual_and_cold_zero(monkeypatch):
    # Depopulate only the crossover in this small oracle. Exercise both the
    # double-padded convolution and the sparse launch / contact interactions.
    monkeypatch.setattr(magnetic,"_DENSE",1)
    rng=np.random.default_rng(2891)
    x,y=(rng.uniform([0,0,-1],[17,4,1],size=(n,3)) for n in (1608,811))
    x[:790,2]=.0175
    x[790:1585,2]=1.5825
    y[:796,2]=np.nextafter(.0175,1)
    x[0]=y[0]
    u,v=(rng.standard_normal(w.shape)/len(w) for w in (x,y))
    u-=u.mean(axis=0)
    v-=v.mean(axis=0)
    r=.12
    truth=0.
    for i in range(0,len(x),40):
        radius=np.hypot(np.linalg.norm(x[i:i+40,None,:]-y[None,:,:],axis=2),r)
        truth+=np.sum((u[i:i+40]@v.T)/radius)
    truth*=.1
    for a,b,sign in [((x,u),(y,v),1.),((y,v),(x,-u),-1.)]:
        m,info=magnetic.solve(a,b,r)
        assert info["method"]=="free-space Ewald"
        assert 0<info["near_pairs"]<info["pairs"] and info["direct_pairs"]>0
        assert abs(m-sign*truth)<=info["kernel_error_nH"]<1.e-7
        assert abs(m-sign*truth)<1.e-12
    z,_=magnetic.solve((x,u*0.),(y,v),r)
    assert z==0.


def test_grid_bounds_and_central_stencil():
    offsets=np.r_[0.,1.,2.,1.e-13,.1,.5,.321,122.98]
    ix,weights,leb=magnetic._weights(offsets)
    assert np.allclose(weights.sum(axis=1),1.)
    assert np.allclose((weights*(ix-magnetic._K+1)).sum(axis=1),offsets)
    assert 1.<leb<5.
    assert math.isfinite(magnetic._bound(1.,.14,leb,.1,1.e-15))
    empty=np.zeros((2,3))
    with pytest.raises(ValueError,match="real"):
        magnetic.solve((empty,empty+1j),(empty,empty),.1)


def test_kernel_interval_is_not_an_exact_sign_or_an_exact_tie():
    a=dict(legs=[])
    base=dict(mutual_nH=1.e-13,drive=a,receiver=a,pitch_mm=1.)
    fine=dict(base,pitch_mm=.5,kernel_intervals=dict(mutual_nH=[-1.e-12,1.e-12]))
    loops.compare_meshes(base,fine)
    assert fine["sign_reversal"]==["mutual_nH"]
    assert fine["kernel_polarity_unresolved"]
    sample={"checks":{"loops":{"q":dict(base,refinement=fine)}}}
    with pytest.raises(ValueError,match="sign reversal"):
        frontier._ranges(sample,[("loops","q","mutual_nH")])
    record=dict(samples={"mutual_nH/q":[.1,.1]},grid_samples={"mutual_nH/q":[.09,.11]})
    assert trade.interval(record,"mutual_nH/q")==[.09,.11]
