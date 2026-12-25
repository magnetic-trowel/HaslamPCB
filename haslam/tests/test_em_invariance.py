# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The raster may not see how copper lies on its grid: the same copper as drawn, turned and shifted by half a cell has the
same inductance, resistance, capacitance and heat path, at the closed forms' values. And measured coils."""
import numpy as np
import pytest
from shapely.affinity import rotate
from shapely.geometry import LineString, Point, box

from haslam import materials as MAT
from haslam.em import solve as ES
from haslam.em import thermal as TH
from haslam.em.mesh import Layer, Mesh
from haslam.em.static import Electrostatic, Stack

T = 0.035
PLACES = [(0.0, 0.0), (0.0, 0.5), (26.565, 0.0), (45.0, 0.5)]          # degrees, shift in cells


def _hj(w, h):
    """Hammerstad and Jensen (1980), a zero-thickness strip over a plane: L in nH/mm."""
    u = w / h
    fu = 6 + (2 * np.pi - 6) * np.exp(-(30.666 / u) ** 0.7528)
    return 0.2 * np.log(fu / u + np.sqrt(1 + 4 / u ** 2))


def _hj_C(w, h, er):
    """The same strip on a dielectric: C in pF/mm."""
    u = w / h
    a = 1 + np.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 + np.log(1 + (u / 18.1) ** 3) / 18.7
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    ee = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * b)
    return ee / (299792458.0 ** 2 * _hj(w, h) * 1e-6) * 1e9


def _track(m, l, a, b, w):
    """As haslam.em.kicad paints a track: a chain under 3 cells, copper from there."""
    if w < 3 * m.pitch:
        m.paint_line(l, "S", [a, b], w)
    else:
        m.paint(l, "S", LineString([a, b]).buffer(w / 2))


def _over_plane(w, h, p, n, place, margin):
    ang, off = np.radians(place[0]), place[1] * p
    c, s = np.cos(ang), np.sin(ang)
    up = lambda v: np.ceil(v / p) * p
    m = Mesh.over(-margin, -margin, up(n * c) + margin, up(n * s) + margin, p, [Layer("F", h + T, T, 1), Layer("B", 0, T, 1)])
    m.rect(1, "G", m.x0, m.y0, m.x0 + m.nx * p, m.y0 + m.ny * p)
    a = (off, off)
    b = (off + n * c, off + n * s)
    _track(m, 0, a, b, w)
    return m, a, b


def _loop_L(w, h, p, n, place, f=1e7):
    m, a, b = _over_plane(w, h, p, n, place, 16 * p)
    for k, l, xy, net in (("a", 0, a, "S"), ("b", 0, b, "S"), ("ga", 1, a, "G"), ("gb", 1, b, "G")):
        m.terminal(k, l, xy=xy, net=net)
    m.part("b", "gb", R=1e-6)
    v, i = ES.potentials(m, {"a": 1.0, "ga": -1.0}, f, tol=1e-6)
    assert i["converged"]
    return (v["a"] - v["ga"]).imag / (2 * np.pi * f) * 1e9


@pytest.mark.parametrize("w, h, p", [(0.3, 0.2, 0.25), (0.5, 0.2, 0.25), (0.7, 0.2, 0.25), (0.76, 0.2, 0.25), (0.15, 0.1, 0.0625)])
def test_loop_inductance_does_not_depend_on_the_grid(w, h, p):
    """A track over its plane, per length (two lengths' difference). The chain of a track under 3 cells had its bars' mutual
    terms at raster width along a staircase: 0.5 mm read 18 % high along the grid and 27 % low at 45 degrees, so that a
    longer diagonal beat a shorter straight track. Now a thin track is within 3 % between places; one of 3 cells and
    more, whose edge the raster resolves to a cell, within 7 %. All read 3 to 13 % above the closed form: that is the
    current of an infinite frequency (a 2-D filament solution at 10 MHz is 6 % above it), and the raster holds the
    current uniform across a thin track."""
    n = 32 * p
    got = [(_loop_L(w, h, p, 2 * n, q) - _loop_L(w, h, p, n, q)) / n / _hj(w, h) for q in PLACES]
    assert max(got) / min(got) < (1.04 if w < 3 * p else 1.08), got
    assert 0.98 < min(got) and max(got) < 1.14, got


@pytest.mark.parametrize("w", [0.5, 0.76, 1.0, 2.0])
def test_dc_resistance_does_not_depend_on_the_grid(w):
    """0.76 mm at 45 degrees read a third high (its edge bars at the lower coverage of their two cells)."""
    p, got = 0.25, []

    def R(n, place):
        m, a, b = _over_plane(w, 0.2, p, n, place, 2.0)
        d = np.subtract(b, a) / n * 1e-3
        for k, q in (("a", a), ("b", b)):
            m.terminal(k, 0, geom=LineString([q, q + d]).buffer(w / 2), net="S")
        v, _ = ES.potentials(m, {"a": 1.0, "b": -1.0}, 0.0)
        return (v["a"] - v["b"]).real
    for q in PLACES:
        got.append((R(20, q) - R(10, q)) / (10 * MAT.RHO_CU_OHM_MM / (w * T)))
    assert 0.95 < min(got) and max(got) < 1.05, got


