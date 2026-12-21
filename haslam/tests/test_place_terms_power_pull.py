# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Knobs.power_pull: converter bulk caps pulled to their converter and the I^2 R of its DC hops (obd-solar FRICTION
#54: C306 48 mm, C205 47 mm, C101 21 mm from their converters; nothing priced them)."""
import random

import pytest

from haslam.physics import build as BD
from haslam.physics.place_terms import Terms
from haslam.physics.priors import Knobs
from place_terms_fixtures import buck_board


def _rows(T, poses, kind):
    return {r['id']: r for r in T.breakdown(poses) if r['kind'] == kind}


def test_off_by_default():
    b, brief = buck_board()
    T = Terms(b, brief, knobs=Knobs(jit='off'))
    assert not {s.kind for s in T.structs} & {'bulk', 'power_hop'}


def test_bulk_cap_is_pulled_to_its_converter():
    b, brief = buck_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', power_pull='bulk'))
    p = T.bv.pose0()
    rows = _rows(T, p, 'bulk')
    assert list(rows) == ['bulk:cell:buck:U1:C2']
    r = rows['bulk:cell:buck:U1:C2']
    assert r['unit'] == 'mm' and r['alloc']['value'] == BD.BULK_MM
    far = dict(p)
    far['uuid-C2'] = (44.0, 30.0, 90.0, 'F')
    assert _rows(T, far, 'bulk')['bulk:cell:buck:U1:C2']['value'] > r['value'] + 20
    assert not _rows(T, p, 'power_hop')


FEEDS = {'J1.1': 1.0, 'U1.1': -1.0, 'U1.2': 3.3, 'L1.1': -3.3, 'L1.2': 3.3, 'U5.1': -3.29, 'U6.1': -0.01}


def _loaded_board():
    """buck_board with two loads on VOUT: U5 draws 3.29 A beside the inductor, U6 10 mA at the far edge."""
    from place_terms_fixtures import fp
    from haslam.board.model import Net
    b, brief = buck_board()
    for ref, x, y in (('U5', 44.0, 22.0), ('U6', 46.0, 4.0)):
        f = fp(ref, 'Package_TO_SOT_SMD:SOT-23', [('1', 'VOUT', -1.0, 0.0, 0.6, 0.6), ('2', 'GND', 1.0, 0.0, 0.6, 0.6)], x, y)
        b.footprints.append(f)
        for q in f.pads:
            b.nets.setdefault(q.net, Net(name=q.net)).pads.append((ref, q.number))
        brief['parts'][f.uuid] = {'ref': ref, 'kind': 'ic', 'role': 'load'}
    return b, brief


def test_i2r_feeds_price_the_dc_path():
    b, brief = _loaded_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', power_pull='i2r', power_feeds=FEEDS))
    p = T.bv.pose0()
    rows = _rows(T, p, 'power_hop')
    assert {'feed:VIN', 'feed:VOUT', 'feed:SW'} <= set(rows)        # the cell's nets and the net in series (SW)
    r = rows['feed:VIN']
    assert r['unit'] == 'mW' and r['value'] > 0
    s = next(x for x in T.structs if x.id == 'feed:VIN')
    assert s.info['I_A'] == 1.0 and set(s.info['amps']) == {'J1', 'U1'}      # no capacitor, no TVS: no DC through them
    # 1 % (the evaluator's LOSS_SHARE) of 12 V x 1 A
    assert r['alloc']['value'] == pytest.approx(0.01 * 12.0 * 1.0 * 1e3)
    # the connector moved away from the converter: more copper carries the input current
    far = dict(p)
    x, y, rot, sd = far['uuid-J1']
    far['uuid-J1'] = (46.0, 5.0, rot, sd)
    assert _rows(T, far, 'power_hop')['feed:VIN']['value'] > r['value']


