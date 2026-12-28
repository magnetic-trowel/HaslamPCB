# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Burnt connections: which copper burns, how they are counted, and that the ranked judge counts them as open."""
from types import SimpleNamespace as NS

import pytest

from haslam.joint.scorecard import Scorecard, accept
from haslam.physics import burnt, width
from haslam.rank import board_rank


def _pad(num, x, y, w=2.0):
    return NS(number=num, net="P", layers=["F.Cu"], shape="rect", size=(w, w), lx=x, ly=y, lrot=0.0, offset=(0.0, 0.0),
              rratio=0.0, outline=None, layer_shapes=None, drill=0.0, slot=None)


def _board(tracks, vias=(), pads=((1, 0, 0), (2, 40, 0))):
    fp = NS(ref="J1", x=0.0, y=0.0, rot=0.0, side="front", pads=[_pad(str(n), x, y) for n, x, y in pads])
    ts = [NS(net="P", layer=l, start=a, end=b, mid=None, width=w) for l, a, b, w in tracks]
    vs = [NS(net="P", x=x, y=y, size=0.6, drill=0.3, layers=None, type="through") for x, y in vias]
    st = NS(copper=["F.Cu", "B.Cu"], cu_thickness=[0.035, 0.035], gaps=[1.53])
    return NS(footprints=[fp], tracks=ts, vias=vs, stackup=st, thickness=1.6)


def _burnt(board, amps=15.0, inj=None, **kw):
    r = burnt.connections(board, inj or {"J1.1": amps, "J1.2": -amps}, **kw)
    assert not r["unresolved"]
    return r["burnt"]


def test_a_long_thin_track_burns_and_a_wide_one_does_not():
    thin, wide = [("F.Cu", (0, 0), (40, 0), 0.25)], [("F.Cu", (0, 0), (40, 0), 10.0)]
    got = _burnt(_board(thin))
    assert [b["net"] for b in got] == ["P"] and got[0]["rise_c"] > 80 and got[0]["layer"] == "F.Cu"
    assert _burnt(_board(wide)) == []
    assert _burnt(_board(thin), amps=0.2) == []


def test_missing_a_design_limit_is_no_burn():
    # Between the gate's 10 K and the laminate's limit: warm, not broken.
    amps = width.ampacity(1.0, 0.035, 30.0)
    assert _burnt(_board([("F.Cu", (0, 0), (40, 0), 1.0)]), amps=amps) == []


@pytest.mark.parametrize("w", [0.25, 1.0, 4.0])
def test_a_long_track_burns_where_its_own_film_puts_the_laminates_limit(w):
    track, pads = [("F.Cu", (0, 0), (200, 0), w)], ((1, 0, 0), (2, 200, 0))
    # The film is linear: far from its ends the track rises 10 K at its ampacity for 10 K, and by the square of the current.
    amps = width.ampacity(w, 0.035, 10.0) * (burnt.limit_k(50.0) / 10.0) ** 0.5
    assert _burnt(_board(track, pads=pads), amps=0.88 * amps) == []
    assert len(_burnt(_board(track, pads=pads), amps=1.12 * amps)) == 1
    assert len(_burnt(_board(track, pads=pads), amps=0.88 * amps, ambient_c=80.0)) == 1


def test_each_run_of_burnt_copper_is_one_connection():
    split = [("F.Cu", (0, 0), (15, 0), 0.25), ("F.Cu", (15, 0), (45, 0), 12.0), ("F.Cu", (45, 0), (60, 0), 0.25)]
    assert len(_burnt(_board(split, pads=((1, 0, 0), (2, 60, 0))), amps=4.0)) == 2
    # One thin track that changes layer half way burns once.
    through = [("F.Cu", (0, 0), (20, 0), 0.25), ("B.Cu", (20, 0), (30, 0), 0.25), ("F.Cu", (30, 0), (40, 0), 0.25)]
    assert len(_burnt(_board(through, vias=((20, 0), (30, 0))), amps=4.0)) == 1


def test_an_open_pin_hides_no_burn():
    pads = ((1, 0, 0), (2, 40, 0), (3, 40, 20))
    inj = {"J1.1": 15.0, "J1.2": -10.0, "J1.3": -5.0}
    got = _burnt(_board([("F.Cu", (0, 0), (40, 0), 0.25)], pads=pads), inj=inj)
    assert len(got) == 1 and got[0]["amps"] == pytest.approx(10.0)
    assert _burnt(_board([], pads=pads), inj=inj) == []


def test_pours_are_read_only_when_a_track_could_burn():
    def fills():
        raise AssertionError("not needed")
    assert _burnt(_board([("F.Cu", (0, 0), (40, 0), 1.0)]), amps=0.5, fills=fills) == []


def test_a_pour_over_the_thin_track_carries_its_current():
    import shapely as sh
    board = _board([("F.Cu", (0, 0), (40, 0), 0.25)])
    assert _burnt(board, fills={"P": {"F.Cu": [sh.box(-1, -6, 41, 6)]}}) == []


def test_a_burnt_connection_ranks_as_an_open_one():
    assert board_rank(3, 0, burnt=2) == board_rank(5, 0)
    assert board_rank(0, 0, burnt=1) > board_rank(0, 0)
    hot = [dict(net="P", amps=15.0, rise_c=700.0, x=0, y=0, layer="F.Cu")]
    whole, burning = Scorecard(unconnected=1), Scorecard(burnt=hot * 2)
    assert accept(burning, whole)[0] and not accept(whole, burning)[0]
    assert not Scorecard(burnt=hot).clean and Scorecard(burnt=hot).to_dict()["burnt"] == hot


def test_copper_width_is_the_disc_that_covers_the_point():
    import numpy as np
    import shapely as sh

    from haslam.physics.copper_sheet import _local_width
    metal = sh.union_all([sh.box(0, -.25, 20, .25), sh.box(20, -4, 30, 4)])
    got = _local_width(metal, np.array([[10., 0.], [25., 0.], [10., .2]]), 5.)
    assert got[1] == 5. and got[0] == pytest.approx(.5, rel=.2) and got[2] == pytest.approx(.5, rel=.45)
