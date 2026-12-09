# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The plan's obstacles for copper the router must keep clear of: NPTH slots without copper
(KiCad exports them as pins no pin class covers) and the region outside the board outline
(Freerouting keeps the outline clear on both sides and may route beyond it)."""
from shapely.geometry import Point

from haslam.board.kicad_file import load
from haslam.route import constraints as CN
from haslam.route.critical_space import Space

import critical_fixtures as F

SLOT = dict(ref="H1", comp="H1", fp_index=None, number="", pin="@1", net="", uuid="slot-1", attr="npth",
            pos=[130.0, 115.0], layers=[], hole=dict(a=[130.0, 114.7], b=[130.0, 115.3], width=1.8, plated=False),
            round_keepout=False, drilled=True, own_clearance={}, mask={}, poly=[])


def _plan(tmp_path, pads=()):
    p = F.write_board(tmp_path)
    b = load(p)
    info = F.synth_info(b)
    info["pads"] += [dict(x) for x in pads]
    return b, info, CN.plan(info, p, {})


def test_npth_slot_without_copper_is_an_obstacle_at_hole_and_edge_clearance(tmp_path):
    b, info, plan = _plan(tmp_path, [SLOT])
    obs = [o for o in plan.obstacles if o.why == "hole H1."]
    assert len(obs) == 1 and obs[0].geom.contains(Point(130.0, 115.95))     # the slot's whole stadium
    vals = plan.obstacle_classes[obs[0].cls].values
    edge = plan.obstacle_classes["haslam_edge"].values
    hole = info["settings"]["hole_clearance"]
    for k, (t, v) in vals.items():
        assert t >= max(hole, edge[k][0]) - 1e-9    # KiCad tests a slot's wall as a board edge
        assert v >= max(hole, edge[k][1]) - 1e-9
    sp = Space(b, info, plan=plan)
    w = 0.25
    near = 130.0 + 0.9 + 0.1 + w / 2                 # track edge 0.1 mm from the slot wall
    bad = sp.track_violations("GND", "F.Cu", w, (near, 113.0), (near, 117.0))
    assert any(getattr(it, "owner", None) == "hole H1." for it, _d, _n in bad)
    far = 130.0 + 0.9 + max(t for t, _v in vals.values()) + w / 2 + 0.01
    ok = sp.track_violations("GND", "F.Cu", w, (far, 113.0), (far, 117.0))
    assert not any(getattr(it, "owner", None) == "hole H1." for it, _d, _n in ok)


def test_region_outside_the_outline_is_a_keepout_for_freerouting_only(tmp_path):
    b, info, plan = _plan(tmp_path)
    out = [o for o in plan.obstacles if o.outline]
    assert out and all(o.cls == "haslam_edge" and not list(o.geom.interiors) for o in out)
    x0, y0 = F.ORIGIN
    x1, y1 = x0 + F.SIZE[0], y0 + F.SIZE[1]
    for pt in ((x1 + 0.2, (y0 + y1) / 2), ((x0 + x1) / 2, y0 - 0.2), (x0 - 5.0, y1 + 5.0)):
        assert any(o.geom.covers(Point(pt)) for o in out)
    assert not any(o.geom.intersection(Point((x0 + x1) / 2, (y0 + y1) / 2).buffer(1.0)).area > 0 for o in out)
    sp = Space(b, info, plan=plan)
    assert not any(it.owner == "outside the outline" for l in sp.items.values() for it in l)
    # the outline is still tested by Space itself: a track beyond it breaks the edge requirement
    bad = sp.track_violations("GND", "F.Cu", 0.25, (x1 + 0.3, y0 + 5.0), (x1 + 0.3, y0 + 10.0))
    assert any(it == "edge" for it, _d, _n in bad)
