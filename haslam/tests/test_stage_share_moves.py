# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace

import numpy as np
import pytest
from scipy.optimize import minimize_scalar

from haslam.stage.port_moves import solve
from haslam.stage.refill_ports import Ports, _retry
from haslam.stage.share_moves import (Family, compare, minimax, periodic, pulse_family,
                                      response, saving, split_pairs)


def test_shared_phase_and_independent_rejection():
    # Each individual endpoint exceeds. A blend can be within the limit.
    sections = {'a': [[1.5], [0]], 'b': [[0], [-1.5]]}
    out = minimax(sections)
    assert not out['reject'] and out['lower_util'] == pytest.approx(.75)
    assert minimax({'a': [[2], [-2]]})['upper_util'] == 0
    # Same DC example with quadrature ripple. Now no split suffices.
    both = {'a': [[1.5, .8], [0, .8]], 'b': [[0, -.8], [-1.5, -.8]]}
    out = minimax(both)
    assert out['reject'] and out['lower_util'] == pytest.approx(np.hypot(.75, .8))
    check = sum(w*(np.asarray(both[k]) @ v) for k, w, v in out['witness'])
    assert min(check) == pytest.approx(out['lower_util'])
    assert sum(w*np.linalg.norm(v) for k, w, v in out['witness']) <= 1+1e-12


def test_support_planes_against_direct_search():
    rng = np.random.default_rng(752)
    for _ in range(32):
        a = rng.normal(size=(6, 2, 4))
        out = minimax(dict(enumerate(a)))
        f = lambda t: np.linalg.norm(a[:, 0]*t+a[:, 1]*(1-t), axis=1).max()
        oracle = minimize_scalar(f, bounds=(0, 1), method='bounded',
                                 options={'xatol': 1e-13}).fun
        assert out['lower_util'] <= oracle+1e-9
        assert oracle <= out['upper_util']+1e-7
        assert out['resolved']
        assert f(out['shares'][0]) == pytest.approx(out['upper_util'])
    limited = minimax({'a': [[3], [0]], 'b': [[0], [1.5]]}, steps=1)
    assert not limited['resolved'] and not limited['reject']
    for bad in [{}, {'a': [[np.inf]]}, {'a': [[1]], 'b': [[1], [2]]}]:
        with pytest.raises(ValueError):
            minimax(bad)


def test_harmonic_repartition_matches_interior():
    r = .001*np.array([[4., 1., 2.], [1., 3., -1.], [2., -1., 5.]])
    dc = np.array([[1., 0, 0], [1., 0, 1.]])
    z = np.array([[.01+.1j, .03-.02j], [.01+.2j, .03-.01j]])
    pulse = np.array([[1j, -.4], [1j, -.4]])
    fixed = np.array([[0., 0.], [1j, -.4]])[:, :, None]
    t = np.array([1., -.5, .2])
    family = response(r, dc, pulse, z, fixed, {'v': (t, 1.2)})
    for i in [.11, .51, .91]:
        w = np.array([i, 1-i])
        ref = solve(r, w@dc, w@pulse, z, (w@fixed[:, :, 0])[:, None])
        np.testing.assert_allclose(family.moment(w), ref.frozen, atol=1e-12)
        assert w@family.loss@w == pytest.approx(ref.loss_W)
        assert np.linalg.norm(w@family.sections['v']) == pytest.approx(ref.rms(t[:, None])[0]/1.2)


def test_retry_checks_both_signs_and_superposition():
    matrix = np.array([[.005, 3e-11], [0., .002]])
    signed = [np.array([1., .5]), np.array([-.2, -.5])]
    pairs = [('a', 'c'), ('b', 'c')]
    seen = []

    def sample(flow):
        seen.append(flow)
        x = np.array([flow['a'], flow['b']])
        return x@matrix@x, x@signed, {}

    r = _retry(matrix, matrix.diagonal(), signed, pairs, sample)
    assert len(seen) == 2 and seen[0] == {'a': -1., 'b': 1.}
    assert seen[1]['c'] == -2.
    np.testing.assert_allclose(r, (matrix+matrix.T)/2, atol=1e-16)
    with pytest.raises(ArithmeticError, match="section"):
        _retry(matrix, matrix.diagonal(), signed, pairs, lambda _: (.007, signed[0], {}))
    with pytest.raises(ArithmeticError, match="polarization"):
        _retry(matrix, matrix.diagonal(), signed, pairs,
               lambda f: (.009, sample(f)[1], {}))
    with pytest.raises(ArithmeticError, match="large"):
        _retry(matrix*100, matrix.diagonal(), signed, pairs, sample)


