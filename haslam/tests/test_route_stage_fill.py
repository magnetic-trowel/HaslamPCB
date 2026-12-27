# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

from shapely.geometry import box

from haslam.route import power_copper
from haslam.route.stage_fill import HeldFill


def space(name="haslam-pst:cell:buck:U1:sw"):
    zone = NS(net="S", name=name, layers=["F.Cu"], outline=box(0, 0, 4, 4), clearance=.25, min_thickness=.1)
    return NS(board=NS(zones=[zone]), _pair=lambda *a: NS(via_track=.2, track_track=.3))


def test_optional_stitch_keeps_clearance_to_filled_stage_copper_only():
    fills = {"S": {"F.Cu": [box(0, 0, 1, 1), box(6, 6, 7, 7)], "B.Cu": [box(2, 2, 4, 4)]}}
    held = HeldFill(space(), fills)
    assert held.blocks("G", 1.54, .5, .6)
    assert held.blocks("G", 1.56, .5, .6)  # clears by .01 mm, insufficient for a minimum web
    assert not held.blocks("G", 1.66, .5, .6)
    assert not held.blocks("G", 3, 3, .6)  # zone void, unrelated rear fill
    assert not held.blocks("G", 6, 6, .6)  # same rail outside owned outline
    assert not held.blocks("S", .5, .5, .6)
    assert held.blocks("G", 2, 1.39, .6, ("F.Cu", .2, (-1, 1.39), (2, 1.39)))
    assert not held.blocks("G", 2, 1.39, .6, ("B.Cu", .2, (-1, 1.39), (2, 1.39)))
    assert not HeldFill(space("ordinary"), fills).blocks("G", .5, .5, .6)
    assert not HeldFill(space("haslam-pst:cell:boost:U1:gnd"), fills).blocks("VIN", .5, .5, .6)


def test_optional_host_growth_preserves_core_ground_and_same_net_zone_ownership():
    fills = {"S": {"F.Cu": [box(0, 0, 1, 1)]}}
    sp = space("haslam-pst:cell:boost:U1:gnd")
    held = HeldFill(sp, fills, core=True)
    assert HeldFill(sp, fills, include_ground=True).blocks("VIN", .5, .5, .6)
    assert not list(held.obstacles("S", "F.Cu"))
    assert not list(held.obstacles("VIN", "B.Cu", pour=True))
    assert list(held.obstacles("S", "F.Cu", pour=True))[0][1] == .1
    assert list(held.obstacles("VIN", "F.Cu", pour=True))[0][1] == .4
    assert not HeldFill(space("haslam-pst:cell:boost:U1:feed:S:spread"), fills, core=True).pieces


def test_refill_gate_rejects_missing_or_cropped_core(monkeypatch):
    from haslam.board import pcbnew_io
    from haslam.route.stage_fill import verify_core

    def sample(w):
        return {"zones": [dict(name="haslam-pst:c:gnd", net="GND", uuid="held",
                               layers={"F.Cu": [[list(box(0, 0, w, 1).exterior.coords)]]})]}
    boards = {"a": sample(2), "b": sample(1), "empty": {"zones": []}}
    monkeypatch.setattr(pcbnew_io, "zone_fills", boards.__getitem__)
    assert verify_core("a", "a")["ok"]
    assert verify_core("a", "b")["lost_mm2"]["held/F.Cu"] > .99
    assert not verify_core("a", "empty")["ok"]
    assert not verify_core("empty", "empty")["ok"]
    assert not verify_core("a", "missing")["ok"]


def test_refinement_clips_on_the_held_layer_only_and_keeps_holes():
    from shapely.geometry import Polygon
    from haslam.route.stage_fill import clip_additions
    core = [dict(net="A", clearance=.3, min_thickness=.15, layers={
        "F.Cu": [[list(box(2, -1, 3, 3).exterior.coords)]]})]
    z = dict(net="B", layer="F.Cu", outline=list(box(0,0,6,2).exterior.coords),
             holes=[list(box(4, .5, 5, 1.5).exterior.coords)])
    rear = dict(z, layer="B.Cu")
    trial = dict(zones=[z, rear], vias=[])
    clipped = clip_additions(trial, core)["zones"]
    assert len(clipped)==3 and clipped[-1]==rear
    assert len(trial["zones"])==2
    assert sum(len(g["holes"]) for g in clipped[:-1])==1
    for part in clipped[:-1]:
        assert Polygon(part["outline"],part["holes"]).distance(box(2,-1,3,3)) >= .45


def test_ground_via_search_tries_the_next_legal_site(monkeypatch):
    pad = NS(net="G", geom=box(-1.2, 0, -.8, 1), layers=["F.Cu"], pos=(-1, .5), uuid="1")
    fills = {"S": {"F.Cu": [box(0, 0, 1, 1)]}, "G": {"B.Cu": [box(-4, -4, 4, 4)]}}
    sp = space()
    sp.cu = ["F.Cu", "B.Cu"]
    sp.via_size = lambda _: (.6, .3)
    sp.clamp_width = lambda n, l, w: w
    sp.query = lambda *a: []
    sp.via_violations = sp.track_violations = lambda *a, **k: []
    committed = []
    sp.add_via = sp.add_track = lambda *a, **k: committed.append(a)
    monkeypatch.setattr(power_copper, "ring_candidates", lambda *a: [(.4, -.4, .5), (.5, -1.7, .5)])
    proposals = list(power_copper.lay_ground_vias(sp, [pad], fills, {}, power_copper.DEFAULTS))
    assert len(proposals) == 1 and proposals[0][1] == (-1.7, .5)
    assert len(committed) == 2 and committed[0] == ("G", -1.7, .5)
