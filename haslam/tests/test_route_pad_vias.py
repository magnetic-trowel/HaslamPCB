# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.pad_vias: an exposed pad on a plane net gets a legal via array before routing, from its geometry and net
alone (no operating facts); a tab outside the leads, a pad of another shape or net, and a pad that brings its own vias do
not. The bridge run is skipped without KiCad."""
import math

import pytest

import critical_fixtures as F
from haslam.route import pad_vias as PV

QUIET = dict(log=lambda *a: None)


def qfn(ep=3.2, net="GND", ref="U3", x=133.0, y=121.0, pieces=None, extra=(), side=2.4):
    """A 12-pin leadless part with an exposed pad (number 13) of `ep` mm, or `pieces` [(lx, ly, w, h)] of it."""
    pads = []
    for k in range(3):
        o = (k - 1) * 0.65
        pads += [(str(k + 1), f"S{k}", -side, o, 0.8, 0.3), (str(k + 4), f"S{k + 3}", o, side, 0.3, 0.8),
                 (str(k + 7), f"S{k + 6}", side, o, 0.8, 0.3), (str(k + 10), f"S{k + 9}", o, -side, 0.3, 0.8)]
    pads = [(n, m, a, b, w, h, "smd", 0.0, "", "passive") for n, m, a, b, w, h in pads]
    for a, b, w, h in pieces or [(0.0, 0.0, ep, ep)]:
        pads.append(("13", net, a, b, w, h, "smd", 0.0, "EP", "power_in"))
    return (ref, "chip", "x:y", x, y, 0.0, pads + list(extra), (3.0, 3.0))


def lay(tmp_path, *parts, **kw):
    s = F.session(tmp_path, extra=list(parts), **kw)
    vias, rows = PV.place(s.space, s.board, **QUIET)
    return s, vias, {r["part"]: r for r in rows}


def test_the_only_ground_pad_gets_a_legal_array_without_operating_facts(tmp_path):
    s, vias, rows = lay(tmp_path, qfn())
    sp, r = s.space, rows["U3"]
    pad = next(e for e in PV.exposed_pads(sp.info) if e["ref"] == "U3")["geom"]
    assert r["vias"] == len(vias) == 9 >= r["need"]              # 3 x 3 at 1.0 mm in 3.2 mm
    sp.via_in_pad = True
    for v in vias:
        assert v.net == "GND" and v.drill <= PV.DRILL_MAX and pad.contains(v.geom.buffer(v.r))
        assert pad.exterior.distance(v.geom) - v.drill / 2 >= PV.EDGE_MM - 1e-6
        assert not sp.via_violations("GND", v.geom.x, v.geom.y, ignore=[v])
    pts = [(v.geom.x, v.geom.y) for v in vias]
    assert min(math.dist(a, b) for i, a in enumerate(pts) for b in pts[i + 1:]) >= 1.0 - 1e-6


def test_pads_that_are_no_exposed_plane_pad_get_none(tmp_path):
    tab = ("U4", "reg", "x:sot223", 110.0, 121.0, 0.0,
           [(str(k), n, (k - 2) * 2.3, 3.15, 1.0, 1.5, "smd", 0.0, "", "passive") for k, n in ((1, "GND"), (2, "O"), (3, "I"))]
           + [("4", "GND", 0.0, -3.15, 3.6, 2.0, "smd", 0.0, "TAB", "passive")], (3.5, 4.4))
    # a button: the two lands of one number stand apart, round nothing
    lands = qfn(ref="U5", x=110.0, y=106.0, pieces=[(-1.2, -1.2, 0.8, 0.8), (1.2, 1.2, 0.8, 0.8)])
    s, vias, rows = lay(tmp_path, qfn(net="SIG"), tab, lands)
    assert not vias and set(rows) == {"U3"} and "no plane" in rows["U3"]["skipped"]


def test_a_windowed_pad_is_one_pad(tmp_path):
    win = [(a, b, 1.4, 1.4) for a in (-0.8, 0.8) for b in (-0.8, 0.8)]
    _s, vias, rows = lay(tmp_path, qfn(pieces=win))
    assert rows["U3"]["vias"] == len(vias) >= 4


def test_the_footprints_own_vias_are_honoured(tmp_path):
    own = [("13", "GND", a, b, 0.5, 0.5, "thru_hole", 0.2, "EP", "power_in") for a in (-1.0, 0.0, 1.0) for b in (-1.0, 0.0, 1.0)]
    _s, vias, rows = lay(tmp_path, qfn(extra=own))
    assert not vias and rows["U3"]["have"] == 9
    # the module footprint's way: the holes stand between the lands of a windowed pad
    win = [(a, b, 0.9, 0.9) for a in (-1.4, 0.0, 1.4) for b in (-1.4, 0.0, 1.4)]
    own = [("13", "GND", a, b, 0.5, 0.5, "thru_hole", 0.2, "EP", "power_in") for a in (-0.7, 0.7) for b in (-1.4, 0.0, 1.4)]
    _s, vias, rows = lay(tmp_path / "w", qfn(pieces=win, extra=own))
    assert not vias and rows["U3"]["have"] == 6 == rows["U3"]["need"]


def test_a_small_pad_tightens_the_grid_to_its_need_and_a_large_one_spreads(tmp_path):
    s, vias, rows = lay(tmp_path, qfn(ep=1.8))
    assert len(vias) >= 4                                        # one at 1.0 mm on centre, four half a pitch off
    big, v2, r2 = lay(tmp_path / "big", qfn(ep=7.0, side=4.5, x=131.0, y=119.0))
    assert 9 <= len(v2) <= 16
    xs = [v.geom.x for v in v2]
    assert max(xs) - min(xs) > 3.5                               # over the pad, not crowded in its middle


def test_need_follows_the_physics():
    assert PV.vias_needed(10.0, 0.3, 1.6) > PV.vias_needed(10.0, 0.3, 0.2) >= 1     # a thin dielectric needs fewer barrels
    assert PV.vias_needed(10.0, 0.2, 1.6) > PV.vias_needed(10.0, 0.3, 1.6)          # so do wider ones
    assert PV.vias_needed(10.0, 0.3, 1.6, t_cu=0.07) > PV.vias_needed(10.0, 0.3, 1.6)   # a better plane asks for more


def test_a_part_on_the_other_side_keeps_its_room(tmp_path):
    back = ("R9", "10k", "x:r", 133.0, 121.0, 0.0,
            [("1", "S0", -0.5, 0.0, 0.6, 0.6, "smd", 0.0, "", "passive"), ("2", "S1", 0.5, 0.0, 0.6, 0.6, "smd", 0.0, "", "passive")],
            (1.0, 0.5))
    s, vias, rows = lay(tmp_path, qfn(), back, back=("R9",))
    pads = [p for p in s.space.pads if p.owner[0] == "R9"]
    assert 0 < len(vias) and all(p.geom.distance(v.geom) >= v.r + 0.1 for p in pads for v in vias)


def test_the_arrays_are_written_locked(tmp_path):
    from haslam.route import critical_write as W
    s = F.session(tmp_path, extra=[qfn()])
    out = tmp_path / "pv" / "out.kicad_pcb"
    rep = PV.lay(s.board.path, s.space.info, s.space.plan, out, **QUIET)
    got = {r["uuid"]: r for r in W.routing(out)}
    assert rep["vias"] == len(rep["uuids"]) == 9 and all(got[u]["locked"] for u in rep["uuids"])


def test_bridge_lays_the_array_first_and_hands_it_back_unlocked(tmp_path):
    pytest.importorskip("haslam.board.pcbnew_io")
    from haslam.board import pcbnew_io
    if not pcbnew_io.available():
        pytest.skip("KiCad not installed")
    from haslam.board.kicad_file import load
    from haslam.route import bridge
    p = F.write_board(tmp_path, extra=[qfn()])
    out = tmp_path / "out.kicad_pcb"
    rep = bridge.route(p, out, time_s=60, workdir=tmp_path / "wd", opts=dict(rounds=1))
    assert rep["pad_vias"]["vias"] == 9
    mine = [v for v in load(out).vias if v.net == "GND" and math.dist((v.x, v.y), (133.0, 121.0)) < 1.6]
    assert len(mine) >= 9 and not any(v.locked for v in mine)
