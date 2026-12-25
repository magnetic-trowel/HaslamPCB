# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.route.pair_relay: a routed board's pairs laid as one object (synthetic board, no KiCad)."""
import math
from types import SimpleNamespace

import numpy as np
import pytest
from shapely.geometry import LineString, Point

from haslam.board.kicad_file import load
from haslam.route import constraints as CN
from haslam.route import critical_write as W
from haslam.route import finish
from haslam.route import pair_relay as PR
from haslam.route.critical_space import Space

import critical_fixtures as F

P, N = "/USB_D+", "/USB_D-"


def _conn(ref, x, y, nets):
    pads = [(str(i + 1), net, 0.0, 0.65 * i, 0.4, 0.4, "smd", 0.0, "", "passive") for i, net in enumerate(nets)]
    return (ref, "CONN", "Connector:Test", x, y, 0.0, pads, (1.0, 1.0))


def _board(tmp_path, monkeypatch, right=(P, N)):
    """D+ on the front along y = 103, D- 2 mm away: two unrelated tracks between J8 (x 105) and J9 (x 135)."""
    from haslam.board import pcbnew_io
    p = F.write_board(tmp_path, extra=[_conn("J8", 105.0, 104.0, (P, N)), _conn("J9", 135.0, 104.0, right)])
    b = load(p)
    pos = {(f.ref, q.net): (q.x, q.y) for f in b.footprints for q in f.pads}
    t = []
    for net, y in ((P, 102.0), (N, 106.0)):
        pts = [pos["J8", net], (107.0, y), (133.0, y), pos["J9", net]]
        t += [(net, "F.Cu", 0.2, a, c, W.new_uuid(), False) for a, c in zip(pts[:-1], pts[1:])]
    W.append_items(p, p, tracks=t)
    monkeypatch.setattr(pcbnew_io, "export_dsn", lambda path, dst, **k: F.synth_info(load(path)))
    return p


def test_an_uncoupled_pair_is_relaid_coupled_as_one_journal_entry(tmp_path, monkeypatch):
    from haslam.bus.copper import flatten_tracks
    p = _board(tmp_path, monkeypatch)
    out = tmp_path / "out" / "board.kicad_pcb"
    out.parent.mkdir()
    rep = finish._pass("pairs", p, out, dict(finish.DEFAULTS), tmp_path / "wd", 900, lambda *a: None)
    (row,) = rep["rows"]
    assert row["status"] == "kept", row
    assert row["new"]["opens"] == 0 and row["new"]["loop_mm2"] < 0.5 * row["old"]["loop_mm2"]
    assert row["new"]["vias"] == 0 and row["new"]["via_diff"] == 0
    (e,) = rep["_entries"]                                   # both legs are kept or reverted together
    tr, _ = flatten_tracks(load(out))
    assert len(e.before) == 6 and len(e.after) == len(tr[P]) + len(tr[N])
    legs = {n: LineString([]).union(LineString([(s[0], s[1]), (s[2], s[3])])) for n in (P, N) for s in tr[n] if abs(s[2] - s[0]) > 15}
    w, g = row["rules"]["F.Cu"][:2]
    assert legs[P].distance(legs[N]) == pytest.approx(w + g, abs=1e-3)      # the board's own width and gap


def test_a_locked_pair_is_left_alone(tmp_path, monkeypatch):
    p = _board(tmp_path, monkeypatch)
    p.write_text(p.read_text().replace("(width 0.2)", "(width 0.2) (locked yes)"))
    assert any(t.locked for t in load(p).tracks)
    remove, tracks, vias, rows = PR.plan(p, log=lambda *a: None)
    assert not remove and not tracks and rows[0]["reason"] == "locked copper"


def test_a_failed_pair_gets_its_old_copper_back(tmp_path, monkeypatch):
    p = _board(tmp_path, monkeypatch)
    seen = []
    real = PR.better
    monkeypatch.setattr(PR, "better", lambda *a: seen.append(real(*a)) or False)
    out = tmp_path / "o.kicad_pcb"
    rep = PR.run(p, out, workdir=tmp_path / "wd", log=lambda *a: None)
    assert any(seen) and rep["_entries"] == [] and out.read_text() == p.read_text()


def _router(tmp_path):
    p = F.write_board(tmp_path)
    b = load(p)
    info = F.synth_info(b)
    return PR.Router(Space(b, info, plan=CN.plan(info, p, {})))


