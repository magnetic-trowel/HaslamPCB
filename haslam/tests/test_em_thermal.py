# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.thermal against closed forms."""
import numpy as np
import pytest
from scipy.special import k0
from shapely.geometry import box

from haslam.em import thermal as TH
from haslam.em.mesh import Layer, Mesh


@pytest.mark.parametrize("padding", [0, 3, 10])
def test_outline_and_slot_limit_the_thermal_domain(padding):
    from types import SimpleNamespace
    from haslam.excite.heat import _substrate_mask

    # The slot splits two 5 x 5 mm islands. Only the left one receives 10 mW.
    left = box(0, 0, 5, 5)
    outline = box(0, 0, 11, 5).difference(box(5, -1, 6, 6))
    m = Mesh.over(-padding, -padding, 11 + padding, 5 + padding, 1.0,
                  [Layer("F.Cu", 1.5, .035), Layer("B.Cu", 0, .035)])
    substrate = _substrate_mask(m, SimpleNamespace(outline=[outline], footprints=[]))
    th = TH.Thermal(m, [1.5], h=10., substrate=substrate)
    assert th.A.shape == (100, 100)
    heated = m.cells_in(left)
    q = np.zeros(m.lab.shape)
    q[:, heated] = .01 / 50
    assert th.solve(q)[:, heated] == pytest.approx(np.full((2, 25), 20.))
    assert th.variant(h=20.).solve(q)[:, heated] == pytest.approx(np.full((2, 25), 10.))
    assert not th.solve(q)[:, ~heated].any()


def test_point_source_on_a_cooled_copper_sheet_follows_k0():
    """A copper sheet cooled on both faces: T(r) = P / (2 pi k t) K0(r / lam), lam = sqrt(k t / (2 h))."""
    p, half = 1.0, 150.0
    m = Mesh.over(-half, -half, half, half, p, [Layer("C", 0, 0.035, 1)])
    m.rect(0, "X", -half, -half, half, half)
    th = TH.Thermal(m, [], h=10.0, k_fr4=0.0)
    Q = np.zeros(m.lab.shape)
    j, i = m.cell(0.0, 0.0)
    Q[0, j, i] = 1.0
    T = th.solve(Q)[0]
    kt = TH.K_CU * 35e-6
    lam = np.sqrt(kt / (2 * 10.0))
    for r in (5.0, 10.0, 30.0):
        jj, ii = m.cell(r, 0.0)
        ref = 1.0 / (2 * np.pi * kt) * k0(r * 1e-3 / lam)
        assert T[jj, ii] == pytest.approx(ref, rel=0.03), r


