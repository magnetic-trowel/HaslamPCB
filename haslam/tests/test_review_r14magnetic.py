# SPDX-License-Identifier: GPL-3.0-or-later
"""Check fast magnetic paths against an independent direct quadrature."""
import numpy as np
import pytest

from haslam.review import magnetic as m


def direct(a,b,r):
    x,u=a
    y,v=b
    total=0.
    for k in range(0,len(x),48):
        d=x[k:k+48,None]-y[None]
        inverse=1./np.sqrt(np.sum(d*d,axis=2)+r*r)
        total+=np.sum(inverse*np.einsum("ik,jk->ij",u[k:k+48].real,v.real))
    return .1*total


def sample(rng):
    # Two populated layers and a handful of sparse barrel segments.
    x=rng.uniform([-5.,-1.,0.],[14.,7.,1.6],(1618,3))
    x[:801,2]=0.
    x[801:1603,2]=1.565
    x[0,2]=np.nextafter(0.,1.)
    u=rng.normal(size=x.shape)/len(x)
    return x,u


def test_reciprocal_self_symmetric_cells_and_layers(monkeypatch):
    monkeypatch.setattr(m,"_DENSE",1)
    x,u=a=sample(np.random.default_rng(8120))
    original=x.copy(),u.copy()
    r=.11
    value,t=m.solve(a,a,r)
    cold,b=m.solve(a,original,r)
    assert t["method"]=="free-space Ewald"
    assert 0<t["near_pairs"]==b["near_pairs"]<len(x)**2
    assert 0<t["direct_pairs"]==b["direct_pairs"]
    assert abs(value-cold)<1.e-13
    assert abs(value-direct(a,a,r))<=t["kernel_error_nH"]<1.e-7
    assert np.array_equal(x,original[0]) and np.array_equal(u,original[1])
    monkeypatch.setattr(m,"_WORK",t["direct_pairs"]+t["near_pairs"]-1)
    with pytest.raises(ValueError,match="budget"):
        m.solve(a,a,r)


def test_interaction_tail_and_signed_patches():
    x=np.array([[0.,0.,0.],[1.,.5,.1],[2.5,2.8,1.2],[6.,1.,0.],[3.25,-4.,.7]])
    u=np.arange(15.).reshape(-1,3)/20.
    a=x,u
    # Duplicate an existing point, reverse a current, remove a point and
    # move another by one representable float. Preserve multiplicities.
    y,v=x[[0,0,0,2,3]].copy(),u[[0,0,0,2,3]].copy()
    v[3]*=-1.
    y[4,1]=np.nextafter(y[4,1],2.)
    b=y,v
    delta=m._difference(b,a)
    assert len(delta[0])==8
    assert abs(direct(delta,a,.2)-(direct(b,a,.2)-direct(a,a,.2)))<1.e-13


def test_mixed_transfer_has_exact_local_correction_or_declines(monkeypatch):
    monkeypatch.setattr(m,"_DENSE",1)
    rng=np.random.default_rng(8261)
    a,b=sample(rng),sample(rng)
    r=.085
    ref=(a,b,r,*m.solve(a,b,r))
    c=(a[0][1:],a[1][1:].astype(complex))
    d=(b[0][:-2].copy(),b[1][:-2].copy())
    d[0][-1,1]+=.52
    d[1][1]*=-1
    value,meta=m.transfer(ref,c,d,r)
    assert meta["kernel_error_nH"]==ref[-1]["kernel_error_nH"]
    assert 0<meta["correction_pairs"]<meta["pairs"]
    assert abs(value-direct(c,d,r))<meta["kernel_error_nH"]<1.e-7
    same,t=m.transfer(ref,a,b,r)
    assert t["correction_pairs"]==0 and same==ref[-2]
    assert m.transfer(ref,a,b,r*1.01) is None
    assert m.transfer(ref,b,a,r) is None
    assert m.transfer(ref,(a[0],a[1]+1j),b,r) is None
    assert m.transfer(ref,(a[0],a[1].astype(np.longdouble)),b,r) is None or np.dtype(np.longdouble)==np.dtype(float)
    monkeypatch.setattr(m,"_WORK",meta["correction_pairs"]-1)
    assert m.transfer(ref,c,d,r) is None
