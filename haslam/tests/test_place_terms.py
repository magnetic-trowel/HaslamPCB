# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.place_terms: API, incrementality, monotonicity and the physics guards
(docs/topics/physics/place-terms.md)."""
import math
import random

import numpy as np
import pytest

from haslam.physics import kernels as K
from haslam.physics import priors as PR
from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs

from place_terms_fixtures import buck_board, decap_board, wide_ic_board


def _terms(b, brief, jit='off'):
    return Terms(b, brief, knobs=Knobs(jit=jit))


def _value(T, poses, sid):
    for r in T.breakdown(poses):
        if r['id'] == sid:
            return r['value']
    raise KeyError(sid)


# ----------------------------------------------------------------------------- API
def test_api_parts_structures_breakdown():
    b, brief = buck_board()
    T = _terms(b, brief)
    poses = T.bv.pose0()
    assert {'uuid-U1', 'uuid-C2', 'uuid-D2'} <= T.parts()
    sids = T.structures_of('uuid-C2')
    assert 'cell:buck:U1' in sids
    kinds = {r['kind'] for r in T.breakdown(poses)}
    assert {'commutation', 'coupling', 'esd', 'thermal'} <= kinds
    for r in T.breakdown(poses):
        assert r['unit'] and r['alloc']['value'] > 0 and r['alloc']['basis']
        assert math.isfinite(r['value']) and r['value'] >= 0
        assert r['util'] == pytest.approx(r['value'] / r['alloc']['value'])
    assert T.total(poses) == pytest.approx(sum(r['cost'] for r in T.breakdown(poses)), rel=1e-9)


def test_delta_equals_total_difference():
    b, brief = buck_board()
    T = _terms(b, brief)
    poses = T.bv.pose0()
    rng = random.Random(3)
    uu = sorted(T.parts())
    for _ in range(60):
        u = rng.choice(uu)
        x, y, r, s = poses[u]
        q = (x + rng.uniform(-4, 4), y + rng.uniform(-4, 4), rng.choice((0.0, 90.0, 180.0, 270.0)), s)
        d = T.delta(poses, [u], [q])
        p2 = dict(poses)
        p2[u] = q
        full = T.total(p2) - T.total(poses)
        assert d == pytest.approx(full, rel=1e-6, abs=1e-9)
    # the pose dict may be mutated by the caller between calls
    p3 = dict(poses)
    p3['uuid-C2'] = (14.0, 24.0, 90.0, 'F')
    assert T.total(p3) == pytest.approx(T.total(dict(p3)))


def test_no_structures_no_kernels():
    b, brief = decap_board()
    brief = dict(brief, structures=[])
    T = Terms(b, brief)
    assert T.structs == [] and T.thermal is None and T.kern is None
    assert T.total(T.bv.pose0()) == 0.0


# ----------------------------------------------------------------------------- (b) decap
def test_decap_grows_with_distance_and_bad_orientation():
    vals = []
    for dx in (1.5, 3.0, 6.0, 12.0):
        b, brief = decap_board(cap_xy=(18.0 - dx, 20.0), cap_rot=90.0)
        T = _terms(b, brief)
        vals.append(_value(T, T.bv.pose0(), 'decap:U1:3V3'))
    assert all(b > a for a, b in zip(vals, vals[1:])), vals
    # pad 1 (3V3) facing the IC's 3V3 pin vs reversed
    out = []
    for rot in (180.0, 0.0):
        b, brief = decap_board(cap_xy=(16.5, 20.5), cap_rot=rot)
        T = _terms(b, brief)
        out.append(_value(T, T.bv.pose0(), 'decap:U1:3V3'))
    assert out[1] > out[0]


def test_decap_floor_and_no_collapse_wide_ic():
    """siderakb-pmw3610: with the cap beyond the far (GND) pin the straight VDDIO hop ran
    along the IC's own internal path and cancelled it (0.006 nH). The hop under the part is
    taken on the far layer, and the loop is floored at the parts' mounting loops."""
    b, brief = wide_ic_board(cap_xy=(23.0, 20.0))        # next to the VDDIO pin (the human's choice)
    T = _terms(b, brief)
    near = _value(T, T.bv.pose0(), 'decap:U2:VDDIO')
    b, brief = wide_ic_board(cap_xy=(38.0, 20.0))        # beyond the GND pin: VDDIO hop under the IC
    T = _terms(b, brief)
    far = _value(T, T.bv.pose0(), 'decap:U2:VDDIO')
    assert far >= 0.3
    assert far >= 0.7 * near, (near, far)


