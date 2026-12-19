# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""fastloop.loop_fast floors the distance between two strips' filaments at the narrower strip's GMD, as the place
terms' kernel does. Without the floor, a strip running back over another had a mutual above both self terms, and
routed decap loops read below zero and were dropped as degenerate. The loops below are routed decap loops on router
outputs, as critical_recheck.pair_loop builds them (rp2040-decoder C3 -> U1, sh-esp32 C1009 -> U401)."""
import math

import pytest

from haslam.physics.fastloop import loop_fast, strip_self

INF = math.inf

# C3 -> U1, no plane under most of it: the rail hop ends in a dead-end stub at (147.58, 91.235) and comes back
RP2040 = [(152.125, 97.825, 151.923, 97.31, 0.8, INF), (151.923, 97.31, 151.123, 96.51, 0.8, INF),
          (151.123, 96.51, 150.003, 94.986, 2.0, INF), (150.003, 94.986, 148.925, 93.908, 0.25, INF),
          (148.925, 93.908, 148.925, 93.575, 0.3, INF), (148.925, 93.575, 150.475, 93.575, 0.9, INF),
          (150.475, 93.575, 149.67, 92.77, 0.25, INF), (149.67, 92.77, 147.888, 92.77, 0.25, INF),
          (147.888, 92.77, 147.58, 92.462, 0.6, INF), (147.58, 92.462, 147.58, 91.235, 0.5, INF),
          (147.58, 91.235, 147.58, 92.462, 0.25, INF), (147.58, 92.462, 147.58, 94.038, 0.25, 1.316),
          (147.58, 94.038, 147.58, 95.415, 0.25, INF), (147.58, 95.415, 147.58, 95.58, 1.2, INF),
          (147.58, 95.58, 149.825, 97.825, 0.6, INF), (149.825, 97.825, 152.125, 97.825, 0.5, INF)]

# C1009 -> U401: the IC body closes back along the line of the hops (y = 92.855)
ESP32 = [(171.175, 92.855, 170.5, 92.855, 0.5, 1.03), (170.5, 92.855, 170.0, 92.255, 0.5, INF),
         (170.0, 92.255, 168.74, 90.94, 2.0, INF), (168.74, 90.94, 168.721, 90.219, 0.2, INF),
         (168.721, 90.219, 168.7, 90.22, 0.09, 1.545), (168.7, 90.22, 167.4, 90.22, 0.09, 1.545),
         (167.4, 90.22, 167.4, 91.18, 0.56, 1.795), (167.4, 91.18, 167.39, 91.9, 0.2, INF),
         (167.39, 91.9, 167.6, 91.9, 1.2, INF), (167.6, 91.9, 167.6, 92.855, 1.2, INF),
         (167.6, 92.855, 166.225, 92.855, 0.5, INF), (166.225, 92.855, 171.175, 92.855, 0.3, INF)]
ESP32_V = [(167.4, 90.22, 1.545, 1.795, 0.133), (167.4, 91.18, 1.795, 1.545, 0.133)]


def _rect_and_stub(h, w=0.3):
    rect = [(0, 0, 5, 0, w, h), (5, 0, 5, 3, w, h), (5, 3, 0, 3, w, h), (0, 3, 0, 0, w, h)]
    return rect, rect[:1] + [(5, 0, 8, 0, w, h), (8, 0, 5, 0, w, h)] + rect[1:]


def test_a_strip_retraced_over_itself_cancels_in_free_space():
    rect, stub = _rect_and_stub(INF)
    assert loop_fast(stub) == pytest.approx(loop_fast(rect), rel=1e-6)


@pytest.mark.parametrize("h, w", [(0.1, 0.3), (0.2, 0.3), (1.0, 2.0)])
def test_a_retraced_strip_over_a_plane_adds_little(h, w):
    """Over a plane the self term is the microstrip L' and the image mutual a filament pair at 2h, so the stub does
    not cancel exactly (as in the place terms' kernel), but it moves the loop by a few per cent, not below zero."""
    rect, stub = _rect_and_stub(h, w)
    assert abs(loop_fast(stub) - loop_fast(rect)) < 0.05 * loop_fast(rect)


def test_routed_decap_loops_with_retraced_copper_are_positive():
    v = loop_fast(RP2040)
    assert math.isfinite(v) and v > 0
    # the stub out and back (0.5 and 0.25 mm wide) adds at most its own two strips' inductance
    bare = RP2040[:9] + RP2040[11:]
    stub = strip_self(1.227, 0.5, INF) + strip_self(1.227, 0.25, INF)
    assert abs(v - loop_fast(bare)) < stub
    v = loop_fast(ESP32, ESP32_V)
    assert math.isfinite(v) and v > 0


def test_coincident_strips_of_different_widths_never_go_below_zero():
    """A narrow strip back over a wide one (a 0.3 mm track retracing a 0.5 mm one 0.025 mm off, the open-hop
    stand-ins of a capacitor right under a BGA's pins): their GMD is the wider strip's, so the pair keeps
    |L1 - L2| >= 0; the narrower strip's GMD gave -0.08 nH."""
    H = [(149.951, 108.454, 149.951, 108.479, 0.378, INF), (149.951, 108.479, 150.951, 108.479, 0.5, INF),
         (150.951, 108.479, 150.951, 108.454, 0.378, INF), (150.951, 108.454, 149.951, 108.454, 0.3, INF)]
    assert loop_fast(H) >= 0.0


def test_an_unrouted_hop_between_layers_is_not_measured_flat():
    """A capacitor on B.Cu right under its load's pins on F.Cu with no copper between them (a router that left the
    rail open): the straight stand-in has no through-board extent, so the loop is not measured (open hop)."""
    from place_terms_fixtures import NETS, board, cap0402, fp
    from haslam.route import critical_recheck as CR
    u1 = fp('U1', 'Package_BGA:BGA-64', [('H4', '3V3', 0.0, 0.0, 0.3, 0.3), ('H3', 'GND', 1.0, 0.0, 0.3, 0.3)], 20.0, 20.0)
    c1 = cap0402('C1', '3V3', 'GND', 20.5, 20.025)
    for p in c1.pads:
        p.layers = ['B.Cu']
    c1.side = 'B'
    b = board([u1, c1], planes=())
    rb = CR.RoutedBoard(b, fills={}, brief=dict(nets=NETS, parts={}))
    assert CR.pair_loop(rb, 'uuid-U1', ['H4'], 'uuid-C1', '3V3', 'GND', ['H3']) == (None, 1)
