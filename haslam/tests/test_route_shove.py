# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.shove: a connection closed by moving the copper beside its path (synthetic board, no KiCad)."""
import numpy as np
import pytest
from shapely.geometry import Point

from haslam.board.kicad_file import load
from haslam.route import constraints as CN
from haslam.route import critical_write as W
from haslam.route import lastmile as LM
from haslam.route import shove as SH
from haslam.route.critical_space import EXACT_TOL, Space

import critical_fixtures as F

NET = "Net-(U2-XTAL1)"      # C4.1 at (112.52, 120.5), Y1.1 at (116, 120.75), U2.2
X = 114.4


def _space(p, info):
    return Space(load(p), info, plan=CN.plan(info, p, {}))


def _gate(tmp_path, half):
    """C4.1 walled off by locked GND copper but for a slot in the F.Cu wall, edge to edge 2 x half, with an unlocked
    +3V3 via (0.6 mm) in the middle of it, on a B.Cu track that leaves to the right. Returns (board, info, via, track)."""
    p = F.write_board(tmp_path)
    info = F.synth_info(load(p))
    y, r = 120.9, 0.125
    via, low = W.new_uuid(), W.new_uuid()
    W.append_items(p, p, tracks=[
        ("GND", "F.Cu", 2 * r, (X, 100.6), (X, y - half - r), W.new_uuid(), True),
        ("GND", "F.Cu", 2 * r, (X, y + half + r), (X, 129.4), W.new_uuid(), True),
        ("GND", "B.Cu", 2 * r, (113.77, 100.6), (113.77, 129.4), W.new_uuid(), True),
        ("+3V3", "B.Cu", 2 * r, (X, y), (120.0, y), low, False)],
        vias=[("+3V3", X, y, 0.6, 0.3, via, False)])
    return p, info, via, low


def _legal(sp, nets):
    for it in sp.existing:
        if it.net not in nets:
            continue
        if it.kind == "track":
            a, b = it.geom.coords[0], it.geom.coords[-1]
            assert not sp.track_violations(it.net, next(iter(it.layers)), it.width, a, b, ignore=[it], tol=EXACT_TOL)
        else:
            assert not sp.via_violations(it.net, it.geom.x, it.geom.y, size=it.width, drill=it.drill, ignore=[it])


def _close(p, info, out, **kw):
    return LM.close(p, info, _space(p, info).plan, [], out, nets=[NET], rip=False, log=lambda *a: None, **kw)


def test_a_via_in_the_way_moves_aside(tmp_path):
    """Each side of the via is 0.55 mm wide and the track needs 0.65; together there is room for both."""
    p, info, via, low = _gate(tmp_path, 0.85)
    out = tmp_path / "out.kicad_pcb"
    before = _close(p, info, out)
    assert before["failed"] >= 1 and before["moved"] == []
    rep = _close(p, info, out, shove=True)
    assert rep["failed"] == 0 and not rep["ripped"] and set(rep["moved"]) == {via, low}
    sp = _space(out, info)
    assert len(LM.parts(sp, {}, NET)) == 1
    vias = [it for it in sp.existing if it.kind == "via" and it.net == "+3V3"]
    assert len(vias) == 1 and vias[0].width == 0.6 and vias[0].drill == 0.3 and not vias[0].locked
    assert 0.05 < vias[0].geom.distance(Point(X, 120.9)) < 0.6
    # its track came along, still from the via to where it ended
    group = next(q for q in LM.parts(sp, {}, "+3V3") if any(n.item is vias[0] for n in q))
    assert any(n.kind == "track" and n.item.geom.distance(Point(120.0, 120.9)) < 1e-6
               for n in group)
    _legal(sp, (NET, "+3V3"))


@pytest.mark.parametrize("why", ["no room", "locked", "fixed"])
def test_copper_that_cannot_move_leaves_the_board_as_it_was(tmp_path, why):
    p, info, via, low = _gate(tmp_path, 0.3 if why == "no room" else 0.85)
    fixed = [via, low] if why == "fixed" else []
    if why == "locked":
        W.edit(p, p, lock={via, low})
    want = {t.uuid for t in load(p).tracks} | {v.uuid for v in load(p).vias}
    out = tmp_path / "out.kicad_pcb"
    rep = _close(p, info, out, shove=True, fixed=fixed)
    assert rep["failed"] >= 1 and rep["moved"] == []
    b = load(out)
    assert want <= {t.uuid for t in b.tracks} | {v.uuid for v in b.vias}


def test_a_push_never_crosses_a_track(tmp_path):
    """An unlocked wall right across both layers: moving it cannot help, only a rip can."""
    p = F.write_board(tmp_path)
    info = F.synth_info(load(p))
    wall = [("+3V3", l, 0.25, (X, 100.6), (X, 129.4), W.new_uuid(), False) for l in ("F.Cu", "B.Cu")]
    W.append_items(p, p, tracks=wall)
    rep = _close(p, info, tmp_path / "out.kicad_pcb", shove=True)
    assert rep["failed"] >= 1 and rep["moved"] == [] and not rep["ripped"]


def test_with_rip_up_only_the_crossed_track_goes_and_the_rest_moves(tmp_path):
    """The gate with its via, and an unlocked track right across the way behind it on both layers: the path rips one of the
    two and pushes the via aside, where the last mile would rip the via's net too."""
    p, info, via, low = _gate(tmp_path, 0.85)
    wall = {l: W.new_uuid() for l in ("F.Cu", "B.Cu")}
    W.append_items(p, p, tracks=[("Net-(U1-BST)", l, 0.25, (115.1, 100.6), (115.1, 129.4 if l == "F.Cu" else 120.2), u, False)
                                 for l, u in wall.items()])
    rep = LM.close(p, info, _space(p, info).plan, [], tmp_path / "out.kicad_pcb", nets=[NET], log=lambda *a: None, shove=True)
    assert rep["failed"] == 0 and via in rep["moved"] and set(rep["ripped"]) <= set(wall.values()) and rep["ripped"]
    _legal(_space(tmp_path / "out.kicad_pcb", info), (NET, "+3V3"))


def test_compiled_passes_equal_the_python_ones():
    if SH._kernel() is SH._passes:
        pytest.skip("numba not installed")
    P = np.array([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (0.5, 0.3), (1.5, 0.3)])
    I, J = np.array([(0, 1), (1, 2)]), np.array([(3, 4), (3, 4)])
    a = (P, P.copy(), P.copy(), np.zeros((0, 2)), I, J, np.array([0.6, 0.6]), np.array([0.0, 1.0, 0.0, 1.0, 1.0]),
         np.array([(0, 1), (1, 2), (3, 4)]), np.array([1.0, 2.0, 1.0, 1.0, 1.0]), np.array([False] * 3 + [True] * 2),
         np.array([False] * 5), 0, 20, 300)
    x, y = SH._passes(*a), SH._kernel()(*a)
    assert x[1] == y[1] and x[0] == pytest.approx(y[0], abs=1e-12) and x[2] == pytest.approx(y[2], abs=1e-12)
    assert x[0][3, 1] > 0.3 and x[0][1, 1] < 0.0        # they part, each its own way