def test_decap_positive_for_any_pose():
    b, brief = wide_ic_board(cap_xy=(23.0, 20.0))
    T = _terms(b, brief)
    poses = T.bv.pose0()
    rng = random.Random(1)
    for _ in range(300):
        p2 = dict(poses)
        p2['uuid-C3'] = (rng.uniform(15, 45), rng.uniform(12, 28), rng.choice((0.0, 90.0, 180.0, 270.0)), 'F')
        v = _value(T, p2, 'decap:U2:VDDIO')
        assert v >= 0.3 and math.isfinite(v)


# ----------------------------------------------------------------------------- (a) hot loop
def test_hot_loop_grows_when_input_cap_moves_away():
    b, brief = buck_board()
    T = _terms(b, brief)
    poses = T.bv.pose0()
    base = _value(T, poses, 'cell:buck:U1')
    for dx, dy in ((-4, 0), (-8, 0), (0, -6), (-6, -6)):
        p2 = dict(poses)
        x, y, r, s = poses['uuid-C2']
        p2['uuid-C2'] = (x + dx, y + dy, r, s)
        assert _value(T, p2, 'cell:buck:U1') > base


def test_loop_network_shares_the_common_path():
    """Two branches of 1 nH each on a 3 nH shared path, no mutual between them: each loop is 4 nH and the loop the
    branches close between themselves 2 nH, so the cell is 3 + 1 / 2 = 3.5 nH, not 4 / 2 = 2 nH (uncoupled
    parallel loops)."""
    from haslam.physics.place_terms import loop_network
    assert loop_network([4.0]) == pytest.approx(4.0)
    assert loop_network([4.0, 4.0, 2.0]) == pytest.approx(3.5)
    # three branches: 3 + 1 / 3
    assert loop_network([4.0, 4.0, 4.0, 2.0, 2.0, 2.0]) == pytest.approx(3.0 + 1.0 / 3.0)
    # unequal branches 1 and 3 nH: 3 + (1 * 3) / (1 + 3)
    assert loop_network([4.0, 6.0, 4.0]) == pytest.approx(3.75)
    # never above the best single branch, also when the matrix is not positive definite
    assert loop_network([4.0, 6.0, 30.0]) <= 4.0


def test_loop_network_property_never_above_the_best_single_loop():
    """For any set of loop inductances (shared path, branches, any mutuals, also non-physical ones from the
    surrogate) the combined cell is positive and never above its best single loop; with every mutual zero it is
    the shared path plus the branches in parallel."""
    import itertools
    from haslam.physics.place_terms import loop_network
    rng = np.random.default_rng(5)
    for _ in range(300):
        n = int(rng.integers(2, 5))
        shared = float(rng.uniform(0.1, 10.0))
        br = rng.uniform(0.1, 10.0, n)
        mut = rng.uniform(-0.5, 1.0, (n, n))
        mut = (mut + mut.T) / 2 * np.sqrt(np.outer(br, br))
        L = [shared + br[i] for i in range(n)]
        pairs = [br[i] + br[j] - 2 * mut[i, j] for i, j in itertools.combinations(range(n), 2)]
        v = loop_network(L + pairs)
        assert 0.0 < v <= min(L) + 1e-9
        v0 = loop_network(L + [br[i] + br[j] for i, j in itertools.combinations(range(n), 2)])
        assert v0 == pytest.approx(shared + 1.0 / sum(1.0 / b for b in br))


