# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A net tie's copper graphic joins its two pads by design and lies on both: at full clearance to every
net it walled the tie's own nets off their pads (NetTie-2_SMD_Pad0.5mm stayed open in every run). Its own
nets may reach their pads now; other copper keeps clear of it as before."""
import pytest

from haslam.board.kicad_file import load
from haslam.route import constraints as CN
from haslam.route.critical_space import TOL, Space
from haslam.route.repair import _Space

import critical_fixtures as F

X, Y = 125.0, 115.0


def _tie(tmp_path, pitch=1.0, net_tie=True, box=None, wide=None):
    """NetTie-2_SMD_Pad0.5mm at (X, Y), a filled 0.5 mm bar between its pads: nets FA and FB."""
    d = pitch / 2
    pads = [("1", "FA", -d, 0.0, 0.5, 0.5, "smd", 0.0, "", "passive"), ("2", "FB", d, 0.0, 0.5, 0.5, "smd", 0.0, "", "passive")]
    far = [(r, "1k", "x:L", x, Y, 0.0, [("1", n, 0.0, 0.0, 0.6, 0.6, "smd", 0.0, "", "passive")], (0.5, 0.5))
           for r, n, x in (("R1", "FA", X - 4), ("R2", "FB", X + 4))]
    p = F.write_board(tmp_path, extra=[("NT1", "NT", "x:NT", X, Y, 0.0, pads, (0.9, 0.5))] + far)
    info = F.synth_info(load(p))
    for q in info["pads"]:
        q["net_tie"] = net_tie and q["ref"] == "NT1"
    x0, y0, x1, y1 = box or (-d, -0.25, d, 0.25)
    ring = [[X + x0, Y + y0], [X + x1, Y + y0], [X + x1, Y + y1], [X + x0, Y + y1], [X + x0, Y + y0]]
    info["graphics"] = [dict(cls="PCB_SHAPE", owner="NT1", net="", layers={"F.Cu": [[ring]]})]
    if wide:                    # FB on a class of its own, `wide` mm tracks
        info["netclasses"]["Wide"] = dict(info["netclasses"]["Default"], track_width=wide)
        info["nets"]["FB"]["netclass"] = "Wide"
        info["probes"].pop("FB", None)
    plan = CN.plan(info, p, {})
    return info, plan, Space(load(p), info, plan=plan), plan.classes[plan.net_class["FA"]].widths["F.Cu"]


def _hits(sp, net, w, a, b):
    return sp.track_violations(net, "F.Cu", w, a, b, tol=TOL)


def test_each_tied_net_reaches_its_own_pad_from_outside(tmp_path):
    _, _, sp, w = _tie(tmp_path)
    assert not _hits(sp, "FA", w, (X - 0.5, Y), (X - 3, Y))
    assert not _hits(sp, "FB", w, (X + 0.5, Y), (X + 3, Y))


def test_the_same_graphic_in_a_plain_footprint_still_blocks(tmp_path):
    _, _, sp, w = _tie(tmp_path, net_tie=False)
    assert _hits(sp, "FA", w, (X - 0.5, Y), (X - 3, Y))


@pytest.mark.parametrize("pitch", [1.0, 2.0, 4.0])
def test_no_net_runs_across_the_tie(tmp_path, pitch):
    _, _, sp, w = _tie(tmp_path, pitch=pitch)
    other = next(n for n in sp.plan.net_class if n not in ("FA", "FB"))
    for net in ("FA", "FB", other):
        assert _hits(sp, net, w, (X, Y - 2), (X, Y + 2)), net
    # nor along it from one pad to the other
    assert _hits(sp, "FA", w, (X - pitch / 2, Y), (X + pitch / 2, Y))


def test_the_middle_of_a_long_tie_keeps_full_clearance(tmp_path):
    _, plan, sp, w = _tie(tmp_path, pitch=4.0)
    clr = max(v[0] for o in plan.obstacles if o.why.startswith("copper") for v in plan.obstacle_classes[o.cls].values.values())
    y = Y - 0.25 - w / 2
    assert _hits(sp, "FA", w, (X - 0.2, y - clr + 0.02), (X + 0.2, y - clr + 0.02))
    assert not _hits(sp, "FA", w, (X - 0.2, y - clr - 0.02), (X + 0.2, y - clr - 0.02))


def test_the_repair_loop_sees_the_same(tmp_path):
    from shapely.geometry import LineString
    info, plan, _, w = _tie(tmp_path)
    s = _Space({}, info, plan)
    assert s.fits_geom("FA", "F.Cu", LineString([(X - 0.5, Y), (X - 3, Y)]).buffer(w / 2))
    assert not s.fits_geom("FA", "F.Cu", LineString([(X, Y - 2), (X, Y + 2)]).buffer(w / 2))


def _clear(plan):
    return max(v[0] for o in plan.obstacles if o.why.startswith("copper") for v in plan.obstacle_classes[o.cls].values.values())


@pytest.mark.parametrize("past", [0.05, 0.1, 0.12, 0.22, 0.28, 0.4])
def test_a_bar_drawn_past_its_pad_keeps_its_clearance_to_every_other_net(tmp_path, past):
    """+3V3 has the tied nets' netclass, FB is the tie's other net: neither gains what FA does."""
    _, plan, sp, w = _tie(tmp_path, box=(-0.75 - past, -0.25, 0.5, 0.25))
    clr, tip = _clear(plan), X - 0.75 - past
    third = next(n for n in sp.plan.net_class if n not in ("FA", "FB") and
                 sp.plan.classes[sp.plan.net_class[n]].netclass == sp.plan.classes[sp.plan.net_class["FA"]].netclass)
    for net in (third, "FB"):
        for gap in (0.03, clr / 2, clr - 0.02):
            x = tip - gap - w / 2
            assert _hits(sp, net, w, (x, Y - 2), (x, Y + 2)), (net, gap)
    x = tip - clr - w / 2 - w           # beside it, with room, they pass
    assert not _hits(sp, third, w, (x, Y - 2), (x, Y + 2))
    assert not _hits(sp, "FA", w, (X - 0.5, Y), (X - 0.5, Y - 3))       # FA still leaves its pad, off the bar


def test_a_bar_wider_than_its_pads_keeps_its_clearance_to_other_nets(tmp_path):
    _, plan, sp, w = _tie(tmp_path, box=(-0.5, -0.4, 0.5, 0.4))
    clr = _clear(plan)
    third = next(n for n in sp.plan.net_class if n not in ("FA", "FB"))
    for gap in (0.03, clr - 0.02):
        y = Y - 0.4 - gap - w / 2
        assert _hits(sp, third, w, (X - 2, y), (X + 2, y)), gap


def test_only_a_net_tie_board_gets_classes_of_its_own(tmp_path):
    _, plan, _, _ = _tie(tmp_path)
    assert plan.classes[plan.net_class["FA"]].nets == ["FA"] and plan.classes[plan.net_class["FB"]].nets == ["FB"]
    _, plan, _, _ = _tie(tmp_path, net_tie=False)
    assert plan.net_class["FA"] == plan.net_class["FB"]


def test_a_track_wider_than_the_tie_opens_the_bar_to_no_other_net(tmp_path):
    """A sense tie: FB's 1.2 mm track may cover the whole bar at its pad, so no obstacle is left of it."""
    _, plan, sp, w = _tie(tmp_path, wide=1.2)
    assert plan.classes[plan.net_class["FB"]].widths["F.Cu"] == pytest.approx(1.2)
    assert not any(o.why.startswith("copper") for o in plan.obstacles)
    third = next(n for n in sp.plan.net_class if n not in ("FA", "FB"))
    y = Y - 0.25 - w / 2
    for net in (third, "FA"):
        assert _hits(sp, net, w, (X + 0.1, Y - 2), (X + 0.1, Y + 2)), net
    assert _hits(sp, third, w, (X, Y - 2), (X, y - 0.18))                # its end 0.18 mm from the bar's side
    assert not _hits(sp, "FA", w, (X - 0.5, Y), (X - 3, Y))
