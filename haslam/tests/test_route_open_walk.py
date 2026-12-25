# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.open_walk on the synthetic board: a step can be taken back exactly, and the walk ends at its best board."""
import critical_fixtures as F
from haslam.board.kicad_file import load
from haslam.budget import now
from haslam.route import constraints as CN
from haslam.route import critical_write as W
from haslam.route import open_walk as OW

NET = "Net-(U2-XTAL1)"
X = 114.7


def _walk(d):
    """The fixture with a +3V3 wall on both layers between Y1/U2 and C4."""
    p = F.write_board(d)
    info = F.synth_info(load(p))
    W.append_items(p, p, tracks=[("+3V3", l, 0.25, (X, 100.6), (X, 129.4), W.new_uuid(), False) for l in ("F.Cu", "B.Cu")])
    return p, info, OW.Walk(p, info, CN.plan(info, p, {}), [], {}, [NET])


def _copper(w):
    return {id(it) for it in w.sp.existing + w.sp.routed if it.kind in ("track", "via")}


def test_a_step_is_taken_back_exactly(tmp_path):
    _, _, w = _walk(tmp_path)
    snap, before, total = w.snapshot(), _copper(w), w.total
    while w.step(NET) and _copper(w) == before:
        pass
    assert _copper(w) != before
    w.restore(snap)
    assert _copper(w) == before and w.total == total


def test_the_walk_ends_at_its_best_board_and_writes_it(tmp_path):
    p, info, w = _walk(tmp_path)
    before = list(w.sp.existing)
    r = OW.search(w, now() + 60, log=lambda m: None)
    assert r["end"] == w.total <= r["start"] and NET not in w.open
    out = tmp_path / "out.kicad_pcb"
    w.write(p, out, before)
    assert OW.Walk(out, info, CN.plan(info, out, {}), [], {}, [NET]).total == 0