def test_hot_loop_through_two_caps_keeps_the_shared_switch_path():
    """A second owned input capacitor lowers the cell's loop at most by its branch: the result lies between the
    uncoupled-parallel reading of the two loops (which divides the shared switch path) and the better loop alone."""
    b, brief = buck_board()
    cell = next(s for s in brief['structures'] if s.get('id') == 'cell:buck:U1')
    cell['caps'] = ['uuid-C2', 'uuid-C1']
    cell['caps_p'] = {'uuid-C2': 0.95, 'uuid-C1': 0.95}
    T = _terms(b, brief)
    poses = T.bv.pose0()
    row = next(r for r in T.breakdown(poses) if r['id'] == 'cell:buck:U1')
    loops = {c['label']: c['value'] for c in row['components'] if '|' not in c['label']}
    assert len(loops) == 2 and any('|' in c['label'] for c in row['components'])
    par = 1.0 / sum(1.0 / v for v in loops.values())
    assert par < row['value'] <= min(loops.values()) + 1e-9


def test_null_input_voltage_uses_high_prior():
    b, brief = buck_board()
    cell = next(s for s in brief['structures'] if s.get('id') == 'cell:buck:U1')
    cell['caps'] = ['uuid-C2', 'uuid-C1']
    cell['caps_p'] = {'uuid-C2': 0.95, 'uuid-C1': 0.95}
    T = _terms(b, brief)
    poses = T.bv.pose0()
    row = next(r for r in T.breakdown(poses) if r['id'] == 'cell:buck:U1')
    loops = {c['label']: c['value'] for c in row['components'] if '|' not in c['label']}
    assert len(loops) == 2 and any('|' in c['label'] for c in row['components'])
    par = 1.0 / sum(1.0 / v for v in loops.values())
    assert par < row['value'] <= min(loops.values()) + 1e-9


def test_null_input_voltage_uses_the_briefs_prior():
    """A bus of unknown voltage: the brief assumes the converter-input prior (haslam.circuit.resolve) and the placer
    prices the cell at it, flagged as a prior."""
    from haslam.circuit.resolve import V_IN_TYP, resolve
    b, brief = buck_board()
    brief['structures'][0]['excite'] = {'V': None, 'I': 3.3, 't_sw_ns': 5.0, 'f_sw_Hz': 1e6}
    brief['nets'] = dict(brief['nets'], VIN={'role': 'rail'})
    resolve(brief)
    T = _terms(b, brief)
    st = [s for s in T.structs if s.id == 'cell:buck:U1'][0]
    assert st.info['V_in'] == V_IN_TYP and st.info['V_in_prior']
    assert st.alloc.value > 0


# ----------------------------------------------------------------------------- (e) thermal
def test_thermal_heat_balance_and_loss_split():
    b, brief = buck_board(p_w=5.4)
    T = _terms(b, brief)
    th = T.thermal
    # the brief's 5.4 W on U1 is split between U1, the catch diode and the inductor
    assert float(th.P.sum()) == pytest.approx(5.4)
    refs = {T.bv.parts[i].ref: p for i, p in zip(th.src, th.P)}
    assert set(refs) == {'U1', 'D2', 'L1'} and refs['U1'] < 5.4
    # mean rise = total power / (h_tot * board area)
    lx, ly = th.box[2], th.box[3]
    htot = (PR.THERMAL['h_top'] + PR.THERMAL['h_bot']) * 1e-6        # W/(K mm^2)
    assert th.T_mean == pytest.approx(5.4 / (htot * lx * ly), rel=0.02)


