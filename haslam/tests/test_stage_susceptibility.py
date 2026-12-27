# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import math
import numpy as np
import pytest
from haslam.stage import susceptibility as su, robust_return as rr
from haslam.excite.decompose import report


def test_complex_sign_and_cancellation():
    x=np.array([[1.,0.,0.]])
    y=np.array([[2.,0.,0.],[0.,0.,0.]])
    a=(x,np.array([[1+1j,0,0]]))
    b=(y,np.array([[1j,0,0],[1j,0,0]]))
    expected=.2*(-1+1j)/math.sqrt(2)
    assert su.mutual(a,b,1)==pytest.approx(expected)
    assert su.mutual(b,a,1)==pytest.approx(expected)
    b[1][0]*=-1
    assert abs(su.mutual(a,b,1))<1e-14
    w=report((1j,-.75j,1+2j),1+2j,.25j)
    assert w["residual"]==[0.,0.]


def test_grouping_is_translationally_invariant():
    x=np.array([[1.,0.,0.],[1.05,0.,0.],[1.9,0.,0.]])
    flow=np.array([[1+2j,0,0],[1-1j,0,0],[-1j,0,0]])
    offset=np.array([23.25,-7.,0.])
    a,u=su.compress(x,flow,.4,x.min(axis=0))
    b,v=su.compress(x+offset,flow,.4,x.min(axis=0)+offset)
    np.testing.assert_allclose(a+offset,b)
    np.testing.assert_allclose(u,v)
    np.testing.assert_allclose(u.sum(0),flow.sum(0))


def test_electric_reference_and_polarity():
    z=su.electric({"fb":1e-12},{"fb":101,"sw":1},"sw",1e6)
    assert z==pytest.approx(2j*math.pi*1e-4)
    assert su.electric({"fb":1e-12},{"fb":1,"sw":101},"sw",1e6)==pytest.approx(-z)


def level(x):
    return {"pair":[dict(hz=500000,cap=1.,thickness=1.,risk_V=x)]}


def test_changing_coverage_is_not_convergence():
    with pytest.raises(ValueError):
        rr.upper([level(1),{"other":level(2)["pair"]}])
    with pytest.raises(ValueError):
        rr.upper([level(1),level(math.nan)])
    assert rr.upper([level(5),level(1),level(1)])==9


def test_robust_competition_preserves_tradeoffs_and_rejects_lucky_phase():
    def axes(a,b):
        return {k:(0,v) for k,v in zip(rr.KEYS,(a,1.,b))}
    bounds={"cheap":axes(1.,1.),"quiet":axes(1.1,1.1)}
    samples={k:[level(1),level(1)] for k in bounds}
    assert rr.rank(bounds,samples)["balanced"]=="cheap"
    phases={"cheap":[1.,1.,100.,1.]}
    out=rr.rank(bounds,samples,phases)
    assert out["balanced"]=="quiet" and len(out["front"])==2
    with pytest.raises(ValueError):
        rr.rank(bounds,samples,{"cheap":[1.]})
    bounds["bad"]=axes(1e9,1e9)
    samples["bad"]=[level(1),level(1)]
    assert rr.rank(bounds,samples,phases)["balanced"]=="quiet"


def test_complex_factor_reuse_and_invalidations():
    from haslam.physics import incremental as inc
    from scipy.sparse import diags
    a=diags([1+2j,3-1j],format="csc")
    with inc.quadratures() as state:
        for x in (1.,2.):
            load=np.array([x,1j])
            np.testing.assert_allclose(a @ inc.direct(a,load),load)
        assert state["hits"]==1
        a.data[0]+=1.
        np.testing.assert_allclose(a @ inc.direct(a,load),load)
        assert state["hits"]==1
    assert "previous" not in state


def test_convergence_reversal_and_coverage():
    assert rr.assessment([level(x) for x in (1,3,2)])["trend"]=="reversal"
    assert rr.assessment([level(x) for x in (5,2,1)])["trend"]=="contracting"
    assert rr.assessment([level(x) for x in (1,2,4)])["trend"]=="noncontracting"
    with pytest.raises(ValueError):
        rr.upper([level(1),level(2)|{"extra":level(2)["pair"]}])
