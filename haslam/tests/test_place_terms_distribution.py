# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Place term (g) distribution (haslam.physics.distribution): rail copper for the drop budget, sum of I D^2 over
source-to-load paths, against the free width's reach l*."""
import math
import random

import pytest

from haslam.physics import distribution as DI
from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs
from haslam.physics.structures import State, Term
from place_terms_fixtures import buck_board


def _dist(T):
    return [s for s in T.structs if s.kind == 'distribution']


def _terms(monkeypatch, flows, **kn):
    b, brief = buck_board()
    monkeypatch.setattr(DI, '_flows', lambda board: (flows, {}))
    return Terms(b, brief, knobs=Knobs(jit='off', distribution=True, **kn))


def _pad_xy(T, ref, num):
    i = next(p.i for p in T.bv.parts if p.ref == ref)
    p = T.bv.parts[i]
    k = list(p.pad_num).index(num)
    t = Term(i, p.pad_lx[k], p.pad_ly[k], 0.5)
    from haslam.physics.structures import txy
    return txy(T.st, t)


def test_off_by_default(monkeypatch):
    b, brief = buck_board()
    monkeypatch.setattr(DI, '_flows', lambda board: ({'VIN': {'J1.1': 3.0, 'U1.1': -3.0}}, {}))
    assert not _dist(Terms(b, brief, knobs=Knobs(jit='off')))


def test_one_source_one_load_is_I_D2(monkeypatch):
    T = _terms(monkeypatch, {'VIN': {'J1.1': 3.0, 'U1.1': -3.0}}, hop_detour=0.0)
    (s,) = _dist(T)
    (xa, ya), (xb, yb) = _pad_xy(T, 'J1', '1'), _pad_xy(T, 'U1', '1')
    d = math.hypot(xa - xb, ya - yb)
    assert s.comps[0].value(T.st) == pytest.approx(d)
    assert s.comps[0].energy(T.st) == pytest.approx(3.0 * d * d)
    # allocation: I l*^2, l* = w_f dV / (R_s I); the buck board has ground planes: rail share 0.8 of 2 % of V
    v = float(T.brief['nets']['VIN']['volts'])
    dv = 0.02 * v * DI.GROUND_SHARE[True]
    assert s.info['dV'] == pytest.approx(dv)
    l_star = s.info['w_f_mm'] * dv / (DI.R_S * 3.0)
    assert s.info['l_star_mm'] == pytest.approx(l_star)
    assert s.alloc.value == pytest.approx(l_star)


def test_stiff_rail_priced_weak_rail_not(monkeypatch):
    # 50 V at 3 mA: l* is kilometres, u can never reach U_MIN on a 50 mm board
    assert not _dist(_terms(monkeypatch, {'VIN': {'J1.1': 0.003, 'U1.1': -0.003}}))


def test_ground_and_switch_nodes_are_not_rails(monkeypatch):
    T = _terms(monkeypatch, {'GND': {'J1.2': 3.0, 'U1.3': -3.0}, 'SW': {'U1.2': 3.0, 'L1.1': -3.0}})
    assert not _dist(T)


def test_u_is_drop_at_free_width_over_budget(monkeypatch):
    # u = routed distance / l*: the evaluator's drop utilisation of a rail drawn at its free width
    T = _terms(monkeypatch, {'VIN': {'J1.1': 3.0, 'U1.1': -3.0}}, hop_detour=0.0)
    (s,) = _dist(T)
    p = T.bv.pose0()
    x, y, r, sd = p['uuid-J1']
    q = dict(p)
    q['uuid-J1'] = (x - 10.0, y, r, sd)
    row = next(r for r in T.breakdown(q) if r['kind'] == 'distribution')
    (xa, ya), (xb, yb) = _pad_xy(T, 'J1', '1'), _pad_xy(T, 'U1', '1')
    d = math.hypot(xa - xb, ya - yb)
    assert row['util'] == pytest.approx(d / s.info['l_star_mm'])
    drop = DI.R_S * 3.0 * d / s.info['w_f_mm']                     # volts, at the free width
    assert row['util'] == pytest.approx(drop / s.info['dV'])


@pytest.mark.parametrize('jit', ['off', 'on'])
def test_delta_matches_total(monkeypatch, jit):
    b, brief = buck_board()
    monkeypatch.setattr(DI, '_flows', lambda board: ({'VIN': {'J1.1': 3.0, 'U1.1': -2.0, 'C1.1': -1.0}}, {}))
    T = Terms(b, brief, knobs=Knobs(jit=jit, distribution=True))
    assert _dist(T)
    p = T.bv.pose0()
    rng = random.Random(7)
    for _ in range(30):
        u = rng.choice(sorted(T.parts()))
        x, y, r, s = p[u]
        q = (x + rng.uniform(-4, 4), y + rng.uniform(-4, 4), rng.choice((0.0, 90.0)), s)
        p2 = dict(p)
        p2[u] = q
        assert T.delta(p, [u], [q]) == pytest.approx(T.total(p2) - T.total(p), rel=1e-6, abs=1e-9)