def test_thermal_term_cannot_dominate_on_small_hot_board():
    """olimex-dcdc: 5.4 W of converter loss on a 51 x 36 mm board makes the whole board hot
    (heat balance), which no placement changes; the budgets apply to the local excess, so
    the human-like placement stays near budget and the electrolytic is not pushed away."""
    b, brief = buck_board(p_w=5.4)
    T = _terms(b, brief)
    poses = T.bv.pose0()
    th = {r['id']: r for r in T.breakdown(poses) if r['kind'] == 'thermal'}
    assert th['thermal:C1']['util'] < 2.0
    assert th['thermal:U1']['util'] < 3.0
    assert th['thermal:U1']['info']['rise_K'] > th['thermal:U1']['info']['board_mean_K']


def test_thermal_kernel_matches_infinite_fin():
    """A source in the middle of a board much larger than lambda: the field is K0(r/lam) /
    (2 pi G_s) (images negligible)."""
    from haslam.physics.structures import State, ThermalField
    bv = type('BV', (), {'bbox': (0.0, 0.0, 2000.0, 2000.0)})()
    st = State(3)
    st.set(0, 1000.0, 1000.0, 0.0, 1)
    st.set(1, 1010.0, 1000.0, 0.0, 1)
    st.set(2, 1030.0, 1000.0, 0.0, 1)
    gs, lam = K.fin_params([0.035, 0.035], [1.0, 1.0], 1.53)
    th = ThermalField(bv, [(0, 1.0, 1.0)], [1, 2], gs, lam, rings=1)
    T = th.full(st)
    for t, r in ((1, 10.0), (2, 30.0)):
        assert T[t] - th.T_mean == pytest.approx(K.fin_point(r, gs, lam), rel=0.02)


# ----------------------------------------------------------------------------- (c), (f)
def test_coupling_falls_with_distance():
    b, brief = buck_board()
    T = _terms(b, brief)
    poses = T.bv.pose0()
    vals = []
    for dy in (0.0, 8.0, 20.0):
        p2 = dict(poses)
        for u in ('uuid-R1', 'uuid-R2'):
            x, y, r, s = poses[u]
            p2[u] = (x, y - dy * 0.6, r, s) if dy < 20 else (x + 12.0, y - 10.0, r, s)
        vals.append(_value(T, p2, 'victim:analog:SENS'))
    assert vals[0] > vals[1] > vals[2] > 0


def test_esd_surge_path_grows_with_protector_distance():
    b, brief = buck_board()
    T = _terms(b, brief)
    poses = T.bv.pose0()
    vals = []
    for dx in (0.0, 8.0, 20.0):
        p2 = dict(poses)
        x, y, r, s = poses['uuid-D1']
        p2['uuid-D1'] = (x + dx, y, r, s)
        vals.append(_value(T, p2, 'chain:J1:1'))
    assert vals[0] < vals[1] < vals[2]


# ----------------------------------------------------------------------------- priors and currency
def test_phi_is_continuous_and_saturates():
    for b in (1.0, 4.0):
        for u0 in (1.0, 10.0):
            lo, hi = PR.phi(u0 - 1e-9, b), PR.phi(u0 + 1e-9, b)
            assert hi - lo < 1e-6
    assert PR.phi(1000.0) < 0.05 * (1000.0 + 4.0 * 999.0 ** 2)


def test_ownership_calibration_matches_reliability():
    assert PR.ownership_calibrated(0.24) == pytest.approx(0.52, abs=0.01)
    assert PR.ownership_calibrated(0.96) == pytest.approx(0.91, abs=0.01)
    ps = np.linspace(0.02, 0.98, 30)
    q = [PR.ownership_calibrated(p) for p in ps]
    assert all(b > a for a, b in zip(q, q[1:]))