def test_indefinite_gain_corners_are_insufficient():
    pytest.importorskip('haslam.stage.contact_envelope')
    before = Family(4*np.eye(2), {}, {}, None)
    after = Family(np.array([[3., 2.], [2., 3.]]), {}, {}, None)
    bound = saving(before, after)
    assert bound.witness_W == pytest.approx(-.5)
    assert bound.shares == (.5, .5)


def ports(reverse=False):
    ids = ('s', 'c', 'a', 'b')
    pairs = split_pairs(ids[:2], ids[2:], reverse=reverse)
    return Ports('gnd' if reverse else 'vin', pairs, ids, np.eye(3)*.001, ('v',),
                 np.array([[1.], [1.], [-1.]])*(-1 if reverse else 1),
                 np.array([1.]), 300, .25)


def test_periodic_split_interpolation_and_identity():
    pytest.importorskip('haslam.stage.cycle_energy')
    pytest.importorskip('haslam.stage.contact_envelope')
    case = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000.,
                resistance_ohm=np.diag([0., .003, .002]), inductance_H=np.diag([0., 1e-9, 2e-9]),
                capacitance_F=[10e-6])
    a, b = ports(), ports(True)
    opts = dict(buck=True, omitted_cell_caps=[])
    result = pulse_family(a, b, case, keep_moments=True, **opts)
    x = np.array([.43, .57])
    assert np.linalg.norm(x@result.sections['vin', 'v']) == pytest.approx(.43*np.sqrt(9.03*.4))
    m = np.array([[0., 0., 0.], [1., 0., .57], [0., 1., .57]])
    direct = periodic(a.matrix, b.matrix, [m], {}, case, keep_moments=True, **opts)
    np.testing.assert_allclose(result.moment(x), direct.moment([1.]), atol=1e-11)
    with pytest.raises(ValueError):
        result.moment([.7, .2])
    assert x@result.loss@x == pytest.approx(direct.loss[0, 0], abs=1e-12)
    with pytest.raises(ValueError, match="loops"):
        periodic(a.matrix, b.matrix, [m, np.eye(3)], {}, case, **opts)
    pair = {.5: [replace(p, pitch=.5, nodes=200) for p in (a, b)], .25: [a, b]}
    report = compare(pair, pair, {'pulse': case}, **opts)
    assert 'some splits overload' in report['reasons']
    assert not report['verified']
    with pytest.raises(ValueError, match="basis"):
        compare(pair, {**pair, .25: [replace(a, terminals=('bad',)), b]}, {'pulse': case}, **opts)


def test_retry_is_explicit_and_small_only(monkeypatch):
    from types import SimpleNamespace as Obj
    from shapely.geometry import box
    from haslam.stage import refill_ports as rp

    def pads(net):
        return [(None, Obj(uuid=k, layers=['F.Cu']), box(i, 0, i+.5, .5))
                for i, k in enumerate('abc')]

    rb = Obj(pads=pads, cu=['F.Cu'], z={'F.Cu': 0})
    monkeypatch.setattr(rp, 'RoutedBoard', lambda *a, **kw: rb)
    calls = []

    def fake(net, tracks, vias, pads, shapes, flow, *args, terminal_model, exact_pitch, **kwargs):
        assert exact_pitch and terminal_model
        calls.append(flow)
        norm = sum(v for v in flow.values() if v > 0)
        x, y = (flow.get(k, 0.)/norm for k in 'ab')
        return dict(power=.003*x*x+.002*y*y, dc_sections=[], nodes=123,
                    terminal_V={'a': .003*x+3e-11*y, 'b': .002*y, 'c': 0.})

    monkeypatch.setattr(rp.copper_sheet, 'evaluate', fake)
    b = Obj(tracks=[], vias=[], stackup=Obj(copper=['F.Cu'], cu_thickness=[.035], thickness=1.6))
    args = b, {}, 'n', [('a', 'c'), ('b', 'c')]
    with pytest.raises(ValueError, match='reciprocal'):
        rp.extract(*args, pitch=.25, exact_pitch=True)
    assert len(calls) == 2
    p = rp.extract(*args, pitch=.25, exact_pitch=True, retry=True)
    assert p.extraction == 'sum_difference' and p.exact_pitch and len(calls) == 6
    np.testing.assert_allclose(p.matrix, np.diag([.003, .002]), atol=1e-15)


