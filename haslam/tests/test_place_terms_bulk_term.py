# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Knobs.bulk_term: bulk caps priced by the physics they serve (AC loop loss, loop inductance, regulator stability), not
by distance (plx-bulk-pull/VERDICT.md)."""
import random

import pytest

from haslam.physics import build as BD
from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs
from place_terms_fixtures import buck_board

FAR = (44.0, 30.0, 90.0, 'F')


def _kinds(T):
    return {s.kind for s in T.structs}


def _val(T, poses, kind):
    return sum(r['value'] for r in T.breakdown(poses) if r['kind'] == kind)


def test_off_by_default():
    b, brief = buck_board()
    assert not _kinds(Terms(b, brief, knobs=Knobs(jit='off'))) & {'bulk_loop', 'bulk_rac'}


@pytest.mark.parametrize('mode, kind, unit', [('loop', 'bulk_loop', 'nH'), ('rac', 'bulk_rac', 'mW')])
def test_mode_builds_its_term_and_prices_a_far_cap(mode, kind, unit):
    b, brief = buck_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', bulk_term=mode))
    p = T.bv.pose0()
    rows = [r for r in T.breakdown(p) if r['kind'] == kind]
    assert rows and rows[0]['unit'] == unit and rows[0]['value'] > 0
    far = dict(p)
    far['uuid-C2'] = FAR
    assert _val(T, far, kind) > 1.5 * _val(T, p, kind)


def test_loop_budget_is_held_to_careful_practice():
    b, brief = buck_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', bulk_term='loop'))
    s = next(x for x in T.structs if x.kind == 'bulk_loop')
    lc = s.info['L_careful']
    assert lc <= s.alloc.value <= 2 * lc + 1e-9


def test_rac_is_the_ac_loss_formula():
    b, brief = buck_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', bulk_term='rac'))
    s = next(x for x in T.structs if x.kind == 'bulk_rac')
    c = s.comps[0]
    a, bb = c.hops[0]
    L = a.value(T.st) + bb.value(T.st)
    assert c.value(T.st) == pytest.approx(c.scale / (1.0 / max(0.5, L)))
    assert s.info['I_ac2'] > 0 and s.alloc.unit == 'mW'


@pytest.mark.parametrize('jit', ['off', 'on'])
def test_delta_matches_total(jit):
    b, brief = buck_board()
    T = Terms(b, brief, knobs=Knobs(jit=jit, bulk_term='loop+rac+stab'))
    p = T.bv.pose0()
    rng = random.Random(7)
    for _ in range(30):
        u = rng.choice(sorted(T.parts()))
        x, y, r, s = p[u]
        q = (x + rng.uniform(-4, 4), y + rng.uniform(-4, 4), rng.choice((0.0, 90.0)), s)
        p2 = dict(p)
        p2[u] = q
        assert T.delta(p, [u], [q]) == pytest.approx(T.total(p2) - T.total(p), rel=1e-6, abs=1e-9)