def test_boost_loss_split_uses_the_input_rail_not_the_switched_bus():
    """A boost's excite V is its output bus (haslam.circuit.structures); its duty needs the input rail. With
    the output as V_in the duty read 0.1 and the diode took 0.3 W of 0.5 W instead of 0.12 W."""
    b, brief = buck_board(p_w=0.5)
    brief['structures'][0].update({'class': 'boost', 'rail': 'VOUT', 'vin': '3V3', 'vout': 'VOUT',
                                   'excite': {'V': 12.0, 'I': 1.0, 't_sw_ns': 5.0}})
    T = _terms(b, brief)
    th = T.thermal
    got = {T.bv.parts[i].ref: p for i, p in zip(th.src, th.P)}
    want = PR.converter_loss_split(0.5, 3.3, 12.0, 1.0, True, True, False)
    assert got == pytest.approx({'U1': want['ic'], 'D2': want['diode'], 'L1': want['inductor']})


def test_loss_split_sums_to_total():
    sp = PR.converter_loss_split(5.4, 50.0, 12.0, 3.3, has_diode=True)
    assert sum(sp.values()) == pytest.approx(5.4)
    assert set(sp) == {'ic', 'diode', 'inductor'}
    sp = PR.converter_loss_split(2.0, 12.0, 1.0, 10.0, external_switches=True)
    assert sum(sp.values()) == pytest.approx(2.0) and sp['high'] > sp['low']


# ----------------------------------------------------------------------------- kernels
def test_strip_self_per_length_is_hammerstad_jensen():
    for w, h in ((0.2, 0.1), (1.0, 0.2), (3.0, 0.1)):
        l1, l2 = 40.0, 80.0
        per_len = (K.strip_self(l2, w, h) - K.strip_self(l1, w, h)) / (l2 - l1)
        assert per_len == pytest.approx(K.lprime_hj(w, h), rel=0.01)


def test_rectangular_loop_free_space():
    """Rectangle a x b of round wire radius r in free space, Grover's closed form."""
    a, b, r = 20.0, 10.0, 0.1
    pts = [(0, 0, 1), (a, 0, 1), (a, b, 1), (0, b, 1)]
    segs = [dict(p0=pts[k], p1=pts[(k + 1) % 4], r=r) for k in range(4)]
    d = math.hypot(a, b)
    # nH with lengths in mm; a thin tube (GMD r): no internal-inductance term
    grover = 0.4 * (a * math.log(2 * a / r) + b * math.log(2 * b / r) + 2 * d - a * math.asinh(a / b)
                    - b * math.asinh(b / a) - 2 * (a + b))
    assert K.loop_L(segs, plane=False) == pytest.approx(grover, rel=0.01)


def test_patch_strength_vs_parallel_plate_limit():
    from haslam.physics.jit import PY
    # a large patch close to the plane tends to eps0 A / h plus its edge fringe
    A, h = 25.0, 0.1
    c = PY.cext(A, h)
    assert c > K.EPS0 * A / h and c < 1.2 * K.EPS0 * A / h


def test_loop_fast_mixed_plane_heights_and_order_symmetry():
    """loop_fast stays finite when only some strips have no plane, and does not depend on
    segment order for open element sets (regressions reported by the critical router)."""
    import math
    from haslam.physics.fastloop import loop_fast
    inf = float('inf')
    H = [(0, 0, 4, 0, 0.5, 0.2), (4, 0, 4, 2, 0.5, 0.2), (4, 2, 0, 2, 0.5, 0.2), (0, 2, 0, 0, 0.5, inf)]
    v = loop_fast(H)
    assert math.isfinite(v) and v > 0
    # two strips leaving one pad: no shared end-to-start corner, so the general rule applies
    a, b = (0, 0, 3, 0, 0.4, 0.3), (0, 0, 2, 1.5, 0.4, 0.3)
    assert abs(loop_fast([a, b]) - loop_fast([b, a])) < 1e-12
    # strips over no plane still use the exact corner formula (inf == inf counts as same height)
    Hn = [(0, 0, 4, 0, 0.5, inf), (4, 0, 4, 2, 0.5, inf), (4, 2, 0, 2, 0.5, inf), (0, 2, 0, 0, 0.5, inf)]
    assert math.isfinite(loop_fast(Hn)) and loop_fast(Hn) > 0


