# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from shapely.geometry import box

from haslam.stage.joint_ports import JointBank, prioritize, ranked_options
from haslam.stage.port_moves import resistance, buck_spectrum, solve, impedances


def test_adapter_falls_back_without_coverage():
    moves = [('pose', (), 1., {'proposal': k}) for k in range(2)]
    records = []

    def prepare(pair, proposals):
        raise ValueError("requires new metal")

    options = ranked_options(lambda pair: moves, prepare, records.append)
    assert list(options(None)) == moves
    assert records == [dict(skipped="requires new metal")]


def test_masks_overlap_only_between_poses():
    sheet = pytest.importorskip('haslam.stage.contact_sheet').ContactSheet
    fixed = [box(0, 0, .25, .5), box(3.7, 0, 4, .5)]
    masks = [box(x, .1, x+.5, .9) for x in [.5, .7, 1.3, 2.9]]
    d = np.array([[1, -1, 0, 0], [0, -1, 1, 0], [0, -1, 0, 1]])

    def build(i, j):
        return sheet(box(0, 0, 4, 1), fixed+[masks[i], masks[j]],
                     pitch_mm=.22, thickness_mm=.035)

    bank = JointBank(build(0, 2), 2, d, specific=5e-5, masks=dict(enumerate(masks)))
    with pytest.raises(ValueError, match="overlap"):
        bank.project([0, 1])
    with pytest.raises(ValueError, match="repeated"):
        bank.project([0, 0])
    for i, j in [(0, 2), (1, 2), (3, 1)]:
        matrix, _ = resistance(build(i, j), d, groups=range(4), specific=5e-5, leads=0.)
        np.testing.assert_allclose(bank.project([i, j]).matrix, matrix, atol=1e-11)
    cases = [([0, 1, 1], [0], [[1]], [[0, 0]])]
    moves = [('pose', (), 1., {'proposal': 0}), ('link', (), 1., None),
             ('pose', (), 1., {'proposal': 1})]
    poses = {None: {'a': (0, 2)}, 0: {'a': (1, 2)}, 2: {'a': (2, 3)}}
    records = []
    options = ranked_options(lambda pair: moves, lambda *_: ({'a': bank}, poses, cases, {}),
                             records.append)
    assert list(options(None)) == moves[::-1]
    assert records[0]['rows'][2]['change_W'][0] < 0


def test_signed_stack_and_ceiling():
    stack = pytest.importorskip('haslam.stage.contact_stack')
    via = stack.Barrel('v', (2, 1), .3, .02, 1.5, 'A', 'B')
    pads = {'a': ('A', box(0, 0, .5, .5)), 'b': ('B', box(3, 0, 4, .5)),
            'c': ('A', box(1, 0, 1.5, .5)), 'd': ('B', box(2.3, 0, 2.8, .5))}

    def build(keys):
        return stack.ContactStack({s: (box(0, 0, 4, 2), .035) for s in 'AB'},
                                  {k: pads[k] for k in keys}, [via], pitch_mm=.25)

    d = np.array([[1, -1, 0], [0, -1, 1]])
    bank = JointBank(build('abcd'), 2, d, specific=5e-5)
    poses = {}
    for k in 'cd':
        tags = [pads[k][:1]+(k,)]
        poses[k] = {'rail': tags}
        p = bank.project(tags)
        matrix, result = resistance(build('ab'+k), d, groups=range(3), specific=5e-5, leads=0.)
        np.testing.assert_allclose(p.matrix, matrix, atol=1e-11)
        np.testing.assert_allclose(p.transfer, result.barrel_A, atol=1e-9)
    cases = [([1, 0], [1], [[1]], [[-1]])]
    with pytest.raises(ValueError):
        prioritize({'rail': bank}, poses, 'c', cases, {})
    limit = {('rail', bank.spans[0]): 1.1}
    rows = prioritize({'rail': bank}, poses, 'd', cases, limit)
    assert not rows['c']['overloaded'] and rows['d']['overloaded']
    assert list(rows) == ['c', 'd']


