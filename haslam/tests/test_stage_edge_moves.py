# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.integrate import solve_ivp

from haslam.em.mesh import Layer, Mesh
from haslam.em.static import Stack
from haslam.stage import adjoint
from haslam.stage.edge_moves import EdgeScreen, EdgeCost, compare_edges, edge_peak


def fixture():
    m = Mesh.over(0, 0, 3, 2, .25, [Layer("T", .235, .035), Layer("G", 0, .035)])
    m.rect(1, "GND", 0, 0, 3, 2)
    m.rect(0, "SW", .25, .5, 2.75, 1.5)
    st = adjoint.static_solve(m, Stack([0., .2e-3], [4.5]), [.2e-3, 0.], "SW")
    w = SimpleNamespace(m=m, sw_net="SW", kappa=2., kL=3e6, f_fund=1e6, op_point={})
    maps = dict(R_loop=np.full(m.lab.shape, -1.e-6), L_loop=np.full(m.lab.shape, -1.e-12),
                C_sw=adjoint.static_map(m, st))
    return EdgeScreen(w, dict(maps=maps, static=st)), st


@pytest.mark.parametrize("cells", [
    [(0, 1, 4), (0, 1, 5)], [(0, 2, 3), (0, 2, 4)],
    [(0, 2, 1), (0, 6, 9), (1, 4, 4)], [(0, 1, 4), (0, 5, 4)],
])
def test_joint_charge_converges_to_fresh_solution(cells):
    sc, st = fixture()
    m = sc.window.m
    edits = {c: -1 if m.lab[c] >= 0 else st.sw for c in cells}
    values = [sc.patch.delta(edits, i) for i in (0, 1, 2, 4, 12)]
    for c, n in edits.items():
        m.lab[c] = n
    actual = adjoint.static_solve(m, st.es.stack, st.es.z, "SW").C - st.C
    assert min(np.diff(values)) > -1e-24
    assert values[-1] == pytest.approx(actual, abs=1e-22)


def test_screen_and_guards():
    sc, st = fixture()
    c = EdgeCost(12., 1., .5)
    edits = {(0, 1, 4): st.sw, (0, 1, 5): st.sw, (0, 2, 4): st.sw}
    p = sc.score(edits, c)
    assert p.valid and p.units["C_sw"] == "F" and p.units["edge_W"] == "W"
    assert p.delta["edge_W"] == pytest.approx(-7e-6 + 144e6*p.delta["C_sw"], abs=1e-16)
    assert not sc.score(edits, c, changed=("via",)).valid
    assert not sc.score(edits, c, budget=1).valid
    assert not sc.score({(0, 1, 4): 0}, c).valid
    with pytest.raises(ValueError):
        EdgeCost(12., np.nan, 0.)


def test_copper_gain_can_reverse_under_hard_switching():
    w = SimpleNamespace(kappa=1., kL=1e6, f_fund=1e6)
    old = dict(R_loop=.001, L_loop=1e-9, C_sw=1e-12)
    new = dict(R_loop=.0009, L_loop=.9e-9, C_sw=3e-12)
    corners = [EdgeCost(12, x, 1) for x in (0, 1)]
    def decision(cases):
        return compare_edges(w, old, new, cases, floor_W=1e-9)["decision"]
    assert decision(corners[:1]) == "gain"
    assert decision(corners[1:]) == "loss"
    assert decision(corners) == "unresolved"
    new["C_sw"] = None
    with pytest.raises(ValueError):
        decision(corners)


@pytest.mark.parametrize("z", [0., .1, .99999, 1., 1.00001, 3.])
@pytest.mark.parametrize("duration", [.03, 1.2, 8.])
def test_peak_against_independent_time_integration(z, duration):
    L, C = 2e-9, 2e-11
    fall = duration*np.sqrt(L*C)
    peak = edge_peak(L_H=L, C_F=C, R_ohm=2*z*np.sqrt(L/C), current_A=2., fall_s=fall)
    peaks = [0.]
    initial = [0., 0.]
    for drive, end in ((1., duration), (0., 10.)):
        def rhs(t, y):
            return [y[1], drive-y[0]-2*z*y[1]]
        sol = solve_ivp(rhs, (0., end), initial, events=lambda t, y: y[1],
                        max_step=.2, rtol=1e-10, atol=1e-13)
        initial = sol.y[:, -1]
        peaks.extend(abs(v[0]) for v in sol.y_events[0])
        peaks.append(abs(initial[0]))
    assert peak == pytest.approx(max(peaks)*2*L/fall, rel=1e-7)


def test_reject_stale_or_unsolved_charge():
    from haslam.stage.edge_moves import ChargePatch
    sc, st = fixture()
    lab = sc.loop.lab.copy()
    lab[0, 2, 1] = -1
    with pytest.raises(ValueError, match="occupancy"):
        ChargePatch(lab, st)
    st.q[:] = 0.
    with pytest.raises(ValueError, match="potential"):
        ChargePatch(sc.loop.lab, st)


def test_refinement_and_corner_guard():
    from haslam.stage.edge_moves import across_meshes
    def review(pitch, *values):
        return dict(pitch_mm=pitch, match="matched", scenarios=[dict(x=x) for x in values])
    old = review(.2, -5, -4)
    for values, result in [((-4, -3), "gain"), ((-1, -1), "unresolved"), ((1, -4), "unresolved")]:
        fine = review(.1, *values)
        assert across_meshes([old, fine], floor_W=.1)["decision"] == result
    with pytest.raises(ValueError):
        across_meshes([old, old], floor_W=0.)
    with pytest.raises(ValueError):
        across_meshes([old, dict(fine, match="other")], floor_W=0.)


def test_paired_refill_and_impedance_guard():
    from copy import deepcopy
    from haslam.stage.edge_moves import compare_refills
    sc, st = fixture()
    w = sc.window
    m = w.m
    m.terminal("a", 0, xy=(.5, 1.))
    m.terminal("b", 0, xy=(2.5, 1.))
    w.source, w.sw_net, w.f_fund, w.f_edge = "test", "SW", 1e6, 30e6
    w.op_point = dict(I_A=1., D=.5)
    w.pitch, w.win, w.stack = m.pitch, (0., 0., 3., 2.), (st.es.stack, st.es.z)
    w.inj = {f: {"a": 1., "b": -1.} for f in (w.f_fund, w.f_edge)}
    w.lumped = {f: [] for f in w.inj}
    w.rscale = {f: np.ones(2) for f in w.inj}
    other = deepcopy(w)
    cases = [EdgeCost(5., 1., 1.)]
    r = compare_refills(w, other, corners=cases, floor_W=1e-9)
    assert r["decision"] == "unresolved" and r["before"] == r["after"]
    other.inj[w.f_edge]["a"] = 2.
    with pytest.raises(ValueError, match="inj"):
        compare_refills(w, other, corners=cases, floor_W=1e-9)
