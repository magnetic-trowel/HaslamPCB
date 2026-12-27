# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Analytic slot, terminal and radius tests for continuous trace offsets."""
from types import SimpleNamespace as NS

import numpy as np
import pytest
import shapely as sh

from haslam.stage.shoulder import continuous, shoulders


def board():
    return NS(footprints=[], outline=[sh.box(0, 0, 12, 10)])


def test_narrow_asymmetric_slot_between_coarse_offset_samples():
    lines = [("S", 0, (2, 5), (10, 5)), ("A", 0, (2, 4.599), (10, 4.599)),
             ("B", 0, (2, 5.48), (10, 5.48))]
    width = [.2, .2, .2]
    _, coarse = shoulders(board(), lines, width, [], ["S"], gap=.2, limit=3.1)
    assert coarse[0] == .2
    result, w = continuous(board(), lines, width, [], {"S": 3.1}, gap=.2, limit=3.1)
    # The low side has 1 micron to spare. High side has 80 microns.
    assert .279 <= w[0] <= .281
    assert result[0][2][1] > 5
    assert result[1:] == lines[1:] and list(w[1:]) == width[1:]
    for a in (1, 2):
        assert sh.LineString(result[a][2:]).distance(sh.LineString(result[0][2:])) >= .3 + w[0]/2


def test_round_ends_of_diagonal_capsule_and_through_barrel():
    lines = [("S", 0, (2.1234564, 2.1234566), (7., 7.))]
    via = dict(net="G", x=7.4, y=7., size=.32)
    result, w = continuous(board(), lines, [.18], [via], {"S": .7}, gap=.12, limit=2.)
    assert w[0] > .18
    for a, b in zip(lines[0][2:], result[0][2:]):
        assert np.linalg.norm(np.subtract(a, b)) <= (w[0] - .18)/2
        assert tuple(np.round(b, 6)) == b
    assert sh.LineString(result[0][2:]).distance(sh.Point(7.4, 7.)) >= w[0]/2 + .16 + .12


def test_independent_ends_clear_opposed_barrels_without_losing_original_copper():
    lines = [("S", 0, (2., 5.), (10., 5.))]
    vias = [dict(net="G", x=x, y=y, size=.4) for x,y in [(2.,4.49),(10.,5.51)]]
    args = (board(), lines, [.2], vias, {"S": .65})
    _, old = continuous(*args, gap=.2, limit=1.)
    result, width = continuous(*args, gap=.2, limit=1., steer=True)
    assert width[0] > old[0]
    a, b = result[0][2:]
    assert a[1] > 5 and b[1] < 5
    for pt, q, via in zip(lines[0][2:], (a,b), vias):
        assert np.linalg.norm(np.subtract(pt,q)) <= (width[0]-.2)/2
        assert sh.LineString([a,b]).distance(sh.Point(via["x"],via["y"])) >= .4 + width[0]/2


def test_cap_and_layer_and_no_shrink():
    lines = [("S", 0, (2., 3.), (10., 3.)), ("G", 1, (2., 3.), (10., 3.)),
             ("T", 0, (2., 7.), (10., 7.))]
    result, w = continuous(board(), lines, [.2, .7, .2], [],
                           {"S": .45, "G": .1, "T": 3.}, gap=.2, limit=.6)
    assert result == lines
    assert list(w) == [.45, .7, .6]


def test_competing_nets_recheck_prior_grants_and_respect_voids():
    lines = [("A", 0, (2., 4.), (10., 4.)), ("B", 0, (2., 5.), (10., 5.))]
    voids = [sh.box(1., 3., 11., 3.69), sh.box(1., 5.31, 11., 6.)]
    result, w = continuous(board(), lines, [.2, .2], [], {"A": .6, "B": .65},
                           gap=.2, limit=2., voids=voids)
    assert w[0] == .6
    assert .2 < w[1] < .65
    a, b = [sh.LineString(t[2:]) for t in result]
    assert a.distance(b) >= .2 + w.sum()/2
    for seg, radius in zip((a, b), w/2):
        assert min(seg.distance(g) for g in voids) >= radius + .2