def test_parallel_cut_with_unavoidable_ripple_and_cancellation():
    from haslam.stage.barrel_audit import Span
    from haslam.stage.port_cuts import bundle_flows, floor_amps

    def edge(uid, a, b):
        return Span(uid, 'A', 'B', a, b, .3, 1.5, (0, 0))

    edges = [edge('a', 0, 1), edge('b', 1, 0), edge('c', 1, 2)]
    flows = bundle_flows([[1, 0, -1], [1, -1, 0], [-1, 1, 0]], edges)
    pair = flows[edges[0].key, edges[1].key]
    np.testing.assert_array_equal(pair, [1, 1, -1])
    case = ([3, 0, 0], [5j], [[1, 1]], [[1j]])
    assert floor_amps(pair, case) == (5., True)
    assert floor_amps(flows[edges[2].key,], case) == (3., False)
    assert not bundle_flows([[1, 0, -1]], edges+[edge('d', 0, 2)])
    with pytest.raises(ValueError):
        bundle_flows([[1, 0, -1]], edges[:2])
    with pytest.raises(ValueError):
        floor_amps([1, 2], case)


def test_periodic_includes_film_once():
    pytest.importorskip('haslam.stage.cycle_energy')
    from haslam.stage.joint_ports import Projection, periodic

    r = np.array([[.01, .002], [.002, .005]])
    rail = Projection(r, ('v',), np.array([[1.], [1.]]))
    ground = Projection(r, (), np.empty((2, 0)))
    case = dict(winding_A=3., port_A=1.2, ripple_pp_A=.6, frequency_Hz=180000.,
                resistance_ohm=np.diag([0., .003, .002]),
                inductance_H=np.diag([0., 1e-9, 2e-9]), capacitance_F=[10e-6])
    result = periodic(rail, ground, case, buck=True, pulse_only=True, omitted_cell_caps=[])
    ac, _ = buck_spectrum(
        1.2, 3., .6, 4096)
    np.testing.assert_allclose(result['barrel_rms_A']['rail']['v']**2, .4*(9+.03))

    z = impedances(180000*np.arange(1, 4097), [(.003, 1e-9, None), (.002, 2e-9, 10e-6)])
    a = solve(2*r, [1.2, 0], ac[:, 0], z, np.empty((4096, 0)))
    assert sum(result['partition']['sheet_W'].values()) == pytest.approx(a.loss_W, rel=2e-4)


def test_stage01_paired_options_charge_budget_and_preserve_seed():
    """One-step replay of the J101-joint common obstruction control."""
    from types import SimpleNamespace
    from shapely.geometry import LineString
    from haslam.stage import feedback

    paired = pytest.importorskip('haslam.stage.paired_pose')
    sheet = pytest.importorskip('haslam.stage.contact_sheet').ContactSheet
    part = SimpleNamespace(ref="C", uuid="u", x=0., y=0., rot=0., side="F",
                           pads=[SimpleNamespace(net="return")])
    metal = box(-1, -3, 1, 3)
    lanes = []
    for net, y in [('a', -2), ('b', 2)]:
        line = LineString([(-1., y), (1., y)])
        hard = [('pad', (part, SimpleNamespace(number='1')), .1, box(-.2, y+.3, .2, y+.4))]
        lanes.append(paired.Lane(net, 'F.Cu', 'fixed', {'u': (0., 1., .31)},
                                 line, line, .15, 1., .1, .4, hard, ()))
    changes = paired.pairs(lanes, {'u': part}, lambda _: True, lambda _: False,
                           np.inf, {'return': {'F.Cu': [metal]}}, ['return'])
    assert len(changes) > 1

    def options(pair):
        for p in changes:
            yield 'pose', (p.net, p.companion), 1., dict(proposal=p, layer=None)

    def wet(y):
        return box(-.15, y-.15, .15, y+.15)

    d = np.array([[1, -1, 0], [0, -1, 1]])
    case = ([1, 0], [1], [[.01, .003]], np.zeros((1, 0)))

    def prepare(pair, proposals):
        masks = {None: wet(0), **{i: wet(p.proposed['u'][1]) for i, p in proposals.items()}}
        model = sheet(metal, [wet(1.2), wet(-1.2), wet(0)], pitch_mm=.2, thickness_mm=.035)
        bank = JointBank(model, 2, d, specific=5e-5, masks=masks)
        return {'return': bank}, {k: {'return': [k]} for k in masks}, [case], {}

    tried = []

    def evaluate(current, move, i, row):
        tried.append(move[-1]['proposal'])
        raise ValueError("instrumented proposal only")

    seed = ({}, None)
    for source in [options, ranked_options(options, prepare, lambda _: None)]:
        same, history = feedback.search(seed, evaluate, [], 1, lambda: False, options_for=source)
        assert same is seed and len(history) == 1
    assert tried == [changes[0], changes[-1]]
