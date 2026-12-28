# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry, recovery and failure controls for grounded-victim charge estimates."""
import numpy as np
import pytest
import shapely as sh
from scipy.interpolate import CubicSpline

from haslam.review import electric

parametrize = pytest.mark.parametrize


def test_weighted_tail_preserves_both_splines_at_ties_and_interior():
    x = np.arange(790)/96.
    rng = np.random.default_rng(57)
    t = np.r_[x, rng.uniform(0,x[-1],3000)]
    scales = rng.uniform(.001,9,len(t))
    a,b = np.cos(x),np.exp(-x)
    expected = CubicSpline(x,a)(t)+scales*CubicSpline(x,b)(t)
    np.testing.assert_allclose(electric._spline(x,a,b,t,scales), expected,
                               rtol=3.e-14,atol=2.e-14)


def _panels(shape, exact=False):
    return electric._panels(-1,1.6,shape,shape,np.array([4.,4.]),8.,.25,9000,_exact=exact)


def _canonical(panels):
    p = np.around(panels,11)
    return p[np.lexsort(p.T)]


def test_no_panel_mass_lost_at_holes_thin_sections_or_angle():
    outer = sh.Polygon([(0,0),(6,0),(6,0),(8,3),(7,8),(0,8)],holes=[
        [(1,1),(1,2.25),(5.5,2.25),(5.5,1)]])
    gap = sh.LineString([(3,4),(6,7),(8,3)]).buffer(.03)
    shape = outer.difference(gap)
    quick = _panels(shape)
    exact = _panels(shape,True)
    np.testing.assert_allclose(_canonical(quick),_canonical(exact),atol=2.e-10)
    assert quick[:,3].sum()==pytest.approx(shape.area)
    np.testing.assert_allclose(quick[:,:2].T @ quick[:,3]/shape.area,shape.centroid.coords[0])


@parametrize("kind",["invalid","too_small","shifted"])
def test_broken_fast_clip_recovers_identical_mesh(monkeypatch,kind):
    shape = sh.Point(4,4).buffer(3.99)
    exact = _panels(shape,True)
    if kind=="invalid":
        def bad(*args):
            return sh.Polygon([(0,1),(1,1),(0,0),(1,0)])
    elif kind=="too_small":
        def bad(face,x,y,X,Y):
            return sh.box(x,y,(x+X)/2,(y+Y)/2)
    else:
        from shapely.affinity import translate
        original = sh.clip_by_rect
        def bad(*args):
            return translate(original(*args),.03,-.05)
    monkeypatch.setattr(sh,"clip_by_rect",bad)
    np.testing.assert_allclose(_canonical(_panels(shape)),_canonical(exact),atol=2.e-10)


def test_charge_sign_is_checked_even_with_a_follower(monkeypatch):
    p = np.array([[0.,0.,0.,1.,1],[2.,0.,0.,1.,-1],[4.,0.,0.,1.,2]])
    monkeypatch.setattr(electric,"_mesh",lambda *a,**k:(p,1.))
    q = np.array([[.02,.04],[-.00018,.00012],[-.001,.001]])
    monkeypatch.setattr(electric,"_maxwell",lambda *a:([.02,.041],q,1.e-15,23))
    with pytest.raises(electric.UnresolvedCoupling) as exc:
        electric._evaluate(([],1.6,4.),["FB"],["out"],fine=False)
    assert exc.value.attempt["signed_pF"]==[.00018,-.00012]


def test_recovery_uses_one_face_and_two_consecutive_positive_estimates(monkeypatch):
    calls = []
    monkeypatch.setattr(electric,"_faces",lambda *a:object())
    def step(geometry,*args,fine,recovery=False):
        calls.append((geometry,fine,recovery))
        if not fine:
            raise electric.UnresolvedCoupling("FB",[-.005],170,1.)
        return dict(panels=950 if recovery else 460,pitch_mm=.25 if recovery else .5,
                    coupling={"FB":{"pF":.0054}})
    monkeypatch.setattr(electric,"_evaluate",step)
    options = dict(observations={"victims":["FB"]})
    with pytest.raises(electric.UnresolvedCoupling):
        list(electric.sweep(None,"SW",refine=False,**options))
    first,second = electric.sweep(None,"SW",refine=True,**options)
    assert len(calls)==4 and calls[1][0] is calls[2][0] is calls[3][0]
    assert first["discarded_mesh"]==second["discarded_mesh"]
    assert second["discarded_mesh"]["signed_pF"]==[-.005]
    assert second["pitch_mm"]<first["pitch_mm"]


@parametrize("failure",["sign","nondense","coarse","bad_faces"])
def test_unresolved_sample_is_not_admitted_as_a_zero(monkeypatch,failure):
    monkeypatch.setattr(electric,"_faces",lambda *a:object())
    def step(geometry,*args,fine,recovery=False):
        if failure=="bad_faces":
            raise ValueError("bad faces")
        if not fine or (failure=="sign" and recovery):
            raise electric.UnresolvedCoupling("FB",[-.005],170,1.)
        return dict(panels=950 if recovery and failure!="nondense" else 460,
                    pitch_mm=.25 if recovery and failure!="coarse" else .5)
    monkeypatch.setattr(electric,"_evaluate",step)
    with pytest.raises(ValueError,match="unresolved|bad faces"):
        next(electric.sweep(None,"SW",refine=True,observations={"victims":["FB"]}))
