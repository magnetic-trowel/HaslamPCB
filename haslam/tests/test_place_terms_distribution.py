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
    assert s.comps[0].value(T.st) == pytest.approx(3.0 * d * d)
    # allocation: I l*^2, l* = w_f dV / (R_s I); the buck board has ground planes: rail share 0.8 of 2 % of V
    v = float(T.brief['nets']['VIN']['volts'])
    dv = 0.02 * v * DI.GROUND_SHARE[True]
    assert s.info['dV'] == pytest.approx(dv)
    l_star = s.info['w_f_mm'] * dv / (DI.R_S * 3.0)
    assert s.info['l_star_mm'] == pytest.approx(l_star)
    assert s.alloc.value == pytest.approx(3.0 * l_star ** 2)


def test_stiff_rail_priced_weak_rail_not(monkeypatch):
    # 50 V at 3 mA: l* is kilometres, u can never reach U_MIN on a 50 mm board
    assert not _dist(_terms(monkeypatch, {'VIN': {'J1.1': 0.003, 'U1.1': -0.003}}))


def test_ground_and_switch_nodes_are_not_rails(monkeypatch):
    T = _terms(monkeypatch, {'GND': {'J1.2': 3.0, 'U1.3': -3.0}, 'SW': {'U1.2': 3.0, 'L1.1': -3.0}})
    assert not _dist(T)


def test_moving_the_load_away_costs_quadratically(monkeypatch):
    T = _terms(monkeypatch, {'VIN': {'J1.1': 3.0, 'U1.1': -3.0}}, hop_detour=0.0)
    p = T.bv.pose0()
    base = T.total(p)
    x, y, r, sd = p['uuid-J1']
    gains = []
    for dx in (5.0, 10.0):
        q = dict(p)
        q['uuid-J1'] = (x - dx, y, r, sd)
        gains.append(T.total(q) - base)
    assert gains[1] > 2.0 * gains[0]           # convex in distance (quadratic spring)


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
    assert comp.value(_state(ctx)) == pytest.approx(2.0 * 30.0 ** 2)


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
    assert comp.value(_state(ctx)) == pytest.approx(1.0 * 100.0 + 3.0 * 900.0)