# ------------------------------------------------------------------ chains through series parts (stub context)
class _P:
    def __init__(self, i, ref, uuid):
        self.i, self.ref, self.uuid = i, ref, uuid


class _BV:
    def __init__(self, refs):
        self.parts = [_P(i, r, f'u-{r}') for i, r in enumerate(refs)]


class _Ctx:
    """Parts on a line: each part's pads all sit at its x (y 0)."""

    def __init__(self, xs, kinds):
        self.refs = list(xs)
        self.bv = _BV(self.refs)
        self.parts = {f'u-{r}': {'kind': kinds.get(r, 'ic')} for r in self.refs}
        self.x = xs

    def part(self, ref):
        return self.refs.index(ref) if ref in self.refs else None

    def pads(self, i, nums):
        return list(nums)

    def term(self, i, ks, net=None):
        return Term(i, 0.0, 0.0, 0.5, net or '', tuple(ks))


def _state(ctx):
    st = State(len(ctx.refs))
    for i, r in enumerate(ctx.refs):
        st.set(i, ctx.x[r], 0.0, 0.0, 'F')
    return st


def test_series_part_joins_one_path_one_budget():
    # regulator U1 at 0 feeds ferrite FB1 at 10, which feeds load U2 at 30: one path of 30 mm, not 10^2 + 20^2
    ctx = _Ctx({'U1': 0.0, 'FB1': 10.0, 'U2': 30.0}, {'FB1': 'ferrite'})
    flows = {'A': {'U1.1': 2.0, 'FB1.1': -2.0}, 'B': {'FB1.2': 2.0, 'U2.1': -2.0}}
    (ch,) = DI.chains(ctx, flows, skip=set())
    assert ch['root'] == 'A' and ch['nets'] == ['A', 'B'] and ch['I_A'] == pytest.approx(2.0)
    comp = DI.TransportComp(ch['hops'], ch['paths'], 0.0)
    assert comp.energy(_state(ctx)) == pytest.approx(2.0 * 30.0 ** 2)
    assert comp.value(_state(ctx)) == pytest.approx(30.0)


def test_regulator_starts_its_own_rail():
    # an LDO is a load on its input and the source of its output: two rails, two budgets
    ctx = _Ctx({'J1': 0.0, 'U1': 10.0, 'U2': 30.0}, {'J1': 'connector'})
    flows = {'VIN': {'J1.1': 1.0, 'U1.1': -1.0}, 'VOUT': {'U1.2': 1.0, 'U2.1': -1.0}}
    chs = DI.chains(ctx, flows, skip=set())
    assert sorted(c['root'] for c in chs) == ['VIN', 'VOUT']


def test_loads_share_sources_in_proportion():
    # two sources (1 A at 0, 3 A at 40) and one 4 A load at 10: E = (1 * 10^2 + 3 * 30^2) * 4 / 4
    ctx = _Ctx({'J1': 0.0, 'J2': 40.0, 'U1': 10.0}, {'J1': 'connector', 'J2': 'connector'})
    (ch,) = DI.chains(ctx, {'A': {'J1.1': 1.0, 'J2.1': 3.0, 'U1.1': -4.0}}, skip=set())
    comp = DI.TransportComp(ch['hops'], ch['paths'], 0.0)
    assert comp.energy(_state(ctx)) == pytest.approx(1.0 * 100.0 + 3.0 * 900.0)


def test_rail_widths_floor_and_target(monkeypatch):
    # one current density J = dV / (R_s L_max) sets the floor (w = I_net / J, at least the heat width); the target is
    # the feed width (the pads the rail feeds), but no wider than the width that spends GOOD_SHARE of the budget
    T = _terms(monkeypatch, {'VIN': {'J1.1': 3.0, 'U1.1': -2.0, 'C1.1': -1.0}}, hop_detour=0.0)
    (s,) = _dist(T)
    comp = s.comps[0]

    def expect(poses):
        DI.rail_widths(T, poses)
        L = max(comp.lengths(T.st))
        w_drop = 3.0 * DI.R_S * L / s.info['dV']
        feed = max(min(DI._feed_mm(T, a), DI._feed_mm(T, b)) for a, b in comp.hops)
        return max(w_drop, DI.ipc_width_mm(3.0, s.info['dT']), min(feed, w_drop / DI.GOOD_SHARE))

    p = T.bv.pose0()
    assert DI.rail_widths(T, p)['VIN'] == pytest.approx(expect(p))
    x, y, r, sd = p['uuid-J1']
    q = {**p, 'uuid-J1': (x - 40.0, y, r, sd)}
    assert DI.rail_widths(T, q)['VIN'] == pytest.approx(expect(q))
    assert DI.rail_widths(T, q)['VIN'] >= DI.rail_widths(T, p)['VIN']