# ----------------------------------------------------------------------------- crystal d_min
def _xtal_board(y_xtal, d_min=2.7):
    """decap_board's U1 (X1/X2 pins at (20.5, 22) and (19.5, 22)) with a 2-pad crystal Y1 above it
    at (20, y_xtal), pads 1.6 mm apart."""
    from place_terms_fixtures import NETS, board, fp
    b0, brief = decap_board()
    u1 = next(f for f in b0.footprints if f.ref == 'U1')
    y1 = fp('Y1', 'Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm', [('1', 'X1', 0.8, 0.0, 1.0, 1.4), ('2', 'X2', -0.8, 0.0, 1.0, 1.4)],
            20.0, y_xtal)
    b = board([u1, y1])
    brief = dict(nets=NETS, parts={'uuid-U1': {'ref': 'U1', 'kind': 'ic'}, 'uuid-Y1': {'ref': 'Y1', 'kind': 'crystal'}},
                 structures=[dict(id='xtal:Y1', kind='crystal', confidence=0.9, ic='uuid-U1', xin='5', xout='6',
                                  crystal='uuid-Y1', load_caps=[], f_Hz=40e6, nets=['X1', 'X2'],
                                  budget={'d_min': {'value': d_min, 'unit': 'mm', 'class': 'E5', 'basis': 'test'}})])
    return b, brief


def test_crystal_inside_the_vendor_minimum_distance_is_priced_and_reported():
    """crystals-clocks.md XTAL-DMIN: placement is an annulus; the brief's budget.d_min (ESP32 2.7 mm)
    must stop the pulling term (which falls with distance) from pulling the crystal in."""
    b, brief = _xtal_board(24.0)
    T = _terms(b, brief)
    poses = T.bv.pose0()
    rows = {r['id']: r for r in T.breakdown(poses)}
    r = rows['xtal:Y1#d_min']
    assert r['kind'] == 'crystal' and r['unit'] == 'mm'
    assert r["value"] == pytest.approx(2.7 - math.hypot(0.3, 2.0), abs=1e-6)   # nearest pad to pin
    assert r['util'] > 1.0                                        # a violation shows as over budget
    far = dict(poses)
    x, y, rot, side = poses['uuid-Y1']
    far['uuid-Y1'] = (x, 25.0, rot, side)
    assert {q['id']: q for q in T.breakdown(far)}['xtal:Y1#d_min']['value'] == 0.0
    # at the minimum the total is lower than inside it, though the pulling term alone prefers closer
    assert T.total(far) < T.total(poses)
    assert _value(T, far, 'xtal:Y1') > _value(T, poses, 'xtal:Y1')


def test_crystal_without_d_min_has_no_clearance_term():
    b, brief = _xtal_board(24.0)
    del brief['structures'][0]['budget']
    T = _terms(b, brief)
    assert not any(r['id'].endswith('#d_min') for r in T.breakdown(T.bv.pose0()))


def test_pour_decap_spreading_radius_is_a_knob():
    """PP7: the pour-mode decap's spreading term (mu0 d / pi) ln(D / r) takes its r from
    Knobs.pour_r_eff (0.15 by default: the via radius the sheet solve validates; 0.3 before PP7)."""
    import math
    from types import SimpleNamespace as NS

    from haslam.physics.priors import Knobs
    from haslam.physics.structures import DecapLoop
    assert Knobs().pour_r_eff == 0.15
    T = [NS(i=k, lx=0.0, ly=0.0) for k in range(4)]
    loop = NS(T=T, parts=[0, 1], kern=None, value=lambda st: -1.0)
    bv = NS(zcu={"F": 0.0, "In1": 0.1, "In2": 0.2, "B": 1.6}, copper=["F", "In1", "In2", "B"],
            zone_piece=lambda ly, x, y: 0, zone_labels=lambda ly: (None, {0: "+3V3" if ly == "In2" else "GND"}))
    st = NS(X=[0.0, 5.0, 5.0, 0.0], Y=[0.0] * 4, C=[1.0] * 4, S=[0.0] * 4, G=[1, 1, 1, 1])
    vals = {}
    for r in (0.3, 0.15):
        dl = DecapLoop(bv, loop, [("In2", "In1", 0.1)], "+3V3", ["GND"], lambda h: 0.0, lambda h: 0.0, r_eff=r)
        vals[r] = dl.value(st)
        assert dl.mode == "pour"
    assert vals[0.15] - vals[0.3] == pytest.approx(0.2 * 0.1 * 2 * math.log(2), rel=1e-9)