def test_uniform_heat_on_a_two_layer_board_leaves_through_both_faces():
    """Uniform heating of a large board: dT = q / (2 h) once conduction through it is negligible."""
    m = Mesh.over(0, 0, 100, 100, 2.0, [Layer("T", 1.6, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(0, "A", 0, 0, 100, 100)
    m.rect(1, "B", 0, 0, 100, 100)
    th = TH.Thermal(m, [1.6], h=10.0)
    q = 100.0                                    # W/m^2 into the top layer
    Q = np.zeros(m.lab.shape)
    Q[0] = q * (2e-3) ** 2
    T = th.solve(Q)
    # the centre of a finite board: within a few per cent of the infinite one (edges cool only by the faces)
    c = T[:, 25, 25]
    assert c.mean() == pytest.approx(q / (2 * 10.0), rel=0.05)
    assert c[0] > c[1]                           # the heated face is warmer, by q/2 through the laminate


def test_a_cold_plate_under_the_board_takes_the_heat_and_sets_its_temperature():
    """A plate bolted under a heated board with conductance G per cell: far stronger than the air, the board
    settles at the plate's temperature plus q / G per cell (the heat that crosses the interface)."""
    m = Mesh.over(0, 0, 50, 50, 2.0, [Layer("T", 1.6, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(0, "A", 0, 0, 50, 50)
    m.rect(1, "B", 0, 0, 50, 50)
    ny, nx = m.lab.shape[1:]
    g = 0.05                                     # W/K per 2 mm cell: 12500 W/m^2/K, a thermal pad on aluminium
    q = 1e-3                                     # W into every top cell
    Q = np.zeros(m.lab.shape)
    Q[0] = q
    free = TH.Thermal(m, [1.6], h=10.0).solve(Q)
    th = TH.Thermal(m, [1.6], h=10.0, sinks=[(1, np.full((ny, nx), g))])
    T = th.solve(Q, t_sinks=[15.0])              # the plate 15 K above ambient
    assert free[:, 12, 12].mean() == pytest.approx(q / 4e-6 / 20.0, rel=0.05)   # still air: q/(2h), 12.5 K
    assert T[1, 12, 12] == pytest.approx(15.0 + q / g, rel=0.1)
    assert T[0, 12, 12] > T[1, 12, 12]           # the heat crosses the laminate to reach the plate


def _pad_rise(p, gap, sw, mode):
    """Mean rise of a 2 mm pad carrying 1 W in a 20 mm pour: solid, the relief's true copper, or the relief lumped."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    pad = box(-1, -1, 1, 1)
    ring = pad.buffer(gap, join_style=2).difference(pad)
    w = sw / 2
    spokes = unary_union([box(1, -w, 1 + gap, w), box(-1 - gap, -w, -1, w), box(-w, 1, w, 1 + gap), box(-w, -1 - gap, w, -1)])
    m = Mesh.over(-10, -10, 10, 10, p, [Layer("C", 0, 0.035, 1)])
    if mode == "true":
        m.paint(0, "X", box(-10, -10, 10, 10).difference(ring).union(spokes))
    else:
        m.rect(0, "X", -10, -10, 10, 10)
    cut, links = (), ()
    if mode == "lumped":
        cut = [(0, m.cells_in(ring))]
        ends = (((0.85, 0), (1 + gap + p, 0)), ((-0.85, 0), (-1 - gap - p, 0)), ((0, 0.85), (0, 1 + gap + p)), ((0, -0.85), (0, -1 - gap - p)))
        links = [lk for a, z in ends for lk in TH.spoke_links(m, 0, sw, a, z, gap)]
    padm = m.cells_in(pad)
    Q = np.zeros(m.lab.shape)
    Q[0][padm] = 1.0 / padm.sum()
    return TH.Thermal(m, [], h=10.0, k_fr4=1e-6, cut=cut, links=links).solve(Q)[0][padm].mean()


@pytest.mark.parametrize("gap,sw", [(0.25, 0.3), (0.5, 0.5)])
def test_a_lumped_thermal_relief_matches_the_resolved_copper(gap, sw):
    """Four spokes between a pad and its pour: what they add to the pad's rise over a solid connection, lumped at
    the evaluator's 0.25 mm pitch, against the relief's own copper resolved at 0.05 mm."""
    truth = _pad_rise(0.05, gap, sw, "true") - _pad_rise(0.05, gap, sw, "solid")
    lumped = _pad_rise(0.25, gap, sw, "lumped") - _pad_rise(0.25, gap, sw, "solid")
    assert truth > 20                                     # 1 W through four spokes: tens of kelvin
    assert lumped == pytest.approx(truth, rel=0.12)


def test_a_cooling_variant_solved_on_the_base_factor_matches_its_own_factorization():
    """Other surface cooling and sink conductance: the CG solve on the base factorization equals a fresh one."""
    m = Mesh.over(0, 0, 40, 30, 0.5, [Layer("T", 1.6, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(0, "A", 0, 0, 25, 30)
    m.rect(1, "B", 10, 0, 40, 30)
    ny, nx = m.lab.shape[1:]
    mask = np.zeros((ny, nx))
    mask[:, nx // 2:] = 1.0
    Q = np.zeros(m.lab.shape)
    Q[0, ny // 2, nx // 4] = 0.5
    base = TH.Thermal(m, [1.6], h=12.0, sinks=[(1, 0.01 * mask)])
    for h, g, t in ((8.0, 0.002, 5.0), (20.0, 0.05, -3.0)):
        fresh = TH.Thermal(m, [1.6], h=h, sinks=[(1, g * mask)]).solve(Q, t_sinks=[t])
        var = base.variant(h=h, sinks=[(1, g * mask)]).solve(Q, t_sinks=[t])
        assert np.allclose(var, fresh, rtol=1e-6, atol=1e-6)


def test_via_barrel_conducts_through_its_annulus():
    """A via's barrel between two layers: k_cu pi (d + t) t / gap, t the IPC-6012 class 2 plating
    (haslam.materials; it was pi d t at 25 um)."""
    from haslam import materials as MAT
    m = Mesh.over(0, 0, 4, 4, 1.0, [Layer("T", 1.6, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.via(2.5, 2.5, [0, 1], "A", drill=0.3)
    th = TH.Thermal(m, [1.6], h=10.0, k_fr4=0.0, k_fr4_in=0.0)
    j, i = m.cell(2.5, 2.5)
    a, b = th.idx[0, j, i], th.idx[1, j, i]
    g = -th.A[a, b]
    assert g == pytest.approx(TH.K_CU * MAT.barrel_area_mm2(0.3, 0.020) * 1e-6 / 1.6e-3, rel=1e-9)
    assert MAT.VIA_PLATING_MM == 0.020 and TH.H_AIR == 10.0


def _board_with_part(vias, pitch=0.25):
    """A 2-layer 40 x 40 mm board, both layers a ground pour, with a 3 x 3 mm QFN-like part at the centre: a 1.6 mm
    exposed pad on the pour (a gap of 0.3 mm around it, joined by four 0.3 mm necks) and four 0.25 mm signal pins on
    islands of their own; `vias` through-vias in the exposed pad."""
    from shapely.geometry import box
    m = Mesh.over(-20, -20, 20, 20, pitch, [Layer("T", 1.6, 0.035, 1), Layer("B", 0, 0.035, 1)])
    ep = box(-0.8, -0.8, 0.8, 0.8)
    pins = [box(x - 0.125, -1.5, x + 0.125, -1.2) for x in (-0.75, -0.25, 0.25, 0.75)]
    m.paint(0, "GND", box(-20, -20, 20, 20).difference(box(-1.1, -1.6, 1.1, 1.1)).union(ep)
            .union(box(-0.15, 0.8, 0.15, 1.1)).union(box(-1.1, -0.15, -0.8, 0.15)).union(box(0.8, -0.15, 1.1, 0.15)))
    for k, p in enumerate(pins):
        m.paint(0, f"S{k}", p)
    m.rect(1, "GND", -20, -20, 20, 20)
    for x, y in vias:
        m.via(x, y, [0, 1], "GND", drill=0.3)
    cells = [(0, j, i) for j, i in zip(*np.nonzero(m.cells_in(ep)))]
    for p in pins:
        cells += [(0, j, i) for j, i in zip(*np.nonzero(m.cells_under(0, p)))]
    return m, cells


def test_a_junction_sits_its_link_above_the_mean_of_its_cells():
    """Heat into a junction joined to n cells by G / n each: T_J = mean(T_cells) + P / G (the network's own balance)."""
    m, cells = _board_with_part([])
    G = 1 / 16.0
    th = TH.Thermal(m, [1.6], junctions=[(cells, G, 0.0)])
    T, TJ = th.solve_j(np.zeros(m.lab.shape), [0.5])
    mean = np.mean([T[c] for c in cells])
    assert TJ[0] == pytest.approx(mean + 0.5 / G, rel=1e-6)


def test_vias_under_the_exposed_pad_cool_the_junction():
    """The heat path decides the junction: five vias in the exposed pad lower T_J by several kelvin (1 W, R_jp 5 K/W),
    and all the junction's heat leaves through its pads (the split among them is the network's)."""
    out = {}
    for name, vias in (("none", []), ("five", [(0, 0), (-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5)])):
        m, cells = _board_with_part(vias)
        th = TH.Thermal(m, [1.6], junctions=[(cells, 1 / 5.0, 0.0)])
        T, TJ = th.solve_j(np.zeros(m.lab.shape), [1.0])
        G = 1 / 5.0 / len(cells)
        out[name] = (TJ[0], sum(G * (TJ[0] - T[c]) for c in cells))
    assert out["none"][0] - out["five"][0] > 3.0
    assert out["none"][1] == pytest.approx(1.0, rel=1e-6) and out["five"][1] == pytest.approx(1.0, rel=1e-6)


def test_a_junction_variant_solved_on_the_base_factor_matches_its_own_factorization():
    m, cells = _board_with_part([(0, 0)], pitch=0.5)
    base = TH.Thermal(m, [1.6], h=10.0, junctions=[(cells, 1 / 20.0, 0.0)])
    own = TH.Thermal(m, [1.6], h=12.0, junctions=[(cells, 1 / 8.0, 0.01)])
    v = base.variant(h=12.0, junctions=[(1 / 8.0, 0.01)])
    Q = np.zeros(m.lab.shape)
    Q[1, 3, 3] = 0.2
    a, b = v.solve_j(Q, [0.7]), own.solve_j(Q, [0.7])
    assert a[1][0] == pytest.approx(b[1][0], rel=1e-6)
    assert np.allclose(a[0], b[0], rtol=1e-6, atol=1e-9)


def test_a_copper_variant_solved_on_the_base_factor_matches_its_own_factorization():
    """Copper added on bare laminate (other sheet conductances, as a spreading probe adds): the CG solve on the base
    factorization equals the network factored with that sheet; the variant also carries the new sheet."""
    m = Mesh.over(0, 0, 40, 30, 0.5, [Layer("T", 1.6, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(0, "A", 0, 0, 25, 30)
    m.rect(1, "B", 10, 0, 40, 30)
    base = TH.Thermal(m, [1.6], h=12.0)
    sheet = base.g.copy()
    patch = m.cells_in(box(24, 10, 34, 20)) & (m.lab[0] < 0)
    assert patch.any()
    sheet[0][patch] += base.g_cu[0]
    own = TH.Thermal(m, [1.6], h=12.0, sheet=sheet)
    v = base.variant(sheet=sheet)
    Q = np.zeros(m.lab.shape)
    Q[0, 30, 20] = 0.5
    assert np.allclose(v.solve(Q), own.solve(Q), rtol=1e-7, atol=1e-9)
    assert np.array_equal(v.g, own.g) and base.variant(sheet=base.g).delta is None


def test_a_stitch_variant_matches_the_mesh_rebuilt_with_the_via():
    """A via added through both layers with its pad's copper (a stitch probe): the variant on the base factor equals
    the network of a mesh that carries the via and the copper."""
    import copy
    from types import SimpleNamespace
    m = Mesh.over(0, 0, 40, 30, 0.5, [Layer("T", 1.6, 0.035, 1), Layer("B", 0, 0.035, 1)])
    m.rect(0, "A", 0, 0, 25, 30)
    m.rect(1, "B", 10, 0, 40, 30)
    base = TH.Thermal(m, [1.6], h=12.0)
    via = SimpleNamespace(x=27.25, y=15.25, drill=0.3, layers=range(2))
    pad = m.cells_in(box(26.75, 14.75, 27.75, 15.75))
    sheet = base.g + (pad[None] & (m.lab < 0)) * base.g_cu[:, None, None]
    m2 = copy.copy(m)
    m2.vias, m2.lab = list(m.vias) + [via], m.lab.copy()
    m2.lab[:, pad] = 1
    own = TH.Thermal(m2, [1.6], h=12.0)
    v = base.variant(sheet=sheet, vias=[via])
    Q = np.zeros(m.lab.shape)
    Q[0, 30, 20] = 0.5
    assert np.allclose(v.solve(Q), own.solve(Q), rtol=1e-7, atol=1e-9)


def test_the_adjoint_sheet_gradient_matches_a_finite_difference():
    """dJ/dg of one cell (J = s T_J at the fixed point of heat P0 + s T_J) against re-solving with that cell's sheet
    conductance changed by a little."""
    m, cells = _board_with_part([(0, 0)], pitch=0.5)
    s, P0 = 0.004, 1.0
    th = TH.Thermal(m, [1.6], junctions=[(cells, 1 / 10.0, 0.0)])

    def J(th):
        T, TJ = th.solve_j(np.zeros(m.lab.shape), [P0])
        TJf = TJ[0] / (1 - s * TJ[0] / P0)             # one junction: the fixed point is linear in P0
        return s * TJf, T * (TJf / TJ[0]), TJf
    J0, T, _ = J(th)
    lam, _ = th.solve_shifted(np.zeros(th.shape), [s], d_j=[s])
    grad = th.sheet_gradient(T, lam)
    for c in [(0, *m.cell(2.0, 0.0)), (1, *m.cell(0.0, 3.0))]:
        dg = th.g[c] * 1e-4
        g = th.g.copy()
        g[c] += dg
        th2 = TH.Thermal(m, [1.6], junctions=[(cells, 1 / 10.0, 0.0)], sheet=g)
        J1 = J(th2)[0]
        assert (J1 - J0) / dg == pytest.approx(grad[c], rel=2e-3), c


def test_copper_value_falls_with_distance_from_the_heat_and_vanishes_far_away():
    """value_maps on a board with one hot part: d cost / d copper is negative (copper lowers the part's loss), largest next
    to the part, smaller farther out, and nil where the copper has no thermal bearing on the part (far away); the cost map
    is the temperature map times d loss / d T_J."""
    from haslam.excite.heat import value_maps
    m, cells = _board_with_part([(0, 0)], pitch=0.5)
    s = 0.003
    th = TH.Thermal(m, [1.6], junctions=[(cells, 1 / 10.0, 0.0)])
    T, TJ = th.solve_j(np.zeros(m.lab.shape), [1.0])
    v = value_maps(th, T, TJ, [s], ["U1"], {"U1"})
    top = v["cost_W"]["T"][0]
    near, mid, far = (top[m.cell(x, 0.0)] for x in (2.0, 6.0, 19.0))
    assert near < mid < 0
    assert abs(far) < 0.05 * abs(near)
    assert np.allclose(v["cost_W"]["T"][0], s * v["T_J"]["T"][0], rtol=1e-6, atol=1e-15)
    v0 = value_maps(th, T, TJ, [s], ["U1"], {"U2"})          # a part outside the stage: no value anywhere
    assert not np.any(v0["cost_W"]["T"][0]) and not np.any(v0["T_J"]["B"][0])

def test_four_layers_factor_in_nested_dissection_and_agree_with_minimum_degree(monkeypatch):
    """From ND_LAYERS layers the network is factored in the geometric nested-dissection order (haslam.em.ordering):
    the same rises as SuperLU's MMD_AT_PLUS_A, to rounding, with a junction, a sink and a variant's CG."""
    layers = [Layer(n, z, 0.035, 1) for n, z in (("F", 1.6), ("In1", 1.2), ("In2", 0.4), ("B", 0.0))]
    m = Mesh.over(0, 0, 60, 40, 0.5, layers)
    m.rect(0, "A", 5, 5, 30, 20)
    m.rect(1, "G", 0, 0, 60, 40)
    m.rect(2, "P", 10, 10, 50, 30)
    m.rect(3, "B", 20, 5, 55, 35)
    cells = [(0, *m.cell(x, y)) for x in (10.0, 10.5, 11.0) for y in (10.0, 10.5)]
    sink = [(3, np.where(np.arange(m.nx)[None, :] > m.nx // 2, 0.01, 0.0) * np.ones((m.ny, 1)))]
    args = ([0.4, 0.8, 0.4],)
    kw = dict(h=10.0, sinks=sink, junctions=[(cells, 1 / 8.0, 0.0)])
    Q = np.zeros(m.lab.shape)
    Q[0, m.cell(40.0, 15.0)[0], m.cell(40.0, 15.0)[1]] = 0.3
    nd = TH.Thermal(m, *args, **kw)
    assert nd.perm is not None
    monkeypatch.setattr(TH, "ND_LAYERS", 99)
    mmd = TH.Thermal(m, *args, **kw)
    assert mmd.perm is None
    for a, b in ((nd, mmd), (nd.variant(h=14.0, junctions=[(1 / 4.0, 0.01)]), mmd.variant(h=14.0, junctions=[(1 / 4.0, 0.01)]))):
        (Ta, Ja), (Tb, Jb) = a.solve_j(Q, [1.0]), b.solve_j(Q, [1.0])
        assert np.abs(Ta - Tb).max() < 1e-9 * np.abs(Tb).max() and Ja[0] == pytest.approx(Jb[0], rel=1e-9)