def test_a_far_light_load_pulls_less_than_a_near_heavy_one():
    """Each load at its own current: 10 mm more copper to the 10 mA load costs (0.01 / 3.29)^2 x the width ratio of
    what 10 mm more to the 3.29 A load costs. Priced at the net's full current on every edge, both cost the same."""
    b, brief = _loaded_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', power_pull='i2r', power_feeds=FEEDS))
    p = T.bv.pose0()
    v0 = _rows(T, p, 'power_hop')['feed:VOUT']['value']

    def moved(u, dx, dy):
        q = dict(p)
        x, y, r, s = q[u]
        q[u] = (x + dx, y + dy, r, s)
        return _rows(T, q, 'power_hop')['feed:VOUT']['value'] - v0
    heavy, light = moved('uuid-U5', 0.0, 10.0), moved('uuid-U6', 0.0, -3.0)
    assert heavy > 0 and light > 0
    assert light / 3.0 < 1e-3 * heavy / 10.0
    # and the value is the tree's I^2 R: U6's own edge carries 10 mA, not the rail's 3.3 A
    from haslam.physics import feeds as FE
    pts, amps = [], []
    st = next(x for x in T.structs if x.id == 'feed:VOUT')
    for t in st.comps[0].T:
        f = next(f for f in b.footprints if f.ref == T.bv.parts[t.i].ref)
        pts.append((f.x + t.lx, f.y - t.ly))
        amps.append(st.info['amps'][f.ref])
    assert v0 == pytest.approx(FE.tree_loss(pts, amps, st.info['w_class_mm']) * 1e3, rel=1e-9)


def test_feed_term_uses_the_evaluators_plan_when_no_currents_are_given():
    b, brief = buck_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', power_pull='i2r'))
    hops = [s for s in T.structs if s.kind == 'power_hop']
    assert hops or any('power_pull i2r' in w for w in T.warnings)     # priced, or the missing plan is reported


def _rail_board():
    """buck_board without its converter in the brief: plain rails, VOUT feeding U5 from L1 and U6 from the same."""
    b, brief = _loaded_board()
    brief['structures'] = [s for s in brief.get('structures') or [] if not str(s.get('id', '')).startswith('cell:')]
    return b, brief


def test_a_rail_without_a_converter_cell_is_priced_too():
    b, brief = _rail_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', power_pull='i2r', power_feeds=FEEDS))
    p = T.bv.pose0()
    rows = _rows(T, p, 'power_hop')
    assert 'feed:VOUT' in rows and 'feed:GND' not in rows
    far = dict(p)
    x, y, r, s = far['uuid-U5']
    far['uuid-U5'] = (x, y + 10.0, r, s)
    assert _rows(T, far, 'power_hop')['feed:VOUT']['value'] > rows['feed:VOUT']['value']


def test_a_rail_too_light_to_matter_anywhere_on_the_board_is_left_out():
    b, brief = _rail_board()
    light = {k: a * 1e-4 for k, a in FEEDS.items()}
    T = Terms(b, brief, knobs=Knobs(jit='off', power_pull='i2r', power_feeds=light))
    assert not _rows(T, T.bv.pose0(), 'power_hop')


def test_a_rail_its_own_zone_carries_is_a_sheet_not_a_track():
    from shapely.geometry import box
    b, brief = _rail_board()
    T = Terms(b, brief, knobs=Knobs(jit='off', power_pull='i2r', power_feeds=FEEDS))
    ctx = type('C', (), dict(t=T, bv=T.bv))
    by = {'VOUT': {p.i: 1.0 for p in T.bv.parts if 'VOUT' in p.pad_net}}
    x0, y0, x1, y1 = T.bv.bbox
    T.bv.zones = [('VOUT', 'F.Cu', box(x0 - 5, y0 - 5, x1 + 5, y1 + 5))]
    assert BD._sheet_rails(ctx, by) == {'VOUT'}
    T.bv.zones = [('VOUT', 'F.Cu', box(x1 - 1, y1 - 1, x1, y1))]     # the fixture's pads are at the origin
    assert BD._sheet_rails(ctx, by) == set()


def test_ipc_width():
    assert BD._ipc_width_mm(0.0) == 0.0
    assert 0.25 <= BD._ipc_width_mm(1.0) <= 0.45           # ~12 mil for 1 A at 10 K on 1 oz
    assert BD._ipc_width_mm(3.0) > BD._ipc_width_mm(1.0)


@pytest.mark.parametrize('jit', ['off', 'on'])
def test_delta_matches_total(jit):
    b, brief = _loaded_board()
    T = Terms(b, brief, knobs=Knobs(jit=jit, power_pull='both', power_feeds=FEEDS))
    p = T.bv.pose0()
    rng = random.Random(5)
    for _ in range(30):
        u = rng.choice(sorted(T.parts()))
        x, y, r, s = p[u]
        q = (x + rng.uniform(-4, 4), y + rng.uniform(-4, 4), rng.choice((0.0, 90.0)), s)
        p2 = dict(p)
        p2[u] = q
        assert T.delta(p, [u], [q]) == pytest.approx(T.total(p2) - T.total(p), rel=1e-6, abs=1e-9)