def test_outline_cutout_and_empty_inputs():
    b = board()
    empty, w = continuous(b, [], [], [], {"S": 1.}, gap=.2, limit=1.)
    assert empty == [] and not len(w)
    cut = sh.box(3., 5.62, 7., 7.)
    b.outline[0] = b.outline[0].difference(cut)
    lines = [("S", 0, (2., 5.), (10., 5.))]
    result, w = continuous(b, lines, [.2], [], {"S": .5}, gap=.2, limit=1.)
    assert w[0] == pytest.approx(.5)
    assert sh.LineString(result[0][2:]).distance(cut) >= .51 + .25


def test_exact_tangency_to_surface_pad_only_on_its_layer():
    b = board()
    b.stackup = NS(copper=["F.Cu", "B.Cu"])
    p = NS(net="G", layers=["F.Cu"], drill=0., lx=6., ly=4.2, lrot=0.,
           shape="rect", size=(3., 1.), offset=(0., 0.), rratio=0.)
    b.footprints.append(NS(x=0., y=0., rot=0., side="F", pads=[p]))
    lines = [("S", z, (2., 5.), (10., 5.)) for z in (0, 1)]
    result, w = continuous(b, lines, [.2, .2], [], {"S": .5}, gap=.2, limit=1.)
    assert list(w) == [.5, .5]
    assert result[0][2][1] == pytest.approx(5.15)
    assert result[1] == lines[1]


def test_switch_candidate_uses_narrower_landing_and_preserves_parent(monkeypatch):
    from haslam.stage import switching, commutation
    cell = dict(nets=dict(sw="S"), roles=dict(controller=["U"], inductor=["L"]))
    traces = [("S", 0, (2., 3.), (10., 3.)), ("G", 0, (2., 7.), (10., 7.))]
    b = board()
    b.footprints = [NS(ref=r, pads=[NS(net="S", size=(w, 2.))])
                    for r, w in [("U", .5), ("L", .9)]]
    b.tracks = [NS(net=n, start=a, end=c, width=.2) for n, _, a, c in traces]
    state = NS(board=board(), voids=[], areas=[]), traces, np.array([.2, .2]), []
    monkeypatch.setattr(commutation, "clear_tracks", lambda *a, **kw: None)
    child, route, changes = switching.switch_offset(b, cell, state, 2.)
    assert list(route[2]) == [t.width for t in child.tracks] == [.5, .2]
    assert len(changes) == 1 and changes[0]["net"] == "S"
    monkeypatch.setattr(switching, "winding_clearances", lambda *args: {"S": .15})
    wide, route, _ = switching.switch_offset(b, cell, state, 2., spread=True)
    assert list(route[2]) == [t.width for t in wide.tracks] == [.9, .2]
    assert child.tracks[0].width == .5
    # A narrow opening between drills must not constrain a whole long segment.
    vias = [dict(net="G",x=2.,y=y,size=.6) for y in (2.42,3.58)]
    neck = (*state[:3],vias)
    tapered, route, _ = switching.switch_offset(b, cell, neck, 2., spread=True, steer=True, taper=True)
    assert len(tapered.tracks) == len(route[1]) == len(route[2]) > len(b.tracks)
    assert len(set(t.uuid for t in tapered.tracks)) == len(tapered.tracks)
    assert route[2][0] < max(route[2]) and route[2][-1] == .2
    assert route[1][-1] == traces[-1]
    original = sh.LineString(traces[0][2:]).buffer(.1)
    grown = sh.union_all([sh.LineString([t.start,t.end]).buffer(t.width/2,quad_segs=128)
                          for t in tapered.tracks if t.net=="S"])
    assert grown.buffer(.00001).covers(original)

    def clip(candidate, *args, **kw):
        candidate.tracks[0].width = .19
    monkeypatch.setattr(commutation, "clear_tracks", clip)
    with pytest.raises(ValueError, match="lost parent copper"):
        switching.switch_offset(b, cell, state, 2.)
    assert list(state[2]) == [t.width for t in b.tracks] == [.2, .2]