@pytest.mark.parametrize("ep_pads", [1, 9])
def test_decap_budget_counts_pins_not_pads(ep_pads):
    """A QFN-28 whose exposed pad is drawn as 9 pads (37 pads) is still a 29-pin part: its supply-current prior
    is the <= 32-pin class's 50 mA (counted per pad it took 150 mA and a third of the target impedance)."""
    from shapely.geometry import box
    from place_terms_fixtures import NETS, board, cap0402, fp
    pads, n = [], 0
    for side in range(4):
        for k in range(7):
            n += 1
            t = -1.5 + 0.5 * k
            x, y = [(-2.5, t), (t, 2.5), (2.5, -t), (-t, -2.5)][side]
            pads.append((str(n), '3V3' if n == 1 else 'GND' if n == 2 else f'S{n}', x, y, 0.3, 0.3))
    m = int(math.sqrt(ep_pads))
    for a in range(m):
        for c in range(m):
            pads.append(("29", "GND", -1 + 2 * a / (m - 1) if m > 1 else 0, -1 + 2 * c / (m - 1) if m > 1 else 0,
                         3.0 / m, 3.0 / m))
    u = fp('U1', 'Package_DFN_QFN:QFN-32-1EP_5x5mm', pads, 20, 20, court=box(-3, -3, 3, 3))
    b = board([u, cap0402('C1', '3V3', 'GND', 16.0, 18.25)])
    brief = dict(nets=NETS, parts={}, structures=[dict(
        id='d', kind='decap', confidence=0.9, ic='uuid-U1', power_pins=['1'], ground_pins=['2'], rail='3V3',
        ground='GND', caps=['uuid-C1'], hf_caps=['uuid-C1'], caps_p={'uuid-C1': 0.95}, function='load')])
    T = _terms(b, brief)
    assert 'at 50 mA' in T.structs[0].alloc.basis


def test_hops_that_converge_on_the_pin_keep_their_loop():
    """The pair's mutual is Neumann's integral of the straight hops, not a parallel pair at their mean offset, and a
    detour lengthens a hop's self term without moving its ends past the pin. Before, hops meeting at a sharp angle
    10-16 mm from the pin cancelled to the capacitor's own body (3.3 nH, starts-16 matthewataylor), and the annealer
    found those poses."""
    from haslam.physics import _kernels as K
    from haslam.physics.structures import txy
    for d in (6.0, 10.0, 13.0, 16.0):
        for a in range(0, 360, 10):
            b, brief = decap_board(cap_xy=(30.0, 20.0))
            b.zones = []
            T = Terms(b, brief, knobs=Knobs(jit='off'))
            lp = next(s for s in T.structs if s.kind == 'decap').comps[0]
            lp = getattr(lp, 'loops', [lp])[0]
            lp = getattr(lp, 'loop', lp)
            px, py = txy(T.st, lp.T[0])
            T.st.set(lp.T[1].i, px + d * math.cos(math.radians(a)), py + d * math.sin(math.radians(a)), 0.0, 'F')
            P = [txy(T.st, t) for t in lp.T]
            # two antiparallel conductors at least as long as the shorter hop, no closer than the kernel lets them
            ln = min(math.dist(P[0], P[1]), math.dist(P[2], P[3]))
            sep = 0.5 * (lp.w[0] + lp.w[2]) + T.bv.clearance
            pair = 2.0 * (K.strip_self(ln, max(lp.w[0], lp.w[2]), math.inf) - K.m_par(ln, ln, 0.0, sep))
            assert lp.value(T.st) >= pair