def test_rank_keeps_tradeoffs_separate():
    pytest.importorskip('haslam.stage.contact_envelope')
    from haslam.stage.share_moves import rank

    def group(loss, stress):
        return {'case': Family(np.array([[loss]]), {'v': [[stress]]}, {'v': stress}, None)}

    rows = rank({'base': group(1., 2.), 'move': group(2., .8)}, 'base')
    assert next(iter(rows)) == 'move'
    assert rows['move']['purpose'] == 'stress tradeoff'
    assert rows['base']['overload'] == 'forced'
    rows = rank({'base': group(1., .7), 'move': group(1.-1e-12, .8)}, 'base')
    assert next(iter(rows)) == 'base'
    assert rows['move']['purpose'] == 'no resolved gain'


def bridge_fixture():
    from haslam.route.critical_physics import via_current
    key = ('bridge', 'F', 'B')
    p = replace(ports(), spans=(key,), limits=np.array([via_current(.5)]),
                matrix=.01*np.eye(3))
    cert = dict(net=p.net, spans=[(key,)], transfer_A=p.signed.T.tolist(),
                original_mm={'bridge': .5}, rise_K=10.)
    return p, cert, {'F': 0., 'B': 1.6}


def test_bridge_repricing_and_direction():
    from haslam.stage.share_moves import bridge_trial
    p, cert, z = bridge_fixture()
    plan = {'drills': {'bridge': .7}}
    q = bridge_trial(p, cert, plan, z, same_refill=True)
    assert q.matrix[0, 0] < p.matrix[0, 0] and q.matrix[0, 2] > 0
    assert q.limits[0] > p.limits[0]
    for invalid in [dict(cert, spans=[(p.spans[0], ('parallel', 'F', 'B'))]),
                    dict(cert, transfer_A=(-p.signed.T).tolist()),
                    dict(cert, original_mm={'bridge': .4})]:
        with pytest.raises(ValueError):
            bridge_trial(p, invalid, plan, z, same_refill=True)
    with pytest.raises(ValueError):
        bridge_trial(p, cert, plan, z, same_refill=False)


def test_band_distinguishes_some_from_all():
    from haslam.stage.share_moves import bridge_band
    p, cert, z = bridge_fixture()
    key = p.net, p.spans[0]
    def check(values):
        f = Family(np.eye(2), {key: np.array(values)/p.limits[0]}, {}, None)
        return bridge_band(p, cert, z, {'case': f}, 'bridge', .7, same_refill=True,
                           fixed_passive_network=True)
    out = check([[2., 0], [-2., 0]])
    assert out['cannot_cover_all'] and not out['cannot_cover_any']
    assert check([[1., 1.6], [-1., 1.6]])['cannot_cover_any']
    with pytest.raises(ValueError):
        bridge_band(p, cert, z, {}, 'bridge', .7, same_refill=True,
                    fixed_passive_network=False)


def test_passive_rms_lower_bound_against_rebalanced_sources():
    from haslam.stage.share_moves import bridge_trial
    p, cert, z = bridge_fixture()
    rng = np.random.default_rng(839)
    for _ in range(24):
        v = rng.normal(size=(3, 3))
        start = replace(p, matrix=p.matrix+.01*v@v.T,
                        signed=rng.choice([-1., 0., 1.], size=(3, 1)))
        source = rng.uniform(.001, .02, (10, 2)) + 1j*rng.normal(size=(10, 2))*.01
        pulse = rng.normal(size=10)+1j*rng.normal(size=10)
        fixed = rng.normal(size=(10, 1))
        last = 0.
        for d in [.51, .57, .65, .72, .8]:
            trial = bridge_trial(start, dict(cert, transfer_A=start.signed.T.tolist()),
                                 {'drills': {'bridge': d}}, z, same_refill=True)
            point = solve(trial.matrix, [1., 0, 1.], pulse, source, fixed)
            current = point.rms(start.signed)[0]
            assert current >= last-1e-10
            last = current


def test_reprice_ties_and_escalate_after_veto():
    from haslam.stage.share_moves import price_tiers

    offers = {'left': 1, 'both': 2, 'right': 1}
    def replay(valid):
        return price_tiers(offers, lambda k: {
            'fine': dict(state='within_model' if k in valid else 'exceeds',
                         failures=[] if k in valid else ['via_rms'])})

    assert replay(['left', 'right'])['shortlist'] == ['left', 'right']
    single = replay(['right', 'both'])
    assert single['shortlist'] == ['right'] and 'both' not in single['tried']
    assert replay(['both'])['shortlist'] == ['both']
    assert not replay([])['shortlist']
    with pytest.raises(ValueError):
        price_tiers(offers, lambda k: {k: dict(state='unknown', failures=[])})
