# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Routed decap loops (haslam.route.critical_recheck) on a small through-hole board modelled on the case that was
counted missing (46nori z80atmega128, human layout): logic ICs on one shared VCC rail, each with a through-hole
capacitor in line beside its power pin, a ground plane on In1.Cu and a ground pour on B.Cu.

- The brief gives each capacitor to no one IC (caps_p ~ 1/loads), so the place terms price it as a nearest-load
  structure (decap:<rail>:<ref>:nearest); the evaluator measured only owned capacitors and reported the ICs'
  decaps without a value.
- A through-hole pad's centre is its drill, which no fill covers: the plane under the capacitor was not found, the
  return was taken through the B.Cu pour, and the in-line loop came out negative (dropped as degenerate)."""
import math

import pytest
from place_terms_fixtures import NETS, board
from shapely.geometry import Point, box
from shapely.ops import unary_union

from haslam.board.model import Footprint, Pad, Track
from haslam.route import critical_recheck as CR

ALL = ['F.Cu', 'In1.Cu', 'In2.Cu', 'B.Cu']
DRILL = 0.8
PAD = 1.6


def _tht(ref, lib, pads, x, y, value=''):
    ps = [Pad(number=str(n), net=net, kind='thru_hole', shape='circle', size=(PAD, PAD), lx=lx, ly=ly, lrot=0.0,
              x=0.0, y=0.0, layers=list(ALL), drill=DRILL) for n, net, lx, ly in pads]
    court = box(min(p.lx for p in ps) - 1.5, min(p.ly for p in ps) - 1.5, max(p.lx for p in ps) + 1.5,
                max(p.ly for p in ps) + 1.5)
    return Footprint(ref=ref, value=value, lib_id=lib, uuid=f'uuid-{ref}', x=x, y=y, rot=0.0, side='F', locked=False,
                     attrs=['through_hole'], fields={'Reference': ref, 'Value': value}, pads=ps, courtyard=[court])


def _board():
    """U1, U2 (power pin 1 = 3V3, return pin 2 = GND 2.54 mm to its left) and C1, C2 (2.5 mm pitch) in line to
    their right, joined by F.Cu tracks."""
    fps, tracks = [], []
    for k, x in ((1, 15.0), (2, 40.0)):
        fps.append(_tht(f'U{k}', 'Package_DIP:DIP-14_W7.62mm',
                        [('1', '3V3', 0.0, 0.0), ('2', 'GND', -2.54, 0.0), ('3', f'S{k}', 0.0, 7.62)], x, 20.0))
        fps.append(_tht(f'C{k}', 'Capacitor_THT:C_Disc_D3.8mm_W2.6mm_P2.50mm',
                        [('1', '3V3', -1.25, 0.0), ('2', 'GND', 1.25, 0.0)], x + 4.6, 20.0, '100nF'))
        tracks.append(Track(uuid=f't{k}', net='3V3', layer='F.Cu', width=0.5, start=(x, 20.0), end=(x + 3.35, 20.0)))
    b = board(fps, size=(60.0, 40.0), planes=(('GND', 'In1.Cu'), ('GND', 'B.Cu')))
    b.tracks = tracks
    return b


def _fills(b, layers=('In1.Cu', 'B.Cu')):
    """GND fill as KiCad leaves it on `layers`: the board minus every drill and an antipad around the other nets'
    pads (the ground pads keep their copper joined to the fill)."""
    holes = []
    for f in b.footprints:
        for p in f.pads:
            c = Point(f.x + p.lx, f.y + p.ly)
            holes.append(c.buffer(DRILL / 2 if p.net == 'GND' else PAD / 2 + 0.3))
    full = box(0, 0, 60, 40).difference(unary_union(holes))
    return {'GND': {ly: list(getattr(full, 'geoms', [full])) for ly in layers}}


def _brief():
    parts = {f'uuid-{r}': {'ref': r, 'kind': k} for r, k in
             (('U1', 'ic'), ('U2', 'ic'), ('C1', 'capacitor'), ('C2', 'capacitor'))}
    st = [dict(id=f'decap:U{k}:3V3', kind='decap', confidence=0.9, ic=f'uuid-U{k}', power_pins=['1'],
               ground_pins=['2'], rail='3V3', ground='GND', caps=[f'uuid-C{k}'], hf_caps=[f'uuid-C{k}'],
               caps_p={f'uuid-C{k}': 0.058}, pin_caps={}, pairing='nearest_pin', function='load', shared_by=2)
          for k in (1, 2)]
    return dict(nets=NETS, parts=parts, structures=st)


def test_plane_under_a_through_hole_pad_is_found_at_its_copper_not_its_drill():
    b = _board()
    rb = CR.RoutedBoard(b, fills=_fills(b), brief=_brief())
    tg = rb.terminal('uuid-C1', ['2'])
    assert CR._gnd_layer(rb, 'F.Cu', tg['x'], tg['y']) is None          # the centre is the drill
    assert CR._plane_layer(rb, 'F.Cu', tg) == 'In1.Cu'                 # the nearest plane meets the pad


def test_in_line_through_hole_decap_loop_is_measured_over_its_plane():
    b = _board()
    rb = CR.RoutedBoard(b, fills=_fills(b), brief=_brief())
    v, opens = CR.pair_loop(rb, 'uuid-U1', ['1'], 'uuid-C1', '3V3', 'GND', ['2'])
    assert opens == 0 and math.isfinite(v) and v > 0
    # the plane 0.1 mm under the loop (In1) holds it far lower than the B.Cu pour alone 1.5 mm down
    rb_far = CR.RoutedBoard(b, fills=_fills(b, ('B.Cu',)), brief=_brief())
    v_far, _ = CR.pair_loop(rb_far, 'uuid-U1', ['1'], 'uuid-C1', '3V3', 'GND', ['2'])
    assert math.isfinite(v_far) and v < v_far


def test_unowned_capacitors_are_measured_as_their_nearest_load_structures():
    b = _board()
    out = CR.board_physics(b, brief=_brief(), fills=_fills(b), rails=False)
    assert out['_pooled'] == {'decap:U1:3V3': ['decap:3V3:C1:nearest'], 'decap:U2:3V3': ['decap:3V3:C2:nearest']}
    dec = {k: v for k, v in out.items() if not k.startswith('_') and v.get('kind') == 'decap'}
    assert sorted(dec) == ['decap:3V3:C1:nearest', 'decap:3V3:C2:nearest']
    for k, load in (('decap:3V3:C1:nearest', 'U1'), ('decap:3V3:C2:nearest', 'U2')):
        assert dec[k]['load'] == load                                       # each serves the load beside it
        assert dec[k]['value'] > 0 and dec[k]['u'] == pytest.approx(dec[k]['value'] / dec[k]['alloc'], rel=1e-3)
    # the two layouts are the same: so are their loops
    assert dec['decap:3V3:C1:nearest']['value'] == pytest.approx(dec['decap:3V3:C2:nearest']['value'], rel=1e-6)


def test_load_without_a_return_pin_closes_its_loop_through_the_plane():
    """A split-supply op-amp (zoxnoxious poledancer U1: +12 V pin, no ground pin) with its 0603 in line beside the
    pin over the In1 ground plane: the return is the plane's image under the strips; a strip drawn back along them
    cancelled the loop (degenerate)."""
    from place_terms_fixtures import cap0402, fp
    u1 = fp('U1', 'Package_SO:TSSOP-14', [('4', '3V3', 0.0, 0.0, 1.0, 0.3), ('11', 'VEE', 0.0, 3.0, 1.0, 0.3)], 20.0, 20.0)
    c3 = cap0402('C3', '3V3', 'GND', 17.5, 20.0, 180.0)
    b = board([u1, c3], planes=(('GND', 'In1.Cu'),))
    b.tracks = [Track(uuid='t', net='3V3', layer='F.Cu', width=0.3, start=(20.0, 20.0), end=(18.0, 20.0))]
    rb = CR.RoutedBoard(b, fills={'GND': {'In1.Cu': [box(0, 0, 60, 40)]}}, brief=dict(nets=NETS, parts={}))
    v, opens = CR.pair_loop(rb, 'uuid-U1', ['4'], 'uuid-C3', '3V3', 'GND', [])
    assert opens == 0 and math.isfinite(v) and v > 0


def _bga_cap_under(routed):
    """U1 (BGA, F.Cu) with 3V3 on H4 and GND on H3 1 mm apart; C1 (0402) on B.Cu right under them; routed: a
    via in each pad joins them (0.45/0.2 mm, the JLCPCB standard drill); unrouted: nothing between them."""
    from place_terms_fixtures import cap0402, fp
    from haslam.board.model import Via
    u1 = fp('U1', 'Package_BGA:BGA-64', [('H4', '3V3', 0.0, 0.0, 0.3, 0.3), ('H3', 'GND', 1.0, 0.0, 0.3, 0.3)], 20.0, 20.0)
    c1 = cap0402('C1', '3V3', 'GND', 20.5, 20.0)
    for p in c1.pads:
        p.layers = ['B.Cu']
    c1.side = 'B'
    b = board([u1, c1], planes=())
    if routed:
        b.vias = [Via(uuid='v1', net='3V3', x=20.0, y=20.0, size=0.45, drill=0.2, layers=list(ALL)),
                  Via(uuid='v2', net='GND', x=21.0, y=20.0, size=0.45, drill=0.2, layers=list(ALL))]
    return b


@pytest.mark.parametrize("plane", [False, True])
def test_an_unrouted_cap_under_a_bga_costs_at_least_the_routed_one(plane):
    """A hop left open between layers is drawn with the via the missing copper needs (the barrel from the stackup,
    the board's via drill): it never reads cheaper than the same connection routed with vias. Without the via the
    stand-in was flat and read about 0 nH (LimeSDR-USB, trx055 bridge outputs)."""
    vals, rbs = {}, {}
    for routed in (False, True):
        b = _bga_cap_under(routed)
        fills = {}
        if plane:
            g = box(0, 0, 60, 40).difference(Point(20.0, 20.0).buffer(0.4)) if routed else box(0, 0, 60, 40)
            fills = {'GND': {'In1.Cu': [g]}}
        rb = CR.RoutedBoard(b, fills=fills, brief=dict(nets=NETS, parts={}))
        vals[routed] = CR.pair_loop(rb, 'uuid-U1', ['H4'], 'uuid-C1', '3V3', 'GND', ['H3'])
        rbs[routed] = rb
    (v_open, n_open), (v_routed, n_routed) = vals[False], vals[True]
    assert n_open == 2 and n_routed == 0                      # the open hops stay counted as open
    assert math.isfinite(v_routed) and v_routed > 0
    assert v_open >= v_routed * (1 - 1e-9)
    assert any('JLCPCB' in a for a in rbs[False].assumed)    # no via on the board: the drill is assumed, and said so
    assert not rbs[True].assumed


@pytest.mark.parametrize("w,g1,g2", [(1.0, 0.15, 0.15), (0.25, 0.2, 0.2), (1.0, 5.0, 5.0)])
def test_coplanar_height_carries_the_textbook_inductance(w, g1, g2):
    """L' of a strip between two return half-planes in its own layer: (mu0 / 4) K(k') / K(k), k = w / (w + 2 g)."""
    from scipy.special import ellipk

    from haslam.physics.kernels import lprime_hj
    k2 = (w / (w + 2 * g1)) ** 2
    want = 0.1 * math.pi * ellipk(1 - k2) / ellipk(k2)                      # nH/mm
    assert lprime_hj(w, CR.coplanar_h(w, g1, g2)) == pytest.approx(want, rel=1e-6)
    one = CR.coplanar_h(w, g1, math.inf)                                    # return copper on one side only: more
    assert CR.coplanar_h(w, g1, g2) < one < math.inf
    assert CR.coplanar_h(w, math.inf, math.inf) == math.inf


@pytest.mark.parametrize("x_cap", [35.0, 45.0])
def test_a_rail_track_in_the_plane_layer_is_not_the_planes_image(x_cap):
    """The rail joins a through-hole capacitor on B.Cu, the layer of the ground pour. That track was dropped as the
    plane's image current, so a hop of any length cost nothing (matthewataylor, starts-16: 3.16 nH for an 11 mm
    hop, 13 nH for the same hop on F.Cu). It is the rail's own copper: longer costs more."""
    u1 = _tht('U1', 'Package_DIP:DIP-14_W7.62mm', [('1', '3V3', 0.0, 0.0), ('2', 'S1', 0.0, 7.62)], 15.0, 20.0)
    c1 = _tht('C1', 'Capacitor_THT:C_Disc_D3.8mm_W2.6mm_P2.50mm', [('1', '3V3', -1.25, 0.0), ('2', 'GND', 1.25, 0.0)],
              x_cap, 20.0, '100nF')
    b = board([u1, c1], size=(60.0, 40.0), planes=(('GND', 'B.Cu'),))
    ln = x_cap - 1.25 - 15.0
    vals = {}
    for layer in ('F.Cu', 'B.Cu'):
        b.tracks = [Track(uuid='t', net='3V3', layer=layer, width=0.5, start=(15.0, 20.0), end=(15.0 + ln, 20.0))]
        fills = _fills(b, ('B.Cu',))
        if layer == 'B.Cu':
            slot = box(15.0, 20.0 - 0.45, 15.0 + ln, 20.0 + 0.45)           # the track and 0.2 mm either side
            fills = {'GND': {'B.Cu': [g.difference(slot) for g in fills['GND']['B.Cu']]}}
        rb = CR.RoutedBoard(b, fills=fills, brief=dict(nets=NETS, parts={}))
        vals[layer], opens = CR.pair_loop(rb, 'uuid-U1', ['1'], 'uuid-C1', '3V3', 'GND', [])
        assert opens == 0
    # between coplanar ground edges 0.2 mm away: 0.35 nH/mm; over the plane 1.5 mm down more
    assert vals['B.Cu'] > 0.3 * ln
    assert vals['B.Cu'] < vals['F.Cu']