@pytest.mark.parametrize("swap", [False, True])
def test_a_pair_of_vias_keeps_the_legs_apart_and_can_swap_their_sides(tmp_path, swap):
    r = _router(tmp_path)
    w, g, D, clr = 0.2, 0.2, 0.6, 0.2
    r.wg = {"F.Cu": (w, g), "B.Cu": (w, g)}
    env = SimpleNamespace(axes_at=lambda x, y: list(PR.PairGrid.AXES))
    runs = [("F.Cu", [(0.0, 0.0), (10.0, 0.0)]), ("B.Cu", [(10.0, 0.0), (20.0, 0.0)])]
    legs, vias = r._legs(SimpleNamespace(p="p", n="n"), runs, [(10.0, 0.0)], 1.0, (0,) if swap else (), D + clr, D, 0.0, env)
    y0 = {k: legs[k][0][1][0][1] for k in "pn"}
    y1 = {k: legs[k][1][1][-1][1] for k in "pn"}
    assert y0["p"] == pytest.approx(0.2) and y0["n"] == pytest.approx(-0.2)
    assert y1["p"] == pytest.approx(-0.2 if swap else 0.2) and y1["n"] == pytest.approx(-y1["p"])
    assert len(vias["p"]) == len(vias["n"]) == 1
    assert math.dist(vias["p"][0], vias["n"][0]) == pytest.approx(D + clr)
    L = {k: sum(LineString(pts).length for _l, pts in legs[k]) for k in "pn"}
    assert L["p"] == pytest.approx(L["n"])                                  # the swap costs no skew
    for k, other in ("pn", "np"):
        for layer, pts in legs[k]:
            assert LineString(pts).distance(Point(vias[other][0])) >= D / 2 + clr + w / 2 - 1e-6
    for i in (0, 1):
        assert LineString(legs["p"][i][1]).distance(LineString(legs["n"][i][1])) >= w + g - 1e-6 or swap
        assert not LineString(legs["p"][i][1]).crosses(LineString(legs["n"][i][1]))


def test_loop_width_is_the_spacing_when_near_and_twice_the_height_when_far():
    assert PR.loop_width(np.array([0.4]), np.array([np.inf]))[0] == pytest.approx(0.4)
    assert PR.loop_width(np.array([0.05]), np.array([1.5]))[0] == pytest.approx(0.05, rel=1e-3)
    assert PR.loop_width(np.array([50.0]), np.array([0.2]))[0] == pytest.approx(0.4, rel=1e-3)


def test_better_is_dominance():
    old = dict(opens=0, loop_mm2=60.0, skew_mm=1.0, vias=2, via_diff=0, length_mm=30.0, off_width_mm=0.0)
    ok = lambda **k: PR.better(old, dict(old, **k), 0.05)      # noqa: E731
    assert ok(loop_mm2=20.0)
    assert not ok()                                             # equal: the old copper stays
    assert not ok(loop_mm2=20.0, via_diff=2)                    # symmetric or none
    assert not ok(loop_mm2=20.0, vias=4)
    assert not ok(loop_mm2=20.0, skew_mm=1.5)
    assert not ok(loop_mm2=20.0, opens=1)
    assert PR.better(dict(opens=1, off_width_mm=0.0), dict(old), 0.05)            # closes an open
    assert not PR.better(old, dict(opens=0, off_width_mm=0.0), 0.05)              # not measured


def _pitch_board(tmp_path, monkeypatch, width, gap, left, right, y=(102.0, 106.0)):
    """The two tracks of _board between J8 (its pads `left`: (net, dy, height)) and J9, in a net class with a pair width."""
    import json
    from haslam.board import pcbnew_io

    def conn(ref, x, pads):
        return (ref, "CONN", "Connector:Test", x, 104.0, 0.0,
                [(str(i + 1), net, 0.0, dy, 0.9, h, "smd", 0.0, "", "passive") for i, (net, dy, h) in enumerate(pads)], (1.0, 1.0))
    p = F.write_board(tmp_path, extra=[conn("J8", 105.0, left), conn("J9", 135.0, right)])
    monkeypatch.setitem(F.NETCLASS, "dp_width", width)
    monkeypatch.setitem(F.NETCLASS, "dp_gap", gap)
    q = p.with_suffix(".kicad_pro")
    j = json.loads(q.read_text())
    for c in j["net_settings"]["classes"]:
        c["diff_pair_width"], c["diff_pair_gap"] = width, gap
    q.write_text(json.dumps(j))
    b = load(p)
    pos = {(f.ref, z.net): (z.x, z.y) for f in b.footprints for z in f.pads}
    t = []
    for net, yy in zip((P, N), y):
        pts = [pos["J8", net], (107.0, yy), (133.0, yy), pos["J9", net]]
        t += [(net, "F.Cu", 0.2, a, c, W.new_uuid(), False) for a, c in zip(pts[:-1], pts[1:])]
    W.append_items(p, p, tracks=t)
    monkeypatch.setattr(pcbnew_io, "export_dsn", lambda path, dst, **k: F.synth_info(load(path)))
    return p