def txy_(T, ref):
    i = next(p.i for p in T.bv.parts if p.ref == ref)
    return T.st.X[i], T.st.Y[i]


def test_a_zone_that_no_longer_spans_its_loads_does_not_carry_the_rail():
    """distribution.spanning_zones: a rail's zone carries it (the term skips it as a sheet) only where one outline
    covers every pad the DC plan injects at; a pour the parts moved away from leaves the rail priced as tracks."""
    from types import SimpleNamespace as NS
    from shapely.geometry import box
    from haslam.physics.distribution import spanning_zones
    pad = lambda n, x, y: NS(number=n, x=x, y=y)
    board = NS(footprints=[NS(ref="U1", pads=[pad("1", 1.0, 1.0)]), NS(ref="C1", pads=[pad("1", 4.0, 1.0)]),
                           NS(ref="U2", pads=[pad("1", 30.0, 1.0)])])
    zones = [("+5V", "F.Cu", box(0, 0, 10, 2)), ("VIN", "F.Cu", box(0, 0, 10, 2))]
    flows = {"+5V": {"U1.1": 0.5, "C1.1": -0.5}, "VIN": {"U1.1": 0.5, "U2.1": -0.5}}
    assert spanning_zones(board, zones, flows) == {"+5V"}      # VIN's load moved off its pour
    assert spanning_zones(board, zones, {}) == {"+5V", "VIN"}  # no plan: as before, every zoned net is skipped


def test_a_whole_board_pour_carries_loads_staged_off_the_board():
    """A place task stages its movable parts off the board: their pads have no board pose yet, so a pour carries them
    only if it covers the whole board (less the copper-to-edge clearance); a partial pour does not."""
    from types import SimpleNamespace as NS
    from shapely.geometry import box
    from haslam.physics.distribution import spanning_zones
    pad = lambda n, x, y: NS(number=n, x=x, y=y)
    board = NS(footprints=[NS(ref="U1", pads=[pad("1", 5.0, 5.0)]), NS(ref="U2", pads=[pad("1", 60.0, 5.0)])],
               rules=NS(edge_clearance=0.5))
    outline = box(0, 0, 40, 20)
    zones = [("+3V3", "In2.Cu", box(0.3, 0.3, 39.7, 19.7)), ("VIN", "F.Cu", box(0, 0, 20, 20))]
    flows = {"+3V3": {"U1.1": 0.5, "U2.1": -0.5}, "VIN": {"U1.1": 0.5, "U2.1": -0.5}}
    assert spanning_zones(board, zones, flows, outline) == {"+3V3"}   # U2 lands somewhere on the board
    assert spanning_zones(board, zones, flows) == set()               # without the outline: U2's pose as it is


def test_a_partial_pour_carries_the_hops_that_land_on_it():
    """TransportComp.pours: a hop of a rail with a pour of its own that does not span it needs only the track copper
    the pour leaves: none with both ends on one piece, the track from the load to the pour with the source on it, and
    the direct track when that is shorter than going through the pour."""
    from shapely.geometry import box
    ctx = _Ctx({'U1': 2.0, 'U2': 8.0, 'U3': 30.0}, {})
    st = _state(ctx)
    t = lambda r: ctx.term(ctx.refs.index(r), ('1',), '+3V3')
    hops = [(t('U1'), t('U2')), (t('U1'), t('U3'))]
    paths = [(0.5, (0,)), (0.5, (1,))]
    bare = DI.TransportComp(hops, paths, 0.0)
    poured = DI.TransportComp(hops, paths, 0.0, {'+3V3': [box(0, -1, 10, 1)]})
    assert bare.lengths(st) == pytest.approx([6.0, 28.0])
    assert poured.lengths(st) == pytest.approx([0.0, 20.0])      # U3 is 20 mm from the pour's edge at x = 10
    # a pour far from both ends: the direct track stays the shorter way
    far = DI.TransportComp(hops, paths, 0.0, {'+3V3': [box(0, 50, 30, 60)]})
    assert far.lengths(st) == pytest.approx([6.0, 28.0])
    # the detour stretches each track leg on its own
    c = 0.1
    poured_c = DI.TransportComp(hops, paths, c, {'+3V3': [box(0, -1, 10, 1)]})
    assert poured_c.lengths(st)[1] == pytest.approx(20.0 * (1 + c * math.sqrt(20.0)))
