# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.stage.adjoint: the adjoint maps are the derivatives of the window's R_loop and L_loop (checked against
central differences of the bars' conductance on a synthetic plane pair), and the C_sw rank-1 estimates bracket an
actual re-solve."""
import numpy as np
import pytest

from haslam.em.mesh import Layer, Mesh
from haslam.stage import adjoint as A

TOL = 1e-12


def _loop():
    """A strip over a slotted ground plane, driven at one end and shorted at the other."""
    m = Mesh.over(0, -2, 6, 2, 0.25, [Layer("T", 0.235, 0.035, 2), Layer("G", 0, 0.035, 2)])
    m.rect(1, "GND", 0, -2, 6, 2)
    m.rect(0, "S", 0.5, -0.25, 5.5, 0.25)
    m.lab[1, 4:12, 12] = -1                               # a slot across the return path, closed at both ends
    m.cov[1, 4:12, 12] = 0.0
    X, Y = m.centres()
    near = (X < 0.75) & (X > 0.5) & (abs(Y) < 0.25)
    far = (X > 5.25) & (X < 5.5) & (abs(Y) < 0.25)
    m.terminal("s", 0, mask=near)
    m.terminal("g", 1, mask=near)
    m.terminal("se", 0, mask=far)
    m.terminal("ge", 1, mask=far)
    m.part("se", "ge")
    return m


INJ = {"s": 1.0, "g": -1.0}
CASES = (("R", 1e6), ("L", 3e7))


def _bars_of(net, cell):
    """Branch indices of the filaments ending in cell (layer, j, i)."""
    l, j, i = cell
    out = []
    for o, (dj, di) in (("x", (0, 1)), ("y", (1, 0))):
        f = net.fil[o]
        lay = net.layer_of_sub[f["s"]]
        hit = (lay == l) & (((f["j"] == j) & (f["i"] == i)) | ((f["j"] + dj == j) & (f["i"] + di == i)))
        out += list(net.off[o] + np.nonzero(hit)[0])
    return np.array(out, int)


def _scaled(cell, factor):
    """The bars ending in cell with their own impedance R + jw L_self times factor (A.maps' self_z model)."""
    def rfun(net, R, op):
        R = R.copy()
        k = _bars_of(net, cell)
        R[k] *= factor
        for b in k:
            o = "x" if b < net.off["y"] else "y"
            s = net.fil[o]["s"][b - net.off[o]]
            net.Lc[b] = net.Lc[b] * factor + (factor - 1) * A._self_L(op, o, s)
        return R
    return rfun


@pytest.mark.parametrize("kind,f", CASES)
def test_removal_map_is_the_density_derivative(kind, f):
    m = _loop()
    b = A.forward(m, INJ, f, tol=TOL)
    s = A.maps(b, kind, A.adjoint(b, kind, tol=TOL))
    for cell in ((0, 8, 10), (1, 8, 13), (1, 3, 12), (1, 12, 4)):       # strip, beside and past the slot, far plane
        assert m.lab[cell] >= 0 and np.isfinite(s[cell])
        eps = 1e-4
        # density rho: each bar ending in the cell has R / 2 (1 / rho + 1)
        Jp = A.value(A.forward(m, INJ, f, tol=TOL, rfun=_scaled(cell, (1 / (1 + eps) + 1) / 2)), kind)
        Jm = A.value(A.forward(m, INJ, f, tol=TOL, rfun=_scaled(cell, (1 / (1 - eps) + 1) / 2)), kind)
        fd = (Jp - Jm) / (2 * eps)
        assert s[cell] == pytest.approx(fd, rel=2e-3, abs=1e-6 * abs(A.value(b, kind)))


@pytest.mark.parametrize("kind,f", CASES)
def test_addition_map_is_the_conductance_derivative(kind, f):
    m = _loop()
    b = A.forward(m, INJ, f, tol=TOL)
    s = A.maps(b, kind, A.adjoint(b, kind, tol=TOL))
    an = A.add_net(m)
    for cell in ((1, 8, 12), (1, 4, 12), (0, 6, 10)):                   # in the slot, its end, beside the strip
        assert m.lab[cell] < 0 and an[cell] >= 0
        m2 = _loop()
        m2.lab[cell], m2.cov[cell] = an[cell], 1.0
        rho = 1e-4
        Jp = A.value(A.forward(m2, INJ, f, tol=TOL, rfun=_scaled(cell, 1 / rho)), kind)
        Jm = A.value(A.forward(m2, INJ, f, tol=TOL, rfun=_scaled(cell, -1 / rho)), kind)
        fd = (Jp - Jm) / (2 * rho)
        assert s[cell] == pytest.approx(fd, rel=2e-2, abs=1e-5 * abs(A.value(b, kind)))
    # a pixel with no copper beside it adds nothing at first order; terminals are not editable
    assert s[0, 15, 0] == 0.0
    assert np.isnan(s[0, 7, 2])


def test_closing_the_slot_lowers_R_near_dc_and_L_as_predicted():
    """Where the objective is variational (R near DC, L at the edge band) the sign of a slot-closing pixel is right;
    at 1 MHz the R map's first order is not (the bridge's current saturates: docs in the module)."""
    for kind, f in (("R", 1e3), ("L", 3e7)):
        m = _loop()
        b = A.forward(m, INJ, f, tol=TOL)
        s = A.maps(b, kind, A.adjoint(b, kind, tol=TOL))
        cell = (1, 8, 12)
        assert s[cell] < 0
        m.lab[cell], m.cov[cell] = m.nets.index("GND"), 1.0
        assert A.value(A.forward(m, INJ, f, tol=TOL), kind) < A.value(b, kind)


def test_csw_estimates_bracket_a_re_solve():
    from haslam.em.static import Stack
    m = _loop()
    st = A.static_solve(m, Stack([0.0, 0.2e-3], [4.5]), [0.2e-3, 0.0], "S")
    s = A.static_map(m, st)
    assert st.C > 0
    # removing a strip edge cell: the estimate -q^2 P_rr overstates the exact -q^2 / (P^-1)_rr
    cell = (0, 7, 10)
    m.lab[cell] = -1
    C1 = A.static_solve(m, st.es.stack, st.es.z, "S", es=st.es).C
    m.lab[cell] = m.nets.index("S")
    assert C1 < st.C and -s[cell] <= (C1 - st.C) * 1.0001
    # adding a strip cell: (1 - V)^2 / P_rr understates the exact (1 - V)^2 / S_r
    cell = (0, 6, 10)
    assert m.lab[cell] < 0
    m.lab[cell] = m.nets.index("S")
    C2 = A.static_solve(m, st.es.stack, st.es.z, "S", es=st.es).C
    assert C2 > st.C and 0 < s[cell] <= (C2 - st.C) * 1.0001


def test_png_writer(tmp_path):
    m = _loop()
    b = A.forward(m, INJ, 1e6, tol=1e-8)
    s = A.maps(b, "R", A.adjoint(b, "R"))
    p = A.render({"R_loop": s}, m.lab, str(tmp_path / "x.png"))
    data = open(p, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) > 100