def test_a_fine_pitch_end_necks_the_pair_at_the_pad_only(tmp_path, monkeypatch):
    """A 0.4 mm pair into 0.5 mm-pitch pads: narrow where the rule width does not fit beside the neighbour pads, the rule
    width on the rest (it was 0.15 mm all the way)."""
    p = _pitch_board(tmp_path, monkeypatch, 0.4, 0.2, [("GND", 0.0, 0.3), (P, 0.5, 0.3), (N, 1.0, 0.3), ("VIN", 1.5, 0.3)],
                     [(P, 0.0, 0.4), (N, 0.65, 0.4)])
    remove, tracks, vias, rows = PR.plan(p, log=lambda *a: None)
    (row,) = rows
    assert row["status"] == "kept", row
    thin = [t for t in tracks if t[2] < 0.4 - 1e-6]
    total = sum(math.dist(t[3], t[4]) for t in tracks)
    assert thin and sum(math.dist(t[3], t[4]) for t in thin) < 0.15 * total
    ends = [(q.x, q.y) for f in load(p).footprints for q in f.pads if q.net in (P, N)]
    assert all(min(math.dist(e, x) for e in ends for x in t[3:5]) < 3.0 for t in thin)
    assert row["new"]["off_width_mm"] < row["old"]["off_width_mm"]


def test_a_pair_is_not_kept_for_running_farther_off_its_width():
    o = dict(opens=0, vias=0, via_diff=0, skew_mm=0.0, loop_mm2=10.0, length_mm=20.0, off_width_mm=1.0)
    assert PR.better(o, dict(o, loop_mm2=5.0), 0.05)
    assert not PR.better(o, dict(o, loop_mm2=5.0, off_width_mm=2.0), 0.05)


def test_the_skew_of_a_star_does_not_cancel_and_a_chains_does():
    chain, star = [(0, 1), (1, 2)], [(0, 1), (0, 2), (0, 3)]
    assert PR.tree_skew(chain, [1.0, -1.0]) == pytest.approx(0.0)      # through an ESD part: end to end
    assert PR.tree_skew([(0, 1)], [0.7]) == pytest.approx(0.7)
    assert PR.tree_skew(star, [1.0, -1.0, 0.0]) == pytest.approx(1.0)       # each branch by itself (the sum is 0)


def test_a_pair_starts_only_where_it_fits_and_leaves_the_later_parts_their_need(tmp_path, monkeypatch):
    from haslam.budget import now
    p = _board(tmp_path, monkeypatch)
    n = PR.need(p)
    (row,) = PR.plan(p, deadline=now() + 0.5 * n, log=lambda *a: None)[3]
    assert row["status"] == "skipped" and row["reason"] == "time"
    (row,) = PR.plan(p, deadline=now() + 2.0 * n, log=lambda *a: None)[3]
    assert row["status"] == "kept"
    assert finish.need(p, ("pairs", "tails")) == pytest.approx(finish.need(p, ("tails",)) + n, abs=0.2)
    seen = {}
    monkeypatch.setattr(finish, "_pass", lambda part, src, dst, o, wd, timeout, log, **kw: seen.setdefault(part, timeout) and 1 / 0)
    monkeypatch.setattr(finish.J, "gate", lambda *a, **k: 1 / 0)
    pads = finish.size_of(p)["pads"]
    with pytest.raises(ZeroDivisionError):
        finish.run(p, tmp_path / "f.kicad_pcb", opts=dict(parts=("pairs", "tails")), time_s=finish.need(p, ("pairs", "tails")))
    assert n - 3 <= seen["pairs"] <= n + 3                      # not the time tails needs
