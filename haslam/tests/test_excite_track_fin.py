# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""heat.track's rise with conduction along the copper (haslam.excite.dc.track_rises) against limits known without it:
a long track is the chart's, a short neck is conduction to its ends, nothing is hotter than the hottest long track,
and the finite-volume peaks of tools/research/physics/tm_track_fin_fv.py check it."""
import math
from types import SimpleNamespace as NS

import pytest

from haslam import materials as MAT
from haslam.excite import dc as DC

T = 0.035
RHO, K = 1e-3 * MAT.RHO_CU_OHM_MM, 390.0


def _t(x0, x1, w, k, net="V", layer="F.Cu", y=0.0):
    return NS(start=(x0, y), end=(x1, y), mid=None, width=w, layer=layer, net=net, uuid=f"t{k}")


def _bm(vias=(), fills=None, pads=None):
    return NS(m=NS(layers=[NS(name="F.Cu", t=T), NS(name="B.Cu", t=T)]), pads=pads or {}, fills=fills or {},
              b=NS(vias=list(vias), stackup=NS(thickness=1.6)), span=lambda ls: ["F.Cu", "B.Cu"])


def _rises(tracks, amps, bm=None):
    return DC.track_rises(bm or _bm(), tracks, tracks)([(a, t.width, T, True) for a, t in zip(amps, tracks)])


def _neck(L, I=2.0, w=0.127, arm=15.0, W=2.0):
    """L mm of bare neck between the round ends of two tracks W wide, each arm mm overall."""
    x = (L + W) / 2
    ts = [_t(-x - arm + W, -x, W, 0), _t(-x, x, w, 1), _t(x, x + arm - W, W, 2)]
    return _rises(ts, [I] * 3)


def test_a_long_track_reads_the_chart():
    I = 1.5
    assert _rises([_t(0, 200, 0.3, 0)], [I])[0] == pytest.approx(DC.ipc_dT(I, 0.3, T), rel=1e-3)
    # cut into ten: still one track
    ts = [_t(20 * k, 20 * k + 20, 0.3, k) for k in range(10)]
    assert max(_rises(ts, [I] * 10)) == pytest.approx(DC.ipc_dT(I, 0.3, T), rel=1e-3)


def test_the_charts_film_gives_back_the_charts_rise():
    for w, ext in ((0.127, True), (1.0, True), (0.3, False)):
        dT = DC.ipc_dT(1.3, w, T, ext)
        G = DC.chart_film(w, T, ext, dT)
        assert 1.3 ** 2 * RHO / (w * T * 1e-6) / G == pytest.approx(dT, rel=1e-9)


def test_a_short_neck_is_conduction_to_its_ends():
    """0.8 mm of 0.127 mm at 2 A between 2 mm tracks: the chart says 201 K. Conduction alone, ends cold:
    q' L^2 / (8 k w t) = 0.72 K above the ends; the wide tracks' own chart rise at 2 A is about 2.3 K."""
    chart = DC.ipc_dT(2.0, 0.127, T)
    assert chart > 190
    r = _neck(0.8)
    q = 4 * RHO / (0.127 * T * 1e-6)
    own = q * 0.8e-3 ** 2 / (8 * K * 0.127 * T * 1e-6)
    assert own == pytest.approx(0.75, abs=0.05)
    assert own < r[1] < 15
    assert r[1] - max(r[0], r[2]) <= 1.05 * own


@pytest.mark.parametrize("L,fv", [(0.5, 4.3), (0.8, 5.4), (1.0, 6.2), (2.0, 10.3), (5.0, 22.8), (8.0, 33.1), (20.0, 56.4),
                                  (60.0, 72.2)])
def test_against_the_finite_volume_peak(L, fv):
    """FV peaks with copper's temperature coefficient, K (tm_track_fin_fv.py: 2-layer 1.6 mm FR-4, h 10 W/m^2K a side).
    The model is above them, up to the chart's own 2.8 times on a long thin track, but at 0.5 mm, where the wide tracks
    set the rise and the chart reads those 6 % below the FV."""
    assert 0.93 * fv <= _neck(L)[1] <= DC.ipc_dT(2.0, 0.127, T) + 1e-6


def test_monotone_in_length_and_bounded_by_the_chart():
    got = [_neck(L)[1] for L in (0.3, 1, 3, 10, 30, 100)]
    assert got == sorted(got) and got[-1] == pytest.approx(DC.ipc_dT(2.0, 0.127, T), rel=0.01)


def test_a_dead_end_and_a_short_unread_piece():
    """A track without a reading of its own takes its neighbour's current: a 0.1 mm piece between two read ones does
    not cool them; no current at all gives no rise."""
    a, s, b = _t(0, 50, 0.2, 0), _t(50, 50.1, 0.2, 1), _t(50.1, 100, 0.2, 2)
    r = DC.track_rises(_bm(), [a, s, b], [a, b])([(1.0, 0.2, T, True)] * 2)
    assert max(r) == pytest.approx(DC.ipc_dT(1.0, 0.2, T), rel=2e-2)
    assert _rises([a], [0.0]) == [0.0]


def test_a_via_carries_heat_to_copper_on_the_other_layer():
    n = _t(0, 3, 0.15, 0)
    far = _t(3, 40, 3.0, 1, layer="B.Cu")
    v = NS(net="V", x=3.0, y=0.0, size=0.6, drill=0.3, uuid="v", type="through", layers=["F.Cu", "B.Cu"])
    I = 1.0
    alone = _rises([n], [I])[0]
    joined = _rises([n, far], [I, I], _bm([v]))[0]
    assert alone == pytest.approx(DC.ipc_dT(I, 0.15, T), rel=1e-6)
    assert joined < 0.5 * alone


def test_an_arc_is_as_long_as_its_arc():
    r = 5.0
    arc = NS(start=(-r, 0.0), end=(r, 0.0), mid=(0.0, r), width=0.2, layer="F.Cu", net="V", uuid="a")
    arms = [_t(-r - 20, -r, 3.0, 0), _t(r, r + 20, 3.0, 1)]
    got = _rises(arms + [arc], [1.0] * 3)[2]
    L = math.pi * r
    arms2 = [_t(-20, 0, 3.0, 0), _t(L, L + 20, 3.0, 1)]
    want = _rises(arms2 + [_t(0, L, 0.2, 2)], [1.0] * 3)[2]
    assert got == pytest.approx(want, rel=0.05)