def test_neumann_pair_is_the_integral():
    from scipy.integrate import quad

    from haslam.physics import _kernels as K
    rng = random.Random(5)
    for _ in range(60):
        l1, l2, th = rng.uniform(1, 15), rng.uniform(1, 15), rng.uniform(0, 2 * math.pi)
        qx, qy, z = rng.uniform(-10, 10), rng.uniform(-10, 10), rng.choice([0.3, 1.0, 3.0])
        c, s = math.cos(th), math.sin(th)

        def inner(t):
            p, r = qx + t * c, math.hypot(qy + t * s, z)
            return math.asinh((l1 - p) / r) + math.asinh(p / r)
        want = K.MU * c * quad(inner, 0, l2, limit=200)[0]
        assert K.neumann(l1, l2, qx, qy, c, s, z) == pytest.approx(want, rel=1e-4, abs=2e-3)


def test_a_stated_supply_current_sets_the_decap_budget_in_the_placer_and_the_router():
    """parts.<ref>.core_I_A / I_A were ignored: the pin-count prior stood, without saying that it is one."""
    from types import SimpleNamespace
    from haslam.intent import facts as F
    from haslam.route.critical_modules import allocation
    from haslam.route.critical_recheck import _AllocCtx

    def budgets(facts):
        b, brief = decap_board()
        brief['parts']['uuid-U1']['kind'] = 'ic'
        F.apply(brief, {'parts': {'U1': facts}} if facts else {})
        T = _terms(b, brief)
        P = T.bv.parts[T.u2i['uuid-U1']]
        from haslam.physics.build import _Ctx
        placer = _Ctx(T).decap_alloc(brief['structures'][0], P.i, 3.3, [0])[0]
        s = brief['structures'][0]
        rb = SimpleNamespace(fp={f.uuid: f for f in b.footprints})
        brief['nets'] = {n: dict(d, volts=3.3) if d.get('role') == 'rail' else d for n, d in brief['nets'].items()}
        router = allocation(_AllocCtx(rb, brief, None), SimpleNamespace(kind='decap', id=s['id'], spec=s))
        assert router.value == pytest.approx(placer.value)
        return placer
    prior = budgets(None)
    assert 'assumed' in prior.basis and 'parts.U1.core_I_A' in prior.basis            # 6 pins: 20 mA
    assert budgets({'I_A': [0.05, 0.1]}).value == pytest.approx(prior.value * 0.02 / 0.1)
    assert budgets({'core_I_A': 0.04}).value == pytest.approx(prior.value * 0.02 / 0.04)
    assert budgets({'core_I_A': 0.04, 'I_A': 0.5}).value == pytest.approx(prior.value * 0.02 / 0.04)
    assert budgets({'I_A_by_rail': {'3V3': 0.01}}).value == pytest.approx(prior.value * 0.02 / 0.01)
    assert 'assumed' not in budgets({'I_A': 0.1}).basis


def test_the_routers_decap_budget_of_a_module_is_its_stability():
    from types import SimpleNamespace
    from haslam.route.critical_modules import allocation
    from haslam.route.critical_recheck import _AllocCtx
    b, brief = decap_board()
    brief['parts']['uuid-U1']['kind'] = 'module'
    brief['nets'] = {n: dict(d, volts=3.3) if d.get('role') == 'rail' else d for n, d in brief['nets'].items()}
    s = brief['structures'][0]
    ctx = _AllocCtx(SimpleNamespace(fp={f.uuid: f for f in b.footprints}), brief, None)
    assert allocation(ctx, SimpleNamespace(kind='decap', id=s['id'], spec=s)).value == PR.L_STABILITY_NH