@pytest.mark.parametrize("w", [0.25, 0.5, 0.7, 0.76, 1.0])
def test_capacitance_sees_the_tracks_width(w):
    """A track under 3 cells was one cell wide to the field: 0.7 mm had the capacitance of 0.25 mm (0.43 x)."""
    def C(n, ang):
        m, _, _ = _over_plane(w, 0.2, 0.25, n, (ang, 0.5), 3.0)
        es = Electrostatic(m, Stack([0, 0.2e-3], [4.5]), [0.2e-3, 0.0])
        return es.capacitance(["S"])[0]["S"]["S"] * 1e12
    got = [(C(16, ang) - C(8, ang)) / 8 / _hj_C(w, 0.2, 4.5) for ang in (0.0, 45.0)]
    assert 0.75 < min(got) and max(got) < 1.1, got
    assert max(got) / min(got) < 1.14, got


def test_a_thin_slot_in_the_plane_is_there():
    """A 0.2 mm slot across the return path, 6 mm long, at 0.25 mm: it added nothing where it fell inside a row of cells.
    It costs about as much wherever the grid lies and however it is turned, and as much as at half the pitch."""
    def L(slot, p, off=0.0, ang=0.0):
        m = Mesh.over(-4, -5, 8, 5, p, [Layer("F", 0.2 + T, T, 1), Layer("B", 0, T, 1)])
        g = box(-4, -5, 8, 5)
        if slot:
            g = g.difference(rotate(box(2 + off - slot / 2, -3, 2 + off + slot / 2, 3), ang))
        m.paint(1, "G", g)
        m.paint(0, "S", box(0, -0.5, 4, 0.5))
        for k, l, x, net in (("a", 0, 0.1, "S"), ("b", 0, 3.9, "S"), ("ga", 1, 0.1, "G"), ("gb", 1, 3.9, "G")):
            m.terminal(k, l, xy=(x, 0), net=net)
        m.part("b", "gb", R=1e-6)
        v, _ = ES.potentials(m, {"a": 1.0, "ga": -1.0}, 1e7, tol=1e-6)
        return (v["a"] - v["ga"]).imag / (2e7 * np.pi) * 1e9
    solid = L(0, 0.25)
    fine = L(0.2, 0.125) - L(0, 0.125)
    for off, ang in ((0.0, 0.0), (0.0625, 0.0), (0.125, 0.0), (0.0, 45.0)):
        assert 0.6 * fine < L(0.2, 0.25, off, ang) - solid < 1.4 * fine, (off, ang)


def test_heat_does_not_cross_from_net_to_net_through_copper():
    """A tab on vias through a ground plane's 0.15 mm antipads: their cells touch at 0.25 mm, and the copper of the two
    nets conducted as one sheet (74 K/W; 81 at 0.0625 mm)."""
    def rise(p):
        m = Mesh.over(0, 0, 20, 20, p, [Layer("F", 1.5, T, 1), Layer("G", 1.3, T, 1)])
        at = [(8.5 + i, 8.5 + j) for i in range(4) for j in range(4)]
        g = box(0, 0, 20, 20)
        for x, y in at:
            g = g.difference(Point(x, y).buffer(0.45))
        m.paint(1, "GND", g)
        m.paint(0, "VIN", box(7, 7, 13, 13))
        for x, y in at:
            m.via(x, y, [0, 1], "VIN", 0.3)
            m.paint(1, "VIN", Point(x, y).buffer(0.3))
        c = m.lab[0] >= 0
        Q = np.zeros(m.lab.shape)
        Q[0][c] = 1 / c.sum()
        return TH.Thermal(m, [0.2], h=10.0).solve(Q)[0][c].mean()
    assert rise(0.25) == pytest.approx(rise(0.1), rel=0.03)


# Elliptical spiral coils on a board, 35 um copper: track width = gap mm, turns, inner minor axis mm, then (inner major
# axis mm, measured uH). doi:10.3390/bioengineering10020151 (CC BY 4.0).
COILS = [(0.2, 10, 5.0, [(12.5, 1.63), (25.0, 2.66)]), (0.3, 10, 10.0, [(10.0, 1.85), (50.0, 5.41)]),
         (0.4, 12, 12.0, [(12.0, 3.40), (60.0, 9.08)])]


@pytest.mark.parametrize("w, turns, di, dj, L", [(w, n, di, dj, L) for w, n, di, m in COILS for dj, L in m])
def test_measured_coils(w, turns, di, dj, L):
    """Every angle to the grid in one conductor, track and gap two cells wide: within 9 % of the measurement (a filament
    Neumann integral over the same spiral reads 1 to 6 % above it) and 2.5 % of that integral."""
    th = np.linspace(0, 2 * np.pi * turns, 720 * turns + 1)
    g = 2 * w * th / (2 * np.pi) + w / 2
    xy = np.c_[(dj / 2 + g) * np.cos(th), (di / 2 + g) * np.sin(th)]
    P = xy[::12]
    d, c = np.diff(P, axis=0), (P[1:] + P[:-1]) / 2
    ln = np.hypot(*d.T)
    r = np.hypot(*(c[:, None] - c[None]).T)
    np.fill_diagonal(r, np.inf)
    q = ln / (0.2235 * (w + T))
    neumann = ((d @ d.T / r).sum() + (2 * ln * (np.arcsinh(q) - np.sqrt(1 + q ** -2) + 1 / q)).sum()) * 1e-4
    a, b = np.abs(xy).max(axis=0) + w
    m = Mesh.over(-a, -b, a, b, w / 2, [Layer("T", 0, T, 1)])
    m.paint(0, "A", LineString(xy[::4]).buffer(w / 2, cap_style=2))
    m.terminal("i", 0, xy=xy[4])
    m.terminal("o", 0, xy=xy[-5])
    m.port("p", "i", "o")
    got = float(ES.solve(m, [1e6])["L"][0, 0, 0]) * 1e6
    assert got == pytest.approx(neumann, rel=0.025)
    assert got == pytest.approx(L, rel=0.09)
